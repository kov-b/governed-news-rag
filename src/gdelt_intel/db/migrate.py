"""Idempotent numbered SQL migration runner executing as `app_owner`."""

from __future__ import annotations

import argparse
import hashlib
from pathlib import Path
from urllib.parse import urlparse, urlunparse

import psycopg

from gdelt_intel.config import Settings

_DEFAULT_MIGRATIONS_DIR = Path(__file__).resolve().parents[3] / "db" / "migrations"


def _derive_eval_owner_url(settings: Settings) -> str:
    owner_url = settings.database_url_owner.get_secret_value()
    parsed = urlparse(owner_url)
    parsed_eval = urlparse(settings.eval_database_url.get_secret_value())
    eval_db = parsed_eval.path.lstrip("/") or "gdelt_rag_eval"
    return urlunparse(parsed._replace(path=f"/{eval_db}"))


def apply_migrations(conninfo: str, migrations_dir: Path | None = None) -> list[str]:
    """Apply unapplied `.sql` files in lexical order and record SHA-256 in `schema_migrations`."""
    mig_dir = migrations_dir or _DEFAULT_MIGRATIONS_DIR
    files = sorted(mig_dir.glob("*.sql"))
    applied_now: list[str] = []

    with psycopg.connect(conninfo, autocommit=False) as conn:
        with conn.cursor() as cur:
            cur.execute(
                """
                CREATE TABLE IF NOT EXISTS schema_migrations (
                    version TEXT PRIMARY KEY,
                    sha256 CHAR(64) NOT NULL,
                    applied_at TIMESTAMPTZ NOT NULL DEFAULT now()
                )
                """
            )
            cur.execute("SELECT version, sha256 FROM schema_migrations")
            existing = {row[0]: row[1] for row in cur.fetchall()}

            for sql_file in files:
                version = sql_file.name
                raw_sql = sql_file.read_text(encoding="utf-8")
                digest = hashlib.sha256(raw_sql.encode("utf-8")).hexdigest()
                if version in existing:
                    if existing[version] != digest:
                        raise RuntimeError(
                            f"Migration checksum mismatch for {version}: "
                            f"db={existing[version]} vs file={digest}"
                        )
                    continue
                cur.execute(raw_sql)
                cur.execute(
                    "INSERT INTO schema_migrations (version, sha256) VALUES (%s, %s)",
                    (version, digest),
                )
                applied_now.append(version)
        conn.commit()
    return applied_now


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Apply numbered PostgreSQL SQL migrations.")
    parser.add_argument(
        "--target",
        choices=["live", "eval", "both"],
        default="both",
        help="Target database(s)",
    )
    parser.add_argument("--migrations-dir", type=Path, default=_DEFAULT_MIGRATIONS_DIR)
    args = parser.parse_args(argv)

    settings = Settings()
    targets: list[tuple[str, str]] = []
    if args.target in ("live", "both"):
        targets.append(("live", settings.database_url_owner.get_secret_value()))
    if args.target in ("eval", "both"):
        targets.append(("eval", _derive_eval_owner_url(settings)))

    for label, dsn in targets:
        applied = apply_migrations(dsn, args.migrations_dir)
        print(f"Migrations [{label}]: applied {applied or 'none (up to date)'}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
