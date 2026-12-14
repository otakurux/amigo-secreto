# init_db.py
import os
import psycopg

def create_schema():
    database_url = os.environ["DATABASE_URL"]
    statements = [
        # 1. Crear la tabla base si no existe (con todas las columnas deseadas)
        """
        CREATE TABLE IF NOT EXISTS participantes (
            id BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
            usuario TEXT UNIQUE NOT NULL,
            nombre TEXT NOT NULL,
            email TEXT,
            whatsapp TEXT,
            steam_usuario TEXT,
            steam_perfil TEXT,
            steam_wishlist TEXT,
            generos TEXT,
            no_recibir TEXT,
            ampliacion TEXT,
            email_sent_at TIMESTAMPTZ,
            asignado_a TEXT, -- Asignamos el 'usuario', no el 'id'
            created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
        );
        """,
        # 2. Agregar columnas si la tabla ya existía de antes
        "ALTER TABLE participantes ADD COLUMN IF NOT EXISTS email_sent_at TIMESTAMPTZ;",
        "ALTER TABLE participantes ADD COLUMN IF NOT EXISTS asignado_a TEXT;",
        "ALTER TABLE participantes ADD COLUMN IF NOT EXISTS usuario TEXT;",
        "ALTER TABLE participantes ADD COLUMN IF NOT EXISTS whatsapp TEXT;",
        "ALTER TABLE participantes ADD COLUMN IF NOT EXISTS steam_usuario TEXT;",
        "ALTER TABLE participantes ADD COLUMN IF NOT EXISTS steam_perfil TEXT;",
        "ALTER TABLE participantes ADD COLUMN IF NOT EXISTS steam_wishlist TEXT;",
        "ALTER TABLE participantes ADD COLUMN IF NOT EXISTS generos TEXT;",
        "ALTER TABLE participantes ADD COLUMN IF NOT EXISTS no_recibir TEXT;",
        "ALTER TABLE participantes ADD COLUMN IF NOT EXISTS ampliacion TEXT;",
        # 3. Crear la vista que usa el panel de admin
        """
        CREATE OR REPLACE VIEW admin_participants_view AS
        SELECT *,
               (asignado_a IS NOT NULL) AS has_assignment
        FROM participantes;
        """,
        # 4. Asegurar la tabla de metadatos del sorteo
        """
        CREATE TABLE IF NOT EXISTS sorteo_meta (
            id INT PRIMARY KEY DEFAULT 1,
            fecha TIMESTAMPTZ,
            total INT,
            semilla TEXT
        );
        """,
    ]
    with psycopg.connect(database_url, autocommit=True) as conn:
        with conn.cursor() as cur:
            for stmt in statements:
                cur.execute(stmt)
    print("✅ Esquema verificado/actualizado correctamente")