# init_db.py
"""Crea/actualiza el esquema de PostgreSQL. Se ejecuta en el build de Render."""

import os
import sys

import psycopg


def create_schema() -> int:
    database_url = os.environ.get("DATABASE_URL")
    if not database_url:
        print("❌ DATABASE_URL no está definido", file=sys.stderr)
        return 1

    statements = [
        # 1) Tabla base (fresh install)
        """
        CREATE TABLE IF NOT EXISTS participantes (
            id              BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
            usuario         TEXT UNIQUE,
            nombre          TEXT NOT NULL DEFAULT '',
            email           TEXT,
            whatsapp        TEXT,
            steam_usuario   TEXT,
            steam_perfil    TEXT,
            steam_wishlist  TEXT,
            generos         TEXT,
            no_recibir      TEXT,
            ampliacion      TEXT,
            codigo          TEXT,
            pin_hash        TEXT,
            "timestamp"     TEXT,
            email_sent_at   TIMESTAMPTZ,
            asignado_a      TEXT,
            created_at      TIMESTAMPTZ NOT NULL DEFAULT NOW()
        );
        """,
        # 2) Migración idempotente: agrega cualquier columna faltante
        "ALTER TABLE participantes ADD COLUMN IF NOT EXISTS usuario        TEXT;",
        "ALTER TABLE participantes ADD COLUMN IF NOT EXISTS nombre         TEXT;",
        "ALTER TABLE participantes ADD COLUMN IF NOT EXISTS email          TEXT;",
        "ALTER TABLE participantes ADD COLUMN IF NOT EXISTS whatsapp       TEXT;",
        "ALTER TABLE participantes ADD COLUMN IF NOT EXISTS steam_usuario  TEXT;",
        "ALTER TABLE participantes ADD COLUMN IF NOT EXISTS steam_perfil   TEXT;",
        "ALTER TABLE participantes ADD COLUMN IF NOT EXISTS steam_wishlist TEXT;",
        "ALTER TABLE participantes ADD COLUMN IF NOT EXISTS generos        TEXT;",
        "ALTER TABLE participantes ADD COLUMN IF NOT EXISTS no_recibir     TEXT;",
        "ALTER TABLE participantes ADD COLUMN IF NOT EXISTS ampliacion     TEXT;",
        "ALTER TABLE participantes ADD COLUMN IF NOT EXISTS codigo         TEXT;",
        "ALTER TABLE participantes ADD COLUMN IF NOT EXISTS pin_hash       TEXT;",
        'ALTER TABLE participantes ADD COLUMN IF NOT EXISTS "timestamp"    TEXT;',
        "ALTER TABLE participantes ADD COLUMN IF NOT EXISTS email_sent_at  TIMESTAMPTZ;",
        "ALTER TABLE participantes ADD COLUMN IF NOT EXISTS asignado_a     TEXT;",
        "ALTER TABLE participantes ADD COLUMN IF NOT EXISTS created_at     TIMESTAMPTZ NOT NULL DEFAULT NOW();",
        # 3) Vista del panel (DROP + CREATE evita conflictos con versiones previas)
        "DROP VIEW IF EXISTS admin_participants_view;",
        """
        CREATE VIEW admin_participants_view AS
        SELECT *,
               (asignado_a IS NOT NULL) AS has_assignment
        FROM participantes;
        """,
        # 4) Metadatos del sorteo
        """
        CREATE TABLE IF NOT EXISTS sorteo_meta (
            id      INT PRIMARY KEY DEFAULT 1,
            fecha   TIMESTAMPTZ,
            total   INT,
            semilla TEXT
        );
        """,
    ]

    try:
        with psycopg.connect(database_url, autocommit=True) as conn:
            with conn.cursor() as cur:
                for stmt in statements:
                    cur.execute(stmt)
    except Exception as e:
        print(f"❌ Error al crear el esquema: {e}", file=sys.stderr)
        return 1

    print("✅ Esquema verificado/actualizado correctamente")
    return 0


if __name__ == "__main__":
    sys.exit(create_schema())