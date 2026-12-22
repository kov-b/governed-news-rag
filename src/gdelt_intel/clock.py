"""Clock abstraction and deterministic evaluation date anchoring."""

from __future__ import annotations

import datetime as dt
from dataclasses import dataclass
from typing import Any, Protocol, runtime_checkable


@runtime_checkable
class Clock(Protocol):
    """Source of current calendar date and UTC timestamp."""

    def today(self) -> dt.date:
        """Return the active UTC calendar date."""
        ...

    def now(self) -> dt.datetime:
        """Return the active timezone-aware UTC datetime."""
        ...


class SystemClock:
    """Production wall-clock provider backed by UTC system time."""

    def today(self) -> dt.date:
        return dt.datetime.now(dt.UTC).date()

    def now(self) -> dt.datetime:
        return dt.datetime.now(dt.UTC)


@dataclass(frozen=True)
class FixedClock:
    """Deterministic historical clock anchored to a pinned ISO calendar date."""

    anchor: dt.date

    def today(self) -> dt.date:
        return self.anchor

    def now(self) -> dt.datetime:
        return dt.datetime.combine(self.anchor, dt.time(23, 59, 59), tzinfo=dt.UTC)


def parse_reference_date(value: str | dt.date | None) -> dt.date | None:
    """Parse an ISO YYYY-MM-DD string or `datetime.date` into `datetime.date`."""
    if value is None or value == "":
        return None
    if isinstance(value, dt.date) and not isinstance(value, dt.datetime):
        return value
    if isinstance(value, str):
        return dt.date.fromisoformat(value.strip())
    raise TypeError(f"Unsupported reference_date type: {type(value).__name__}")


def build_eval_clock(
    settings: Any = None,
    *,
    cli_date: str | dt.date | None = None,
) -> FixedClock:
    """Construct a deterministic `FixedClock` for offline/historical evaluations.

    Raises `ValueError` if neither `cli_date` nor `settings.eval_reference_date`
    is set so evaluations never silently fall back to wall-clock time.
    """
    raw = cli_date if cli_date is not None else getattr(settings, "eval_reference_date", None)
    parsed = parse_reference_date(raw)
    if parsed is None:
        raise ValueError(
            "EVAL_REFERENCE_DATE (or --reference-date) is required for historical evaluations; "
            "refusing to substitute wall-clock time."
        )
    return FixedClock(anchor=parsed)
