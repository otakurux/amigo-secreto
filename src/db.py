"""Helper de conexión a PostgreSQL."""

import psycopg
from psycopg.rows import dict_row

from src import config


def connect(schema: str | None = None, row_factory=None) -> psycopg.Connection:
    """
    Abre una conexión a PostgreSQL.
    · `schema`: opcional, setea search_path (útil en tests).
    · `row_factory`: `dict_row` para acceder por nombre de columna.
    """
    dsn = config.get_database_url()
    con = psycopg.connect(dsn, row_factory=row_factory)

    effective_schema = schema or config.get_db_schema()
    if effective_schema:
        with con.cursor() as cur:
            cur.execute(f"SET search_path TO {effective_schema}")
        con.commit()

    return con