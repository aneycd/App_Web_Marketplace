"""Rutas JSON del tablero: ``GET /api/filtros`` y ``GET /api/datos``.

Los controladores no construyen SQL ni calculan porcentajes: validan
parametros, llaman al modelo y traducen excepciones al catalogo uniforme de
errores. Nunca devuelven ``str(exc)`` al cliente.
"""

from __future__ import annotations

import logging
import time
from datetime import datetime, timezone

from flask import Blueprint, jsonify, request

from ..config import MONEDA
from ..models.consultas import ParametroInvalido, listar_filtros, obtener_panel
from ..models.db import ErrorBaseDatos, ErrorConsulta, ErrorConfiguracion

logger = logging.getLogger(__name__)

bp = Blueprint("api", __name__, url_prefix="/api")

_CABECERAS_DATOS = (
    ("Cache-Control", "public, max-age=60, stale-while-revalidate=300"),
    ("Vary", "Accept-Encoding"),
)
_CABECERAS_FILTROS = (
    ("Cache-Control", "public, max-age=60, stale-while-revalidate=300"),
    ("Vary", "Accept-Encoding"),
)


def _ahora_utc() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def _respuesta(cuerpo: dict, status: int = 200, cabeceras=()):
    respuesta = jsonify(cuerpo)
    respuesta.status_code = status
    respuesta.content_type = "application/json; charset=utf-8"
    for nombre, valor in cabeceras:
        respuesta.headers[nombre] = valor
    return respuesta


def _error(codigo: str, mensaje: str, status: int, detalle=None):
    return _respuesta(
        {"error": {"codigo": codigo, "mensaje": mensaje, "detalle": detalle}},
        status,
    )


def _respuesta_fallo(exc: Exception):
    """Traduce una excepcion conocida al formato de error uniforme."""
    if isinstance(exc, ParametroInvalido):
        return _error("parametro_invalido", exc.mensaje, 400, exc.detalle)
    if isinstance(exc, ErrorConfiguracion):
        return _error(
            "configuracion_incompleta",
            "La base de datos no está configurada.",
            503,
        )
    if isinstance(exc, ErrorBaseDatos):
        return _error(
            "base_datos_no_disponible",
            "No se pudo conectar con la base de datos.",
            503,
        )
    if isinstance(exc, ErrorConsulta):
        return _error(
            "consulta_fallida",
            "No se pudo completar la consulta de datos.",
            500,
        )
    return _error(
        "interno",
        "Ocurrió un error inesperado al preparar los datos.",
        500,
    )


@bp.get("/filtros")
def filtros():
    try:
        disponibles = listar_filtros()
    except Exception as exc:
        logger.error("Fallo /api/filtros (%s).", type(exc).__name__)
        return _respuesta_fallo(exc)

    anios = [{"valor": "Todos", "etiqueta": "Todos"}] + [
        {"valor": anio, "etiqueta": anio} for anio in disponibles["anios"]
    ]
    estados = [{"valor": "Todos", "etiqueta": "Todos"}] + [
        {"valor": estado, "etiqueta": estado} for estado in disponibles["estados"]
    ]

    cuerpo = {
        "anios": anios,
        "estados": estados,
        "meta": {
            "generado_en": _ahora_utc(),
            "moneda": MONEDA,
            "anios": len(disponibles["anios"]),
            "estados": len(disponibles["estados"]),
            "advertencias": [],
        },
    }
    return _respuesta(cuerpo, 200, _CABECERAS_FILTROS)


@bp.get("/datos")
def datos():
    anio = request.args.get("anio")
    estado = request.args.get("estado")
    inicio = time.perf_counter()
    try:
        panel = obtener_panel(anio, estado)
        respuesta = _respuesta(panel, 200, _CABECERAS_DATOS)
        return respuesta
    except Exception as exc:
        logger.error("Fallo /api/datos (%s).", type(exc).__name__)
        return _respuesta_fallo(exc)
    finally:
        duracion_ms = (time.perf_counter() - inicio) * 1000
        print(
            f"[velocidad] pagina principal /api/datos: {duracion_ms:.1f} ms",
            flush=True,
        )
