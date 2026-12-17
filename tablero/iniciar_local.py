"""Inicia el tablero en local en http://localhost:5000 con uv run.

Uso desde la raiz del proyecto:
    uv run python tablero/iniciar_local.py

``debug`` queda desactivado por defecto; se puede activar con la variable
``TABLERO_DEBUG=1``. El recargador automatico se mantiene apagado para
parecerse a produccion.
"""

from __future__ import annotations

import os
import sys
from pathlib import Path

DIR_TABLERO = Path(__file__).resolve().parent
if str(DIR_TABLERO) not in sys.path:
    sys.path.insert(0, str(DIR_TABLERO))

from app import create_app  # noqa: E402  (import tras ajustar sys.path)


def main() -> None:
    aplicacion = create_app()
    depuracion = os.environ.get("TABLERO_DEBUG", "0").strip() == "1"
    aplicacion.run(
        host="127.0.0.1",
        port=5000,
        debug=depuracion,
        use_reloader=False,
    )


if __name__ == "__main__":
    main()
