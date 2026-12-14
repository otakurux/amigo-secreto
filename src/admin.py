"""src/admin.py — Panel de administración."""

import csv
import hmac
import io
import random

import psycopg
from psycopg.rows import dict_row

from src import config


def verify_admin_token(token: str) -> bool:
    expected = config.get_admin_token()
    if not expected:
        return False
    return hmac.compare_digest(
        (token or "").strip().encode("utf-8"),
        expected.encode("utf-8"),
    )


def _table_exists(con: psycopg.Connection, name: str) -> bool:
    with con.cursor() as cur:
        cur.execute("SELECT to_regclass(%s)", (name,))
        return cur.fetchone()[0] is not None


def get_stats(con: psycopg.Connection) -> dict:
    with con.cursor() as cur:
        cur.execute("SELECT COUNT(*) FROM participantes")
        total = cur.fetchone()[0]
        cur.execute("SELECT COUNT(*) FROM participantes WHERE email_sent_at IS NOT NULL")
        enviados = cur.fetchone()[0]
        cur.execute("SELECT COUNT(*) FROM participantes WHERE asignado_a IS NOT NULL")
        asignados = cur.fetchone()[0]

        meta = None
        if _table_exists(con, "sorteo_meta"):
            cur.execute("SELECT fecha, total, semilla FROM sorteo_meta WHERE id = 1")
            meta = cur.fetchone()

    return {
        "total_participantes":     total,
        "emails_enviados":         enviados,
        "emails_pendientes":       total - enviados,
        "asignaciones_hechas":     asignados,
        "asignaciones_pendientes": total - asignados,
        "sorteo_ejecutado":        asignados > 0,
        "sorteo_fecha":            meta[0] if meta else None,
        "sorteo_total_esperado":   meta[1] if meta else None,
        "sorteo_semilla_preview":  (meta[2][:8] + "…") if meta and meta[2] else None,
    }


def list_participants_summary(con: psycopg.Connection) -> list[dict]:
    with con.cursor(row_factory=dict_row) as cur:
        cur.execute("SELECT * FROM admin_participants_view ORDER BY LOWER(nombre)")
        return [dict(r) for r in cur.fetchall()]


def get_participant_detail(con: psycopg.Connection, usuario: str) -> dict | None:
    with con.cursor(row_factory=dict_row) as cur:
        cur.execute("SELECT * FROM admin_participants_view WHERE usuario = %s", (usuario,))
        row = cur.fetchone()
    return dict(row) if row else None


def validate_sorteo_integrity(con: psycopg.Connection) -> dict:
    with con.cursor() as cur:
        cur.execute("SELECT COUNT(*) FROM participantes")
        total = cur.fetchone()[0]
        cur.execute("SELECT COUNT(*) FROM participantes WHERE asignado_a IS NOT NULL")
        asignados = cur.fetchone()[0]
        cur.execute("SELECT COUNT(*) FROM participantes WHERE usuario = asignado_a")
        self_assign = cur.fetchone()[0]
        cur.execute("""
            SELECT COUNT(*) FROM participantes
            WHERE asignado_a IS NOT NULL
              AND asignado_a NOT IN (SELECT usuario FROM participantes)
        """)
        orphans = cur.fetchone()[0]
        cur.execute("""
            SELECT COUNT(*) FROM (
                SELECT asignado_a FROM participantes
                WHERE asignado_a IS NOT NULL
                GROUP BY asignado_a HAVING COUNT(*) > 1
            ) sub
        """)
        duplicates = cur.fetchone()[0]

    checks = {
        "todos_asignados":           asignados == total and total > 0,
        "sin_auto_asignacion":       self_assign == 0,
        "sin_asignados_huerfanos":   orphans == 0,
        "sin_receptores_duplicados": duplicates == 0,
    }
    return {
        "total": total,
        "asignados": asignados,
        "checks": checks,
        "integridad_ok": all(checks.values()),
    }


_PARTICIPANT_FIELDS = (
    "usuario", "nombre", "email", "whatsapp",
    "steam_usuario", "steam_perfil", "steam_wishlist",
    "generos", "no_recibir", "ampliacion",
)


def add_participants(con, rows: list[dict]) -> dict:
    """Inserta participantes. Devuelve insertados y omitidos."""
    inserted, skipped = 0, 0
    with con.cursor() as cur:
        for r in rows:
            usuario = (r.get("usuario") or "").strip()
            nombre  = (r.get("nombre")  or "").strip()
            email   = (r.get("email")   or "").strip()
            if not usuario or not nombre or not email:
                skipped += 1
                continue
            try:
                cur.execute(
                    """
                    INSERT INTO participantes
                        (usuario, nombre, email, whatsapp,
                         steam_usuario, steam_perfil, steam_wishlist,
                         generos, no_recibir, ampliacion)
                    VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s,%s)
                    """,
                    (
                        usuario, nombre, email,
                        (r.get("whatsapp") or "").strip() or None,
                        (r.get("steam_usuario") or "").strip() or None,
                        (r.get("steam_perfil") or "").strip() or None,
                        (r.get("steam_wishlist") or "").strip() or None,
                        (r.get("generos") or "").strip() or None,
                        (r.get("no_recibir") or "").strip() or None,
                        (r.get("ampliacion") or "").strip() or None,
                    ),
                )
                inserted += 1
            except psycopg.errors.UniqueViolation:
                con.rollback()
                skipped += 1
    con.commit()
    return {"insertados": inserted, "omitidos": skipped}


def parse_csv(text: str) -> list[dict]:
    """
    Parsea CSV con encabezados:
    usuario,nombre,email,whatsapp,steam_usuario,steam_perfil,
    steam_wishlist,generos,no_recibir,ampliacion
    """
    reader = csv.DictReader(io.StringIO(text))
    out = []
    for row in reader:
        out.append({k: (row.get(k) or "").strip() for k in _PARTICIPANT_FIELDS})
    return out


def execute_sorteo(con) -> dict:
    """
    Asigna a cada participante otro participante (amigo invisible).
    Usa `usuario` como identificador y guarda el `usuario` del asignado
    en `asignado_a` para que `validate_sorteo_integrity` funcione.
    """
    with con.cursor() as cur:
        cur.execute("SELECT usuario FROM participantes ORDER BY usuario;")
        usuarios = [row[0] for row in cur.fetchall()]

        if len(usuarios) < 2:
            raise ValueError("Se necesitan al menos 2 participantes para el sorteo.")

        cur.execute("UPDATE participantes SET asignado_a = NULL;")

        shuffled = usuarios[:]
        random.shuffle(shuffled)
        for i, usuario in enumerate(shuffled):
            target = shuffled[(i + 1) % len(shuffled)]
            cur.execute(
                "UPDATE participantes SET asignado_a = %s WHERE usuario = %s;",
                (target, usuario),
            )
    con.commit()
    return {"asignados": len(usuarios)}