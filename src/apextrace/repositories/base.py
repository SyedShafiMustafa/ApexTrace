"""Shared repository plumbing."""

from sqlalchemy.orm import Session


class Repository:
    """Base class holding the session a repository operates within.

    Repositories receive a session instead of creating one, so a service decides
    transaction boundaries and tests can roll back cleanly.
    """

    def __init__(self, session: Session) -> None:
        self._session = session

    @property
    def session(self) -> Session:
        """The SQLAlchemy session owned by this repository."""

        return self._session
