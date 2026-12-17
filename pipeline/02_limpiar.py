"""Etapa 2 - Limpiador.

Construye el esquema `limpio` de olist.duckdb leyendo UNICAMENTE el esquema
`crudo`. Nunca escribe en `crudo` y nunca toca Insumos/.

Decisiones aplicadas (aprobadas por el usuario, numeradas en la bitacora):
 1. Nombres de columnas en espanol, minuscula y sin tildes.
 2. Tipos explicitos: fechas TIMESTAMP, montos DECIMAL(12,2), calificacion y
    numero de item enteros.
 3. productos: categoria vacia -> 'sin_categoria'; columna categoria_ingles
    desde crudo.traduccion (si no hay traduccion se conserva el nombre).
 4. resenas: una fila por pedido (la de fecha de respuesta mas reciente,
    desempate deterministico).
 5. pagos: una fila por pedido con total_pagado, n_pagos y tipo_pago_principal.
 6. clientes y vendedores: ciudad en minuscula y sin espacios sobrantes, estado
    en mayuscula; en vendedores se corta la ciudad en el primer '/', ',' o '\'.
 7. pedidos: columna booleana fecha_inconsistente (se marca, no se borra).

No se elimina ninguna fila de pedidos ni de items. Solo resenas y pagos se
agregan a grano de pedido, segun las decisiones 4 y 5.

Uso: uv run python pipeline/02_limpiar.py
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

import duckdb

RAIZ = Path(__file__).resolve().parent.parent
RUTA_BD = RAIZ / "olist.duckdb"
RUTA_METRICAS = RAIZ / "reportes" / "_metricas_limpio.json"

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

# Expresiones reutilizadas: una celda vacia ('' o solo espacios) pasa a NULL
# antes de convertir el tipo, para no inventar valores.
def fecha(col: str) -> str:
    return f'TRY_CAST(NULLIF(trim("{col}"), \'\') AS TIMESTAMP)'


def entero(col: str) -> str:
    return f'TRY_CAST(NULLIF(trim("{col}"), \'\') AS INTEGER)'


def decimal(col: str, tipo: str = "DECIMAL(12,2)") -> str:
    return f'TRY_CAST(NULLIF(trim("{col}"), \'\') AS {tipo})'


SQL_CREAR: dict[str, str] = {
    # ---------------------------------------------------------------- pedidos
    "pedidos": f"""
        CREATE OR REPLACE TABLE limpio.pedidos AS
        WITH base AS (
            SELECT
                order_id                                   AS id_pedido,
                customer_id                                AS id_cliente,
                order_status                               AS estado,
                {fecha("order_purchase_timestamp")}        AS fecha_compra,
                {fecha("order_approved_at")}               AS fecha_aprobacion,
                {fecha("order_delivered_carrier_date")}    AS fecha_despacho,
                {fecha("order_delivered_customer_date")}   AS fecha_entrega,
                {fecha("order_estimated_delivery_date")}   AS fecha_estimada
            FROM crudo.pedidos
        )
        SELECT
            id_pedido,
            id_cliente,
            estado,
            fecha_compra,
            fecha_aprobacion,
            fecha_despacho,
            fecha_entrega,
            fecha_estimada,
            (
                (fecha_despacho IS NOT NULL AND fecha_compra IS NOT NULL
                 AND fecha_despacho < fecha_compra)
                OR
                (fecha_entrega IS NOT NULL AND fecha_despacho IS NOT NULL
                 AND fecha_entrega < fecha_despacho)
            ) AS fecha_inconsistente
        FROM base
    """,
    # --------------------------------------------------------------- clientes
    "clientes": """
        CREATE OR REPLACE TABLE limpio.clientes AS
        SELECT
            customer_id               AS id_cliente,
            customer_unique_id        AS id_cliente_unico,
            customer_zip_code_prefix  AS prefijo_codigo_postal,
            lower(trim(customer_city))  AS ciudad,
            upper(trim(customer_state)) AS estado
        FROM crudo.clientes
    """,
    # ------------------------------------------------------------------ items
    "items": f"""
        CREATE OR REPLACE TABLE limpio.items AS
        SELECT
            order_id                                AS id_pedido,
            {entero("order_item_id")}               AS numero_item,
            product_id                              AS id_producto,
            seller_id                               AS id_vendedor,
            {fecha("shipping_limit_date")}          AS fecha_limite_envio,
            {decimal("price")}                      AS precio,
            {decimal("freight_value")}              AS flete
        FROM crudo.items
    """,
    # --------------------------------------------------------------- resenas
    "resenas": f"""
        CREATE OR REPLACE TABLE limpio.resenas AS
        SELECT
            order_id        AS id_pedido,
            calificacion,
            fecha_respuesta
        FROM (
            SELECT
                order_id,
                {entero("review_score")}                         AS calificacion,
                {fecha("review_answer_timestamp")}                AS fecha_respuesta,
                row_number() OVER (
                    PARTITION BY order_id
                    ORDER BY {fecha("review_answer_timestamp")} DESC NULLS LAST,
                             {fecha("review_creation_date")}    DESC NULLS LAST,
                             review_id ASC
                ) AS rn
            FROM crudo.resenas
        )
        WHERE rn = 1
    """,
    # ------------------------------------------------------------------ pagos
    "pagos": f"""
        CREATE OR REPLACE TABLE limpio.pagos AS
        WITH base AS (
            SELECT
                order_id                                          AS id_pedido,
                {entero("payment_sequential")}                    AS secuencia,
                payment_type                                      AS tipo_pago,
                {decimal("payment_value")}                        AS valor
            FROM crudo.pagos
        ),
        agregado AS (
            SELECT
                id_pedido,
                CAST(sum(valor) AS DECIMAL(12,2)) AS total_pagado,
                CAST(count(*) AS INTEGER)         AS n_pagos
            FROM base
            GROUP BY id_pedido
        ),
        principal AS (
            SELECT id_pedido, tipo_pago
            FROM (
                SELECT
                    id_pedido,
                    tipo_pago,
                    row_number() OVER (
                        PARTITION BY id_pedido
                        ORDER BY valor DESC NULLS LAST,
                                 secuencia ASC NULLS LAST,
                                 tipo_pago ASC
                    ) AS rn
                FROM base
            )
            WHERE rn = 1
        )
        SELECT
            a.id_pedido,
            a.total_pagado,
            a.n_pagos,
            p.tipo_pago AS tipo_pago_principal
        FROM agregado a
        JOIN principal p USING (id_pedido)
    """,
    # -------------------------------------------------------------- productos
    "productos": f"""
        CREATE OR REPLACE TABLE limpio.productos AS
        WITH base AS (
            SELECT
                product_id                                        AS id_producto,
                NULLIF(trim(product_category_name), '')           AS categoria_original,
                product_name_lenght                              AS longitud_nombre,
                product_description_lenght                       AS longitud_descripcion,
                product_photos_qty                               AS cantidad_fotos,
                product_weight_g                                 AS peso_gramos,
                product_length_cm                                AS largo_cm,
                product_height_cm                                AS alto_cm,
                product_width_cm                                 AS ancho_cm
            FROM crudo.productos
        )
        SELECT
            b.id_producto,
            coalesce(b.categoria_original, 'sin_categoria')       AS categoria,
            coalesce(t.product_category_name_english,
                     coalesce(b.categoria_original, 'sin_categoria')) AS categoria_ingles,
            b.longitud_nombre,
            b.longitud_descripcion,
            b.cantidad_fotos,
            b.peso_gramos,
            b.largo_cm,
            b.alto_cm,
            b.ancho_cm
        FROM base b
        LEFT JOIN crudo.traduccion t
               ON t.product_category_name = b.categoria_original
    """,
    # ------------------------------------------------------------- vendedores
    "vendedores": """
        CREATE OR REPLACE TABLE limpio.vendedores AS
        SELECT
            seller_id                AS id_vendedor,
            seller_zip_code_prefix   AS prefijo_codigo_postal,
            lower(trim(regexp_extract(seller_city, '^[^/,\\\\]*'))) AS ciudad,
            upper(trim(seller_state)) AS estado
        FROM crudo.vendedores
    """,
    # ------------------------------------------------------------- traduccion
    "traduccion": """
        CREATE OR REPLACE TABLE limpio.traduccion AS
        SELECT
            product_category_name         AS categoria,
            product_category_name_english AS categoria_ingles
        FROM crudo.traduccion
    """,
}


def contar(con: duckdb.DuckDBPyConnection, tabla: str, esquema: str = "crudo") -> int:
    return int(con.execute(f"SELECT count(*) FROM {esquema}.{tabla}").fetchone()[0])


def foto_crudo(con: duckdb.DuckDBPyConnection) -> dict:
    """Huella del esquema crudo para comprobar que no se modifico."""
    foto = {}
    for tabla in TABLAS_CRUDO:
        filas = contar(con, tabla)
        columnas = con.execute(
            "SELECT count(*) FROM information_schema.columns "
            "WHERE table_schema = 'crudo' AND table_name = ?",
            [tabla],
        ).fetchone()[0]
        tipos = con.execute(
            "SELECT count(*) FROM information_schema.columns "
            "WHERE table_schema = 'crudo' AND table_name = ? AND data_type = 'VARCHAR'",
            [tabla],
        ).fetchone()[0]
        foto[tabla] = {"filas": filas, "columnas": int(columnas), "columnas_texto": int(tipos)}
    return foto


def construir(con: duckdb.DuckDBPyConnection) -> None:
    con.execute("CREATE SCHEMA IF NOT EXISTS limpio")

    # limpiar tablas sobrantes de corridas anteriores: el esquema se reconstruye
    existentes = [
        r[0]
        for r in con.execute(
            "SELECT table_name FROM information_schema.tables "
            "WHERE table_schema = 'limpio'"
        ).fetchall()
    ]
    for tabla in existentes:
        if tabla not in TABLAS_LIMPIO:
            con.execute(f"DROP TABLE IF EXISTS limpio.{tabla}")
            print(f"  tabla sobrante eliminada: limpio.{tabla}")

    for tabla in TABLAS_LIMPIO:
        con.execute(SQL_CREAR[tabla])
        print(f"  limpio.{tabla:<11} {contar(con, tabla, 'limpio'):>7} filas")


def medir(con: duckdb.DuckDBPyConnection, foto_antes: dict) -> dict:
    uno = lambda sql: con.execute(sql).fetchone()[0]

    m: dict = {}

    # Conteos de entrada y salida
    m["filas_crudo"] = {t: foto_antes[t]["filas"] for t in TABLAS_CRUDO}
    m["filas_limpio"] = {t: contar(con, t, "limpio") for t in TABLAS_LIMPIO}

    # ---- Decision 2: cobertura de tipos
    m["fechas_no_nulas"] = {
        "pedidos.fecha_compra": int(uno("SELECT count(fecha_compra) FROM limpio.pedidos")),
        "pedidos.fecha_aprobacion": int(uno("SELECT count(fecha_aprobacion) FROM limpio.pedidos")),
        "pedidos.fecha_despacho": int(uno("SELECT count(fecha_despacho) FROM limpio.pedidos")),
        "pedidos.fecha_entrega": int(uno("SELECT count(fecha_entrega) FROM limpio.pedidos")),
        "pedidos.fecha_estimada": int(uno("SELECT count(fecha_estimada) FROM limpio.pedidos")),
        "items.fecha_limite_envio": int(uno("SELECT count(fecha_limite_envio) FROM limpio.items")),
        "resenas.fecha_respuesta": int(uno("SELECT count(fecha_respuesta) FROM limpio.resenas")),
    }
    m["fechas_nulas"] = {
        "pedidos.fecha_aprobacion": int(
            uno("SELECT count(*) FROM limpio.pedidos WHERE fecha_aprobacion IS NULL")
        ),
        "pedidos.fecha_despacho": int(
            uno("SELECT count(*) FROM limpio.pedidos WHERE fecha_despacho IS NULL")
        ),
        "pedidos.fecha_entrega": int(
            uno("SELECT count(*) FROM limpio.pedidos WHERE fecha_entrega IS NULL")
        ),
    }
    m["suma_precio"] = str(uno("SELECT sum(precio) FROM limpio.items"))
    m["suma_flete"] = str(uno("SELECT sum(flete) FROM limpio.items"))
    m["suma_pagos"] = str(uno("SELECT sum(total_pagado) FROM limpio.pagos"))

    # ---- Decision 3: productos
    m["productos_sin_categoria"] = int(
        uno("SELECT count(*) FROM limpio.productos WHERE categoria = 'sin_categoria'")
    )
    m["categorias_sin_traduccion"] = [
        {"categoria": r[0], "productos": int(r[1])}
        for r in con.execute(
            "SELECT p.categoria, count(*) AS n FROM limpio.productos p "
            "WHERE p.categoria <> 'sin_categoria' "
            "  AND NOT EXISTS (SELECT 1 FROM crudo.traduccion t "
            "                  WHERE t.product_category_name = p.categoria) "
            "GROUP BY p.categoria ORDER BY p.categoria"
        ).fetchall()
    ]
    m["productos_sin_traduccion"] = int(
        uno(
            "SELECT count(*) FROM limpio.productos p "
            "WHERE p.categoria <> 'sin_categoria' "
            "  AND NOT EXISTS (SELECT 1 FROM crudo.traduccion t "
            "                  WHERE t.product_category_name = p.categoria)"
        )
    )
    m["categorias_traduccion_identica"] = [
        {"categoria": r[0], "productos": int(r[1])}
        for r in con.execute(
            "SELECT p.categoria, count(*) AS n FROM limpio.productos p "
            "WHERE p.categoria <> 'sin_categoria' "
            "  AND p.categoria_ingles = p.categoria "
            "  AND EXISTS (SELECT 1 FROM crudo.traduccion t "
            "              WHERE t.product_category_name = p.categoria) "
            "GROUP BY p.categoria ORDER BY p.categoria"
        ).fetchall()
    ]
    m["categorias_distintas"] = int(
        uno("SELECT count(DISTINCT categoria) FROM limpio.productos")
    )

    # ---- Decision 4: resenas
    m["resenas_entrada"] = int(foto_antes["resenas"]["filas"])
    m["resenas_salida"] = int(contar(con, "resenas", "limpio"))
    m["pedidos_con_mas_de_una_resena"] = int(
        uno(
            "SELECT count(*) FROM ("
            "  SELECT order_id FROM crudo.resenas GROUP BY order_id HAVING count(*) > 1)"
        )
    )
    m["max_resenas_por_pedido"] = int(
        uno(
            "SELECT coalesce(max(n), 0) FROM ("
            "  SELECT count(*) AS n FROM crudo.resenas GROUP BY order_id)"
        )
    )
    m["resenas_duplicados_pedido"] = int(
        uno("SELECT count(*) FROM (SELECT id_pedido FROM limpio.resenas GROUP BY 1 HAVING count(*) > 1)")
    )

    # ---- Decision 5: pagos
    m["pagos_entrada"] = int(foto_antes["pagos"]["filas"])
    m["pagos_salida"] = int(contar(con, "pagos", "limpio"))
    m["pedidos_con_mas_de_un_pago"] = int(
        uno(
            "SELECT count(*) FROM ("
            "  SELECT order_id FROM crudo.pagos GROUP BY order_id HAVING count(*) > 1)"
        )
    )
    m["max_pagos_por_pedido"] = int(
        uno(
            "SELECT coalesce(max(n), 0) FROM ("
            "  SELECT count(*) AS n FROM crudo.pagos GROUP BY order_id)"
        )
    )
    m["pagos_duplicados_pedido"] = int(
        uno("SELECT count(*) FROM (SELECT id_pedido FROM limpio.pagos GROUP BY 1 HAVING count(*) > 1)")
    )
    m["pedidos_pago_total_cero"] = int(
        uno("SELECT count(*) FROM limpio.pagos WHERE total_pagado = 0")
    )

    # ---- Decision 6: normalizacion de ciudades y estados
    m["vendedores_ciudad_con_separador"] = int(
        uno(
            "SELECT count(*) FROM crudo.vendedores "
            "WHERE regexp_matches(seller_city, '[/,\\\\]')"
        )
    )
    m["vendedores_filas_ciudad_cambiada"] = int(
        uno(
            "SELECT count(*) FROM crudo.vendedores v "
            "JOIN limpio.vendedores l ON l.id_vendedor = v.seller_id "
            "WHERE l.ciudad <> v.seller_city"
        )
    )
    m["vendedores_filas_estado_cambiado"] = int(
        uno(
            "SELECT count(*) FROM crudo.vendedores v "
            "JOIN limpio.vendedores l ON l.id_vendedor = v.seller_id "
            "WHERE l.estado <> v.seller_state"
        )
    )
    m["clientes_filas_ciudad_cambiada"] = int(
        uno(
            "SELECT count(*) FROM crudo.clientes c "
            "JOIN limpio.clientes l ON l.id_cliente = c.customer_id "
            "WHERE l.ciudad <> c.customer_city"
        )
    )
    m["clientes_filas_estado_cambiado"] = int(
        uno(
            "SELECT count(*) FROM crudo.clientes c "
            "JOIN limpio.clientes l ON l.id_cliente = c.customer_id "
            "WHERE l.estado <> c.customer_state"
        )
    )
    m["vendedores_ciudad_vacia"] = int(
        uno("SELECT count(*) FROM limpio.vendedores WHERE coalesce(ciudad, '') = ''")
    )
    m["clientes_ciudad_vacia"] = int(
        uno("SELECT count(*) FROM limpio.clientes WHERE coalesce(ciudad, '') = ''")
    )
    # Incidencia residual: ciudades que siguen siendo puramente numericas o
    # conservan separadores despues de aplicar la decision 6.
    m["vendedores_ciudad_con_digito"] = int(
        uno("SELECT count(*) FROM crudo.vendedores WHERE regexp_matches(seller_city, '[0-9]')")
    )
    m["vendedores_ciudad_residual"] = [
        {"valor_crudo": r[0], "valor_limpio": r[1]}
        for r in con.execute(
            "SELECT v.seller_city, l.ciudad FROM crudo.vendedores v "
            "JOIN limpio.vendedores l ON l.id_vendedor = v.seller_id "
            "WHERE regexp_matches(l.ciudad, '[0-9/,]') ORDER BY v.seller_city"
        ).fetchall()
    ]

    # ---- Decision 7: fechas incoherentes
    m["fecha_inconsistente_true"] = int(
        uno("SELECT count(*) FROM limpio.pedidos WHERE fecha_inconsistente")
    )
    m["despacho_antes_de_compra"] = int(
        uno(
            "SELECT count(*) FROM limpio.pedidos "
            "WHERE fecha_despacho IS NOT NULL AND fecha_compra IS NOT NULL "
            "  AND fecha_despacho < fecha_compra"
        )
    )
    m["entrega_antes_de_despacho"] = int(
        uno(
            "SELECT count(*) FROM limpio.pedidos "
            "WHERE fecha_entrega IS NOT NULL AND fecha_despacho IS NOT NULL "
            "  AND fecha_entrega < fecha_despacho"
        )
    )
    m["ambos_casos"] = int(
        uno(
            "SELECT count(*) FROM limpio.pedidos "
            "WHERE fecha_despacho IS NOT NULL AND fecha_compra IS NOT NULL "
            "  AND fecha_despacho < fecha_compra "
            "  AND fecha_entrega IS NOT NULL "
            "  AND fecha_entrega < fecha_despacho"
        )
    )
    m["pedidos_sin_fechas_suficientes"] = int(
        uno(
            "SELECT count(*) FROM limpio.pedidos "
            "WHERE fecha_despacho IS NULL OR fecha_compra IS NULL"
        )
    )

    # ---- Tipos efectivos del esquema limpio
    m["tipos"] = {
        r[0]: {"columna": r[1], "tipo": r[2]}
        for r in con.execute(
            "SELECT table_name || '.' || column_name, column_name, data_type "
            "FROM information_schema.columns WHERE table_schema = 'limpio' "
            "ORDER BY table_name, ordinal_position"
        ).fetchall()
    }
    m["columnas_limpio"] = {
        t: [
            {"columna": r[0], "tipo": r[1]}
            for r in con.execute(
                "SELECT column_name, data_type FROM information_schema.columns "
                "WHERE table_schema = 'limpio' AND table_name = ? "
                "ORDER BY ordinal_position",
                [t],
            ).fetchall()
        ]
        for t in TABLAS_LIMPIO
    }
    return m


def verificar(con: duckdb.DuckDBPyConnection, m: dict, foto_antes: dict, foto_despues: dict) -> None:
    errores = []
    if foto_antes != foto_despues:
        errores.append(f"El esquema crudo cambio: antes={foto_antes} despues={foto_despues}")
    if m["filas_limpio"]["pedidos"] != 99441:
        errores.append(f"pedidos: se esperaban 99.441 filas, hay {m['filas_limpio']['pedidos']}")
    if m["filas_limpio"]["items"] != 112650:
        errores.append(f"items: se esperaban 112.650 filas, hay {m['filas_limpio']['items']}")
    if m["resenas_duplicados_pedido"] != 0:
        errores.append(f"resenas: {m['resenas_duplicados_pedido']} pedidos con mas de una fila")
    if m["pagos_duplicados_pedido"] != 0:
        errores.append(f"pagos: {m['pagos_duplicados_pedido']} pedidos con mas de una fila")
    if m["productos_sin_categoria"] != 610:
        errores.append(
            f"productos sin categoria: se esperaban 610, hay {m['productos_sin_categoria']}"
        )
    if m["fecha_inconsistente_true"] != 189:
        errores.append(
            f"fecha_inconsistente: se esperaban 189 pedidos, hay {m['fecha_inconsistente_true']}"
        )
    cats = [c["categoria"] for c in m["categorias_sin_traduccion"]]
    if cats != ["pc_gamer", "portateis_cozinha_e_preparadores_de_alimentos"]:
        errores.append(f"categorias sin traduccion inesperadas: {cats}")
    if m["resenas_salida"] != 98673:
        errores.append(f"resenas: se esperaban 98.673 filas, hay {m['resenas_salida']}")
    if m["pagos_salida"] != 99440:
        errores.append(f"pagos: se esperaban 99.440 filas, hay {m['pagos_salida']}")
    if m["suma_precio"] != "13591643.70":
        errores.append(f"suma de precio inesperada: {m['suma_precio']}")
    if m["suma_flete"] != "2256599.44":
        errores.append(f"suma de flete inesperada: {m['suma_flete']}")
    if m["suma_pagos"] != "16008872.12":
        errores.append(f"suma total_pagado inesperada: {m['suma_pagos']}")

    no_timestamp = []
    no_decimal = []
    for clave, datos in m["tipos"].items():
        tabla = clave.split(".")[0]
        col = datos["columna"]
        tipo = datos["tipo"]
        if col.startswith("fecha_") and col != "fecha_inconsistente" and tipo != "TIMESTAMP":
            no_timestamp.append(clave)
        if col in ("precio", "flete", "total_pagado") and not tipo.startswith("DECIMAL(12,2)"):
            no_decimal.append(clave)
    if no_timestamp:
        errores.append(f"columnas de fecha no TIMESTAMP: {no_timestamp}")
    if no_decimal:
        errores.append(f"montos que no son DECIMAL(12,2): {no_decimal}")

    if errores:
        raise RuntimeError("Validacion de la etapa 2 fallida:\n- " + "\n- ".join(errores))


def main() -> int:
    print("Etapa 2 - Limpiador")
    print(f"Base de datos: {RUTA_BD}")
    print("Origen: esquema crudo (solo lectura). Destino: esquema limpio.")

    con = duckdb.connect(str(RUTA_BD))
    try:
        foto_antes = foto_crudo(con)
        print("\nConstruyendo el esquema limpio...")
        construir(con)

        foto_despues = foto_crudo(con)
        m = medir(con, foto_antes)
        verificar(con, m, foto_antes, foto_despues)

        print("\nResumen de filas crudo -> limpio:")
        for tabla in TABLAS_LIMPIO:
            print(
                f"  {tabla:<11} {m['filas_crudo'][tabla]:>7} -> {m['filas_limpio'][tabla]:>7}"
            )
        print("\nCifras clave:")
        print(f"  pedidos con fecha_inconsistente: {m['fecha_inconsistente_true']}")
        print(f"  productos con categoria 'sin_categoria': {m['productos_sin_categoria']}")
        print(f"  categorias sin traduccion: {m['categorias_sin_traduccion']}")
        print(f"  suma de precio: {m['suma_precio']}")
        print(f"  suma de flete:  {m['suma_flete']}")
        print(f"  suma de pagos:  {m['suma_pagos']}")

        RUTA_METRICAS.parent.mkdir(parents=True, exist_ok=True)
        RUTA_METRICAS.write_text(
            json.dumps(m, ensure_ascii=False, indent=2, default=str), encoding="utf-8"
        )
        print(f"\nMetricas exactas guardadas en: {RUTA_METRICAS}")
        print("Etapa 2 completada sin errores.")
    finally:
        con.close()
    return 0


if __name__ == "__main__":
    sys.exit(main())
