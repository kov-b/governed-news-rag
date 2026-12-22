"""Bring a new customer on board: read their files, screen personal data, load, check."""

from onboarding.connector import (
    ConnectorFetchResult,
    RobotsRespectingUrlConnector,
    discover_folder_documents,
    is_safe_public_url,
)
from onboarding.kit import (
    OnboardingReport,
    generate_demo_onboarding_fixture,
    onboard_documents_offline,
    onboard_documents_to_db,
    upsert_tenant_record,
)
from onboarding.parsers import ParsedDocument, parse_bytes, parse_file

__all__ = [
    "ConnectorFetchResult",
    "OnboardingReport",
    "ParsedDocument",
    "RobotsRespectingUrlConnector",
    "discover_folder_documents",
    "generate_demo_onboarding_fixture",
    "is_safe_public_url",
    "onboard_documents_offline",
    "onboard_documents_to_db",
    "parse_bytes",
    "parse_file",
    "upsert_tenant_record",
]
