"""src/sorteo.py — Sorteo con persistencia en PostgreSQL."""

import random
import secrets
import psycopg
from datetime import datetime, timezone


def _derangement(usuarios: list[str], rng: random.Random) -> dict[str, str]:
    if len(usuarios) < 2:
        raise ValueError("Se necesitan al menos 2 participantes para sortear")
    orden = usuarios[:]
    rng.shuffle(orden)
    return {u: orden[(i + 1) % len(orden)] for i, u in enumerate(orden)}


def ejecutar_sorteo(con: psycopg.Connection, seed: str | None = None) -> dict:
    with con.cursor() as cur:
        cur.execute("SELECT COUNT(*) FROM participantes WHERE asignado_a IS NOT NULL")
        ya = cur.fetchone()[0]
        if ya > 0:
            raise ValueError(f"Ya hay {ya} asignación(es). Usa reset_sorteo() o --reset antes.")

        cur.execute("SELECT usuario FROM participantes")
        usuarios = sorted(r[0] for r in cur.fetchall())
        if len(usuarios) < 2:
            raise ValueError("Se necesitan al menos 2 participantes")

        seed = seed or secrets.token_hex(32)
        asignaciones = _derangement(usuarios, random.Random(seed))

        cur.executemany(
            "UPDATE participantes SET asignado_a = %s WHERE usuario = %s",
            [(asignado, usuario) for usuario, asignado in asignaciones.items()],
        )
        fecha = datetime.now(timezone.utc).isoformat(timespec="seconds")
        cur.execute(
            "UPDATE sorteo_meta SET fecha = %s, total = %s, semilla = %s WHERE id = 1",
            (fecha, len(usuarios), seed),
        )
    con.commit()
    return {"seed": seed, "total": len(usuarios), "fecha": fecha}


def reset_sorteo(con: psycopg.Connection) -> int:
    with con.cursor() as cur:
        cur.execute("UPDATE participantes SET asignado_a = NULL")
        afectadas = cur.rowcount
        cur.execute("UPDATE sorteo_meta SET semilla = NULL WHERE id = 1")
    con.commit()
    return afectadas