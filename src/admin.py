"""Panel de administración — solo lectura, con column-level security."""

import hmac
import sqlite3

from src import config


def verify_admin_token(token: str) -> bool:
    expected = config.get_admin_token()
    if not expected:
        return False
    return hmac.compare_digest(
        (token or "").strip().encode("utf-8"),
        expected.encode("utf-8"),
    )


def get_stats(con: sqlite3.Connection) -> dict:
    cur = con.cursor()
    total     = cur.execute("SELECT COUNT(*) FROM participantes").fetchone()[0]
    enviados  = cur.execute(
        "SELECT COUNT(*) FROM participantes WHERE email_sent_at IS NOT NULL"
    ).fetchone()[0]
    asignados = cur.execute(
        "SELECT COUNT(*) FROM participantes WHERE asignado_a IS NOT NULL"
    ).fetchone()[0]

    meta = cur.execute(
        "SELECT fecha, total, semilla FROM sorteo_meta WHERE id = 1"
    ).fetchone()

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


def list_participants_summary(con: sqlite3.Connection) -> list[dict]:
    con.row_factory = sqlite3.Row
    rows = con.execute(
        "SELECT * FROM admin_participants_view ORDER BY nombre COLLATE NOCASE"
    ).fetchall()
    return [dict(r) for r in rows]


def get_participant_detail(con: sqlite3.Connection, usuario: str) -> dict | None:
    con.row_factory = sqlite3.Row
    row = con.execute(
        "SELECT * FROM admin_participants_view WHERE usuario = ?", (usuario,)
    ).fetchone()
    return dict(row) if row else None


def validate_sorteo_integrity(con: sqlite3.Connection) -> dict:
    cur = con.cursor()
    total     = cur.execute("SELECT COUNT(*) FROM participantes").fetchone()[0]
    asignados = cur.execute(
        "SELECT COUNT(*) FROM participantes WHERE asignado_a IS NOT NULL"
    ).fetchone()[0]
    self_assign = cur.execute(
        "SELECT COUNT(*) FROM participantes WHERE usuario = asignado_a"
    ).fetchone()[0]
    orphans = cur.execute("""
        SELECT COUNT(*) FROM participantes
        WHERE asignado_a IS NOT NULL
          AND asignado_a NOT IN (SELECT usuario FROM participantes)
    """).fetchone()[0]
    duplicate_recipients = cur.execute("""
        SELECT COUNT(*) FROM (
            SELECT asignado_a FROM participantes
            WHERE asignado_a IS NOT NULL
            GROUP BY asignado_a HAVING COUNT(*) > 1
        )
    """).fetchone()[0]

    checks = {
        "todos_asignados":           asignados == total and total > 0,
        "sin_auto_asignacion":       self_assign == 0,
        "sin_asignados_huerfanos":   orphans == 0,
        "sin_receptores_duplicados": duplicate_recipients == 0,
    }
    return {
        "total": total,
        "asignados": asignados,
        "checks": checks,
        "integridad_ok": all(checks.values()),
    }