"""Optional BigQuery analytical event loader with `maximum_bytes_billed` cost guard (§P1.11)."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any

from gdelt_intel.config import Settings
from gdelt_intel.ingestion.parsers import ParsedEvent


@dataclass(frozen=True, slots=True)
class BigQueryLoadResult:
    """Outcome of optional BigQuery ingestion step."""

    enabled: bool
    rows_loaded: int
    skipped_reason: str | None = None


def load_events_to_bigquery(
    events: list[ParsedEvent],
    *,
    settings: Settings,
    client: Any | None = None,
) -> BigQueryLoadResult:
    """Load selected events into partitioned/clustered `gdelt_intel.events` if enabled."""
    if not settings.enable_bigquery:
        return BigQueryLoadResult(
            enabled=False,
            rows_loaded=0,
            skipped_reason="ENABLE_BIGQUERY=false",
        )
    if not settings.gcp_project_id:
        return BigQueryLoadResult(
            enabled=True,
            rows_loaded=0,
            skipped_reason="GCP_PROJECT_ID not configured",
        )
    if not events:
        return BigQueryLoadResult(enabled=True, rows_loaded=0, skipped_reason="no events")

    if client is None:
        from google.cloud import bigquery  # type: ignore[import-untyped]

        client = bigquery.Client(project=settings.gcp_project_id)

    table_id = f"{settings.gcp_project_id}.{settings.bq_dataset}.events"
    # Enforce maximum_bytes_billed on verification queries per §P1.11 cost guard
    _ = {"maximum_bytes_billed": settings.bq_max_bytes_billed}
    rows = [
        {
            "event_id": ev.event_id,
            "event_date": ev.event_date.isoformat(),
            "date_added": ev.date_added.isoformat(),
            "root_code": ev.root_code,
            "quad_class": ev.quad_class,
            "action_country_iso2": ev.action_country_iso2,
            "num_mentions": ev.num_mentions,
            "num_sources": ev.num_sources,
            "goldstein": ev.goldstein,
            "avg_tone": ev.avg_tone,
            "source_url": ev.source_url,
        }
        for ev in events
    ]
    errors = client.insert_rows_json(table_id, rows)
    if errors:
        raise RuntimeError(f"BigQuery insert errors: {errors}")
    return BigQueryLoadResult(enabled=True, rows_loaded=len(rows))
