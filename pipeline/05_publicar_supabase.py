"""Etapa 5 — Publicar el modelo estrella local (DuckDB) en Supabase (PostgreSQL).

Lee unicamente el esquema `estrella` de olist.duckdb y lo replica en el esquema
`estrella` de la base remota. No toca `crudo`, `limpio`, `public` ni el .env.

Re-ejecutable: cada tabla se elimina y se vuelve a crear dentro de una unica
transaccion; si algo falla se hace rollback y no queda nada a medias.

Uso:  uv run python pipeline/05_publicar_supabase.py

Seguridad: nunca se imprime la cadena de conexion, el usuario ni la contrasena.
Solo se muestra el host y el nombre de la base de datos.
"""

from __future__ import annotations

import math
import os
import sys
import time
from datetime import date, datetime
from decimal import Decimal
from pathlib import Path
from urllib.parse import unquote, urlparse

import duckdb
import psycopg2
from dotenv import load_dotenv
from psycopg2 import extras

# --------------------------------------------------------------------------- #
# Configuracion
# --------------------------------------------------------------------------- #

RAIZ = Path(__file__).resolve().parents[1]
RUTA_DUCKDB = RAIZ / "olist.duckdb"
RUTA_ENV = RAIZ / ".env"

ESQUEMA = "estrella"
MARCADOR_PLACEHOLDER = "PEGUE_AQUI_SU_CADENA"
LOTE = 5_000

# Orden de publicacion: dimensiones primero, hechos al final.
TABLAS = [
    {
        "nombre": "dim_cliente",
        "columnas": ["id_cliente", "id_cliente_unico", "ciudad", "estado"],
        "orden": "id_cliente",
        "ddl": """
            CREATE TABLE {esquema}.dim_cliente (
                id_cliente        TEXT PRIMARY KEY,
                id_cliente_unico  TEXT,
                ciudad            TEXT,
                estado            TEXT
            )
        """,
    },
    {
        "nombre": "dim_producto",
        "columnas": ["id_producto", "categoria", "categoria_ingles", "peso_gramos"],
        "orden": "id_producto",
        "ddl": """
            CREATE TABLE {esquema}.dim_producto (
                id_producto      TEXT PRIMARY KEY,
                categoria        TEXT,
                categoria_ingles TEXT,
                peso_gramos      INTEGER
            )
        """,
    },
    {
        "nombre": "dim_vendedor",
        "columnas": ["id_vendedor", "ciudad", "estado"],
        "orden": "id_vendedor",
        "ddl": """
            CREATE TABLE {esquema}.dim_vendedor (
                id_vendedor TEXT PRIMARY KEY,
                ciudad      TEXT,
                estado      TEXT
            )
        """,
    },
    {
        "nombre": "dim_fecha",
        "columnas": ["fecha", "anio", "trimestre", "mes", "dia", "dia_semana"],
        "orden": "fecha",
        "ddl": """
            CREATE TABLE {esquema}.dim_fecha (
                fecha      DATE PRIMARY KEY,
                anio       INTEGER,
                trimestre  INTEGER,
                mes        INTEGER,
                dia        INTEGER,
                dia_semana INTEGER
            )
        """,
    },
    {
        "nombre": "dim_pedido",
        "columnas": [
            "id_pedido",
            "estado",
            "tipo_pago_principal",
            "total_pagado",
            "n_pagos",
            "calificacion",
            "dias_entrega",
            "entrega_tardia",
            "fecha_inconsistente",
        ],
        "orden": "id_pedido",
        "ddl": """
            CREATE TABLE {esquema}.dim_pedido (
                id_pedido            TEXT PRIMARY KEY,
                estado               TEXT,
                tipo_pago_principal  TEXT,
                total_pagado         NUMERIC(12,2),
                n_pagos              INTEGER,
                calificacion         INTEGER,
                dias_entrega         INTEGER,
                entrega_tardia       BOOLEAN,
                fecha_inconsistente  BOOLEAN
            )
        """,
    },
    {
        "nombre": "hechos_ventas",
        "columnas": [
            "id_pedido",
            "numero_item",
            "id_cliente",
            "id_producto",
            "id_vendedor",
            "fecha_compra",
            "precio",
            "flete",
            "total",
        ],
        "orden": "id_pedido, numero_item",
        # La llave primaria (id_pedido, numero_item) fija el grano declarado:
        # un producto dentro de un pedido. Es ADICIONAL a las llaves de las
        # dimensiones y se conserva a proposito para impedir duplicados.
        "ddl": """
            CREATE TABLE {esquema}.hechos_ventas (
                id_pedido    TEXT,
                numero_item  INTEGER,
                id_cliente   TEXT,
                id_producto  TEXT,
                id_vendedor  TEXT,
                fecha_compra DATE,
                precio       NUMERIC(12,2),
                flete        NUMERIC(12,2),
                total        NUMERIC(12,2),
                PRIMARY KEY (id_pedido, numero_item)
            )
        """,
    },
]

INDICES_HECHOS = [
    ("idx_hechos_ventas_fecha_compra", "fecha_compra"),
    ("idx_hechos_ventas_id_pedido", "id_pedido"),
    ("idx_hechos_ventas_id_cliente", "id_cliente"),
    ("idx_hechos_ventas_id_producto", "id_producto"),
    ("idx_hechos_ventas_id_vendedor", "id_vendedor"),
]

# --------------------------------------------------------------------------- #
# Utilidades
# --------------------------------------------------------------------------- #


def log(mensaje: str = "") -> None:
    print(mensaje, flush=True)


def describir_destino(url: str) -> str:
    """Devuelve solo host y base de datos; nunca usuario ni contrasena."""
    partes = urlparse(url)
    host = partes.hostname or "host desconocido"
    base = (partes.path or "/").lstrip("/") or "base desconocida"
    return f"{host}/{base}"


def redactar(mensaje: str, url: str) -> str:
    """Quita de un mensaje de error cualquier rastro de credenciales."""
    partes = urlparse(url)
    secretos = {url, partes.netloc, partes.username or "", partes.password or ""}
    if partes.password:
        secretos.add(unquote(partes.password))
    texto = mensaje
    for secreto in sorted(secretos, key=len, reverse=True):
        if secreto:
            texto = texto.replace(secreto, "***")
    return texto


def a_nativo(valor):
    """Convierte NaN, NaT, pd.NA y tipos de numpy a tipos nativos de Python."""
    if valor is None:
        return None
    if isinstance(valor, float) and math.isnan(valor):
        return None
    if isinstance(valor, (str, bytes, bool, int, float, Decimal, datetime, date)):
        return valor

    modulo = type(valor).__module__ or ""
    if modulo.startswith("numpy"):
        # np.int64, np.float64, np.bool_, np.datetime64 -> Python nativo
        return a_nativo(valor.item())
    if modulo.startswith("pandas"):
        if str(valor) == "NaT" or str(valor) == "<NA>":
            return None
        if hasattr(valor, "to_pydatetime"):
            return valor.to_pydatetime()
        if hasattr(valor, "item"):
            return a_nativo(valor.item())

    try:  # ultimo recurso para nulos enmascarados (p. ej. pandas.NA)
        if valor != valor:  # NaN
            return None
    except (TypeError, ValueError):
        pass
    return valor


def preparar_filas(filas) -> list[tuple]:
    return [tuple(a_nativo(v) for v in fila) for fila in filas]


def leer_tabla_duckdb(con: duckdb.DuckDBPyConnection, tabla: dict) -> list[tuple]:
    columnas = ", ".join(tabla["columnas"])
    consulta = f"SELECT {columnas} FROM {ESQUEMA}.{tabla['nombre']} ORDER BY {tabla['orden']}"
    return con.execute(consulta).fetchall()


def sumar_precio_duckdb(con: duckdb.DuckDBPyConnection) -> Decimal:
    valor = con.execute(f"SELECT sum(precio) FROM {ESQUEMA}.hechos_ventas").fetchone()[0]
    return Decimal(str(valor)).quantize(Decimal("0.01"))


def main() -> int:
    inicio = time.time()

    # ------------------------------------------------------------------ #
    # 1. Leer y validar DATABASE_URL (sin exponerla nunca)
    # ------------------------------------------------------------------ #
    if not RUTA_ENV.exists():
        log(f"ERROR: no existe el archivo .env en {RUTA_ENV}.")
        log("Cree el archivo con la variable DATABASE_URL antes de publicar.")
        return 2

    load_dotenv(dotenv_path=RUTA_ENV, override=False)
    url = (os.getenv("DATABASE_URL") or "").strip()

    if not url:
        log("ERROR: la variable DATABASE_URL no existe o esta vacia en .env.")
        log("Complete DATABASE_URL con la cadena de conexion de Supabase.")
        return 2
    if MARCADOR_PLACEHOLDER in url:
        log("ERROR: DATABASE_URL todavia contiene el marcador PEGUE_AQUI_SU_CADENA.")
        log("Reemplace el marcador por la cadena real de Supabase en .env.")
        return 2
    if urlparse(url).scheme not in ("postgres", "postgresql"):
        log("ERROR: DATABASE_URL no parece una cadena PostgreSQL (esquema invalido).")
        log("Debe comenzar con postgresql:// o postgres://.")
        return 2

    dsn = url
    if "sslmode=" not in dsn:
        separador = "&" if "?" in dsn else "?"
        dsn = f"{dsn}{separador}sslmode=require"
    if "connect_timeout=" not in dsn:
        separador = "&" if "?" in dsn else "?"
        dsn = f"{dsn}{separador}connect_timeout=30"

    destino = describir_destino(url)
    log("=" * 68)
    log("PUBLICACION DEL MODELO ESTRELLA EN SUPABASE / POSTGRESQL")
    log(f"Destino: {destino}")
    log(f"Origen : {RAIZ / 'olist.duckdb'} (solo lectura, esquema estrella)")
    log("=" * 68)

    # ------------------------------------------------------------------ #
    # 2. Abrir origen (DuckDB, solo lectura) y destino (PostgreSQL)
    # ------------------------------------------------------------------ #
    con_duck = None
    con_pg = None
    try:
        con_duck = duckdb.connect(str(RUTA_DUCKDB), read_only=True)
        conteos_duck = {}
        for tabla in TABLAS:
            conteos_duck[tabla["nombre"]] = con_duck.execute(
                f"SELECT count(*) FROM {ESQUEMA}.{tabla['nombre']}"
            ).fetchone()[0]
        suma_duck = sumar_precio_duckdb(con_duck)

        log("Conteos locales leidos de DuckDB:")
        for tabla in TABLAS:
            log(f"  - {tabla['nombre']:<15} {conteos_duck[tabla['nombre']]:>8,} filas")
        log(f"  - suma(precio) hechos_ventas: {suma_duck}")
        log("")

        con_pg = psycopg2.connect(dsn)
        con_pg.autocommit = False
        cur = con_pg.cursor()
        # Evita que un timeout del plan gratuito corte una carga larga.
        cur.execute("SET statement_timeout = '600s'")
        cur.execute("SET idle_in_transaction_session_timeout = '600s'")

        # ------------------------------------------------------------------ #
        # 3. Esquema de destino (solo estrella)
        # ------------------------------------------------------------------ #
        cur.execute(f"CREATE SCHEMA IF NOT EXISTS {ESQUEMA}")
        log(f"Esquema '{ESQUEMA}' verificado en el destino.")
        log("")

        # ------------------------------------------------------------------ #
        # 4. Publicar cada tabla dentro de una transaccion global
        # ------------------------------------------------------------------ #
        for tabla in TABLAS:
            nombre = tabla["nombre"]
            columnas = tabla["columnas"]
            total = conteos_duck[nombre]
            inicio_tabla = time.time()

            log(f"[{nombre}]")
            cur.execute(f"DROP TABLE IF EXISTS {ESQUEMA}.{nombre}")
            cur.execute(tabla["ddl"].format(esquema=ESQUEMA))
            log(f"  tabla recreada ({len(columnas)} columnas)")

            filas = preparar_filas(leer_tabla_duckdb(con_duck, tabla))
            if len(filas) != total:
                raise RuntimeError(
                    f"{nombre}: DuckDB devolvio {len(filas)} filas, se esperaban {total}"
                )

            sentencia = (
                f"INSERT INTO {ESQUEMA}.{nombre} ({', '.join(columnas)}) VALUES %s"
            )
            insertadas = 0
            for posicion in range(0, len(filas), LOTE):
                bloque = filas[posicion : posicion + LOTE]
                extras.execute_values(cur, sentencia, bloque, page_size=LOTE)
                insertadas += len(bloque)
                porcentaje = (insertadas / total * 100) if total else 100.0
                log(
                    f"  {insertadas:>8,}/{total:,} filas ({porcentaje:5.1f}%) "
                    f"- lote {posicion // LOTE + 1}"
                )

            duracion = time.time() - inicio_tabla
            log(f"  completada en {duracion:.1f} s")
            log("")

        # ------------------------------------------------------------------ #
        # 5. Indices sobre hechos_ventas
        # ------------------------------------------------------------------ #
        log("[indices de hechos_ventas]")
        for nombre_indice, columna in INDICES_HECHOS:
            cur.execute(
                f"CREATE INDEX IF NOT EXISTS {nombre_indice} "
                f"ON {ESQUEMA}.hechos_ventas ({columna})"
            )
            log(f"  creado: {nombre_indice} ({columna})")

        con_pg.commit()
        log("")
        log("COMMIT aplicado: publicacion completa en una sola transaccion.")
        log("")

        # ------------------------------------------------------------------ #
        # 6. Verificacion final: DuckDB contra Supabase
        # ------------------------------------------------------------------ #
        log("=" * 68)
        log("VERIFICACION DUCKDB vs SUPABASE")
        log("=" * 68)
        log(f"{'tabla':<16}{'DuckDB':>12}{'Supabase':>12}  coincide")
        todo_ok = True
        for tabla in TABLAS:
            nombre = tabla["nombre"]
            cur.execute(f"SELECT count(*) FROM {ESQUEMA}.{nombre}")
            conteo_pg = cur.fetchone()[0]
            coincide = conteo_pg == conteos_duck[nombre]
            todo_ok = todo_ok and coincide
            log(
                f"{nombre:<16}{conteos_duck[nombre]:>12,}{conteo_pg:>12,}"
                f"  {'SI' if coincide else 'NO'}"
            )

        cur.execute(f"SELECT sum(precio) FROM {ESQUEMA}.hechos_ventas")
        valor_pg = cur.fetchone()[0]
        suma_pg = Decimal(str(valor_pg)).quantize(Decimal("0.01"))
        coincide_suma = suma_pg == suma_duck
        todo_ok = todo_ok and coincide_suma
        log("")
        log(f"suma(precio) DuckDB  : {suma_duck}")
        log(f"suma(precio) Supabase: {suma_pg}")
        log(f"coincide: {'SI' if coincide_suma else 'NO'}")
        if not coincide_suma:
            log(f"diferencia: {suma_pg - suma_duck}")

        # Confirmacion de que no se creo nada en public.
        cur.execute(
            """
            SELECT count(*) FROM information_schema.tables
            WHERE table_schema = 'public' AND table_type = 'BASE TABLE'
            """
        )
        tablas_public = cur.fetchone()[0]
        log("")
        log(f"tablas en el esquema public: {tablas_public} (no se creo ninguna)")

        cur.close()

        duracion_total = time.time() - inicio
        log("")
        if todo_ok:
            log(f"RESULTADO: publicacion correcta. Duracion total {duracion_total:.1f} s.")
            return 0
        log(f"RESULTADO: FALLO la verificacion. Duracion total {duracion_total:.1f} s.")
        return 1

    except psycopg2.Error as error:
        if con_pg is not None:
            try:
                con_pg.rollback()
                log("Rollback ejecutado: no se dejo ninguna tabla a medias.")
            except psycopg2.Error:
                pass
        mensaje = redactar(str(error).strip(), url)
        log("")
        log("ERROR de PostgreSQL/psycopg2:")
        log(mensaje)
        log("")
        log("La publicacion se detuvo. No se expuso la cadena de conexion.")
        return 1
    except Exception as error:  # noqa: BLE001
        if con_pg is not None:
            try:
                con_pg.rollback()
                log("Rollback ejecutado: no se dejo ninguna tabla a medias.")
            except psycopg2.Error:
                pass
        mensaje = redactar(str(error).strip(), url)
        log("")
        log("ERROR inesperado durante la publicacion:")
        log(mensaje)
        return 1
    finally:
        if con_duck is not None:
            con_duck.close()
        if con_pg is not None:
            con_pg.close()


if __name__ == "__main__":
    sys.exit(main())
