"""Migrate and import season-specific conference membership CSVs.

CSV columns: team, conference. An optional season column is accepted; otherwise
use --season. Existing rows without a season are preserved as 2025-26.
"""

import argparse
import csv
from pathlib import Path

from dotenv import load_dotenv

from utility.db import get_db_connection


LEGACY_SEASON = "2025-26"


def read_rows(path: Path, season: str) -> list[tuple[str, str, str]]:
    with path.open(newline="", encoding="utf-8-sig") as handle:
        reader = csv.DictReader(handle)
        columns = {column.strip().lower() for column in (reader.fieldnames or [])}
        if not {"team", "conference"}.issubset(columns):
            raise ValueError("CSV must contain team and conference columns")
        rows = []
        occurrences = {}
        for line_number, raw in enumerate(reader, start=2):
            normalized = {key.strip().lower(): (value or "").strip() for key, value in raw.items()}
            row_season = normalized.get("season") or season
            if not normalized["team"] or not normalized["conference"]:
                raise ValueError(f"Missing team or conference on CSV line {line_number}")
            rows.append((row_season, normalized["team"], normalized["conference"]))
            key = (row_season, normalized["team"])
            occurrences.setdefault(key, []).append((line_number, normalized["conference"]))
    duplicates = {key: entries for key, entries in occurrences.items() if len(entries) > 1}
    if duplicates:
        print("Duplicate season/team rows found:")
        for (duplicate_season, duplicate_team), entries in sorted(duplicates.items()):
            details = ", ".join(
                f"line {line_number} ({conference})"
                for line_number, conference in entries
            )
            print(f"  {duplicate_season} / {duplicate_team}: {details}")
        raise ValueError("CSV contains duplicate season/team rows")
    return rows


def apply_team_mappings(rows, cursor):
    """Resolve source team names to the canonical names already in the database."""
    cursor.execute("SELECT DISTINCT team FROM conferences WHERE team IS NOT NULL")
    known_teams = {row[0] for row in cursor.fetchall()}
    normalized_teams = {}
    for team in known_teams:
        normalized_teams.setdefault(team.replace("–", "-"), set()).add(team)

    cursor.execute("""
        SELECT source, source_name, canonical_name
        FROM name_mappings
        WHERE mapping_type = 'team'
        ORDER BY CASE source
            WHEN 'net' THEN 1
            WHEN 'kenpom' THEN 2
            WHEN 'ap' THEN 3
            WHEN 'logo' THEN 4
            ELSE 5
        END
    """)
    mappings = cursor.fetchall()
    mapping_lookup = {}
    for source, source_name, canonical_name in mappings:
        mapping_lookup.setdefault(source_name, []).append(canonical_name)

    resolved = []
    changes = []
    for season, team, conference in rows:
        canonical = team
        if team not in known_teams:
            normalized_matches = normalized_teams.get(team.replace("–", "-"), set())
            if len(normalized_matches) == 1:
                canonical = next(iter(normalized_matches))
            else:
                for candidate in mapping_lookup.get(team, []):
                    candidate_matches = normalized_teams.get(candidate.replace("–", "-"), set())
                    if candidate in known_teams or len(candidate_matches) == 1:
                        canonical = candidate if candidate in known_teams else next(iter(candidate_matches))
                        break
        if canonical != team:
            changes.append((season, team, canonical))
        resolved.append((season, canonical, conference))

    if changes:
        print("Applied team mappings:")
        for season, source, canonical in changes:
            print(f"  {season}: {source} -> {canonical}")

    duplicate_keys = {}
    for season, team, _ in resolved:
        duplicate_keys.setdefault((season, team), 0)
        duplicate_keys[(season, team)] += 1
    duplicates = {key: count for key, count in duplicate_keys.items() if count > 1}
    if duplicates:
        print("Duplicate rows after applying team mappings:")
        for (season, team), count in sorted(duplicates.items()):
            print(f"  {season} / {team}: {count} rows")
        raise ValueError("CSV contains duplicate season/team rows after applying mappings")
    return resolved


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("csv", nargs="?", type=Path, help="Conference CSV to import")
    parser.add_argument("--season", default="2026-27", help="Season for CSV rows without a season column")
    parser.add_argument("--migrate-only", action="store_true", help="Only add the season column and label legacy rows 2025-26")
    parser.add_argument("--replace", action="store_true",
                        help="Make each imported season match the CSV exactly: also remove that season's teams not in it")
    args = parser.parse_args()
    if not args.migrate_only and args.csv is None:
        parser.error("provide a CSV path or use --migrate-only")
    load_dotenv()
    rows = [] if args.migrate_only else read_rows(args.csv, args.season)

    connection = get_db_connection()
    try:
        with connection.cursor() as cursor:
            cursor.execute("ALTER TABLE conferences ADD COLUMN IF NOT EXISTS season VARCHAR")
            cursor.execute("UPDATE conferences SET season = %s WHERE season IS NULL", (LEGACY_SEASON,))
            cursor.execute("""
                CREATE UNIQUE INDEX IF NOT EXISTS conferences_season_team_key
                ON conferences (season, team)
            """)
            if rows:
                rows = apply_team_mappings(rows, cursor)
                if args.replace:
                    # Same transaction as the upsert: a failed import changes nothing.
                    for season in sorted({row[0] for row in rows}):
                        keep = sorted(row[1] for row in rows if row[0] == season)
                        marks = ", ".join(["%s"] * len(keep))
                        cursor.execute(f"DELETE FROM conferences WHERE season = %s AND team NOT IN ({marks})", (season, *keep))
                        print(f"Removed {cursor.rowcount} {season} rows not in the CSV")
                cursor.executemany("""
                    INSERT INTO conferences (season, team, conference)
                    VALUES (%s, %s, %s)
                    ON CONFLICT (season, team) DO UPDATE SET
                        conference = EXCLUDED.conference
                """, rows)
        connection.commit()
    except Exception:
        connection.rollback()
        raise
    finally:
        connection.close()
    if rows:
        print(f"Migrated conferences and upserted {len(rows)} rows for {sorted({row[0] for row in rows})}")
    else:
        print("Migrated conferences; existing rows are labeled 2025-26")


if __name__ == "__main__":
    main()
