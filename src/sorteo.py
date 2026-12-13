"""
Sorteo del Amigo Secreto.

Algoritmo: rotación sobre una permutación aleatoria de los participantes.
  · Garantiza que nadie se asigne a sí mismo (no hay puntos fijos).
  · Garantiza biyección (todos regalan a alguien y todos reciben de alguien).
  · Acepta una `seed` opcional → reproducible para auditoría.

La semilla se guarda en `sorteo_meta.semilla` para futuras auditorías.
"""

import random
import secrets
import sqlite3
from datetime import datetime, timezone


def _derangement(usuarios: list[str], rng: random.Random) -> dict[str, str]:
    """Permutación sin puntos fijos (rotación cíclica sobre lista mezclada)."""
    if len(usuarios) < 2:
        raise ValueError("Se necesitan al menos 2 participantes para sortear")

    orden = usuarios[:]
    rng.shuffle(orden)

    return {
        usuario: orden[(i + 1) % len(orden)]
        for i, usuario in enumerate(orden)
    }


def ejecutar_sorteo(con: sqlite3.Connection, seed: str | None = None) -> dict:
    """
    Ejecuta el sorteo y persiste las asignaciones.

    Devuelve dict con: `seed`, `total`, `fecha`.
    Lanza ValueError si no se puede sortear.
    """
    cur = con.cursor()

    # 1. Bloquear re-sorteo accidental
    ya = cur.execute(
        "SELECT COUNT(*) FROM participantes WHERE asignado_a IS NOT NULL"
    ).fetchone()[0]
    if ya > 0:
        raise ValueError(
            f"Ya hay {ya} asignación(es). Usa reset_sorteo() o --reset antes."
        )

    # 2. Participantes ordenados (para reproducibilidad con la misma seed)
    usuarios = sorted(
        r[0] for r in cur.execute("SELECT usuario FROM participantes")
    )
    if len(usuarios) < 2:
        raise ValueError("Se necesitan al menos 2 participantes")

    # 3. Sortear
    seed = seed or secrets.token_hex(32)
    asignaciones = _derangement(usuarios, random.Random(seed))

    # 4. Aplicar
    cur.executemany(
        "UPDATE participantes SET asignado_a = ? WHERE usuario = ?",
        [(asignado, usuario) for usuario, asignado in asignaciones.items()],
    )
    fecha = datetime.now(timezone.utc).isoformat(timespec="seconds")
    cur.execute(
        "UPDATE sorteo_meta SET fecha = ?, total = ?, semilla = ? WHERE id = 1",
        (fecha, len(usuarios), seed),
    )
    con.commit()

    return {"seed": seed, "total": len(usuarios), "fecha": fecha}


def reset_sorteo(con: sqlite3.Connection) -> int:
    """Borra asignaciones previas. Devuelve filas afectadas en participantes."""
    cur = con.cursor()
    cur.execute("UPDATE participantes SET asignado_a = NULL")
    afectadas = cur.rowcount                     # ← capturar ANTES del segundo UPDATE
    cur.execute("UPDATE sorteo_meta SET semilla = NULL WHERE id = 1")
    con.commit()
    return afectadas