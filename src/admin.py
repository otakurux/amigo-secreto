"""src/admin.py — Panel de administración (sin `asignado_a`)."""

import csv
import hmac
import io

import psycopg
from psycopg.rows import dict_row

from src import config
from src.crypto import encrypt_pin
from src.processor import generar_codigo, generar_pin, hash_pin

_PARTICIPANT_FIELDS = (
    "usuario", "nombre", "email", "whatsapp",
    "steam_usuario", "steam_perfil", "steam_wishlist",
    "generos", "no_recibir", "ampliacion",
)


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


def add_participants(con: psycopg.Connection, rows: list[dict]) -> dict:
    """
    Inserta participantes generándoles código y PIN (columnas NOT NULL).
    Cada fila va en su propio savepoint: un duplicado no revierte las demás.
    Devuelve {"insertados": n, "omitidos": n}.
    """
    inserted, skipped = 0, 0

    for r in rows:
        usuario = (r.get("usuario") or "").strip()
        nombre = (r.get("nombre") or "").strip()
        email = (r.get("email") or "").strip()
        if not usuario or not nombre or not email:
            skipped += 1
            continue

        extras = [(r.get(k) or "").strip() or None for k in _PARTICIPANT_FIELDS[3:]]

        for _ in range(5):  # reintenta solo si el *código* aleatorio choca
            pin = generar_pin()
            try:
                with con.transaction():
                    with con.cursor() as cur:
                        cur.execute(
                            """
                            INSERT INTO participantes
                                (usuario, nombre, email, whatsapp,
                                 steam_usuario, steam_perfil, steam_wishlist,
                                 generos, no_recibir, ampliacion,
                                 codigo, pin_hash, pin_encrypted)
                            VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s)
                            """,
                            (usuario, nombre, email, *extras,
                             generar_codigo(), hash_pin(pin), encrypt_pin(pin)),
                        )
                inserted += 1
                break
            except psycopg.errors.UniqueViolation as e:
                constraint = (getattr(e.diag, "constraint_name", "") or "")
                if "codigo" in constraint:
                    continue          # colisión de código: se genera otro
                skipped += 1          # usuario o email ya existen
                break
        else:
            skipped += 1

    con.commit()
    return {"insertados": inserted, "omitidos": skipped}


def parse_csv(text: str) -> list[dict]:
    """Parsea un CSV con los encabezados de _PARTICIPANT_FIELDS."""
    reader = csv.DictReader(io.StringIO(text))
    return [
        {k: (row.get(k) or "").strip() for k in _PARTICIPANT_FIELDS}
        for row in reader
    ]
