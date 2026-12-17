import os
import sys
_THIS_DIR = os.path.dirname(os.path.abspath(__file__))
_TABLERO_DIR = os.path.dirname(_THIS_DIR)
if _TABLERO_DIR not in sys.path:
    sys.path.insert(0, _TABLERO_DIR)
from app import create_app
app = create_app()
