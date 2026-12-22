"""Đọc giọng Edge cho hai đoạn mẫu người que, in mp3 + mốc chữ ra log (máy phát triển không vào được máy chủ Edge)."""
import asyncio
import base64
import json

import edge_tts

NAM = "vi-VN-NamMinhNeural"
LINES = {
    "b1_1": ("Bốn giờ năm lăm, chiều thứ Sáu. Tôi đã đeo ba lô sẵn.", "+12%", "+0Hz"),
    "b1_2": ("Thì sếp bước tới, đặt lên bàn một chồng hồ sơ.", "+12%", "+0Hz"),
    "b1_3": ("Em xem giúp anh, năm phút là xong!", "+8%", "-22Hz"),
    "b1_4": ("Năm phút của sếp, là bốn tiếng của tôi.", "+8%", "+0Hz"),
    "b1_5": ("Chín giờ tối, tôi gửi xong. Sếp nhắn lại đúng một câu:", "+12%", "+0Hz"),
    "b1_6": ("Thứ Hai anh mới xem nhé.", "+4%", "-22Hz"),
    "b4_1": ("Đúng nửa đêm, điện thoại tôi đổ chuông.", "+2%", "-8Hz"),
    "b4_2": ("Số gọi đến, là số của chính tôi.", "+0%", "-8Hz"),
    "b4_3": ("Đầu dây bên kia là giọng tôi, đang thở gấp:", "+6%", "-8Hz"),
    "b4_4": ("Đừng mở cửa! Mười giây nữa, nó sẽ gõ.", "+14%", "+6Hz"),
    "b4_5": ("Tôi nhìn ra cửa. Ba. Hai. Một.", "-4%", "-8Hz"),
    "b4_6": ("Rồi từ ngoài cửa, tôi nghe thấy giọng của chính mình:", "+4%", "-8Hz"),
    "b4_7": ("Mở cửa cho tôi với.", "-18%", "-14Hz"),
}


async def one(key, text, rate, pitch):
    for k in range(6):
        try:
            mp3, words = b"", []
            async for ch in edge_tts.Communicate(text, NAM, rate=rate, pitch=pitch, boundary="WordBoundary").stream():
                if ch["type"] == "audio":
                    mp3 += ch["data"]
                elif ch["type"] == "WordBoundary":
                    words.append([ch["text"], ch["offset"] / 1e7, ch["duration"] / 1e7])
            if mp3:
                return key, mp3, words
        except Exception as e:
            print("thử lại", key, type(e).__name__)
        await asyncio.sleep(2 + 3 * k)
    raise SystemExit(f"Không đọc được {key}")


async def main():
    for key, mp3, words in await asyncio.gather(*(one(k, *v) for k, v in LINES.items())):
        b = base64.b64encode(mp3).decode()
        for i in range(0, len(b), 4000):
            print(f"VOICE {key} {i // 4000:03d} {b[i:i + 4000]}")
        print("WORDS", key, json.dumps(words, ensure_ascii=False))

asyncio.run(main())
