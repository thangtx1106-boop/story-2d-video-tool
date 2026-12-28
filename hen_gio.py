"""Giờ đăng chọn sẵn ngay lúc tạo video: {"when": "2026-12-29T19:00", "to": ["yt", "tk", "fb"]}, giờ Việt Nam.

Đi cùng nháp rồi cùng video trong hàng chờ (khoá "plan"), làm xong video thì bot tự hẹn. Video xong trễ hơn giờ này thì không
đăng, chỉ nhắn để chủ máy chọn giờ mới."""
import time
from datetime import datetime

import facebook_post
import tiktok_post
import youtube_post

PLACES = {"yt": "YouTube", "tk": "TikTok", "fb": "Facebook"}
SOON = {"yt": youtube_post.SOON, "tk": tiktok_post.SOON, "fb": facebook_post.SOON}
AHEAD = 30 * 60  # lúc chọn, giờ đăng phải cách ít nhất chừng này để còn kịp làm video


def at(plan: dict) -> int:
    return int(datetime.strptime(plan["when"], "%Y-%m-%dT%H:%M").replace(tzinfo=youtube_post.VN).timestamp())


def text(plan: dict) -> str:
    return f"{youtube_post.when(at(plan))} lên {', '.join(PLACES[k] for k in plan['to'])}"


def late(plan: dict) -> bool:
    """Giờ này không còn kịp ở ít nhất một nơi."""
    return at(plan) < time.time() + max(SOON[k] for k in plan["to"])


def clean(x, places) -> dict | None:
    """Giờ đăng gửi từ app. places: những nơi dùng được cho video này. Sai thì báo ValueError kèm câu cho người dùng."""
    if not x:
        return None
    if not isinstance(x, dict):
        raise ValueError("Giờ đăng không đúng.")
    to = [k for k in PLACES if k in (x.get("to") if isinstance(x.get("to"), list) else []) and k in places]
    if not to:
        raise ValueError("Bạn chọn ít nhất một nơi để đăng nhé.")
    plan = {"when": str(x.get("when") or "")[:16], "to": to}
    try:
        t = at(plan)
    except ValueError:
        raise ValueError("Bạn chọn ngày và giờ đăng trước nhé.") from None
    if t < time.time() + AHEAD:
        raise ValueError(f"Giờ đăng phải cách lúc này ít nhất {AHEAD // 60} phút để còn kịp làm video.")
    if "fb" in to and t > time.time() + facebook_post.MAX_AHEAD:
        raise ValueError(f"Facebook chỉ cho hẹn trước khoảng {facebook_post.MAX_AHEAD // 86400} ngày. Bạn chọn ngày gần hơn hoặc bỏ chọn Facebook.")
    if t > time.time() + 365 * 86400:
        raise ValueError("Giờ đăng xa quá, bạn chọn trong vòng một năm nhé.")
    return plan
