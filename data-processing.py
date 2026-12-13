"""
Wrapper del script de ingesta: descarga Excel → valida → CSV con credenciales.

Uso: python data-processing.py
"""

import sys
from src.processor import main

if __name__ == "__main__":
    sys.exit(main())