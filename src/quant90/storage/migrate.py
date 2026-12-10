"""Small, explicit, versioned schema migrations (works on SQLite and PostgreSQL).

`create_all` makes new tables; everything that changes an existing table goes here as a numbered step, recorded in
`schema_migration`. Steps are idempotent. Take a backup first (`quant90 backup`) before a production upgrade."""
from __future__ import annotations

from datetime import datetime, timezone

from sqlalchemy import inspect, text


def _add_column(table: str, col: str, ddl: str):
    def step(conn) -> None:
        insp = inspect(conn)
        if insp.has_table(table) and col not in {c["name"] for c in insp.get_columns(table)}:
            conn.execute(text(f"ALTER TABLE {table} ADD COLUMN {col} {ddl}"))
    return step


def _sql(stmt: str):
    return lambda conn: conn.execute(text(stmt))


MIGRATIONS = [
    ("001_research_entry_units", _add_column("research_entry", "units", "FLOAT DEFAULT 1.0")),
    ("002_research_entry_model_version", _add_column("research_entry", "model_version", "VARCHAR(40)")),
    ("003_one_automatic_settlement_per_pick", _sql("CREATE UNIQUE INDEX IF NOT EXISTS uq_auto_settlement ON pick_settlement "
                                                 "(pick_id) WHERE settled_by = 'auto'")),
]


def migrate(engine) -> list[str]:
    applied: list[str] = []
    with engine.begin() as conn:
        conn.execute(text("CREATE TABLE IF NOT EXISTS schema_migration (id VARCHAR(80) PRIMARY KEY, applied_at VARCHAR(40) NOT NULL)"))
        done = {r[0] for r in conn.execute(text("SELECT id FROM schema_migration"))}
        for mid, step in MIGRATIONS:
            if mid in done:
                continue
            step(conn)
            conn.execute(text("INSERT INTO schema_migration (id, applied_at) VALUES (:i, :t)"),
                         {"i": mid, "t": datetime.now(timezone.utc).isoformat()})
            applied.append(mid)
    return applied
