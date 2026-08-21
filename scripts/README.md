# Maintenance scripts

Run these from the **project root** (`backend/`), not from inside this folder:

```bash
python scripts/<name>.py
```

They read configuration from `backend/.env`, so make sure it points at the
database you intend to touch. Several of them write data — check the table
below before running anything on the server.

## Routine

| Script | Safe to re-run | What it does |
| --- | --- | --- |
| `reindex_listings.py` | yes | Pushes every `active` listing into Meilisearch in batches. Use after a database restore or when search looks stale. |
| `setup_minio.py` | yes | Creates the media bucket and applies the public read-only policy. The app does this on startup too; this is for bootstrapping a fresh MinIO volume. |
| `create_superuser.py` | yes | Creates (or promotes) an admin account for the SQLAdmin panel at `/admin`. |
| `query_active_db.py` | yes | Read-only. Dumps listings and listing images — a quick "what is actually in the database" check. |

## Migrations

| Script | Safe to re-run | What it does |
| --- | --- | --- |
| `normalize_media_urls.py` | yes | **Writes.** Rewrites legacy media URLs (`http://<ip>:9000/...`, `http://<ip>:8000/uploads/...`) to `CDN_BASE_URL`. Always start with `--dry-run`. Must be run **before** closing MinIO port 9000 in the firewall. |
| `add_contact_phone_col.py` | yes | Adds `listings.contact_phone` if missing. Superseded by `init_db()`, kept for older databases. |

## Destructive — read first

| Script | Safe to re-run | What it does |
| --- | --- | --- |
| `reseed_categories.py` | no | **`TRUNCATE categories CASCADE`**, then re-seeds all 657 categories. Cascades into `listings.category_id`. Development only. |
| `restore_all_data.py` | no | Recreates demo users, categories and listings. Development only. |
| `update_user_phone.py` | no | Fills every `users.phone IS NULL` row with a generated `+99890777NNNN` number. Development only. |

## `one_off/`

Data corrections that were once wired into the application startup path. They
are not migrations and must not run automatically.

| Script | What it does |
| --- | --- |
| `fix_category.py` | Renames the mangled "Home & Garden" category row. Used to run on every boot from `init_db()`. |
