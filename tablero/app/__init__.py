"""Fabrica de la aplicacion Flask del tablero (patron MVC).

Registra los blueprints de controladores y resuelve las carpetas de plantillas
y estaticos desde ``__file__`` para funcionar igual en local y en Vercel.
"""

from __future__ import annotations

from pathlib import Path

from flask import Flask, jsonify, render_template, request

DIR_APP = Path(__file__).resolve().parent
DIR_PLANTILLAS = DIR_APP / "views" / "templates"
DIR_ESTATICOS = DIR_APP / "static"


def _pide_json() -> bool:
    ruta = request.path or ""
    return ruta.startswith("/api/") or ruta.rstrip("/") == "/salud"


def _error_json(codigo: str, mensaje: str, status: int):
    respuesta = jsonify(
        {"error": {"codigo": codigo, "mensaje": mensaje, "detalle": None}}
    )
    respuesta.status_code = status
    respuesta.content_type = "application/json; charset=utf-8"
    return respuesta


def _error_html(codigo: int, mensaje: str, status: int):
    return render_template("error.html", codigo=codigo, mensaje=mensaje), status


def create_app() -> Flask:
    app = Flask(
        __name__,
        template_folder=str(DIR_PLANTILLAS),
        static_folder=str(DIR_ESTATICOS),
        static_url_path="/static",
    )
    app.config["JSON_SORT_KEYS"] = False
    app.json.sort_keys = False
    app.json.ensure_ascii = False

    from .controllers.api import bp as bp_api
    from .controllers.salud import bp as bp_salud
    from .controllers.tablero import bp as bp_tablero

    app.register_blueprint(bp_tablero)
    app.register_blueprint(bp_api)
    app.register_blueprint(bp_salud)

    @app.errorhandler(404)
    def no_encontrado(_error):
        if _pide_json():
            return _error_json("no_encontrado", "La ruta solicitada no existe.", 404)
        return _error_html(404, "La página solicitada no existe.", 404)

    @app.errorhandler(405)
    def metodo_no_permitido(_error):
        if _pide_json():
            return _error_json(
                "metodo_no_permitido",
                "El método no está permitido para esta ruta.",
                405,
            )
        return _error_html(405, "El método no está permitido para esta página.", 405)

    @app.errorhandler(500)
    def error_interno(_error):
        if _pide_json():
            return _error_json(
                "interno",
                "Ocurrió un error inesperado en el servidor.",
                500,
            )
        return _error_html(500, "Ocurrió un error inesperado en el servidor.", 500)

    return app
