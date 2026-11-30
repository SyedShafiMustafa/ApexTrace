"""Inspection helpers for the packaged Alembic migration scripts.

The image and a source checkout resolve migrations through the same
``apextrace:migrations`` script location, so readiness can report whether the
connected database is under Alembic control without depending on the process
working directory. No database path or SQL text is ever returned to a client.
"""

from __future__ import annotations

from functools import lru_cache

from alembic.config import Config
from alembic.script import ScriptDirectory
from sqlalchemy import text
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session

#: Package-relative location used by ``alembic.ini`` and the test configuration.
MIGRATION_SCRIPT_LOCATION = "apextrace:migrations"


@lru_cache(maxsize=1)
def head_revision() -> str | None:
    """Return the head revision declared by the packaged migration scripts."""

    config = Config()
    config.set_main_option("script_location", MIGRATION_SCRIPT_LOCATION)
    return ScriptDirectory.from_config(config).get_current_head()


def current_revision(session: Session) -> str | None:
    """Return the revision recorded in ``alembic_version``.

    ``None`` means the database is not under Alembic control: either the table
    has not been created (a ``create_all`` bootstrap or an empty database) or
    the database cannot be queried. Readiness reports both as not ready.
    """

    try:
        row = session.execute(text("SELECT version_num FROM alembic_version")).first()
    except SQLAlchemyError:
        return None
    return None if row is None else str(row[0])
