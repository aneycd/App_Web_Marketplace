"""Etapa 1 - Perfilador.

Carga los 8 CSV de Insumos/ en el esquema crudo de olist.duckdb con TODAS
las columnas como texto y mide la calidad de los datos sin corregir nada.

Reglas de la etapa:
- Insumos/ es de solo lectura.
- El esquema crudo se reconstruye con CREATE OR REPLACE TABLE: el script es
  re-ejecutable y siempre deja el mismo contenido.
- Las celdas vacias se conservan como cadena vacia (''), no como NULL, para
  no inventar informacion. La medicion cuenta NULL y '' como "vacio".
- No se elimina ni se transforma ninguna fila.

Uso: uv run python pipeline/01_perfilar.py
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

import duckdb
import pandas as pd

RAIZ = Path(__file__).resolve().parent.parent
RUTA_CSV = RAIZ / "Insumos"
RUTA_BD = RAIZ / "olist.duckdb"

# tabla cruda -> (archivo, columnas de la clave del grano declarado)
TABLAS = {
    "pedidos": ("olist_orders_dataset.csv", ["order_id"]),
    "clientes": ("olist_customers_dataset (2).csv", ["customer_id"]),
    "items": ("olist_order_items_dataset.csv", ["order_id", "order_item_id"]),
    "pagos": ("olist_order_payments_dataset.csv", ["order_id", "payment_sequential"]),
    "resenas": ("olist_order_reviews_dataset.csv", ["review_id"]),
    "productos": ("olist_products_dataset.csv", ["product_id"]),
    "vendedores": ("olist_sellers_dataset.csv", ["seller_id"]),
    "traduccion": ("product_category_name_translation.csv", ["product_category_name"]),
}


def cargar_crudo(con: duckdb.DuckDBPyConnection) -> dict[str, dict]:
    """Crea los esquemas y carga cada CSV como tabla de texto en crudo."""
    for esquema in ("crudo", "limpio", "estrella"):
        con.execute(f"CREATE SCHEMA IF NOT EXISTS {esquema}")

    resumen: dict[str, dict] = {}
    for tabla, (archivo, _clave) in TABLAS.items():
        ruta = RUTA_CSV / archivo
        if not ruta.exists():
            raise FileNotFoundError(f"No existe el archivo esperado: {ruta}")

        # dtype=str: todo texto. keep_default_na=False: las celdas vacias
        # quedan como '' y no se convierten a NULL ni a "NA".
        df = pd.read_csv(
            ruta,
            dtype=str,
            keep_default_na=False,
            encoding="utf-8-sig",  # quita BOM si existe; inocuo si no
        )
        columnas = [str(c) for c in df.columns]
        if len(set(columnas)) != len(columnas):
            raise ValueError(f"{archivo}: nombres de columna duplicados {columnas}")
        df.columns = columnas

        con.register("_df_tmp", df)
        con.execute(
            f"CREATE OR REPLACE TABLE crudo.{tabla} AS "
            f"SELECT * FROM _df_tmp"
        )
        con.unregister("_df_tmp")

        tipos = con.execute(
            "SELECT column_name, data_type FROM information_schema.columns "
            "WHERE table_schema = 'crudo' AND table_name = ? ORDER BY ordinal_position",
            [tabla],
        ).fetchall()
        malos = [c for c, t in tipos if t != "VARCHAR"]
        if malos:
            raise TypeError(f"crudo.{tabla}: columnas no textuales {malos}")

        resumen[tabla] = {
            "archivo": archivo,
            "filas": len(df),
            "columnas": columnas,
        }
        print(f"  crudo.{tabla:<11} <- {archivo:<45} {len(df):>7} filas, {len(columnas)} columnas")

    return resumen


def _escalar(con, sql: str, params: list | None = None):
    return con.execute(sql, params or []).fetchone()[0]


def _nulos_por_columna(con, tabla: str, columnas: list[str]) -> dict[str, int]:
    """Cuenta vacios por columna: NULL o cadena vacia o solo espacios."""
    salida = {}
    for col in columnas:
        salida[col] = int(
            _escalar(
                con,
                f'SELECT count(*) FROM crudo.{tabla} '
                f'WHERE "{col}" IS NULL OR trim("{col}") = \'\'',
            )
        )
    return salida


def _duplicados_clave(con, tabla: str, clave: list[str]) -> dict:
    cond = " AND ".join(f'"{c}" IS NOT NULL' for c in clave)
    unidas = ", ".join(f'"{c}"' for c in clave)
    filas = int(
        _escalar(
            con,
            f"SELECT coalesce(sum(n), 0) FROM ("
            f"  SELECT count(*) AS n FROM crudo.{tabla} WHERE {cond} "
            f"  GROUP BY {unidas} HAVING count(*) > 1)",
        )
    )
    grupos = int(
        _escalar(
            con,
            f"SELECT count(*) FROM ("
            f"  SELECT 1 FROM crudo.{tabla} WHERE {cond} "
            f"  GROUP BY {unidas} HAVING count(*) > 1)",
        )
    )
    distintos = int(
        _escalar(
            con,
            f"SELECT count(*) FROM (SELECT DISTINCT {unidas} FROM crudo.{tabla})",
        )
    )
    return {"filas_en_claves_repetidas": filas, "claves_repetidas": grupos, "claves_distintas": distintos}


def _rango_fecha(con, tabla: str, col: str):
    fila = con.execute(
        f'SELECT min(TRY_CAST("{col}" AS TIMESTAMP)), max(TRY_CAST("{col}" AS TIMESTAMP)), '
        f'count(*) FILTER (WHERE trim("{col}") <> \'\' AND TRY_CAST("{col}" AS TIMESTAMP) IS NULL) '
        f"FROM crudo.{tabla}"
    ).fetchone()
    return {"min": str(fila[0]) if fila[0] else None, "max": str(fila[1]) if fila[1] else None, "ilegibles": int(fila[2])}


def _rango_numero(con, tabla: str, col: str):
    fila = con.execute(
        f'SELECT min(TRY_CAST("{col}" AS DOUBLE)), max(TRY_CAST("{col}" AS DOUBLE)), '
        f'sum(TRY_CAST("{col}" AS DOUBLE)), '
        f'count(*) FILTER (WHERE trim("{col}") <> \'\' AND TRY_CAST("{col}" AS DOUBLE) IS NULL) '
        f"FROM crudo.{tabla}"
    ).fetchone()
    return {
        "min": float(fila[0]) if fila[0] is not None else None,
        "max": float(fila[1]) if fila[1] is not None else None,
        "suma": float(fila[2]) if fila[2] is not None else None,
        "ilegibles": int(fila[3]),
    }


def medir(con: duckdb.DuckDBPyConnection, resumen: dict[str, dict]) -> dict:
    """Mide nulos, duplicados, rangos y los hallazgos del inventario."""
    for tabla, (_, clave) in TABLAS.items():
        resumen[tabla]["nulos"] = _nulos_por_columna(con, tabla, resumen[tabla]["columnas"])
        resumen[tabla]["clave"] = clave
        resumen[tabla]["duplicados_clave"] = _duplicados_clave(con, tabla, clave)

    resumen["pedidos"]["fechas"] = {
        c: _rango_fecha(con, "pedidos", c)
        for c in (
            "order_purchase_timestamp",
            "order_approved_at",
            "order_delivered_carrier_date",
            "order_delivered_customer_date",
            "order_estimated_delivery_date",
        )
    }
    resumen["items"]["fechas"] = {"shipping_limit_date": _rango_fecha(con, "items", "shipping_limit_date")}
    resumen["items"]["montos"] = {
        "price": _rango_numero(con, "items", "price"),
        "freight_value": _rango_numero(con, "items", "freight_value"),
    }
    resumen["pagos"]["montos"] = {"payment_value": _rango_numero(con, "pagos", "payment_value")}
    resumen["resenas"]["fechas"] = {
        c: _rango_fecha(con, "resenas", c)
        for c in ("review_creation_date", "review_answer_timestamp")
    }

    h: dict = {}

    # --- Hallazgos exigidos ---
    h["productos_sin_categoria"] = int(
        _escalar(
            con,
            "SELECT count(*) FROM crudo.productos "
            "WHERE product_category_name IS NULL OR trim(product_category_name) = ''",
        )
    )

    rep = con.execute(
        "SELECT count(*), coalesce(sum(n), 0) FROM ("
        "  SELECT review_id, count(*) AS n FROM crudo.resenas "
        "  GROUP BY review_id HAVING count(*) > 1)"
    ).fetchone()
    h["review_id_distintos_repetidos"] = int(rep[0])
    h["filas_en_review_id_repetidos"] = int(rep[1])
    h["pedidos_con_mas_de_una_resena"] = int(
        _escalar(
            con,
            "SELECT count(*) FROM ("
            "  SELECT order_id FROM crudo.resenas GROUP BY order_id HAVING count(*) > 1)",
        )
    )

    h["pedidos_sin_items"] = int(
        _escalar(
            con,
            "SELECT count(*) FROM crudo.pedidos p "
            "WHERE NOT EXISTS (SELECT 1 FROM crudo.items i WHERE i.order_id = p.order_id)",
        )
    )
    h["pedidos_sin_pago"] = int(
        _escalar(
            con,
            "SELECT count(*) FROM crudo.pedidos p "
            "WHERE NOT EXISTS (SELECT 1 FROM crudo.pagos g WHERE g.order_id = p.order_id)",
        )
    )
    h["pedidos_sin_resena"] = int(
        _escalar(
            con,
            "SELECT count(*) FROM crudo.pedidos p "
            "WHERE NOT EXISTS (SELECT 1 FROM crudo.resenas r WHERE r.order_id = p.order_id)",
        )
    )

    h["categorias_sin_traduccion"] = [
        r[0]
        for r in con.execute(
            "SELECT DISTINCT p.product_category_name FROM crudo.productos p "
            "WHERE trim(coalesce(p.product_category_name, '')) <> '' "
            "AND NOT EXISTS (SELECT 1 FROM crudo.traduccion t "
            "                WHERE t.product_category_name = p.product_category_name) "
            "ORDER BY 1"
        ).fetchall()
    ]

    desp = int(
        _escalar(
            con,
            "SELECT count(*) FROM crudo.pedidos "
            "WHERE TRY_CAST(order_delivered_carrier_date AS TIMESTAMP) IS NOT NULL "
            "  AND TRY_CAST(order_purchase_timestamp AS TIMESTAMP) IS NOT NULL "
            "  AND TRY_CAST(order_delivered_carrier_date AS TIMESTAMP) "
            "      < TRY_CAST(order_purchase_timestamp AS TIMESTAMP)",
        )
    )
    entr = int(
        _escalar(
            con,
            "SELECT count(*) FROM crudo.pedidos "
            "WHERE TRY_CAST(order_delivered_customer_date AS TIMESTAMP) IS NOT NULL "
            "  AND TRY_CAST(order_delivered_carrier_date AS TIMESTAMP) IS NOT NULL "
            "  AND TRY_CAST(order_delivered_customer_date AS TIMESTAMP) "
            "      < TRY_CAST(order_delivered_carrier_date AS TIMESTAMP)",
        )
    )
    total = int(
        _escalar(
            con,
            "SELECT count(*) FROM crudo.pedidos "
            "WHERE (TRY_CAST(order_delivered_carrier_date AS TIMESTAMP) IS NOT NULL "
            "       AND TRY_CAST(order_purchase_timestamp AS TIMESTAMP) IS NOT NULL "
            "       AND TRY_CAST(order_delivered_carrier_date AS TIMESTAMP) "
            "           < TRY_CAST(order_purchase_timestamp AS TIMESTAMP)) "
            "   OR (TRY_CAST(order_delivered_customer_date AS TIMESTAMP) IS NOT NULL "
            "       AND TRY_CAST(order_delivered_carrier_date AS TIMESTAMP) IS NOT NULL "
            "       AND TRY_CAST(order_delivered_customer_date AS TIMESTAMP) "
            "           < TRY_CAST(order_delivered_carrier_date AS TIMESTAMP))",
        )
    )
    h["despacho_antes_de_compra"] = desp
    h["entrega_antes_de_despacho"] = entr
    h["pedidos_con_fechas_incoherentes"] = total

    malas = con.execute(
        "SELECT seller_city, count(*) AS n FROM crudo.vendedores "
        "WHERE seller_city LIKE '%/%' OR seller_city LIKE '%,%' "
        "   OR regexp_matches(seller_city, '[0-9]') "
        "GROUP BY seller_city ORDER BY n DESC, seller_city LIMIT 10"
    ).fetchall()
    h["ciudades_vendedor_mal_escritas_total"] = int(
        _escalar(
            con,
            "SELECT count(*) FROM crudo.vendedores "
            "WHERE seller_city LIKE '%/%' OR seller_city LIKE '%,%' "
            "   OR regexp_matches(seller_city, '[0-9]')",
        )
    )
    h["ciudades_vendedor_mal_escritas_ejemplos"] = [
        {"valor": r[0], "vendedores": int(r[1])} for r in malas
    ]

    h["customer_id_distintos"] = int(_escalar(con, "SELECT count(DISTINCT customer_id) FROM crudo.clientes"))
    h["customer_unique_id_distintos"] = int(
        _escalar(con, "SELECT count(DISTINCT customer_unique_id) FROM crudo.clientes")
    )
    h["personas_con_mas_de_un_customer_id"] = int(
        _escalar(
            con,
            "SELECT count(*) FROM ("
            "  SELECT customer_unique_id FROM crudo.clientes "
            "  GROUP BY customer_unique_id HAVING count(DISTINCT customer_id) > 1)",
        )
    )

    # --- Contexto adicional de grano ---
    h["max_items_por_pedido"] = int(
        _escalar(con, "SELECT coalesce(max(n), 0) FROM (SELECT count(*) AS n FROM crudo.items GROUP BY order_id)")
    )
    h["max_pagos_por_pedido"] = int(
        _escalar(con, "SELECT coalesce(max(n), 0) FROM (SELECT count(*) AS n FROM crudo.pagos GROUP BY order_id)")
    )
    h["max_resenas_por_pedido"] = int(
        _escalar(con, "SELECT coalesce(max(n), 0) FROM (SELECT count(*) AS n FROM crudo.resenas GROUP BY order_id)")
    )
    h["pedidos_en_clientes_sin_pedido"] = int(
        _escalar(
            con,
            "SELECT count(*) FROM crudo.clientes c "
            "WHERE NOT EXISTS (SELECT 1 FROM crudo.pedidos p WHERE p.customer_id = c.customer_id)",
        )
    )
    h["pedidos_sin_cliente"] = int(
        _escalar(
            con,
            "SELECT count(*) FROM crudo.pedidos p "
            "WHERE NOT EXISTS (SELECT 1 FROM crudo.clientes c WHERE c.customer_id = p.customer_id)",
        )
    )
    h["estados_pedido"] = {
        r[0]: int(r[1])
        for r in con.execute(
            "SELECT order_status, count(*) FROM crudo.pedidos GROUP BY 1 ORDER BY 2 DESC"
        ).fetchall()
    }
    h["productos_sin_dimensiones"] = int(
        _escalar(
            con,
            "SELECT count(*) FROM crudo.productos "
            "WHERE trim(coalesce(product_weight_g, '')) = '' "
            "   OR trim(coalesce(product_length_cm, '')) = '' "
            "   OR trim(coalesce(product_height_cm, '')) = '' "
            "   OR trim(coalesce(product_width_cm, '')) = ''",
        )
    )

    return h


def main() -> int:
    print("Etapa 1 - Perfilador")
    print(f"Base de datos: {RUTA_BD}")
    print(f"Entrada: {RUTA_CSV}")
    print("Cargando schemas crudo, limpio y estrella...")

    con = duckdb.connect(str(RUTA_BD))
    try:
        resumen = cargar_crudo(con)
        hallazgos = medir(con, resumen)

        # Verificacion de tipos: todas las columnas crudas deben ser texto.
        no_texto = con.execute(
            "SELECT table_name, column_name, data_type "
            "FROM information_schema.columns WHERE table_schema = 'crudo' "
            "AND data_type <> 'VARCHAR'"
        ).fetchall()
        if no_texto:
            raise TypeError(f"Columnas no textuales en crudo: {no_texto}")

        print("\nResumen de tablas crudas:")
        for tabla, datos in resumen.items():
            print(f"  {tabla:<11} {datos['filas']:>7} filas  {len(datos['columnas']):>2} columnas")

        print("\nHallazgos principales:")
        for k, v in hallazgos.items():
            if isinstance(v, (int, list, dict)):
                print(f"  {k}: {v}")

        salida = {"tablas": resumen, "hallazgos": hallazgos}
        destino = RAIZ / "reportes" / "_metricas_perfil.json"
        destino.parent.mkdir(parents=True, exist_ok=True)
        destino.write_text(
            json.dumps(salida, ensure_ascii=False, indent=2, default=str),
            encoding="utf-8",
        )
        print(f"\nMetricas exactas guardadas en: {destino}")
        print("Etapa 1 completada sin errores.")
    finally:
        con.close()
    return 0


if __name__ == "__main__":
    sys.exit(main())
