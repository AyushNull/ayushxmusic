import math

from pyrogram.types import InlineKeyboardButton

from Ayush.utils.formatters import time_to_seconds


def _controls(chat_id):
    return [
        InlineKeyboardButton(text=icon, callback_data=f"ADMIN {action}|{chat_id}")
        for icon, action in (("▶️", "Resume"), ("⏸", "Pause"), ("🔁", "Replay"), ("⏭", "Skip"), ("⏹", "Stop"))
    ]


def _footer(chat_id):
    return [
        InlineKeyboardButton(text="✨ ᴀᴜᴛᴏ-ᴘʟᴀʏ", callback_data=f"AUTOPLAY_STATUS|{chat_id}"),
        InlineKeyboardButton(text="✖️ ᴄʟᴏsᴇ", callback_data="close"),
    ]


def _short(query: str, max_bytes: int = 28) -> str:
    """Callback data is limited to 64 bytes and "|" is its separator."""
    query = " ".join(query.replace("|", " ").split())
    return query.encode()[:max_bytes].decode("utf-8", "ignore")


def track_markup(_, videoid, user_id, channel, fplay):
    buttons = [
        [
            InlineKeyboardButton(
                text="🎵 ᴀᴜᴅɪᴏ",
                callback_data=f"MusicStream {videoid}|{user_id}|a|{channel}|{fplay}",
            ),
            InlineKeyboardButton(
                text="🎬 ᴠɪᴅᴇᴏ",
                callback_data=f"MusicStream {videoid}|{user_id}|v|{channel}|{fplay}",
            ),
        ],
        [
            InlineKeyboardButton(
                text="✖️ ᴄʟᴏsᴇ",
                callback_data=f"forceclose {videoid}|{user_id}",
            )
        ],
    ]
    return buttons


def stream_markup_timer(_, chat_id, played, dur):
    played_sec = time_to_seconds(played)
    duration_sec = time_to_seconds(dur)
    percentage = (played_sec / duration_sec) * 100 if duration_sec > 0 else 0
    umm = math.floor(percentage)
    pos = min(max(umm, 0), 100) * 9 // 100
    bar = "━" * pos + "●" + "─" * (9 - pos)
    return [
        [InlineKeyboardButton(text=f"{played} {bar} {dur}", callback_data="GetTimer")],
        _controls(chat_id),
        _footer(chat_id),
    ]


def stream_markup(_, chat_id):
    return [_controls(chat_id), _footer(chat_id)]


def playlist_markup(_, videoid, user_id, ptype, channel, fplay):
    buttons = [
        [
            InlineKeyboardButton(
                text="🎵 ᴀᴜᴅɪᴏ",
                callback_data=f"AayuPlaylists {videoid}|{user_id}|{ptype}|a|{channel}|{fplay}",
            ),
            InlineKeyboardButton(
                text="🎬 ᴠɪᴅᴇᴏ",
                callback_data=f"AayuPlaylists {videoid}|{user_id}|{ptype}|v|{channel}|{fplay}",
            ),
        ],
        [
            InlineKeyboardButton(
                text="✖️ ᴄʟᴏsᴇ",
                callback_data=f"forceclose {videoid}|{user_id}",
            ),
        ],
    ]
    return buttons


def livestream_markup(_, videoid, user_id, mode, channel, fplay):
    buttons = [
        [
            InlineKeyboardButton(
                text="🔴 sᴛᴀʀᴛ ʟɪᴠᴇ",
                callback_data=f"LiveStream {videoid}|{user_id}|{mode}|{channel}|{fplay}",
            ),
            InlineKeyboardButton(
                text="✖️ ᴄʟᴏsᴇ",
                callback_data=f"forceclose {videoid}|{user_id}",
            ),
        ],
    ]
    return buttons


def slider_markup(_, videoid, user_id, query, query_type, channel, fplay):
    query = _short(query)
    buttons = [
        [
            InlineKeyboardButton(
                text="🎵 ᴀᴜᴅɪᴏ",
                callback_data=f"MusicStream {videoid}|{user_id}|a|{channel}|{fplay}",
            ),
            InlineKeyboardButton(
                text="🎬 ᴠɪᴅᴇᴏ",
                callback_data=f"MusicStream {videoid}|{user_id}|v|{channel}|{fplay}",
            ),
        ],
        [
            InlineKeyboardButton(
                text="◀️",
                callback_data=f"slider B|{query_type}|{query}|{user_id}|{channel}|{fplay}",
            ),
            InlineKeyboardButton(
                text="✖️ ᴄʟᴏsᴇ",
                callback_data=f"forceclose {query}|{user_id}",
            ),
            InlineKeyboardButton(
                text="▶️",
                callback_data=f"slider F|{query_type}|{query}|{user_id}|{channel}|{fplay}",
            ),
        ],
    ]
    return buttons
