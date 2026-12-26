import asyncio
import os
import re
import aiofiles
import aiohttp
from PIL import Image, ImageDraw, ImageFilter, ImageFont, ImageOps
from py_yt import VideosSearch

try:
    from config import YOUTUBE_IMG_URL
except Exception:
    YOUTUBE_IMG_URL = "https://i.ibb.co/NnfW2VRQ/file-3734.jpg"

try:
    from Ayush import app
except Exception:
    app = None

THUMB_COUNTER = 0


# ================= HELPERS =================
def changeImageSize(maxWidth, maxHeight, image):
    widthRatio = maxWidth / image.size[0]
    heightRatio = maxHeight / image.size[1]
    newRatio = widthRatio if widthRatio < heightRatio else heightRatio
    newWidth = int(round(image.size[0] * newRatio))
    newHeight = int(round(image.size[1] * newRatio))
    newImage = image.resize((newWidth, newHeight))
    return newImage


def add_corners(im, rad=100):
    circle = Image.new("L", (rad * 2, rad * 2), 0)
    draw = ImageDraw.Draw(circle)
    draw.ellipse((0, 0, rad * 2, rad * 2), fill=255)
    alpha = Image.new("L", im.size, 255)
    w, h = im.size
    alpha.paste(circle.crop((0, 0, rad, rad)), (0, 0))
    alpha.paste(circle.crop((0, rad, rad, rad * 2)), (0, h - rad))
    alpha.paste(circle.crop((rad, 0, rad * 2, rad)), (w - rad, 0))
    alpha.paste(circle.crop((rad, rad, rad * 2, rad * 2)), (w - rad, h - rad))
    im.putalpha(alpha)
    return im


def clean_title(title: str, max_chars: int = 90) -> str:
    title = re.sub(r"\(.*?\)|\[.*?\]", "", title)
    title = re.sub(r"[\"\'|#@*:]", "", title)
    title = re.sub(r"\s+", " ", title).strip()
    return title[:max_chars].strip()


async def _get_user_dp(user_id):
    if not user_id or not app:
        return None
    try:
        photos = [p async for p in app.get_chat_photos(user_id, limit=1)]
        if photos:
            local_path = await app.download_media(photos[0].file_id, file_name=f"cache/user_{user_id}.jpg")
            if local_path and os.path.exists(local_path):
                img = Image.open(local_path).convert("RGBA")
                return img
    except Exception:
        pass

    # Fallback to bot profile avatar
    try:
        me = await app.get_me()
        if me and me.photo:
            file_id = me.photo.big_file_id
            local_path = await app.download_media(file_id, file_name="cache/bot_pfp.jpg")
            if local_path and os.path.exists(local_path):
                img = Image.open(local_path).convert("RGBA")
                return img
    except Exception:
        pass
    return None


# ================= NEON COLORS =================


# ================= STYLE 1: NEON CARD =================
ACCENTS = [(255, 77, 141), (124, 92, 255), (0, 209, 178)]
W, H = 1280, 720


def _font(name: str, size: int):
    try:
        return ImageFont.truetype(f"Ayush/assets/{name}", size)
    except OSError:
        return ImageFont.load_default()


def _rounded(size, radius):
    mask = Image.new("L", size, 0)
    ImageDraw.Draw(mask).rounded_rectangle((0, 0, size[0] - 1, size[1] - 1), radius, fill=255)
    return mask


def _wrap(draw, text, font, width, lines=3):
    words, out, line = text.split(), [], ""
    for word in words:
        trial = f"{line} {word}".strip()
        if draw.textlength(trial, font=font) <= width or not line:
            line = trial
        else:
            out.append(line)
            line = word
    out.append(line)
    if len(out) > lines:
        out = out[:lines]
        out[-1] += "…"
    for i, text_line in enumerate(out):
        while draw.textlength(out[i], font=font) > width and len(out[i]) > 2:
            out[i] = out[i][:-2] + "…"
    return out


def render_card(art, title, duration, views, accent, user_img=None):
    """1280x720 now-playing card."""
    art = art.convert("RGB")
    # Blur a small copy: much cheaper than blurring at full size
    bg = ImageOps.fit(art, (W // 8, H // 8)).filter(ImageFilter.GaussianBlur(5)).resize((W, H))
    bg = Image.blend(bg, Image.new("RGB", (W, H), (12, 10, 24)), 0.62).convert("RGBA")

    glow = Image.new("RGBA", (W // 4, H // 4))
    gdraw = ImageDraw.Draw(glow)
    gdraw.ellipse((-60, -60, 110, 100), fill=accent + (120,))
    gdraw.ellipse((230, 110, 390, 260), fill=accent + (70,))
    bg.alpha_composite(glow.filter(ImageFilter.GaussianBlur(28)).resize((W, H)))

    panel = Image.new("RGBA", (W, H))
    ImageDraw.Draw(panel).rounded_rectangle((44, 72, 1236, 648), 40, fill=(255, 255, 255, 20), outline=(255, 255, 255, 45), width=2)
    bg.alpha_composite(panel)

    size = (440, 440)
    shadow = Image.new("RGBA", (W, H))
    ImageDraw.Draw(shadow).rounded_rectangle((92, 158, 532, 598), 34, fill=(0, 0, 0, 170))
    bg.alpha_composite(shadow.filter(ImageFilter.GaussianBlur(24)))
    cover = ImageOps.fit(art, size, Image.LANCZOS)
    bg.paste(cover, (92, 140), _rounded(size, 34))

    draw = ImageDraw.Draw(bg)
    x, right = 590, 1180
    small, info = _font("font.ttf", 26), _font("font2.ttf", 28)
    pill = draw.textlength("NOW PLAYING", font=small) + 48
    draw.rounded_rectangle((x, 140, x + pill, 188), 24, fill=accent)
    draw.text((x + 24, 164), "NOW PLAYING", font=small, fill="white", anchor="lm")

    title_font = _font("font.ttf", 52)
    y = 222
    for line in _wrap(draw, title, title_font, right - x):
        draw.text((x, y), line, font=title_font, fill="white")
        y += 66
    draw.text((x, y + 14), f"{views}  •  {duration}", font=info, fill=(200, 196, 220))

    # Progress bar
    draw.rounded_rectangle((x, 470, right, 480), 5, fill=(255, 255, 255, 60))
    knob = x + 13
    draw.rounded_rectangle((x, 470, knob, 480), 5, fill=accent)
    draw.ellipse((knob - 13, 462, knob + 13, 488), fill="white")
    draw.text((x, 500), "00:00", font=info, fill=(200, 196, 220))
    draw.text((right, 500), str(duration), font=info, fill=(200, 196, 220), anchor="ra")

    # Controls: previous, pause, next
    cx, cy = (x + right) // 2, 582
    draw.ellipse((cx - 38, cy - 38, cx + 38, cy + 38), fill="white")
    for dx in (-13, 5):
        draw.rounded_rectangle((cx + dx, cy - 17, cx + dx + 8, cy + 17), 3, fill=(20, 16, 34))
    for direction in (-1, 1):
        base = cx + direction * 110
        for offset in (0, 22):
            a = base + direction * offset
            draw.polygon([(a, cy - 15), (a, cy + 15), (a + direction * 22, cy)], fill="white")

    if user_img:
        avatar = ImageOps.fit(user_img.convert("RGB"), (76, 76))
        draw.ellipse((454, 100, 542, 188), fill=accent)
        bg.paste(avatar, (460, 106), _rounded((76, 76), 38))

    draw.text((W - 44, 690), "AYUSH MUSIC", font=small, fill=(255, 255, 255, 190), anchor="rs")
    return bg.convert("RGB")


async def get_thumb(videoid, user_id=None, custom_thumb=None, title=None, duration=None):
    global THUMB_COUNTER
    os.makedirs('cache', exist_ok=True)
    out_file = f"cache/{videoid}_{user_id}.png" if user_id else f"cache/{videoid}.png"
    if os.path.isfile(out_file) and os.path.getsize(out_file) > 1000:
        return out_file

    temp_file = f"cache/temp_{videoid}.jpg"

    thumb_urls = []
    if custom_thumb and str(custom_thumb).startswith("http"):
        thumb_urls.append(custom_thumb)

    thumb_urls.extend([
        f"https://img.youtube.com/vi/{videoid}/maxresdefault.jpg",
        f"https://img.youtube.com/vi/{videoid}/hqdefault.jpg",
        f"https://i.ytimg.com/vi/{videoid}/hqdefault.jpg",
    ])

    downloaded = False
    async with aiohttp.ClientSession() as s:
        for t_url in thumb_urls:
            try:
                async with s.get(t_url, headers={"User-Agent": "Mozilla/5.0"}, timeout=aiohttp.ClientTimeout(total=8)) as r:
                    if r.status == 200:
                        data = await r.read()
                        if len(data) > 1500:
                            async with aiofiles.open(temp_file, "wb") as f:
                                await f.write(data)
                            downloaded = True
                            break
            except Exception:
                continue

    if not downloaded:
        return YOUTUBE_IMG_URL

    try:
        yt = Image.open(temp_file).convert("RGBA")
    except Exception as e:
        print("Failed to open temp thumbnail:", e)
        return temp_file

    # Metadata
    clean_meta_title = clean_title(title) if title else ""
    meta_dur = duration if duration else ""
    views = "HD"

    try:
        url = f"https://www.youtube.com/watch?v={videoid}"
        results = VideosSearch(url, limit=1)
        res = await results.next()
        if res and res.get("result"):
            data = res["result"][0]
            clean_meta_title = clean_meta_title or clean_title(data.get("title", ""))
            meta_dur = meta_dur or data.get("duration", "03:45")
            views = data.get("viewCount", {}).get("short", "1.2M")
    except Exception:
        pass

    title = clean_meta_title or "Playing Music"
    duration = meta_dur or "03:45"

    user_img = await _get_user_dp(user_id)

    try:
        THUMB_COUNTER += 1
        accent = ACCENTS[THUMB_COUNTER % len(ACCENTS)]
        bg = await asyncio.get_event_loop().run_in_executor(None, render_card, yt, title, duration, views, accent, user_img)

        bg.save(out_file)
        if os.path.exists(temp_file):
            try:
                os.remove(temp_file)
            except Exception:
                pass
        return out_file
    except Exception as e:
        print("Thumbnail generation style error:", e)
        return temp_file
