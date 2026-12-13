"""
src/loader.py
Carga data/participantes.csv en SQLite.

Novedades respecto a la versión anterior:
  · Columna `email_sent_at` en la tabla participantes.
  · Vista `admin_participants_view` (sin `asignado_a`) para el panel admin.
  · Migración automática si la tabla existe sin la columna nueva.
  · `mark_email_sent()` para que el mailer marque el estado.
  · Importable desde tests (sin sys.exit en tiempo de import).
"""

import sys
import hashlib
import sqlite3
import argparse
from datetime import datetime, timezone

import pandas as pd

from src import config


# ──────────────────────────────────────────────────────────────
# Constantes
# ──────────────────────────────────────────────────────────────
COLUMNAS_REQUERIDAS = ["usuario", "nombre", "email", "codigo", "pin_hash"]
COLUMNAS_INSERT = [
    "usuario", "nombre", "email", "whatsapp", "steam_usuario",
    "steam_perfil", "steam_wishlist", "generos", "no_recibir",
    "ampliacion", "codigo", "pin_hash", "timestamp",
]


# ──────────────────────────────────────────────────────────────
# 1. VALIDACIÓN DEL CSV
# ──────────────────────────────────────────────────────────────
def validar_csv(df: pd.DataFrame) -> None:
    """Lanza ValueError con todos los problemas detectados."""
    faltantes = [c for c in COLUMNAS_REQUERIDAS if c not in df.columns]
    if faltantes:
        raise ValueError(f"Faltan columnas en el CSV: {faltantes}")

    problemas: list[str] = []

    for col in ["usuario", "email", "codigo"]:
        dup = df[df[col].duplicated(keep=False)]
        if not dup.empty:
            problemas.append(
                f"Columna '{col}' con duplicados:\n"
                + dup[["nombre", col]].to_string(index=False)
            )

    invalidos = df[~df["pin_hash"].astype(str).str.fullmatch(r"[0-9a-f]{64}")]
    if not invalidos.empty:
        problemas.append(
            f"pin_hash inválido en {len(invalidos)} fila(s). "
            "Regenera el CSV con data-processing.py."
        )

    if problemas:
        raise ValueError("\n\n".join(problemas))


# ──────────────────────────────────────────────────────────────
# 2. ESQUEMA + MIGRACIÓN
# ──────────────────────────────────────────────────────────────
def crear_esquema(con: sqlite3.Connection) -> None:
    con.executescript("""
    CREATE TABLE IF NOT EXISTS participantes (
      id             INTEGER PRIMARY KEY AUTOINCREMENT,
      usuario        TEXT UNIQUE NOT NULL,
      nombre         TEXT NOT NULL,
      email          TEXT UNIQUE NOT NULL,
      whatsapp       TEXT,
      steam_usuario  TEXT,
      steam_perfil   TEXT,
      steam_wishlist TEXT,
      generos        TEXT,
      no_recibir     TEXT,
      ampliacion     TEXT,
      codigo         TEXT UNIQUE NOT NULL,
      pin_hash       TEXT NOT NULL,
      timestamp      TEXT,
      asignado_a     TEXT,
      email_sent_at  TEXT
    );

    CREATE INDEX IF NOT EXISTS idx_participantes_usuario ON participantes(usuario);
    CREATE INDEX IF NOT EXISTS idx_participantes_codigo  ON participantes(codigo);

    CREATE TABLE IF NOT EXISTS sorteo_meta (
      id       INTEGER PRIMARY KEY CHECK (id = 1),
      fecha    TEXT NOT NULL,
      total    INTEGER NOT NULL,
      semilla  TEXT
    );
    """)
    _migrar_esquema(con)
    _crear_vista_admin(con)


def _migrar_esquema(con: sqlite3.Connection) -> None:
    """Añade columnas nuevas si la tabla existía con un esquema viejo."""
    cols = [r[1] for r in con.execute("PRAGMA table_info(participantes)")]
    if "email_sent_at" not in cols:
        con.execute("ALTER TABLE participantes ADD COLUMN email_sent_at TEXT")
        con.commit()
        print("🔧 Migración: columna 'email_sent_at' añadida")


def _crear_vista_admin(con: sqlite3.Connection) -> None:
    """
    Vista SIN `asignado_a`. Todo el panel admin consulta aquí.
    Si la vista existe con otro esquema, se recrea.
    """
    con.executescript("""
    DROP VIEW IF EXISTS admin_participants_view;
    CREATE VIEW admin_participants_view AS
    SELECT
        usuario,
        nombre,
        email,
        whatsapp,
        steam_usuario,
        steam_perfil,
        steam_wishlist,
        generos,
        no_recibir,
        ampliacion,
        email_sent_at,
        (asignado_a IS NOT NULL) AS has_assignment
    FROM participantes;
    """)


# ──────────────────────────────────────────────────────────────
# 3. CARGA
# ──────────────────────────────────────────────────────────────
def cargar(con: sqlite3.Connection, df: pd.DataFrame) -> None:
    df = df.copy()
    for c in COLUMNAS_INSERT:
        if c not in df.columns:
            df[c] = ""

    rows = df[COLUMNAS_INSERT].fillna("").astype(str).values.tolist()
    placeholders = ",".join(["?"] * len(COLUMNAS_INSERT))
    sql = (
        f"INSERT INTO participantes ({','.join(COLUMNAS_INSERT)}) "
        f"VALUES ({placeholders})"
    )

    cur = con.cursor()
    cur.executemany(sql, rows)
    cur.execute(
        "INSERT OR REPLACE INTO sorteo_meta (id, fecha, total) "
        "VALUES (1, datetime('now'), ?)",
        (len(df),),
    )
    con.commit()


# ──────────────────────────────────────────────────────────────
# 4. MARCADO DE EMAIL ENVIADO (lo usa src/mailer.py)
# ──────────────────────────────────────────────────────────────
def mark_email_sent(
    con: sqlite3.Connection,
    usuarios: list[str],
    timestamp: str | None = None,
) -> int:
    """Marca `email_sent_at` para los usuarios indicados. Devuelve filas afectadas."""
    ts = timestamp or datetime.now(timezone.utc).isoformat(timespec="seconds")
    cur = con.cursor()
    cur.executemany(
        "UPDATE participantes SET email_sent_at = ? WHERE usuario = ?",
        [(ts, u) for u in usuarios],
    )
    con.commit()
    return cur.rowcount


def mark_email_sent_by_path(
    db_path,
    usuarios: list[str],
    timestamp: str | None = None,
) -> int:
    con = sqlite3.connect(db_path)
    try:
        return mark_email_sent(con, usuarios, timestamp)
    finally:
        con.close()


# ──────────────────────────────────────────────────────────────
# 5. RESUMEN
# ──────────────────────────────────────────────────────────────
def resumen(con: sqlite3.Connection) -> None:
    cur = con.cursor()
    total = cur.execute("SELECT COUNT(*) FROM participantes").fetchone()[0]
    sin_asignar = cur.execute(
        "SELECT COUNT(*) FROM participantes WHERE asignado_a IS NULL"
    ).fetchone()[0]
    sin_email = cur.execute(
        "SELECT COUNT(*) FROM participantes WHERE email_sent_at IS NULL"
    ).fetchone()[0]

    print(f"\n📊 Total en BD          : {total}")
    print(f"📊 Pendientes sorteo    : {sin_asignar} (asignado_a IS NULL)")
    print(f"📊 Pendientes de email  : {sin_email} (email_sent_at IS NULL)")

    print("\nPrimeras 3 filas (usuario | nombre | codigo | pin_hash[:12]…):")
    for row in cur.execute(
        "SELECT usuario, nombre, codigo, pin_hash FROM participantes LIMIT 3"
    ):
        print(f"  · {row[0]:22s} | {row[1]:30s} | {row[2]:9s} | {row[3][:12]}…")

    sospechosos = cur.execute(
        "SELECT COUNT(*) FROM participantes WHERE length(pin_hash) != 64"
    ).fetchone()[0]
    if sospechosos:
        print(f"⚠️  {sospechosos} fila(s) con pin_hash sospechoso")


# ──────────────────────────────────────────────────────────────
# 6. VERIFICAR LOGIN (test-friendly: acepta db_path opcional)
# ──────────────────────────────────────────────────────────────
def verificar_login(
    usuario: str,
    codigo: str,
    pin: str,
    db_path=None,
) -> tuple[bool, str]:
    """
    Devuelve (ok, mensaje). No imprime ni hace sys.exit.
    """
    db_path = db_path or config.DB_PATH
    if not db_path.exists():
        return False, f"No existe {db_path}"

    con = sqlite3.connect(db_path)
    try:
        row = con.execute(
            "SELECT nombre, pin_hash FROM participantes "
            "WHERE usuario=? AND codigo=?",
            (usuario, codigo),
        ).fetchone()
    finally:
        con.close()

    if not row:
        return False, "Usuario/código no encontrados"
    if hashlib.sha256(pin.encode()).hexdigest() != row[1]:
        return False, "PIN incorrecto"
    return True, f"Login OK → {row[0]}"


# ──────────────────────────────────────────────────────────────
# 7. MAIN (lo invoca data-load.py)
# ──────────────────────────────────────────────────────────────
def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--recreate", action="store_true",
                        help="Borrar la BD existente y recrearla")
    parser.add_argument("--no-recreate", action="store_true",
                        help="No borrar la BD existente")
    parser.add_argument("--verify", nargs=3,
                        metavar=("USUARIO", "CODIGO", "PIN"),
                        help="Probar un login contra la BD")
    args = parser.parse_args(argv)

    if args.verify:
        ok, msg = verificar_login(*args.verify)
        print(("✅ " if ok else "❌ ") + msg)
        return 0 if ok else 1

    if not config.CSV_PARTICIPANTES.exists():
        print(
            f"❌ No existe {config.CSV_PARTICIPANTES}.\n"
            "   Ejecuta primero: python data-processing.py"
        )
        return 1

    df = pd.read_csv(config.CSV_PARTICIPANTES, dtype=str).fillna("")

    try:
        validar_csv(df)
    except ValueError as e:
        print(f"❌ {e}")
        return 1
    print(f"✅ CSV válido: {len(df)} participantes")

    recreate = args.recreate or (
        config.env_bool("DB_RECREATE", default=False) and not args.no_recreate
    )

    if config.DB_PATH.exists():
        if recreate:
            config.DB_PATH.unlink()
            print(f"🗑️  BD anterior eliminada: {config.DB_PATH}")
        else:
            print(
                f"⚠️  {config.DB_PATH} ya existe.\n"
                "   Usa --recreate, activa DB_RECREATE=true en .env, "
                "o borra el archivo manualmente."
            )
            return 1

    config.DB_PATH.parent.mkdir(parents=True, exist_ok=True)
    con = sqlite3.connect(config.DB_PATH)
    try:
        crear_esquema(con)
        cargar(con, df)
        resumen(con)
    finally:
        con.close()

    print(f"\n💾 BD creada: {config.DB_PATH}")
    return 0