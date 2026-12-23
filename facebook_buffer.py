"""Đăng video lên Trang Facebook qua Buffer: không cần tự tạo ứng dụng Meta, dùng chung khoá Buffer với TikTok.

Cách tải lên, hẹn giờ, bỏ hẹn và hỏi kết quả y như TikTok (tiktok_post.py), chỉ khác phần riêng của Facebook.
"""
from facebook_post import REEL_MAX
from tiktok_post import TikTok, TikTokError, seconds


class FacebookBuffer(TikTok):
    SERVICE, NAME, BUTTON, LONGEST = "facebook", "Facebook", "fb", 4 * 3600
    FILES = "facebook_buffer"  # facebook.json là của cách nối thẳng với Meta

    def connect(self, key: str = "") -> str:
        """Tìm các Trang đã nối trong Buffer. key rỗng: dùng khoá đã lưu cho TikTok."""
        key = key.strip() or self.b.tiktok.conf.get("key", "") or self.conf.get("key", "")
        if not key:
            raise TikTokError("Bạn dán khoá API của Buffer trước nhé.")
        found = [(org, c) for org, c in self.find(key) if c.get("type") != "group"]  # Nhóm thì Buffer không tự đăng được
        good = [(org, c) for org, c in found if not c.get("isDisconnected")]
        if not good:
            raise TikTokError("Buffer báo Trang đã mất kết nối. Bạn vào trang kênh của Buffer nối lại nhé." if found else
                              "Trong Buffer chưa có Trang Facebook. Bạn làm bước 1 rồi bấm lại nhé.")
        with self.cv:
            pages = [{"id": c["id"], "name": c.get("name") or "Trang Facebook", "org": org} for org, c in good]
            page = next((p for p in pages if p["id"] == self.conf.get("channel")), pages[0])
            self.conf.update(key=key, pages=pages)
            self.choose(page["id"])
        return page["name"]

    def choose(self, pid: str):
        with self.cv:
            page = next((p for p in self.conf.get("pages", []) if p["id"] == pid), None)
            if not page:
                raise TikTokError("Không có Trang này.")
            self.conf.update(channel=page["id"], name=page["name"], org=page["org"])
            self.save()

    def extra(self, vid: str, p: dict, asset: str) -> dict:
        reel = 3 <= seconds(self.videos / f"{vid}.mp4") <= REEL_MAX
        return {"assets": [{"video": {"id": asset, "metadata": {"title": p["title"][:200]}}}],
                "metadata": {"facebook": {"type": "reel" if reel else "post"}}}
