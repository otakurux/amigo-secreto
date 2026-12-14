"""src/loader.py — Carga CSV a PostgreSQL con PIN cifrado."""

import argparse
import hashlib
from datetime import datetime, timezone

import pandas as pd
import psycopg

from src import config, db
from src.crypto import encrypt_pin


COLUMNAS_REQUERIDAS = ["usuario", "nombre", "email", "codigo", "pin_hash", "pin"]
COLUMNAS_INSERT = [
    "usuario", "nombre", "email", "whatsapp", "steam_usuario",
    "steam_perfil", "steam_wishlist", "generos", "no_recibir",
    "ampliacion", "codigo", "pin_hash", "timestamp", "pin_encrypted",
]


# ─────────────────────────────────────────────
# Validación
# ─────────────────────────────────────────────
def validar_csv(df: pd.DataFrame) -> None:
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
        problemas.append(f"pin_hash inválido en {len(invalidos)} fila(s).")

    if problemas:
        raise ValueError("\n\n".join(problemas))


# ─────────────────────────────────────────────
# Esquema
# ─────────────────────────────────────────────
def crear_esquema(con: psycopg.Connection) -> None:
    with con.cursor() as cur:
        cur.execute("""
        CREATE TABLE IF NOT EXISTS participantes (
          id             SERIAL PRIMARY KEY,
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
          pin_encrypted  TEXT,
          "timestamp"    TEXT,
          asignado_a     TEXT,
          email_sent_at  TEXT
        );
        """)

        cur.execute("CREATE INDEX IF NOT EXISTS idx_participantes_usuario ON participantes(usuario);")
        cur.execute("CREATE INDEX IF NOT EXISTS idx_participantes_codigo  ON participantes(codigo);")

        cur.execute("""
        CREATE TABLE IF NOT EXISTS sorteo_meta (
          id       INTEGER PRIMARY KEY CHECK (id = 1),
          fecha    TEXT NOT NULL,
          total    INTEGER NOT NULL,
          semilla  TEXT
        );
        """)

        # Migración idempotente: añadir columnas nuevas si faltan
        cur.execute("""
        DO $$
        BEGIN
          IF NOT EXISTS (
            SELECT 1 FROM information_schema.columns
            WHERE table_name='participantes' AND column_name='email_sent_at'
          ) THEN
            ALTER TABLE participantes ADD COLUMN email_sent_at TEXT;
          END IF;

          IF NOT EXISTS (
            SELECT 1 FROM information_schema.columns
            WHERE table_name='participantes' AND column_name='pin_encrypted'
          ) THEN
            ALTER TABLE participantes ADD COLUMN pin_encrypted TEXT;
          END IF;
        END
        $$;
        """)

        # Vista admin — SIN pin_encrypted, SIN asignado_a
        cur.execute("DROP VIEW IF EXISTS admin_participants_view;")
        cur.execute("""
        CREATE VIEW admin_participants_view AS
        SELECT
            usuario, nombre, email, whatsapp,
            steam_usuario, steam_perfil, steam_wishlist,
            generos, no_recibir, ampliacion,
            email_sent_at,
            (asignado_a IS NOT NULL)::int AS has_assignment
        FROM participantes;
        """)

    con.commit()


# ─────────────────────────────────────────────
# Carga
# ─────────────────────────────────────────────
def cargar(con: psycopg.Connection, df: pd.DataFrame) -> None:
    df = df.copy()
    for c in COLUMNAS_INSERT:
        if c not in df.columns and c != "pin_encrypted":
            df[c] = ""

    if "pin" not in df.columns:
        raise ValueError("El CSV debe incluir la columna 'pin' (necesaria para cifrarla).")

    # Cifrar PINs
    df["pin_encrypted"] = df["pin"].astype(str).apply(encrypt_pin)

    placeholders = ",".join(["%s"] * len(COLUMNAS_INSERT))
    cols = ",".join(f'"{c}"' if c == "timestamp" else c for c in COLUMNAS_INSERT)
    sql = f"INSERT INTO participantes ({cols}) VALUES ({placeholders})"

    rows = df[COLUMNAS_INSERT].fillna("").astype(str).values.tolist()

    with con.cursor() as cur:
        cur.executemany(sql, rows)
        cur.execute("""
        INSERT INTO sorteo_meta (id, fecha, total)
        VALUES (1, CURRENT_TIMESTAMP::text, %s)
        ON CONFLICT (id) DO UPDATE
        SET fecha = EXCLUDED.fecha, total = EXCLUDED.total
        """, (len(df),))
    con.commit()


# ─────────────────────────────────────────────
# Marcar email enviado
# ─────────────────────────────────────────────
def mark_email_sent(
    con: psycopg.Connection,
    usuarios: list[str],
    timestamp: str | None = None,
) -> int:
    ts = timestamp or datetime.now(timezone.utc).isoformat(timespec="seconds")
    with con.cursor() as cur:
        cur.executemany(
            "UPDATE participantes SET email_sent_at = %s WHERE usuario = %s",
            [(ts, u) for u in usuarios],
        )
        affected = cur.rowcount
    con.commit()
    return affected


# ─────────────────────────────────────────────
# Resumen
# ─────────────────────────────────────────────
def resumen(con: psycopg.Connection) -> None:
    with con.cursor() as cur:
        cur.execute("SELECT COUNT(*) FROM participantes")
        total = cur.fetchone()[0]
        cur.execute("SELECT COUNT(*) FROM participantes WHERE asignado_a IS NULL")
        sin_asignar = cur.fetchone()[0]
        cur.execute("SELECT COUNT(*) FROM participantes WHERE email_sent_at IS NULL")
        sin_email = cur.fetchone()[0]
        cur.execute("SELECT COUNT(*) FROM participantes WHERE pin_encrypted IS NOT NULL AND pin_encrypted != ''")
        con_pin = cur.fetchone()[0]

        print(f"\n📊 Total en BD          : {total}")
        print(f"📊 Pendientes sorteo    : {sin_asignar}")
        print(f"📊 Pendientes de email  : {sin_email}")
        print(f"📊 Con PIN cifrado      : {con_pin}")

        cur.execute("""
            SELECT usuario, nombre, codigo, pin_hash
            FROM participantes ORDER BY usuario LIMIT 3
        """)
        print("\nPrimeras 3 filas (usuario | nombre | codigo | pin_hash[:12]…):")
        for u, n, c, h in cur.fetchall():
            print(f"  · {u:22s} | {n:30s} | {c:9s} | {h[:12]}…")


# ─────────────────────────────────────────────
# Login
# ─────────────────────────────────────────────
def verificar_login(usuario: str, codigo: str, pin: str) -> tuple[bool, str]:
    try:
        con = db.connect()
    except Exception as e:
        return False, f"No se pudo conectar: {e}"

    try:
        with con.cursor() as cur:
            cur.execute(
                "SELECT nombre, pin_hash FROM participantes "
                "WHERE usuario=%s AND codigo=%s",
                (usuario, codigo),
            )
            row = cur.fetchone()
    finally:
        con.close()

    if not row:
        return False, "Usuario/código no encontrados"
    if hashlib.sha256(pin.encode()).hexdigest() != row[1]:
        return False, "PIN incorrecto"
    return True, f"Login OK → {row[0]}"


# ─────────────────────────────────────────────
# Main
# ─────────────────────────────────────────────
def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--recreate", action="store_true",
                        help="Borrar tabla participantes y recrearla")
    parser.add_argument("--verify", nargs=3, metavar=("USUARIO", "CODIGO", "PIN"))
    args = parser.parse_args(argv)

    if args.verify:
        ok, msg = verificar_login(*args.verify)
        print(("✅ " if ok else "❌ ") + msg)
        return 0 if ok else 1

    if not config.CSV_PARTICIPANTES.exists():
        print(f"❌ No existe {config.CSV_PARTICIPANTES}. Corre data-processing.py primero.")
        return 1

    df = pd.read_csv(config.CSV_PARTICIPANTES, dtype=str).fillna("")
    try:
        validar_csv(df)
    except ValueError as e:
        print(f"❌ {e}")
        return 1
    print(f"✅ CSV válido: {len(df)} participantes")

    con = db.connect()
    try:
        if args.recreate:
            with con.cursor() as cur:
                cur.execute("DROP VIEW IF EXISTS admin_participants_view")
                cur.execute("DROP TABLE IF EXISTS participantes CASCADE")
                cur.execute("DROP TABLE IF EXISTS sorteo_meta CASCADE")
            con.commit()
            print("🗑️  Tablas anteriores eliminadas")

        crear_esquema(con)
        cargar(con, df)
        resumen(con)
    finally:
        con.close()

    print("\n💾 Datos cargados en PostgreSQL (PIN cifrado con Fernet)")
    return 0