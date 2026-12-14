import os
import psycopg

DATABASE_URL = os.environ["DATABASE_URL"]

# Cada sentencia se ejecuta por separado (psycopg3 no permite múltiples en un execute)
STATEMENTS = [
    """
    CREATE TABLE IF NOT EXISTS participantes (
        id BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
        nombre TEXT NOT NULL,
        telefono TEXT,
        email TEXT,
        created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
    );
    """,
    """
    CREATE INDEX IF NOT EXISTS idx_participantes_nombre
    ON participantes (LOWER(nombre));
    """,
    """
    CREATE OR REPLACE VIEW admin_participants_view AS
    SELECT
        id,
        nombre,
        telefono,
        email,
        created_at
    FROM participantes;
    """,
    # Agrega aquí las demás tablas/vistas que use tu proyecto:
    # CREATE TABLE IF NOT EXISTS sorteos (...);
    # CREATE OR REPLACE VIEW ...;
]

def main():
    with psycopg.connect(DATABASE_URL, autocommit=True) as conn:
        with conn.cursor() as cur:
            for stmt in STATEMENTS:
                cur.execute(stmt)
    print("✅ Esquema creado/actualizado correctamente")

if __name__ == "__main__":
    main()