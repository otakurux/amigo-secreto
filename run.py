"""
Levanta la API con uvicorn.

Uso:
  python run.py
  # o directamente:
  uvicorn src.api.app:app --reload --port 8000
"""

import uvicorn

if __name__ == "__main__":
    uvicorn.run(
        "src.api.app:app",
        host="0.0.0.0",
        port=8000,
        reload=True,
    )