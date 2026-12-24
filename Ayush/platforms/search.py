"""Ranked YouTube search (the only source for text queries)."""
import difflib
import re

import yt_dlp

FILLER = {"song", "songs", "ost", "soundtrack", "sound", "track", "original", "by", "official", "audio", "video", "full", "music", "the"}
BAD = ["slowed", "reverb", "remix", "cover", "karaoke", "8d", "nightcore", "sped up", "lofi", "lyrics", "lyrical", "shorts",
       "full movie", "episode", "teaser", "trailer", "promo", "jukebox", "reaction", "status", "mashup"]
OPTS = {"extract_flat": True, "quiet": True, "no_warnings": True, "socket_timeout": 15}
_cache = {}  # normalized query -> ranked results
_by_id = {}  # video id -> result


def words(text):
    text = (text or "").lower().replace("lo-fi", "lofi")
    return [w for w in re.split(r"[\s|:;\-_()\[\]{}.,!?'\"&/#]+", text) if w]


def score(query, item):
    """Returns (score, playable)."""
    title = words(item.get("title"))
    channel_name = item.get("channel") or item.get("uploader") or ""
    channel = words(channel_name)
    asked = words(query)
    tokens = [w for w in asked if w not in FILLER] or asked

    def has(word, found):
        return word in found or (len(word) >= 4 and bool(difflib.get_close_matches(word, found, n=1, cutoff=0.75)))

    matches = sum(has(w, title + channel) for w in tokens)
    total = 10 * matches
    total += 5 if channel_name.lower().endswith("- topic") else 0
    total += 3 if any(has(w, channel) for w in tokens) else 0
    total += 2 if {"official", "ost"} & set(title) else 0

    padded, padded_query = f" {' '.join(title)} ", f" {' '.join(asked)} "
    penalties = sum(f" {t} " in padded and f" {t} " not in padded_query for t in BAD)
    duration = item.get("duration") or 0
    if duration and (duration < 45 or duration > 600) and not {"full", "jukebox", "movie"} & set(asked):
        penalties += 1
    return total - 20 * penalties, matches > 0 and not penalties


def _result(entry, playable=True):
    seconds = int(entry.get("duration") or 0)
    result = {
        "id": entry["id"],
        "title": entry.get("title") or "YouTube track",
        "duration": seconds,
        "duration_min": f"{seconds // 60}:{seconds % 60:02d}",
        "thumb": f"https://i.ytimg.com/vi/{entry['id']}/hqdefault.jpg",
        "playable": playable,
    }
    _by_id[result["id"]] = result
    return result


def _extract(target):
    with yt_dlp.YoutubeDL(OPTS) as ydl:
        data = ydl.extract_info(target, download=False)
    entries = data["entries"] if "entries" in data else [data]
    return [e for e in entries if e and e.get("id")]


def search(query):
    """All candidates, best first."""
    query = " ".join(str(query).lower().split())
    if query in _cache:
        return _cache[query]
    entries = []
    for target in (f"ytsearch10:{query}", f"ytsearch1:{query}"):
        try:
            entries = _extract(target)
        except Exception as e:
            print(f"[SEARCH] {target} failed: {e}", flush=True)
        if entries:
            break
    ranked = sorted(((score(query, e), e) for e in entries),
                    key=lambda p: (p[0][0], p[1].get("view_count") or 0), reverse=True)
    for (total, _), e in ranked[:5]:
        print(f"[SEARCH] '{query}' id={e['id']} score={total} duration={e.get('duration')} "
              f"channel={e.get('channel') or e.get('uploader')!r} title={e.get('title')!r}", flush=True)
    results = [_result(e, playable) for (_, playable), e in ranked]
    if results:
        _cache[query] = results
    return results


def lookup(video_id):
    """Details for a direct link; never fails."""
    if video_id in _by_id:
        return _by_id[video_id]
    try:
        entry = _extract(f"https://www.youtube.com/watch?v={video_id}")[0]
    except Exception as e:
        print(f"[SEARCH] details for {video_id} failed: {e}", flush=True)
        return _result({"id": video_id})
    return _result(entry)
