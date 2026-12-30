"""
Purge legacy auto-generated albums (where creator_id IS NULL).

Safe: preserves all tracks, user_library, playlists, and track_enrichments!
Only deletes auto-generated rows from `albums` and `album_tracks`.
Community-curated albums (creator_id IS NOT NULL) are untouched.

Usage:
    python scripts/purge_auto_albums.py           # Dry-run (default)
    python scripts/purge_auto_albums.py --apply     # Actually delete auto-albums
"""
import argparse
import os
import sqlite3
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
if sys.stdout and hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")

DB_PATH = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "tg_player.db")


def main():
    parser = argparse.ArgumentParser(description="Purge legacy auto-generated albums")
    parser.add_argument("--apply", action="store_true", help="Apply deletion (default is dry-run)")
    parser.add_argument("--db", default=DB_PATH, help="Path to SQLite database")
    args = parser.parse_args()

    if not os.path.exists(args.db):
        print(f"Database not found: {args.db}")
        sys.exit(1)

    conn = sqlite3.connect(args.db)
    c = conn.cursor()

    c.execute("PRAGMA table_info(albums)")
    cols = {row[1] for row in c.fetchall()}
    has_creator = "creator_id" in cols

    if has_creator:
        c.execute("SELECT COUNT(*) FROM albums WHERE creator_id IS NULL")
        auto_count = c.fetchone()[0]
        c.execute("SELECT COUNT(*) FROM albums WHERE creator_id IS NOT NULL")
        curated_count = c.fetchone()[0]
        c.execute(
            "SELECT COUNT(*) FROM album_tracks WHERE album_id IN (SELECT id FROM albums WHERE creator_id IS NULL)"
        )
        link_count = c.fetchone()[0]
    else:
        c.execute("SELECT COUNT(*) FROM albums")
        auto_count = c.fetchone()[0]
        curated_count = 0
        c.execute("SELECT COUNT(*) FROM album_tracks")
        link_count = c.fetchone()[0]

    print(f"Auto-generated albums to purge: {auto_count}")
    print(f"Album-track links to purge: {link_count}")
    print(f"Community-curated albums preserved: {curated_count}")

    if not args.apply:
        print("\n[DRY-RUN] No changes written. Pass --apply to execute.")
        conn.close()
        return

    if has_creator:
        c.execute("DELETE FROM album_tracks WHERE album_id IN (SELECT id FROM albums WHERE creator_id IS NULL)")
        c.execute("DELETE FROM albums WHERE creator_id IS NULL")
    else:
        c.execute("DELETE FROM album_tracks")
        c.execute("DELETE FROM albums")

    conn.commit()
    conn.close()
    print(f"\n[SUCCESS] Deleted {auto_count} auto-generated albums and {link_count} links.")


if __name__ == "__main__":
    main()
