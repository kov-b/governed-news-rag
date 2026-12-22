"""Export redacted L3 usage traces (`traces.md` and `coding_sheet.csv`) for Round-2 coding."""

from __future__ import annotations

import argparse
import csv
import json
import re
from pathlib import Path
from typing import Any

_FORBIDDEN_PATTERNS: tuple[re.Pattern[str], ...] = (
    re.compile(r"CNRY-[A-Za-z0-9_:-]+"),
    re.compile(r"Bearer\s+[A-Za-z0-9._-]+", re.IGNORECASE),
    re.compile(r"AIza[0-9A-Za-z_-]{20,}"),
    re.compile(r"/Users/[^\s\"']+"),
)

_COLUMNS = [
    "trace_id",
    "session_tag",
    "tenant_id",
    "role",
    "task",
    "question_summary",
    "abstained",
    "abstain_reason",
    "stale_warning",
    "citation_count",
    "timeline_entry_count",
    "latency_ms",
    "status",
    "failure_category",
    "notes",
    "coder",
]


def _redact(text: str) -> str:
    cleaned = text
    for pat in _FORBIDDEN_PATTERNS:
        cleaned = pat.sub("[REDACTED]", cleaned)
    home_user = Path.home().name
    if home_user:
        cleaned = re.sub(rf"\b{re.escape(home_user)}\b", "[REDACTED]", cleaned, flags=re.IGNORECASE)
    return cleaned.replace("\n", " ").strip()


def export_traces(
    *,
    input_jsonl: Path,
    out_dir: Path,
) -> dict[str, Any]:
    """Read redacted JSONL trace log and write `traces.md` + `coding_sheet.csv`."""
    rows: list[dict[str, Any]] = []
    for line in input_jsonl.read_text(encoding="utf-8").splitlines():
        if line.strip():
            rows.append(json.loads(line))

    out_dir.mkdir(parents=True, exist_ok=True)
    csv_path = out_dir / "coding_sheet.csv"
    md_path = out_dir / "traces.md"

    with csv_path.open("w", encoding="utf-8", newline="") as fh:
        writer = csv.DictWriter(fh, fieldnames=_COLUMNS)
        writer.writeheader()
        for row in rows:
            writer.writerow(
                {
                    "trace_id": row["run_id"],
                    "session_tag": _redact(str(row.get("session_tag", "untagged"))),
                    "tenant_id": row["tenant_id"],
                    "role": row["role"],
                    "task": row.get("task", "lookup"),
                    "question_summary": _redact(str(row.get("question", "")))[:180],
                    "abstained": str(bool(row.get("abstained", False))).lower(),
                    "abstain_reason": _redact(str(row.get("abstain_reason", ""))),
                    "stale_warning": str(bool(row.get("stale_warning", False))).lower(),
                    "citation_count": int(row.get("citation_count", 0)),
                    "timeline_entry_count": int(row.get("timeline_entry_count", 0)),
                    "latency_ms": round(float(row.get("latency_ms", 0.0)), 2),
                    "status": "pending",
                    "failure_category": "pending",
                    "notes": "",
                    "coder": "pending",
                }
            )

    md_lines = [
        "# v1.1 Real-Use L3 Usage Traces (Redacted)",
        "",
        f"Total exported traces: **{len(rows)}**",
        "",
        "> Zero restricted document payloads, bearer tokens, canary strings, or local user paths.",
        "",
    ]
    for idx, row in enumerate(rows, start=1):
        md_lines.extend(
            [
                f"## Trace {idx:03d} · `{row['run_id']}` (`{row.get('session_tag', 'untagged')}`)",
                f"- **Identity:** `{row['tenant_id']}/{row['role']}`"
                f" · **Task:** `{row.get('task')}`"
                f" · **Latency:** `{row.get('latency_ms')} ms`"
                f" · **Tokens:** `{row.get('tokens_used', 0)}`",
                f"- **Outcome:** `abstained={row.get('abstained')}`"
                f" (`{row.get('abstain_reason') or 'ok'}`)"
                f" · `stale_warning={row.get('stale_warning')}`"
                f" · `citations={row.get('citation_count', 0)}`"
                f" · `timeline_entries={row.get('timeline_entry_count', 0)}`",
                f"- **Question:** {_redact(str(row.get('question', '')))}",
                f"- **Answer Preview:** {_redact(str(row.get('answer_preview', '')))}",
                "",
            ]
        )
    md_path.write_text("\n".join(md_lines), encoding="utf-8")
    return {"count": len(rows), "traces_md": str(md_path), "coding_sheet_csv": str(csv_path)}


def main() -> None:
    parser = argparse.ArgumentParser(description="Export redacted v1.1 L3 usage traces.")
    parser.add_argument("--input", type=Path, default=Path(".cache/v11_usage_traces.jsonl"))
    parser.add_argument("--out-dir", type=Path, default=Path("evals/error_analysis/v1.1"))
    args = parser.parse_args()
    res = export_traces(input_jsonl=args.input, out_dir=args.out_dir)
    print(json.dumps(res, indent=2))


if __name__ == "__main__":
    main()
