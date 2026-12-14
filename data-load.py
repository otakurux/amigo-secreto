"""
Wrapper del script de carga: CSV → PostgreSQL.

Uso:
  python data-load.py
  python data-load.py --recreate
  python data-load.py --verify usuario codigo pin
"""

import sys
from src.loader import main

if __name__ == "__main__":
    sys.exit(main())