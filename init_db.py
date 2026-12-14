# init_db.py
import os
import psycopg

def create_schema():
    database_url = os.environ["DATABASE_URL"]

    statements = [
        # 1) Crear tabla base si no existe (todas las columnas)
        """
        CREATE TABLE IF NOT EXISTS participantes (
            id BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
            nombre TEXT NOT NULL,
            telefono TEXT,
            email TEXT,
            asignado_a BIGINT REFERENCES participantes(id),
            email_sent_at TIMESTAMPTZ,
            created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
        );
        """,
        # 2) Asegurar columnas en tablas ya existentes (migración segura)
        "ALTER TABLE participantes ADD COLUMN IF NOT EXISTS telefono TEXT;",
        "ALTER TABLE participantes ADD COLUMN IF NOT EXISTS email TEXT;",
        "ALTER TABLE participantes ADD COLUMN IF NOT EXISTS asignado_a BIGINT;",
        "ALTER TABLE participantes ADD COLUMN IF NOT EXISTS email_sent_at TIMESTAMPTZ;",
        "ALTER TABLE participantes ADD COLUMN IF NOT EXISTS created_at TIMESTAMPTZ NOT NULL DEFAULT NOW();",
        # 3) Índice para búsquedas por nombre
        "CREATE INDEX IF NOT EXISTS idx_participantes_nombre ON participantes (LOWER(nombre));",
        # 4) Vista que usa el panel de admin (incluye las columnas nuevas)
        """
        CREATE OR REPLACE VIEW admin_participants_view AS
        SELECT
            id,
            nombre,
            telefono,
            email,
            asignado_a,
            email_sent_at,
            created_at
        FROM participantes;
        """,
        # 5) Si tienes otras tablas (sorteos, auditoría, etc.), agrégalas aquí
        # con CREATE TABLE IF NOT EXISTS + ALTER TABLE ADD COLUMN IF NOT EXISTS
    ]

    with psycopg.connect(database_url, autocommit=True) as conn:
        with conn.cursor() as cur:
            for stmt in statements:
                cur.execute(stmt)
    print("✅ Esquema verificado/actualizado correctamente")