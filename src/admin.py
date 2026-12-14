"""src/admin.py — Panel de administración (sin `asignado_a`)."""

import hmac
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


def get_stats(con: psycopg.Connection) -> dict:
    with con.cursor() as cur:
        cur.execute("SELECT COUNT(*) FROM participantes")
        total = cur.fetchone()[0]

        cur.execute("SELECT COUNT(*) FROM participantes WHERE email_sent_at IS NOT NULL")
        enviados = cur.fetchone()[0]

        cur.execute("SELECT COUNT(*) FROM participantes WHERE asignado_a IS NOT NULL")
        asignados = cur.fetchone()[0]

        cur.execute("SELECT fecha, total, semilla FROM sorteo_meta WHERE id = 1")
        meta = cur.fetchone()

    if meta:
        fecha, total_esperado, semilla = meta
    else:
        fecha, total_esperado, semilla = None, None, None

    return {
        "total_participantes": total,
        "emails_enviados": enviados,
        "emails_pendientes": total - enviados,
        "asignaciones_hechas": asignados,
        "asignaciones_pendientes": total - asignados,
        "sorteo_ejecutado": asignados > 0,
        "sorteo_fecha": fecha,
        "sorteo_total_esperado": total_esperado,
        "sorteo_semilla_preview": (semilla[:8] + "…") if semilla else None,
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
        "todos_asignados": asignados == total and total > 0,
        "sin_auto_asignacion": self_assign == 0,
        "sin_asignados_huerfanos": orphans == 0,
        "sin_receptores_duplicados": duplicates == 0,
    }
    return {
        "total": total,
        "asignados": asignados,
        "checks": checks,
        "integridad_ok": all(checks.values()),
    }