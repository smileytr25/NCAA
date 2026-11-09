# SQLite transition

1. Export a consistent, read-only Neon snapshot once. Preserve every table,
   primary/unique key, index, check, foreign key, and display view. Compare row
   counts and validate SQLite integrity before changing the application default.
2. Make SQLite the default connection. Translate the existing parameterized
   PostgreSQL queries through a tested SQLGlot adapter. Neon remains available
   only to the explicit migration command; no runtime fallback is permitted.
3. Keep the writable local database outside Git. Publish compressed, checksummed
   SQLite snapshots in `data/sqlite/`. Keep personal watchlists outside published
   snapshots. On startup/new connections, import a changed snapshot after a pull.
4. Run each GitHub scraper against an isolated local SQLite database. Publish its
   snapshot with a normal Git commit. If another writer wins first, reload its
   newer snapshot and rerun the idempotent job before retrying the push.
5. Store trained model files in Git rather than requiring R2 downloads. Preserve
   existing browser notebook data. Validate real API routes, derived-table
   refreshes, workflow configuration, restore/checksum behavior, and offline use.

Neon is retained untouched as a rollback source. The private, full initial
export is retained in `.local/` and is never committed. GitHub jobs no longer
need the Neon secret after this migration is published.
