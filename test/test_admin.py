"""
Tests del panel de administración.

Objetivo principal: demostrar que NINGUNA función de src.admin
expone el campo `asignado_a` ni permite reconstruir las asignaciones.
"""

import sqlite3
import pytest
from src import admin


# ══════════════════════════════════════════════════════════════
# 1. AUTENTICACIÓN
# ══════════════════════════════════════════════════════════════
def test_admin_token_valido(monkeypatch):
    monkeypatch.setenv("ADMIN_TOKEN", "super-secret")
    assert admin.verify_admin_token("super-secret") is True


def test_admin_token_incorrecto(monkeypatch):
    monkeypatch.setenv("ADMIN_TOKEN", "super-secret")
    assert admin.verify_admin_token("otro") is False


def test_admin_token_vacio_rechaza(monkeypatch):
    monkeypatch.setenv("ADMIN_TOKEN", "super-secret")
    assert admin.verify_admin_token("") is False
    assert admin.verify_admin_token(None) is False


def test_admin_token_sin_configurar_rechaza(monkeypatch):
    monkeypatch.delenv("ADMIN_TOKEN", raising=False)
    assert admin.verify_admin_token("cualquier-cosa") is False


# ══════════════════════════════════════════════════════════════
# 2. ESTADÍSTICAS
# ══════════════════════════════════════════════════════════════
def test_get_stats_bd_vacia(tmp_db):
    con = sqlite3.connect(tmp_db)
    stats = admin.get_stats(con)
    con.close()
    assert stats["total_participantes"] == 0
    assert stats["sorteo_ejecutado"] is False


def test_get_stats_tras_carga(populated_db):
    con = sqlite3.connect(populated_db)
    stats = admin.get_stats(con)
    con.close()
    assert stats["total_participantes"] == 3
    assert stats["emails_enviados"] == 0
    assert stats["emails_pendientes"] == 3
    assert stats["asignaciones_hechas"] == 0
    assert stats["sorteo_ejecutado"] is False


def test_get_stats_emails_enviados(db_emails_sent):
    con = sqlite3.connect(db_emails_sent)
    stats = admin.get_stats(con)
    con.close()
    assert stats["emails_enviados"] == 3
    assert stats["emails_pendientes"] == 0


def test_get_stats_tras_sorteo(db_with_sorteo):
    con = sqlite3.connect(db_with_sorteo)
    stats = admin.get_stats(con)
    con.close()
    assert stats["asignaciones_hechas"] == 3
    assert stats["asignaciones_pendientes"] == 0
    assert stats["sorteo_ejecutado"] is True
    assert stats["sorteo_semilla_preview"] == "deadbeef…"


def test_stats_no_expone_semilla_completa(db_with_sorteo):
    con = sqlite3.connect(db_with_sorteo)
    stats = admin.get_stats(con)
    con.close()
    # La semilla completa NUNCA aparece; solo 8 chars + "…"
    assert stats["sorteo_semilla_preview"] != "deadbeefcafebabe"
    assert len(stats["sorteo_semilla_preview"]) == 9  # 8 + "…"


# ══════════════════════════════════════════════════════════════
# 3. LISTADO — CRÍTICO: sin fuga de asignaciones
# ══════════════════════════════════════════════════════════════
def test_list_participants_devuelve_todos(populated_db):
    con = sqlite3.connect(populated_db)
    rows = admin.list_participants_summary(con)
    con.close()
    assert len(rows) == 3
    assert {r["usuario"] for r in rows} == {"analopez", "luisp", "carlaruiz"}


def test_list_participants_no_incluye_asignado_a(populated_db):
    """🔒 Bloqueante: si esta columna aparece, hay fuga de datos."""
    con = sqlite3.connect(populated_db)
    rows = admin.list_participants_summary(con)
    con.close()
    for p in rows:
        assert "asignado_a" not in p, (
            f"¡FUGA! El admin no debe ver a quién está asignado {p['usuario']}"
        )


def test_list_participants_no_incluye_asignado_a_tras_sorteo(db_fully_processed):
    """🔒 Incluso con el sorteo hecho, la asignación sigue oculta."""
    con = sqlite3.connect(db_fully_processed)
    rows = admin.list_participants_summary(con)
    con.close()
    for p in rows:
        assert "asignado_a" not in p


def test_list_participants_si_expone_has_assignment(populated_db):
    con = sqlite3.connect(populated_db)
    rows = admin.list_participants_summary(con)
    con.close()
    assert all(p["has_assignment"] == 0 for p in rows)  # sin sorteo → 0


def test_list_participants_has_assignment_tras_sorteo(db_with_sorteo):
    con = sqlite3.connect(db_with_sorteo)
    rows = admin.list_participants_summary(con)
    con.close()
    assert all(p["has_assignment"] == 1 for p in rows)


# ── CORRECTO ───────────────────────────────────────────────────
def test_list_participants_email_sent_at_null_tras_carga(populated_db):
    """Tras cargar el CSV (sin enviar), email_sent_at debe ser None."""
    con = sqlite3.connect(populated_db)
    rows = admin.list_participants_summary(con)
    con.close()

    assert len(rows) == 3
    for p in rows:
        assert p["email_sent_at"] is None


def test_list_participants_email_sent_at_poblado_tras_envio(db_emails_sent):
    """Tras marcar envíos, email_sent_at debe reflejar el timestamp."""
    con = sqlite3.connect(db_emails_sent)
    rows = admin.list_participants_summary(con)
    con.close()

    assert len(rows) == 3
    for p in rows:
        assert p["email_sent_at"] == "2025-01-01T12:00:00"


def test_list_participants_incluye_campos_utiles(populated_db):
    con = sqlite3.connect(populated_db)
    rows = admin.list_participants_summary(con)
    con.close()
    esperados = {
        "usuario", "nombre", "email", "whatsapp",
        "steam_usuario", "steam_perfil", "steam_wishlist",
        "generos", "no_recibir", "ampliacion",
        "email_sent_at", "has_assignment",
    }
    assert esperados.issubset(rows[0].keys())


# ══════════════════════════════════════════════════════════════
# 4. DETALLE POR PARTICIPANTE — sin fuga
# ══════════════════════════════════════════════════════════════
def test_detail_devuelve_datos(populated_db):
    con = sqlite3.connect(populated_db)
    p = admin.get_participant_detail(con, "analopez")
    con.close()
    assert p is not None
    assert p["nombre"] == "Ana López"
    assert p["email"] == "ana@x.com"


def test_detail_no_incluye_asignado_a(db_fully_processed):
    """🔒 Bloqueante."""
    con = sqlite3.connect(db_fully_processed)
    p = admin.get_participant_detail(con, "analopez")
    con.close()
    assert p is not None
    assert "asignado_a" not in p


def test_detail_usuario_inexistente(populated_db):
    con = sqlite3.connect(populated_db)
    p = admin.get_participant_detail(con, "no_existe")
    con.close()
    assert p is None


# ══════════════════════════════════════════════════════════════
# 5. INTEGRIDAD DEL SORTEO — sin revelar pares
# ══════════════════════════════════════════════════════════════
def test_integridad_sin_sorteo(populated_db):
    con = sqlite3.connect(populated_db)
    r = admin.validate_sorteo_integrity(con)
    con.close()
    assert r["integridad_ok"] is False
    assert r["checks"]["todos_asignados"] is False


def test_integridad_sorteo_valido(db_with_sorteo):
    con = sqlite3.connect(db_with_sorteo)
    r = admin.validate_sorteo_integrity(con)
    con.close()
    assert r["integridad_ok"] is True
    assert all(r["checks"].values())


def test_integridad_detecta_auto_asignacion(populated_db):
    con = sqlite3.connect(populated_db)
    # Forzar que 'analopez' se asigne a sí misma
    con.execute(
        "UPDATE participantes SET asignado_a='analopez' WHERE usuario='analopez'"
    )
    con.commit()
    r = admin.validate_sorteo_integrity(con)
    con.close()
    assert r["checks"]["sin_auto_asignacion"] is False
    assert r["integridad_ok"] is False


def test_integridad_detecta_receptor_duplicado(populated_db):
    con = sqlite3.connect(populated_db)
    # Dos personas regalan a la misma → falta un receptor
    con.execute("""
        UPDATE participantes SET asignado_a = 'carlaruiz'
        WHERE usuario IN ('analopez', 'luisp')
    """)
    con.commit()
    r = admin.validate_sorteo_integrity(con)
    con.close()
    assert r["checks"]["sin_receptores_duplicados"] is False


def test_integridad_no_revela_pares(populated_db):
    """🔒 La respuesta solo contiene booleanos y conteos, nunca pares."""
    con = sqlite3.connect(populated_db)
    con.execute("""
        UPDATE participantes SET asignado_a = CASE usuario
            WHEN 'analopez' THEN 'luisp'
            WHEN 'luisp' THEN 'carlaruiz'
            WHEN 'carlaruiz' THEN 'analopez'
        END
    """)
    con.commit()
    r = admin.validate_sorteo_integrity(con)
    con.close()
    # El resultado no debe contener ningún nombre de usuario
    flat = str(r)
    assert "analopez" not in flat
    assert "luisp" not in flat
    assert "carlaruiz" not in flat


# ══════════════════════════════════════════════════════════════
# 6. GARANTÍA A NIVEL DE ESQUEMA — la vista es la barrera
# ══════════════════════════════════════════════════════════════
def test_admin_view_existe(populated_db):
    con = sqlite3.connect(populated_db)
    n = con.execute(
        "SELECT COUNT(*) FROM sqlite_master "
        "WHERE type='view' AND name='admin_participants_view'"
    ).fetchone()[0]
    con.close()
    assert n == 1


def test_admin_view_no_contiene_asignado_a(populated_db):
    """🔒 Bloqueante: la vista NO debe exponer la columna."""
    con = sqlite3.connect(populated_db)
    cols = [r[1] for r in con.execute(
        "PRAGMA table_info(admin_participants_view)"
    )]
    con.close()
    assert "asignado_a" not in cols, "Fuga a nivel de esquema"
    assert "has_assignment" in cols