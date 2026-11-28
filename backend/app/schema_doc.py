"""Plain-SQL documentation generated from the SQLAlchemy models, so it never drifts from the code.

  flask --app run export-schema            # writes ../docs/schema.sql (PostgreSQL, as used on Neon)
  flask --app run export-schema --dialect sqlite

The app itself still creates its tables with db.create_all(); this file is for reading and for the course report.
"""
import os

import click
from flask.cli import with_appcontext
from sqlalchemy.dialects import postgresql, sqlite
from sqlalchemy.schema import CreateIndex, CreateTable

from .models import db

DIALECTS = {"postgresql": postgresql.dialect(), "sqlite": sqlite.dialect()}
HEADER = """-- MediSafe database schema ({dialect})
-- Generated from backend/app/models.py by `flask --app run export-schema`. Do not edit by hand.
-- The app creates these tables itself on start-up (db.create_all); this file documents them.
"""


def schema_sql(dialect="postgresql"):
    d = DIALECTS[dialect]
    out = [HEADER.format(dialect=dialect)]
    for table in db.metadata.sorted_tables:          # dependency order: referenced tables first
        doc = (table.name, (getattr(_model_for(table), "__doc__", "") or "").strip().split("\n")[0])
        out.append(f"\n-- {doc[0]}: {doc[1]}" if doc[1] else f"\n-- {doc[0]}")
        ddl = "\n".join(line.rstrip() for line in str(CreateTable(table).compile(dialect=d)).strip().splitlines())
        out.append(ddl.replace("\t", "    ") + ";")
        for ix in sorted(table.indexes, key=lambda i: i.name or ""):
            out.append(str(CreateIndex(ix).compile(dialect=d)).strip() + ";")
    return "\n".join(out) + "\n"


def _model_for(table):
    for m in db.Model.registry.mappers:
        if m.local_table is table:
            return m.class_
    return None


@click.command("export-schema")
@with_appcontext
@click.option("--dialect", type=click.Choice(sorted(DIALECTS)), default="postgresql")
@click.option("--out", default=None, help="Output file (default: docs/schema.sql)")
def export_schema_command(dialect, out):
    """Write the database schema as plain SQL."""
    path = out or os.path.join(os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))), "docs",
                               "schema.sql" if dialect == "postgresql" else f"schema.{dialect}.sql")
    with open(path, "w", encoding="utf-8", newline="\n") as f:
        f.write(schema_sql(dialect))
    click.echo(f"Wrote {path}")
