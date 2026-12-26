import asyncio
import os
import re
import time
from typing import Union
import yt_dlp
from pyrogram.enums import MessageEntityType
from pyrogram.types import Message
import aiohttp
import config

from Ayush.platforms.search import lookup, search

try:
    from py_yt import VideosSearch, Playlist
except ImportError:
    try:
        from youtubesearchpython.__future__ import VideosSearch
        from youtubesearchpython import Playlist
    except ImportError:
        VideosSearch = None
        Playlist = None

API_URL = getattr(config, "API_URL", None) or os.environ.get("API_URL") or os.environ.get("AAYU_API_URL") or "https://aayuapi.onrender.com"
if API_URL:
    API_URL = API_URL.rstrip("/")

API_KEY = getattr(config, "API_KEY", None) or os.environ.get("API_KEY") or os.environ.get("AAYU_API_KEY") or "AAYU-API-80FF-83BD866C"

DOWNLOAD_DIR = "downloads"
os.makedirs(DOWNLOAD_DIR, exist_ok=True)
os.makedirs("cache", exist_ok=True)


def time_to_seconds(time):
    stringt = str(time)
    return sum(int(x) * 60 ** i for i, x in enumerate(reversed(stringt.split(":"))))


def extract_video_id(link: str):
    link = str(link).strip()
    match = re.search(r"(?:youtu\.be/|[?&]v=|shorts/|live/|embed/)([A-Za-z0-9_-]{11})", link)
    if match:
        return match.group(1)
    return link if re.fullmatch(r"[A-Za-z0-9_-]{11}", link) else None


async def resolve(link: str) -> dict:
    """Link or song name -> one video. Raises LookupError instead of guessing."""
    loop = asyncio.get_event_loop()
    is_url = "youtu.be" in link or "youtube.com" in link
    video_id = extract_video_id(link) if is_url else None
    if video_id:
        return await loop.run_in_executor(None, lookup, video_id)
    results = await loop.run_in_executor(None, search, link)
    for result in results:
        if result["playable"]:
            print(f"[SEARCH] '{link}' picked {result['id']} {result['title']!r}", flush=True)
            return result
    raise LookupError(f"No confident match for '{link}'")


_downloads = {}  # video id -> running task


def _cached_audio(video_id: str):
    for ext in ("mp3", "m4a", "webm"):
        path = os.path.join(DOWNLOAD_DIR, f"{video_id}.{ext}")
        if os.path.exists(path) and os.path.getsize(path) > 10000:
            return path
    return None


async def _via_ytdlp(video_id: str):
    opts = {
        "format": "bestaudio[ext=m4a]/bestaudio/18/best",
        "outtmpl": os.path.join(DOWNLOAD_DIR, f"{video_id}.%(ext)s"),
        "quiet": True,
        "no_warnings": True,
        "noplaylist": True,
        "socket_timeout": 15,
    }

    def fetch():
        with yt_dlp.YoutubeDL(opts) as ydl:
            info = ydl.extract_info(f"https://www.youtube.com/watch?v={video_id}", download=True)
            return ydl.prepare_filename(info)

    try:
        path = await asyncio.get_event_loop().run_in_executor(None, fetch)
        if os.path.exists(path) and os.path.getsize(path) > 10000:
            return path
    except Exception as e:
        print(f"[YTDLP ERROR] {video_id}: {e}", flush=True)
    return None


async def _via_api(video_id: str):
    file_path = os.path.join(DOWNLOAD_DIR, f"{video_id}.mp3")
    part = file_path + ".part"
    params = {"url": video_id, "type": "audio", "api_key": API_KEY}
    try:
        async with aiohttp.ClientSession() as session:
            async with session.get(f"{API_URL}/download", params=params, timeout=aiohttp.ClientTimeout(total=120)) as resp:
                print(f"[API] {video_id} HTTP {resp.status}", flush=True)
                if resp.status != 200:
                    print(f"[API] body: {(await resp.text())[:200]}", flush=True)
                    return None
                with open(part, "wb") as f:
                    async for chunk in resp.content.iter_chunked(262144):
                        f.write(chunk)
        if os.path.getsize(part) > 10000:
            os.replace(part, file_path)
            return file_path
    except Exception as e:
        print(f"[API ERROR] {video_id}: {type(e).__name__}", flush=True)
    finally:
        if os.path.exists(part):
            os.remove(part)
    return None


async def _fetch_audio(video_id: str):
    """yt-dlp first; if it fails or takes over 5s, race it against the API."""
    started = time.monotonic()
    pending = {asyncio.ensure_future(_via_ytdlp(video_id))}
    done, pending = await asyncio.wait(pending, timeout=5)
    path = next((t.result() for t in done if t.result()), None)
    if not path:
        pending.add(asyncio.ensure_future(_via_api(video_id)))
        while pending and not path:
            done, pending = await asyncio.wait(pending, return_when=asyncio.FIRST_COMPLETED)
            path = next((t.result() for t in done if t.result()), None)
    for task in pending:
        task.cancel()
    print(f"[TIMING] {video_id} download {time.monotonic() - started:.1f}s ok={bool(path)}", flush=True)
    return path


async def download_song(link: str) -> str:
    """Cached file, else one shared download per video."""
    video_id = extract_video_id(link)
    if not video_id:
        return None
    cached = _cached_audio(video_id)
    if cached:
        return cached
    task = _downloads.get(video_id)
    if task is None:
        task = _downloads[video_id] = asyncio.ensure_future(_fetch_audio(video_id))
        task.add_done_callback(lambda _: _downloads.pop(video_id, None))
    return await asyncio.shield(task)


async def download_video(link: str) -> str:
    """Downloads video track into local MP4 file."""
    video_id = link.split("v=")[-1].split("&")[0] if "v=" in link else link
    if not video_id or len(video_id) < 3:
        return None

    os.makedirs(DOWNLOAD_DIR, exist_ok=True)
    file_path = os.path.join(DOWNLOAD_DIR, f"{video_id}.mp4")
    if os.path.exists(file_path) and os.path.getsize(file_path) > 1000:
        return file_path

    if API_URL:
        params = {"url": video_id, "type": "video", "api_key": API_KEY}
        headers = {"X-API-KEY": API_KEY, "User-Agent": "Mozilla/5.0"}
        try:
            async with aiohttp.ClientSession() as session:
                async with session.get(
                    f"{API_URL}/download",
                    params=params,
                    headers=headers,
                    timeout=aiohttp.ClientTimeout(total=180)
                ) as resp:
                    if resp.status == 200:
                        with open(file_path, "wb") as f:
                            async for chunk in resp.content.iter_chunked(262144):
                                f.write(chunk)
                        if os.path.exists(file_path) and os.path.getsize(file_path) > 1000:
                            return file_path
        except Exception as e:
            print(f"[API ERROR] Video download failed: {e}")

    try:
        ydl_opts = {
            "format": "best[ext=mp4]/best",
            "outtmpl": file_path,
            "quiet": True,
            "no_warnings": True,
            "extractor_args": {"youtube": {"player_client": ["android", "ios"]}},
        }
        loop = asyncio.get_event_loop()
        await loop.run_in_executor(None, lambda: yt_dlp.YoutubeDL(ydl_opts).download([f"https://www.youtube.com/watch?v={video_id}"]))
        if os.path.exists(file_path) and os.path.getsize(file_path) > 1000:
            return file_path
    except Exception as e:
        print(f"[FALLBACK ERROR] Video download failed: {e}")

    return None


class YouTubeAPI:
    def __init__(self):
        self.base = "https://www.youtube.com/watch?v="
        self.regex = r"(?:https?:\/\/)?(?:www\.)?(?:youtu\.be\/|youtube\.com\/(?:embed\/|v\/|watch\?v=|watch\?.+&v=))((\w|-){11})(?:\S+)?"
        self.status = "https://www.youtube.com/oembed?url="
        self.listbase = "https://youtube.com/playlist?list="
        self.reg = re.compile(r"\x1B(?:[@-Z\\-_]|\[[0-?]*[ -/]*[@-~])")

    async def exists(self, link: str, videoid: Union[bool, str] = None):
        if videoid:
            link = self.base + link
        if re.search(self.regex, link):
            return True
        return False

    async def url(self, message_1: Message) -> Union[str, None]:
        messages = [message_1]
        if message_1.reply_to_message:
            messages.append(message_1.reply_to_message)
        text = ""
        offset = None
        length = None
        for message in messages:
            if offset:
                break
            if message.entities:
                for entity in message.entities:
                    if entity.type == MessageEntityType.URL:
                        text = message.text or message.caption
                        offset, length = entity.offset, entity.length
                        break
            elif message.caption_entities:
                for entity in message.caption_entities:
                    if entity.type == MessageEntityType.TEXT_LINK:
                        return entity.url
        if offset in (None,):
            return None
        return text[offset : offset + length]

    async def details(self, link: str, videoid: Union[bool, str] = None):
        if videoid:
            link = self.base + link
        item = await resolve(link)
        return item["title"], item["duration_min"], item["duration"], item["thumb"], item["id"]

    async def title(self, link: str, videoid: Union[bool, str] = None):
        title, _, _, _, _ = await self.details(link, videoid)
        return title

    async def duration(self, link: str, videoid: Union[bool, str] = None):
        _, duration_min, _, _, _ = await self.details(link, videoid)
        return duration_min

    async def thumbnail(self, link: str, videoid: Union[bool, str] = None):
        _, _, _, thumb, _ = await self.details(link, videoid)
        return thumb

    async def video(self, link: str, videoid: Union[bool, str] = None):
        if videoid:
            link = self.base + link
        if "&" in link:
            link = link.split("&")[0]
        try:
            downloaded_file = await download_video(link)
            if downloaded_file:
                return 1, downloaded_file
            return 0, "Video download failed"
        except Exception as e:
            return 0, f"Video download error: {e}"

    async def playlist(self, link, limit, user_id, videoid: Union[bool, str] = None):
        if videoid:
            link = self.listbase + link
        if "&" in link:
            link = link.split("&")[0]
        if not Playlist:
            return []
        try:
            plist = await Playlist.get(link)
        except Exception:
            return []
        videos = plist.get("videos") or []
        ids = []
        for data in videos[:limit]:
            if not data:
                continue
            vid = data.get("id")
            if not vid:
                continue
            ids.append(vid)
        return ids

    async def track(self, link: str, videoid: Union[bool, str] = None):
        if videoid:
            link = self.base + link
        item = await resolve(link)
        track_details = {
            "title": item["title"],
            "link": self.base + item["id"],
            "vidid": item["id"],
            "duration_min": item["duration_min"],
            "thumb": item["thumb"],
        }
        return track_details, item["id"]

    async def formats(self, link: str, videoid: Union[bool, str] = None):
        if videoid:
            link = self.base + link
        if "&" in link:
            link = link.split("&")[0]
        ytdl_opts = {"quiet": True}
        ydl = yt_dlp.YoutubeDL(ytdl_opts)
        loop = asyncio.get_event_loop()
        try:
            info = await loop.run_in_executor(None, lambda: ydl.extract_info(link, download=False))
        except Exception:
            return [], link
        formats_available = []
        for format in info.get("formats", []):
            if "dash" in str(format.get("format")).lower():
                continue
            try:
                format.get("format")
                format.get("filesize")
                format.get("format_id")
                format.get("ext")
                format["format_note"]
            except KeyError:
                continue
            formats_available.append(
                {
                    "format": format["format"],
                    "filesize": format.get("filesize", 0),
                    "format_id": format["format_id"],
                    "ext": format["ext"],
                    "format_note": format["format_note"],
                    "yturl": link,
                }
            )
        return formats_available, link

    async def slider(self, link: str, query_type: int, videoid: Union[bool, str] = None):
        if videoid:
            link = self.base + link
        results = await asyncio.get_event_loop().run_in_executor(None, search, link)
        if not results:
            return "", "0:00", "", ""
        item = results[query_type % len(results)]
        return item["title"], item["duration_min"], item["thumb"], item["id"]

    async def download(
        self,
        link: str,
        mystic,
        video: Union[bool, str] = None,
        videoid: Union[bool, str] = None,
        songaudio: Union[bool, str] = None,
        songvideo: Union[bool, str] = None,
        format_id: Union[bool, str] = None,
        title: Union[bool, str] = None,
    ) -> str:
        if videoid:
            link = self.base + link
        try:
            if video:
                downloaded_file = await download_video(link)
            else:
                downloaded_file = await download_song(link)
            if downloaded_file and os.path.exists(downloaded_file) and os.path.getsize(downloaded_file) > 1000:
                return downloaded_file, True
            raise Exception("Download failed or audio file not created")
        except Exception as e:
            print(f"[DOWNLOAD ERROR] {e}")
            raise e


YouTube = YouTubeAPI()
