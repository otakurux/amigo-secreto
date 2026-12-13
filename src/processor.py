"""
src/processor.py
Descarga respuestas de Google Forms (hoja pública), ignora las columnas de
confirmaciones, renombra las demás, valida y guarda CSV con credenciales.

Configuración vía .env (ver .env.example).

Importable desde tests: no hace sys.exit al cargarse.
"""

import sys
import hashlib
import secrets

import pandas as pd

from src import config


# ──────────────────────────────────────────────────────────────
# Constantes del dominio (no dependen del entorno)
# ──────────────────────────────────────────────────────────────
COLUMNS_MAP = {
    "Marca temporal": "timestamp",
    "Nombre completo": "nombre",
    "Correo electrónico": "email",
    "Número de celular / WhatsApp": "whatsapp",
    "Usuario de Steam": "steam_usuario",
    "Enlace a tu perfil de Steam": "steam_perfil",
    "Enlace a tu Wishlist de Steam": "steam_wishlist",
    "¿Qué géneros o estilos de juego disfrutas más?": "generos",
    "¿Hay algo que NO quieres recibir o que ya tengas en otra plataforma?": "no_recibir",
    "¿Cuánto más estarías dispuesto a ampliar el costo del regalo por encima del rango oficial de $5.00–$6.00 USD?": "ampliacion",
}

CAMPOS_OBLIGATORIOS = ["nombre", "email", "steam_usuario"]


# ──────────────────────────────────────────────────────────────
# URL de descarga (construida a partir del entorno)
# ──────────────────────────────────────────────────────────────
def build_export_url(file_id: str, fmt: str = "xlsx", confirm: bool = True) -> str:
    url = (
        f"https://docs.google.com/spreadsheets/d/{file_id}/export"
        f"?format={fmt}"
    )
    if confirm:
        url += "&confirm=t"
    return url


# ──────────────────────────────────────────────────────────────
# 1. DESCARGA
# ──────────────────────────────────────────────────────────────
def descargar() -> pd.DataFrame:
    """Descarga el Excel/CSV de Google Sheets y lo guarda en DATA_DIR."""
    file_id  = config.get_file_id()          # lazy: falla solo si se invoca
    fmt      = config.get_export_format()
    confirm  = config.get_export_confirm()
    url      = build_export_url(file_id, fmt, confirm)

    print(f"📥 Descargando desde Google Sheets (formato: {fmt})...")
    print(f"   URL: {url}")

    try:
        if fmt == "csv":
            df = pd.read_csv(url)
        else:
            engine = "openpyxl" if fmt == "xlsx" else "odf"
            df = pd.read_excel(url, engine=engine)
    except Exception as e:
        raise RuntimeError(
            f"No se pudo descargar el Excel: {e}\n"
            "Verifica:\n"
            "  1) Hoja compartida como 'Cualquiera con el enlace → Lector'.\n"
            "  2) Que FILE_ID en .env sea correcto."
        ) from e

    config.EXCEL_LOCAL.parent.mkdir(parents=True, exist_ok=True)
    if fmt == "xlsx":
        df.to_excel(config.EXCEL_LOCAL, index=False)
    else:
        df.to_csv(config.EXCEL_LOCAL, index=False)
    print(f"💾 Guardado local: {config.EXCEL_LOCAL}")
    return df


# ──────────────────────────────────────────────────────────────
# 2. RENOMBRAR
# ──────────────────────────────────────────────────────────────
def renombrar(df: pd.DataFrame) -> pd.DataFrame:
    """Aplica COLUMNS_MAP. Lanza ValueError si falta alguna columna."""
    df = df.copy()
    df.columns = [str(c).strip() for c in df.columns]

    norm_map = {k.strip().lower(): v for k, v in COLUMNS_MAP.items()}
    rename = {
        col: norm_map[col.strip().lower()]
        for col in df.columns
        if col.strip().lower() in norm_map
    }
    df = df.rename(columns=rename)

    faltantes = sorted(set(COLUMNS_MAP.values()) - set(df.columns))
    if faltantes:
        detectadas = "\n".join(f"   · {c}" for c in df.columns)
        raise ValueError(
            "Columnas del formulario NO encontradas:\n"
            + "\n".join(f"   - {f}" for f in faltantes)
            + f"\n\nColumnas detectadas en el Excel:\n{detectadas}"
        )

    return df[list(COLUMNS_MAP.values())]


# ──────────────────────────────────────────────────────────────
# 3. VALIDAR
# ──────────────────────────────────────────────────────────────
def validar(df: pd.DataFrame) -> list[str]:
    """Devuelve lista de errores (vacía = OK)."""
    errores: list[str] = []

    dup = df[df["email"].duplicated(keep=False)]
    if not dup.empty:
        errores.append(
            "Emails duplicados:\n"
            + dup[["nombre", "email"]].to_string(index=False)
        )

    for col in CAMPOS_OBLIGATORIOS:
        vacios = df[df[col].isna() | (df[col].astype(str).str.strip() == "")]
        if not vacios.empty:
            errores.append(
                f"Campo '{col}' vacío en filas: {vacios.index.tolist()}"
            )

    return errores


# ──────────────────────────────────────────────────────────────
# 4. CREDENCIALES
# ──────────────────────────────────────────────────────────────
def generar_usuario(email: str, steam_usuario: str) -> str:
    base = str(email).split("@")[0].strip().lower()
    base = "".join(c for c in base if c.isalnum())
    if not base:
        base = "".join(c for c in str(steam_usuario).lower() if c.isalnum()) or "user"
    return base


def generar_codigo() -> str:
    alphabet = "ABCDEFGHJKLMNPQRSTUVWXYZ23456789"
    raw = "".join(secrets.choice(alphabet) for _ in range(8))
    return f"{raw[:4]}-{raw[4:]}"


def generar_pin() -> str:
    return f"{secrets.randbelow(10_000):04d}"


def hash_pin(pin: str) -> str:
    return hashlib.sha256(pin.encode()).hexdigest()


def agregar_credenciales(df: pd.DataFrame) -> pd.DataFrame:
    """Añade usuario, codigo, pin y pin_hash. Desambigua usuarios duplicados."""
    df = df.copy()
    df["usuario"] = [
        generar_usuario(r["email"], r["steam_usuario"]) for _, r in df.iterrows()
    ]

    if df["usuario"].duplicated().any():
        counts: dict[str, int] = {}
        out: list[str] = []
        for u in df["usuario"]:
            if u in counts:
                counts[u] += 1
                out.append(f"{u}{counts[u]}")
            else:
                counts[u] = 1
                out.append(u)
        df["usuario"] = out

    df["codigo"]   = [generar_codigo() for _ in range(len(df))]
    df["pin"]      = [generar_pin() for _ in range(len(df))]
    df["pin_hash"] = [hash_pin(p) for p in df["pin"]]
    return df


# ──────────────────────────────────────────────────────────────
# 5. FLUJO PRINCIPAL (lo invoca data-processing.py)
# ──────────────────────────────────────────────────────────────
def main() -> int:
    """Devuelve un código de salida (0 = OK, 1 = error)."""
    try:
        df = renombrar(descargar())
    except (RuntimeError, ValueError) as e:
        print(f"\n❌ {e}")
        return 1

    print(f"📊 Participantes: {len(df)}")

    errores = validar(df)
    if errores:
        print("\n❌ ERRORES DE VALIDACIÓN:\n")
        for e in errores:
            print("  • " + e.replace("\n", "\n    ") + "\n")
        return 1
    print("✅ Validación OK (email único, campos obligatorios completos)")

    df = agregar_credenciales(df)

    config.CSV_PARTICIPANTES.parent.mkdir(parents=True, exist_ok=True)
    df.to_csv(config.CSV_PARTICIPANTES, index=False)
    df[["usuario", "nombre", "email", "codigo", "pin"]].to_csv(
        config.CSV_CREDENCIALES, index=False
    )

    print(f"\n🎉 Procesamiento completado.")
    print(f"📄 Datos completos : {config.CSV_PARTICIPANTES}")
    print(f"📄 Credenciales    : {config.CSV_CREDENCIALES}")
    print("⚠️  Reparte las credenciales por canal privado y BORRA ese CSV después.")
    return 0