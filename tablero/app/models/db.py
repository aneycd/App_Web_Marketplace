"""Conexion de solo lectura a Supabase: una por peticion y cierre garantizado.

Reglas que se respetan aqui:

- La cadena se lee de ``config.obtener_database_url`` y nunca se registra ni se
  devuelve al exterior.
- ``sslmode=require`` se agrega en memoria si la cadena no lo trae (sin
  reescribir el ``.env``).
- ``RealDictCursor``, ``autocommit`` y sesion de solo lectura.
- Cualquier mensaje de error que llegue al log pasa por una redaccion que
  sustituye la cadena, el usuario y la contrasena por ``***``.
"""

from __future__ import annotations

import logging
import re
import time
from contextlib import contextmanager
from typing import Any, Iterator
from urllib.parse import urlparse

import psycopg2
from psycopg2.extras import RealDictCursor

from ..config import (
    APLICACION,
    ESQUEMA,
    TIMEOUT_CONEXION,
    TIMEOUT_CONSULTA,
    ErrorConfiguracion,
    obtener_database_url,
)

logger = logging.getLogger(__name__)

__all__ = [
    "ErrorConfiguracion",
    "ErrorBaseDatos",
    "ErrorConsulta",
    "get_connection",
    "consultar",
    "consultar_uno",
    "comprobar_conexion",
]


class ErrorBaseDatos(Exception):
    """No se pudo abrir la conexion o se perdio durante la peticion."""

    codigo = "base_datos_no_disponible"

    def __init__(self, mensaje: str = "No se pudo conectar con la base de datos.") -> None:
        super().__init__(mensaje)
        self.mensaje = mensaje


class ErrorConsulta(Exception):
    """La conexion existe pero una sentencia SELECT fallo."""

    codigo = "consulta_fallida"

    def __init__(self, mensaje: str = "No se pudo completar la consulta.") -> None:
        super().__init__(mensaje)
        self.mensaje = mensaje


def _dsn_seguro() -> str:
    """Agrega ``sslmode=require`` solo si la cadena no declara uno.

    Devuelve la cadena en memoria; nunca se registra ni se expone.
    """
    dsn = obtener_database_url()
    if "sslmode=" in dsn.lower():
        return dsn
    if "?" not in dsn:
        return f"{dsn}?sslmode=require"
    if dsn.rstrip().endswith(("?", "&")):
        return f"{dsn}sslmode=require"
    return f"{dsn}&sslmode=require"


_PATRON_URL = re.compile(r"[a-zA-Z][a-zA-Z0-9+.-]*://[^\s'\"]+")


def _redactar(texto: Any) -> str:
    """Sustituye cadena, host, usuario y contrasena por ``***``."""
    if texto is None:
        return ""
    mensaje = str(texto)
    try:
        dsn = _dsn_seguro()
    except ErrorConfiguracion:
        return "***"
    mensaje = mensaje.replace(dsn, "***")
    # Si la cadena aparece parcialmente (sin query o con cambios), se borra
    # cualquier URL completa que quede en el texto.
    mensaje = _PATRON_URL.sub("***", mensaje)
    try:
        host = urlparse(dsn).hostname
    except ValueError:
        host = None
    if host:
        mensaje = mensaje.replace(host, "***")
    credenciales = re.search(r"://(?P<usuario>[^:/@]+):(?P<clave>[^@]+)@", dsn)
    if credenciales:
        mensaje = mensaje.replace(credenciales.group("usuario"), "***")
        mensaje = mensaje.replace(credenciales.group("clave"), "***")
    return mensaje


def _registrar(mensaje: str, exc: BaseException | None = None) -> None:
    """Escribe en el log del servidor un mensaje ya redactado."""
    if exc is None:
        logger.error("%s", mensaje)
    else:
        logger.error("%s: %s", mensaje, _redactar(exc))


_OPCIONES_SESION = (
    "-c default_transaction_read_only=on "
    f"-c statement_timeout={TIMEOUT_CONSULTA}"
)


@contextmanager
def get_connection() -> Iterator[psycopg2.extensions.connection]:
    """Abre una conexion de solo lectura y la cierra siempre en ``finally``."""
    dsn = _dsn_seguro()
    conexion = None
    try:
        conexion = psycopg2.connect(
            dsn,
            cursor_factory=RealDictCursor,
            connect_timeout=TIMEOUT_CONEXION,
            application_name=APLICACION,
            options=_OPCIONES_SESION,
        )
    except psycopg2.Error as exc:  # incluye OperationalError
        _registrar("No se pudo abrir la conexion a la base de datos", exc)
        raise ErrorBaseDatos("No se pudo conectar con la base de datos.") from None

    try:
        conexion.autocommit = True
        yield conexion
    finally:
        try:
            conexion.close()
        except Exception:  # el cierre nunca debe enmascarar el error original
            pass


def consultar(
    conexion: psycopg2.extensions.connection,
    sql: str,
    params: dict[str, Any] | tuple[Any, ...] | None = None,
    nombre: str = "consulta",
) -> list[dict[str, Any]]:
    """Ejecuta un ``SELECT`` parametrizado ya abierto y devuelve filas."""
    inicio = time.perf_counter()
    try:
        with conexion.cursor() as cursor:
            cursor.execute(sql, params)
            filas = cursor.fetchall()
            return [dict(fila) for fila in filas]
    except psycopg2.Error as exc:
        _registrar("Fallo una consulta de lectura", exc)
        raise ErrorConsulta("No se pudo completar la consulta.") from None
    finally:
        duracion_ms = (time.perf_counter() - inicio) * 1000
        print(
            f"[velocidad] consulta {nombre}: {duracion_ms:.1f} ms",
            flush=True,
        )


def consultar_uno(
    conexion: psycopg2.extensions.connection,
    sql: str,
    params: dict[str, Any] | tuple[Any, ...] | None = None,
    nombre: str = "consulta",
) -> dict[str, Any] | None:
    """Como ``consultar`` pero devuelve la primera fila o ``None``."""
    filas = consultar(conexion, sql, params, nombre)
    return filas[0] if filas else None


def comprobar_conexion() -> dict[str, Any]:
    """Comprueba conexion y cuenta las tablas base del esquema ``estrella``.

    Devuelve solo datos no sensibles: estado, conteo y latencia.
    """
    inicio = time.perf_counter()
    with get_connection() as conexion:
        consultar(conexion, "SELECT 1 AS uno", nombre="salud.ping")
        fila = consultar_uno(
            conexion,
            """
            SELECT count(*) AS total
            FROM information_schema.tables
            WHERE table_schema = %s AND table_type = 'BASE TABLE'
            """,
            (ESQUEMA,),
            nombre="salud.tablas",
        )
    latencia_ms = int(round((time.perf_counter() - inicio) * 1000))
    return {
        "ok": True,
        "tablas": int((fila or {}).get("total", 0) or 0),
        "latencia_ms": latencia_ms,
    }
