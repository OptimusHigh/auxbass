"""
Audit imported tracks in tg_player.db using Shazam audio recognition.
Saves progress to a JSONL file so scans are resumable and strictly read-only.
"""
import argparse
import asyncio
import json
import os
import sqlite3
import sys
import time
from pathlib import Path

import aiohttp

ROOT_DIR = str(Path(__file__).resolve().parent.parent)
if ROOT_DIR not in sys.path:
    sys.path.insert(0, ROOT_DIR)
if os.path.isdir("/tmp/shazam_pkg") and "/tmp/shazam_pkg" not in sys.path:
    sys.path.append("/tmp/shazam_pkg")

from shazamio import Shazam

from shared.bot_factory import create_bot
from shared.matching import fuzzy_match_artist, fuzzy_match_title, normalize_title


def load_done_ids(output_path: Path) -> set[int]:
    done: set[int] = set()
    if not output_path.exists():
        return done
    with output_path.open("r", encoding="utf-8") as f:
        for line in f:
            line = line.strip()
            if not line:
                continue
            try:
                rec = json.loads(line)
                if "track_id" in rec:
                    done.add(int(rec["track_id"]))
            except Exception:
                pass
    return done


def classify_result(db_title: str, db_artist: str, shazam_track: dict | None) -> dict:
    if not shazam_track:
        return {"status": "unrecognized", "shazam_title": None, "shazam_artist": None, "title_score": None, "artist_score": None}

    sh_title = (shazam_track.get("title") or "").strip()
    sh_artist = (shazam_track.get("subtitle") or "").strip()
    if not sh_title:
        return {"status": "unrecognized", "shazam_title": None, "shazam_artist": None, "title_score": None, "artist_score": None}

    t_score = round(fuzzy_match_title(db_title or "", sh_title), 3)
    a_score = round(fuzzy_match_artist(db_artist or "", sh_artist), 3) if sh_artist else 0.0

    norm_db = normalize_title(db_title or "")
    norm_sh = normalize_title(sh_title)
    substring_match = bool(norm_db and norm_sh and (norm_db in norm_sh or norm_sh in norm_db))

    is_match = t_score >= 0.55 or substring_match or (a_score >= 0.70 and t_score >= 0.40)
    return {
        "status": "match" if is_match else "mismatch",
        "shazam_title": sh_title,
        "shazam_artist": sh_artist,
        "title_score": t_score,
        "artist_score": a_score,
    }


async def recognize_with_retry(shazam: Shazam, data: bytes, max_retries: int = 3) -> dict:
    for attempt in range(1, max_retries + 1):
        try:
            return await shazam.recognize(data)
        except Exception as exc:
            if attempt == max_retries:
                raise exc
            await asyncio.sleep(2.0 * attempt)
    return {}


async def run_audit(db_path: str, output_path: Path, limit: int, include_all: bool, delay: float) -> None:
    done_ids = load_done_ids(output_path)
    conn = sqlite3.connect(db_path)
    cur = conn.cursor()

    where_clause = "is_chunk = 0" if include_all else "is_chunk = 0 AND forward_source_type = 'bot'"
    cur.execute(
        f"SELECT id, file_id, title, artist, duration, forward_source_type "
        f"FROM tracks WHERE {where_clause} ORDER BY id DESC"
    )
    rows = [r for r in cur.fetchall() if r[0] not in done_ids]
    conn.close()

    if limit > 0:
        rows = rows[:limit]

    print(f"Pending tracks: {len(rows)} (already done: {len(done_ids)})", flush=True)
    if not rows:
        return

    bot = create_bot()
    shazam = Shazam()
    output_path.parent.mkdir(parents=True, exist_ok=True)

    counts = {"match": 0, "mismatch": 0, "unrecognized": 0, "error": 0}
    started = time.time()

    async with aiohttp.ClientSession() as sess:
        with output_path.open("a", encoding="utf-8") as out_f:
            for idx, (tid, fid, title, artist, duration, src_type) in enumerate(rows, 1):
                rec = {
                    "track_id": tid,
                    "db_title": title,
                    "db_artist": artist,
                    "duration": duration,
                    "source_type": src_type,
                }
                try:
                    tg_file = await bot.get_file(fid)
                    base_url = bot.session.api.base.split("/bot{token}")[0]
                    file_url = f"{base_url}/file/bot{bot.token}/{tg_file.file_path}"
                    async with sess.get(file_url, timeout=aiohttp.ClientTimeout(total=20)) as resp:
                        if resp.status != 200:
                            raise RuntimeError(f"HTTP {resp.status} fetching audio")
                        data = await resp.read()

                    res = await recognize_with_retry(shazam, data)
                    info = classify_result(title, artist, res.get("track"))
                    rec.update(info)
                    counts[info["status"]] += 1
                    if info["status"] == "mismatch":
                        print(
                            f"[MISMATCH] id={tid} DB='{artist} - {title}' "
                            f"SHAZAM='{info['shazam_artist']} - {info['shazam_title']}' "
                            f"(t={info['title_score']}, a={info['artist_score']})",
                            flush=True,
                        )
                except Exception as exc:
                    rec["status"] = "error"
                    rec["error"] = str(exc)
                    counts["error"] += 1
                    print(f"[ERROR] id={tid} ({artist} - {title}): {exc}", flush=True)

                out_f.write(json.dumps(rec, ensure_ascii=False) + "\n")
                out_f.flush()

                if idx % 25 == 0 or idx == len(rows):
                    elapsed = time.time() - started
                    print(
                        f"Progress {idx}/{len(rows)} in {elapsed:.1f}s | "
                        f"match={counts['match']} mismatch={counts['mismatch']} "
                        f"unrecognized={counts['unrecognized']} error={counts['error']}",
                        flush=True,
                    )
                if delay > 0:
                    await asyncio.sleep(delay)

    await bot.session.close()


def main() -> None:
    parser = argparse.ArgumentParser(description="Audit TG Player tracks via Shazam")
    parser.add_argument("--db", default="/home/container/tg_player.db")
    parser.add_argument("--output", default="/home/container/tmp/shazam_audit.jsonl")
    parser.add_argument("--limit", type=int, default=0)
    parser.add_argument("--all", action="store_true", help="Scan all non-chunk tracks, not just bot-imported")
    parser.add_argument("--delay", type=float, default=1.2, help="Delay between Shazam requests in seconds")
    args = parser.parse_args()

    asyncio.run(run_audit(args.db, Path(args.output), args.limit, args.all, args.delay))


if __name__ == "__main__":
    main()
