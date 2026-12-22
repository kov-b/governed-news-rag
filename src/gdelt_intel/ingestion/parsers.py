"""Parsers for GDELT 2.0 Events (61 cols), Mentions (16 cols), and GKG 2.1 (27 cols)."""

from __future__ import annotations

import datetime as dt
import io
import re
import zipfile
from collections import Counter
from dataclasses import dataclass, field

from gdelt_intel.ingestion.reference import ReferenceTables

# Official GDELT 2.0 Event Database Codebook (exactly 61 tab-separated columns, no header).
EVENT_COLUMNS: tuple[str, ...] = (
    "GLOBALEVENTID",
    "SQLDATE",
    "MonthYear",
    "Year",
    "FractionDate",
    "Actor1Code",
    "Actor1Name",
    "Actor1CountryCode",
    "Actor1KnownGroupCode",
    "Actor1EthnicCode",
    "Actor1Religion1Code",
    "Actor1Religion2Code",
    "Actor1Type1Code",
    "Actor1Type2Code",
    "Actor1Type3Code",
    "Actor2Code",
    "Actor2Name",
    "Actor2CountryCode",
    "Actor2KnownGroupCode",
    "Actor2EthnicCode",
    "Actor2Religion1Code",
    "Actor2Religion2Code",
    "Actor2Type1Code",
    "Actor2Type2Code",
    "Actor2Type3Code",
    "IsRootEvent",
    "EventCode",
    "EventBaseCode",
    "EventRootCode",
    "QuadClass",
    "GoldsteinScale",
    "NumMentions",
    "NumSources",
    "NumArticles",
    "AvgTone",
    "Actor1Geo_Type",
    "Actor1Geo_FullName",
    "Actor1Geo_CountryCode",
    "Actor1Geo_ADM1Code",
    "Actor1Geo_ADM2Code",
    "Actor1Geo_Lat",
    "Actor1Geo_Long",
    "Actor1Geo_FeatureID",
    "Actor2Geo_Type",
    "Actor2Geo_FullName",
    "Actor2Geo_CountryCode",
    "Actor2Geo_ADM1Code",
    "Actor2Geo_ADM2Code",
    "Actor2Geo_Lat",
    "Actor2Geo_Long",
    "Actor2Geo_FeatureID",
    "ActionGeo_Type",
    "ActionGeo_FullName",
    "ActionGeo_CountryCode",
    "ActionGeo_ADM1Code",
    "ActionGeo_ADM2Code",
    "ActionGeo_Lat",
    "ActionGeo_Long",
    "ActionGeo_FeatureID",
    "DATEADDED",
    "SOURCEURL",
)

# Official GDELT 2.0 Mentions table (16 tab-separated columns).
MENTION_COLUMNS: tuple[str, ...] = (
    "GLOBALEVENTID",
    "EventTimeDate",
    "MentionTimeDate",
    "MentionType",
    "MentionSourceName",
    "MentionIdentifier",
    "SentenceID",
    "Actor1CharOffset",
    "Actor2CharOffset",
    "ActionCharOffset",
    "InRawText",
    "Confidence",
    "MentionDocLen",
    "MentionDocTone",
    "MentionDocTranslationInfo",
    "Extras",
)

# Official GDELT 2.1 Global Knowledge Graph table (27 tab-separated columns).
GKG_COLUMNS: tuple[str, ...] = (
    "GKGRECORDID",
    "V2.1DATE",
    "V2SourceCollectionIdentifier",
    "V2SourceCommonName",
    "V2DocumentIdentifier",
    "V1Counts",
    "V2.1Counts",
    "V1Themes",
    "V2EnhancedThemes",
    "V1Locations",
    "V2EnhancedLocations",
    "V1Persons",
    "V2EnhancedPersons",
    "V1Organizations",
    "V2EnhancedOrganizations",
    "V1.5Tone",
    "V2.1EnhancedDates",
    "V2GCAM",
    "V2.1SharingImage",
    "V2.1RelatedImages",
    "V2.1SocialImageEmbeds",
    "V2.1SocialVideoEmbeds",
    "V2.1Quotations",
    "V2.1AllNames",
    "V2.1Amounts",
    "V2.1TranslationInfo",
    "V2ExtrasXML",
)

if len(EVENT_COLUMNS) != 61 or len(MENTION_COLUMNS) != 16 or len(GKG_COLUMNS) != 27:
    raise RuntimeError("Invalid GDELT schema column count definition")

_PAGE_TITLE_RE = re.compile(r"<PAGE_TITLE>(.*?)</PAGE_TITLE>", re.IGNORECASE | re.DOTALL)


@dataclass(frozen=True, slots=True)
class ParsedEvent:
    """Typed parsed row from a GDELT 2.0 `.export.CSV.zip` file."""

    event_id: int
    event_date: dt.date
    date_added: dt.datetime
    actor1_code: str | None
    actor1_name: str | None
    actor1_country_iso2: str | None
    actor2_code: str | None
    actor2_name: str | None
    actor2_country_iso2: str | None
    is_root_event: bool
    event_code: str
    base_code: str
    root_code: str
    quad_class: int
    goldstein: float | None
    avg_tone: float | None
    num_mentions: int
    num_sources: int
    num_articles: int
    action_country_fips: str | None
    action_country_iso2: str | None
    action_geo_name: str | None
    action_geo_feature_id: str | None
    action_lat: float | None
    action_lon: float | None
    source_url: str


@dataclass(frozen=True, slots=True)
class ParsedMention:
    """Typed parsed row from a GDELT 2.0 `.mentions.CSV.zip` file."""

    event_id: int
    mention_time: dt.datetime
    source_name: str
    mention_url: str
    confidence: int
    doc_tone: float | None


@dataclass(slots=True)
class ParseResult[T]:
    """Parsed rows plus quarantine and decoding error counts."""

    rows: list[T] = field(default_factory=list)
    rows_parsed: int = 0
    rows_bad: int = 0
    bad_reasons: Counter[str] = field(default_factory=Counter)
    invalid_utf8_count: int = 0


def _opt_str(val: str) -> str | None:
    cleaned = val.strip()
    return cleaned if cleaned else None


def _opt_float(val: str) -> float | None:
    cleaned = val.strip()
    if not cleaned:
        return None
    return float(cleaned)


def _parse_sqldate(val: str) -> dt.date:
    cleaned = val.strip()
    if len(cleaned) != 8 or not cleaned.isdigit():
        raise ValueError(f"Invalid SQLDATE: {val!r}")
    return dt.datetime.strptime(cleaned, "%Y%m%d").date()


def _parse_gdelt_utc(val: str) -> dt.datetime:
    cleaned = val.strip()
    if len(cleaned) != 14 or not cleaned.isdigit():
        raise ValueError(f"Invalid UTC timestamp: {val!r}")
    return dt.datetime.strptime(cleaned, "%Y%m%d%H%M%S").replace(tzinfo=dt.UTC)


def _read_first_zip_member(raw_zip: bytes) -> tuple[str, int]:
    """Extract and decode the single CSV member from a GDELT zip, counting U+FFFD replacements."""
    with zipfile.ZipFile(io.BytesIO(raw_zip)) as zf:
        names = [n for n in zf.namelist() if not n.endswith("/")]
        if not names:
            raise ValueError("Zip archive contains no files")
        raw_bytes = zf.read(names[0])
    decoded = raw_bytes.decode("utf-8", errors="replace")
    # Count replacement characters introduced by invalid UTF-8 sequences
    replacement_count = decoded.count("\ufffd")
    return decoded, replacement_count


def parse_events_zip(raw_zip: bytes, refs: ReferenceTables) -> ParseResult[ParsedEvent]:
    """Parse GDELT 2.0 Events zip bytes into typed `ParsedEvent` records."""
    result: ParseResult[ParsedEvent] = ParseResult()
    text, invalid_utf8 = _read_first_zip_member(raw_zip)
    result.invalid_utf8_count = invalid_utf8

    for raw_line in text.splitlines():
        if not raw_line.strip():
            continue
        cols = raw_line.split("\t")
        if len(cols) != len(EVENT_COLUMNS):
            result.rows_bad += 1
            result.bad_reasons["wrong_column_count"] += 1
            continue
        try:
            event_id = int(cols[0])
            event_date = _parse_sqldate(cols[1])
            date_added = _parse_gdelt_utc(cols[59])
            quad_class = int(cols[29])
            if quad_class not in (1, 2, 3, 4):
                raise ValueError(f"Invalid QuadClass: {quad_class}")
            source_url = cols[60].strip()
            if not source_url:
                raise ValueError("Missing SOURCEURL")

            action_fips = _opt_str(cols[53])
            actor1_country = _opt_str(cols[7])
            actor2_country = _opt_str(cols[17])

            event = ParsedEvent(
                event_id=event_id,
                event_date=event_date,
                date_added=date_added,
                actor1_code=_opt_str(cols[5]),
                actor1_name=_opt_str(cols[6]),
                actor1_country_iso2=refs.actor_country_to_iso2(actor1_country),
                actor2_code=_opt_str(cols[15]),
                actor2_name=_opt_str(cols[16]),
                actor2_country_iso2=refs.actor_country_to_iso2(actor2_country),
                is_root_event=cols[25].strip() == "1",
                event_code=cols[26].strip(),
                base_code=cols[27].strip(),
                root_code=cols[28].strip(),
                quad_class=quad_class,
                goldstein=_opt_float(cols[30]),
                avg_tone=_opt_float(cols[34]),
                num_mentions=int(cols[31] or 0),
                num_sources=int(cols[32] or 0),
                num_articles=int(cols[33] or 0),
                action_country_fips=action_fips,
                action_country_iso2=refs.fips_country_to_iso2(action_fips),
                action_geo_name=_opt_str(cols[52]),
                action_geo_feature_id=_opt_str(cols[58]),
                action_lat=_opt_float(cols[56]),
                action_lon=_opt_float(cols[57]),
                source_url=source_url,
            )
            result.rows.append(event)
            result.rows_parsed += 1
        except (ValueError, IndexError) as exc:
            result.rows_bad += 1
            result.bad_reasons[type(exc).__name__] += 1
    return result


def parse_mentions_zip(raw_zip: bytes) -> ParseResult[ParsedMention]:
    """Parse GDELT 2.0 Mentions zip bytes into typed `ParsedMention` records."""
    result: ParseResult[ParsedMention] = ParseResult()
    text, invalid_utf8 = _read_first_zip_member(raw_zip)
    result.invalid_utf8_count = invalid_utf8

    for raw_line in text.splitlines():
        if not raw_line.strip():
            continue
        cols = raw_line.split("\t")
        if len(cols) != len(MENTION_COLUMNS):
            result.rows_bad += 1
            result.bad_reasons["wrong_column_count"] += 1
            continue
        try:
            mention = ParsedMention(
                event_id=int(cols[0]),
                mention_time=_parse_gdelt_utc(cols[2]),
                source_name=cols[4].strip(),
                mention_url=cols[5].strip(),
                confidence=int(cols[11] or 0),
                doc_tone=_opt_float(cols[13]),
            )
            result.rows.append(mention)
            result.rows_parsed += 1
        except (ValueError, IndexError) as exc:
            result.rows_bad += 1
            result.bad_reasons[type(exc).__name__] += 1
    return result


def extract_page_title(extras_xml: str) -> str | None:
    """Safely extract `<PAGE_TITLE>` from GKG V2ExtrasXML without XML parser entity risks."""
    match = _PAGE_TITLE_RE.search(extras_xml)
    if not match:
        return None
    title = re.sub(r"\s+", " ", match.group(1)).strip()
    return title if title else None


def parse_gkg_titles_zip(raw_zip: bytes) -> tuple[dict[str, str], ParseResult[tuple[str, str]]]:
    """Parse GKG 2.1 zip bytes and return a `{document_url: page_title}` lookup plus counts."""
    result: ParseResult[tuple[str, str]] = ParseResult()
    titles: dict[str, str] = {}
    text, invalid_utf8 = _read_first_zip_member(raw_zip)
    result.invalid_utf8_count = invalid_utf8

    for raw_line in text.splitlines():
        if not raw_line.strip():
            continue
        cols = raw_line.split("\t")
        if len(cols) != len(GKG_COLUMNS):
            result.rows_bad += 1
            result.bad_reasons["wrong_column_count"] += 1
            continue
        doc_url = cols[4].strip()
        extras = cols[26]
        result.rows_parsed += 1
        if not doc_url:
            continue
        title = extract_page_title(extras)
        if title:
            titles[doc_url] = title
            result.rows.append((doc_url, title))
    return titles, result
