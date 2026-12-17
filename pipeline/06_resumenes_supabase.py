"""Etapa 6 — Crear las tablas resumen del tablero en Supabase (PostgreSQL).

Lee solo del esquema `estrella` ya publicado y crea/actualiza tablas resumen
en el mismo esquema, agrupadas por anio, mes, estado y las dimensiones de cada
pregunta de negocio. No modifica `hechos_ventas` ni las dimensiones, ni toca
`crudo`, `limpio`, `public` o `.env`.

Re-ejecutable: cada tabla resumen se elimina y se vuelve a crear dentro de una
unica transaccion; si algo falla se hace rollback y no queda nada a medias.

Uso:  uv run python pipeline/06_resumenes_supabase.py

Seguridad: nunca se imprime la cadena de conexion, el usuario ni la contrasena.
"""

from __future__ import annotations

import os
import sys
import time
from pathlib import Path
from urllib.parse import unquote, urlparse

import psycopg2
from dotenv import load_dotenv

RAIZ = Path(__file__).resolve().parents[1]
RUTA_ENV = RAIZ / ".env"
ESQUEMA = "estrella"
MARCADOR_PLACEHOLDER = "PEGUE_AQUI_SU_CADENA"

# --------------------------------------------------------------------------- #
# Utilidades
# --------------------------------------------------------------------------- #


def log(mensaje: str = "") -> None:
    print(mensaje, flush=True)


def _leer_dsn() -> str:
    load_dotenv(RUTA_ENV, override=False)
    valor = (os.environ.get("DATABASE_URL") or "").strip()
    if not valor or MARCADOR_PLACEHOLDER.lower() in valor.lower():
        raise RuntimeError("Falta configurar DATABASE_URL en el archivo .env de la raiz.")
    if "sslmode=" not in valor.lower():
        valor += ("&" if "?" in valor else "?") + "sslmode=require"
    return valor


def _redactar(mensaje: str, url: str) -> str:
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


# --------------------------------------------------------------------------- #
# Definicion de las tablas resumen
# --------------------------------------------------------------------------- #
# Cada elemento: nombre, DDL de creacion, SELECT que la llena y lista de
# indices (nombre, definicion). El orden de creacion es independiente.

TABLAS_RESUMEN = [
    {
        "nombre": "resumen_indicadores",
        "descripcion": "Indicadores por cada combinacion de filtros (anio y estado; NULL = Todos).",
        "ddl": """
            CREATE TABLE {esquema}.resumen_indicadores (
                anio                       INTEGER,
                estado                     TEXT,
                ventas                     NUMERIC NOT NULL,
                flete                      NUMERIC NOT NULL,
                pedidos                    BIGINT NOT NULL,
                clientes                   BIGINT NOT NULL,
                calificacion_promedio      NUMERIC,
                porcentaje_entrega_tardia  NUMERIC
            )
        """,
        "sql": """
            WITH anios AS (
                SELECT DISTINCT extract(year FROM fecha_compra)::integer AS anio
                FROM estrella.hechos_ventas
            ),
            estados AS (
                SELECT DISTINCT estado
                FROM estrella.dim_cliente
                WHERE estado IS NOT NULL AND btrim(estado) <> ''
            ),
            combos AS (
                SELECT a.anio, e.estado
                FROM anios a CROSS JOIN estados e
                UNION ALL
                SELECT a.anio, NULL::text FROM anios a
                UNION ALL
                SELECT NULL::integer, e.estado FROM estados e
                UNION ALL
                SELECT NULL::integer, NULL::text
            ),
            pedidos AS (
                SELECT
                    h.id_pedido,
                    extract(year FROM h.fecha_compra)::integer AS anio,
                    c.estado,
                    min(c.id_cliente_unico) AS id_cliente_unico,
                    sum(h.precio) AS ventas,
                    sum(h.flete) AS flete
                FROM estrella.hechos_ventas h
                JOIN estrella.dim_cliente c ON c.id_cliente = h.id_cliente
                GROUP BY h.id_pedido, extract(year FROM h.fecha_compra)::integer, c.estado
            ),
            base AS (
                SELECT
                    p.anio,
                    p.estado,
                    p.id_cliente_unico,
                    p.ventas,
                    p.flete,
                    dp.calificacion,
                    dp.dias_entrega,
                    dp.entrega_tardia
                FROM pedidos p
                LEFT JOIN estrella.dim_pedido dp ON dp.id_pedido = p.id_pedido
            ),
            agregado AS (
                SELECT
                    anio,
                    estado,
                    count(*) AS pedidos,
                    count(DISTINCT id_cliente_unico) AS clientes,
                    sum(ventas) AS ventas,
                    sum(flete) AS flete,
                    avg(calificacion) AS calificacion_promedio,
                    count(*) FILTER (WHERE entrega_tardia AND dias_entrega IS NOT NULL) * 100.0
                        / NULLIF(count(dias_entrega), 0) AS porcentaje_entrega_tardia
                FROM base
                GROUP BY GROUPING SETS ((anio, estado), (anio), (estado), ())
            )
            SELECT
                c.anio,
                c.estado,
                coalesce(a.ventas, 0)::numeric AS ventas,
                coalesce(a.flete, 0)::numeric AS flete,
                coalesce(a.pedidos, 0)::bigint AS pedidos,
                coalesce(a.clientes, 0)::bigint AS clientes,
                a.calificacion_promedio::numeric AS calificacion_promedio,
                a.porcentaje_entrega_tardia::numeric AS porcentaje_entrega_tardia
            FROM combos c
            LEFT JOIN agregado a
              ON a.anio IS NOT DISTINCT FROM c.anio
             AND a.estado IS NOT DISTINCT FROM c.estado
        """,
        "indices": [
            ("idx_resumen_indicadores_anio_estado", "(anio, estado)"),
        ],
    },
    {
        "nombre": "resumen_ventas_mes",
        "descripcion": "Ventas y pedidos distintos por anio, mes y estado del cliente.",
        "ddl": """
            CREATE TABLE {esquema}.resumen_ventas_mes (
                anio    INTEGER NOT NULL,
                mes     INTEGER NOT NULL,
                estado  TEXT NOT NULL,
                ventas  NUMERIC NOT NULL,
                pedidos BIGINT NOT NULL,
                PRIMARY KEY (anio, mes, estado)
            )
        """,
        "sql": """
            SELECT
                extract(year FROM h.fecha_compra)::integer AS anio,
                extract(month FROM h.fecha_compra)::integer AS mes,
                c.estado,
                sum(h.precio) AS ventas,
                count(DISTINCT h.id_pedido) AS pedidos
            FROM estrella.hechos_ventas h
            JOIN estrella.dim_cliente c ON c.id_cliente = h.id_cliente
            GROUP BY 1, 2, 3
        """,
        "indices": [
            ("idx_resumen_ventas_mes_anio_estado", "(anio, estado)"),
            ("idx_resumen_ventas_mes_estado", "(estado)"),
        ],
    },
    {
        "nombre": "resumen_categorias",
        "descripcion": "Ventas por anio, estado del cliente y categoria de producto.",
        "ddl": """
            CREATE TABLE {esquema}.resumen_categorias (
                anio      INTEGER NOT NULL,
                estado    TEXT NOT NULL,
                categoria TEXT NOT NULL,
                ventas    NUMERIC NOT NULL,
                PRIMARY KEY (anio, estado, categoria)
            )
        """,
        "sql": """
            SELECT
                extract(year FROM h.fecha_compra)::integer AS anio,
                c.estado,
                coalesce(
                    nullif(btrim(pr.categoria_ingles), ''),
                    nullif(btrim(pr.categoria), ''),
                    'sin_categoria'
                ) AS categoria,
                sum(h.precio) AS ventas
            FROM estrella.hechos_ventas h
            JOIN estrella.dim_cliente c ON c.id_cliente = h.id_cliente
            JOIN estrella.dim_producto pr ON pr.id_producto = h.id_producto
            GROUP BY 1, 2, 3
        """,
        "indices": [
            ("idx_resumen_categorias_anio_estado", "(anio, estado)"),
            ("idx_resumen_categorias_categoria", "(categoria)"),
        ],
    },
    {
        "nombre": "resumen_estados",
        "descripcion": "Clientes distintos y ventas por estado; incluye fila de todos los anios (anio NULL).",
        "ddl": """
            CREATE TABLE {esquema}.resumen_estados (
                anio     INTEGER,
                estado   TEXT NOT NULL,
                clientes BIGINT NOT NULL,
                ventas   NUMERIC NOT NULL
            )
        """,
        "sql": """
            WITH pedidos AS (
                SELECT
                    h.id_pedido,
                    extract(year FROM h.fecha_compra)::integer AS anio,
                    c.estado,
                    min(c.id_cliente_unico) AS id_cliente_unico,
                    sum(h.precio) AS ventas
                FROM estrella.hechos_ventas h
                JOIN estrella.dim_cliente c ON c.id_cliente = h.id_cliente
                GROUP BY h.id_pedido, extract(year FROM h.fecha_compra)::integer, c.estado
            )
            SELECT
                anio,
                estado,
                count(DISTINCT id_cliente_unico) AS clientes,
                sum(ventas) AS ventas
            FROM pedidos
            GROUP BY GROUPING SETS ((anio, estado), (estado))
        """,
        "indices": [
            ("idx_resumen_estados_anio_estado", "(anio, estado)"),
            ("idx_resumen_estados_estado", "(estado)"),
        ],
    },
    {
        "nombre": "resumen_pagos",
        "descripcion": "Pedidos por anio, estado del cliente y tipo de pago (universo con items).",
        "ddl": """
            CREATE TABLE {esquema}.resumen_pagos (
                anio      INTEGER NOT NULL,
                estado    TEXT NOT NULL,
                tipo_pago TEXT NOT NULL,
                pedidos   BIGINT NOT NULL,
                PRIMARY KEY (anio, estado, tipo_pago)
            )
        """,
        "sql": """
            WITH pedidos AS (
                SELECT DISTINCT
                    h.id_pedido,
                    extract(year FROM h.fecha_compra)::integer AS anio,
                    c.estado,
                    p.tipo_pago_principal AS tipo_pago
                FROM estrella.hechos_ventas h
                JOIN estrella.dim_cliente c ON c.id_cliente = h.id_cliente
                JOIN estrella.dim_pedido p ON p.id_pedido = h.id_pedido
                WHERE p.tipo_pago_principal IS NOT NULL
            )
            SELECT anio, estado, tipo_pago, count(*) AS pedidos
            FROM pedidos
            GROUP BY 1, 2, 3
        """,
        "indices": [
            ("idx_resumen_pagos_anio_estado", "(anio, estado)"),
            ("idx_resumen_pagos_tipo_pago", "(tipo_pago)"),
        ],
    },
    {
        "nombre": "resumen_pagos_todos",
        "descripcion": "Pedidos por tipo de pago sobre todos los pedidos con pago (incluye pedidos sin items).",
        "ddl": """
            CREATE TABLE {esquema}.resumen_pagos_todos (
                tipo_pago TEXT PRIMARY KEY,
                pedidos   BIGINT NOT NULL
            )
        """,
        "sql": """
            SELECT
                tipo_pago_principal AS tipo_pago,
                count(*) AS pedidos
            FROM estrella.dim_pedido
            WHERE tipo_pago_principal IS NOT NULL
            GROUP BY tipo_pago_principal
        """,
        "indices": [
            ("idx_resumen_pagos_todos_tipo_pago", "(tipo_pago)"),
        ],
    },
    {
        "nombre": "resumen_entrega_mes",
        "descripcion": "Componentes aditivos de entrega por anio, mes y estado del cliente.",
        "ddl": """
            CREATE TABLE {esquema}.resumen_entrega_mes (
                anio             INTEGER NOT NULL,
                mes              INTEGER NOT NULL,
                estado           TEXT NOT NULL,
                pedidos_medidos  BIGINT NOT NULL,
                suma_dias        BIGINT NOT NULL,
                pedidos_tardios  BIGINT NOT NULL,
                PRIMARY KEY (anio, mes, estado)
            )
        """,
        "sql": """
            WITH pedidos AS (
                SELECT DISTINCT h.id_pedido, h.fecha_compra, c.estado
                FROM estrella.hechos_ventas h
                JOIN estrella.dim_cliente c ON c.id_cliente = h.id_cliente
            )
            SELECT
                extract(year FROM pf.fecha_compra)::integer AS anio,
                extract(month FROM pf.fecha_compra)::integer AS mes,
                pf.estado,
                count(p.dias_entrega) AS pedidos_medidos,
                coalesce(sum(p.dias_entrega), 0)::bigint AS suma_dias,
                count(*) FILTER (
                    WHERE p.entrega_tardia AND p.dias_entrega IS NOT NULL
                ) AS pedidos_tardios
            FROM pedidos pf
            JOIN estrella.dim_pedido p ON p.id_pedido = pf.id_pedido
            GROUP BY 1, 2, 3
        """,
        "indices": [
            ("idx_resumen_entrega_mes_anio_estado", "(anio, estado)"),
            ("idx_resumen_entrega_mes_estado", "(estado)"),
        ],
    },
    {
        "nombre": "resumen_satisfaccion",
        "descripcion": "Distribucion de calificacion y promedios por cada combinacion de filtros.",
        "ddl": """
            CREATE TABLE {esquema}.resumen_satisfaccion (
                anio               INTEGER,
                estado             TEXT,
                c1                 BIGINT NOT NULL,
                c2                 BIGINT NOT NULL,
                c3                 BIGINT NOT NULL,
                c4                 BIGINT NOT NULL,
                c5                 BIGINT NOT NULL,
                con_calificacion   BIGINT NOT NULL,
                promedio           NUMERIC,
                promedio_a_tiempo  NUMERIC,
                promedio_tardio    NUMERIC
            )
        """,
        "sql": """
            WITH anios AS (
                SELECT DISTINCT extract(year FROM fecha_compra)::integer AS anio
                FROM estrella.hechos_ventas
            ),
            estados AS (
                SELECT DISTINCT estado
                FROM estrella.dim_cliente
                WHERE estado IS NOT NULL AND btrim(estado) <> ''
            ),
            combos AS (
                SELECT a.anio, e.estado
                FROM anios a CROSS JOIN estados e
                UNION ALL
                SELECT a.anio, NULL::text FROM anios a
                UNION ALL
                SELECT NULL::integer, e.estado FROM estados e
                UNION ALL
                SELECT NULL::integer, NULL::text
            ),
            pedidos AS (
                SELECT DISTINCT
                    h.id_pedido,
                    extract(year FROM h.fecha_compra)::integer AS anio,
                    c.estado
                FROM estrella.hechos_ventas h
                JOIN estrella.dim_cliente c ON c.id_cliente = h.id_cliente
            ),
            base AS (
                SELECT
                    p.anio,
                    p.estado,
                    dp.calificacion,
                    dp.entrega_tardia
                FROM pedidos p
                LEFT JOIN estrella.dim_pedido dp ON dp.id_pedido = p.id_pedido
            ),
            agregado AS (
                SELECT
                    anio,
                    estado,
                    count(*) FILTER (WHERE calificacion = 1) AS c1,
                    count(*) FILTER (WHERE calificacion = 2) AS c2,
                    count(*) FILTER (WHERE calificacion = 3) AS c3,
                    count(*) FILTER (WHERE calificacion = 4) AS c4,
                    count(*) FILTER (WHERE calificacion = 5) AS c5,
                    count(calificacion) AS con_calificacion,
                    avg(calificacion) AS promedio,
                    avg(calificacion) FILTER (WHERE entrega_tardia = false) AS promedio_a_tiempo,
                    avg(calificacion) FILTER (WHERE entrega_tardia = true) AS promedio_tardio
                FROM base
                GROUP BY GROUPING SETS ((anio, estado), (anio), (estado), ())
            )
            SELECT
                c.anio,
                c.estado,
                coalesce(a.c1, 0)::bigint AS c1,
                coalesce(a.c2, 0)::bigint AS c2,
                coalesce(a.c3, 0)::bigint AS c3,
                coalesce(a.c4, 0)::bigint AS c4,
                coalesce(a.c5, 0)::bigint AS c5,
                coalesce(a.con_calificacion, 0)::bigint AS con_calificacion,
                a.promedio::numeric AS promedio,
                a.promedio_a_tiempo::numeric AS promedio_a_tiempo,
                a.promedio_tardio::numeric AS promedio_tardio
            FROM combos c
            LEFT JOIN agregado a
              ON a.anio IS NOT DISTINCT FROM c.anio
             AND a.estado IS NOT DISTINCT FROM c.estado
        """,
        "indices": [
            ("idx_resumen_satisfaccion_anio_estado", "(anio, estado)"),
        ],
    },
    {
        "nombre": "resumen_vendedores",
        "descripcion": "Ventas y pedidos distintos por anio, estado del cliente y vendedor.",
        "ddl": """
            CREATE TABLE {esquema}.resumen_vendedores (
                anio        INTEGER NOT NULL,
                estado      TEXT NOT NULL,
                id_vendedor TEXT NOT NULL,
                ventas      NUMERIC NOT NULL,
                pedidos     BIGINT NOT NULL,
                PRIMARY KEY (anio, estado, id_vendedor)
            )
        """,
        "sql": """
            SELECT
                extract(year FROM h.fecha_compra)::integer AS anio,
                c.estado,
                h.id_vendedor,
                sum(h.precio) AS ventas,
                count(DISTINCT h.id_pedido) AS pedidos
            FROM estrella.hechos_ventas h
            JOIN estrella.dim_cliente c ON c.id_cliente = h.id_cliente
            GROUP BY 1, 2, 3
        """,
        "indices": [
            ("idx_resumen_vendedores_anio_estado", "(anio, estado, id_vendedor)"),
            ("idx_resumen_vendedores_estado", "(estado)"),
            ("idx_resumen_vendedores_id_vendedor", "(id_vendedor)"),
        ],
    },
]


# --------------------------------------------------------------------------- #
# Ejecucion
# --------------------------------------------------------------------------- #


def crear_resumenes() -> None:
    url = _leer_dsn()
    inicio_total = time.perf_counter()
    conexion = None
    try:
        conexion = psycopg2.connect(url, connect_timeout=15)
        conexion.autocommit = False
        with conexion.cursor() as cursor:
            cursor.execute("SET LOCAL statement_timeout = '180000'")
            for tabla in TABLAS_RESUMEN:
                nombre = tabla["nombre"]
                inicio = time.perf_counter()
                cursor.execute(f"DROP TABLE IF EXISTS {ESQUEMA}.{nombre}")
                cursor.execute(tabla["ddl"].format(esquema=ESQUEMA))
                cursor.execute(f"INSERT INTO {ESQUEMA}.{nombre} {tabla['sql']}")
                insertadas = cursor.rowcount
                for indice, definicion in tabla["indices"]:
                    cursor.execute(
                        f"CREATE INDEX {indice} ON {ESQUEMA}.{nombre} {definicion}"
                    )
                duracion = time.perf_counter() - inicio
                log(
                    f"{nombre}: {insertadas} filas, "
                    f"{len(tabla['indices'])} indice(s), {duracion:.2f} s"
                )
        conexion.commit()
        log(
            f"Listo: {len(TABLAS_RESUMEN)} tablas resumen actualizadas en "
            f"{time.perf_counter() - inicio_total:.1f} s."
        )
    except Exception as exc:  # redactar siempre antes de mostrar
        if conexion is not None:
            try:
                conexion.rollback()
            except Exception:
                pass
        raise SystemExit(f"ERROR al crear resumenes: {_redactar(str(exc), url)}") from None
    finally:
        if conexion is not None:
            try:
                conexion.close()
            except Exception:
                pass


def main() -> None:
    crear_resumenes()


if __name__ == "__main__":
    main()
