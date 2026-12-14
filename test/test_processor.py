"""Tests del módulo de ingesta (descarga, renombrado, validación, credenciales)."""
import re
import pytest # type: ignore
from src import processor


# ── Renombrado ──────────────────────────────────────────────────
def test_renombrar_todas_las_columnas_ok(sample_df):
    df = sample_df[list(processor.COLUMNS_MAP.values())].copy()
    df.columns = list(processor.COLUMNS_MAP.keys())
    out = processor.renombrar(df)
    assert list(out.columns) == list(processor.COLUMNS_MAP.values())


def test_renombrar_falla_si_falta_columna(sample_df):
    df = sample_df[list(processor.COLUMNS_MAP.values())].copy()
    df.columns = list(processor.COLUMNS_MAP.keys())
    df = df.drop(columns=["Nombre completo"])
    with pytest.raises(ValueError, match="Columnas del formulario NO encontradas"):
        processor.renombrar(df)


def test_renombrar_tolera_espacios_y_mayusculas(sample_df):
    df = sample_df[list(processor.COLUMNS_MAP.values())].copy()
    df.columns = [f"  {c.upper()}  " for c in processor.COLUMNS_MAP.keys()]
    out = processor.renombrar(df)
    assert "nombre" in out.columns


# ── Validación ──────────────────────────────────────────────────
def test_validar_ok(sample_df):
    assert processor.validar(sample_df) == []


def test_validar_detecta_emails_duplicados(sample_df):
    sample_df.loc[1, "email"] = sample_df.loc[0, "email"]
    errores = processor.validar(sample_df)
    assert any("Emails duplicados" in e for e in errores)


def test_validar_detecta_nombre_vacio(sample_df):
    sample_df.loc[0, "nombre"] = ""
    errores = processor.validar(sample_df)
    assert any("'nombre' vacío" in e for e in errores)


def test_validar_detecta_email_vacio(sample_df):
    sample_df.loc[0, "email"] = ""
    errores = processor.validar(sample_df)
    assert any("'email' vacío" in e for e in errores)


def test_validar_detecta_steam_usuario_vacio(sample_df):
    sample_df.loc[0, "steam_usuario"] = ""
    errores = processor.validar(sample_df)
    assert any("'steam_usuario' vacío" in e for e in errores)


# ── Credenciales ────────────────────────────────────────────────
def test_generar_usuario_desde_email():
    assert processor.generar_usuario("ana.lopez@gmail.com", "steam") == "analopez"


def test_generar_usuario_fallback_a_steam():
    assert processor.generar_usuario("@raro", "steamuser") == "steamuser"


def test_generar_usuario_sin_ambos():
    assert processor.generar_usuario("", "") == "user"


def test_generar_codigo_formato_correcto():
    for _ in range(20):
        code = processor.generar_codigo()
        assert re.fullmatch(r"[A-Z2-9]{4}-[A-Z2-9]{4}", code)


def test_generar_pin_es_4_digitos():
    for _ in range(20):
        pin = processor.generar_pin()
        assert re.fullmatch(r"\d{4}", pin)


def test_hash_pin_es_sha256():
    h = processor.hash_pin("1234")
    assert len(h) == 64
    assert re.fullmatch(r"[0-9a-f]{64}", h)


def test_agregar_credenciales_columnas(sample_df):
    df = processor.agregar_credenciales(sample_df.drop(
        columns=["usuario", "codigo", "pin", "pin_hash"]))
    for col in ["usuario", "codigo", "pin", "pin_hash"]:
        assert col in df.columns


def test_agregar_credenciales_usuarios_unicos(sample_df):
    df = sample_df.drop(columns=["usuario"]).copy()
    df.loc[1, "email"] = df.loc[0, "email"]  # email similar → usuario colisiona
    df = processor.agregar_credenciales(df)
    assert df["usuario"].is_unique


def test_agregar_credenciales_pin_hash_coherente(sample_df):
    df = processor.agregar_credenciales(sample_df.drop(
        columns=["codigo", "pin", "pin_hash"]))
    for _, row in df.iterrows():
        assert processor.hash_pin(row["pin"]) == row["pin_hash"]


# ── URL ─────────────────────────────────────────────────────────
def test_build_export_url_xlsx():
    url = processor.build_export_url("ABC123", "xlsx", confirm=True)
    assert "format=xlsx" in url
    assert "confirm=t" in url


def test_build_export_url_sin_confirm():
    url = processor.build_export_url("ABC123", "csv", confirm=False)
    assert "confirm" not in url