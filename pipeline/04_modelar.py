"""Etapa 4 - Modelador.

Construye el esquema `estrella` de olist.duckdb leyendo UNICAMENTE el esquema
`limpio`. Nunca escribe en `limpio` ni en `crudo`, y nunca toca Insumos/.

Modelo:
  - dim_cliente   : una fila por id_cliente.
  - dim_producto  : una fila por id_producto.
  - dim_vendedor  : una fila por id_vendedor.
  - dim_fecha     : una fila por dia del calendario entre la primera y la
                    ultima fecha_compra de limpio.pedidos.
  - dim_pedido    : una fila por TODOS los id_pedido (pago y resena
                    agregados a grano de pedido con LEFT JOIN).
  - hechos_ventas : una fila por cada fila de limpio.items (grano producto
                    dentro de pedido). No se une nada que pueda multiplicar
                    filas: pedidos es 1:1 por id_pedido.

Convencion de `dim_fecha.dia_semana`: entero ISO, 1 = lunes ... 7 = domingo
(funcion isodow de DuckDB).

Uso: uv run python pipeline/04_modelar.py
"""

from __future__ import annotations

import json
import sys
from datetime import date
from decimal import Decimal
from pathlib import Path

import duckdb

RAIZ = Path(__file__).resolve().parent.parent
RUTA_BD = RAIZ / "olist.duckdb"
RUTA_METRICAS = RAIZ / "reportes" / "_metricas_estrella.json"

TABLAS_CRUDO = [
    "pedidos",
    "clientes",
    "items",
    "pagos",
    "resenas",
    "productos",
    "vendedores",
    "traduccion",
]
TABLAS_LIMPIO = [
    "pedidos",
    "clientes",
    "items",
    "pagos",
    "resenas",
    "productos",
    "vendedores",
    "traduccion",
]
TABLAS_ESTRELLA = [
    "dim_cliente",
    "dim_producto",
    "dim_vendedor",
    "dim_fecha",
    "dim_pedido",
    "hechos_ventas",
]

SQL_CREAR: dict[str, str] = {
    # ------------------------------------------------------------ dim_cliente
    "dim_cliente": """
        CREATE OR REPLACE TABLE estrella.dim_cliente AS
        SELECT
            id_cliente,
            id_cliente_unico,
            ciudad,
            estado
        FROM limpio.clientes
    """,
    # ----------------------------------------------------------- dim_producto
    # peso_gramos se guarda como texto en limpio (32.951 valores, 2 vacios).
    # Se convierte a INTEGER: la celda vacia queda NULL.
    "dim_producto": """
        CREATE OR REPLACE TABLE estrella.dim_producto AS
        SELECT
            id_producto,
            categoria,
            categoria_ingles,
            TRY_CAST(NULLIF(trim(peso_gramos), '') AS INTEGER) AS peso_gramos
        FROM limpio.productos
    """,
    # ---------------------------------------------------------- dim_vendedor
    "dim_vendedor": """
        CREATE OR REPLACE TABLE estrella.dim_vendedor AS
        SELECT
            id_vendedor,
            ciudad,
            estado
        FROM limpio.vendedores
    """,
    # ------------------------------------------------------------- dim_fecha
    # Un dia por cada fecha del calendario entre la primera y la ultima compra.
    # dia_semana: ISO 8601, 1 = lunes ... 7 = domingo.
    "dim_fecha": """
        CREATE OR REPLACE TABLE estrella.dim_fecha AS
        WITH rango AS (
            SELECT
                min(fecha_compra)::DATE AS inicio,
                max(fecha_compra)::DATE AS fin
            FROM limpio.pedidos
        )
        SELECT
            d::DATE        AS fecha,
            year(d::DATE)  AS anio,
            quarter(d::DATE) AS trimestre,
            month(d::DATE) AS mes,
            day(d::DATE)   AS dia,
            isodow(d::DATE) AS dia_semana
        FROM rango,
             UNNEST(generate_series(rango.inicio, rango.fin, INTERVAL 1 DAY)) AS t(d)
    """,
    # ------------------------------------------------------------ dim_pedido
    # Una fila por cada pedido. Pagos y resenas ya estan a grano de pedido en
    # limpio; los LEFT JOIN no multiplican filas y conservan los pedidos sin
    # pago (1) y sin resena (768).
    "dim_pedido": """
        CREATE OR REPLACE TABLE estrella.dim_pedido AS
        SELECT
            p.id_pedido,
            p.estado,
            pg.tipo_pago_principal,
            coalesce(pg.total_pagado, CAST(0 AS DECIMAL(12,2))) AS total_pagado,
            coalesce(pg.n_pagos, 0)                             AS n_pagos,
            r.calificacion,
            CAST(date_diff('day', p.fecha_compra::DATE, p.fecha_entrega::DATE) AS INTEGER)
                AS dias_entrega,
            (
                p.fecha_entrega IS NOT NULL
                AND p.fecha_estimada IS NOT NULL
                AND p.fecha_entrega::DATE > p.fecha_estimada::DATE
            ) AS entrega_tardia,
            p.fecha_inconsistente
        FROM limpio.pedidos p
        LEFT JOIN limpio.pagos pg
               ON pg.id_pedido = p.id_pedido
        LEFT JOIN limpio.resenas r
               ON r.id_pedido = p.id_pedido
    """,
    # --------------------------------------------------------- hechos_ventas
    # Grano: una fila por cada fila de limpio.items (producto dentro de pedido).
    # limpio.pedidos es 1:1 por id_pedido, asi que el join no multiplica filas.
    "hechos_ventas": """
        CREATE OR REPLACE TABLE estrella.hechos_ventas AS
        SELECT
            i.id_pedido,
            i.numero_item,
            p.id_cliente,
            i.id_producto,
            i.id_vendedor,
            p.fecha_compra::DATE                                AS fecha_compra,
            i.precio,
            i.flete,
            CAST(i.precio + i.flete AS DECIMAL(12,2))            AS total
        FROM limpio.items i
        JOIN limpio.pedidos p
          ON p.id_pedido = i.id_pedido
    """,
}

# Claves de cada dimension: (tabla, expresion de la clave, etiqueta)
CLAVES_DIMENSION = [
    ("dim_cliente", "id_cliente", "id_cliente"),
    ("dim_producto", "id_producto", "id_producto"),
    ("dim_vendedor", "id_vendedor", "id_vendedor"),
    ("dim_fecha", "fecha", "fecha"),
    ("dim_pedido", "id_pedido", "id_pedido"),
]


def contar(con: duckdb.DuckDBPyConnection, tabla: str, esquema: str) -> int:
    return int(con.execute(f"SELECT count(*) FROM {esquema}.{tabla}").fetchone()[0])


def foto_esquema(con: duckdb.DuckDBPyConnection, esquema: str, tablas: list[str]) -> dict:
    """Huella (filas y columnas) para comprobar que el esquema no cambio."""
    foto = {}
    for tabla in tablas:
        filas = contar(con, tabla, esquema)
        columnas = con.execute(
            "SELECT count(*) FROM information_schema.columns "
            "WHERE table_schema = ? AND table_name = ?",
            [esquema, tabla],
        ).fetchone()[0]
        foto[tabla] = {"filas": filas, "columnas": int(columnas)}
    return foto


def comprobar_origen() -> None:
    """Ninguna consulta de este script puede leer del esquema crudo."""
    sospechosas = [
        nombre for nombre, sql in SQL_CREAR.items() if "crudo." in sql.lower()
    ]
    if sospechosas:
        raise RuntimeError(
            "El modelador solo puede leer de limpio; estas sentencias citan crudo: "
            + ", ".join(sospechosas)
        )


def construir(con: duckdb.DuckDBPyConnection) -> None:
    comprobar_origen()
    # Se reconstruye el esquema completo dentro de una transaccion: si algo
    # falla, la base conserva el esquema estrella anterior.
    con.execute("BEGIN TRANSACTION")
    try:
        con.execute("DROP SCHEMA IF EXISTS estrella CASCADE")
        con.execute("CREATE SCHEMA estrella")
        for tabla in TABLAS_ESTRELLA:
            con.execute(SQL_CREAR[tabla])
            print(f"  estrella.{tabla:<14} {contar(con, tabla, 'estrella'):>7} filas")
        # Documentacion del modelo dentro de la propia base.
        comentarios = [
            "COMMENT ON TABLE estrella.hechos_ventas IS "
            "'Grano: una fila por producto dentro de pedido (id_pedido, numero_item).'",
            "COMMENT ON TABLE estrella.dim_fecha IS "
            "'Un dia por cada fecha del calendario entre la primera y la ultima compra.'",
            "COMMENT ON COLUMN estrella.dim_fecha.dia_semana IS "
            "'Dia de la semana ISO 8601: 1 = lunes, 2 = martes, ..., 7 = domingo.'",
            "COMMENT ON COLUMN estrella.dim_pedido.dias_entrega IS "
            "'Diferencia en dias entre fecha_compra y fecha_entrega; NULL si no hay entrega.'",
            "COMMENT ON COLUMN estrella.dim_pedido.entrega_tardia IS "
            "'Verdadero solo si hay entrega y es posterior a fecha_estimada; falso si no hay entrega.'",
            "COMMENT ON COLUMN estrella.dim_producto.peso_gramos IS "
            "'Peso en gramos convertido de texto; NULL en los productos sin dimensiones.'",
        ]
        for sql in comentarios:
            con.execute(sql)
        con.execute("COMMIT")
    except Exception:
        con.execute("ROLLBACK")
        raise


def medir(con: duckdb.DuckDBPyConnection) -> dict:
    uno = lambda sql: con.execute(sql).fetchone()[0]
    m: dict = {}

    # a) Filas de cada tabla del esquema estrella
    m["filas_estrella"] = {t: contar(con, t, "estrella") for t in TABLAS_ESTRELLA}

    # b) Comparacion con limpio.items
    filas_items = contar(con, "items", "limpio")
    filas_hechos = m["filas_estrella"]["hechos_ventas"]
    suma_precio_items = uno("SELECT sum(precio) FROM limpio.items")
    suma_precio_hechos = uno("SELECT sum(precio) FROM estrella.hechos_ventas")
    suma_flete_items = uno("SELECT sum(flete) FROM limpio.items")
    suma_flete_hechos = uno("SELECT sum(flete) FROM estrella.hechos_ventas")
    suma_total_hechos = uno("SELECT sum(total) FROM estrella.hechos_ventas")
    m["comparacion"] = {
        "filas_limpio_items": filas_items,
        "filas_hechos_ventas": filas_hechos,
        "diferencia_filas": filas_hechos - filas_items,
        "suma_precio_limpio": str(suma_precio_items),
        "suma_precio_hechos": str(suma_precio_hechos),
        "diferencia_precio": str(Decimal(suma_precio_hechos) - Decimal(suma_precio_items)),
        "suma_flete_limpio": str(suma_flete_items),
        "suma_flete_hechos": str(suma_flete_hechos),
        "diferencia_flete": str(Decimal(suma_flete_hechos) - Decimal(suma_flete_items)),
        "suma_total_hechos": str(suma_total_hechos),
    }

    # c) Filas huerfanas en la tabla de hechos (una consulta por dimension)
    m["huerfanos"] = {
        "cliente": int(
            uno(
                "SELECT count(*) FROM estrella.hechos_ventas h "
                "WHERE NOT EXISTS (SELECT 1 FROM estrella.dim_cliente d "
                "                  WHERE d.id_cliente = h.id_cliente)"
            )
        ),
        "producto": int(
            uno(
                "SELECT count(*) FROM estrella.hechos_ventas h "
                "WHERE NOT EXISTS (SELECT 1 FROM estrella.dim_producto d "
                "                  WHERE d.id_producto = h.id_producto)"
            )
        ),
        "vendedor": int(
            uno(
                "SELECT count(*) FROM estrella.hechos_ventas h "
                "WHERE NOT EXISTS (SELECT 1 FROM estrella.dim_vendedor d "
                "                  WHERE d.id_vendedor = h.id_vendedor)"
            )
        ),
        "fecha": int(
            uno(
                "SELECT count(*) FROM estrella.hechos_ventas h "
                "WHERE NOT EXISTS (SELECT 1 FROM estrella.dim_fecha d "
                "                  WHERE d.fecha = h.fecha_compra)"
            )
        ),
        "pedido": int(
            uno(
                "SELECT count(*) FROM estrella.hechos_ventas h "
                "WHERE NOT EXISTS (SELECT 1 FROM estrella.dim_pedido d "
                "                  WHERE d.id_pedido = h.id_pedido)"
            )
        ),
    }

    # d) Unicidad de las claves de cada dimension
    m["unicidad"] = {}
    for tabla, clave, etiqueta in CLAVES_DIMENSION:
        filas = contar(con, tabla, "estrella")
        distintas = int(uno(f"SELECT count(DISTINCT {clave}) FROM estrella.{tabla}"))
        nulos = int(uno(f"SELECT count(*) FROM estrella.{tabla} WHERE {clave} IS NULL"))
        m["unicidad"][tabla] = {
            "clave": etiqueta,
            "filas": filas,
            "claves_distintas": distintas,
            "claves_duplicadas": filas - distintas,
            "claves_nulas": nulos,
        }

    # Comprobaciones de negocio del modelo
    m["dim_fecha"] = {
        "inicio": str(uno("SELECT min(fecha) FROM estrella.dim_fecha")),
        "fin": str(uno("SELECT max(fecha) FROM estrella.dim_fecha")),
        "dias": int(uno("SELECT count(*) FROM estrella.dim_fecha")),
        "dia_semana_min": int(uno("SELECT min(dia_semana) FROM estrella.dim_fecha")),
        "dia_semana_max": int(uno("SELECT max(dia_semana) FROM estrella.dim_fecha")),
        "filas_hechos_fuera_de_rango": int(
            uno(
                "SELECT count(*) FROM estrella.hechos_ventas h "
                "WHERE h.fecha_compra < (SELECT min(fecha) FROM estrella.dim_fecha) "
                "   OR h.fecha_compra > (SELECT max(fecha) FROM estrella.dim_fecha)"
            )
        ),
    }

    m["controles_pedido"] = {
        "filas_limpio_pedidos": contar(con, "pedidos", "limpio"),
        "filas_dim_pedido": m["filas_estrella"]["dim_pedido"],
        "pedidos_sin_pago_en_limpio": int(
            uno(
                "SELECT count(*) FROM limpio.pedidos p WHERE NOT EXISTS "
                "(SELECT 1 FROM limpio.pagos g WHERE g.id_pedido = p.id_pedido)"
            )
        ),
        "pedidos_sin_pago_con_total_cero": int(
            uno(
                "SELECT count(*) FROM estrella.dim_pedido d WHERE NOT EXISTS "
                "(SELECT 1 FROM limpio.pagos g WHERE g.id_pedido = d.id_pedido) "
                "AND d.total_pagado = 0 AND d.n_pagos = 0 "
                "AND d.tipo_pago_principal IS NULL"
            )
        ),
        "pedidos_sin_resena_en_limpio": int(
            uno(
                "SELECT count(*) FROM limpio.pedidos p WHERE NOT EXISTS "
                "(SELECT 1 FROM limpio.resenas r WHERE r.id_pedido = p.id_pedido)"
            )
        ),
        "pedidos_sin_resena_con_calificacion_nula": int(
            uno(
                "SELECT count(*) FROM estrella.dim_pedido d WHERE NOT EXISTS "
                "(SELECT 1 FROM limpio.resenas r WHERE r.id_pedido = d.id_pedido) "
                "AND d.calificacion IS NULL"
            )
        ),
        "pedidos_con_entrega": int(
            uno("SELECT count(*) FROM limpio.pedidos WHERE fecha_entrega IS NOT NULL")
        ),
        "dias_entrega_nulos": int(
            uno("SELECT count(*) FROM estrella.dim_pedido WHERE dias_entrega IS NULL")
        ),
        "entrega_tardia_verdadera": int(
            uno("SELECT count(*) FROM estrella.dim_pedido WHERE entrega_tardia")
        ),
        "entrega_tardia_sin_entrega": int(
            uno(
                "SELECT count(*) FROM estrella.dim_pedido d "
                "JOIN limpio.pedidos p ON p.id_pedido = d.id_pedido "
                "WHERE p.fecha_entrega IS NULL AND d.entrega_tardia"
            )
        ),
        "dias_entrega_negativos": int(
            uno("SELECT count(*) FROM estrella.dim_pedido WHERE dias_entrega < 0")
        ),
        "fecha_inconsistente_verdadera": int(
            uno("SELECT count(*) FROM estrella.dim_pedido WHERE fecha_inconsistente")
        ),
    }

    m["controles_hechos"] = {
        "total_distinto_de_precio_mas_flete": int(
            uno(
                "SELECT count(*) FROM estrella.hechos_ventas "
                "WHERE total <> precio + flete"
            )
        ),
        "precio_nulo": int(
            uno("SELECT count(*) FROM estrella.hechos_ventas WHERE precio IS NULL")
        ),
        "flete_nulo": int(
            uno("SELECT count(*) FROM estrella.hechos_ventas WHERE flete IS NULL")
        ),
        "grano_duplicado": int(
            uno(
                "SELECT count(*) FROM ("
                "  SELECT id_pedido, numero_item FROM estrella.hechos_ventas "
                "  GROUP BY 1, 2 HAVING count(*) > 1)"
            )
        ),
        "filas_sin_pedido": int(
            uno("SELECT count(*) FROM estrella.hechos_ventas WHERE id_pedido IS NULL")
        ),
        "filas_sin_fecha": int(
            uno("SELECT count(*) FROM estrella.hechos_ventas WHERE fecha_compra IS NULL")
        ),
    }

    m["peso_gramos"] = {
        "productos": m["filas_estrella"]["dim_producto"],
        "con_peso": int(
            uno("SELECT count(peso_gramos) FROM estrella.dim_producto")
        ),
        "sin_peso": int(
            uno("SELECT count(*) FROM estrella.dim_producto WHERE peso_gramos IS NULL")
        ),
    }

    m["columnas_estrella"] = {
        t: [
            {"columna": r[0], "tipo": r[1]}
            for r in con.execute(
                "SELECT column_name, data_type FROM information_schema.columns "
                "WHERE table_schema = 'estrella' AND table_name = ? "
                "ORDER BY ordinal_position",
                [t],
            ).fetchall()
        ]
        for t in TABLAS_ESTRELLA
    }
    return m


def verificar(m: dict, foto_limpio_antes: dict, foto_limpio_despues: dict,
              foto_crudo_antes: dict, foto_crudo_despues: dict) -> None:
    errores: list[str] = []

    # Origen y esquemas intactos
    if foto_limpio_antes != foto_limpio_despues:
        errores.append(
            "El esquema limpio cambio durante la corrida: "
            f"antes={foto_limpio_antes} despues={foto_limpio_despues}"
        )
    if foto_crudo_antes != foto_crudo_despues:
        errores.append(
            "El esquema crudo cambio durante la corrida: "
            f"antes={foto_crudo_antes} despues={foto_crudo_despues}"
        )

    # Conteos esperados del modelo
    esperados = {
        "dim_cliente": foto_limpio_despues["clientes"]["filas"],
        "dim_producto": foto_limpio_despues["productos"]["filas"],
        "dim_vendedor": foto_limpio_despues["vendedores"]["filas"],
        "dim_pedido": foto_limpio_despues["pedidos"]["filas"],
        "hechos_ventas": foto_limpio_despues["items"]["filas"],
    }
    for tabla, esperado in esperados.items():
        obtenido = m["filas_estrella"][tabla]
        if obtenido != esperado:
            errores.append(f"{tabla}: se esperaban {esperado} filas, hay {obtenido}")

    # b) Filas y suma de precio
    comp = m["comparacion"]
    if comp["diferencia_filas"] != 0:
        errores.append(
            f"hechos_ventas tiene {comp['filas_hechos_ventas']} filas frente a "
            f"{comp['filas_limpio_items']} de limpio.items"
        )
    if Decimal(comp["diferencia_precio"]) != 0:
        errores.append(
            f"la suma de precio difiere: limpio={comp['suma_precio_limpio']} "
            f"estrella={comp['suma_precio_hechos']}"
        )
    if Decimal(comp["diferencia_flete"]) != 0:
        errores.append(
            f"la suma de flete difiere: limpio={comp['suma_flete_limpio']} "
            f"estrella={comp['suma_flete_hechos']}"
        )

    # c) Huerfanos
    for dimension, n in m["huerfanos"].items():
        if n != 0:
            errores.append(f"{n} filas de hechos_ventas sin {dimension}")

    # d) Unicidad de claves
    for tabla, datos in m["unicidad"].items():
        if datos["claves_duplicadas"] != 0:
            errores.append(
                f"{tabla}.{datos['clave']}: {datos['claves_duplicadas']} claves duplicadas"
            )
        if datos["claves_nulas"] != 0:
            errores.append(
                f"{tabla}.{datos['clave']}: {datos['claves_nulas']} claves nulas"
            )

    # Coherencia de dim_fecha
    df = m["dim_fecha"]
    inicio = date.fromisoformat(df["inicio"])
    fin = date.fromisoformat(df["fin"])
    dias_calendario = (fin - inicio).days + 1
    if df["dias"] != dias_calendario:
        errores.append(
            f"dim_fecha tiene {df['dias']} dias; el calendario pedido tiene {dias_calendario}"
        )
    if not (df["dia_semana_min"] == 1 and df["dia_semana_max"] == 7):
        errores.append(
            f"dia_semana fuera de 1..7: min={df['dia_semana_min']} max={df['dia_semana_max']}"
        )
    if df["filas_hechos_fuera_de_rango"] != 0:
        errores.append(
            f"{df['filas_hechos_fuera_de_rango']} filas de hechos con fecha fuera de dim_fecha"
        )

    # dim_pedido
    cp = m["controles_pedido"]
    if cp["filas_dim_pedido"] != cp["filas_limpio_pedidos"]:
        errores.append(
            f"dim_pedido tiene {cp['filas_dim_pedido']} filas; limpio.pedidos "
            f"tiene {cp['filas_limpio_pedidos']}"
        )
    if cp["pedidos_sin_pago_con_total_cero"] != cp["pedidos_sin_pago_en_limpio"]:
        errores.append(
            "los pedidos sin pago no quedaron con total 0, n_pagos 0 y tipo NULL: "
            f"{cp['pedidos_sin_pago_con_total_cero']} de {cp['pedidos_sin_pago_en_limpio']}"
        )
    if cp["pedidos_sin_resena_con_calificacion_nula"] != cp["pedidos_sin_resena_en_limpio"]:
        errores.append(
            "los pedidos sin resena no quedaron con calificacion NULL: "
            f"{cp['pedidos_sin_resena_con_calificacion_nula']} de "
            f"{cp['pedidos_sin_resena_en_limpio']}"
        )
    if cp["dias_entrega_nulos"] != cp["filas_dim_pedido"] - cp["pedidos_con_entrega"]:
        errores.append(
            f"dias_entrega nulos ({cp['dias_entrega_nulos']}) distinto de los pedidos "
            f"sin entrega ({cp['filas_dim_pedido'] - cp['pedidos_con_entrega']})"
        )
    if cp["entrega_tardia_sin_entrega"] != 0:
        errores.append(
            f"{cp['entrega_tardia_sin_entrega']} pedidos sin entrega marcados como tardios"
        )
    if cp["dias_entrega_negativos"] != 0:
        errores.append(f"{cp['dias_entrega_negativos']} pedidos con dias_entrega negativos")
    if cp["fecha_inconsistente_verdadera"] != 189:
        errores.append(
            "fecha_inconsistente debe conservar 189 pedidos; hay "
            f"{cp['fecha_inconsistente_verdadera']}"
        )

    # hechos
    ch = m["controles_hechos"]
    if ch["total_distinto_de_precio_mas_flete"] != 0:
        errores.append(f"{ch['total_distinto_de_precio_mas_flete']} filas con total != precio + flete")
    if ch["grano_duplicado"] != 0:
        errores.append(f"{ch['grano_duplicado']} pares (id_pedido, numero_item) duplicados")
    for clave in ("precio_nulo", "flete_nulo", "filas_sin_pedido", "filas_sin_fecha"):
        if ch[clave] != 0:
            errores.append(f"hechos_ventas: {ch[clave]} filas con {clave}")

    # peso_gramos
    if m["peso_gramos"]["sin_peso"] != 2:
        errores.append(
            f"dim_producto: se esperaban 2 pesos NULL, hay {m['peso_gramos']['sin_peso']}"
        )

    if errores:
        raise RuntimeError("Validacion de la etapa 4 fallida:\n- " + "\n- ".join(errores))


def fmt(valor: int) -> str:
    return f"{valor:,}".replace(",", ".")


def main() -> int:
    print("Etapa 4 - Modelador")
    print(f"Base de datos: {RUTA_BD}")
    print("Origen: esquema limpio (solo lectura). Destino: esquema estrella.")

    con = duckdb.connect(str(RUTA_BD))
    try:
        foto_crudo_antes = foto_esquema(con, "crudo", TABLAS_CRUDO)
        foto_limpio_antes = foto_esquema(con, "limpio", TABLAS_LIMPIO)

        print("\nConstruyendo el esquema estrella...")
        construir(con)

        foto_limpio_despues = foto_esquema(con, "limpio", TABLAS_LIMPIO)
        foto_crudo_despues = foto_esquema(con, "crudo", TABLAS_CRUDO)
        m = medir(con)
        verificar(m, foto_limpio_antes, foto_limpio_despues,
                  foto_crudo_antes, foto_crudo_despues)

        print("\nFilas por tabla del esquema estrella:")
        for tabla in TABLAS_ESTRELLA:
            print(f"  {tabla:<14} {fmt(m['filas_estrella'][tabla]):>9}")

        comp = m["comparacion"]
        print("\nComparacion con limpio.items:")
        print(f"  filas        {fmt(comp['filas_limpio_items']):>12} -> "
              f"{fmt(comp['filas_hechos_ventas']):>12}  "
              f"(diferencia {comp['diferencia_filas']})")
        print(f"  suma precio  {comp['suma_precio_limpio']:>12} -> "
              f"{comp['suma_precio_hechos']:>12}  "
              f"(diferencia {comp['diferencia_precio']})")
        print(f"  suma flete   {comp['suma_flete_limpio']:>12} -> "
              f"{comp['suma_flete_hechos']:>12}  "
              f"(diferencia {comp['diferencia_flete']})")
        print(f"  suma total   {comp['suma_total_hechos']:>12}")

        print("\nFilas huerfanas en hechos_ventas:")
        for dimension, n in m["huerfanos"].items():
            print(f"  sin {dimension:<9} {n}")

        print("\nUnicidad de claves de las dimensiones:")
        for tabla, datos in m["unicidad"].items():
            print(f"  {tabla:<14} {fmt(datos['filas']):>9} filas, "
                  f"{datos['claves_duplicadas']} duplicadas, "
                  f"{datos['claves_nulas']} nulas")

        print("\nOtras comprobaciones:")
        print(f"  dim_fecha: {m['dim_fecha']['inicio']} a {m['dim_fecha']['fin']} "
              f"({m['dim_fecha']['dias']} dias), dia_semana "
              f"{m['dim_fecha']['dia_semana_min']}..{m['dim_fecha']['dia_semana_max']}")
        print(f"  pedidos sin pago: {m['controles_pedido']['pedidos_sin_pago_en_limpio']} "
              f"(todos con total 0 y tipo NULL)")
        print(f"  pedidos sin resena: {m['controles_pedido']['pedidos_sin_resena_en_limpio']} "
              f"(todos con calificacion NULL)")
        print(f"  entregas tardias: {m['controles_pedido']['entrega_tardia_verdadera']}")
        print(f"  dim_producto con peso NULL: {m['peso_gramos']['sin_peso']}")

        RUTA_METRICAS.parent.mkdir(parents=True, exist_ok=True)
        RUTA_METRICAS.write_text(
            json.dumps(m, ensure_ascii=False, indent=2, default=str), encoding="utf-8"
        )
        print(f"\nMetricas exactas guardadas en: {RUTA_METRICAS}")
        print("Esquema crudo y esquema limpio sin cambios.")
        print("Etapa 4 completada sin errores.")
    finally:
        con.close()
    return 0


if __name__ == "__main__":
    sys.exit(main())
