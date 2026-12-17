"""Configuracion y lectura de DATABASE_URL para el tablero.

Resuelve las rutas desde ``__file__`` para no depender del directorio de
trabajo: funciona igual con ``uv run python tablero/iniciar_local.py`` que
dentro de una funcion serverless de Vercel (donde no hay archivo ``.env`` y
manda la variable de entorno del sistema).
"""

from __future__ import annotations

import os
from pathlib import Path

from dotenv import load_dotenv

# tablero/app/config.py -> tablero (padres[1]) -> raiz del proyecto (padres[2])
DIR_TABLERO = Path(__file__).resolve().parents[1]
DIR_RAIZ = DIR_TABLERO.parent

# Constantes de operacion (contrato de la arquitectura, seccion 6.1).
TIMEOUT_CONEXION = 5            # segundos para abrir la conexion
TIMEOUT_CONSULTA = 8000         # milisegundos para cada sentencia
LIMITE_LISTA = 10               # top N de categorias, estados y vendedores
LIMITE_PAGOS = 5                # tipos de pago distintos esperados
TTL_CACHE_SEGUNDOS = 600        # 10 minutos de cache en memoria por proceso
MONEDA = "BRL"
ESQUEMA = "estrella"
APLICACION = "olist_tablero"
MARCADOR_INVALIDO = "PEGUE_AQUI_SU_CADENA"


class ErrorConfiguracion(Exception):
    """Falta DATABASE_URL o contiene el marcador de ejemplo.

    Nunca incluye el valor leido en el mensaje.
    """

    codigo = "configuracion_incompleta"

    def __init__(self, mensaje: str = "Falta configurar DATABASE_URL.") -> None:
        super().__init__(mensaje)
        self.mensaje = mensaje


def cargar_entorno() -> None:
    """Carga ``.env`` de ``tablero/`` y luego el de la raiz, sin sobrescribir.

    El primero que exista gana. ``override=False`` respeta las variables ya
    presentes (por ejemplo, la definida en el panel de Vercel).
    """
    for candidato in (DIR_TABLERO / ".env", DIR_RAIZ / ".env"):
        if candidato.is_file():
            load_dotenv(candidato, override=False)


cargar_entorno()


def _valor_valido(valor: str | None) -> bool:
    if not valor:
        return False
    texto = valor.strip()
    if not texto:
        return False
    return MARCADOR_INVALIDO.lower() not in texto.lower()


def obtener_database_url() -> str:
    """Devuelve ``DATABASE_URL`` validada o lanza ``ErrorConfiguracion``.

    El mensaje de la excepcion es fijo y jamas contiene la cadena ni sus
    componentes.
    """
    valor = os.environ.get("DATABASE_URL")
    if not _valor_valido(valor):
        raise ErrorConfiguracion("Falta configurar DATABASE_URL.")
    return valor.strip()
