"""Bounded pagination primitives shared by the read-only API services."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Generic, TypeVar

ItemT = TypeVar("ItemT")


@dataclass(frozen=True, slots=True)
class PageResult(Generic[ItemT]):
    """One bounded page of results plus the total number of matching rows.

    ``total`` is the count of everything matching the filter, not the size of
    this page, so a client can compute the remaining pages without over-fetching.
    """

    items: list[ItemT]
    total: int
    limit: int
    offset: int

    @property
    def returned(self) -> int:
        """Number of items actually present in this page."""

        return len(self.items)
