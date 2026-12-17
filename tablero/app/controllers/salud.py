"""Ruta GET /salud: estado de la conexion sin datos sensibles.

Responde 200 cuando la conexion abre y el esquema ``estrella`` existe;
503 cuando falta configuracion o la base no responde. Jamas devuelve la
cadena, el host, el usuario ni la contrasena.
"""

from __future__ import annotations

import logging
from datetime import datetime, timezone

from flask import Blueprint, jsonify

from ..models.db import ErrorBaseDatos, ErrorConsulta, ErrorConfiguracion, comprobar_conexion
from ..config import ESQUEMA

logger = logging.getLogger(__name__)

bp = Blueprint("salud", __name__)


def _ahora_utc() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def _respuesta(cuerpo: dict, status: int):
    respuesta = jsonify(cuerpo)
    respuesta.status_code = status
    respuesta.content_type = "application/json; charset=utf-8"
    respuesta.headers["Cache-Control"] = "no-store"
    return respuesta


@bp.get("/salud")
def salud():
    generado_en = _ahora_utc()
    try:
        datos = comprobar_conexion()
    except ErrorConfiguracion:
        logger.error("Fallo /salud: configuracion incompleta.")
        return _respuesta(
            {
                "ok": False,
                "base_datos": "sin_configurar",
                "codigo": "configuracion_incompleta",
                "generado_en": generado_en,
            },
            503,
        )
    except ErrorBaseDatos:
        logger.error("Fallo /salud: base de datos no disponible.")
        return _respuesta(
            {
                "ok": False,
                "base_datos": "no_disponible",
                "codigo": "base_datos_no_disponible",
                "generado_en": generado_en,
            },
            503,
        )
    except ErrorConsulta:
        logger.error("Fallo /salud: consulta de comprobacion fallida.")
        return _respuesta(
            {
                "ok": False,
                "base_datos": "no_disponible",
                "codigo": "consulta_fallida",
                "generado_en": generado_en,
            },
            503,
        )
    except Exception as exc:
        logger.error("Fallo /salud (%s).", type(exc).__name__)
        return _respuesta(
            {
                "ok": False,
                "base_datos": "no_disponible",
                "codigo": "interno",
                "generado_en": generado_en,
            },
            503,
        )

    return _respuesta(
        {
            "ok": True,
            "base_datos": "disponible",
            "esquema": ESQUEMA,
            "tablas": datos["tablas"],
            "latencia_ms": datos["latencia_ms"],
            "generado_en": generado_en,
        },
        200,
    )
