"""Consultas de negocio del tablero sobre las tablas resumen del esquema ``estrella``.

Una funcion por bloque del contrato de ``/api/datos``. Todas reciben el
anio (entero o ``None``) y el estado (UF o ``None``) ya validados, usan
parametros ``%(nombre)s`` y solo ejecutan ``SELECT``/``WITH`` sobre las
tablas ``resumen_*`` creadas por ``pipeline/06_resumenes_supabase.py``,
que conservan exactamente las definiciones de negocio originales:

- ventas = ``sum(precio)`` de ``hechos_ventas``; el flete va aparte.
- pedidos = ``count(distinct id_pedido)`` de ``hechos_ventas``.
- ticket = ventas / pedidos.
- clientes = ``count(distinct id_cliente_unico)``.
- Las preguntas 4, 5 y 6 se calculan por pedido: universo ``DISTINCT
  id_pedido`` unido a ``dim_pedido`` (nunca por item).
- Anio por rango de fechas sobre ``hechos_ventas.fecha_compra``.

Los filtros y los paneles completos se guardan 600 s en memoria por proceso.
"""

from __future__ import annotations

import copy
import threading
import time
from datetime import datetime, timezone
from decimal import Decimal
from typing import Any

from ..config import (
    ESQUEMA,
    LIMITE_LISTA,
    LIMITE_PAGOS,
    MONEDA,
    TTL_CACHE_SEGUNDOS,
)
from .db import consultar, get_connection

# ---------------------------------------------------------------------------
# Piezas SQL (solo texto constante) sobre las tablas resumen del esquema.
# ---------------------------------------------------------------------------
# Las sumas de pedidos distintos son exactas porque cada pedido pertenece a un
# unico anio, mes y estado de cliente. Los clientes distintos no son aditivos
# entre celdas; por eso resumen_indicadores y resumen_estados ya incluyen las
# combinaciones de filtro precalculadas.

_SQL_ANIOS = f"""
SELECT anio
FROM {ESQUEMA}.resumen_indicadores
WHERE anio IS NOT NULL AND estado IS NULL
ORDER BY anio
"""

_SQL_ESTADOS = f"""
SELECT estado
FROM {ESQUEMA}.resumen_indicadores
WHERE anio IS NULL AND estado IS NOT NULL
ORDER BY estado
"""

_SQL_INDICADORES = f"""
SELECT
    ventas,
    flete,
    pedidos,
    clientes,
    calificacion_promedio,
    porcentaje_entrega_tardia
FROM {ESQUEMA}.resumen_indicadores
WHERE anio IS NOT DISTINCT FROM %(anio)s::integer
  AND estado IS NOT DISTINCT FROM %(estado)s::text
"""

_SQL_VENTAS_MES = f"""
SELECT
    r.anio,
    r.mes,
    sum(r.ventas) AS ventas,
    sum(r.pedidos) AS pedidos
FROM {ESQUEMA}.resumen_ventas_mes r
WHERE (%(anio)s::integer IS NULL OR r.anio = %(anio)s::integer)
  AND (%(estado)s::text IS NULL OR r.estado = %(estado)s::text)
GROUP BY r.anio, r.mes
ORDER BY r.anio, r.mes
"""

_SQL_CATEGORIAS = f"""
SELECT r.categoria, sum(r.ventas) AS ventas
FROM {ESQUEMA}.resumen_categorias r
WHERE (%(anio)s::integer IS NULL OR r.anio = %(anio)s::integer)
  AND (%(estado)s::text IS NULL OR r.estado = %(estado)s::text)
GROUP BY r.categoria
ORDER BY ventas DESC, r.categoria ASC
"""

_SQL_ESTADOS_VENTAS = f"""
SELECT r.estado, r.clientes, r.ventas
FROM {ESQUEMA}.resumen_estados r
WHERE r.anio IS NOT DISTINCT FROM %(anio)s::integer
  AND (%(estado)s::text IS NULL OR r.estado = %(estado)s::text)
ORDER BY r.ventas DESC, r.estado ASC
"""

_SQL_PAGOS = f"""
SELECT r.tipo_pago, sum(r.pedidos) AS pedidos
FROM {ESQUEMA}.resumen_pagos r
WHERE (%(anio)s::integer IS NULL OR r.anio = %(anio)s::integer)
  AND (%(estado)s::text IS NULL OR r.estado = %(estado)s::text)
GROUP BY r.tipo_pago
ORDER BY pedidos DESC, r.tipo_pago ASC
"""

# Pagos sin filtros: el contrato (arquitectura 4.7) usa todos los pedidos con
# pago de dim_pedido (99.440), incluidos los 775 pedidos sin items que no
# pueden asignarse a un anio ni a un estado. Con filtros se usa el universo.
_SQL_PAGOS_TODOS = f"""
SELECT tipo_pago, pedidos
FROM {ESQUEMA}.resumen_pagos_todos
ORDER BY pedidos DESC, tipo_pago ASC
"""

_SQL_ENTREGA_MES = f"""
SELECT
    r.anio,
    r.mes,
    sum(r.suma_dias)::numeric / NULLIF(sum(r.pedidos_medidos), 0) AS dias_promedio,
    sum(r.pedidos_tardios) * 100.0 / NULLIF(sum(r.pedidos_medidos), 0) AS porcentaje_tardio,
    sum(r.pedidos_medidos) AS pedidos_medidos
FROM {ESQUEMA}.resumen_entrega_mes r
WHERE (%(anio)s::integer IS NULL OR r.anio = %(anio)s::integer)
  AND (%(estado)s::text IS NULL OR r.estado = %(estado)s::text)
GROUP BY r.anio, r.mes
ORDER BY r.anio, r.mes
"""

_SQL_SATISFACCION = f"""
SELECT
    c1,
    c2,
    c3,
    c4,
    c5,
    con_calificacion,
    promedio,
    promedio_a_tiempo,
    promedio_tardio
FROM {ESQUEMA}.resumen_satisfaccion
WHERE anio IS NOT DISTINCT FROM %(anio)s::integer
  AND estado IS NOT DISTINCT FROM %(estado)s::text
"""

_SQL_VENDEDORES = f"""
SELECT
    v.id_vendedor,
    v.ciudad,
    v.estado,
    sum(r.ventas) AS ventas,
    sum(r.pedidos) AS pedidos,
    count(*) OVER () AS total_vendedores
FROM {ESQUEMA}.resumen_vendedores r
JOIN {ESQUEMA}.dim_vendedor v ON v.id_vendedor = r.id_vendedor
WHERE (%(anio)s::integer IS NULL OR r.anio = %(anio)s::integer)
  AND (%(estado)s::text IS NULL OR r.estado = %(estado)s::text)
GROUP BY v.id_vendedor, v.ciudad, v.estado
ORDER BY ventas DESC, v.id_vendedor ASC
LIMIT {LIMITE_LISTA}
"""


# ---------------------------------------------------------------------------
# Excepcion de validacion
# ---------------------------------------------------------------------------


class ParametroInvalido(Exception):
    """El valor de ``anio`` o ``estado`` no esta en la lista real."""

    codigo = "parametro_invalido"

    def __init__(self, parametro: str, valor: Any, permitidos: list[str]) -> None:
        if parametro == "anio":
            mensaje = "El año indicado no está disponible."
        else:
            mensaje = "El estado indicado no está disponible."
        super().__init__(mensaje)
        self.mensaje = mensaje
        self.detalle = {
            "parametro": parametro,
            "valor_recibido": "" if valor is None else str(valor),
            "valores_permitidos": permitidos,
        }


# ---------------------------------------------------------------------------
# Utilidades de normalizacion y conversion
# ---------------------------------------------------------------------------


def _numero(valor: Any, decimales: int = 2) -> float | None:
    """Convierte ``Decimal``/``int`` a ``float`` redondeado (o ``None``)."""
    if valor is None:
        return None
    return round(float(valor), decimales)


def _entero(valor: Any) -> int:
    return int(valor or 0)


def _params(anio: int | None, estado: str | None) -> dict[str, Any]:
    return {"anio": anio, "estado": estado}


def _fecha_utc() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def _a_todos(valor: Any) -> str:
    if valor is None:
        return "Todos"
    texto = str(valor).strip()
    if not texto or texto.lower() == "todos":
        return "Todos"
    return texto


# ---------------------------------------------------------------------------
# Cache temporal en memoria (10 minutos por proceso)
# ---------------------------------------------------------------------------

_CACHE_BLOQUEO = threading.Lock()
_CACHE_FILTROS: dict[str, Any] = {"valor": None, "expira": 0.0}
_CACHE_PANELES: dict[tuple[int | None, str | None], tuple[float, dict[str, Any]]] = {}


def _filtros_en_cache() -> dict[str, list[str]] | None:
    with _CACHE_BLOQUEO:
        valor = _CACHE_FILTROS.get("valor")
        expira = float(_CACHE_FILTROS.get("expira") or 0.0)
        if valor is not None and time.monotonic() < expira:
            return copy.deepcopy(valor)
        if valor is not None:
            _CACHE_FILTROS["valor"] = None
            _CACHE_FILTROS["expira"] = 0.0
    return None


def _guardar_filtros(valor: dict[str, list[str]]) -> None:
    with _CACHE_BLOQUEO:
        _CACHE_FILTROS["valor"] = copy.deepcopy(valor)
        _CACHE_FILTROS["expira"] = time.monotonic() + TTL_CACHE_SEGUNDOS


def _panel_en_cache(clave: tuple[int | None, str | None]) -> dict[str, Any] | None:
    with _CACHE_BLOQUEO:
        item = _CACHE_PANELES.get(clave)
        if item is None:
            return None
        expira, valor = item
        if expira <= time.monotonic():
            _CACHE_PANELES.pop(clave, None)
            return None
        return copy.deepcopy(valor)


def _guardar_panel(clave: tuple[int | None, str | None], valor: dict[str, Any]) -> None:
    ahora = time.monotonic()
    with _CACHE_BLOQUEO:
        vencidos = [k for k, (expira, _) in _CACHE_PANELES.items() if expira <= ahora]
        for k in vencidos:
            _CACHE_PANELES.pop(k, None)
        _CACHE_PANELES[clave] = (ahora + TTL_CACHE_SEGUNDOS, copy.deepcopy(valor))


def _texto_clave(clave: tuple[int | None, str | None]) -> str:
    anio, estado = clave
    return f"anio={anio if anio is not None else 'Todos'}, estado={estado or 'Todos'}"


# ---------------------------------------------------------------------------
# Filtros
# ---------------------------------------------------------------------------


def _listar_filtros(conexion) -> dict[str, list[str]]:
    anios = [
        str(fila["anio"])
        for fila in consultar(conexion, _SQL_ANIOS, nombre="filtros.anios")
    ]
    estados = [
        str(fila["estado"]).strip().upper()
        for fila in consultar(conexion, _SQL_ESTADOS, nombre="filtros.estados")
    ]
    return {"anios": anios, "estados": estados}


def listar_filtros() -> dict[str, list[str]]:
    """Anios y UF reales de la base, guardados 10 minutos en memoria."""
    cacheado = _filtros_en_cache()
    if cacheado is not None:
        print("[velocidad] cache filtros: acierto", flush=True)
        return cacheado
    with get_connection() as conexion:
        datos = _listar_filtros(conexion)
    _guardar_filtros(datos)
    print("[velocidad] cache filtros: guardado", flush=True)
    return copy.deepcopy(datos)


def validar_filtros(
    anio: Any,
    estado: Any,
    permitidos: dict[str, list[str]],
) -> dict[str, Any]:
    """Normaliza y valida ``anio`` y ``estado`` contra la lista real.

    Devuelve ``{"anio", "estado", "anio_valor", "estado_valor"}`` donde
    ``anio``/``estado`` son el valor para la consulta (``None`` = Todos) y
    ``*_valor`` el texto normalizado del contrato. Lanza ``ParametroInvalido``.
    """
    anios = [str(a) for a in permitidos.get("anios", [])]
    estados = [str(e).upper() for e in permitidos.get("estados", [])]
    valores_anio = ["Todos"] + anios
    valores_estado = ["Todos"] + estados

    anio_texto = _a_todos(anio)
    if anio_texto != "Todos":
        if anio_texto not in anios:
            raise ParametroInvalido("anio", anio, valores_anio)
        anio_valor = anio_texto
        anio_consulta: int | None = int(anio_texto)
    else:
        anio_valor = "Todos"
        anio_consulta = None

    estado_texto = _a_todos(estado)
    if estado_texto.upper() == "TODOS":
        estado_texto = "Todos"
    if estado_texto != "Todos":
        estado_texto = estado_texto.upper()
        if estado_texto not in estados:
            raise ParametroInvalido("estado", estado, valores_estado)
        estado_valor = estado_texto
        estado_consulta: str | None = estado_texto
    else:
        estado_valor = "Todos"
        estado_consulta = None

    return {
        "anio": anio_consulta,
        "estado": estado_consulta,
        "anio_valor": anio_valor,
        "estado_valor": estado_valor,
    }


# ---------------------------------------------------------------------------
# Bloques del panel
# ---------------------------------------------------------------------------


def obtener_indicadores(conexion, anio: int | None = None, estado: str | None = None) -> dict[str, Any]:
    fila = consultar(
        conexion, _SQL_INDICADORES, _params(anio, estado), nombre="indicadores"
    )[0]
    ventas = _numero(fila["ventas"]) or 0.0
    pedidos = _entero(fila["pedidos"])
    return {
        "ventas": ventas,
        "flete": _numero(fila["flete"]) or 0.0,
        "pedidos": pedidos,
        "ticket_promedio": round(ventas / pedidos, 2) if pedidos else None,
        "clientes": _entero(fila["clientes"]),
        "calificacion_promedio": _numero(fila["calificacion_promedio"]),
        "porcentaje_entrega_tardia": _numero(fila["porcentaje_entrega_tardia"]),
    }


def ventas_por_mes(conexion, anio: int | None = None, estado: str | None = None) -> list[dict[str, Any]]:
    filas = consultar(
        conexion, _SQL_VENTAS_MES, _params(anio, estado), nombre="ventas_por_mes"
    )
    resultado = []
    for fila in filas:
        anio_fila = _entero(fila["anio"])
        mes_fila = _entero(fila["mes"])
        ventas = _numero(fila["ventas"]) or 0.0
        pedidos = _entero(fila["pedidos"])
        resultado.append(
            {
                "anio": anio_fila,
                "mes": mes_fila,
                "etiqueta": f"{anio_fila:04d}-{mes_fila:02d}",
                "ventas": ventas,
                "pedidos": pedidos,
                "ticket_promedio": round(ventas / pedidos, 2) if pedidos else None,
            }
        )
    return resultado


def ventas_por_categoria(
    conexion,
    anio: int | None = None,
    estado: str | None = None,
) -> tuple[list[dict[str, Any]], int]:
    filas = consultar(
        conexion, _SQL_CATEGORIAS, _params(anio, estado), nombre="categorias"
    )
    total = sum((fila["ventas"] for fila in filas), Decimal("0"))
    total_float = float(total)
    acumulado = 0.0
    completas: list[dict[str, Any]] = []
    for fila in filas:
        ventas = _numero(fila["ventas"]) or 0.0
        porcentaje = round(ventas / total_float * 100, 2) if total_float else 0.0
        acumulado = round(acumulado + porcentaje, 2)
        completas.append(
            {
                "categoria": str(fila["categoria"]),
                "ventas": ventas,
                "porcentaje": porcentaje,
                "porcentaje_acumulado": acumulado,
            }
        )
    return completas[:LIMITE_LISTA], len(completas)


def clientes_por_estado(
    conexion,
    anio: int | None = None,
    estado: str | None = None,
) -> tuple[list[dict[str, Any]], int]:
    filas = consultar(
        conexion, _SQL_ESTADOS_VENTAS, _params(anio, estado), nombre="estados"
    )
    total = sum((fila["ventas"] for fila in filas), Decimal("0"))
    total_float = float(total)
    completas: list[dict[str, Any]] = []
    for fila in filas:
        ventas = _numero(fila["ventas"]) or 0.0
        completas.append(
            {
                "estado": str(fila["estado"]),
                "clientes": _entero(fila["clientes"]),
                "ventas": ventas,
                "porcentaje": round(ventas / total_float * 100, 2) if total_float else 0.0,
            }
        )
    return completas[:LIMITE_LISTA], len(completas)


def pagos_por_tipo(
    conexion,
    anio: int | None = None,
    estado: str | None = None,
) -> tuple[list[dict[str, Any]], int]:
    if anio is None and estado is None:
        filas = consultar(conexion, _SQL_PAGOS_TODOS, nombre="pagos")
    else:
        filas = consultar(
            conexion, _SQL_PAGOS, _params(anio, estado), nombre="pagos"
        )
    total = sum((_entero(fila["pedidos"]) for fila in filas), 0)
    completas: list[dict[str, Any]] = []
    for fila in filas:
        pedidos = _entero(fila["pedidos"])
        completas.append(
            {
                "tipo_pago": str(fila["tipo_pago"]),
                "pedidos": pedidos,
                "porcentaje": round(pedidos / total * 100, 2) if total else 0.0,
            }
        )
    return completas[:LIMITE_PAGOS], len(completas)


def entrega_por_mes(conexion, anio: int | None = None, estado: str | None = None) -> list[dict[str, Any]]:
    filas = consultar(
        conexion, _SQL_ENTREGA_MES, _params(anio, estado), nombre="entrega_por_mes"
    )
    resultado = []
    for fila in filas:
        anio_fila = _entero(fila["anio"])
        mes_fila = _entero(fila["mes"])
        resultado.append(
            {
                "anio": anio_fila,
                "mes": mes_fila,
                "etiqueta": f"{anio_fila:04d}-{mes_fila:02d}",
                "dias_promedio": _numero(fila["dias_promedio"]),
                "porcentaje_tardio": _numero(fila["porcentaje_tardio"]),
                "pedidos_medidos": _entero(fila["pedidos_medidos"]),
            }
        )
    return resultado


def satisfaccion(conexion, anio: int | None = None, estado: str | None = None) -> dict[str, Any]:
    fila = consultar(
        conexion, _SQL_SATISFACCION, _params(anio, estado), nombre="satisfaccion"
    )[0]
    return {
        "distribucion": [
            {"calificacion": nota, "pedidos": _entero(fila[f"c{nota}"])}
            for nota in range(1, 6)
        ],
        "promedio": _numero(fila["promedio"]),
        "promedio_a_tiempo": _numero(fila["promedio_a_tiempo"]),
        "promedio_tardio": _numero(fila["promedio_tardio"]),
        "pedidos_con_calificacion": _entero(fila["con_calificacion"]),
    }


def top_vendedores(
    conexion,
    anio: int | None = None,
    estado: str | None = None,
) -> tuple[list[dict[str, Any]], int]:
    filas = consultar(
        conexion, _SQL_VENDEDORES, _params(anio, estado), nombre="vendedores"
    )
    total = _entero(filas[0]["total_vendedores"]) if filas else 0
    vendedores = [
        {
            "id_vendedor": str(fila["id_vendedor"]),
            "ciudad": str(fila["ciudad"]),
            "estado": str(fila["estado"]),
            "ventas": _numero(fila["ventas"]) or 0.0,
            "pedidos": _entero(fila["pedidos"]),
        }
        for fila in filas
    ]
    return vendedores, total


# ---------------------------------------------------------------------------
# Advertencias y orquestador
# ---------------------------------------------------------------------------


def _mensaje_truncado(truncado: dict[str, bool]) -> str | None:
    partes = []
    if truncado.get("categorias"):
        partes.append("categorías")
    if truncado.get("estados"):
        partes.append("estados")
    if truncado.get("vendedores"):
        partes.append("vendedores")
    if not partes:
        return None
    if len(partes) == 1:
        return (
            f"La lista de {partes[0]} muestra el top 10; "
            "el total se indica en meta.totales."
        )
    enumeracion = ", ".join(partes[:-1]) + " y " + partes[-1]
    return (
        f"Las listas de {enumeracion} muestran el top 10; "
        "el total se indica en meta.totales."
    )


def _ensamblar_panel(conexion, filtros: dict[str, Any]) -> dict[str, Any]:
    anio_consulta = filtros["anio"]
    estado_consulta = filtros["estado"]

    indicadores = obtener_indicadores(conexion, anio_consulta, estado_consulta)
    serie_ventas = ventas_por_mes(conexion, anio_consulta, estado_consulta)
    categorias, total_categorias = ventas_por_categoria(
        conexion, anio_consulta, estado_consulta
    )
    estados, total_estados = clientes_por_estado(
        conexion, anio_consulta, estado_consulta
    )
    pagos, total_pagos = pagos_por_tipo(conexion, anio_consulta, estado_consulta)
    serie_entrega = entrega_por_mes(conexion, anio_consulta, estado_consulta)
    bloque_satisfaccion = satisfaccion(conexion, anio_consulta, estado_consulta)
    vendedores, total_vendedores = top_vendedores(
        conexion, anio_consulta, estado_consulta
    )

    truncado = {
        "categorias": total_categorias > LIMITE_LISTA,
        "estados": total_estados > LIMITE_LISTA,
        "pagos": total_pagos > LIMITE_PAGOS,
        "vendedores": total_vendedores > LIMITE_LISTA,
    }

    advertencias: list[str] = []
    mensaje_truncado = _mensaje_truncado(truncado)
    if mensaje_truncado:
        advertencias.append(mensaje_truncado)
    if filtros["anio_valor"] == "Todos":
        advertencias.append(
            "Los meses de 2016 y 2018 tienen muy pocos pedidos; "
            "no extrapolar tendencias desde los extremos de la serie."
        )
    if indicadores["pedidos"] == 0:
        advertencias.append("No hay pedidos para el filtro seleccionado.")
    elif (
        indicadores["pedidos"] > 0
        and indicadores["porcentaje_entrega_tardia"] is None
    ):
        advertencias.append(
            "Ningún pedido del filtro tiene fecha de entrega registrada."
        )

    meta = {
        "anio": filtros["anio_valor"],
        "estado": filtros["estado_valor"],
        "generado_en": _fecha_utc(),
        "moneda": MONEDA,
        "truncado": truncado,
        "totales": {
            "categorias_distintas": total_categorias,
            "estados_distintos": total_estados,
            "tipos_pago_distintos": total_pagos,
            "meses_con_ventas": len(serie_ventas),
        },
        "advertencias": advertencias,
    }

    return {
        "meta": meta,
        "indicadores": indicadores,
        "ventas_por_mes": serie_ventas,
        "categorias": categorias,
        "estados": estados,
        "pagos": pagos,
        "entrega_por_mes": serie_entrega,
        "satisfaccion": bloque_satisfaccion,
        "vendedores": vendedores,
    }


def obtener_panel(anio: Any = None, estado: Any = None) -> dict[str, Any]:
    """Ensambla el JSON de ``/api/datos`` con cache de 10 minutos y una conexion."""
    disponibles = _filtros_en_cache()
    if disponibles is not None:
        filtros = validar_filtros(anio, estado, disponibles)
        clave = (filtros["anio"], filtros["estado"])
        cacheado = _panel_en_cache(clave)
        if cacheado is not None:
            print(
                f"[velocidad] cache pagina ({_texto_clave(clave)}): acierto",
                flush=True,
            )
            return cacheado
        with get_connection() as conexion:
            panel = _ensamblar_panel(conexion, filtros)
        _guardar_panel(clave, panel)
        print(
            f"[velocidad] cache pagina ({_texto_clave(clave)}): guardado",
            flush=True,
        )
        return panel

    # Cache de filtros ausente o vencido: una sola conexion para todo.
    with get_connection() as conexion:
        disponibles = _listar_filtros(conexion)
        _guardar_filtros(disponibles)
        filtros = validar_filtros(anio, estado, disponibles)
        clave = (filtros["anio"], filtros["estado"])
        cacheado = _panel_en_cache(clave)
        if cacheado is not None:
            print(
                f"[velocidad] cache pagina ({_texto_clave(clave)}): acierto",
                flush=True,
            )
            return cacheado
        panel = _ensamblar_panel(conexion, filtros)
    _guardar_panel(clave, panel)
    print(
        f"[velocidad] cache pagina ({_texto_clave(clave)}): guardado",
        flush=True,
    )
    return panel
