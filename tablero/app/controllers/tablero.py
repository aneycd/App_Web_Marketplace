"""Ruta GET / : entrega la pagina del tablero.

Los datos de negocio no se calculan aqui ni en la plantilla: el navegador los
pide a ``/api/datos``. Esta vista solo entrega la lista de filtros para el
primer render, junto con la moneda y un posible error no bloqueante.
"""

from __future__ import annotations

import logging

from flask import Blueprint, render_template

from ..config import MONEDA
from ..models.consultas import listar_filtros

logger = logging.getLogger(__name__)

bp = Blueprint("tablero", __name__)


@bp.get("/")
def index():
    error_inicial = None
    try:
        filtros = listar_filtros()
    except Exception:  # la pagina debe abrir aunque la base este caida
        logger.warning("No se pudo leer la lista de filtros para la portada.")
        filtros = {"anios": [], "estados": []}
        error_inicial = "No se pudo leer la lista de filtros."

    return render_template(
        "index.html",
        filtros=filtros,
        filtros_iniciales={"anio": "Todos", "estado": "Todos"},
        error_inicial=error_inicial,
        moneda=MONEDA,
    )
