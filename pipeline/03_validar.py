"""Etapa 3 - Validador (pasada A: capa limpia).

Comprueba 8 reglas de negocio sobre el esquema `limpio` de olist.duckdb y
regenera reportes/reporte_validacion.md.

Reglas verificadas:
  1. limpio.pedidos tiene las mismas filas que crudo.pedidos y id_pedido no se repite.
  2. limpio.items tiene las mismas filas que crudo.items.
  3. La suma de precio y la suma de flete en limpio.items son iguales a las de
     crudo.items (price y freight_value).
  4. La suma de total_pagado en limpio.pagos es igual a la suma de payment_value
     en crudo.pagos.
  5. En limpio.resenas y en limpio.pagos, id_pedido no se repite.
  6. Toda calificacion esta entre 1 y 5 y no hay precio ni flete negativos.
  7. Ningun pedido tiene fecha_entrega anterior a fecha_compra.
  8. Todo item encuentra su pedido en limpio.pedidos, su producto en
     limpio.productos y su vendedor en limpio.vendedores.

Garantias de este script:
  - Abre la base con read_only=True: el motor rechaza cualquier escritura.
  - No corrige datos ni crea, altera o borra tablas.
  - Es re-ejecutable: siempre reescribe el informe completo.
  - Termina con codigo 0 aunque alguna regla quede incumplida; el veredicto
    viaja en el informe (la aplicacion lo lee de ahi).

Uso: uv run python pipeline/03_validar.py
"""

from __future__ import annotations

import sys
from datetime import date, datetime
from decimal import Decimal
from pathlib import Path

import duckdb

RAIZ = Path(__file__).resolve().parent.parent
RUTA_BD = RAIZ / "olist.duckdb"
RUTA_INFORME = RAIZ / "reportes" / "reporte_validacion.md"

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
TABLAS_LIMPIO = list(TABLAS_CRUDO)


# ---------------------------------------------------------------------------
# Utilidades de formato (estilo 13.591.643,70)
# ---------------------------------------------------------------------------
def fmt_entero(valor) -> str:
    return f"{int(valor):,}".replace(",", ".")


def fmt_monto(valor) -> str:
    if valor is None:
        return "—"
    texto = f"{Decimal(valor):,.2f}"
    return texto.replace(",", "X").replace(".", ",").replace("X", ".")


def fmt_fecha(valor) -> str:
    return "—" if valor is None else str(valor)


# ---------------------------------------------------------------------------
# Huella del estado de la base (para demostrar que no se modifico nada)
# ---------------------------------------------------------------------------
def huella(con: duckdb.DuckDBPyConnection) -> dict:
    estado = {}
    for esquema, tablas in (("crudo", TABLAS_CRUDO), ("limpio", TABLAS_LIMPIO)):
        for tabla in tablas:
            filas = con.execute(
                f'select count(*) from "{esquema}"."{tabla}"'
            ).fetchone()[0]
            columnas = con.execute(
                """
                select count(*) from information_schema.columns
                where table_schema = ? and table_name = ?
                """,
                [esquema, tabla],
            ).fetchone()[0]
            estado[f"{esquema}.{tabla}"] = (int(filas), int(columnas))
    return estado


def bloque_ejemplos(cabeceras: list[str], filas: list[tuple]) -> str:
    if not filas:
        return "_Sin ejemplos: la regla no tiene filas incumplidoras._\n"
    lineas = [
        "| " + " | ".join(cabeceras) + " |",
        "|" + "|".join(["---"] * len(cabeceras)) + "|",
    ]
    for fila in filas:
        celdas = []
        for valor in fila:
            if isinstance(valor, Decimal):
                celdas.append(fmt_monto(valor))
            elif isinstance(valor, int):
                celdas.append(fmt_entero(valor))
            else:
                celdas.append(fmt_fecha(valor))
        lineas.append("| " + " | ".join(celdas) + " |")
    return "\n".join(lineas) + "\n"


# ---------------------------------------------------------------------------
# Reglas
# ---------------------------------------------------------------------------
def evaluar(con: duckdb.DuckDBPyConnection) -> list[dict]:
    reglas: list[dict] = []

    # --- Regla 1 -----------------------------------------------------------
    n_crudo = con.execute("select count(*) from crudo.pedidos").fetchone()[0]
    n_limpio = con.execute("select count(*) from limpio.pedidos").fetchone()[0]
    claves_distintas = con.execute(
        "select count(distinct id_pedido) from limpio.pedidos"
    ).fetchone()[0]
    nulos_clave = con.execute(
        "select count(*) from limpio.pedidos where id_pedido is null"
    ).fetchone()[0]
    pedidos_repetidos = con.execute(
        """
        select count(*) from (
            select id_pedido from limpio.pedidos
            group by id_pedido having count(*) > 1
        )
        """
    ).fetchone()[0]
    ejemplos_1 = con.execute(
        """
        select id_pedido, count(*) as repeticiones
        from limpio.pedidos
        group by id_pedido having count(*) > 1
        order by repeticiones desc, id_pedido
        limit 5
        """
    ).fetchall()
    aprobada_1 = (
        n_crudo == n_limpio
        and pedidos_repetidos == 0
        and nulos_clave == 0
        and claves_distintas == n_limpio
    )
    reglas.append(
        {
            "numero": 1,
            "nombre": "Filas y unicidad de `limpio.pedidos`",
            "definicion": (
                "`count(*)` de `limpio.pedidos` igual a `count(*)` de `crudo.pedidos`; "
                "`count(distinct id_pedido)` igual al número de filas; "
                "`count(*)` de `id_pedido` nulos igual a 0."
            ),
            "aprobada": aprobada_1,
            "cifra": (
                f"crudo {fmt_entero(n_crudo)} / limpio {fmt_entero(n_limpio)} filas; "
                f"{fmt_entero(claves_distintas)} claves distintas; "
                f"{fmt_entero(pedidos_repetidos)} claves repetidas; "
                f"{fmt_entero(nulos_clave)} nulos"
            ),
            "detalle": [
                f"Filas en `crudo.pedidos`: **{fmt_entero(n_crudo)}**.",
                f"Filas en `limpio.pedidos`: **{fmt_entero(n_limpio)}**.",
                f"Valores distintos de `id_pedido`: **{fmt_entero(claves_distintas)}**.",
                f"Claves `id_pedido` repetidas: **{fmt_entero(pedidos_repetidos)}**.",
                f"Valores nulos en `id_pedido`: **{fmt_entero(nulos_clave)}**.",
            ],
            "ejemplos": (["id_pedido", "repeticiones"], ejemplos_1),
        }
    )

    # --- Regla 2 -----------------------------------------------------------
    n_items_crudo = con.execute("select count(*) from crudo.items").fetchone()[0]
    n_items_limpio = con.execute("select count(*) from limpio.items").fetchone()[0]
    aprobada_2 = n_items_crudo == n_items_limpio
    solo_crudo = con.execute(
        """
        select order_id from crudo.items
        except select id_pedido from limpio.items
        limit 5
        """
    ).fetchall()
    solo_limpio = con.execute(
        """
        select id_pedido from limpio.items
        except select order_id from crudo.items
        limit 5
        """
    ).fetchall()
    ejemplos_2 = [("solo en crudo",) + tuple(r) for r in solo_crudo] + [
        ("solo en limpio",) + tuple(r) for r in solo_limpio
    ]
    reglas.append(
        {
            "numero": 2,
            "nombre": "Filas de `limpio.items`",
            "definicion": "`count(*)` de `limpio.items` igual a `count(*)` de `crudo.items`.",
            "aprobada": aprobada_2,
            "cifra": (
                f"crudo {fmt_entero(n_items_crudo)} / limpio {fmt_entero(n_items_limpio)} filas"
            ),
            "detalle": [
                f"Filas en `crudo.items`: **{fmt_entero(n_items_crudo)}**.",
                f"Filas en `limpio.items`: **{fmt_entero(n_items_limpio)}**.",
                f"Diferencia: **{fmt_entero(n_items_limpio - n_items_crudo)}** filas.",
            ],
            "ejemplos": (["origen", "id_pedido"], ejemplos_2),
        }
    )

    # --- Regla 3 -----------------------------------------------------------
    precio_crudo, flete_crudo = con.execute(
        """
        select sum(cast(price as decimal(18,2))),
               sum(cast(freight_value as decimal(18,2)))
        from crudo.items
        """
    ).fetchone()
    precio_limpio, flete_limpio = con.execute(
        "select sum(precio), sum(flete) from limpio.items"
    ).fetchone()
    aprobada_3 = precio_crudo == precio_limpio and flete_crudo == flete_limpio
    ejemplos_3 = con.execute(
        """
        with c as (
            select order_id,
                   sum(cast(price as decimal(18,2))) as precio,
                   sum(cast(freight_value as decimal(18,2))) as flete
            from crudo.items group by order_id
        ), l as (
            select id_pedido, sum(precio) as precio, sum(flete) as flete
            from limpio.items group by id_pedido
        )
        select coalesce(c.order_id, l.id_pedido) as id_pedido,
               c.precio as precio_crudo, l.precio as precio_limpio,
               c.flete as flete_crudo, l.flete as flete_limpio
        from c full outer join l on c.order_id = l.id_pedido
        where c.precio is distinct from l.precio
           or c.flete is distinct from l.flete
        order by id_pedido
        limit 5
        """
    ).fetchall()
    reglas.append(
        {
            "numero": 3,
            "nombre": "Sumas de precio y flete de `items`",
            "definicion": (
                "`sum(cast(price as decimal(18,2)))` y "
                "`sum(cast(freight_value as decimal(18,2)))` de `crudo.items` comparados "
                "con `sum(precio)` y `sum(flete)` de `limpio.items`, con igualdad exacta."
            ),
            "aprobada": aprobada_3,
            "cifra": (
                f"precio {fmt_monto(precio_crudo)} = {fmt_monto(precio_limpio)}; "
                f"flete {fmt_monto(flete_crudo)} = {fmt_monto(flete_limpio)}"
            ),
            "detalle": [
                f"Suma de `precio` — crudo: **{fmt_monto(precio_crudo)}** / limpio: **{fmt_monto(precio_limpio)}** / diferencia: **{fmt_monto(precio_limpio - precio_crudo)}**.",
                f"Suma de `flete` — crudo: **{fmt_monto(flete_crudo)}** / limpio: **{fmt_monto(flete_limpio)}** / diferencia: **{fmt_monto(flete_limpio - flete_crudo)}**.",
            ],
            "ejemplos": (
                [
                    "id_pedido",
                    "precio_crudo",
                    "precio_limpio",
                    "flete_crudo",
                    "flete_limpio",
                ],
                ejemplos_3,
            ),
        }
    )

    # --- Regla 4 -----------------------------------------------------------
    pagos_crudo = con.execute(
        "select sum(cast(payment_value as decimal(18,2))) from crudo.pagos"
    ).fetchone()[0]
    pagos_limpio = con.execute(
        "select sum(total_pagado) from limpio.pagos"
    ).fetchone()[0]
    aprobada_4 = pagos_crudo == pagos_limpio
    ejemplos_4 = con.execute(
        """
        with c as (
            select order_id, sum(cast(payment_value as decimal(18,2))) as total
            from crudo.pagos group by order_id
        ), l as (
            select id_pedido, sum(total_pagado) as total
            from limpio.pagos group by id_pedido
        )
        select coalesce(c.order_id, l.id_pedido) as id_pedido,
               c.total as total_crudo, l.total as total_limpio
        from c full outer join l on c.order_id = l.id_pedido
        where c.total is distinct from l.total
        order by id_pedido
        limit 5
        """
    ).fetchall()
    reglas.append(
        {
            "numero": 4,
            "nombre": "Suma de pagos de `pagos`",
            "definicion": (
                "`sum(cast(payment_value as decimal(18,2)))` de `crudo.pagos` comparada con "
                "`sum(total_pagado)` de `limpio.pagos`, con igualdad exacta."
            ),
            "aprobada": aprobada_4,
            "cifra": (
                f"pagos {fmt_monto(pagos_crudo)} = {fmt_monto(pagos_limpio)}"
            ),
            "detalle": [
                f"Suma de pagos — crudo: **{fmt_monto(pagos_crudo)}** / limpio: **{fmt_monto(pagos_limpio)}** / diferencia: **{fmt_monto(pagos_limpio - pagos_crudo)}**.",
            ],
            "ejemplos": (
                ["id_pedido", "total_crudo", "total_limpio"],
                ejemplos_4,
            ),
        }
    )

    # --- Regla 5 -----------------------------------------------------------
    resenas_filas = con.execute("select count(*) from limpio.resenas").fetchone()[0]
    resenas_dup = con.execute(
        """
        select count(*) from (
            select id_pedido from limpio.resenas
            group by id_pedido having count(*) > 1
        )
        """
    ).fetchone()[0]
    pagos_filas = con.execute("select count(*) from limpio.pagos").fetchone()[0]
    pagos_dup = con.execute(
        """
        select count(*) from (
            select id_pedido from limpio.pagos
            group by id_pedido having count(*) > 1
        )
        """
    ).fetchone()[0]
    aprobada_5 = resenas_dup == 0 and pagos_dup == 0
    ejemplos_5 = con.execute(
        """
        select 'resenas' as tabla, id_pedido, count(*) as repeticiones
        from limpio.resenas group by id_pedido having count(*) > 1
        union all
        select 'pagos' as tabla, id_pedido, count(*) as repeticiones
        from limpio.pagos group by id_pedido having count(*) > 1
        order by tabla, repeticiones desc, id_pedido
        limit 5
        """
    ).fetchall()
    reglas.append(
        {
            "numero": 5,
            "nombre": "Unicidad de `id_pedido` en `resenas` y `pagos`",
            "definicion": (
                "`count(*)` de grupos `id_pedido` con más de una fila en `limpio.resenas` "
                "igual a 0 y lo mismo en `limpio.pagos`."
            ),
            "aprobada": aprobada_5,
            "cifra": (
                f"`resenas` {fmt_entero(resenas_filas)} filas / {fmt_entero(resenas_dup)} repetidos; "
                f"`pagos` {fmt_entero(pagos_filas)} filas / {fmt_entero(pagos_dup)} repetidos"
            ),
            "detalle": [
                f"`limpio.resenas`: **{fmt_entero(resenas_filas)}** filas, **{fmt_entero(resenas_dup)}** `id_pedido` repetidos.",
                f"`limpio.pagos`: **{fmt_entero(pagos_filas)}** filas, **{fmt_entero(pagos_dup)}** `id_pedido` repetidos.",
            ],
            "ejemplos": (["tabla", "id_pedido", "repeticiones"], ejemplos_5),
        }
    )

    # --- Regla 6 -----------------------------------------------------------
    calif_malas = con.execute(
        "select count(*) from limpio.resenas where calificacion is null or calificacion < 1 or calificacion > 5"
    ).fetchone()[0]
    montos_malos = con.execute(
        "select count(*) from limpio.items where precio is null or flete is null or precio < 0 or flete < 0"
    ).fetchone()[0]
    distribucion = con.execute(
        """
        select calificacion, count(*) from limpio.resenas
        group by calificacion order by calificacion
        """
    ).fetchall()
    min_precio, min_flete = con.execute(
        "select min(precio), min(flete) from limpio.items"
    ).fetchone()
    aprobada_6 = calif_malas == 0 and montos_malos == 0
    ejemplos_6 = con.execute(
        """
        select 'resenas' as tabla, id_pedido, cast(calificacion as varchar) as valor,
               'calificacion fuera de 1..5' as motivo
        from limpio.resenas
        where calificacion is null or calificacion < 1 or calificacion > 5
        union all
        select 'items' as tabla, id_pedido,
               'precio=' || cast(precio as varchar) || ' flete=' || cast(flete as varchar),
               'monto nulo o negativo'
        from limpio.items
        where precio is null or flete is null or precio < 0 or flete < 0
        order by tabla, id_pedido
        limit 5
        """
    ).fetchall()
    distribucion_txt = "; ".join(
        f"{int(c)} → {fmt_entero(n)}" for c, n in distribucion
    )
    reglas.append(
        {
            "numero": 6,
            "nombre": "Rangos de `calificacion`, `precio` y `flete`",
            "definicion": (
                "`calificacion` entre 1 y 5 en `limpio.resenas`; `precio` y `flete` "
                "no negativos en `limpio.items`. Se cuentan las filas que incumplen."
            ),
            "aprobada": aprobada_6,
            "cifra": (
                f"{fmt_entero(calif_malas)} calificaciones fuera de rango; "
                f"{fmt_entero(montos_malos)} items con monto negativo o nulo"
            ),
            "detalle": [
                f"Reseñas con `calificacion` nula o fuera de 1..5: **{fmt_entero(calif_malas)}**.",
                f"Distribución de `calificacion`: {distribucion_txt}.",
                f"Items con `precio` o `flete` nulo o negativo: **{fmt_entero(montos_malos)}**.",
                f"Mínimos observados: `precio` = **{fmt_monto(min_precio)}**, `flete` = **{fmt_monto(min_flete)}**.",
            ],
            "ejemplos": (["tabla", "id_pedido", "valor", "motivo"], ejemplos_6),
        }
    )

    # --- Regla 7 -----------------------------------------------------------
    entregas_antes = con.execute(
        "select count(*) from limpio.pedidos where fecha_entrega < fecha_compra"
    ).fetchone()[0]
    sin_compra = con.execute(
        "select count(*) from limpio.pedidos where fecha_compra is null"
    ).fetchone()[0]
    con_entrega = con.execute(
        "select count(*) from limpio.pedidos where fecha_entrega is not null"
    ).fetchone()[0]
    aprobada_7 = entregas_antes == 0
    ejemplos_7 = con.execute(
        """
        select id_pedido, fecha_compra, fecha_entrega, estado
        from limpio.pedidos
        where fecha_entrega < fecha_compra
        order by fecha_compra, id_pedido
        limit 5
        """
    ).fetchall()
    reglas.append(
        {
            "numero": 7,
            "nombre": "Coherencia temporal de la entrega",
            "definicion": (
                "`count(*)` de filas de `limpio.pedidos` con "
                "`fecha_entrega < fecha_compra` igual a 0. Las entregas nulas no cuentan."
            ),
            "aprobada": aprobada_7,
            "cifra": f"{fmt_entero(entregas_antes)} pedidos con entrega anterior a la compra",
            "detalle": [
                f"Pedidos con `fecha_entrega < fecha_compra`: **{fmt_entero(entregas_antes)}**.",
                f"Pedidos con `fecha_entrega` no nula (universo comparado): **{fmt_entero(con_entrega)}** de {fmt_entero(n_limpio)}.",
                f"Pedidos con `fecha_compra` nula: **{fmt_entero(sin_compra)}**.",
                "Los pedidos sin `fecha_entrega` no se cuentan como incumplimiento: la ausencia de entrega es un hecho de negocio, no una fecha incoherente.",
            ],
            "ejemplos": (
                ["id_pedido", "fecha_compra", "fecha_entrega", "estado"],
                ejemplos_7,
            ),
        }
    )

    # --- Regla 8 -----------------------------------------------------------
    items_sin_pedido = con.execute(
        """
        select count(*) from limpio.items i
        left join limpio.pedidos p on i.id_pedido = p.id_pedido
        where p.id_pedido is null
        """
    ).fetchone()[0]
    items_sin_producto = con.execute(
        """
        select count(*) from limpio.items i
        left join limpio.productos p on i.id_producto = p.id_producto
        where p.id_producto is null
        """
    ).fetchone()[0]
    items_sin_vendedor = con.execute(
        """
        select count(*) from limpio.items i
        left join limpio.vendedores v on i.id_vendedor = v.id_vendedor
        where v.id_vendedor is null
        """
    ).fetchone()[0]
    items_huerfanos = con.execute(
        """
        select count(*) from limpio.items i
        left join limpio.pedidos p on i.id_pedido = p.id_pedido
        left join limpio.productos pr on i.id_producto = pr.id_producto
        left join limpio.vendedores v on i.id_vendedor = v.id_vendedor
        where p.id_pedido is null or pr.id_producto is null or v.id_vendedor is null
        """
    ).fetchone()[0]
    aprobada_8 = items_huerfanos == 0
    ejemplos_8 = con.execute(
        """
        select i.id_pedido, i.numero_item, i.id_producto, i.id_vendedor,
               trim(
                   case when p.id_pedido is null then 'sin pedido ' else '' end ||
                   case when pr.id_producto is null then 'sin producto ' else '' end ||
                   case when v.id_vendedor is null then 'sin vendedor' else '' end
               ) as motivo
        from limpio.items i
        left join limpio.pedidos p on i.id_pedido = p.id_pedido
        left join limpio.productos pr on i.id_producto = pr.id_producto
        left join limpio.vendedores v on i.id_vendedor = v.id_vendedor
        where p.id_pedido is null or pr.id_producto is null or v.id_vendedor is null
        order by i.id_pedido, i.numero_item
        limit 5
        """
    ).fetchall()
    reglas.append(
        {
            "numero": 8,
            "nombre": "Integridad referencial de `items`",
            "definicion": (
                "`left join` de `limpio.items` contra `limpio.pedidos` (`id_pedido`), "
                "`limpio.productos` (`id_producto`) y `limpio.vendedores` (`id_vendedor`); "
                "se cuentan los items que no encuentran ninguna de las tres claves."
            ),
            "aprobada": aprobada_8,
            "cifra": (
                f"{fmt_entero(items_sin_pedido)} items sin pedido, "
                f"{fmt_entero(items_sin_producto)} sin producto, "
                f"{fmt_entero(items_sin_vendedor)} sin vendedor"
            ),
            "detalle": [
                f"Items sin pedido en `limpio.pedidos`: **{fmt_entero(items_sin_pedido)}**.",
                f"Items sin producto en `limpio.productos`: **{fmt_entero(items_sin_producto)}**.",
                f"Items sin vendedor en `limpio.vendedores`: **{fmt_entero(items_sin_vendedor)}**.",
                f"Items con al menos una clave sin resolver: **{fmt_entero(items_huerfanos)}** de {fmt_entero(n_items_limpio)}.",
            ],
            "ejemplos": (
                ["id_pedido", "numero_item", "id_producto", "id_vendedor", "motivo"],
                ejemplos_8,
            ),
        }
    )

    for regla in reglas:
        regla["resultado"] = "APROBADA" if regla["aprobada"] else "FALLIDA"

    return reglas


# ---------------------------------------------------------------------------
# Informe
# ---------------------------------------------------------------------------
def construir_informe(reglas: list[dict], sumas: dict, huella_ok: bool, huella_txt: dict) -> str:
    hoy = date.today().isoformat()
    hora = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    total = len(reglas)
    aprobadas = sum(1 for r in reglas if r["aprobada"])
    fallidas = total - aprobadas
    veredicto_ok = fallidas == 0

    lineas: list[str] = []
    lineas.append("# Reporte de validación — capa limpia (pasada A)")
    lineas.append("")
    lineas.append("**Proyecto:** pipeline de datos Olist  ")
    lineas.append("**Fecha:** " + hoy + "  ")
    lineas.append("**Etapa:** 3 de 7 — validador, pasada A  ")
    lineas.append("**Alcance:** únicamente el esquema `limpio` de `olist.duckdb`.  ")
    lineas.append(
        "Las reglas 1 a 4 contrastan `limpio` contra el esquema `crudo` de solo lectura. "
        "El esquema `estrella` no forma parte de esta pasada.  "
    )
    lineas.append("**Base de datos:** `olist.duckdb`, abierta en modo solo lectura.  ")
    lineas.append("**Script que reproduce este informe:** `pipeline/03_validar.py`  ")
    lineas.append("**Ejecución:** `uv run python pipeline/03_validar.py`  ")
    lineas.append(f"**Corrida que generó este archivo:** {hora}  ")
    lineas.append("")
    lineas.append("---")
    lineas.append("")
    lineas.append("## 1. Resumen de las 8 reglas")
    lineas.append("")
    lineas.append(
        f"Reglas aprobadas: **{aprobadas} de {total}**. "
        f"Reglas incumplidas: **{fallidas}**."
    )
    lineas.append("")
    lineas.append("| # | Regla | Resultado | Cifra que lo demuestra |")
    lineas.append("|---|---|---|---|")
    for r in reglas:
        lineas.append(
            f"| {r['numero']} | {r['nombre']} | **{r['resultado']}** | {r['cifra']} |"
        )
    lineas.append("")
    lineas.append("---")
    lineas.append("")
    lineas.append("## 2. Detalle por regla")
    for r in reglas:
        lineas.append("")
        lineas.append(f"### Regla {r['numero']} — {r['nombre']}")
        lineas.append("")
        lineas.append(f"**Definición:** {r['definicion']}")
        lineas.append("")
        lineas.append("**Cifras:**")
        for d in r["detalle"]:
            lineas.append(f"- {d}")
        lineas.append("")
        lineas.append(f"**Resultado: {r['resultado']}.**")
        if not r["aprobada"]:
            cabeceras, filas = r["ejemplos"]
            lineas.append("Filas incumplidoras (5 ejemplos):")
            lineas.append("")
            lineas.append(bloque_ejemplos(cabeceras, filas))
    lineas.append("")
    lineas.append("---")
    lineas.append("")
    lineas.append("## 3. Las tres sumas de control (reglas 3 y 4)")
    lineas.append("")
    lineas.append("| Concepto | Suma en `crudo` | Suma en `limpio` | Diferencia |")
    lineas.append("|---|---:|---:|---:|")
    lineas.append(
        f"| Suma de precio (`price` / `precio`) | {fmt_monto(sumas['precio_crudo'])} "
        f"| {fmt_monto(sumas['precio_limpio'])} "
        f"| {fmt_monto(sumas['precio_limpio'] - sumas['precio_crudo'])} |"
    )
    lineas.append(
        f"| Suma de flete (`freight_value` / `flete`) | {fmt_monto(sumas['flete_crudo'])} "
        f"| {fmt_monto(sumas['flete_limpio'])} "
        f"| {fmt_monto(sumas['flete_limpio'] - sumas['flete_crudo'])} |"
    )
    lineas.append(
        f"| Suma de pagos (`payment_value` / `total_pagado`) | {fmt_monto(sumas['pagos_crudo'])} "
        f"| {fmt_monto(sumas['pagos_limpio'])} "
        f"| {fmt_monto(sumas['pagos_limpio'] - sumas['pagos_crudo'])} |"
    )
    lineas.append("")
    lineas.append(
        "Las comparaciones se hacen con `DECIMAL(18,2)` y `=` exacto: no se aplica "
        "redondeo ni tolerancia en estas tres sumas globales."
    )
    lineas.append("")
    lineas.append("---")
    lineas.append("")
    lineas.append("## 4. Ejemplos de reglas incumplidas")
    lineas.append("")
    if fallidas == 0:
        lineas.append(
            "Ninguna regla quedó incumplida, por lo que no hay filas de ejemplo que mostrar. "
            "Los bloques de 5 ejemplos se emiten automáticamente cuando una regla falla."
        )
    else:
        for r in reglas:
            if r["aprobada"]:
                continue
            cabeceras, filas = r["ejemplos"]
            lineas.append(f"### Regla {r['numero']} — {r['nombre']}")
            lineas.append("")
            lineas.append(f"**{r['resultado']}** con la cifra: {r['cifra']}.")
            lineas.append("")
            lineas.append("Primeros 5 ejemplos de filas incumplidoras:")
            lineas.append("")
            lineas.append(bloque_ejemplos(cabeceras, filas))
            lineas.append("")
    lineas.append("")
    lineas.append("---")
    lineas.append("")
    lineas.append("## 5. Confirmación de no modificación")
    lineas.append("")
    lineas.append(
        "- La conexión se abrió con `duckdb.connect(..., read_only=True)`; el motor rechaza "
        "cualquier `CREATE`, `INSERT`, `UPDATE`, `DELETE` o `ALTER` sobre esta base."
    )
    lineas.append(
        "- El script no contiene ninguna sentencia de escritura: solo ejecuta `SELECT` y "
        "consultas de metadatos en `information_schema`."
    )
    lineas.append(
        "- Se tomó una huella (filas y columnas) de las 8 tablas de `crudo` y las 8 de `limpio` "
        "al inicio y al final de la corrida. Las dos huellas son idénticas: "
        + ("**confirmado**." if huella_ok else "**no coinciden, revisar**.")
    )
    lineas.append("")
    lineas.append("Huella final de la corrida:")
    lineas.append("")
    lineas.append("| Tabla | Filas | Columnas |")
    lineas.append("|---|---:|---:|")
    for nombre, (filas, columnas) in huella_txt.items():
        lineas.append(f"| `{nombre}` | {fmt_entero(filas)} | {fmt_entero(columnas)} |")
    lineas.append("")
    lineas.append(
        "- No se corrigió ningún dato: los valores se leyeron tal como están en la base. "
        "Este script no imputa, normaliza ni descarta filas."
    )
    lineas.append("- No se modificó ningún archivo de `Insumos/`.")
    lineas.append("")
    lineas.append("---")
    lineas.append("")
    lineas.append("## 6. Veredicto sobre la capa `limpio`")
    lineas.append("")
    if veredicto_ok:
        lineas.append(
            f"**La capa `limpio` HABILITA al modelador.** Las {total} reglas de la pasada A "
            "quedaron aprobadas: los pedidos y los items conservan sus filas, las claves de "
            "pedido son únicas en `pedidos`, `pagos` y `resenas`, las sumas de precio, flete y "
            "pagos coinciden al centavo con `crudo`, no hay calificaciones fuera de rango ni "
            "montos negativos, no hay entregas anteriores a la compra y todo item encuentra su "
            "pedido, producto y vendedor. La etapa 4 puede construirse leyendo solo `limpio`."
        )
    else:
        lineas.append(
            f"**La capa `limpio` NO HABILITA al modelador.** {fallidas} de {total} reglas "
            "quedaron incumplidas; la etapa 4 no debe iniciarse hasta que la capa `limpio` "
            "se corrija y esta validación se repita con todas las reglas aprobadas."
        )
    lineas.append("")
    lineas.append("---")
    lineas.append("")
    lineas.append("## 7. Observaciones fuera de alcance")
    lineas.append("")
    lineas.append(
        "- La incidencia abierta en la bitácora de la etapa 2 sigue presente: 1 vendedor "
        "(`ceb7b4fb9401cd378de7886317ad1b47`, estado `RJ`) tiene `ciudad = '4482255'`, "
        "un valor puramente numérico heredado del origen. No incumple ninguna de las 8 reglas "
        "de esta pasada: no altera conteos, claves, montos ni integridad referencial. Queda "
        "para decisión del usuario y no impide construir la etapa 4."
    )
    lineas.append(
        "- La capa `estrella` no se evalúa en esta pasada; sus reglas de grano, conteo e "
        "integridad corresponden a la pasada B."
    )
    lineas.append("")
    lineas.append("---")
    lineas.append("")
    lineas.append(
        "*Informe generado automáticamente por `pipeline/03_validar.py`. "
        "Cada regla termina en APROBADA o en su contrario, con la cifra exacta que lo demuestra.*"
    )
    lineas.append("")
    return "\n".join(lineas)


# ---------------------------------------------------------------------------
def main() -> int:
    if not RUTA_BD.exists():
        print(f"ERROR: no existe la base {RUTA_BD}", file=sys.stderr)
        return 1

    con = duckdb.connect(str(RUTA_BD), read_only=True)
    try:
        huella_inicial = huella(con)
        reglas = evaluar(con)

        sumas = {
            "precio_crudo": con.execute(
                "select sum(cast(price as decimal(18,2))) from crudo.items"
            ).fetchone()[0],
            "flete_crudo": con.execute(
                "select sum(cast(freight_value as decimal(18,2))) from crudo.items"
            ).fetchone()[0],
            "precio_limpio": con.execute(
                "select sum(precio) from limpio.items"
            ).fetchone()[0],
            "flete_limpio": con.execute(
                "select sum(flete) from limpio.items"
            ).fetchone()[0],
            "pagos_crudo": con.execute(
                "select sum(cast(payment_value as decimal(18,2))) from crudo.pagos"
            ).fetchone()[0],
            "pagos_limpio": con.execute(
                "select sum(total_pagado) from limpio.pagos"
            ).fetchone()[0],
        }

        huella_final = huella(con)
    finally:
        con.close()

    huella_ok = huella_inicial == huella_final

    RUTA_INFORME.parent.mkdir(parents=True, exist_ok=True)
    RUTA_INFORME.write_text(
        construir_informe(reglas, sumas, huella_ok, huella_final), encoding="utf-8"
    )

    print("Validacion de la capa limpia (pasada A)")
    print("=" * 72)
    for r in reglas:
        print(f"Regla {r['numero']}: {r['resultado']:<8} | {r['cifra']}")
    print("=" * 72)
    print(f"Precio crudo/limpio : {fmt_monto(sumas['precio_crudo'])} / {fmt_monto(sumas['precio_limpio'])}")
    print(f"Flete  crudo/limpio : {fmt_monto(sumas['flete_crudo'])} / {fmt_monto(sumas['flete_limpio'])}")
    print(f"Pagos  crudo/limpio : {fmt_monto(sumas['pagos_crudo'])} / {fmt_monto(sumas['pagos_limpio'])}")
    print(f"Huella crudo/limpio identica: {huella_ok}")
    aprobadas = sum(1 for r in reglas if r["aprobada"])
    print(f"Reglas aprobadas: {aprobadas} de {len(reglas)}")
    print(f"Informe escrito en: {RUTA_INFORME.relative_to(RAIZ)}")
    if aprobadas == len(reglas):
        print("Veredicto: la capa limpio HABILITA al modelador.")
    else:
        print("Veredicto: la capa limpio NO habilita al modelador.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
