"""Rewrite legacy media URLs in the database to the public CDN base.

Historically `S3Storage.upload_file` built URLs with `get_local_ip()`, so on the
server it stored rows like:

    http://168.119.250.159:9000/gloubex-media/listings/abc.jpg   (direct MinIO)
    http://168.119.250.159:8000/uploads/listings/abc.jpg         (local fallback)

Both point at ports that should not be public. This script rewrites them to
`{CDN_BASE_URL}/<key>` so that media is only ever served through nginx.

Idempotent: rows already on the target base are left untouched, so it is safe
to run more than once.

Usage:
    python scripts/normalize_media_urls.py --dry-run   # report only
    python scripts/normalize_media_urls.py             # apply

Run the dry-run first, and take a database backup before applying.

IMPORTANT ordering note: run this BEFORE closing MinIO port 9000 in the
firewall. App versions already installed on phones normalize URLs client-side,
but only for rows they fetch after this migration.
"""

import argparse
import asyncio
import os
import re
import sys
from urllib.parse import urlparse

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from sqlalchemy import text
from sqlalchemy.ext.asyncio import create_async_engine

from app.config import settings

# (table, column) pairs holding public media URLs.
TARGETS = [
    ("listing_images", "image_url"),
    ("listing_images", "thumbnail_url"),
    ("listings", "video_url"),
    ("users", "avatar_url"),
    ("users", "self_photo_url"),
    ("banners", "image_url"),
]

BUCKET = settings.S3_BUCKET_NAME
CDN_BASE = settings.CDN_BASE_URL.rstrip("/")

# http(s)://<host>[:port]/<bucket>/<key>  or  .../uploads/<key>
LEGACY_PATH_RE = re.compile(
    rf"^/(?:{re.escape(BUCKET)}|uploads)/(?P<key>.+)$"
)


def normalize(url: str) -> str | None:
    """Return the rewritten URL, or None if the row needs no change."""
    if not url or not url.startswith(("http://", "https://")):
        return None
    if url.startswith(f"{CDN_BASE}/"):
        return None  # already correct

    parsed = urlparse(url)
    match = LEGACY_PATH_RE.match(parsed.path)
    if not match:
        return None  # unrecognised shape — leave it alone rather than guess

    key = match.group("key")
    if not key:
        return None
    return f"{CDN_BASE}/{key}"


async def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--dry-run",
        action="store_true",
        help="report what would change without writing anything",
    )
    args = parser.parse_args()

    print(f"Database : {settings.masked_database_url}")
    print(f"CDN base : {CDN_BASE}")
    print(f"Bucket   : {BUCKET}")
    print(f"Mode     : {'DRY RUN (no writes)' if args.dry_run else 'APPLY'}")
    print()

    if CDN_BASE.startswith("http://") or "localhost" in CDN_BASE:
        print(
            f"WARNING: CDN_BASE_URL is {CDN_BASE!r}. Set it to the public HTTPS "
            "base (e.g. https://gloubex.uz/gloubex-media) in .env before applying."
        )
        if not args.dry_run:
            print("Refusing to write non-public URLs into the database. Aborting.")
            return 1
        print()

    engine = create_async_engine(settings.DATABASE_URL)
    total_changed = 0
    total_scanned = 0

    try:
        for table, column in TARGETS:
            async with engine.begin() as conn:
                exists = await conn.scalar(
                    text(
                        "SELECT 1 FROM information_schema.columns "
                        "WHERE table_name = :t AND column_name = :c"
                    ),
                    {"t": table, "c": column},
                )
                if not exists:
                    print(f"{table}.{column}: skipped (column not present)")
                    continue

                rows = (
                    await conn.execute(
                        text(
                            f"SELECT id, {column} AS url FROM {table} "
                            f"WHERE {column} IS NOT NULL AND {column} <> ''"
                        )
                    )
                ).all()

                updates = []
                for row in rows:
                    new_url = normalize(row.url)
                    if new_url and new_url != row.url:
                        updates.append({"id": row.id, "url": new_url, "old": row.url})

                total_scanned += len(rows)
                total_changed += len(updates)
                print(f"{table}.{column}: {len(updates)} of {len(rows)} rows to rewrite")

                for u in updates[:3]:
                    print(f"    {u['old']}\n  ->{u['url']}")
                if len(updates) > 3:
                    print(f"    ... and {len(updates) - 3} more")

                if updates and not args.dry_run:
                    await conn.execute(
                        text(f"UPDATE {table} SET {column} = :url WHERE id = :id"),
                        [{"id": u["id"], "url": u["url"]} for u in updates],
                    )
                    print(f"    applied {len(updates)} updates")
    finally:
        await engine.dispose()

    print()
    print(f"Scanned {total_scanned} rows, {total_changed} need rewriting.")
    if args.dry_run and total_changed:
        print("Re-run without --dry-run to apply.")
    return 0


if __name__ == "__main__":
    sys.exit(asyncio.run(main()))
