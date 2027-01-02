"""
Story 2D Video Tool - chạy trên Modal (serverless).

Tạo video hoạt hình kể chuyện 2D dạng dọc 1080x1920 cho TikTok / YouTube Shorts:
  LLM (chuẩn OpenAI SDK) -> kịch bản 5-7 cảnh JSON
  edge-tts               -> giọng đọc .mp3 cho từng cảnh
  Pillow                 -> dựng frame (ảnh PNG trong Volume /assets hoặc tự vẽ)
  FFmpeg                 -> ghép cảnh thành .mp4 30fps rồi nối lại
  Telegram Bot           -> gửi video thành phẩm (hoặc báo lỗi)

Triển khai:  modal deploy app.py
"""

import json
import math
import os
import random
import re
import subprocess
import tempfile
import threading
import time
import traceback
from pathlib import Path

import modal

try:  # máy chỉ deploy (không dựng video) có thể không cài
    import cv2
    import numpy as np

    cv2.setNumThreads(1)  # nhiều câu đã được dựng song song
except ImportError:
    cv2 = np = None
puppet = None
if cv2 is not None:
    try:
        import logo    # logo của chủ kênh
        import puppet  # khớp xương cho nhân vật ảnh AI
    except ImportError:
        pass

APP_NAME = "story-2d-video-tool"
ASSETS_DIR = "/assets"

image = (
    modal.Image.debian_slim(python_version="3.12")
    .apt_install("ffmpeg", "fonts-dejavu-core", "fonts-liberation")
    .pip_install("fastapi[standard]", "openai", "edge-tts", "pillow", "requests", "numpy", "opencv-python-headless")
    .run_commands("mkdir -p /usr/share/fonts/truetype/bvp && python -c \"import urllib.request; urllib.request.urlretrieve("
                  "'https://raw.githubusercontent.com/google/fonts/main/ofl/bevietnampro/BeVietnamPro-ExtraBold.ttf', "
                  "'/usr/share/fonts/truetype/bvp/BeVietnamPro-ExtraBold.ttf')\" || true")
    .add_local_python_source("puppet", "logo", copy=True)
    .add_local_file(Path(__file__).with_name("logo-kenh.png"), "/root/logo-kenh.png", copy=True)
)

assets_volume = modal.Volume.from_name("story-2d-assets", create_if_missing=True)
keys_store = modal.Dict.from_name("story-2d-keys", create_if_missing=True)  # key đã lưu trên máy chủ (không gửi lại trình duyệt)
SAVED_FIELDS = {"api_key": True, "base_url": False, "model": False, "telegram_bot_token": True, "telegram_chat_id": False,
                "topapi_key": True}
KEY_DEFAULTS = {"base_url": "https://api.deepseek.com", "model": "deepseek-flash"}


def merge_saved_keys(d: dict) -> dict:
    """Ô nào để trống thì lấy key đã lưu; ô nào có giá trị mới thì lưu lại để lần sau khỏi nhập."""
    try:
        saved = dict(keys_store.get("main", {}) or {})
    except Exception:
        saved = {}
    changed = False
    for f in SAVED_FIELDS:
        v = (d.get(f) or "").strip()
        if v:
            if saved.get(f) != v:
                saved[f], changed = v, True
        else:
            v = saved.get(f) or KEY_DEFAULTS.get(f, "")
        d[f] = v
    if changed:
        try:
            keys_store["main"] = saved
        except Exception:
            pass
    return d

app = modal.App(APP_NAME, image=image)

with image.imports():
    import requests
    from PIL import Image, ImageDraw, ImageFilter, ImageFont

# ---------------------------------------------------------------------------
# Cấu hình chung
# ---------------------------------------------------------------------------

W, H = 1080, 1920
FPS = 30
TAIL_PAD = 0.6  # giây nghỉ sau mỗi câu (một phần dùng cho hiệu ứng chuyển cảnh)

SETTINGS = {
    "xuong_may": "Xưởng may",
    "mam_com": "Mâm cơm gia đình",
    "van_phong": "Văn phòng",
    "truong_hoc": "Trường học",
    "benh_vien": "Bệnh viện",
    "que": "Làng quê",
    "biet_thu": "Nhà giàu, biệt thự",
    "co_trang": "Cổ trang",
    "kinh_di": "Kinh dị",
}
# Thể loại đặc biệt: địa điểm mặc định + thể loại (cổ trang mặc áo dài cổ, kinh dị cảnh tối)
SETTING_DEFAULT_LOC = {"co_trang": "lang_co", "kinh_di": "nha_hoang"}
GENRES = {"hien_dai", "co_trang", "kinh_di"}
VOICES = {"vi-VN-NamMinhNeural", "vi-VN-HoaiMyNeural"}
EMOTIONS = ("normal", "angry", "shock", "sad")
EMOTION_LABEL = {"normal": "", "angry": "TỨC GIẬN", "shock": "SỐC", "sad": "BUỒN"}

FONT_BOLD = [
    "/usr/share/fonts/truetype/bvp/BeVietnamPro-ExtraBold.ttf",
    str(Path(__file__).with_name("fonts") / "BeVietnamPro-ExtraBold.ttf"),
    "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf",
    "/usr/share/fonts/truetype/liberation/LiberationSans-Bold.ttf",
]
FONT_REGULAR = [
    "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf",
    "/usr/share/fonts/truetype/liberation/LiberationSans-Regular.ttf",
    "C:/Windows/Fonts/arial.ttf",
]


def load_font(size: int, bold: bool = True):
    for path in FONT_BOLD if bold else FONT_REGULAR:
        if os.path.exists(path):
            return ImageFont.truetype(path, size)
    return ImageFont.load_default(size=size)


# ---------------------------------------------------------------------------
# 1) Sinh kịch bản bằng LLM (chuẩn OpenAI SDK)
# ---------------------------------------------------------------------------

SYSTEM_PROMPT = """Bạn là biên kịch video ngắn TikTok/YouTube Shorts tiếng Việt, chuyên kể chuyện đời thường kịch tính, giọng kể cuốn hút như người kể chuyện chuyên nghiệp.
Chỉ trả về MỘT object JSON hợp lệ, không thêm chữ nào khác, theo đúng cấu trúc:
{
  "title": "tiêu đề ngắn gọn, gây tò mò",
  "genre": "hien_dai | co_trang | kinh_di (thể loại câu chuyện)",
  "characters": [
    {"name": "tên nhân vật chính, ví dụ Lan", "gender": "male | female", "age": 22, "look": "IN ENGLISH: hair, clothes and colors, e.g. short black hair, blue shirt, dark jeans, green backpack"},
    {"name": "nhân vật phụ, ví dụ Tổ trưởng", "gender": "male | female", "age": 45, "look": "IN ENGLISH: hair, clothes and colors"}
  ],
  "character_desc": "IN ENGLISH: fixed visual description of the main character for an image generator (gender, age, hair, glasses, clothes, colors), 1 sentence",
  "setting_desc": "IN ENGLISH: short visual description of the main location",
  "scenes": [
    {
      "overlay_text": "chữ nổi bật bật lên màn hình, 1-4 từ, viết HOA, ví dụ: LƯƠNG 40TR, BỊ ĐUỔI VIỆC, 3 THÁNG SAU",
      "time_label": "nhãn thời gian/địa điểm ngắn nếu cần, ví dụ giờ: 08:58 SÁNG, 23:15 ĐÊM (hiện như đồng hồ), hoặc nơi/lúc: TẦNG 14, HAI THÁNG SAU (để chuỗi rỗng nếu không cần)",
      "emotion": "normal | angry | shock | sad",
      "speaker": "narrator (người dẫn chuyện) hoặc đúng tên một nhân vật nếu đây là câu thoại của nhân vật đó",
      "cast": ["tên các nhân vật xuất hiện trong cảnh, tối đa 3"],
      "location": "một trong: xuong_may | mam_com (trong nhà, bữa cơm) | van_phong | phong_tro | ngoai_duong | truong_hoc | benh_vien | que (nhà ở quê) | nha_hang | quan_cafe | biet_thu | cho | cung_dien | lang_co | rung | nha_hoang (nơi diễn ra cảnh này, đổi nơi khi câu chuyện chuyển cảnh)",
      "poses": {"tên nhân vật trong cast": "stand | sit | lie | walk | write | eat | phone (đứng / ngồi / nằm / đi bộ / ngồi bàn ghi chép / ngồi ăn cơm / nghe điện thoại)"},
      "voice_text": "lời kể đọc thành tiếng cho cảnh này",
      "events": [{"at": "cụm từ trong voice_text", "type": "knock | ring | message | doorbell | slap | bang | slam | shatter | thunder | rain | money | steps | scream | laugh"}],
      "actions": [{"who": "tên nhân vật", "at": "cụm từ nằm đúng trong voice_text, lúc đọc tới đó nhân vật bắt đầu làm", "pose": "một trong các tư thế của poses"}],
      "background": "IN ENGLISH: the place behind the characters in this scene, specific and vivid, NO people (e.g. 'night market street with lanterns and food stalls', 'hospital corridor'). Change it often so the video feels rich",
      "image_prompt": "IN ENGLISH: what the picture of this scene shows (action, place, other people, camera angle), 1-2 sentences, no text in image"
    }
  ]
}
Quy tắc:
- Từ 6 đến 10 cảnh, tổng thời lượng đọc khoảng 45-75 giây. Mỗi cảnh là MỘT nhịp cảm xúc duy nhất.
- voice_text mỗi cảnh 1-2 câu ngắn, emotion phải đúng với giọng điệu của chính câu đó (câu bất ngờ -> shock, câu bực -> angry, câu buồn -> sad), văn nói tự nhiên, có nhịp: dùng dấu phẩy để ngắt hơi, dấu "..." trước chi tiết bất ngờ, câu hỏi tu từ, câu cảm thán. Ngôi kể thứ hai ("bạn") hoặc thứ nhất đều được.
- Có 2-3 nhân vật. Xen kẽ lời dẫn chuyện (speaker = narrator) với câu thoại trực tiếp của nhân vật (speaker = tên nhân vật, voice_text là đúng lời nhân vật nói, không có "anh ấy nói").
- poses: tư thế từng nhân vật trong cảnh, phải đúng với hành động đang kể trong voice_text: ghi chép, viết sổ -> write; ăn cơm -> eat; gọi điện -> phone; làm việc ở bàn, ngồi máy may, họp -> sit; nằm trên giường, ốm, mất ngủ -> lie; bước vào, bỏ đi, đi về, đi trên đường -> walk; cãi nhau, nói chuyện đứng -> stand. Không chọn tư thế trái với hành động (ví dụ đang ghi sổ thì không được nằm).
- actions: khi trong một câu nhân vật làm nhiều việc nối tiếp (bước vào, ngồi xuống, mở sổ ra ghi), ghi từng hành động với "at" là cụm từ trong voice_text để nhân vật làm đúng lúc đọc tới chữ đó. Không cần thì để mảng rỗng.
- events: khi lời kể nhắc tới tiếng động/sự việc (gõ cửa, điện thoại reo, tin nhắn, cái tát, đập bàn, đóng sầm cửa, vỡ kính, sấm, mưa, tiền, bước chân, tiếng hét, tiếng cười) thì ghi vào để video hiện hình và phát tiếng đúng lúc. Không có thì để mảng rỗng. Đổi tư thế qua các cảnh cho sinh động, không để ai đứng yên cả video.
- Truyện cổ trang (genre co_trang) chỉ dùng địa điểm cung_dien, lang_co, rung; xưng hô cổ (ta, ngươi, lão gia, tiểu thư). Truyện kinh dị (genre kinh_di) hay dùng nha_hoang, rung, phong_tro, benh_vien vào ban đêm. Truyện hiện đại dùng các địa điểm còn lại.
- Cảnh 1 là câu hook giật gân giữ chân người xem ngay 3 giây đầu.
- emotion chỉ được là một trong: normal, angry, shock, sad; đổi cảm xúc theo diễn biến.
- Cảnh cuối có twist hoặc bài học, kết bằng lời kêu gọi theo dõi ngắn.
- Không dùng emoji, không dùng ký tự đặc biệt lạ."""


class LLMError(RuntimeError):
    """AI viết không dùng được; nội dung lỗi viết cho người dùng đọc."""


LLM_DEADLINE = 240  # giây tối đa cho một lần hỏi
LLM_WAITS = (0, 2, 4, 8, 15, 20, 30, 30, 30)  # nghỉ trước mỗi lần thử: nơi bán key hay báo hết chỗ trong chốc lát


def llm_models(client, model: str) -> list:
    """Model đang dùng, rồi các model cùng loại (vd deepseek-...-flash...) nơi bán key có, để đổi khi model này nghẽn."""
    try:
        ids = [m.id for m in client.with_options(timeout=20).models.list().data]
    except Exception:
        return [model]
    family = model.lower().split("-")[0]
    same = [i for i in ids if i.lower().startswith(family) and "flash" in i.lower() and i != model]
    return [model] + (same[:3] if "flash" in model.lower() else [])


def _cut_point(text: str) -> str:
    """Phần dùng được của câu trả lời JSON bị đứt: tới hết phần tử trọn vẹn cuối cùng của danh sách ("" nếu chưa có)."""
    depth, quoted, esc, end = 0, False, False, 0
    for i, ch in enumerate(text):
        if quoted:
            quoted, esc = (ch != '"' or esc), (ch == "\\" and not esc)
        elif ch == '"':
            quoted = True
        elif ch in "{[":
            depth += 1
        elif ch in "}]":
            depth -= 1
            if ch == "}" and depth == 2:  # {"shots": [ {...} <- đây
                end = i + 1
    return text[:end]


def _glue_json(head: str, tail: str) -> str:
    """Nối phần đã có với phần AI viết tiếp (có khi AI bọc lại trong {"shots": [ hoặc viết lại từ đầu)."""
    tail = re.sub(r"^```(?:json)?\s*|\s*```$", "", tail.strip())
    if not head or (re.match(r'\{\s*"(title|genre|characters)"\s*:', tail) and '"characters"' in tail):
        return tail
    tail = re.sub(r'^(\{\s*"\w+"\s*:\s*)?\[', "", tail).lstrip("}, \n")
    return head + ("," if tail.startswith("{") else "") + tail


def _join_json(head: str, tail: str, done: bool = True):
    """Object ghép được từ hai phần, hoặc None. done: AI báo đã viết xong, nên thiếu dấu đóng thì tự đóng."""
    text = _glue_json(head, tail)
    for end in ("", "}", "]}") if done else ("",):
        try:
            data = json.loads(text + end)
            return data if isinstance(data, dict) else None
        except ValueError:
            pass
    return None


def llm_json(system: str, user: str, api_key: str, base_url: str, model: str, temperature: float = 0.9,
             think: int = 0) -> dict:
    """Hỏi AI viết, trả về một object JSON. think: số giây tối đa cho AI nghĩ kỹ trước khi trả lời (0 là
    không nghĩ), dùng để dựng cốt truyện. Hai lần quá giờ hoặc lỗi thì trả lời luôn không nghĩ nữa.

    Nhận chữ dần (stream): câu trả lời dài mà chờ trọn gói thì nơi bán key hay cắt ngang rồi trả về rỗng.
    Tắt chế độ suy nghĩ của DeepSeek (mặc định bật, chậm hơn nhiều). Lỗi hoặc rỗng thì nghỉ rồi thử lại, lần lượt đổi
    sang model cùng loại. Bị đứt giữa chừng thì giữ phần đã viết và bảo AI viết tiếp. Nơi bán key không nhận tuỳ chọn riêng (lỗi 4xx) thì bỏ các tuỳ chọn đó.
    """
    import gemini

    if (got := gemini.hoi(system, user, nghi_ky=think)) is not None:   # Gemini là AI chính; hết lượt hoặc lỗi thì đi tiếp bằng DeepSeek
        return got
    import openai

    client = openai.OpenAI(api_key=api_key, base_url=base_url or None, timeout=90, max_retries=0)
    messages = [{"role": "system", "content": system}, {"role": "user", "content": user}]
    full = {"response_format": {"type": "json_object"}, "extra_body": {"thinking": {"type": "enabled" if think else "disabled"}}}
    why, options, models, head = "", full, [model], ""
    for attempt, wait in enumerate(LLM_WAITS):
        time.sleep(wait)
        if attempt == 1:
            models = llm_models(client, model)
        use = models[attempt % len(models)]
        deadline = think if think and attempt < 2 else LLM_DEADLINE
        if think and attempt == 2 and options:
            options = {**options, "extra_body": {"thinking": {"type": "disabled"}}}
        if attempt == len(LLM_WAITS) - 1:
            options = {}
        t0, text, finish = time.time(), "", None
        ask, opts = messages, options
        if head:  # viết tiếp: không ép kiểu JSON vì phần còn lại không phải một object trọn vẹn
            opts = {k: v for k, v in options.items() if k != "response_format"}
            n = len(list(json.loads(head + "]}").values())[-1])
            ask = messages + [{"role": "assistant", "content": head}, {"role": "user", "content": (
                f"Câu trả lời trên bị đứt vì lỗi mạng, danh sách mới có {n} phần tử. Viết tiếp đúng phần còn thiếu, bắt đầu bằng phần tử kế tiếp của danh "
                "sách cho đủ tổng số mà quy tắc yêu cầu, không vượt quá, rồi đóng JSON. Không lặp lại phần đã viết, không giải thích.")}]
        try:
            with client.chat.completions.create(model=use, messages=ask, temperature=temperature, stream=True,
                                                **opts) as chunks:
                for ch in chunks:
                    if time.time() - t0 > deadline:
                        raise TimeoutError
                    for c in ch.choices or []:
                        text += (c.delta and c.delta.content) or ""
                        finish = c.finish_reason or finish
            if not text.strip():
                raise ValueError("trả lời rỗng")
            data = _join_json(head, text, finish == "stop") if head else parse_json_loose(text)
            if not isinstance(data, dict):
                raise ValueError("trả lời sai định dạng")
            print(f"AI viết ({use}) xong sau {time.time() - t0:.0f}s, {len(text)} chữ cái", flush=True)
            return data
        except (openai.AuthenticationError, openai.PermissionDeniedError):
            raise LLMError("Key viết kịch bản sai hoặc đã hết hạn")
        except (openai.APITimeoutError, TimeoutError):
            why = "AI viết trả lời quá lâu"
        except openai.APIStatusError as e:
            if e.status_code == 402:
                raise LLMError("Key viết kịch bản đã hết tiền")
            why = f"nơi bán key báo lỗi {e.status_code}: {str(e.message)[:150]}"
            if e.status_code in (400, 422):
                options = {}
        except openai.APIError as e:
            why = f"nơi bán key báo lỗi: {str(e.message)[:150]}"
        except ValueError as e:
            why = "AI viết bị cắt giữa chừng" if finish == "length" else (
                "AI viết trả lời rỗng" if not text.strip() else f"AI viết trả lời sai định dạng ({str(e)[:80]})")
        except Exception as e:  # đứt kết nối giữa lúc đang nhận chữ
            why = f"mất kết nối tới AI viết ({type(e).__name__})"
        got = _cut_point(_glue_json(head, text))
        if finish == "stop":
            head = ""  # viết trọn mà vẫn hỏng: làm lại từ đầu
        elif len(got) > max(len(head), 800) and re.search(r'"(shots|scenes|ideas)"\s*:\s*\[[^\]]', got):
            head = got
        print(f"AI viết ({use}) lần {attempt + 1}: {why}, sau {time.time() - t0:.0f}s, nhận {len(text)} chữ cái, "
              f"kết thúc: {finish}, giữ lại {len(head)}", flush=True)
    raise LLMError(f"{why}, đã thử {len(LLM_WAITS)} lần")


def generate_script(topic: str, setting_name: str, api_key: str, base_url: str, model: str, hint: str = "") -> dict:
    user_prompt = (
        f"Bối cảnh câu chuyện: {setting_name}.\n"
        f"Chủ đề / nội dung: {topic}\n"
        + (hint + "\n" if hint else "")
        + "Hãy viết kịch bản JSON theo đúng cấu trúc đã yêu cầu."
    )
    return normalize_script(llm_json(SYSTEM_PROMPT, user_prompt, api_key, base_url, model))


def parse_json_loose(text: str) -> dict:
    text = text.strip()
    text = re.sub(r"^```(?:json)?\s*|\s*```$", "", text)
    try:
        return json.loads(text)
    except json.JSONDecodeError:
        m = re.search(r"\{.*\}", text, re.S)
        if not m:
            raise ValueError(f"LLM không trả về JSON hợp lệ: {text[:300]}")
        return json.loads(m.group(0))


SHIRTS = [(40, 110, 190), (220, 90, 80), (80, 160, 110), (150, 90, 170), (240, 170, 60), (70, 80, 100), (250, 250, 250)]
PANTS = [(50, 55, 70), (70, 80, 120), (90, 70, 50), (40, 40, 45)]


def _h(s: str) -> int:
    return sum((i + 1) * ord(c) for i, c in enumerate(s))


def make_look(name: str, gender: str, age, idx: int) -> dict:
    h = _h(name) + idx * 7
    try:
        age = int(age)
    except (TypeError, ValueError):
        age = 30
    return {
        "shirt": SHIRTS[(idx * 3 + h) % len(SHIRTS)], "pants": PANTS[h % len(PANTS)],
        "accent": (250, 250, 250) if idx % 2 == 0 else (255, 220, 150),
        "hair": (160, 160, 165) if age >= 55 else ((90, 55, 35) if h % 3 == 0 else (35, 28, 25)),
        "long_hair": gender == "female", "glasses": (h % 4 == 1) or age >= 55,
    }


def normalize_characters(data) -> list:
    raw = data.get("characters") if isinstance(data.get("characters"), list) else []
    if not raw and isinstance(data.get("character"), dict):
        raw = [data["character"]]
    chars = []
    for i, c in enumerate(raw[:4]):
        if not isinstance(c, dict):
            continue
        name = str(c.get("name") or "").strip()[:16] or ("Bạn" if i == 0 else f"Người {i + 1}")
        gender = str(c.get("gender") or "").strip().lower()
        gender = "female" if gender in ("female", "nữ", "nu", "f", "woman") else ("male" if gender else "")
        age = str(c.get("age") or "").strip()[:3]
        chars.append({"name": name, "gender": gender, "age": age, "desc": str(c.get("look") or "").strip()[:300],
                      "tag": f"{name} ({age}t)" if age.isdigit() else name,
                      "look": make_look(name, gender or "male", age, i),
                      **({"ai_id": ai_id} if (ai_id := re.sub(r"[^\w-]", "", str(c.get("ai_id") or ""))) else {})})
    if not chars:
        chars = [{"name": "Bạn", "gender": "", "age": "", "tag": "Bạn", "look": make_look("Bạn", "male", 30, 0)}]
    return chars


def _find_char(chars, name):
    n = str(name or "").strip().lower()
    for c in chars:
        if c["name"].lower() == n:
            return c["name"]
    return None


def normalize_cast(scene: dict, chars: list) -> None:
    sp = _find_char(chars, scene.get("speaker"))
    scene["speaker"] = sp or "narrator"
    cast = []
    for n in scene.get("cast") or scene.get("characters") or []:
        m = _find_char(chars, n)
        if m and m not in cast:
            cast.append(m)
    if not cast:
        cast = [chars[0]["name"]]
    if sp and sp not in cast:
        cast.append(sp)
    scene["cast"] = cast[:3]


def speaker_voice(script: dict, scene: dict, narrator_voice: str):
    """Giọng + độ cao cho người nói: người dẫn chuyện dùng giọng đã chọn, nhân vật theo giới tính/tuổi."""
    if scene.get("speaker", "narrator") == "narrator":
        return narrator_voice, 0
    c = next((c for c in script.get("characters", []) if c["name"] == scene["speaker"]), None)
    if not c:
        return narrator_voice, 0
    voice = "vi-VN-HoaiMyNeural" if c["gender"] == "female" else "vi-VN-NamMinhNeural"
    try:
        age = int(c["age"])
    except (TypeError, ValueError):
        age = 30
    shift = 12 if age < 16 else (-9 if age >= 50 else (_h(c["name"]) % 9) - 3)
    if voice == narrator_voice and abs(shift) < 5:
        shift += 6  # khác người dẫn chuyện
    return voice, shift


def script_from_json(topic: str):
    """Nếu ô chủ đề là kịch bản JSON tự viết (có "scenes") thì dùng luôn, không gọi AI viết kịch bản."""
    t = topic.strip()
    if not t.startswith(("{", "[")):
        return None
    try:
        data = parse_json_loose(t)
    except Exception as e:
        raise ValueError(f"Kịch bản JSON bị sai cú pháp: {e}")
    if isinstance(data, dict) and not data.get("scenes"):
        raise ValueError('Kịch bản JSON thiếu mục "scenes"')
    return normalize_script(data)


POSE_ALIASES = {"type": "type", "typing": "type", "gõ": "type", "gõ máy": "type", "computer": "type", "laptop": "type",
                "write": "write", "writing": "write", "viết": "write", "ghi": "write", "eat": "eat", "eating": "eat",
                "ăn": "eat", "phone": "phone", "call": "phone", "gọi điện": "phone", "stand": "stand", "standing": "stand", "đứng": "stand", "sit": "sit", "sitting": "sit", "ngồi": "sit",
                "lie": "lie", "lying": "lie", "nằm": "lie", "walk": "walk", "walking": "walk", "đi": "walk", "đi bộ": "walk",
                "run": "walk", "running": "walk", "chạy": "walk"}
POSE_WORDS = [("type", ("gõ", "code", "bàn phím", "màn hình", "máy tính", "laptop", "editor", "lập trình", "sửa lỗi",
                        "debug", "chạy thử", "dòng lệnh", "lục lại từng dòng")),
              ("write", ("ghi chép", "ghi vào", "ghi lại", "ghi sổ", "cuốn sổ", "sổ tay", "viết", "chép lại", "ghi từng")),
              ("eat", ("ăn cơm", "đang ăn", "gắp", "bưng bát", "và cơm", "ăn tối", "ăn trưa")),
              ("phone", ("gọi điện", "nghe điện thoại", "cầm máy", "bắt máy", "đầu dây", "alo")),
              ("lie", ("nằm ", "nằm trên", "nằm vật", "trên giường", "ốm liệt", "trằn trọc", "mất ngủ")),
              ("walk", ("bước vào", "bước ra", "bước đi", "đi bộ", "đi vào", "đi ra", "đi về", "bỏ đi", "rời đi",
                        "chạy ", "rảo bước", "lững thững", "lê bước")),
              ("stand", ("đứng dậy", "đứng lên", "bật dậy", "đứng phắt")),
              ("sit", ("ngồi", "bữa cơm", "mâm cơm", "bàn làm việc", "máy may", "cuộc họp", "phòng họp"))]
STRONG_POSES = ("type", "write", "eat", "phone", "lie")
POSE_NAMES = ("stand", "sit", "lie", "walk", "type", "write", "eat", "phone")


def read_moves(raw) -> dict:
    """{tên nhân vật: động tác} từ kịch bản; chỉ giữ động tác biết làm."""
    ok = set(puppet.ACTIONS) if puppet else set()
    return {str(k).strip(): str(v).strip().lower() for k, v in (raw.items() if isinstance(raw, dict) else [])
            if str(v).strip().lower() in ok}


def move_timeline(scene: dict, name: str, lead: bool) -> list:
    """[(chỉ số chữ, động tác)]: gật đầu, vẫy tay, nhảy... đúng lúc lời kể nói tới. Kịch bản ghi sẵn thì làm từ đầu câu."""
    if puppet is None:
        return []
    low = f" {scene.get('voice_text', '').lower()} "
    marks = []
    if lead:
        for act, words in puppet.ACTION_WORDS:
            for w in words:
                pos = low.find(w)
                if pos >= 0 and not any(n in low[max(0, pos - 8):pos] for n in ("không ", "chưa ", "đừng ", "chẳng ")):
                    marks.append((len(low[:pos].split()), act))
                    break
    given = (scene.get("moves") or {}).get(name)
    if given and given != "run" and all(a != given for _, a in marks):
        marks.append((0, given))
    return sorted(marks)


def is_running(scene: dict, name: str) -> bool:
    if (scene.get("moves") or {}).get(name) == "run":
        return True
    return bool(re.search(r"\b(chạy|lao|phóng|đuổi|vọt)\b(?! thử)", scene.get("voice_text", "").lower()))


def pose_for(scene: dict, name: str, lead: bool) -> str:
    """Tư thế nhân vật trong cảnh. Lời kể nói rõ hành động (ghi sổ, ăn, gọi điện, nằm) thì theo lời kể,
    không thì theo kịch bản, cuối cùng đoán theo địa điểm."""
    guess = ""
    if lead:
        text = f" {scene.get('voice_text', '')} {scene.get('overlay_text', '')} {scene.get('image_prompt', '')} ".lower()
        for pose, words in POSE_WORDS:
            if any(w in text for w in words):
                guess = pose
                break
    if guess in STRONG_POSES:
        return guess
    poses = scene.get("poses") or {}
    if name in poses:
        return poses[name]
    if scene.get("pose"):
        return scene["pose"]
    if guess:
        return guess
    return "sit" if scene.get("location") == "mam_com" else "stand"


def pose_timeline(scene: dict, name: str, lead: bool) -> list:
    """[(chỉ số chữ trong voice_text, tư thế)]: lời kể nói tới hành động nào thì nhân vật làm hành động đó."""
    text = scene.get("voice_text", "")
    low = text.lower()
    marks = []
    for act in scene.get("actions") or []:  # kịch bản ghi rõ: {"who", "at": từ trong lời kể, "pose"}
        if act.get("who") in (name, None, "") and act.get("pose") in POSE_NAMES and act.get("at"):
            pos = low.find(str(act["at"]).lower())
            if pos >= 0:
                marks.append((pos, act["pose"]))
    if not marks and lead:
        padded = f" {low} "
        for pose, words in POSE_WORDS:
            for w in words:
                start = 0
                while (pos := padded.find(w, start)) >= 0:
                    before = padded[max(0, pos - 8):pos]
                    if not any(n in before for n in ("không ", "chưa ", "đừng ", "chẳng ")):  # "không ghi sổ" thì bỏ qua
                        marks.append((max(0, pos - 1), pose))
                    start = pos + len(w)
    marks.sort()
    base = (scene.get("poses") or {}).get(name) or scene.get("pose") or (
        "sit" if scene.get("location") == "mam_com" else "stand")
    if not marks:
        return [(0, base)]
    tl = [(len(text[:pos].split()), pose) for pos, pose in marks]
    for i in range(1, len(tl)):  # đang ngồi mà gọi điện thì vẫn ngồi
        if tl[i][1] == "phone" and tl[i - 1][1] in ("sit", "type", "write", "eat", "phone_sit"):
            tl[i] = (tl[i][0], "phone_sit")
    if tl[0][0] <= 1:  # hành động ngay đầu câu: làm luôn từ đầu cảnh
        tl[0] = (0, tl[0][1])
    else:
        first = tl[0][1]
        if base == first or (first == "walk" and any(w in low for w in ("bước vào", "đi vào", "bước tới", "đi tới",
                                                                        "bước đến", "đi đến", "đi về phía"))):
            # kịch bản đã cho đúng tư thế, hoặc "bước vào": làm luôn từ đầu cảnh (đi vào rồi dừng lại)
            tl[0] = (0, first)
            return tl
        if base in STRONG_POSES:
            base = "sit" if first in ("type", "write", "eat") or scene.get("location") == "mam_com" else "stand"
        if first in ("type", "write", "eat") and base == "stand":
            base = "sit"
        tl.insert(0, (0, base))
    return tl


def normalize_script(data) -> dict:
    if isinstance(data, list):
        data = {"scenes": data}
    scenes_raw = data.get("scenes") or data.get("canh") or []
    scenes = []
    for s in scenes_raw:
        if not isinstance(s, dict):
            continue
        voice = str(s.get("voice_text") or s.get("overlay_text") or "").strip()
        overlay = str(s.get("overlay_text") or "").strip()
        if len(overlay.split()) > 6:
            overlay = ""
        emotion = str(s.get("emotion") or "normal").strip().lower()
        if emotion not in EMOTIONS:
            emotion = "normal"
        if voice:
            scenes.append({"overlay_text": overlay, "time_label": str(s.get("time_label") or "").strip()[:40],
                           "emotion": emotion, "voice_text": voice,
                           "location": str(s.get("location") or "").strip().lower(),
                           "background": str(s.get("background") or "").strip()[:300],
                           "image_prompt": str(s.get("image_prompt") or "").strip()[:600]})
    if len(scenes) < 1:
        raise ValueError("Kịch bản rỗng: LLM không trả về cảnh nào.")
    chars = normalize_characters(data)
    for sc, raw in zip(scenes, [s for s in scenes_raw if isinstance(s, dict) and str(s.get("voice_text") or s.get("overlay_text") or "").strip()]):
        sc["speaker"], sc["cast"] = raw.get("speaker"), raw.get("cast") or raw.get("characters")
        normalize_cast(sc, chars)
        poses = raw.get("poses") if isinstance(raw.get("poses"), dict) else {}
        sc["poses"] = {str(k).strip(): POSE_ALIASES[str(v).strip().lower()] for k, v in poses.items()
                       if str(v).strip().lower() in POSE_ALIASES}
        sc["events"] = [e for e in (raw.get("events") or []) if isinstance(e, dict)]
        sc["actions"] = [{"who": str(a.get("who") or "").strip(), "at": str(a.get("at") or "").strip(),
                          "pose": POSE_ALIASES.get(str(a.get("pose") or "").strip().lower(), "")}
                         for a in (raw.get("actions") or []) if isinstance(a, dict)]
        if str(raw.get("pose") or "").strip().lower() in POSE_ALIASES:  # một tư thế chung cho cả cảnh
            sc["pose"] = POSE_ALIASES[str(raw["pose"]).strip().lower()]
    genre = str(data.get("genre") or "").strip().lower()
    return {"title": str(data.get("title") or "").strip(), "genre": genre if genre in GENRES else "",
            "char_tag": chars[0]["tag"], "characters": chars,
            "character_desc": str(data.get("character_desc") or "").strip()[:400],
            "setting_desc": str(data.get("setting_desc") or "").strip()[:300], "scenes": scenes[:10]}


# ---------------------------------------------------------------------------
# 2) Giọng đọc edge-tts
# ---------------------------------------------------------------------------

# Nhấn nhá theo cảm xúc: tốc độ / cao độ / âm lượng
EMO_PROSODY = {
    "normal": ("+6%", "+0Hz", "+0%"),
    "angry": ("+16%", "+3Hz", "+10%"),
    "shock": ("+10%", "+14Hz", "+8%"),
    "sad": ("-12%", "-8Hz", "-5%"),
}


class EdgeTTSError(RuntimeError):
    pass


def synth_voice(text: str, voice: str, out_path: str, emotion: str = "normal", retries: int = 2, pitch_shift: int = 0):
    """Tạo mp3 bằng edge-tts, trả về mốc thời gian từng chữ [{text, start, end}] (giây) nếu có.

    Dịch vụ Edge hay ngắt kết nối với một số tuỳ chọn hoặc giọng, nên thử lần lượt:
    có nhấn nhá + mốc chữ -> chỉ nhấn nhá -> giọng thường -> giọng tiếng Việt còn lại.
    """
    import asyncio

    import edge_tts

    rate, pitch, volume = EMO_PROSODY.get(emotion, EMO_PROSODY["normal"])
    pitch = f"{int(pitch.replace('Hz', '')) + int(pitch_shift):+d}Hz"
    other = "vi-VN-HoaiMyNeural" if voice == "vi-VN-NamMinhNeural" else "vi-VN-NamMinhNeural"
    variants = [
        (voice, dict(rate=rate, pitch=pitch, volume=volume, boundary="WordBoundary")),
        (voice, dict(rate=rate, pitch=pitch, volume=volume)),
        (voice, {}),
        (other, dict(rate=rate, pitch=pitch)),
        (other, {}),
    ]

    async def run(v, kw):
        comm = edge_tts.Communicate(text, v, **kw)
        words = []
        with open(out_path, "wb") as f:
            async for ch in comm.stream():
                if ch["type"] == "audio":
                    f.write(ch["data"])
                elif ch["type"] == "WordBoundary":
                    st = ch["offset"] / 1e7
                    words.append({"text": ch["text"], "start": st, "end": st + ch["duration"] / 1e7})
        return words

    last_err = None
    for v, kw in variants:
        for attempt in range(retries):
            try:
                words = asyncio.run(run(v, kw))
                if os.path.getsize(out_path) > 0:
                    return words
            except Exception as e:  # mạng chập chờn / bị từ chối -> thử lại, rồi đổi cách
                last_err = e
            time.sleep(2 * (attempt + 1))
    raise EdgeTTSError(f"edge-tts lỗi sau khi thử nhiều cách: {last_err}")


def media_duration(path: str) -> float:
    out = subprocess.run(
        ["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0", path],
        capture_output=True, text=True, check=True,
    ).stdout.strip()
    return float(out)


# ---------------------------------------------------------------------------
# 3) Dựng frame bằng Pillow
# ---------------------------------------------------------------------------

def _vgrad(img, top, bottom, y0=0, y1=None):
    """Tô gradient dọc từ màu top -> bottom trong khoảng [y0, y1)."""
    d = ImageDraw.Draw(img)
    y1 = img.height if y1 is None else y1
    span = max(1, y1 - y0)
    for y in range(y0, y1):
        t = (y - y0) / span
        c = tuple(int(top[i] + (bottom[i] - top[i]) * t) for i in range(3))
        d.line([(0, y), (img.width, y)], fill=c)


def draw_bg_xuong_may():
    img = Image.new("RGB", (W, H))
    _vgrad(img, (196, 212, 222), (160, 178, 190), 0, 1150)
    _vgrad(img, (120, 116, 110), (88, 84, 80), 1150, H)
    d = ImageDraw.Draw(img)
    # Cửa sổ nhà xưởng
    for x in range(60, W, 260):
        d.rectangle([x, 300, x + 200, 560], fill=(232, 240, 245), outline=(110, 120, 130), width=8)
        d.line([x + 100, 300, x + 100, 560], fill=(110, 120, 130), width=6)
    # Đèn tuýp
    for x in range(90, W, 330):
        d.rounded_rectangle([x, 120, x + 230, 150], 12, fill=(255, 255, 235), outline=(170, 170, 160), width=3)
    # Kệ cuộn vải
    colors = [(214, 69, 65), (66, 133, 244), (244, 180, 0), (15, 157, 88), (171, 71, 188), (255, 112, 67)]
    d.rectangle([40, 640, 420, 1150], fill=(140, 110, 80))
    for row in range(4):
        for col in range(3):
            c = colors[(row * 3 + col) % len(colors)]
            cx, cy = 100 + col * 120, 700 + row * 115
            d.ellipse([cx - 50, cy - 50, cx + 50, cy + 50], fill=c, outline=(60, 40, 30), width=4)
            d.ellipse([cx - 14, cy - 14, cx + 14, cy + 14], fill=(240, 230, 210))
    # Dãy bàn máy may
    for i, x in enumerate((520, 800)):
        d.rectangle([x - 20, 1040, x + 240, 1075], fill=(170, 130, 90))
        d.rectangle([x, 1075, x + 20, 1260], fill=(90, 90, 95))
        d.rectangle([x + 200, 1075, x + 220, 1260], fill=(90, 90, 95))
        d.rounded_rectangle([x + 30, 930, x + 190, 1040], 18, fill=(245, 245, 240), outline=(60, 60, 60), width=5)
        d.rectangle([x + 140, 1000, x + 160, 1060], fill=(60, 60, 60))
        d.ellipse([x + 40, 960, x + 80, 1000], fill=(200, 60, 60))
    return img


def draw_bg_mam_com():
    img = Image.new("RGB", (W, H))
    _vgrad(img, (250, 228, 190), (236, 200, 150), 0, 1150)
    _vgrad(img, (150, 100, 60), (110, 70, 40), 1150, H)
    d = ImageDraw.Draw(img)
    # Ván sàn gỗ
    for y in range(1180, H, 90):
        d.line([0, y, W, y], fill=(95, 60, 35), width=4)
    # Đồng hồ treo tường
    d.ellipse([780, 220, 960, 400], fill=(255, 255, 250), outline=(120, 70, 40), width=12)
    d.line([870, 310, 870, 250], fill=(40, 40, 40), width=8)
    d.line([870, 310, 920, 330], fill=(40, 40, 40), width=8)
    # Tranh treo tường
    d.rectangle([110, 230, 450, 470], fill=(120, 70, 40))
    d.rectangle([130, 250, 430, 450], fill=(180, 220, 190))
    d.polygon([(140, 440), (260, 300), (360, 440)], fill=(90, 150, 110))
    d.polygon([(260, 440), (350, 340), (425, 440)], fill=(70, 130, 95))
    d.ellipse([340, 270, 395, 325], fill=(255, 220, 120))
    # Mâm cơm (nhìn nghiêng) đặt trên chiếu
    # Phản gỗ + mâm cơm phía sau nhân vật
    d.rectangle([40, 1010, 1040, 1060], fill=(130, 80, 45), outline=(90, 55, 30), width=6)
    d.rectangle([80, 1060, 120, 1200], fill=(100, 60, 35))
    d.rectangle([960, 1060, 1000, 1200], fill=(100, 60, 35))
    d.ellipse([110, 950, 970, 1050], fill=(180, 120, 60), outline=(120, 75, 35), width=8)
    d.ellipse([140, 960, 940, 1035], fill=(205, 145, 80))
    # Bát đĩa
    for x0, food in ((170, (110, 170, 80)), (330, (220, 120, 60)), (690, (240, 220, 120)), (840, (200, 90, 70))):
        d.ellipse([x0, 960, x0 + 120, 1010], fill=(250, 250, 250), outline=(80, 120, 200), width=5)
        d.ellipse([x0 + 15, 964, x0 + 105, 990], fill=food)
    d.line([700, 1010, 800, 975], fill=(120, 80, 40), width=6)  # đũa
    d.line([710, 1020, 810, 985], fill=(120, 80, 40), width=6)
    return img


def draw_bg_van_phong():
    img = Image.new("RGB", (W, H))
    _vgrad(img, (225, 232, 240), (200, 210, 222), 0, 1150)
    _vgrad(img, (110, 120, 135), (80, 88, 100), 1150, H)
    d = ImageDraw.Draw(img)
    # Cửa kính nhìn ra thành phố
    d.rectangle([60, 180, 1020, 700], fill=(150, 200, 240), outline=(90, 100, 115), width=12)
    import random
    rnd = random.Random(7)
    x = 70
    while x < 1010:
        bw, bh = rnd.randint(70, 140), rnd.randint(160, 420)
        shade = rnd.randint(90, 140)
        d.rectangle([x, 700 - bh, x + bw, 694], fill=(shade, shade + 15, shade + 35))
        for wy in range(700 - bh + 20, 680, 40):
            for wx in range(x + 12, x + bw - 18, 30):
                d.rectangle([wx, wy, wx + 14, wy + 20], fill=(240, 235, 170))
        x += bw + rnd.randint(6, 20)
    for gx in (380, 700):
        d.line([gx, 180, gx, 700], fill=(90, 100, 115), width=10)
    # Bàn làm việc + màn hình
    d.rectangle([0, 1080, W, 1120], fill=(160, 120, 85))
    d.rectangle([40, 1120, 70, 1300], fill=(90, 70, 50))
    d.rectangle([1010, 1120, 1040, 1300], fill=(90, 70, 50))
    for mx in (110, 770):
        d.rounded_rectangle([mx, 860, mx + 220, 1010], 10, fill=(40, 44, 52), outline=(25, 25, 30), width=6)
        d.rectangle([mx + 14, 874, mx + 206, 996], fill=(70, 140, 220))
        d.rectangle([mx + 95, 1010, mx + 125, 1080], fill=(60, 60, 65))
    # Chậu cây
    d.polygon([(900, 1080), (980, 1080), (965, 990), (915, 990)], fill=(200, 110, 70))
    for ang in (-60, -20, 20, 60):
        d.ellipse([925 + ang, 880, 965 + ang, 1000], fill=(40, 150, 80))
    return img


def draw_bg_phong_tro():
    img = Image.new("RGB", (W, H))
    _vgrad(img, (52, 58, 92), (38, 42, 70), 0, 1150)
    _vgrad(img, (92, 70, 58), (62, 46, 38), 1150, H)
    d = ImageDraw.Draw(img)
    # Cửa sổ ban đêm + trăng
    d.rectangle([600, 220, 980, 620], fill=(20, 28, 60), outline=(150, 130, 110), width=14)
    d.ellipse([820, 270, 920, 370], fill=(250, 240, 200))
    for sx, sy in ((660, 300), (720, 470), (900, 520), (760, 260), (650, 560)):
        d.ellipse([sx - 4, sy - 4, sx + 4, sy + 4], fill=(255, 255, 230))
    d.line([790, 220, 790, 620], fill=(150, 130, 110), width=10)
    # Lịch treo tường, kệ
    d.rectangle([120, 260, 330, 470], fill=(240, 235, 220), outline=(90, 80, 70), width=6)
    d.rectangle([120, 260, 330, 320], fill=(200, 60, 60))
    for r in range(3):
        for c in range(4):
            d.rectangle([140 + c * 48, 340 + r * 42, 170 + c * 48, 365 + r * 42], fill=(200, 195, 185))
    # Giường + gối + chăn
    d.rounded_rectangle([40, 1000, 560, 1180], 20, fill=(120, 85, 60), outline=(70, 50, 35), width=6)
    d.rounded_rectangle([50, 930, 540, 1030], 30, fill=(230, 200, 210))
    d.rounded_rectangle([70, 890, 230, 960], 26, fill=(250, 250, 245))
    # Bàn học + đèn bàn toả sáng
    d.rectangle([640, 1030, 1040, 1060], fill=(150, 110, 75))
    d.rectangle([660, 1060, 685, 1250], fill=(110, 80, 55))
    d.rectangle([1000, 1060, 1025, 1250], fill=(110, 80, 55))
    glow = Image.new("L", (W, H), 0)
    ImageDraw.Draw(glow).ellipse([620, 760, 1080, 1160], fill=90)
    img = Image.composite(Image.new("RGB", (W, H), (255, 220, 140)), img, glow.filter(ImageFilter.GaussianBlur(60)))
    d = ImageDraw.Draw(img)
    d.polygon([(880, 880), (980, 880), (950, 940), (910, 940)], fill=(255, 210, 90))
    d.line([930, 940, 930, 1030], fill=(60, 60, 60), width=10)
    d.rectangle([700, 1000, 820, 1030], fill=(240, 240, 230))  # cuốn sổ
    return img


def draw_bg_ngoai_duong():
    img = Image.new("RGB", (W, H))
    _vgrad(img, (150, 200, 240), (235, 220, 200), 0, 900)
    _vgrad(img, (120, 120, 125), (90, 90, 95), 1150, H)
    d = ImageDraw.Draw(img)
    # Dãy nhà phố
    shops = [((240, 200, 120), "TẠP HOÁ"), ((200, 120, 100), "CƠM BỤI"), ((130, 170, 200), "TRÀ ĐÁ")]
    f = load_font(46)
    for i, (col, name) in enumerate(shops):
        x0 = i * 360
        d.rectangle([x0, 360, x0 + 360, 1150], fill=col, outline=(80, 60, 50), width=6)
        for wx in (x0 + 50, x0 + 200):
            d.rectangle([wx, 430, wx + 110, 560], fill=(230, 240, 245), outline=(80, 60, 50), width=5)
        d.rectangle([x0 + 20, 640, x0 + 340, 720], fill=(250, 245, 230), outline=(80, 60, 50), width=5)
        d.text((x0 + 180, 680), name, font=f, fill=(170, 40, 40), anchor="mm")
        for k in range(6):  # mái hiên sọc
            d.polygon([(x0 + 20 + k * 53, 740), (x0 + 73 + k * 53, 740), (x0 + 63 + k * 53, 800), (x0 + 30 + k * 53, 800)],
                      fill=(220, 60, 60) if k % 2 else (250, 250, 245))
        d.rectangle([x0 + 60, 860, x0 + 300, 1150], fill=(60, 50, 45))
    # Vỉa hè, cột điện, dây điện
    d.rectangle([0, 1150, W, 1230], fill=(170, 165, 160))
    d.rectangle([980, 150, 1000, 1180], fill=(110, 110, 110))
    for yy in (200, 230, 260):
        d.arc([-300, yy - 80, 1000, yy + 120], 0, 180, fill=(40, 40, 40), width=3)
    # Xe máy
    d.ellipse([90, 1150, 210, 1270], fill=(30, 30, 30))
    d.ellipse([330, 1150, 450, 1270], fill=(30, 30, 30))
    d.rounded_rectangle([140, 1090, 400, 1180], 40, fill=(200, 40, 50))
    return img


LOCATION_NAMES = {
    "xuong_may": "Xưởng may", "mam_com": "Nhà, mâm cơm", "van_phong": "Văn phòng", "phong_tro": "Phòng trọ",
    "ngoai_duong": "Ngoài đường", "truong_hoc": "Lớp học", "benh_vien": "Bệnh viện", "que": "Nhà ở quê",
    "nha_hang": "Nhà hàng, quán ăn", "quan_cafe": "Quán cà phê", "biet_thu": "Biệt thự", "cho": "Chợ",
    "cung_dien": "Cung điện (cổ trang)", "lang_co": "Làng xưa (cổ trang)", "rung": "Rừng", "nha_hoang": "Nhà hoang (kinh dị)",
}
DARK_LOCS = {"nha_hoang", "rung"}
LOCATION_KEYWORDS = {
    "phong_tro": ["phòng trọ", "về phòng", "phòng ngủ", "trên giường", "đêm khuya", "nằm khóc", "về nhà trọ"],
    "mam_com": ["mâm cơm", "bữa cơm", "ăn cơm", "bữa tối", "mẹ chồng", "bố chồng", "cả nhà", "ở nhà"],
    "van_phong": ["văn phòng", "phòng họp", "công ty", "sếp", "cuộc họp", "máy tính"],
    "xuong_may": ["xưởng", "máy may", "tổ trưởng", "công nhân", "chấm công", "ca làm", "tăng ca"],
    "ngoai_duong": ["ngoài đường", "cổng", "vỉa hè", "xe máy", "trên đường"],
    "truong_hoc": ["lớp học", "trường", "cô giáo", "thầy giáo", "học sinh", "giờ ra chơi", "bài kiểm tra"],
    "benh_vien": ["bệnh viện", "bác sĩ", "y tá", "phòng bệnh", "cấp cứu", "nằm viện"],
    "que": ["về quê", "ở quê", "làng", "sân nhà", "đồng ruộng", "cánh đồng", "ông bà nội", "ông bà ngoại"],
    "nha_hang": ["nhà hàng", "quán ăn", "quán nhậu", "phục vụ bàn", "thực đơn"],
    "quan_cafe": ["quán cà phê", "cà phê", "cafe", "trà sữa"],
    "biet_thu": ["biệt thự", "nhà giàu", "đại gia", "tiểu thư", "thiếu gia", "phòng khách sang"],
    "cho": ["chợ", "sạp hàng", "bán rau", "bán cá", "hàng xén"],
    "cung_dien": ["hoàng cung", "cung điện", "hoàng thượng", "bệ hạ", "hoàng hậu", "thái tử", "công chúa", "phi tần"],
    "lang_co": ["phủ đệ", "lão gia", "phu nhân", "tiểu thư nhà", "gia nhân", "nha hoàn"],
    "rung": ["khu rừng", "trong rừng", "bìa rừng"],
    "nha_hoang": ["nhà hoang", "ngôi nhà bỏ hoang", "con ma", "hồn ma", "bóng ma", "bóng trắng", "tiếng gõ cửa"],
}


def detect_location(scene: dict, default: str) -> str:
    loc = str(scene.get("location") or "").strip().lower()
    if loc in LOCATION_NAMES:
        return loc
    text = f"{scene.get('voice_text', '')} {scene.get('overlay_text', '')}".lower()
    best, pos = None, 10 ** 9
    for key, words in LOCATION_KEYWORDS.items():
        for w in words:
            i = text.find(w)
            if 0 <= i < pos:
                best, pos = key, i
    return best or default


BG_DRAWERS = {"xuong_may": draw_bg_xuong_may, "mam_com": draw_bg_mam_com, "van_phong": draw_bg_van_phong,
              "phong_tro": draw_bg_phong_tro, "ngoai_duong": draw_bg_ngoai_duong}

OUTFIT = {
    "xuong_may": {"shirt": (40, 110, 190), "pants": (50, 55, 70), "accent": (250, 250, 250)},
    "mam_com": {"shirt": (235, 120, 90), "pants": (70, 80, 120), "accent": (255, 220, 150)},
    "van_phong": {"shirt": (245, 245, 250), "pants": (40, 45, 60), "accent": (200, 40, 50)},
    "truong_hoc": {"shirt": (250, 250, 252), "pants": (40, 60, 120), "accent": (220, 40, 50)},
    "benh_vien": {"shirt": (240, 245, 250), "pants": (90, 140, 180), "accent": (250, 250, 250)},
    "que": {"shirt": (120, 150, 90), "pants": (60, 50, 40), "accent": (240, 220, 160)},
    "biet_thu": {"shirt": (30, 35, 50), "pants": (30, 30, 40), "accent": (210, 170, 60)},
}
SKIN = (255, 214, 176)
HAIR = (35, 28, 25)


BG_FALLBACK = {"truong_hoc": "van_phong", "benh_vien": "van_phong", "que": "mam_com", "nha_hang": "mam_com",
               "quan_cafe": "ngoai_duong", "biet_thu": "mam_com", "cho": "ngoai_duong", "cung_dien": "mam_com",
               "lang_co": "ngoai_duong", "rung": "ngoai_duong", "nha_hoang": "phong_tro"}


def load_background(setting: str):
    """Ảnh nền: /assets/bg/<setting>.png nếu có, ngược lại tự vẽ."""
    for ext in ("png", "jpg", "jpeg"):
        p = Path(ASSETS_DIR) / "bg" / f"{setting}.{ext}"
        if p.exists():
            return fit_cover(Image.open(p).convert("RGB"), W, H)
    return BG_DRAWERS.get(setting, BG_DRAWERS.get(BG_FALLBACK.get(setting, ""), draw_bg_van_phong))()


def fit_cover(im, w, h):
    scale = max(w / im.width, h / im.height)
    im = im.resize((int(im.width * scale + 0.5), int(im.height * scale + 0.5)), Image.LANCZOS)
    left, top = (im.width - w) // 2, (im.height - h) // 2
    return im.crop((left, top, left + w, top + h))


# ---------------------------------------------------------------------------
# Nền vẽ bằng AI miễn phí (Pollinations, không cần key), lưu lại trong Volume để dùng lại
# ---------------------------------------------------------------------------

AI_BG_PLACES = {
    "xuong_may": "inside a bright cheerful empty Vietnamese garment sewing factory workshop, no workers, no people, "
                 "big sunny windows, pastel walls, long rows of colorful industrial sewing machines with "
                 "spools of thread, piles of colorful cloth and half-sewn shirts on the tables, clothing racks with hanging "
                 "garments, stacks of fabric rolls, fluorescent tube lights, not a classroom, no school desks",
    "mam_com": "Vietnamese family dining room in the evening, round tray on a low table full of food: bowls of rice, "
               "fried fish, vegetable soup, chopsticks, small stools around it, family altar and wall clock behind, "
               "warm yellow light",
    "van_phong": "modern office interior, desks with computer monitors, large glass windows with city skyline, potted plants, "
                 "grey carpet floor",
    "phong_tro": "small cozy rented room at night, single bed, wooden desk with glowing desk lamp, window with moon and "
                 "city lights, calendar on wall, wooden floor",
    "ngoai_duong": "Vietnamese street with small shop houses, shop signs, parked motorbikes, sidewalk, power lines, "
                   "sunny afternoon",
    "truong_hoc": "Vietnamese school classroom, rows of wooden desks and chairs, green chalkboard with chalk writing, "
                  "windows with sunlight and trees outside, posters on the wall",
    "benh_vien": "hospital ward room, white hospital bed with rails, IV drip stand, heart monitor, light blue walls, "
                 "window with curtains, clean tiled floor",
    "que": "Vietnamese countryside house front yard, old tiled-roof house, bamboo trees, haystack, chickens' coop, "
           "brick yard, rice fields and mountains in the distance",
    "nha_hang": "cozy Vietnamese restaurant interior, wooden tables with dishes and hot pot, red lanterns, menu board, "
                "warm lights",
    "quan_cafe": "trendy coffee shop interior, counter with espresso machine, wooden tables, hanging plants, "
                 "warm string lights, big glass window",
    "biet_thu": "luxurious villa living room, big crystal chandelier, white leather sofas, marble floor, grand staircase, "
                "tall windows with garden view",
    "cho": "busy Vietnamese wet market, stalls with vegetables, fruits and fish baskets, hanging lamps, tarp roofs",
    "cung_dien": "ancient Vietnamese royal palace hall, red lacquered wooden pillars with golden dragons, golden throne, "
                 "silk curtains, stone floor",
    "lang_co": "ancient Vietnamese village in the old days, wooden houses with thatched and tiled roofs, banyan tree, "
               "well, dirt road, lanterns",
    "rung": "deep forest with tall trees, ferns, misty light rays, winding dirt path",
    "nha_hoang": "abandoned haunted house interior at night, broken furniture covered with white cloth, cobwebs, "
                 "cracked walls, moonlight through a broken window, dusty floor, eerie blue mood",
}
AI_BG_DIR = "bg_ai3"  # bộ nền kiểu mô hình 3D tươi màu (bộ cũ bg_ai2 dùng tạm khi bộ mới chưa có)
AI_BG_STYLE_OLD = ("high quality 2D cartoon animation background art, flat vector style with soft cel shading, clean bold "
               "outlines, vibrant warm colors, rich lived-in details and props, depth with foreground and background, "
               "cinematic lighting, eye-level view, the floor fills the bottom third of the image, empty scene, "
               "no people, no characters, no text, no letters, no watermark")
AI_BG_STYLE = ("colorful stylized 3D cartoon diorama background, like a miniature clay and paper model, soft global "
               "illumination, bright vivid saturated colors, cheerful, when outdoors a bright blue sky with fluffy white "
               "clouds, simple rounded shapes, tilt-shift depth of field, eye-level view, the ground fills the bottom 40% "
               "of the image, empty scene, no people, no characters, no text, no letters, no watermark")
AI_BG_PHOTO_STYLE = ("realistic photo, shot on a smartphone, natural lighting, real Vietnamese location, everyday lived-in "
                     "details, slightly messy, eye-level view, the floor fills the bottom third of the image, empty scene, "
                     "no people, no text, no letters, no watermark")
AI_BG_VARIANTS = 3
AI_BG_PLACE_VER = {"xuong_may": 3, "mam_com": 2}  # tăng số khi đổi mô tả địa điểm -> tạo lại bộ nền
_ai_bg_budget = [2]  # số nền riêng theo từng cảnh được tạo mới trong một video (mỗi ảnh miễn phí mất ~45 giây)


def ai_bg_prefix(loc: str) -> str:
    v = AI_BG_PLACE_VER.get(loc, 1)
    return loc if v == 1 else f"{loc}.v{v}"
_last_pollinations = [0.0]


def ai_free_background(loc: str, log=print, place: str = "", photo: bool = False, force_new: bool = False):
    """Lấy nền AI: dùng lại ảnh đã lưu trong /assets/bg_ai, thiếu thì tạo mới qua Pollinations.

    place: mô tả riêng của cảnh (tiếng Anh) -> mỗi cảnh một nền khác nhau; trống thì theo bối cảnh chung.
    """
    import hashlib
    import urllib.parse

    folder = Path(ASSETS_DIR, "bg_ai_photo" if photo else AI_BG_DIR)
    if place:
        key = "p" + hashlib.md5(place.lower().encode()).hexdigest()[:10]
        have = sorted(folder.glob(f"{key}_*.png")) if folder.is_dir() else []
        if have:
            return fit_cover(Image.open(have[0]).convert("RGB"), W, H)
        loc_have = sorted(folder.glob(f"{ai_bg_prefix(loc)}_*.png")) if folder.is_dir() else []
        if loc_have and _ai_bg_budget[0] <= 0:  # đã tạo đủ nền mới cho video này: dùng bộ nền có sẵn
            return fit_cover(Image.open(random.choice(loc_have)).convert("RGB"), W, H)
        _ai_bg_budget[0] -= 1
        loc_file = key
    else:
        have = sorted(folder.glob(f"{ai_bg_prefix(loc)}_*.png")) if folder.is_dir() else []
        if not force_new and (len(have) >= AI_BG_VARIANTS or (have and random.random() < 0.6)):
            return fit_cover(Image.open(random.choice(have)).convert("RGB"), W, H)
        loc_file = ai_bg_prefix(loc)
    try:
        return _ai_bg_generate(loc, log, place, photo, folder, loc_file)
    except Exception:
        loc_have = sorted(folder.glob(f"{ai_bg_prefix(loc)}_*.png")) if folder.is_dir() else []
        old = Path(ASSETS_DIR, "bg_ai2")
        if not loc_have and not photo and old.is_dir():  # bộ nền mới chưa tạo xong: dùng bộ cũ
            loc_have = sorted(old.glob(f"{ai_bg_prefix(loc)}_*.png"))
        if loc_have and not force_new:  # hết lượt miễn phí: dùng nền đã có của địa điểm này
            log(f"Không tạo được nền mới cho {loc}, dùng nền 2D đã lưu")
            return fit_cover(Image.open(random.choice(loc_have)).convert("RGB"), W, H)
        raise


def _ai_bg_generate(loc, log, place, photo, folder, loc_file):
    import urllib.parse

    seed = random.randint(1, 10 ** 6)
    prompt = f"{place or AI_BG_PLACES.get(loc, loc)}, {AI_BG_PHOTO_STYLE if photo else AI_BG_STYLE}"
    url = ("https://image.pollinations.ai/prompt/" + urllib.parse.quote(prompt)
           + f"?width=1080&height=2016&seed={seed}&nologo=true&model=flux")
    wait = 47 - (time.time() - _last_pollinations[0])  # giới hạn miễn phí: 1 ảnh / 45 giây
    if wait > 0:
        time.sleep(wait)
    _last_pollinations[0] = time.time()
    r = requests.get(url, timeout=120)
    if not r.ok or not r.headers.get("content-type", "").startswith("image"):
        raise RuntimeError(f"Pollinations lỗi {r.status_code}: {r.text[:600]}")
    import io

    im = Image.open(io.BytesIO(r.content)).convert("RGB")
    im = im.resize((W, int(im.height * W / im.width)), Image.LANCZOS)
    im = im.crop((0, 0, W, min(H, im.height)))  # bỏ phần đáy (có thể có logo)
    im = fit_cover(im, W, H)
    folder.mkdir(parents=True, exist_ok=True)
    im.save(folder / f"{loc_file}_{seed}.png")
    try:
        assets_volume.commit()
    except Exception:
        pass
    log(f"Đã tạo nền AI mới cho {loc}")
    return im


def soften_background(im):
    """Làm nền hơi mờ và dịu màu để nhân vật nổi lên (giống chiều sâu máy quay)."""
    from PIL import ImageEnhance

    im = im.filter(ImageFilter.GaussianBlur(1.4))
    im = ImageEnhance.Color(im).enhance(1.18)  # tươi màu hơn
    im = ImageEnhance.Contrast(im).enhance(1.06)
    # tilt-shift: phần trên (xa) mờ hơn phần sàn (gần)
    far = im.filter(ImageFilter.GaussianBlur(5))
    mask = Image.linear_gradient("L").resize((W, H)).point(lambda v: max(0, 255 - int(v * 1.6)))
    return Image.composite(far, im, mask)


def load_char_png(emotion: str):
    """Nhân vật: /assets/chars/<emotion>.png, fallback /assets/chars/normal.png."""
    for name in (emotion, "normal"):
        p = Path(ASSETS_DIR) / "chars" / f"{name}.png"
        if p.exists():
            return Image.open(p).convert("RGBA")
    return None


CHAIR = (150, 95, 55)


def _limb(d, p0, p1, width, fill, ol):
    """Tay/chân bo tròn hai đầu, có viền."""
    r = width // 2
    d.line([p0, p1], fill=ol, width=width + 12)
    for p in (p0, p1):
        d.ellipse([p[0] - r - 6, p[1] - r - 6, p[0] + r + 6, p[1] + r + 6], fill=ol)
    d.line([p0, p1], fill=fill, width=width)
    for p in (p0, p1):
        d.ellipse([p[0] - r, p[1] - r, p[0] + r, p[1] + r], fill=fill)


def draw_lying(d, cx, base_y, emotion, mouth_open, setting, blink, look, info):
    """Nằm trên giường: vẽ nhân vật đứng ra lớp riêng, xoay ngang, đặt lên giường, đắp chăn."""
    ol = (30, 25, 25)
    canvas = d._image
    top_m = base_y - 230  # mặt đệm
    # Giường
    wood = (120, 75, 45)
    d.rounded_rectangle([cx - 470, top_m - 300, cx - 420, base_y], 20, fill=wood, outline=ol, width=6)
    d.rounded_rectangle([cx + 420, top_m - 120, cx + 470, base_y], 20, fill=wood, outline=ol, width=6)
    d.rounded_rectangle([cx - 440, top_m + 40, cx + 440, base_y - 50], 18, fill=(140, 90, 55), outline=ol, width=6)
    d.rounded_rectangle([cx - 440, top_m - 20, cx + 440, top_m + 70], 30, fill=(245, 245, 250), outline=ol, width=6)
    d.rounded_rectangle([cx - 425, top_m - 100, cx - 205, top_m + 10], 50, fill=(255, 255, 255), outline=ol, width=6)
    layer = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    draw_character(ImageDraw.Draw(layer), W // 2, H - 100, emotion, mouth_open, setting, blink, look)
    body = layer.crop(layer.getbbox()).rotate(90, expand=True, resample=Image.BICUBIC)
    k = 0.74
    body = body.resize((int(body.width * k), int(body.height * k)), Image.LANCZOS)
    x0, y0 = cx - 415, top_m + 20 - body.height
    canvas.paste(body, (x0, y0), body)
    # Chăn đắp từ cổ xuống chân (che cả tay), có kẻ sọc
    base_c = (look or {}).get("shirt", (90, 140, 210))
    bl = tuple(min(255, int(c * 0.45 + 255 * 0.55)) for c in base_c)
    dk = tuple(int(c * 0.82) for c in bl)
    bx0, by0, bx1, by1 = x0 + int(body.width * 0.42), y0 - 25, cx + 450, top_m + 85
    d.rounded_rectangle([bx0, by0, bx1, by1], 70, fill=bl, outline=ol, width=7)
    for xx in range(bx0 + 70, bx1 - 40, 90):
        d.line([xx, by0 + 12, xx, by1 - 12], fill=dk, width=14)
    d.rounded_rectangle([bx0 - 8, by0, bx0 + 60, by1], 30, fill=(255, 255, 255), outline=ol, width=6)  # mép chăn
    if info is not None:
        info["head_x"] = x0 + int(body.width * 0.2)
    return y0 - 40


def draw_character(d, cx: int, base_y: int, emotion: str, mouth_open: bool, setting: str, blink: bool = False,
                   look: dict = None, pose: str = "stand", step: float = 0.0, info: dict = None, gesture: int = 0):
    """Nhân vật 2D tối giản (chibi). base_y = vị trí bàn chân. look: màu áo/tóc, tóc dài, kính.

    pose: stand | sit (ngồi ghế) | lie (nằm giường) | walk (đi bộ, step -1..1 là nhịp bước chân).
    """
    if pose == "lie":
        return draw_lying(d, cx, base_y, emotion, mouth_open, setting, blink, look, info)
    act = {"phone_sit": "phone"}.get(pose, pose) if pose in ("write", "eat", "phone", "phone_sit") else ""
    if act:
        pose = "stand" if pose == "phone" else "sit"
    o = dict(OUTFIT.get(setting, OUTFIT["van_phong"]))
    look = look or {}
    for k in ("shirt", "pants", "accent"):
        if k in look:
            o[k] = look[k]
    hair = look.get("hair", HAIR)
    ol = (30, 25, 25)
    if pose == "sit":
        seat = base_y - 250
        d.rounded_rectangle([cx - 200, seat - 560, cx + 200, seat], 34, fill=CHAIR, outline=ol, width=7)  # lưng ghế
        for x in (cx - 190, cx + 160):
            d.rectangle([x, seat, x + 30, base_y], fill=tuple(int(c * 0.8) for c in CHAIR), outline=ol, width=5)
        d.rounded_rectangle([cx - 100, seat + 20, cx - 25, base_y], 30, fill=o["pants"], outline=ol, width=6)  # cẳng chân
        d.rounded_rectangle([cx + 25, seat + 20, cx + 100, base_y], 30, fill=o["pants"], outline=ol, width=6)
        d.ellipse([cx - 120, base_y - 40, cx - 15, base_y + 15], fill=ol)
        d.ellipse([cx + 15, base_y - 40, cx + 120, base_y + 15], fill=ol)
        d.rounded_rectangle([cx - 215, seat - 25, cx + 215, seat + 35], 16, fill=tuple(min(255, c + 30) for c in CHAIR),
                            outline=ol, width=6)  # mặt ghế
        top = seat + 30 - 390
    elif pose == "walk":
        hip_y, leg = base_y - 235, 245
        sw = math.radians(24) * step
        for s_, a_ in ((-1, sw), (1, -sw)):
            hx = cx + s_ * 50
            fx, fy = hx + leg * math.sin(a_), hip_y + leg * math.cos(a_)
            _limb(d, (hx, hip_y), (int(fx), int(fy)), 72, o["pants"], ol)
            d.ellipse([fx - 55, fy - 25, fx + 55, fy + 22], fill=ol)
        top = base_y - 620
    else:
        d.rounded_rectangle([cx - 95, base_y - 260, cx - 20, base_y], 30, fill=o["pants"], outline=ol, width=6)
        d.rounded_rectangle([cx + 20, base_y - 260, cx + 95, base_y], 30, fill=o["pants"], outline=ol, width=6)
        d.ellipse([cx - 115, base_y - 40, cx - 10, base_y + 15], fill=ol)
        d.ellipse([cx + 10, base_y - 40, cx + 115, base_y + 15], fill=ol)
        top = base_y - 620
    # Thân
    body_bottom = top + 390
    robe = look.get("robe")
    if robe and pose != "sit":  # cổ trang: áo dài tới gần mắt cá
        d.polygon([(cx - 160, body_bottom - 80), (cx + 160, body_bottom - 80), (cx + 195, base_y - 55),
                   (cx - 195, base_y - 55)], fill=o["shirt"], outline=ol)
    d.rounded_rectangle([cx - 165, top, cx + 165, body_bottom], 70, fill=o["shirt"], outline=ol, width=7)
    if pose == "sit":  # đùi hướng ra trước (đè lên mép áo)
        seat = base_y - 250
        d.rounded_rectangle([cx - 115, seat - 45, cx - 15, seat + 60], 45, fill=o["pants"], outline=ol, width=6)
        d.rounded_rectangle([cx + 15, seat - 45, cx + 115, seat + 60], 45, fill=o["pants"], outline=ol, width=6)
        if robe:
            d.rounded_rectangle([cx - 135, seat - 55, cx + 135, seat + 150], 40, fill=o["shirt"], outline=ol, width=6)
    if look.get("robe"):  # cổ trang: cổ áo giao lĩnh, thắt lưng
        d.line([cx - 70, top + 10, cx + 40, top + 190], fill=o["accent"], width=16)
        d.line([cx + 70, top + 10, cx - 10, top + 130], fill=o["accent"], width=16)
        d.rectangle([cx - 160, top + 250, cx + 160, top + 290], fill=o["accent"], outline=ol, width=5)
    elif setting in ("van_phong", "biet_thu"):  # cà vạt
        d.polygon([(cx - 22, top + 10), (cx + 22, top + 10), (cx + 30, top + 230), (cx, top + 270), (cx - 30, top + 230)],
                  fill=o["accent"], outline=ol)
    elif setting in ("xuong_may", "benh_vien"):  # thẻ tên
        d.rounded_rectangle([cx + 50, top + 80, cx + 130, top + 150], 10, fill=o["accent"], outline=ol, width=4)
    else:  # áo phông có họa tiết
        d.ellipse([cx - 50, top + 110, cx + 50, top + 210], fill=o["accent"], outline=ol, width=4)
    # Tay (theo cảm xúc)
    arm = dict(fill=SKIN, outline=ol, width=6)
    if act in ("write", "eat"):  # bàn phía trước
        ty = top + 300
        d.rounded_rectangle([cx - 330, ty, cx + 330, ty + 44], 12, fill=(196, 140, 90), outline=ol, width=6)
        for x in (cx - 300, cx + 270):
            d.rectangle([x, ty + 44, x + 30, base_y], fill=(160, 110, 70), outline=ol, width=5)
    if emotion == "shock":  # giơ hai tay lên má
        d.line([cx - 150, top + 60, cx - 225, top - 120], fill=o["shirt"], width=60)
        d.line([cx + 150, top + 60, cx + 225, top - 120], fill=o["shirt"], width=60)
        d.ellipse([cx - 268, top - 200, cx - 188, top - 120], **arm)
        d.ellipse([cx + 188, top - 200, cx + 268, top - 120], **arm)
    elif emotion == "angry":  # chống nạnh, khi nói thì chỉ tay
        d.line([cx - 160, top + 60, cx - 250, top + 220, cx - 160, top + 330], fill=o["shirt"], width=58, joint="curve")
        d.ellipse([cx - 200, top + 295, cx - 130, top + 365], **arm)
        if gesture:
            px_ = cx + (340 if gesture != 2 else 320)
            py_ = top + (70 if gesture != 2 else 10)
            d.line([cx + 155, top + 60, px_, py_], fill=o["shirt"], width=58)
            d.ellipse([px_ - 38, py_ - 38, px_ + 38, py_ + 38], **arm)
            d.rounded_rectangle([px_ + 20, py_ - 14, px_ + 95, py_ + 12], 12, **arm)  # ngón trỏ
        else:
            d.line([cx + 160, top + 60, cx + 250, top + 220, cx + 160, top + 330], fill=o["shirt"], width=58,
                   joint="curve")
            d.ellipse([cx + 130, top + 295, cx + 200, top + 365], **arm)
    elif act == "write":  # tay trái giữ sổ, tay phải cầm bút viết qua lại
        ty = top + 300
        d.polygon([(cx - 170, ty - 6), (cx + 150, ty - 6), (cx + 130, ty + 30), (cx - 190, ty + 30)],
                  fill=(255, 255, 250), outline=ol)
        d.line([cx - 10, ty - 4, cx - 20, ty + 28], fill=(180, 180, 190), width=4)
        for yy in (ty + 6, ty + 16):
            d.line([cx - 160, yy, cx - 40, yy], fill=(150, 170, 220), width=3)
        d.line([cx - 155, top + 60, cx - 215, top + 230, cx - 110, ty + 4], fill=o["shirt"], width=56, joint="curve")
        d.ellipse([cx - 146, ty - 30, cx - 74, ty + 34], **arm)
        hx_ = cx + 30 + int(55 * step)
        d.line([cx + 155, top + 60, cx + 215, top + 230, hx_, ty], fill=o["shirt"], width=56, joint="curve")
        d.line([hx_ + 10, ty + 8, hx_ + 55, ty - 75], fill=(40, 60, 160), width=12)  # bút
        d.ellipse([hx_ - 36, ty - 34, hx_ + 36, ty + 34], **arm)
    elif act == "eat":  # tay trái bưng bát, tay phải gắp đũa đưa lên miệng
        ty = top + 300
        bx, by = cx - 120, ty - 60
        d.line([cx - 155, top + 60, cx - 215, top + 230, bx, by + 50], fill=o["shirt"], width=56, joint="curve")
        d.chord([bx - 75, by - 50, bx + 75, by + 70], 0, 180, fill=(250, 250, 255), outline=ol, width=6)  # bát
        d.ellipse([bx - 72, by - 2, bx + 72, by + 22], fill=(255, 255, 255), outline=ol, width=4)  # cơm
        d.ellipse([bx - 36, by + 40, bx + 36, by + 100], **arm)
        k_ = (step + 1) / 2  # 0 = ở bát, 1 = lên miệng
        hx_, hy_ = int(cx + 40 - 60 * k_), int(by + 10 - 230 * k_)
        d.line([cx + 155, top + 60, cx + 230, top + 220, hx_, hy_], fill=o["shirt"], width=56, joint="curve")
        d.line([hx_ - 10, hy_, hx_ - 120, hy_ - 30 - 40 * (1 - k_)], fill=(140, 90, 40), width=8)  # đũa
        d.line([hx_ - 10, hy_ + 12, hx_ - 120, hy_ - 10 - 40 * (1 - k_)], fill=(140, 90, 40), width=8)
        d.ellipse([hx_ - 36, hy_ - 36, hx_ + 36, hy_ + 36], **arm)
    elif act == "phone":  # tay phải áp điện thoại lên tai (vẽ sau phần đầu), tay trái buông
        d.line([cx - 160, top + 60, cx - 200, top + 330], fill=o["shirt"], width=58)
        d.ellipse([cx - 240, top + 300, cx - 165, top + 375], **arm)
        d.line([cx + 155, top + 60, cx + 260, top + 200, cx + 215, top - 120], fill=o["shirt"], width=56,
               joint="curve")
    elif pose == "walk":  # vung tay ngược nhịp chân
        sw = math.radians(22) * step
        for s_, a_ in ((-1, -sw), (1, sw)):
            sx_, sy_ = cx + s_ * 160, top + 60
            hx, hy = sx_ + s_ * 35 + 260 * math.sin(a_), sy_ + 260 * math.cos(a_)
            d.line([sx_, sy_, int(hx), int(hy)], fill=o["shirt"], width=58)
            d.ellipse([hx - 37, hy - 37, hx + 37, hy + 37], **arm)
    else:
        droop = 20 if emotion == "sad" else 0
        for s_ in (-1, 1):
            g = "raise" if (gesture == 3 or (gesture == 1 and s_ > 0) or (gesture == 2 and s_ < 0)) else ""
            if g and gesture == 3:
                g = "open"
            if g == "raise":  # giơ tay giải thích
                pts = [cx + s_ * 155, top + 60, cx + s_ * 255, top + 215, cx + s_ * 290, top + 40]
                hand = (cx + s_ * 290, top + 40)
            elif g == "open":  # xoè hai tay
                pts = [cx + s_ * 155, top + 60, cx + s_ * 245, top + 230, cx + s_ * 330, top + 170]
                hand = (cx + s_ * 330, top + 170)
            elif pose == "sit":  # đặt trên đùi
                pts = [cx + s_ * 155, top + 60, cx + s_ * 175, top + 250, cx + s_ * 90, top + 345 + droop]
                hand = (cx + s_ * 90, top + 346 + droop)
            else:  # buông xuôi
                pts = [cx + s_ * 160, top + 60, cx + s_ * 200, top + 330 + droop]
                hand = (cx + s_ * 202, top + 338 + droop)
            d.line(pts, fill=o["shirt"], width=57, joint="curve")
            d.ellipse([hand[0] - 37, hand[1] - 37, hand[0] + 37, hand[1] + 37], **arm)
    # Đầu
    hr = 190
    hcy = top - hr + 40
    if look.get("long_hair"):  # tóc dài phía sau
        d.rounded_rectangle([cx - hr - 18, hcy - 40, cx + hr + 18, hcy + hr + 40], 110, fill=hair)
    d.rectangle([cx - 40, top - 20, cx + 40, top + 30], fill=SKIN, outline=ol, width=5)
    d.ellipse([cx - hr - 22, hcy - 30, cx - hr + 40, hcy + 50], fill=SKIN, outline=ol, width=6)  # tai
    d.ellipse([cx + hr - 40, hcy - 30, cx + hr + 22, hcy + 50], fill=SKIN, outline=ol, width=6)
    face_fill = {"angry": (255, 190, 160), "sad": (235, 215, 200)}.get(emotion, SKIN)
    d.ellipse([cx - hr, hcy - hr, cx + hr, hcy + hr], fill=face_fill, outline=ol, width=7)
    # Tóc
    d.chord([cx - hr - 6, hcy - hr - 14, cx + hr + 6, hcy + hr - 60], 180, 360, fill=hair)
    d.polygon([(cx - hr + 10, hcy - 70), (cx - 60, hcy - 150), (cx + 30, hcy - 80), (cx + 80, hcy - 150),
               (cx + hr - 10, hcy - 70), (cx + hr, hcy - 100), (cx - hr, hcy - 100)], fill=hair)
    if look.get("robe"):  # búi tóc cổ trang
        d.ellipse([cx - 60, hcy - hr - 75, cx + 60, hcy - hr + 25], fill=hair, outline=ol, width=5)
        if look.get("long_hair"):
            d.line([cx - 95, hcy - hr - 10, cx + 95, hcy - hr - 50], fill=(210, 170, 60), width=9)  # trâm
        else:
            d.rectangle([cx - 30, hcy - hr - 85, cx + 30, hcy - hr - 60], fill=(210, 170, 60), outline=ol, width=3)
    # Mắt + lông mày + miệng
    ex, ey = 72, hcy + 10
    if emotion == "shock":
        for s in (-1, 1):
            d.ellipse([cx + s * ex - 42, ey - 42, cx + s * ex + 42, ey + 42], fill=(255, 255, 255), outline=ol, width=6)
            d.ellipse([cx + s * ex - 12, ey - 12, cx + s * ex + 12, ey + 12], fill=ol)
            d.line([cx + s * ex - 35, ey - 85, cx + s * ex + 35, ey - 95], fill=ol, width=10)
        mh = 70 if mouth_open else 50
        d.ellipse([cx - 32, hcy + 85, cx + 32, hcy + 85 + mh], fill=(120, 30, 40), outline=ol, width=6)
    elif emotion == "angry":
        for s in (-1, 1):
            if blink:
                d.line([cx + s * ex - 24, ey + 6, cx + s * ex + 24, ey + 6], fill=ol, width=9)
            else:
                d.ellipse([cx + s * ex - 22, ey - 14, cx + s * ex + 22, ey + 22], fill=ol)
            d.line([cx + s * (ex + 45), ey - 65, cx + s * (ex - 30), ey - 30], fill=ol, width=14)
        if mouth_open:
            d.rounded_rectangle([cx - 60, hcy + 90, cx + 60, hcy + 140], 14, fill=(120, 30, 40), outline=ol, width=6)
            d.line([cx - 55, hcy + 105, cx + 55, hcy + 105], fill=(255, 255, 255), width=10)
        else:
            d.arc([cx - 60, hcy + 100, cx + 60, hcy + 170], 200, 340, fill=ol, width=10)
        d.ellipse([cx - 150, hcy + 40, cx - 90, hcy + 80], fill=(240, 110, 100))
        d.ellipse([cx + 90, hcy + 40, cx + 150, hcy + 80], fill=(240, 110, 100))
        vx, vy = cx + 110, hcy - 110  # dấu "nổi gân"
        for a, b in (((-20, -5), (-5, -20)), ((5, -20), (20, -5)), ((20, 5), (5, 20)), ((-5, 20), (-20, 5))):
            d.line([vx + a[0], vy + a[1], vx + b[0], vy + b[1]], fill=(220, 30, 40), width=9)
    elif emotion == "sad":
        for s in (-1, 1):
            d.arc([cx + s * ex - 28, ey - 10, cx + s * ex + 28, ey + 30], 200, 340, fill=ol, width=9)
            d.line([cx + s * (ex - 35), ey - 60, cx + s * (ex + 40), ey - 40], fill=ol, width=10)
        if mouth_open:
            d.ellipse([cx - 35, hcy + 100, cx + 35, hcy + 145], fill=(120, 30, 40), outline=ol, width=6)
        else:
            d.arc([cx - 50, hcy + 110, cx + 50, hcy + 170], 200, 340, fill=ol, width=9)
        d.ellipse([cx + ex - 12, ey + 40, cx + ex + 18, ey + 95], fill=(110, 180, 245), outline=(60, 120, 200), width=3)
        d.ellipse([cx - ex - 18, ey + 55, cx - ex + 10, ey + 105], fill=(110, 180, 245), outline=(60, 120, 200), width=3)
    else:
        for s in (-1, 1):
            if blink:
                d.arc([cx + s * ex - 24, ey - 14, cx + s * ex + 24, ey + 18], 20, 160, fill=ol, width=9)
            else:
                d.ellipse([cx + s * ex - 20, ey - 22, cx + s * ex + 20, ey + 22], fill=ol)
                d.ellipse([cx + s * ex - 8, ey - 14, cx + s * ex + 4, ey - 2], fill=(255, 255, 255))
            d.arc([cx + s * ex - 35, ey - 75, cx + s * ex + 35, ey - 35], 200, 340, fill=ol, width=9)
        if mouth_open:
            d.chord([cx - 50, hcy + 70, cx + 50, hcy + 150], 0, 180, fill=(120, 30, 40), outline=ol, width=6)
        else:
            d.arc([cx - 50, hcy + 60, cx + 50, hcy + 130], 20, 160, fill=ol, width=9)
        d.ellipse([cx - 145, hcy + 40, cx - 95, hcy + 70], fill=(255, 170, 160))
        d.ellipse([cx + 95, hcy + 40, cx + 145, hcy + 70], fill=(255, 170, 160))
    if act == "phone":
        px_, py_ = cx + 200, hcy - 10
        d.rounded_rectangle([px_ - 30, py_ - 75, px_ + 30, py_ + 55], 12, fill=(40, 40, 50), outline=ol, width=5)
        d.ellipse([px_ + 5, py_ - 20, px_ + 75, py_ + 50], **arm)
    if look.get("glasses"):
        for sx_ in (-1, 1):
            d.rounded_rectangle([cx + sx_ * 72 - 46, hcy - 30, cx + sx_ * 72 + 46, hcy + 46], 14, outline=ol, width=8)
        d.line([cx - 26, hcy + 4, cx + 26, hcy + 4], fill=ol, width=8)
    return hcy - hr  # đỉnh đầu


def stroke_text(d, xy, text, font, fill, stroke, anchor="la"):
    d.text(xy, text, font=font, fill=fill, stroke_width=stroke, stroke_fill=(0, 0, 0), anchor=anchor)


def wrap_text(d, text: str, font, max_w: int):
    words, lines, cur = text.split(), [], ""
    for w in words:
        test = f"{cur} {w}".strip()
        if d.textlength(test, font=font) <= max_w or not cur:
            cur = test
        else:
            lines.append(cur)
            cur = w
    if cur:
        lines.append(cur)
    return lines


# ---------------------------------------------------------------------------
# Phụ đề karaoke (từng chữ sáng lên theo giọng đọc)
# ---------------------------------------------------------------------------

def _norm(s: str) -> str:
    return re.sub(r"[^\w]", "", s.lower())


def align_words(voice_text: str, words: list, duration: float) -> list:
    """Gắn mốc thời gian của edge-tts với chữ gốc (giữ dấu câu). Không có mốc thì chia đều."""
    tokens = voice_text.split()
    if not words:
        step = duration / max(1, len(tokens))
        return [{"text": t, "start": i * step, "end": (i + 1) * step} for i, t in enumerate(tokens)]
    out, ti = [], 0
    for w in words:
        target, disp = _norm(w["text"]), None
        for j in range(ti, min(ti + 4, len(tokens))):
            for k in range(1, 4):  # một mốc có thể gồm nhiều âm tiết
                if j + k <= len(tokens) and _norm("".join(tokens[j:j + k])) == target:
                    disp, ti = " ".join(tokens[j:j + k]), j + k
                    break
            if disp:
                break
        out.append({"text": disp or w["text"], "start": w["start"], "end": w["end"]})
    return out


def audio_envelope(path: str, hop: float = 0.01) -> list:
    """Độ lớn âm thanh mỗi 10ms (0..1), dùng để nhép miệng và căn phụ đề theo tiếng thật."""
    sr = 8000
    raw = subprocess.run(["ffmpeg", "-v", "error", "-i", path, "-ac", "1", "-ar", str(sr), "-f", "s16le", "-"],
                         capture_output=True, check=True).stdout
    import numpy as np

    a, n = np.frombuffer(raw[: len(raw) // 2 * 2], np.int16).astype(np.float64) ** 2, int(sr * hop)
    starts = np.arange(0, len(a), n)
    env = np.sqrt(np.add.reduceat(a, starts) / np.diff(np.append(starts, len(a)))).tolist() if len(a) else []
    ref = sorted(env)[int(len(env) * 0.95)] if env else 1.0
    ref = ref or 1.0
    return [min(1.0, e / ref) for e in env]


def voiced_mask(env: list, thr: float = 0.12, min_gap: int = 6) -> list:
    v = [e > thr for e in env]
    # lấp khoảng lặng rất ngắn (giữa các âm tiết) để không bị nháy
    i = 0
    while i < len(v):
        if not v[i]:
            j = i
            while j < len(v) and not v[j]:
                j += 1
            if 0 < i and j < len(v) and j - i < min_gap:
                for k in range(i, j):
                    v[k] = True
            i = j
        else:
            i += 1
    return v


def match_phrases(phrases: list, segs: list) -> list:
    """Ghép các cụm chữ (tách theo dấu câu) với các đoạn có tiếng (tách theo chỗ nghỉ), sao cho độ dài từng nhóm hợp nhau nhất.
    Giọng đọc có lúc nghỉ giữa cụm, có lúc đọc lướt qua dấu phẩy, nên một cụm có thể ứng với vài đoạn và ngược lại."""
    def size(toks):
        return sum(len(re.findall(r"\w+", t)) + (1 if re.search(r"\d\d", t) else 0) or 1 for t in toks)

    rate = sum(b - a for a, b in segs) / max(1, sum(size(p) for p in phrases))
    n, m = len(phrases), len(segs)
    best = {(0, 0): (0.0, None)}
    for i in range(n + 1):
        for j in range(m + 1):
            if (i, j) not in best:
                continue
            base = best[i, j][0]
            for di, dj in [(1, k) for k in range(1, 7)] + [(k, 1) for k in range(2, 7)] + [(2, 2), (2, 3), (3, 2)]:
                if i + di > n or j + dj > m:
                    continue
                want = rate * sum(size(p) for p in phrases[i:i + di])
                got = sum(b - a for a, b in segs[j:j + dj])
                cost = base + abs(got - want) / (want + 20) ** .5 + .6 * (di - 1)
                if j + dj < m:  # chỗ nghỉ giữa hai nhóm càng dài càng đúng là dấu câu
                    cost -= min(80, segs[j + dj][0] - segs[j + dj - 1][1]) / 25
                if (i + di, j + dj) not in best or cost < best[i + di, j + dj][0]:
                    best[i + di, j + dj] = (cost, (i, j))
    if (n, m) not in best:
        return [([t for p in phrases for t in p], segs)]
    out, at = [], (n, m)
    while at != (0, 0):
        i, j = best[at][1]
        out.append(([t for p in phrases[i:at[0]] for t in p], segs[j:at[1]]))
        at = (i, j)
    return out[::-1]


def words_from_audio(voice_text: str, env: list, hop: float = 0.01) -> list:
    """Căn từng chữ theo phần có tiếng nói thật: chữ chỉ chạy khi đang đọc, dừng khi ngắt nghỉ."""
    tokens = voice_text.split()
    if not tokens:
        return []
    v = voiced_mask(env)
    voiced_idx = [i for i, x in enumerate(v) if x]
    if not voiced_idx:
        dur = len(env) * hop
        step = dur / len(tokens)
        return [{"text": t, "start": i * step, "end": (i + 1) * step} for i, t in enumerate(tokens)]
    # Chia các đoạn có tiếng (tách bởi khoảng lặng trên 0.12s)
    segs, s0, prev = [], voiced_idx[0], voiced_idx[0]
    for i in voiced_idx[1:]:
        if i - prev > 12:
            segs.append((s0, prev + 1))
            s0 = i
        prev = i
    segs.append((s0, prev + 1))
    # Tách cụm theo dấu câu rồi ghép với đoạn có tiếng
    phrases, cur = [], []
    for t in tokens:
        cur.append(t)
        if re.search(r"[,.!?…;:]$", t):
            phrases.append(cur)
            cur = []
    if cur:
        phrases.append(cur)
    out = []
    for toks, sgs in match_phrases(phrases, segs):
        frames = [f for a, b in sgs for f in range(a, b)]
        weights = [len(_norm(t)) + 2 for t in toks]
        total = sum(weights)
        acc = 0
        for t, w in zip(toks, weights):
            i0 = frames[min(len(frames) - 1, int(acc / total * len(frames)))]
            acc += w
            i1 = frames[min(len(frames) - 1, max(0, int(acc / total * len(frames)) - 1))]
            out.append({"text": t, "start": i0 * hop, "end": (i1 + 1) * hop})
    return out


def pick_words(voice_text: str, raw_words: list, env: list, duration: float) -> list:
    """Ưu tiên mốc từng chữ của edge-tts nếu đủ tin cậy, ngược lại căn theo tiếng thật."""
    n_tok = len(voice_text.split())
    if raw_words and len(raw_words) >= 0.6 * n_tok and raw_words[-1]["end"] <= duration + 0.5:
        return align_words(voice_text, raw_words, duration)
    return words_from_audio(voice_text, env)


def chunk_words(words: list, max_words: int = 3, max_chars: int = 16) -> list:
    chunks, cur = [], []
    for w in words:
        cur.append(w)
        txt = " ".join(x["text"] for x in cur)
        if len(cur) >= max_words or len(txt) >= max_chars or re.search(r"[.!?…,;:]$", w["text"]):
            chunks.append(cur)
            cur = []
    if cur:
        chunks.append(cur)
    return chunks


def zoom_box(img, x0: float, y0: float, cw: float, ch: float):
    """Phóng vùng (x0, y0, cw, ch) lên đầy khung. OpenCV nhanh hơn Pillow nhiều lần; chưa cài thì dùng Pillow."""
    if cv2 is None:
        return img.resize((W, H), Image.BILINEAR, box=(x0, y0, x0 + cw, y0 + ch))
    kx, ky = cw / W, ch / H
    m = np.array([[kx, 0, x0 + (kx - 1) / 2], [0, ky, y0 + (ky - 1) / 2]], dtype=np.float64)
    return Image.fromarray(cv2.warpAffine(np.asarray(img), m, (W, H), flags=cv2.INTER_LINEAR | cv2.WARP_INVERSE_MAP,
                                          borderMode=cv2.BORDER_REPLICATE))


def fast_blur(img, radius: float):
    """Làm nhoè cả khung. Nhoè mạnh thì làm trên ảnh thu nhỏ 1/4, mắt không phân biệt được."""
    if cv2 is None:
        return img.filter(ImageFilter.GaussianBlur(radius))
    a = np.asarray(img)
    if radius < 6:
        return Image.fromarray(cv2.GaussianBlur(a, (0, 0), radius))
    small = cv2.resize(a, (W // 4, H // 4), interpolation=cv2.INTER_AREA)
    return Image.fromarray(cv2.resize(cv2.GaussianBlur(small, (0, 0), radius / 4), (W, H), interpolation=cv2.INTER_LINEAR))


def ease_out_back(k: float) -> float:
    c1, c3 = 1.70158, 2.70158
    return 1 + c3 * (k - 1) ** 3 + c1 * (k - 1) ** 2


def ease_in_out(k: float) -> float:
    return 0.5 - 0.5 * math.cos(math.pi * max(0.0, min(1.0, k)))


# ---------------------------------------------------------------------------
# Dựng cảnh động: camera zoom/lia, nhân vật thở + chớp mắt + nhép miệng,
# chữ nổi bật nảy lên, phụ đề karaoke, hiệu ứng cảm xúc
# ---------------------------------------------------------------------------

SUB_Y0, SUB_Y1 = 1130, 1370  # phụ đề ngắn ở giữa màn hình (kiểu video kể chuyện TikTok)
SHOT_SCALE = {"wide": 1.0, "medium": 1.3, "close": 1.75}
CHAR_SCALE = 0.8
HILITE = (255, 214, 0)


# Sự việc / âm thanh nhắc trong lời kể -> hiện đồ vật + chữ tượng thanh + tiếng hiệu ứng đúng lúc đọc tới
EVENTS = {
    "knock": {"words": ("gõ cửa", "tiếng gõ", "cốc cốc", "cộc cộc", "đập cửa"), "text": "CỘC CỘC!", "icon": "door",
              "shake": 6},
    "ring": {"words": ("chuông điện thoại", "điện thoại reo", "điện thoại đổ chuông", "có cuộc gọi", "gọi đến",
                       "reng reng"), "text": "RENG RENG!", "icon": "phone", "shake": 0},
    "message": {"words": ("tin nhắn", "nhắn tin", "nhận được tin", "thông báo"), "text": "TING!", "icon": "message",
                "shake": 0},
    "doorbell": {"words": ("bấm chuông", "chuông cửa", "kính coong"), "text": "KÍNH COONG!", "icon": "door", "shake": 0},
    "slap": {"words": ("cái tát", "tát ", "tát vào", "bạt tai"), "text": "BỐP!", "icon": "hand", "shake": 16, "flash": True},
    "bang": {"words": ("đập bàn", "đập mạnh", "đấm vào", "ném mạnh"), "text": "RẦM!", "icon": "bang", "shake": 18},
    "slam": {"words": ("đóng sầm", "sập cửa", "đạp cửa", "cửa đóng sầm"), "text": "RẦM!", "icon": "door", "shake": 18},
    "shatter": {"words": ("vỡ tan", "đập vỡ", "vỡ kính", "rơi vỡ", "choang", "xoảng"), "text": "XOẢNG!", "icon": "glass",
                "shake": 10},
    "thunder": {"words": ("sấm", "sét đánh", "tia chớp"), "text": "ẦM ẦM!", "icon": "bolt", "shake": 14, "flash": True},
    "rain": {"words": ("trời mưa", "cơn mưa", "mưa to", "mưa tầm tã", "dưới mưa"), "text": "ÀO ÀO...", "icon": "rain",
             "shake": 0},
    "money": {"words": ("tiền lương", "phong bì", "cọc tiền", "xấp tiền", "chuyển khoản", "tiền thưởng", "trăm triệu",
                        "tỷ đồng"), "text": "TING TING!", "icon": "money", "shake": 0},
    "steps": {"words": ("tiếng bước chân", "bước chân"), "text": "CỘP... CỘP...", "icon": "steps", "shake": 0},
    "scream": {"words": ("hét lên", "la lên", "thét lên", "gào lên", "tiếng hét"), "text": "Á Á Á!", "icon": "bang",
               "shake": 14},
    "laugh": {"words": ("cười phá lên", "cười lớn", "cười ha hả", "cười khẩy"), "text": "HA HA HA!", "icon": "", "shake": 0},
}
EVENT_SHOW = 1.1  # giây chèn cảnh cận đồ vật


def detect_events(scene: dict) -> list:
    """[(chỉ số chữ trong voice_text, loại sự việc)] theo thứ tự xuất hiện trong lời kể."""
    text = scene.get("voice_text", "")
    padded = f" {text.lower()} "
    found = []
    for ev in scene.get("events") or []:  # kịch bản ghi rõ: {"at": cụm từ, "type": ...}
        if isinstance(ev, dict) and ev.get("type") in EVENTS:
            pos = padded.find(str(ev.get("at") or "").lower()) if ev.get("at") else 1
            if pos >= 0:
                found.append((len(text[:max(0, pos - 1)].split()), ev["type"]))
    for key, ev in EVENTS.items():
        for w in ev["words"]:
            start = 0
            while (pos := padded.find(w, start)) >= 0:
                before = padded[max(0, pos - 8):pos]
                if not any(n in before for n in ("không ", "chưa ", "chẳng ")):
                    found.append((len(text[:max(0, pos - 1)].split()), key))
                start = pos + len(w)
    found.sort()
    out = []
    for wi, key in found:  # mỗi loại chỉ 1 lần, các sự việc cách nhau ít nhất 2 chữ
        if any(k == key for _, k in out) or (out and wi - out[-1][0] < 2):
            continue
        out.append((wi, key))
    return out[:3]


def draw_event_icon(kind: str, size: int = 300):
    """Đồ vật minh hoạ sự việc (RGBA)."""
    im = Image.new("RGBA", (size, size), (0, 0, 0, 0))
    d = ImageDraw.Draw(im)
    ol = (30, 25, 25)
    c = size // 2
    if kind == "door":
        d.rounded_rectangle([c - 90, 20, c + 90, size - 15], 12, fill=(150, 95, 55), outline=ol, width=8)
        d.rounded_rectangle([c - 65, 45, c + 65, 135], 8, outline=(110, 65, 35), width=7)
        d.rounded_rectangle([c - 65, 155, c + 65, size - 40], 8, outline=(110, 65, 35), width=7)
        d.ellipse([c + 45, 145, c + 75, 175], fill=(240, 200, 80), outline=ol, width=4)
    elif kind in ("phone", "message"):
        d.rounded_rectangle([c - 75, 20, c + 75, size - 20], 26, fill=(40, 40, 50), outline=ol, width=8)
        d.rounded_rectangle([c - 58, 50, c + 58, size - 55], 10, fill=(120, 200, 255))
        if kind == "message":
            d.rounded_rectangle([c - 50, 80, c + 50, 150], 18, fill=(255, 255, 255))
            for i in range(3):
                d.ellipse([c - 32 + i * 25, 105, c - 16 + i * 25, 121], fill=(80, 90, 110))
            d.ellipse([c + 40, 30, c + 90, 80], fill=(240, 50, 60), outline=ol, width=4)
        else:
            d.ellipse([c - 30, 110, c + 30, 170], fill=(60, 200, 110))
            for k in (1, -1):  # vạch rung
                for j in range(3):
                    x = c + k * (95 + j * 14)
                    d.line([x, 90 + j * 10, x, 200 - j * 10], fill=(255, 220, 60), width=8)
    elif kind == "money":
        for i in range(4):
            y = size - 80 - i * 34
            d.rounded_rectangle([c - 110 + i * 6, y, c + 110 + i * 6, y + 70], 10, fill=(90, 190, 110), outline=ol, width=6)
            d.ellipse([c - 22 + i * 6, y + 12, c + 22 + i * 6, y + 56], outline=(40, 120, 60), width=6)
    elif kind == "glass":
        for (x0, y0, x1, y1, x2, y2) in ((c - 100, 60, c - 20, 40, c - 60, 150), (c + 10, 30, c + 110, 80, c + 30, 140),
                                         (c - 80, 170, c + 10, 160, c - 30, 260), (c + 30, 170, c + 120, 200, c + 50, 250)):
            d.polygon([(x0, y0), (x1, y1), (x2, y2)], fill=(190, 230, 255), outline=(60, 120, 180))
    elif kind == "bolt":
        d.polygon([(c + 30, 10), (c - 70, 160), (c - 5, 160), (c - 40, size - 10), (c + 80, 120), (c + 15, 120),
                   (c + 60, 10)], fill=(255, 220, 40), outline=ol)
    elif kind == "rain":
        d.ellipse([c - 110, 40, c + 30, 140], fill=(160, 170, 190), outline=ol, width=6)
        d.ellipse([c - 40, 20, c + 110, 140], fill=(170, 180, 200), outline=ol, width=6)
        for i in range(6):
            x = c - 90 + i * 36
            d.line([x, 160, x - 18, 230], fill=(90, 160, 255), width=9)
    elif kind == "steps":
        for i, (x, y) in enumerate(((c - 70, 200), (c + 20, 130), (c - 60, 60))):
            d.ellipse([x, y, x + 55, y + 85], fill=(60, 55, 60))
            d.ellipse([x + 8, y + 90, x + 47, y + 120], fill=(60, 55, 60))
    elif kind == "hand":
        d.ellipse([c - 80, 60, c + 80, 240], fill=(255, 214, 176), outline=ol, width=7)
        for i in range(4):
            d.rounded_rectangle([c - 80 + i * 42, 10, c - 50 + i * 42, 120], 15, fill=(255, 214, 176), outline=ol, width=6)
    elif kind == "bang":
        pts = []
        for i in range(16):
            r = (c - 10) if i % 2 == 0 else c * 0.55
            a = math.pi * 2 * i / 16
            pts.append((c + r * math.cos(a), c + r * math.sin(a)))
        d.polygon(pts, fill=(255, 210, 40), outline=ol)
        d.polygon([(x * 0.6 + c * 0.4, y * 0.6 + c * 0.4) for x, y in pts], fill=(255, 120, 40))
    return im


def sfx_for(kind: str, sr=None):
    """Tiếng hiệu ứng tổng hợp bằng code (không bản quyền)."""
    import numpy as np

    sr = sr or MUSIC_SR

    def knock_hit(vol=1.0):
        n = int(0.12 * sr)
        t = np.arange(n) / sr
        y = np.sin(2 * np.pi * 170 * t) * np.exp(-t * 45) + 0.6 * _noise(n, 12, 3) * np.exp(-t * 60)
        return vol * y

    def place(parts, total):
        y = np.zeros(int(total * sr))
        for at, sig in parts:
            i = int(at * sr)
            y[i:i + len(sig)] += sig[: len(y) - i]
        return y

    if kind == "knock":
        y = place([(0, knock_hit()), (0.17, knock_hit(0.9)), (0.34, knock_hit()),
                   (0.75, knock_hit()), (0.92, knock_hit(0.9))], 1.3)
    elif kind == "doorbell":
        y = place([(0, _tone(_midi(76), 0.9, sr, (1.0, 0.3), decay=2.5)),
                   (0.45, _tone(_midi(72), 1.2, sr, (1.0, 0.3), decay=2.0))], 1.8)
    elif kind == "ring":
        t = np.arange(int(0.45 * sr)) / sr
        burst = (np.sin(2 * np.pi * 1400 * t) + np.sin(2 * np.pi * 1750 * t)) * (np.sin(2 * np.pi * 20 * t) > 0) * 0.35
        y = place([(0, burst), (0.7, burst)], 1.4)
    elif kind in ("message", "money"):
        ding = _tone(_midi(88), 0.7, sr, (1.0, 0.25), decay=5) + 0.5 * _tone(_midi(95), 0.7, sr, (1.0,), decay=6)
        parts = [(0, ding)] + ([(0.18, ding * 0.8)] if kind == "money" else [])
        y = place(parts, 1.0) * 0.5
    elif kind in ("slap",):
        n = int(0.25 * sr)
        t = np.arange(n) / sr
        y = _noise(n, 2, 5) * np.exp(-t * 35) * 1.2
    elif kind in ("bang", "slam"):
        n = int(0.9 * sr)
        t = np.arange(n) / sr
        y = np.sin(2 * np.pi * np.cumsum(45 + 80 * np.exp(-t * 30)) / sr) * np.exp(-t * 6)
        y += 0.7 * _noise(n, 20, 9) * np.exp(-t * 20)
    elif kind == "shatter":
        n = int(1.0 * sr)
        t = np.arange(n) / sr
        y = _noise(n, 1, 11) * np.exp(-t * 7) * 0.6
        for k in range(10):
            y += place([(0.03 * k + 0.05, _tone(2500 + 300 * k, 0.3, sr, (1.0,), decay=18) * 0.25)], 1.0)
    elif kind == "thunder":
        n = int(2.5 * sr)
        t = np.arange(n) / sr
        y = _noise(n, 300, 13) * 18 * (np.exp(-t * 1.5)) + _noise(n, 3, 14) * np.exp(-t * 25) * 0.8
    elif kind == "rain":
        n = int(3.0 * sr)
        t = np.arange(n) / sr
        y = _noise(n, 3, 15) * 0.25 * np.minimum(1, t / 0.5) * np.minimum(1, (3.0 - t) / 0.8)
    elif kind == "steps":
        y = place([(i * 0.45, knock_hit(0.6) * 0.8) for i in range(4)], 2.0)
    elif kind == "scream":
        n = int(0.8 * sr)
        t = np.arange(n) / sr
        f = 900 + 200 * np.sin(2 * np.pi * 7 * t)
        y = np.sin(2 * np.pi * np.cumsum(f) / sr) * np.exp(-t * 2.5) * 0.25
    else:
        return None
    return 0.8 * y / (np.abs(y).max() + 1e-9)


WALK_FRAMES = 8
GESTURE_SEQ = (1, 0, 3, 2, 0, 1, 3)  # đổi cử chỉ tay mỗi ~0.85 giây khi đang nói
WALK_STEPS_PER_SEC = 1.8
WALK_DIST = 420  # quãng đường đi vào chỗ đứng (px)


def ease_out_cubic(x: float) -> float:
    x = min(1.0, max(0.0, x))
    return 1 - (1 - x) ** 3


def get_puppet(aiset):
    """Nhân vật có khớp xương dựng từ bộ ảnh, giữ lại để các câu sau dùng tiếp. None: dùng cách cũ (ảnh đứng yên)."""
    if not aiset or puppet is None or os.environ.get("NO_PUPPET"):
        return None
    with _puppet_lock:
        if "_puppet" not in aiset:
            try:
                aiset["_puppet"] = puppet.Puppet({k: v for k, v in aiset.items() if not k.startswith("_")})
            except Exception as e:
                print(f"Không gắn được khớp xương: {type(e).__name__}: {str(e)[:120]}")
                aiset["_puppet"] = None
        return aiset["_puppet"]


_puppet_lock = threading.Lock()


class SceneRenderer:
    def __init__(self, bg, setting, scene, idx, total, char_tag, words, duration, char_png=None, env=None, photo=None,
                 cast=None):
        self.env = env or []
        self.photo = photo is not None
        self.setting, self.scene, self.idx, self.total = setting, scene, idx, total
        self.emotion = scene["emotion"]
        self.duration = duration
        self.words = words
        self.chunks = chunk_words(words) or [[{"text": "", "start": 0, "end": duration}]]
        self.cam = "in" if self.emotion in ("shock", "angry") else ("in", "left", "out", "right")[idx % 4]
        cast = cast or [{"name": "main", "tag": char_tag, "look": None, "speaking": False, "emotion": self.emotion}]
        self.dialogue = any(a["speaking"] for a in cast)
        # Cỡ cảnh: mở bằng toàn/trung cảnh, giữa cảnh máy quay đẩy mượt vào người đang nói (hoặc nhân vật chính)
        strong = self.emotion in ("shock", "angry")
        if photo is not None:
            self.shot_a = self.shot_b = "wide"
        elif self.dialogue:
            self.shot_a = "wide" if len(cast) > 1 else "medium"
            self.shot_b = "close" if strong or len(cast) > 1 else "medium"
        else:
            self.shot_a = ("wide", "medium")[idx % 2]
            self.shot_b = "close" if strong else self.shot_a
        self.t_sw = max(1.0, min(duration - 1.0, duration * 0.42))
        for ch in self.chunks:  # đổi cỡ cảnh đúng lúc bắt đầu một cụm lời
            if ch[0]["start"] >= duration * 0.35:
                self.t_sw = max(0.8, min(duration - 0.8, ch[0]["start"] - 0.1))
                break
        if duration < 2.6:
            self.shot_b = self.shot_a
        self.shot = self.shot_a
        self.rng = random.Random(idx * 97 + 13)
        self.events = []  # (giây, loại, ảnh đồ vật, ảnh chữ)
        for wi, kind in scene.get("event_marks") or []:
            te = words[min(wi, len(words) - 1)]["start"] if words else duration * wi / max(
                1, len(scene.get("voice_text", "").split()))
            ev = EVENTS[kind]
            icon = draw_event_icon(ev["icon"]) if ev["icon"] else None
            f = load_font(92)
            tw = int(ImageDraw.Draw(Image.new("RGB", (1, 1))).textlength(ev["text"], font=f))
            txt = Image.new("RGBA", (tw + 40, 130), (0, 0, 0, 0))
            ImageDraw.Draw(txt).text((20, 10), ev["text"], font=f, fill=(255, 230, 60), stroke_width=9,
                                     stroke_fill=(20, 15, 15))
            txt = txt.rotate(6 if len(self.events) % 2 == 0 else -6, resample=Image.BICUBIC, expand=True)
            if icon is not None:  # cảnh chèn cận đồ vật: phóng to + viền trắng kiểu hình dán
                icon = icon.resize((660, 660), Image.LANCZOS)
                icon, _ = sticker_outline(icon, 12)
            self.events.append((max(0.0, te - 0.05), kind, icon, txt))
        dark = scene.get("dark")
        self.insert_bg = Image.linear_gradient("L").resize((W, H)).convert("RGB")
        c0, c1 = ((40, 50, 90), (15, 20, 40)) if dark else ((252, 232, 185), (236, 196, 140))
        self.insert_bg = Image.merge("RGB", [ch.point(lambda v, a=a, b=b: int(a + (b - a) * v / 255))
                                             for ch, a, b in zip(self.insert_bg.split(), c0, c1)])
        fl = ImageDraw.Draw(self.insert_bg)
        fl.ellipse([W // 2 - 300, 1060, W // 2 + 300, 1150], fill=tuple(int(c * 0.85) for c in c1))
        self.sub_cache = {}
        self.overlay = None  # kiểu tranh từng câu: lớp chữ riêng (phụ đề chạy chữ vàng, đồng hồ)

        base = fit_cover(photo.convert("RGB"), W, H) if photo is not None else bg.copy()
        if photo is not None:  # làm tối nhẹ trên/dưới để chữ dễ đọc
            shade = Image.new("L", (1, H))
            for y in range(H):
                a = 0
                if y > 1300:
                    a = int(190 * ((y - 1300) / (H - 1300)) ** 1.2)
                elif y < 280:
                    a = int(110 * (1 - y / 280))
                shade.putpixel((0, y), a)
            base = Image.composite(Image.new("RGB", (W, H), (0, 0, 0)), base, shade.resize((W, H)))
        if scene.get("dark") and photo is None:  # kinh dị / rừng đêm: tối và lạnh màu
            from PIL import ImageEnhance

            base = ImageEnhance.Brightness(base).enhance(0.55)
            base = Image.alpha_composite(base.convert("RGBA"), Image.new("RGBA", base.size, (20, 40, 90, 70))).convert("RGB")
        tint = {"angry": (255, 60, 40, 38), "sad": (40, 70, 140, 55), "shock": (255, 230, 120, 30)}.get(self.emotion)
        if tint and photo is not None:
            tint = tint[:3] + (tint[3] // 2,)
        if tint:
            base = Image.alpha_composite(base.convert("RGBA"), Image.new("RGBA", base.size, tint)).convert("RGB")
        self.base = base

        # Sprite từng nhân vật: (miệng mở, nhắm mắt) -> (ảnh RGBA đã cắt, vị trí)
        self.base_y = 1385
        n = min(3, len(cast))
        self.char_scale = {1: CHAR_SCALE, 2: 0.62, 3: 0.52}[n]
        xs = {1: [W // 2], 2: [int(W * 0.29), int(W * 0.71)], 3: [int(W * 0.19), W // 2, int(W * 0.81)]}[n]
        self.actors = []
        for ai, (actor, x) in enumerate(zip(cast[:3], xs)):
            # Dòng thời gian tư thế: [(giây, tư thế)], đổi tư thế đúng lúc lời kể nói tới hành động
            timeline = []
            for wi, p in actor.get("timeline") or [(0, actor.get("pose") or "stand")]:
                tt = 0.0 if wi <= 0 else (self.words[min(wi, len(self.words) - 1)]["start"] - 0.1 if self.words
                                          else duration * wi / max(1, len(scene.get("voice_text", "").split())))
                if (char_png is not None and ai == 0 and not actor.get("ai")) or (
                        p == "walk" and actor["emotion"] in ("shock", "angry") and not get_puppet(actor.get("ai"))):
                    p = "stand"  # đang sốc/tức thì đứng lại, không vừa đi vừa ôm mặt
                if timeline and timeline[-1][1] == p:
                    continue
                if timeline and tt - timeline[-1][0] < 0.5:  # hai hành động quá sát: bỏ cái trước
                    timeline.pop()
                    if timeline and timeline[-1][1] == p:
                        continue
                timeline.append((max(0.0, tt) if timeline else 0.0, p))
            sprites, ht, hx = {}, 500, x
            aiset = actor.get("ai")
            walk_dir = (1 if x < W // 2 else -1) if len(cast) > 1 else (1 if idx % 2 == 0 else -1)
            # nhân vật AI nhìn sang phải khi đi: lật ảnh nếu đi sang trái
            walk_flip = (walk_dir < 0) if timeline[0][1] == "walk" else (x < W // 2)
            for pose in dict.fromkeys(p for _, p in timeline):
                if aiset:  # nhân vật AI: khung 0 = ảnh gốc, khung 1 = ảnh hành động thứ 2 (nếu có)
                    has_b = (f"{pose}_b" in aiset) or (pose == "stand" and actor["speaking"] and "talk_b" in aiset)
                    steps = (0, 1) if has_b else (0,)
                else:
                    steps = range(WALK_FRAMES) if pose in ("walk", "write", "eat") else (0,)
                mouths = (False, True) if actor["speaking"] else (False,)
                gestures = (0, 1, 2, 3) if (actor["speaking"] and pose in ("stand", "sit") and not aiset
                                            and actor["emotion"] != "shock") else (0,)
                for mouth, blink, st, gs in ((m, b, st, g) for m in (mouths if photo is None else ())
                                             for b in (False, True) for st in steps for g in gestures):
                    if aiset and blink:  # ảnh AI không chớp mắt: dùng lại sprite vừa dựng
                        sprites[(pose, mouth, blink, st, gs)] = sprites[(pose, mouth, False, st, gs)]
                        continue
                    layer = Image.new("RGBA", (W, H), (0, 0, 0, 0))
                    d = ImageDraw.Draw(layer)
                    info = {}
                    if aiset:
                        aimg = ai_pose_image(aiset, pose, actor["emotion"], mouth, alt=st == 1)
                        if pose == "walk" and walk_flip:
                            aimg = aimg.transpose(Image.FLIP_LEFT_RIGHT)
                        ax0 = W // 2 - aimg.width // 2
                        layer.paste(aimg, (ax0, self.base_y - aimg.height), aimg)
                        head_top = self.base_y - aimg.height - (120 if pose == "lie" else 0)
                        hbox = aimg.getchannel("A").crop((0, 0, aimg.width, max(1, aimg.height // 8))).getbbox()
                        if hbox and pose != "lie":
                            info["head_x"] = ax0 + (hbox[0] + hbox[2]) // 2
                        elif pose == "lie":  # nằm: lấy cả giường làm tâm khung hình
                            info["head_x"] = W // 2
                    elif char_png is not None and ai == 0:
                        ch = char_png.copy()
                        sc_ = min(820 / ch.height, 760 / ch.width)
                        ch = ch.resize((int(ch.width * sc_), int(ch.height * sc_)), Image.LANCZOS)
                        layer.paste(ch, (W // 2 - ch.width // 2, self.base_y - ch.height), ch)
                        head_top = self.base_y - ch.height
                    else:
                        head_top = draw_character(d, W // 2, self.base_y, actor["emotion"], mouth, setting, blink,
                                                  actor.get("look"), pose,
                                                  math.sin(2 * math.pi * st / WALK_FRAMES), info, gs)
                    box = layer.getbbox()
                    part = layer.crop(box)
                    k = self.char_scale
                    part = part.resize((int(part.width * k), int(part.height * k)), Image.LANCZOS)
                    px = int(x - (W // 2 - box[0]) * k)
                    py = int(self.base_y - (self.base_y - box[1]) * k)
                    p_ht = int(self.base_y - (self.base_y - head_top) * k)
                    p_hx = int(x + (info.get("head_x", W // 2) - W // 2) * k)
                    if pose == timeline[0][1]:
                        ht, hx = p_ht, p_hx
                    pad = 0
                    if not aiset:  # nhân vật AI đã có viền đen dày, không thêm viền trắng
                        part, pad = sticker_outline(part, max(5, int(11 * k)))
                    sprites[(pose, mouth, blink, st, gs)] = (part, (px - pad, py - pad))
            # Bóng đổ dưới chân cho nhân vật "đứng" trên sàn
            k = self.char_scale
            sw_, sh_ = int(300 * k), int(46 * k)
            shadow = Image.new("RGBA", (sw_ * 2 + 40, sh_ * 2 + 40), (0, 0, 0, 0))
            sd = ImageDraw.Draw(shadow)
            if not aiset:
                sd.ellipse([0, 0, sw_ * 2 + 39, sh_ * 2 + 39], fill=(255, 248, 225, 120))  # vệt sáng dưới chân
            sd.ellipse([sw_ * 0.45 + 20, sh_ * 0.7 + 20, sw_ * 1.55 + 20, sh_ * 1.5 + 20], fill=(0, 0, 0, 70))
            shadow = shadow.filter(ImageFilter.GaussianBlur(max(2, sh_ // 3)))
            self.actors.append({**actor, "pose": timeline[0][1], "timeline": timeline, "x": x, "hx": hx,
                                "head_top": ht, "sprites": sprites, "phase": ai * 1.3, "walk_dir": walk_dir,
                                "shadow": shadow, "puppet": get_puppet(aiset) if photo is None else None,
                                "moves": self.move_times(actor.get("moves") or [])})
        focus = next((a for a in self.actors if a["speaking"]), self.actors[0])
        self.cx, self.head_top = focus["hx"], focus["head_top"]
        if any(p == "walk" for _, p in focus["timeline"]) and photo is None:  # đi bộ: khung rộng, máy lia theo
            self.shot_a = self.shot_b = "wide"
            self.cam = "right" if focus["walk_dir"] > 0 else "left"
            self.cx = W // 2
        self.scroll = None  # chạy một mình: nhân vật chạy tại chỗ, nền trôi ngược lại
        f0 = self.actors[0]
        if photo is None and len(self.actors) == 1 and f0["puppet"] and f0.get("run") and f0["timeline"][0][1] == "walk":
            strip = np.asarray(self.base)
            self.scroll = np.hstack([strip, strip[:, ::-1]])  # nền nối với ảnh soi gương nên trôi mãi không thấy mối nối
            self.cam = "in"
        self.focus_ht = focus["head_top"]
        self.shots = self.plan_shots(focus, photo is not None)

        # Nhãn người đang nói (thoại trực tiếp)
        self.speaker_chip = None
        if self.dialogue:
            sf = load_font(40)
            txt = focus["name"]
            tw = int(ImageDraw.Draw(Image.new("RGB", (1, 1))).textlength(txt, font=sf))
            chip = Image.new("RGBA", (tw + 56, 64), (0, 0, 0, 0))
            cd = ImageDraw.Draw(chip)
            cd.rounded_rectangle([0, 0, tw + 55, 63], 20, fill=(255, 60, 90, 235))
            cd.text((28, 32), txt, font=sf, fill=(255, 255, 255), anchor="lm")
            self.speaker_chip = chip

        # Không có nhãn địa điểm / số cảnh / cảm xúc: người xem tự cảm nhận qua hình và giọng
        self.ui_static = None
        self.time_chip = None
        self.time_clock = False
        if scene.get("time_label"):
            self.time_chip, self.time_clock = make_time_chip(scene["time_label"])
            if self.time_chip.width > W - 80:
                k_ = (W - 80) / self.time_chip.width
                self.time_chip = self.time_chip.resize((W - 80, int(self.time_chip.height * k_)), Image.LANCZOS)

        # Chữ nổi bật (sticker) nảy lên
        self.sticker = None
        if scene.get("overlay_text"):
            txt = scene["overlay_text"].upper()
            color = {"angry": (255, 80, 70), "shock": (255, 214, 0), "sad": (150, 200, 255)}.get(self.emotion, (255, 255, 255))
            size = 96
            while size > 50:
                sf = load_font(size)
                if ImageDraw.Draw(Image.new("RGB", (1, 1))).textlength(txt, font=sf) < W - 160:
                    break
                size -= 6
            sw = int(ImageDraw.Draw(Image.new("RGB", (1, 1))).textlength(txt, font=sf)) + 60
            st = Image.new("RGBA", (sw, size + 50), (0, 0, 0, 0))
            sd = ImageDraw.Draw(st)
            sd.text((sw // 2 + 6, (size + 50) // 2 + 6), txt, font=sf, fill=(0, 0, 0, 140), anchor="mm")
            sd.text((sw // 2, (size + 50) // 2), txt, font=sf, fill=color, stroke_width=10, stroke_fill=(0, 0, 0), anchor="mm")
            # bật lên đúng lúc giọng đọc nhắc tới (nếu tìm thấy), không thì sau 0.3s
            self.sticker_t = 0.3
            key = [_norm(x) for x in txt.split()]
            toks = [_norm(w["text"]) for w in words]
            for j in range(len(toks)):
                if toks[j] and key and toks[j] == key[0].lower():
                    self.sticker_t = max(0.0, words[j]["start"] - 0.1)
                    break
            self.sticker = st.rotate(-3 if idx % 2 else 3, resample=Image.BICUBIC, expand=True)

    def move_times(self, moves):
        """Đổi (chỉ số chữ, động tác) thành (giây, động tác)."""
        n = max(1, len(self.scene.get("voice_text", "").split()))
        return [(0.15 if wi <= 0 else max(0.0, (self.words[min(wi, len(self.words) - 1)]["start"] if self.words
                                                 else self.duration * wi / n) - 0.12), a) for wi, a in moves]

    def talk_level(self, t):
        """0..1, lên xuống êm theo lúc nhân vật đang nói."""
        gap = min((max(w["start"] - t, t - w["end"], 0.0) for w in self.words), default=9.0)
        return ease_in_out(1 - gap / 0.45)

    def draw_puppet(self, world, a, t):
        """Vẽ một nhân vật có khớp xương lên khung; sửa ngay trong world."""
        pup, k, dur = a["puppet"], self.char_scale, self.duration
        tl = a["timeline"]
        si = max(i for i, (ts, _) in enumerate(tl) if ts <= t + 1e-6)
        pose, ts = tl[si][1], tl[si][0]
        te = tl[si + 1][0] if si + 1 < len(tl) else dur
        nh = pup.stand.h * k  # chiều cao nhân vật trên khung
        run = 1.0 if a.get("run") else 0.0
        wx, phase, walk, since, turn = 0.0, 0.0, False, t - ts, False
        flip = a["walk_dir"] < 0
        if pose == "walk":
            stride = pup.stride(run) * nh
            if self.scroll is not None:
                walk, phase = True, t * 1.75
                wx = -a["walk_dir"] * 60 * math.cos(math.pi * t / max(1.0, dur))
            elif si == 0:  # đi vào chỗ đứng, tới nơi thì quay mặt ra
                dist = (a["x"] + 0.18 * nh) if a["walk_dir"] > 0 else (W - a["x"] + 0.18 * nh)
                span = max(0.8, min((te if si + 1 < len(tl) else dur * 0.72) - ts, dist / (stride * (1.55 if run else 0.95))))
                # vào cảnh khi đã hiện một phần người, đi đều rồi chậm lại ở bước cuối
                dist = min(dist, span * stride * (1.9 if run else 1.35))
                u = min(1.0, (t - ts) / span)
                prog = (u - 0.25 * u * u * u) / 0.75
                left = (1 - prog) * dist
                wx, phase, walk = -a["walk_dir"] * left, -left / stride, u < 1.0
                since, turn = (t - ts, False) if walk else (t - ts - span, True)
            else:  # giữa cảnh mới đi: bước ra xa
                out = -1 if a["x"] < W // 2 else 1
                edge = (W - a["x"] if out > 0 else a["x"]) + 0.12 * nh  # tới mép khung đúng lúc hết câu, không để khung trống
                go = (t - ts) * min(stride * (1.6 if run else 0.95), edge / max(0.5, te - ts))
                wx, phase, walk, flip, turn = out * go, go / stride, True, out < 0, True
            if not walk:
                pose = "stand"
        elif si > 0:
            turn = tl[si - 1][1] == "walk"
        if pose not in pup.imgs and pose != "stand":
            pose = next((p for p in {"type": ("write", "sit"), "write": ("sit",), "eat": ("sit",)}.get(pose, ())
                         if p in pup.imgs), "stand")
        move, mt = None, 0.0
        for m0, m in a["moves"]:
            if m0 <= t:
                move, mt = m, t - m0
        emo = a["emotion"]
        img = pose
        if pose == "stand" and emo in ("angry", "shock", "sad") and emo in pup.imgs and not (
                move in puppet.ARM_ACTIONS and mt < puppet.ACTION_TIME.get(move, 1.8)):
            img = emo
        elif pose == "type" and emo == "sad" and "tired" in pup.imgs:
            img = "tired"
        elif f"{pose}_b" in pup.imgs and pose in ("eat", "write", "type"):  # đã có ảnh hành động thứ hai: đổi qua lại chậm
            if int(t * {"eat": 0.9, "write": 0.8, "type": 2.2}[pose] + a["phase"]) % 2:
                img = f"{pose}_b"
        talk = self.talk_level(t) if a["speaking"] else 0.0
        mouth = 0
        if a["speaking"]:
            i = int(t / 0.01)
            lvl = max(self.env[i:i + 3], default=0.0) if self.env else (0.5 if self.speaking(t) and int(t * 9) % 2 else 0.0)
            mouth = 2 if lvl > 0.45 else 1 if lvl > 0.12 else 0
        elif move in ("cheer", "laugh") and mt < puppet.ACTION_TIME.get(move, 1.8):
            mouth = 2  # cười há miệng
        blink = (t + self.idx * 0.7 + a["phase"]) % 3.1 < 0.13
        act, hop, jit = puppet.perform(pup, img, emo if img == emo else "normal", since if img == emo else t, talk, move, mt,
                                       self.idx + int(a["phase"]))
        if walk:
            act = {**act, "phase": phase, "run": run, "lean": 0.03 + 0.10 * run, "push": (), "head": act["head"] * 0.5}
            hop = jit = 0.0
            img = "walk"
        sx = 1.0
        if turn and since < 0.18:  # quay người: hình hẹp lại rồi mở ra
            sx = 0.45 + 0.55 * ease_in_out(since / 0.18)
        elif si > 0 and since < 0.26:  # đổi tư thế: lún xuống rồi bật lên
            act["squash"] = act.get("squash", 0.0) + 0.09 * math.cos(since / 0.26 * math.pi * 1.5) * (1 - since / 0.26)
        img_, org = pup.draw(img, act, k, blink, mouth, flip=walk and flip)
        if sx < 1:
            nw = max(2, int(img_.shape[1] * sx))
            img_, org = cv2.resize(img_, (nw, img_.shape[0]), interpolation=cv2.INTER_AREA), (org[0] * sx, org[1])
        cx, cy = a["x"] + wx + jit * nh, self.base_y - hop * nh
        if pose != "lie":
            shw = a["shadow"]
            world.paste(shw, (int(cx) - shw.width // 2, self.base_y - shw.height // 2 + 6), shw)
        puppet.blend(world, img_, int(round(cx - org[0])), int(round(cy - org[1])))

    def plan_shots(self, focus, photo: bool):
        """Cắt cảnh nhanh như video kể chuyện TikTok: mỗi 1,3-2 giây đổi góc máy đúng lúc bắt đầu cụm lời.

        Trả về [(giây bắt đầu, cỡ cảnh, nhân vật)]: toàn cảnh, cận người nói, cận người nghe (phản ứng)..."""
        dur = self.duration
        walking = any(p == "walk" for _, p in focus["timeline"])
        if photo or walking:
            return [(0.0, "wide", focus)]
        others = [a for a in self.actors if a is not focus]
        strong = self.emotion in ("shock", "angry")
        lying = focus["timeline"][0][1] == "lie"
        if others:
            seq = [("wide", focus), ("close", focus), ("close", others[0]), ("medium", focus), ("wide", focus)]
            if strong:
                seq = [("close", focus), ("wide", focus), ("close", others[0]), ("close", focus)]
        elif lying:
            seq = [("wide", focus), ("medium", focus)]
        else:
            seq = [("medium", focus), ("close", focus), ("wide", focus), ("close", focus)]
            if strong:
                seq = [("close", focus), ("medium", focus), ("close", focus)]
            elif self.idx % 2:
                seq = [("wide", focus), ("close", focus), ("medium", focus), ("close", focus)]
        cuts = [0.0]
        for ch in self.chunks[1:]:
            t0 = ch[0]["start"] - 0.05
            if t0 - cuts[-1] >= 1.3 and dur - t0 >= 0.9:
                cuts.append(t0)
        if dur < 2.2:
            cuts = [0.0]
        return [(c, seq[i % len(seq)][0], seq[i % len(seq)][1]) for i, c in enumerate(cuts)]

    def framing(self, shot, actor=None):
        """(độ phóng, tâm x, tâm y) cho từng cỡ cảnh."""
        if shot == "wide":
            return 1.0, W / 2, None
        a = actor or self.actors[0]
        rel = CHAR_SCALE / self.char_scale
        if shot == "close":
            return min(2.4, 1.75 * rel), a["hx"], a["head_top"] + 190 * self.char_scale / CHAR_SCALE
        return min(1.7, 1.2 * rel), a["hx"], a["head_top"] + 430 * self.char_scale / CHAR_SCALE

    # -- trạng thái theo thời gian --
    def speaking(self, t):
        return any(w["start"] - 0.03 <= t <= w["end"] + 0.03 for w in self.words)

    def subtitle_state(self, t):
        ci = 0
        for i, ch in enumerate(self.chunks):
            if t >= ch[0]["start"] - 0.05:
                ci = i
        wi = -1
        for j, w in enumerate(self.chunks[ci]):
            if t >= w["start"] - 0.02:
                wi = j
        return ci, wi

    def subtitle_img(self, ci, wi):
        key = (ci, wi)
        if key in self.sub_cache:
            return self.sub_cache[key]
        img = Image.new("RGBA", (W, SUB_Y1 - SUB_Y0), (0, 0, 0, 0))
        d = ImageDraw.Draw(img)
        words = [w["text"] for w in self.chunks[ci]]
        for size in (104, 92, 80, 70):
            font = load_font(size)
            space = d.textlength(" ", font=font)
            lines, cur, cur_w = [], [], 0
            for j, w in enumerate(words):
                ww = d.textlength(w, font=font)
                if cur and cur_w + space + ww > W - 140:
                    lines.append(cur)
                    cur, cur_w = [], 0
                cur.append((j, w, ww))
                cur_w += (space if len(cur) > 1 else 0) + ww
            if cur:
                lines.append(cur)
            line_h = int(size * 1.3)
            if len(lines) * line_h <= SUB_Y1 - SUB_Y0 - 20:
                break
        y = (SUB_Y1 - SUB_Y0 - len(lines) * line_h) // 2 + line_h // 2
        for line in lines:
            total_w = sum(x[2] for x in line) + space * (len(line) - 1)
            x = (W - total_w) / 2
            for j, w, ww in line:
                d.text((x + 5, y + 7), w, font=font, fill=(0, 0, 0, 140), stroke_width=12, stroke_fill=(0, 0, 0, 140),
                       anchor="lm")
                d.text((x, y), w, font=font, fill=(255, 255, 255), stroke_width=12, stroke_fill=(15, 12, 12), anchor="lm")
                x += ww + space
            y += line_h
        self.sub_cache[key] = img
        return img

    def draw_fx(self, d, t, bob):
        cx, ht = self.cx, self.head_top + bob
        e = self.emotion
        if e == "sad":  # mưa rơi
            for i in range(34):
                x = (i * 137 + 40) % W
                y = int((i * 263 + t * 1100) % (H + 200)) - 100
                d.line([x, y, x - 16, y + 70], fill=(120, 150, 210), width=6)
        elif e == "shock":  # tia giật mình nhấp nháy
            k = 0.75 + 0.25 * math.sin(t * 22)
            for ang in range(-160, -10, 25):
                a = math.radians(ang)
                r0, r1 = 200, 200 + 90 * k
                d.line([cx + r0 * math.cos(a), ht + 150 + r0 * math.sin(a),
                        cx + r1 * math.cos(a), ht + 150 + r1 * math.sin(a)], fill=(255, 205, 0), width=14)
            jump = int(18 * abs(math.sin(t * 7)))
            f = load_font(170)
            stroke_text(d, (cx + 250, ht + 20 - jump), "!", f, (255, 60, 60), 10, anchor="mm")
        elif e == "angry":  # gân + hơi nóng bốc lên
            s = 1 + 0.35 * abs(math.sin(t * 9))
            vx, vy = cx + 90, ht + 60
            for a, b in (((-20, -5), (-5, -20)), ((5, -20), (20, -5)), ((20, 5), (5, 20)), ((-5, 20), (-20, 5))):
                d.line([vx + a[0] * s, vy + a[1] * s, vx + b[0] * s, vy + b[1] * s], fill=(220, 30, 40), width=10)
            for i, ox in enumerate((-170, 170)):
                p = (t * 0.9 + i * 0.5) % 1.0
                r = 25 + 35 * p
                y = ht + 40 - 160 * p
                d.ellipse([cx + ox - r, y - r, cx + ox + r, y + r], outline=(255, 255, 255), width=6)
        else:  # bụi lơ lửng nhẹ
            for i in range(14):
                x = (i * 211 + 30 + 20 * math.sin(t + i)) % W
                y = H - ((i * 157 + t * 60) % H)
                d.ellipse([x - 4, y - 4, x + 4, y + 4], fill=(255, 250, 230))

    def frame(self, t):
        dur = self.duration
        p = ease_in_out(t / dur)
        if self.scroll is not None:
            a0 = self.actors[0]
            off = int(t * 1.75 * a0["puppet"].stride(1.0) * a0["puppet"].stand.h * self.char_scale) * a0["walk_dir"]
            off += (0 if a0["walk_dir"] > 0 else 2 * W)
            world = Image.fromarray(np.take(self.scroll, np.arange(off, off + W) % (2 * W), axis=1))
        else:
            world = self.base.copy()
        bob = int(round(7 * math.sin(2 * math.pi * t * 0.9)))
        if self.env:  # nhép miệng theo độ lớn giọng thật
            i = int(t / 0.01)
            lvl = max(self.env[i:i + 3]) if i < len(self.env) else 0.0
            talking = lvl > 0.12
            mouth = lvl > 0.42
        else:
            talking = self.speaking(t)
            mouth = talking and int(t * 11) % 2 == 0
        if talking:
            bob += int(round(4 * math.sin(2 * math.pi * t * 3.5)))
        blink = (t + self.idx * 0.7) % 3.3 < 0.13
        talking_g = any(w["start"] - 0.25 <= t <= w["end"] + 0.5 for w in self.words)  # cử chỉ giữ lâu hơn khẩu hình
        if not self.photo:
            for a in self.actors:
                if a["puppet"]:
                    self.draw_puppet(world, a, t)
                    continue
                ab = int(round(7 * math.sin(2 * math.pi * t * 0.9 + a["phase"])))
                m = mouth if a["speaking"] else False
                if a["speaking"]:
                    ab = bob
                tl = a["timeline"]
                si = max(i for i, (ts, _) in enumerate(tl) if ts <= t + 1e-6)
                pose, ts = tl[si][1], tl[si][0]
                te = tl[si + 1][0] if si + 1 < len(tl) else dur
                if t - ts < 0.18 and si > 0:  # nhún nhẹ lúc đổi tư thế
                    ab -= int(14 * (1 - (t - ts) / 0.18))
                if pose == "lie":
                    ab = int(round(3 * math.sin(2 * math.pi * t * 0.4 + a["phase"])))  # thở nhẹ
                bl = (t + self.idx * 0.7 + a["phase"]) % 3.3 < 0.13
                st, wx, walking = 0, 0, False
                dist = WALK_DIST * self.char_scale / CHAR_SCALE
                if pose == "walk" and si == 0:  # đi vào chỗ đứng, tới lúc hành động tiếp theo thì dừng
                    span = max(0.8, (te if si + 1 < len(tl) else min(dur * 0.6, 3.5)) - ts)
                    k_w = min(1.0, (t - ts) / span)
                    wx = int(-a["walk_dir"] * (1 - ease_out_cubic(k_w)) * dist)
                    walking = k_w < 0.97
                elif pose == "walk":  # giữa cảnh mới đi: bước đi ra xa (bỏ đi, đi về)
                    out = -1 if a["x"] < W // 2 else 1
                    wx = int(out * (t - ts) * dist / 2.2)
                    walking = True
                if walking:
                    cyc = t * WALK_STEPS_PER_SEC / 2 + a["phase"]
                    st = int(cyc * WALK_FRAMES) % WALK_FRAMES
                    ab = -int(round(9 * abs(math.sin(2 * math.pi * cyc))))
                if pose in ("write", "eat"):  # viết qua lại / gắp cơm đưa lên miệng
                    rate = 1.6 if pose == "write" else 0.45
                    st = int((t * rate + a["phase"]) * WALK_FRAMES) % WALK_FRAMES
                if pose != "lie":
                    shw = a["shadow"]
                    world.paste(shw, (a["x"] + wx - shw.width // 2, self.base_y - shw.height // 2 + 6), shw)
                gs = 0
                if a["speaking"] and pose in ("stand", "sit") and talking_g:
                    gs = GESTURE_SEQ[(int(t / 0.85) + self.idx) % len(GESTURE_SEQ)]
                    wx += int(round(6 * math.sin(2 * math.pi * t * 0.7)))  # lắc người nhẹ khi nói
                if a.get("ai") and pose != "lie":  # tay chân cử động: lật giữa 2 khung hành động
                    if walking:
                        st = int(t * WALK_STEPS_PER_SEC + a["phase"]) % 2
                    elif pose in ("type", "write", "eat", "phone"):
                        rate = {"type": 5.0, "write": 3.0, "eat": 0.9, "phone": 1.4}[pose]
                        st = int(t * rate + a["phase"]) % 2
                    elif pose == "stand" and a["speaking"] and talking_g:
                        st = (int(t / 0.85) + self.idx) % 2  # nói: lúc tay giơ giải thích, lúc buông
                    else:
                        st = 0
                    bl = False  # ảnh AI không chớp mắt
                sp = a["sprites"]
                spr, (x, y) = sp.get((pose, m, bl, st, gs)) or sp.get((pose, m, bl, st, 0)) or sp[(pose, m, bl, 0, 0)]
                world.paste(spr, (x + wx, y + ab), spr)
            self.draw_fx(ImageDraw.Draw(world), t, bob)
        elif self.emotion == "sad":
            self.draw_fx(ImageDraw.Draw(world), t, 0)

        # Camera
        z = 0.15 if self.photo else 0.09  # ảnh AI: Ken Burns rõ hơn
        si_ = max(i for i, sh in enumerate(self.shots) if sh[0] <= t + 1e-6)
        shot_t0, shot_kind, shot_actor = self.shots[si_]
        shot_t1 = self.shots[si_ + 1][0] if si_ + 1 < len(self.shots) else dur
        bs, fcx, fcy = self.framing(shot_kind, shot_actor)
        p = ease_in_out((t - shot_t0) / max(0.5, shot_t1 - shot_t0))  # máy quay đẩy chậm trong từng góc
        if self.cam == "in":
            s, dx = bs * (1.0 + z * p), 0
        elif self.cam == "out":
            s, dx = bs * (1.0 + z - z * p), 0
        else:
            s, dx = bs * (1.0 + z), (p - 0.5) * (120 if self.photo else 70) * (1 if self.cam == "right" else -1)
        if t < 0.3:  # nhịp "punch-in" khi chuyển cảnh
            s += 0.06 * (1 - t / 0.3) ** 2
        sx = sy = 0
        if self.emotion in ("shock", "angry") and t < 0.8:
            amp = 14 * (1 - t / 0.8)
            sx, sy = self.rng.uniform(-amp, amp), self.rng.uniform(-amp, amp)
        for te, kind, _, _ in self.events:  # rung máy quay lúc có tiếng động mạnh
            if 0 <= t - te < 0.4 and EVENTS[kind]["shake"]:
                amp = EVENTS[kind]["shake"] * (1 - (t - te) / 0.4)
                sx += self.rng.uniform(-amp, amp)
                sy += self.rng.uniform(-amp, amp)
        cw, chh = W / s, H / s
        x0 = min(max(0, fcx - cw / 2 + dx + sx), W - cw)
        if fcy is None:
            y0 = (H - chh) * 0.55 + sy
        else:  # cận cảnh: lấy mặt/thân trên nhân vật làm tâm
            y0 = fcy - chh / 2 + sy
        y0 = min(max(0, y0), H - chh)
        img = zoom_box(world, x0, y0, cw, chh)
        if self.emotion == "shock" and t < 0.12:
            img = Image.blend(img, Image.new("RGB", (W, H), (255, 255, 255)), 0.6 * (1 - t / 0.12))
        blur = 0.0  # chuyển cảnh kiểu "nhoè": vào cảnh/đổi góc máy hình hơi nhoè rồi nét dần
        if t - shot_t0 < 0.2:
            blur = 22 * (1 - (t - shot_t0) / 0.2) * (1.0 if si_ == 0 else 0.55)
        if dur - t < 0.15:
            blur = max(blur, 22 * (1 - (dur - t) / 0.15))
        if blur > 0.6:
            img = fast_blur(img, blur)
        for te, kind, icon, txt in self.events:  # cảnh chèn cận đồ vật trên nền màu (như cảnh bát cơm)
            dt = t - te
            if dt < 0 or dt > EVENT_SHOW:
                continue
            img = self.insert_bg.copy()
            if EVENTS[kind].get("flash") and dt < 0.12:
                img = Image.blend(img, Image.new("RGB", (W, H), (255, 255, 255)), 0.6 * (1 - dt / 0.12))
            k = ease_out_back(min(1.0, dt / 0.25))
            if icon is not None:
                ic = icon
                ang = 0.0
                if kind in ("knock", "ring", "slam", "doorbell") and dt < 1.2:
                    ang = 6 * math.sin(dt * 38)  # rung theo tiếng
                elif kind in ("bang", "slap", "scream", "shatter", "thunder"):
                    ang = 4 * math.sin(dt * 25) * max(0.0, 1 - dt)
                bob_ = int(12 * math.sin(dt * 5))
                sz = max(10, int(ic.width * (0.85 + 0.15 * k)))
                ic = ic.resize((sz, sz), Image.BICUBIC)
                if ang:
                    ic = ic.rotate(ang, resample=Image.BICUBIC)
                img.paste(ic, (W // 2 - ic.width // 2, 760 - ic.height // 2 + bob_), ic)
            tx = txt.resize((max(1, int(txt.width * 1.15 * k)), max(1, int(txt.height * 1.15 * k))), Image.BICUBIC)
            img.paste(tx, (W // 2 - tx.width // 2, 300 - tx.height // 2), tx)
            if dt < 0.12:  # vào cảnh chèn cũng nhoè nhẹ
                img = fast_blur(img, 14 * (1 - dt / 0.12)) if dt < 0.115 else img
            break

        if self.overlay is not None:
            return self.overlay(img, t)
        # UI
        if self.time_chip is not None:
            k = ease_out_back(min(1.0, t / 0.45))
            tc = self.time_chip
            if self.time_clock:  # đồng hồ ở giữa phía trên, rơi xuống
                img.paste(tc, (W // 2 - tc.width // 2, int(-tc.height + (150 + tc.height) * k)), tc)
            else:  # biển ở góc trái
                img.paste(tc, (int(-tc.width + (40 + tc.width) * k), 300), tc)
        if False and self.sticker is not None and t > self.sticker_t:  # video mẫu không có chữ to phía trên
            k = min(1.0, (t - self.sticker_t) / 0.4)
            sc = max(0.05, ease_out_back(k))
            st = self.sticker
            if sc != 1.0:
                st = st.resize((max(1, int(st.width * sc)), max(1, int(st.height * sc))), Image.BILINEAR)
            wob = int(6 * math.sin(t * 3)) if k >= 1 else 0
            img.paste(st, (W // 2 - st.width // 2, 330 - st.height // 2 + wob), st)
        ci, wi = self.subtitle_state(t)
        sub = self.subtitle_img(ci, -1)
        k = min(1.0, max(0.0, (t - self.chunks[ci][0]["start"] + 0.05) / 0.14))  # cụm chữ mới nảy nhẹ
        if k < 1:
            sc_ = 0.86 + 0.14 * ease_out_back(k)
            sub = sub.resize((int(sub.width * sc_), int(sub.height * sc_)), Image.BILINEAR)
        img.paste(sub, (W // 2 - sub.width // 2, (SUB_Y0 + SUB_Y1) // 2 - sub.height // 2), sub)
        return img


def make_time_chip(label: str):
    """Nhãn thời gian/địa điểm kiểu video mẫu: đồng hồ số vàng trên nền xanh đen + nhãn đỏ, hoặc biển xanh."""
    txt = re.sub(r"\s+", " ", str(label).upper()).strip()
    ol = (20, 20, 28)
    m = re.search(r"(\d{1,2})\s*[:hH]\s*(\d{2})", txt)
    probe = ImageDraw.Draw(Image.new("RGB", (1, 1)))
    if m:
        clock = f"{int(m.group(1)):02d}:{m.group(2)}"
        rest = (txt[:m.start()] + " " + txt[m.end():]).strip(" ,-")
        fc, fl = load_font(150), load_font(52)
        cw = int(probe.textlength(clock, font=fc)) + 110
        lw = int(probe.textlength(rest, font=fl)) + 90 if rest else 0
        w_ = max(cw, lw) + 20
        h_ = 210 + (86 if rest else 0)
        im = Image.new("RGBA", (w_, h_), (0, 0, 0, 0))
        d = ImageDraw.Draw(im)
        x0 = (w_ - cw) // 2
        d.rounded_rectangle([x0, 0, x0 + cw - 1, 196], 34, fill=(32, 36, 54), outline=ol, width=9)
        d.text((w_ // 2, 100), clock, font=fc, fill=(255, 214, 40), anchor="mm")
        if rest:
            lx = (w_ - lw) // 2
            d.rounded_rectangle([lx, 176, lx + lw - 1, h_ - 1], 22, fill=(232, 52, 52), outline=ol, width=7)
            d.text((w_ // 2, 176 + (h_ - 176) // 2), rest, font=fl, fill=(255, 255, 255), anchor="mm")
        return im, True
    words = txt.split()
    big = words[-1] if len(words) >= 2 and words[-1].isdigit() else ""
    small = " ".join(words[:-1]) if big else txt
    fs, fb = load_font(58), load_font(120)
    w_ = max(int(probe.textlength(small, font=fs)), int(probe.textlength(big, font=fb)) if big else 0) + 90
    h_ = 110 + (120 if big else 0)
    im = Image.new("RGBA", (w_, h_), (0, 0, 0, 0))
    d = ImageDraw.Draw(im)
    d.rounded_rectangle([0, 0, w_ - 1, h_ - 1], 30, fill=(40, 88, 190), outline=ol, width=9)
    d.text((w_ // 2, 60), small, font=fs, fill=(255, 255, 255), anchor="mm")
    if big:
        d.text((w_ // 2, 165), big, font=fb, fill=(255, 214, 40), anchor="mm")
    return im, False


def sticker_outline(part, r: int = 9, shadow: bool = True):
    """Viền trắng quanh hình (kiểu hình dán / cắt giấy) + bóng đổ nhẹ."""
    a = part.getchannel("A")
    pad = r + 14
    big = Image.new("L", (part.width + pad * 2, part.height + pad * 2), 0)
    big.paste(a, (pad, pad))
    grown = big.filter(ImageFilter.GaussianBlur(r * 0.6)).point(lambda v: 255 if v > 6 else 0)
    grown = grown.filter(ImageFilter.GaussianBlur(1.2))
    out = Image.new("RGBA", big.size, (0, 0, 0, 0))
    if shadow:
        sh = grown.filter(ImageFilter.GaussianBlur(6)).point(lambda v: int(v * 0.35))
        out.paste(Image.new("RGBA", big.size, (0, 0, 0, 255)), (7, 10), sh)
    out.paste(Image.new("RGBA", big.size, (255, 255, 255, 255)), (0, 0), grown)
    out.alpha_composite(part, (pad, pad))
    return out, pad


def draw_name_tag(d, cx, y, text):
    f = load_font(34)
    tw = d.textlength(text, font=f)
    d.rounded_rectangle([cx - tw / 2 - 22, y - 30, cx + tw / 2 + 22, y + 26], 16, fill=(25, 28, 40, 230))
    d.polygon([(cx - 12, y + 26), (cx + 12, y + 26), (cx, y + 40)], fill=(25, 28, 40, 230))
    d.text((cx, y - 2), text, font=f, fill=(255, 255, 255), anchor="mm")


# ---------------------------------------------------------------------------
# 4) FFmpeg: dựng từng cảnh (đẩy frame trực tiếp qua pipe) rồi nối
# ---------------------------------------------------------------------------

def run_ffmpeg_timed(args, tell):
    """Như run_ffmpeg, thêm tell(đã làm tới giây thứ mấy của video) đều đặn trong lúc chạy."""
    with tempfile.TemporaryFile("w+", encoding="utf-8", errors="replace") as err:
        p = subprocess.Popen(["ffmpeg", "-y", "-hide_banner", "-loglevel", "error", "-nostats", "-progress", "pipe:1", *args],
                             stdout=subprocess.PIPE, stderr=err, text=True)
        for x in p.stdout:
            m = re.match(r"out_time=(\d+):(\d+):(\d+)", x)
            if m:
                tell(int(m[1]) * 3600 + int(m[2]) * 60 + int(m[3]))
        if p.wait():
            err.seek(0)
            raise RuntimeError(f"FFmpeg lỗi: {err.read()[-1500:]}")


def run_ffmpeg(args):
    p = subprocess.run(["ffmpeg", "-y", "-hide_banner", "-loglevel", "error", *args], capture_output=True, text=True)
    if p.returncode != 0:
        raise RuntimeError(f"FFmpeg lỗi: {p.stderr[-1500:]}")


def load_marks(log=print, label: str = "", label_pos: str = "tl", own_logo=None) -> list:
    """Logo và chữ ở góc (số tập) để dán lên mọi khung của một video, làm một lần lúc bắt đầu dựng.
    Lỗi thì vẫn làm video và báo lại."""
    marks = []
    for what, make in (("logo", lambda: logo.mark(ASSETS_DIR, own_logo)),
                       ("chữ ở góc", lambda: logo.label(label, label_pos, load_font, marks[0] if marks else None))):
        try:
            m = make()
            if m:
                marks.append(m)
        except Exception as e:
            log(f"Không gắn được {what} vào video này (lỗi {type(e).__name__}: {str(e)[:150]})")
    return marks


def build_scene_video(renderer: "SceneRenderer", audio_path: str, out_path: str, dur: float, marks=(), first: int = 0):
    """marks, first: load_marks() và số thứ tự khung đầu của cảnh này trong cả video (logo chạy liền mạch qua các cảnh)."""
    n = int(math.ceil(dur * FPS))
    cmd = ["ffmpeg", "-y", "-hide_banner", "-loglevel", "error",
           "-f", "rawvideo", "-pix_fmt", "rgb24", "-s", f"{W}x{H}", "-r", str(FPS), "-i", "-",
           "-i", audio_path,
           "-filter_complex", f"[1:a]apad=pad_dur={TAIL_PAD + 0.5}[a]",
           "-map", "0:v", "-map", "[a]", "-t", f"{n / FPS:.3f}",
           "-c:v", "libx264", "-preset", "ultrafast", "-crf", "15", "-pix_fmt", "yuv420p",  # file tạm: lúc ghép nén lại
           "-c:a", "aac", "-b:a", "160k", "-ar", "44100", "-ac", "2", out_path]
    proc = subprocess.Popen(cmd, stdin=subprocess.PIPE, stderr=subprocess.PIPE)
    try:
        for i in range(n):
            proc.stdin.write(logo.stamp(renderer.frame(i / FPS), marks, first + i).tobytes())
        proc.stdin.close()
    except BrokenPipeError:
        pass
    err = proc.stderr.read().decode(errors="ignore")
    if proc.wait() != 0:
        raise RuntimeError(f"FFmpeg lỗi: {err[-1500:]}")


# ---------------------------------------------------------------------------
# Nhạc nền tự sáng tác (tổng hợp bằng code -> không dính bản quyền), theo cảm xúc từng cảnh
# ---------------------------------------------------------------------------

MUSIC_SR = 44100


def _midi(n):
    return 440.0 * 2 ** ((n - 69) / 12)


def _env(n, sr, attack=0.005, decay=3.0):
    import numpy as np

    t = np.arange(n) / sr
    a = np.minimum(1.0, t / max(attack, 1e-4))
    return a * np.exp(-t * decay)


def _tone(freq, dur, sr, harm=(1.0, 0.35, 0.15, 0.06), decay=3.0, attack=0.005):
    import numpy as np

    n = int(dur * sr)
    t = np.arange(n) / sr
    y = sum(a * np.sin(2 * np.pi * freq * (k + 1) * t) for k, a in enumerate(harm))
    return y * _env(n, sr, attack, decay)


def _pad(notes, dur, sr, vol=0.12):
    import numpy as np

    n = int(dur * sr)
    t = np.arange(n) / sr
    y = np.zeros(n)
    for m in notes:
        f = _midi(m)
        for det in (-0.12, 0.0, 0.12):  # hơi lệch tông cho dày tiếng
            y += np.sin(2 * np.pi * f * 2 ** (det / 12) * t) + 0.25 * np.sin(4 * np.pi * f * t)
    fade = np.minimum(1.0, np.minimum(t / 0.6, (dur - t) / 0.6).clip(0))
    return vol * y / (3 * len(notes)) * fade * (0.85 + 0.15 * np.sin(2 * np.pi * 0.3 * t))


def _kick(sr, vol=0.5):
    import numpy as np

    n = int(0.35 * sr)
    t = np.arange(n) / sr
    f = 50 + 90 * np.exp(-t * 25)
    return vol * np.sin(2 * np.pi * np.cumsum(f) / sr) * np.exp(-t * 9)


def _noise(n, smooth=8, seed=0):
    import numpy as np

    x = np.random.default_rng(seed).standard_normal(n)
    if smooth > 1:
        x = np.convolve(x, np.ones(smooth) / smooth, mode="same")
    return x


def sfx_whoosh(sr=MUSIC_SR, dur=0.6, vol=0.22, seed=1):
    import numpy as np

    n = int(dur * sr)
    t = np.arange(n) / sr
    x = _noise(n, 1, seed)
    out = np.zeros(n)
    for k, w in enumerate((60, 30, 15)):  # lọc thấp mạnh dần lên rồi xuống -> tiếng "vút" êm, không rè
        out += np.convolve(x, np.ones(w) / w, mode="same") * np.sin(np.pi * np.clip(t / dur * 1.0 + (k - 1) * 0.08, 0, 1)) ** 2
    out = np.convolve(out, np.ones(12) / 12, mode="same") * np.sin(np.pi * t / dur) ** 2
    return vol * out / (np.abs(out).max() + 1e-9)


def sfx_boom(sr=MUSIC_SR, vol=0.7):
    import numpy as np

    n = int(1.6 * sr)
    t = np.arange(n) / sr
    f = 30 + 60 * np.exp(-t * 4)
    y = np.sin(2 * np.pi * np.cumsum(f) / sr) * np.exp(-t * 2.2)
    y += 0.35 * _noise(n, 30, 7) * np.exp(-t * 6)
    hit = _tone(_midi(84), 1.2, sr, (1.0, 0.5, 0.3), decay=3.5) + _tone(_midi(85), 1.2, sr, (1.0, 0.4), decay=3.5)
    y[: len(hit)] += 0.18 * hit
    return vol * y / (np.abs(y).max() + 1e-9)


# Mỗi cảm xúc: nhịp (BPM), vòng hợp âm (MIDI), nhạc cụ
MOODS = {
    "normal": {"bpm": 96, "chords": [[60, 64, 67], [55, 59, 62], [57, 60, 64], [53, 57, 60]], "style": "pluck"},
    "sad": {"bpm": 68, "chords": [[57, 60, 64], [53, 57, 60], [48, 52, 55], [55, 59, 62]], "style": "piano"},
    "angry": {"bpm": 112, "chords": [[50, 53, 57], [46, 50, 53], [48, 52, 55], [45, 49, 52]], "style": "pulse"},
    "shock": {"bpm": 84, "chords": [[50, 53, 56], [49, 52, 56]], "style": "tense"},
    "horror": {"bpm": 60, "chords": [[45, 46, 52], [44, 45, 51]], "style": "horror"},
    "ancient": {"bpm": 80, "chords": [[57, 62, 64], [55, 60, 62], [52, 57, 59], [55, 60, 64]], "style": "zither"},
}
PENTA = [0, 2, 4, 7, 9]


def music_segment(mood: str, dur: float, sr=MUSIC_SR, seed=0):
    """Một đoạn nhạc dài dur giây theo mood."""
    import numpy as np

    m = MOODS.get(mood, MOODS["normal"])
    rng = np.random.default_rng(seed)
    n = int(dur * sr)
    y = np.zeros(n + sr * 2)
    beat = 60.0 / m["bpm"]
    bar = 4 * beat
    nb = int(dur / bar) + 1
    for b in range(nb):
        ch = m["chords"][b % len(m["chords"])]
        t0 = int(b * bar * sr)

        def put(sig, at):
            i = int(at * sr)
            if i < len(y):
                seg = sig[: len(y) - i]
                y[i:i + len(seg)] += seg

        put(_pad(ch, bar + 0.6, sr, 0.10 if m["style"] != "horror" else 0.16), b * bar)
        put(_tone(_midi(ch[0] - 12), beat * 2, sr, (1.0, 0.5), decay=1.5) * 0.30, b * bar)  # bass
        st = m["style"]
        if st == "pluck":
            seq = [ch[0], ch[1], ch[2], ch[1] + 12, ch[2], ch[1], ch[0] + 12, ch[2]]
            for k, note in enumerate(seq):
                put(_tone(_midi(note + 12), beat, sr, decay=6.0) * 0.16, b * bar + k * beat / 2)
            put(_tone(_midi(ch[0] - 12), beat, sr, (1.0, 0.5), decay=2.0) * 0.22, b * bar + 2 * beat)
        elif st == "piano":
            for k, note in enumerate([ch[0], ch[2], ch[1] + 12, ch[2]]):
                put(_tone(_midi(note + 12), beat * 2.5, sr, (1.0, 0.4, 0.2, 0.1), decay=1.2) * 0.17, b * bar + k * beat)
        elif st == "pulse":
            for k in range(8):
                put(_tone(_midi(ch[0] - 12), beat / 2, sr, (1.0, 0.6, 0.3), decay=7.0) * 0.26, b * bar + k * beat / 2)
            for k in range(4):
                put(_kick(sr, 0.35), b * bar + k * beat)
        elif st == "tense":
            for k in range(4):
                put(_tone(_midi(ch[2] + 24), beat * 0.9, sr, (1.0, 0.2), decay=4.0) * 0.07, b * bar + k * beat)
            put(_kick(sr, 0.3), b * bar)
        elif st == "horror":  # nhịp tim thình thịch + tiếng cao rợn người + nốt chói lệch tông
            put(_tone(_midi(ch[1] + 36), bar, sr, (1.0,), decay=0.6, attack=0.9) * 0.10, b * bar + beat)
            put(_tone(_midi(ch[1] + 37), bar, sr, (1.0,), decay=0.6, attack=0.9) * 0.07, b * bar + beat)
            put(_kick(sr, 0.45), b * bar)
            put(_kick(sr, 0.3), b * bar + 0.28)
            put(_kick(sr, 0.45), b * bar + 2 * beat)
            put(_kick(sr, 0.3), b * bar + 2 * beat + 0.28)
            if b % 2 == 1:
                put(_tone(_midi(ch[0] - 12), 2.5, sr, (1.0, 0.7, 0.4), decay=1.2) * 0.3, b * bar)
                put(_tone(_midi(ch[2] + 24), 0.8, sr, (1.0, 0.5, 0.3), decay=3.0) * 0.12, b * bar + 3 * beat)
        elif st == "zither":  # đàn tranh: ngũ cung, láy nhanh
            root = ch[0] + 12
            for k in range(6):
                note = root + PENTA[int(rng.integers(0, 5))] + (12 if rng.random() < 0.3 else 0)
                put(_tone(_midi(note), beat * 1.5, sr, (1.0, 0.5, 0.25, 0.12), decay=4.0) * 0.15,
                    b * bar + k * (bar / 6) + float(rng.uniform(0, 0.04)))
    return y[:n]


def make_music(segments, out_path: str, sr=MUSIC_SR):
    """segments: [(giây bắt đầu, độ dài, mood)]. Ghép thành 1 file wav nhạc nền + hiệu ứng (vút, bùm)."""
    import wave

    import numpy as np

    total = max(st + du for st, du, _ in segments) + 0.5
    y = np.zeros(int(total * sr) + sr)
    for i, (st, du, mood) in enumerate(segments):
        seg = music_segment(mood, du + 0.6, sr, seed=i)
        n = len(seg)
        t = np.arange(n) / sr
        fade = np.minimum(1.0, np.minimum(t / 0.35, (n / sr - t) / 0.6)).clip(0)
        i0 = int(st * sr)
        y[i0:i0 + n] += (seg * fade)[: len(y) - i0]
        if i > 0:  # tiếng vút lúc chuyển cảnh
            w = sfx_whoosh(sr, seed=i)
            j = max(0, i0 - len(w) // 2)
            y[j:j + len(w)] += w[: len(y) - j]
        if mood == "shock":
            bm = sfx_boom(sr)
            y[i0:i0 + len(bm)] += bm[: len(y) - i0] * 0.8
    y = y[: int(total * sr)]
    y = 0.6 * y / (np.abs(y).max() + 1e-9)
    pcm = (y * 32767).astype(np.int16)
    with wave.open(out_path, "wb") as f:
        f.setnchannels(1)
        f.setsampwidth(2)
        f.setframerate(sr)
        f.writeframes(pcm.tobytes())
    return out_path


def make_sfx_track(durs, scene_sfx, out_path: str, sr=MUSIC_SR, xt=None):
    """Đặt tiếng hiệu ứng đúng thời điểm (cảnh nối nhau chồng XFADE_T giây)."""
    import wave

    import numpy as np

    xt = XFADE_T if xt is None else xt
    total = sum(durs) - xt * (len(durs) - 1) + 0.5
    y = np.zeros(int(total * sr) + sr * 3)
    st = 0.0
    for d_, evs in zip(durs, scene_sfx):
        for te, kind in evs:
            sig = sfx_for(kind, sr)
            if sig is None:
                continue
            i = int((st + te) * sr)
            y[i:i + len(sig)] += sig[: max(0, len(y) - i)]
        st += d_ - xt
    y = y[: int(total * sr)]
    y = np.clip(y, -1, 1)
    with wave.open(out_path, "wb") as f:
        f.setnchannels(1)
        f.setsampwidth(2)
        f.setframerate(sr)
        f.writeframes((y * 0.7 * 32767).astype(np.int16).tobytes())
    return out_path


def music_mood(emotion: str, genre: str) -> str:
    if genre == "kinh_di":
        return "horror" if emotion in ("normal", "sad") else emotion
    if genre == "co_trang" and emotion == "normal":
        return "ancient"
    return emotion


XFADE_T = 0.2  # mỗi cảnh tự nhoè ở đầu/cuối nên chỉ cần hoà ngắn
XFADE_BY_EMO = {"shock": ["fadewhite"], "sad": ["fade"], "angry": ["fade"], "normal": ["fade"]}


def video_frames(path: str) -> int:
    out = subprocess.run(["ffprobe", "-v", "error", "-count_packets", "-select_streams", "v:0", "-show_entries",
                          "stream=nb_read_packets", "-of", "csv=p=0", path], capture_output=True, text=True, check=True).stdout
    return int(out.strip().strip(","))


def join_clips(paths, frames, tf: int, emotions, out_path: str, workdir: str, draft: bool = False):
    """Nối hình, chuyển cảnh dài `tf` khung. Mỗi lần chỉ mở 2 clip rồi chép nối tiếp, nên RAM không tăng theo số clip.
    draft: hình còn được nén lại một lần nữa ở cuối (video dài) nên bước này nén nhanh, ít mất nét."""
    from concurrent.futures import ThreadPoolExecutor

    last = len(paths) - 1

    def piece(k):  # phần giữa của clip k + đoạn chuyển sang clip k+1
        out = os.path.join(workdir, f"join_{k:03d}.mp4")
        a, b = (tf if k else 0), frames[k] - (tf if k < last else 0)
        args = ["-i", paths[k]]
        fc = f"[0:v]trim=start_frame={a}:end_frame={b},setpts=PTS-STARTPTS[v]"
        if k < last:
            pool = XFADE_BY_EMO.get(emotions[k + 1], XFADE_BY_EMO["normal"])
            args += ["-t", f"{(tf + 0.5) / FPS:.4f}", "-i", paths[k + 1]]
            fc = (f"[0:v]split[x][y];[x]trim=start_frame={a}:end_frame={b},setpts=PTS-STARTPTS[body];"
                  f"[y]trim=start_frame={b},setpts=PTS-STARTPTS,fps={FPS},settb=AVTB[tail];"
                  f"[1:v]trim=end_frame={tf},setpts=PTS-STARTPTS,fps={FPS},settb=AVTB[head];"
                  f"[tail][head]xfade=transition={pool[(k + 1) % len(pool)]}:duration={tf / FPS:.5f}:offset=0,"
                  f"trim=end_frame={tf}[tr];[body][tr]concat=n=2:v=1:a=0[v]")
        run_ffmpeg([*args, "-filter_complex", fc, "-map", "[v]", "-an", "-r", str(FPS), "-frames:v",
                    str(b - a + (tf if k < last else 0)), "-c:v", "libx264",
                    *(("-preset", "ultrafast", "-crf", "16") if draft else ("-preset", "veryfast", "-crf", "21")),
                    "-pix_fmt", "yuv420p", "-video_track_timescale", "15360", out])
        return out
    with ThreadPoolExecutor(max_workers=2) as ex:
        parts = list(ex.map(piece, range(len(paths))))
    lst = os.path.join(workdir, "join.txt")
    Path(lst).write_text("".join(f"file '{p}'\n" for p in parts))
    run_ffmpeg(["-f", "concat", "-safe", "0", "-i", lst, "-c", "copy", out_path])


def join_sections(paths: list, out_path: str, workdir: str):
    """Nối các đoạn đã ghép xong, chép nguyên không nén lại."""
    lst = os.path.join(workdir, "sections.txt")
    Path(lst).write_text("".join(f"file '{p}'\n" for p in paths))
    run_ffmpeg(["-f", "concat", "-safe", "0", "-i", lst, "-c", "copy", "-movflags", "+faststart", out_path])


TG_MAX_MB = 49  # Telegram chỉ cho bot gửi file tới 50 MB


def fit_telegram(path: str, workdir: str, log=print, always: bool = False) -> str:
    """Video dài vượt giới hạn của Telegram: nén lại cho vừa. Đủ dung lượng thì giữ nguyên 1080p.
    always: file đưa vào là bản nén nhanh nên luôn nén lại."""
    if not always and os.path.getsize(path) <= TG_MAX_MB * 1024 * 1024:
        return path
    dur = media_duration(path)
    kbps = int((TG_MAX_MB - 1.5) * 8 * 1024 * 1024 / 1000 / dur) - 72  # trừ phần tiếng 64k và vỏ file
    kbps = min(kbps, 3500)
    out, told = os.path.join(workdir, "fit.mp4"), [0]

    def tell(at):
        if at - told[0] >= max(5, dur / 50):
            told[0] = at
            progress(f"đang nén video {min(at, int(dur))}/{int(dur)} giây")
    for _ in range(3):
        size = [] if kbps >= 300 else ["-vf", "scale=720:1280"]
        run_ffmpeg_timed(["-i", path, *size, "-c:v", "libx264", "-preset", "fast", "-tune", "animation", "-b:v", f"{kbps}k",
                          "-maxrate", f"{kbps * 3}k", "-bufsize", f"{kbps * 8}k", "-pix_fmt", "yuv420p",
                          "-c:a", "aac", "-b:a", "64k", "-movflags", "+faststart", out], tell)
        if os.path.getsize(out) <= TG_MAX_MB * 1024 * 1024:
            break
        kbps = int(kbps * 0.9)
    log(f"Video dài nên đã nén còn {os.path.getsize(out) / 1024 / 1024:.0f} MB để gửi được qua Telegram")
    return out


def parallel(most: int = 0) -> int:
    """Dựng mấy câu cùng lúc. Máy phụ (may_windows.py) tự đặt qua SONG_SONG vì nhiều nhân và RAM hơn VPS."""
    n = os.environ.get("SONG_SONG", "")
    if n.isdecimal() and int(n):
        return int(n)
    cores = os.cpu_count() or 1
    return min(most, cores) if most else cores


def progress(text: str):
    """Báo tiến độ; bot đọc dòng này trong log khi người dùng gõ /trangthai."""
    print(f"TIENDO {text}", flush=True)


def overlap(frames: list, xfade: float) -> int:
    """Số khung hai cảnh chồng lên nhau lúc chuyển: khung chẵn để hình và tiếng không lệch."""
    return max(1, min(round(xfade * FPS), min(frames) // 3))


def concat_videos(paths, out_path: str, workdir: str, emotions=None, music_on: bool = True, genre: str = "",
                  log=print, scene_sfx=None, xfade: float = None, music_pick: str = "",
                  music_at: float = 0.0, draft: bool = False):
    """Nối các cảnh với hiệu ứng chuyển cảnh (xfade) + nhạc nền.

    Nhạc: file của bạn trong /assets/music/*.mp3 nếu có, không thì tool tự sáng tác theo cảm xúc từng cảnh.
    music_pick: "" như trên, "auto" luôn tự sáng tác, "mood:<tên trong MOODS>" một kiểu cho cả video, "file:<tên>" đúng file đó.
    Nhạc tự nhỏ lại khi có giọng nói (sidechain).
    """
    emotions = emotions or ["normal"] * len(paths)
    xt = XFADE_T if xfade is None else xfade
    user_music = sorted(Path(ASSETS_DIR, "music").glob("*.mp3")) if Path(ASSETS_DIR, "music").is_dir() else []
    frames = [video_frames(p) for p in paths]
    tf = overlap(frames, xt)
    xt = tf / FPS
    durs = [n / FPS for n in frames]
    music = None
    mood = music_pick[5:] if music_pick.startswith("mood:") else ""
    if music_pick.startswith("file:"):
        chosen = [f for f in user_music if f.name == music_pick[5:]]
        if music_on and not chosen:
            log("Không thấy file nhạc đã chọn, dùng nhạc tự động")
        user_music = chosen or user_music
    if music_on and user_music and not mood and music_pick != "auto":
        music = str(random.choice(user_music))
    elif music_on:
        try:
            segs, st = [], 0.0
            for d_, e_ in zip(durs, emotions):
                segs.append((st, d_, mood or music_mood(e_, genre)))
                st += d_ - xt
            music = make_music(segs, os.path.join(workdir, "music.wav"))
        except Exception as e:
            log(f"Không tạo được nhạc nền: {type(e).__name__}: {str(e)[:150]}")
    sfx_path = None
    if scene_sfx and any(scene_sfx):
        try:
            sfx_path = make_sfx_track(durs, scene_sfx, os.path.join(workdir, "sfx.wav"), xt=xt)
        except Exception as e:
            log(f"Không tạo được tiếng hiệu ứng: {type(e).__name__}: {str(e)[:150]}")
    joined = os.path.join(workdir, "joined.mp4")
    join_clips(paths, frames, tf, emotions, joined, workdir, draft)
    args, fc = [], []
    for k, p in enumerate(paths):  # tiếng: cắt đúng bằng độ dài hình rồi nối
        args += ["-vn", "-i", p]
        fc.append(f"[{k}:a]aresample=44100,aformat=channel_layouts=stereo,apad,atrim=end={durs[k]:.5f}[s{k}]")
    aprev = "[s0]"
    for k in range(1, len(paths)):
        fc.append(f"{aprev}[s{k}]acrossfade=d={xt:.5f}[a{k}]")
        aprev = f"[a{k}]"
    fc.append(f"{aprev}anull[a]")
    amap = "[a]"
    if music:
        if music.endswith(".mp3"):
            args += ["-stream_loop", "-1"] + (["-ss", f"{music_at % media_duration(music):.2f}"] if music_at else [])
        args += ["-i", music]
        vol = 0.18 if music.endswith(".mp3") else 0.85
        st = "aformat=sample_rates=44100:channel_layouts=stereo"  # FFmpeg 4.4 (Ubuntu 22.04) cần ghi rõ
        fc.append(f"[a]aresample=44100,asplit=2[av][ac];[ac]{st}[asc];[{len(paths)}:a]aresample=44100,volume={vol},{st}[m0];"
                  f"[m0][asc]sidechaincompress=threshold=0.06:ratio=2.2:attack=30:release=600[m];"
                  f"[av][m]amix=inputs=2:duration=first:dropout_transition=0:normalize=0[am]")
        amap = "[am]"
    if sfx_path:  # tiếng hiệu ứng không bị nhỏ lại theo giọng nói
        idx_s = len(paths) + (1 if music else 0)
        args += ["-i", sfx_path]
        fc.append(f"[{idx_s}:a]aresample=44100,volume=0.9[sx];{amap}aresample=44100[pre];"
                  f"[pre][sx]amix=inputs=2:duration=first:dropout_transition=0:normalize=0[asx]")
        amap = "[asx]"
    fc.append(f"{amap}loudnorm=I=-15:TP=-1.5:LRA=11,aresample=44100,"
              "aformat=channel_layouts=stereo[aout]")  # âm lượng chuẩn TikTok/Shorts
    amap = "[aout]"
    args += ["-i", joined]
    v_idx = len(paths) + (1 if music else 0) + (1 if sfx_path else 0)
    run_ffmpeg([*args, "-filter_complex", ";".join(fc), "-map", f"{v_idx}:v", "-map", amap, "-c:v", "copy",
                "-c:a", "aac", "-b:a", "160k", "-movflags", "+faststart", out_path])


def render_video(script: dict, setting: str, voice: str, workdir: str, tts=synth_voice, log=print,
                 images: dict = None, bg_mode: str = "drawn", music_on: bool = True, bg_images: dict = None,
                 ai_sets: dict = None) -> str:
    images = images or {}
    bg_images = bg_images or {}
    ai_sets = ai_sets or {}
    marks = load_marks(log)
    bg_cache = {}
    _ai_bg_budget[0] = 2
    scenes = script["scenes"]
    genre = script.get("genre") or {"co_trang": "co_trang", "kinh_di": "kinh_di"}.get(setting, "hien_dai")
    if setting in ("co_trang", "kinh_di"):
        genre = setting
    old_locs = {"cung_dien", "lang_co"}
    if genre == "co_trang" or any(s_.get("location") in old_locs for s_ in scenes):
        for c in script.get("characters", []):  # cổ trang: mặc áo dài cổ, búi tóc
            c["look"] = {**c.get("look", {}), "robe": True, "glasses": False}
    tag = script.get("char_tag") or "Bạn"
    clips = []
    scene_sfx = []
    first = 0
    for i, sc in enumerate(scenes):
        log(f"Cảnh {i + 1}/{len(scenes)}: {sc['emotion']} - {sc['overlay_text']}")
        sdir = os.path.join(workdir, f"scene_{i:02d}")
        os.makedirs(sdir, exist_ok=True)
        audio = os.path.join(sdir, "voice.mp3")
        sp_voice, sp_shift = speaker_voice(script, sc, voice)
        if tts is synth_voice:  # Edge: mỗi nhân vật một giọng
            raw_words = synth_voice(sc["voice_text"], sp_voice, audio, sc["emotion"], pitch_shift=sp_shift) or []
        else:
            raw_words = tts(sc["voice_text"], voice, audio, sc["emotion"]) or []
        adur = media_duration(audio)
        dur = adur + TAIL_PAD
        env = audio_envelope(audio)
        words = pick_words(sc["voice_text"], raw_words, env, adur)
        log(f"  {len(raw_words)} mốc edge-tts / {len(sc['voice_text'].split())} chữ")
        photo = Image.open(images[i]) if i in images else None
        loc = sc["location"] = detect_location(sc, SETTING_DEFAULT_LOC.get(setting, setting))
        sc["dark"] = genre == "kinh_di" or loc in DARK_LOCS
        sc["event_marks"] = detect_events(sc)
        place = (sc.get("background") or "").strip()
        key = place or loc
        if key not in bg_cache and i in bg_images:
            bg_cache[key] = bg_images[i]
        if key not in bg_cache:
            custom = any(Path(ASSETS_DIR, "bg", f"{loc}.{e}").exists() for e in ("png", "jpg", "jpeg"))
            bg_cache[key] = None
            if bg_mode in ("ai_free", "ai_photo") and not custom:
                try:
                    bg_cache[key] = soften_background(ai_free_background(loc, log, place, photo=bg_mode == "ai_photo"))
                except Exception as e:
                    log(f"Nền AI miễn phí lỗi ({loc}), dùng nền tự vẽ: {type(e).__name__}: {str(e)[:150]}")
            if bg_cache[key] is None:
                bg_cache[key] = bg_cache.get(loc) or load_background(loc)
                bg_cache.setdefault(loc, bg_cache[key])
        bg = bg_cache[key]
        if i in bg_images:  # nền 2D phẳng TopAPI (nét, không làm mờ)
            bg = bg_images[i]
        chars = {c["name"]: c for c in script.get("characters", [])}
        main = script.get("characters", [{}])[0].get("name")
        cast = []
        for nm in sc.get("cast") or ([main] if main else []):
            c = chars.get(nm)
            if not c:
                continue
            speaking = sc.get("speaker") == nm
            lead = sc.get("speaker") == "narrator" and nm == (sc.get("cast") or [main])[0]
            emo = sc["emotion"] if (speaking or lead) else "normal"
            cast.append({"name": nm, "tag": c["tag"], "look": c["look"], "speaking": speaking, "emotion": emo,
                         "pose": pose_for(sc, nm, speaking or lead),
                         "timeline": pose_timeline(sc, nm, speaking or lead), "ai": ai_sets.get(c.get("ai_id")),
                         "moves": move_timeline(sc, nm, speaking or lead), "run": is_running(sc, nm)})
        r = SceneRenderer(bg, setting, sc, i, len(scenes), tag, words, dur, load_char_png(sc["emotion"]), env, photo,
                          cast or None)
        scene_sfx.append([(te, kind) for te, kind, _, _ in r.events])
        clip = os.path.join(sdir, "clip.mp4")
        build_scene_video(r, audio, clip, dur, marks, first)
        first += math.ceil(dur * FPS) - round(XFADE_T * FPS)
        clips.append(clip)
    final = os.path.join(workdir, "final.mp4")
    concat_videos(clips, final, workdir, [s["emotion"] for s in scenes], music_on=music_on, genre=genre, log=log,
                  scene_sfx=scene_sfx)
    return final


# ---------------------------------------------------------------------------
# Ảnh AI + giọng AI (tuỳ chọn, cần key riêng; thiếu/lỗi thì quay về cách cũ)
# ---------------------------------------------------------------------------

IMG_STYLES = {
    "cartoon": "flat 2D cartoon illustration, Vietnamese storytelling TikTok style, clean bold outlines, warm cinematic "
               "lighting, detailed cozy background, expressive faces, consistent character design",
    "anime": "high quality anime illustration, cinematic composition, soft lighting, detailed background, "
             "expressive faces, consistent character design",
    "real": "photorealistic cinematic film still, 35mm, natural lighting, shallow depth of field, Vietnamese people "
            "and Vietnamese everyday setting, realistic skin texture, emotional expression",
}
EMO_EN = {"normal": "calm natural expression", "angry": "angry furious expression, frowning",
          "shock": "shocked expression, wide eyes, mouth open", "sad": "sad expression, teary eyes"}


def image_prompt(script: dict, scene: dict, style: str) -> str:
    parts = [IMG_STYLES.get(style, IMG_STYLES["cartoon"])]
    if script.get("character_desc"):
        parts.append(f"Main character: {script['character_desc']}")
    if script.get("setting_desc"):
        parts.append(f"Setting: {script['setting_desc']}")
    parts.append(f"Scene: {scene.get('image_prompt') or scene['voice_text']}")
    parts.append(f"Main character has {EMO_EN.get(scene['emotion'], '')}")
    parts.append("vertical 9:16 composition, subject in upper-middle of frame, no text, no letters, no captions, no watermark")
    return ". ".join(parts)


def gen_image(prompt: str, out_path: str, cfg: dict):
    import base64

    from openai import OpenAI

    client = OpenAI(api_key=cfg["img_api_key"], base_url=cfg.get("img_base_url") or None, timeout=180, max_retries=1)
    model = cfg.get("img_model") or "gpt-image-1"
    size = "1024x1792" if "dall-e-3" in model else "1024x1536"
    r = client.images.generate(model=model, prompt=prompt, size=size, n=1)
    d = r.data[0]
    if getattr(d, "b64_json", None):
        data = base64.b64decode(d.b64_json)
    elif getattr(d, "url", None):
        data = requests.get(d.url, timeout=120).content
    else:
        raise RuntimeError("API ảnh không trả về ảnh")
    with open(out_path, "wb") as f:
        f.write(data)
    Image.open(out_path).verify()


def gen_images(script: dict, cfg: dict, workdir: str, log=print) -> dict:
    """Tạo ảnh song song cho mọi cảnh. Trả về {index: path}; cảnh lỗi thì bỏ qua (dùng nền tự vẽ)."""
    from concurrent.futures import ThreadPoolExecutor

    style = cfg.get("img_style") or "cartoon"
    jobs = {i: (image_prompt(script, sc, style), os.path.join(workdir, f"img_{i:02d}.png"))
            for i, sc in enumerate(script["scenes"])}
    out, errors = {}, []

    def work(i):
        prompt, path = jobs[i]
        for attempt in range(2):
            try:
                gen_image(prompt, path, cfg)
                return i, path, None
            except Exception as e:
                err = e
                time.sleep(3)
        return i, None, err

    with ThreadPoolExecutor(max_workers=4) as ex:
        for i, path, err in ex.map(work, jobs):
            if path:
                out[i] = path
            else:
                errors.append(f"cảnh {i + 1}: {type(err).__name__}: {str(err)[:200]}")
    if errors:
        log("Ảnh AI lỗi: " + " | ".join(errors))
    return {"images": out, "errors": errors}


TTS_INSTRUCT = {
    "normal": "Giọng kể chuyện tiếng Việt tự nhiên, ấm, có nhịp, nhấn vào từ quan trọng, ngắt nghỉ ở dấu phẩy.",
    "angry": "Giọng tiếng Việt bực tức, gay gắt, nói nhanh và mạnh, nhấn mạnh từng chữ.",
    "shock": "Giọng tiếng Việt kinh ngạc, sửng sốt, lên giọng, ngập ngừng ở dấu ba chấm rồi bật ra.",
    "sad": "Giọng tiếng Việt buồn, chậm, trầm, nghèn nghẹn, ngắt nghỉ dài.",
}
ELEVEN_SETTINGS = {
    "normal": {"stability": 0.45, "similarity_boost": 0.8, "style": 0.35},
    "angry": {"stability": 0.25, "similarity_boost": 0.8, "style": 0.75},
    "shock": {"stability": 0.25, "similarity_boost": 0.8, "style": 0.7},
    "sad": {"stability": 0.4, "similarity_boost": 0.8, "style": 0.6},
}


def tts_openai(text, out_path, emotion, cfg):
    from openai import OpenAI

    client = OpenAI(api_key=cfg["tts_api_key"], base_url=cfg.get("tts_base_url") or None, timeout=120, max_retries=1)
    model = cfg.get("tts_model") or "gpt-4o-mini-tts"
    kw = dict(model=model, voice=cfg.get("tts_voice") or "coral", input=text, response_format="mp3")
    if "gpt-4o" in model:
        kw["instructions"] = TTS_INSTRUCT.get(emotion, TTS_INSTRUCT["normal"])
    r = client.audio.speech.create(**kw)
    with open(out_path, "wb") as f:
        f.write(r.content)
    return []  # không có mốc chữ -> căn theo tiếng thật


def tts_eleven(text, out_path, emotion, cfg):
    import base64

    voice_id = cfg.get("tts_voice") or "21m00Tcm4TlvDq8ikWAM"
    base = (cfg.get("tts_base_url") or "https://api.elevenlabs.io").rstrip("/")
    r = requests.post(
        f"{base}/v1/text-to-speech/{voice_id}/with-timestamps?output_format=mp3_44100_128",
        headers={"xi-api-key": cfg["tts_api_key"], "Content-Type": "application/json"},
        json={"text": text, "model_id": cfg.get("tts_model") or "eleven_multilingual_v2",
              "voice_settings": {**ELEVEN_SETTINGS.get(emotion, ELEVEN_SETTINGS["normal"]), "use_speaker_boost": True}},
        timeout=180,
    )
    if not r.ok:
        raise RuntimeError(f"ElevenLabs lỗi {r.status_code}: {r.text[:300]}")
    j = r.json()
    with open(out_path, "wb") as f:
        f.write(base64.b64decode(j["audio_base64"]))
    al = j.get("alignment") or j.get("normalized_alignment") or {}
    chars = al.get("characters") or []
    starts = al.get("character_start_times_seconds") or []
    ends = al.get("character_end_times_seconds") or []
    words, cur, st, en = [], "", None, None
    for c, s, e in zip(chars, starts, ends):
        if c.isspace():
            if cur:
                words.append({"text": cur, "start": st, "end": en})
            cur, st = "", None
        else:
            cur += c
            st = s if st is None else st
            en = e
    if cur:
        words.append({"text": cur, "start": st, "end": en})
    return words


TP_TTS_SPEED = {"normal": 100, "angry": 110, "shock": 106, "sad": 90}
_tp_voice_cache = {}


def topapi_voices(service: str = "voice") -> dict:
    """Giọng TopAPI theo giới tính: {"male": [id...], "female": [id...], "names": {id: tên}}.
    service "voice": id dạng v2.*; "chatgpt-tts": giọng ChatGPT (cove, ember...), giới tính lấy theo tên trùng bên "voice"."""
    if service not in _tp_voice_cache:
        r = requests.get(f"{TOPAPI_BASE}/public/v1/voices", timeout=30)
        r.raise_for_status()
        j = r.json()
        gender = {}
        out = {"male": [], "female": [], "names": {}}
        for v in (j.get("voice") or {}).get("voices") or []:
            g = "female" if str(v.get("gender", "")).lower() in ("nữ", "nu", "female") else "male"
            gender[str(v.get("name") or v.get("displayName") or "").lower()] = g
            if service == "voice" and v.get("id"):
                out[g].append(v["id"])
                out["names"][v["id"]] = v.get("name") or v["id"]
        if service == "chatgpt-tts":
            for v in (j.get("chatgpt-tts") or {}).get("voices") or []:
                if v.get("id"):
                    g = gender.get(str(v.get("name") or "").lower(), "male")
                    out[g].append(v["id"])
                    out["names"][v["id"]] = v.get("name") or v["id"]
        _tp_voice_cache[service] = out
    return _tp_voice_cache[service]


def tts_topapi(text: str, out_path: str, key: str, voice_id: str, speed: int = 100, service: str = "voice"):
    """Giọng đọc TopAPI (giống người thật, 45đ/phút): tạo job, chờ xong, tải file mp3."""
    import uuid

    h = {"Authorization": f"Bearer {key}", "Content-Type": "application/json", "Idempotency-Key": str(uuid.uuid4())}
    body = {"text": text, "service": service, "voice": voice_id, "language": "vi"}
    if service == "voice":
        body["speed"] = speed
    for attempt in range(4):
        r = requests.post(f"{TOPAPI_BASE}/public/v1/tts/generate", headers=h, json=body, timeout=60)
        if r.status_code in (429, 502, 503, 504):
            time.sleep(float(r.headers.get("Retry-After") or 5))
            continue
        break
    if r.status_code == 401:
        raise TopAPIError("Key TopAPI sai hoặc đã hết hạn (401)")
    if not r.ok:
        raise TopAPIError(f"TopAPI giọng đọc lỗi {r.status_code}: {r.text[:300]}")
    j = r.json()
    res = j
    status_url = j.get("status_url") or (f"/public/v1/jobs/{j.get('job_id')}" if j.get("job_id") else None)
    if status_url and str(j.get("status") or "").lower() != "completed":
        if status_url.startswith("/"):
            status_url = TOPAPI_BASE + status_url
        t0 = time.time()
        while True:
            if time.time() - t0 > 240:
                raise TopAPIError("TopAPI đọc giọng quá lâu")
            time.sleep(2.5)
            g = requests.get(status_url, headers={"Authorization": f"Bearer {key}"}, timeout=60)
            if g.status_code in (429, 502, 503, 504):
                continue
            res = g.json()
            st = str(res.get("status") or "").lower()
            if st in ("completed", "succeeded", "success", "done"):
                break
            if st in ("failed", "timeout", "error", "cancelled", "canceled"):
                raise TopAPIError(f"TopAPI đọc giọng thất bại: {str(res.get('result') or res.get('error') or st)[:300]}")
    rr = res.get("result") if isinstance(res.get("result"), dict) else res
    url = rr.get("audio_url") or rr.get("audioUrl") or rr.get("url")
    if not url:
        raise TopAPIError(f"TopAPI không trả về file giọng: {str(res)[:300]}")
    d = requests.get(url, timeout=120)
    d.raise_for_status()
    raw = out_path + ".src"
    with open(raw, "wb") as f:
        f.write(d.content)
    subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-i", raw, "-ar", "24000", "-ac", "1", out_path], check=True)
    os.remove(raw)
    return []


def make_topapi_tts(story: dict, narrator_voice: str, key: str, log=print, service: str = "chatgpt-tts",
                    narrator_pick: str = ""):
    """Giọng TopAPI cho cả truyện: người dẫn chuyện theo giọng nam/nữ đã chọn (hoặc giọng chỉ định),
    mỗi nhân vật một giọng riêng."""
    vs = topapi_voices(service)
    narr_g = "female" if "HoaiMy" in narrator_voice else "male"
    pools = {g: list(vs[g]) for g in ("male", "female")}
    by_name = {n.lower(): i for i, n in vs["names"].items()}
    pick = by_name.get(narrator_pick.strip().lower()) or (narrator_pick if narrator_pick in vs["names"] else "")
    narr = pick or (pools[narr_g][0] if pools[narr_g] else (pools["male"] + pools["female"])[0])
    assigned = {}
    for c in story.get("characters", []):
        g = "female" if c.get("gender") == "female" else "male"
        free = [v for v in pools[g] if v != narr and v not in assigned.values()] or [v for v in pools[g] if v != narr]
        if free:
            assigned[c["name"]] = free[0]
    state = {"warned": False}

    def tts(text, voice, out_path, emotion="normal", shot=None):
        who = (shot or {}).get("speaker") or "narrator"
        vid = assigned.get(who, narr)
        try:
            return tts_topapi(text, out_path, key, vid, TP_TTS_SPEED.get(emotion, 100), service=service)
        except Exception as e:
            if not state["warned"]:
                log(f"Giọng TopAPI lỗi, dùng giọng Edge thay thế: {type(e).__name__}: {str(e)[:200]}")
                state["warned"] = True
            v, shift = speaker_voice(story, shot or {}, voice) if shot else (voice, 0)
            return synth_voice(text, v, out_path, emotion, pitch_shift=shift)

    tts.story_aware = True
    tts.errors = state
    return tts


def make_zero_tts(narrator: str, log=print):
    """Giọng ZeroTTS (giong_that.py): đọc cả truyện một lượt ngay trên máy. Lỗi thì cả truyện quay về giọng Edge."""
    def whole_story(story, voice, workdir):
        import giong_that

        try:
            return giong_that.read_story(story, narrator, workdir)
        except Exception as e:
            log(f"Giọng {giong_that.VOICES[narrator][0]} lỗi nên video dùng giọng cũ: {type(e).__name__}: {str(e)[-300:]}")
            return story_voices(story, voice, workdir)

    def tts(text, voice, out_path, emotion="normal"):
        return synth_voice(text, voice, out_path, emotion)

    tts.whole_story = whole_story
    return tts


def make_tts(cfg: dict, log=print):
    """Trả về hàm tts(text, voice, out, emotion) theo nhà cung cấp; lỗi thì quay về edge-tts."""
    provider = (cfg.get("tts_provider") or "edge").lower()
    if provider == "zero":
        return make_zero_tts(cfg.get("tts_voice") or "kimoanh", log)
    if provider == "edge" or not cfg.get("tts_api_key"):
        return synth_voice
    fn = tts_eleven if provider == "elevenlabs" else tts_openai
    state = {"warned": False}

    def tts(text, voice, out_path, emotion="normal"):
        try:
            return fn(text, out_path, emotion, cfg)
        except Exception as e:
            if not state["warned"]:
                log(f"Giọng AI lỗi, dùng edge-tts thay thế: {type(e).__name__}: {str(e)[:300]}")
                state["warned"] = True
            return synth_voice(text, voice, out_path, emotion)

    tts.errors = state
    return tts


# ---------------------------------------------------------------------------
# Giọng OmniVoice (mã nguồn mở, engine mặc định của VoiceStudio) chạy trên GPU Modal
# ---------------------------------------------------------------------------

tts_image = (
    modal.Image.debian_slim(python_version="3.12")
    .apt_install("ffmpeg", "libsndfile1")
    .pip_install("torch==2.8.0", "torchaudio==2.8.0",
                 extra_index_url="https://download.pytorch.org/whl/" + ("cu128" if os.environ.get("OMNIVOICE_GPU") == "1" else "cpu"))
    .pip_install("omnivoice", "soundfile", "numpy")
    .env({"HF_HOME": "/cache/hf"})
)
hf_cache = modal.Volume.from_name("story-2d-hf-cache", create_if_missing=True)
OMNI_SPEED = {"normal": 1.0, "angry": 1.1, "shock": 1.05, "sad": 0.88}


# Mặc định chạy OmniVoice bằng CPU (không cần thẻ thanh toán). Có thẻ thì đặt biến repo OMNIVOICE_GPU=1 để dùng GPU T4.
# Đặt ENABLE_OMNIVOICE=0 để tắt hẳn.
ENABLE_OMNIVOICE = os.environ.get("ENABLE_OMNIVOICE", "1") != "0"
OMNIVOICE_GPU = os.environ.get("OMNIVOICE_GPU") == "1"


class OmniVoiceTTS:
    @modal.enter()
    def load(self):
        import torch
        from omnivoice import OmniVoice

        if torch.cuda.is_available():
            self.model = OmniVoice.from_pretrained("k2-fsa/OmniVoice", device_map="cuda:0", dtype=torch.float16)
            self.steps = 32
        else:
            torch.set_num_threads(os.cpu_count() or 8)
            self.model = OmniVoice.from_pretrained("k2-fsa/OmniVoice", device_map="cpu", dtype=torch.float32)
            self.steps = 16  # CPU: ít bước hơn cho nhanh
        hf_cache.commit()

    @modal.method()
    def speak_all(self, texts: list, emotions: list, gender: str = "female") -> list:
        """Đọc mọi cảnh bằng cùng một giọng. Trả về list bytes WAV 24kHz."""
        import io

        import soundfile as sf

        sr = self.model.sampling_rate or 24000

        def wav_bytes(a):
            buf = io.BytesIO()
            sf.write(buf, a, sr, format="WAV")
            return buf.getvalue()

        # Giọng mẫu riêng (nếu có): /assets/voices/<gender>.wav + .txt
        ref = Path(ASSETS_DIR, "voices", f"{gender}.wav")
        prompt = None
        if ref.exists():
            ref_txt = Path(ASSETS_DIR, "voices", f"{gender}.txt")
            prompt = self.model.create_voice_clone_prompt(
                str(ref), ref_txt.read_text(encoding="utf-8").strip() if ref_txt.exists() else None)
        out = []
        for i, (text, emo) in enumerate(zip(texts, emotions)):
            kw = dict(text=text, language="vi", speed=OMNI_SPEED.get(emo, 1.0), num_step=self.steps)
            if prompt is not None:
                kw["voice_clone_prompt"] = prompt
            else:
                kw["instruct"] = f"{gender}, young adult, moderate pitch"
            audio = self.model.generate(**kw)[0]
            out.append(wav_bytes(audio))
            if prompt is None and i == 0:
                # Lấy câu đầu làm giọng mẫu để các cảnh sau giữ nguyên một giọng
                import torch

                wav = torch.from_numpy(audio).float().unsqueeze(0)
                prompt = self.model.create_voice_clone_prompt((wav, sr), text)
        return out


if ENABLE_OMNIVOICE:
    _hw = {"gpu": "T4"} if OMNIVOICE_GPU else {"cpu": 8.0, "memory": 16384}
    OmniVoiceTTS = app.cls(image=tts_image, volumes={"/cache": hf_cache, ASSETS_DIR: assets_volume},
                           timeout=1800, scaledown_window=60, **_hw)(OmniVoiceTTS)


def make_omnivoice_tts(script: dict, voice: str, log=print):
    """Gọi GPU một lần cho cả video, rồi trả về hàm tts đọc từ kết quả. Lỗi thì quay về edge-tts."""
    gender = "male" if "NamMinh" in voice else "female"
    scenes = script["scenes"]
    try:
        try:
            cls = modal.Cls.from_name(APP_NAME, "OmniVoiceTTS")
            cls.hydrate()
        except Exception:
            raise RuntimeError("OmniVoice chưa được deploy (biến ENABLE_OMNIVOICE=0?)")
        wavs = cls().speak_all.remote([s["voice_text"] for s in scenes], [s["emotion"] for s in scenes], gender)
    except Exception as e:
        log(f"OmniVoice lỗi, dùng edge-tts thay thế: {type(e).__name__}: {str(e)[:300]}")
        return synth_voice
    by_text = {}
    for s, w in zip(scenes, wavs):
        by_text.setdefault(s["voice_text"], w)

    def tts(text, voice_, out_path, emotion="normal"):
        data = by_text.get(text)
        if not data:
            return synth_voice(text, voice_, out_path, emotion)
        tmp = out_path + ".wav"
        with open(tmp, "wb") as f:
            f.write(data)
        run_ffmpeg(["-i", tmp, "-af", "silenceremove=start_periods=1:start_threshold=-45dB", "-ar", "44100",
                    "-b:a", "160k", out_path])
        return []  # căn phụ đề theo tiếng thật

    return tts


# ---------------------------------------------------------------------------
# 5) Telegram
# ---------------------------------------------------------------------------

def tg_send_message(token: str, chat_id: str, text: str):
    if not token or not chat_id:
        return
    try:
        requests.post(f"https://api.telegram.org/bot{token}/sendMessage",
                      data={"chat_id": chat_id, "text": text[:4000]}, timeout=30)
    except Exception as e:
        print("Telegram sendMessage lỗi:", e)


def tg_send_audio(token: str, chat_id: str, path: str, title: str, caption: str = ""):
    with open(path, "rb") as f:
        r = requests.post(f"https://api.telegram.org/bot{token}/sendAudio",
                          data={"chat_id": chat_id, "title": title[:60], "caption": caption[:1000]},
                          files={"audio": (f"{title[:30]}.mp3", f, "audio/mpeg")}, timeout=120)
    if not r.ok:
        raise RuntimeError(f"Telegram sendAudio lỗi {r.status_code}: {r.text[:300]}")


def save_copy(path: str) -> bool:
    """Giữ một bản video trên máy. local_run.keep_copy thay hàm này khi chạy trên VPS; nơi khác thì không giữ."""
    return False


def tg_send_video(token: str, chat_id: str, path: str, caption: str, size: tuple = (W, H)):
    with open(path, "rb") as f:
        r = requests.post(
            f"https://api.telegram.org/bot{token}/sendVideo",
            data={"chat_id": chat_id, "caption": caption[:1000], "supports_streaming": "true",
                  "width": str(size[0]), "height": str(size[1])},
            files={"video": ("story.mp4", f, "video/mp4")},
            timeout=600,
        )
    if not r.ok:
        raise RuntimeError(f"Telegram sendVideo lỗi {r.status_code}: {r.text[:500]}")


# ---------------------------------------------------------------------------
# TopAPI (topapi.tech): nhân vật AI lưu lại để dùng nhiều video + ảnh nền 2D phẳng
# ---------------------------------------------------------------------------

TOPAPI_BASE = "https://topapi.tech"
chars_store = modal.Dict.from_name("story-2d-chars", create_if_missing=True)  # thông tin nhân vật đã lưu
AI_CHAR_DIR = "ai_chars"  # /assets/ai_chars/<id>/<tư thế>.png (đã tách nền)
TP_BG_DIR = "bg_tp"  # /assets/bg_tp/<địa điểm>_<mã>.png
TP_BG_MAX_PER_LOC = 6  # mỗi địa điểm lưu tối đa 6 nền, đủ rồi thì chỉ dùng lại
TP_BG_NEW_PER_VIDEO = 4  # mỗi video tạo mới tối đa 4 nền

# Phong cách giống kênh kể chuyện "Dev ở Topapi.tech": hoạt hình 2D phẳng, viền đen dày, màu trơn
TP_CHAR_STYLE = ("flat 2D vector cartoon character for a TikTok storytelling animation, thick bold black outlines, "
                 "flat solid colors with no shading and no gradients, simple clean shapes, big round head, round "
                 "beige face with small round ears, small solid black dot eyes, short thick black eyebrows, small "
                 "simple mouth, simple hair shape, simple body with slightly short legs, full body visible from the top "
                 "of the head to the shoes, centered, alone, on a plain solid flat pure magenta background (#FF00FF), "
                 "nothing else in the image, no floor, no shadow, no text, no letters, no watermark")
TP_BG_STYLE = ("flat 2D vector cartoon background for a TikTok storytelling animation, thick bold dark outlines, flat "
               "solid colors with no gradients and no textures, simple clean geometric shapes, few props, soft muted "
               "palette (warm beige walls, light blue, grey, a few bright accents), straight-on eye-level front view, "
               "the floor starts at 65% of the image height and fills the bottom part, plenty of empty floor space in "
               "the middle for characters, empty scene with no people and no characters, absolutely no text, no "
               "letters, no numbers, no writing on signs, no logos, no watermark")

# Tư thế cần tạo cho mỗi nhân vật. Ảnh đầu (stand) làm ảnh gốc, các ảnh sau giữ cùng khuôn mặt nhờ ảnh tham chiếu.
TP_POSES = {
    "stand": "standing straight facing the viewer, arms relaxed down at the sides, calm neutral expression, mouth closed",
    "talk": "exactly the same picture: same pose, same framing, same size, standing straight facing the viewer, arms "
            "relaxed down at the sides; the only change is the mouth is open as if talking",
    "angry": "standing facing the viewer, angry furious expression, frowning eyebrows slanted down, mouth open "
             "shouting, clenched fists",
    "shock": "standing facing the viewer, shocked surprised expression, wide open eyes, round open mouth, both hands "
             "raised near the face",
    "sad": "standing facing the viewer, sad expression, eyebrows slanted up, tears, looking down, shoulders dropped",
    "sit": "sitting on a simple wooden chair facing the viewer, hands on the knees, calm expression, the whole chair "
           "is visible",
    "walk": "walking to the right, side view facing right, one leg forward and one leg back, arms swinging, calm "
            "expression",
    "phone": "standing facing the viewer, holding a smartphone to the ear with one hand, talking on the phone",
    "write": "sitting on a chair at a small wooden desk facing the viewer, writing in a notebook with a pen, looking "
             "down at the notebook, the whole desk and chair are visible",
    "type": "sitting on an office chair behind a desk, facing the viewer, typing on the keyboard of an open laptop "
            "that stands on the desk with its back towards the viewer, eyes looking at the laptop screen, focused "
            "expression, the whole desk is visible",
    "tired": "exactly the same desk, laptop and chair as in reference image 2: sitting behind the desk facing the "
             "viewer, exhausted and tired, rubbing the eyes with one hand, eyebrows slanted up, shoulders dropped, "
             "small sweat drops",
    "eat": "sitting on a small stool at a low round table facing the viewer, holding a bowl of rice and chopsticks, "
           "eating",
    "lie": "lying on his or her back in a simple single bed seen from the side, head on a pillow on the left, "
           "blanket up to the chest, eyes open, the whole bed is visible",
}
# Khung hành động thứ 2 của mỗi tư thế: lật qua lại giữa ảnh gốc và ảnh này để tay chân cử động thật
TP_MOTION = {
    "walk": "the next step of the walk: now the OTHER leg is forward and the OTHER arm swings forward",
    "type": "both hands are lifted a little above the keyboard in a different typing position, fingers spread, "
            "head leaning slightly forward towards the screen",
    "write": "the hand with the pen has moved further along the line of the notebook, head tilted a little",
    "eat": "the chopsticks are lifted up to the open mouth with some rice, bowl held higher",
    "phone": "the free hand is raised to chest height with the palm open, gesturing while talking, mouth open",
    "talk": "one hand is raised to chest height with the palm open, explaining something, mouth open talking",
}
for _p, _d in TP_MOTION.items():
    TP_POSES[f"{_p}_b"] = (f"exactly the same picture as reference image 2: same character, same framing, same size, "
                           f"same furniture and objects, same facing direction; the only change: {_d}")
MOTION_BASE = {f"{_p}_b": _p for _p in TP_MOTION}
# Kích thước chuẩn (theo nhân vật tự vẽ): chiều cao khi đứng, khi ngồi; khi nằm thì theo chiều ngang
TP_POSE_SIZE = {"sit": ("h", 820), "write": ("h", 820), "type": ("h", 820), "tired": ("h", 820), "type_b": ("h", 820),
                "write_b": ("h", 820), "eat_b": ("h", 760), "eat": ("h", 760), "lie": ("w", 940)}
TP_STAND_H = 990
TP_SERVICE_MODEL = {"gemini": "gemini-3.1-flash-image", "chatgpt": "chatgpt-image-2"}


class TopAPIError(RuntimeError):
    pass


_tp_catalog = [0.0, None]


def topapi_service(pref: str = "auto") -> tuple:
    """Chọn dịch vụ ảnh đang mở: Banana 2 (gemini) nếu có, không thì ChatGPT Image 2.6, rồi Grok."""
    if time.time() - _tp_catalog[0] > 600 or _tp_catalog[1] is None:
        try:
            r = requests.get(f"{TOPAPI_BASE}/public/v1/models", timeout=30)
            _tp_catalog[1] = r.json().get("availability", {}).get("image", {}).get("services", {})
            _tp_catalog[0] = time.time()
        except Exception:
            _tp_catalog[1] = _tp_catalog[1] or {}
    open_ = _tp_catalog[1] or {}
    order = ["gemini", "chatgpt", "grok"]
    if pref in order:
        order.remove(pref)
        order.insert(0, pref)
    for s in order:
        if open_.get(s, not open_):  # không đọc được danh mục thì cứ thử theo thứ tự
            return s
    return order[0]


def _tp_body(service: str, prompt: str, refs, aspect: str) -> dict:
    body = {"prompt": prompt, "service": service, "aspectRatio": aspect}
    if service == "gemini":
        body["imageModel"] = TP_SERVICE_MODEL["gemini"]
    elif service == "chatgpt":
        body["quality"] = "medium"
    elif service == "grok":
        body["imageQuality"] = "medium"
    if refs:
        body["images"] = list(refs)
    return body


def _find_image_url(obj):
    """Tìm link ảnh trong kết quả job (result.imageUrl / urls / images...)."""
    if isinstance(obj, str):
        return obj if obj.startswith(("http://", "https://", "data:image")) else None
    if isinstance(obj, dict):
        for k in ("imageUrl", "image_url", "url", "urls", "images", "image", "output", "data"):
            if k in obj:
                u = _find_image_url(obj[k])
                if u:
                    return u
        for v in obj.values():
            u = _find_image_url(v)
            if u:
                return u
    if isinstance(obj, list):
        for v in obj:
            u = _find_image_url(v)
            if u:
                return u
    return None


TP_PARALLEL = 15  # số ảnh vẽ cùng lúc cho cả video (nhân vật + tranh + nền)
_tp_slots = threading.BoundedSemaphore(TP_PARALLEL)
_cut_slots = threading.BoundedSemaphore(3)  # tách nền tốn RAM, không làm quá nhiều ảnh cùng lúc


def topapi_image(key: str, prompt: str, refs=None, aspect: str = "9:16", service: str = "auto", log=print,
                 timeout: float = 420) -> bytes:
    """Tạo 1 ảnh qua TopAPI. Ghi thời gian từng ảnh ra log để biết chậm ở đâu."""
    with _tp_slots:
        t0 = time.time()
        ok = False
        try:
            data = _topapi_image(key, prompt, refs, aspect, service, log, timeout)
            ok = True
            return data
        finally:
            print(f"TopAPI: {'xong' if ok else 'lỗi'} 1 ảnh sau {time.time() - t0:.0f}s", flush=True)


def _topapi_image(key: str, prompt: str, refs, aspect: str, service: str, log, timeout: float) -> bytes:
    """Gửi yêu cầu, chờ job xong rồi tải ảnh về (bytes)."""
    import base64
    import uuid

    if not key:
        raise TopAPIError("Chưa có key TopAPI")
    svc = topapi_service(service)
    ref_data = []
    for rb in refs or []:  # ảnh tham chiếu gửi dạng base64
        ref_data.append("data:image/png;base64," + base64.b64encode(rb).decode())
    headers = {"Authorization": f"Bearer {key}", "Content-Type": "application/json"}
    tried = set()
    while True:
        tried.add(svc)
        headers["Idempotency-Key"] = "s2d-" + uuid.uuid4().hex
        r = None
        for attempt in range(8):
            r = requests.post(f"{TOPAPI_BASE}/public/v1/image/generate", headers=headers,
                              json=_tp_body(svc, prompt, ref_data, aspect), timeout=120)
            if r.status_code in (429, 502, 503, 504):
                time.sleep(min(30, float(r.headers.get("Retry-After") or 5) * (attempt + 1)))
                continue
            break
        try:
            j = r.json()
        except Exception:
            j = {"message": r.text[:300]}
        code = str(j.get("code") or j.get("error") or "")
        if r.status_code in (400, 403, 410) and ("SERVICE" in code.upper() or "model" in code.lower()):
            nxt = next((s for s in ("chatgpt", "grok", "gemini") if s not in tried), None)
            if nxt:  # dịch vụ này đang đóng: thử dịch vụ khác
                log(f"TopAPI: {svc} không dùng được ({code}), chuyển sang {nxt}")
                if isinstance(_tp_catalog[1], dict):  # nhớ lại để các ảnh sau khỏi thử dịch vụ đang đóng
                    _tp_catalog[1][svc] = False
                svc = nxt
                continue
        if r.status_code == 401:
            raise TopAPIError("Key TopAPI sai hoặc đã hết hạn (401)")
        if r.status_code == 402 or "CREDIT" in code.upper():
            raise TopAPIError("Tài khoản TopAPI hết credits")
        if not r.ok:
            raise TopAPIError(f"TopAPI lỗi {r.status_code}: {j.get('message') or j.get('error') or j}"[:400])
        break
    job_id = j.get("job_id") or j.get("jobId") or j.get("id")
    status_url = j.get("status_url") or (f"/public/v1/jobs/{job_id}" if job_id else None)
    res = j
    if status_url and (j.get("status") or "queued") not in ("completed", "succeeded", "success"):
        if status_url.startswith("/"):
            status_url = TOPAPI_BASE + status_url
        t0 = time.time()
        while True:
            if time.time() - t0 > timeout:
                raise TopAPIError("TopAPI tạo ảnh quá lâu (hết thời gian chờ)")
            g = requests.get(status_url, headers={"Authorization": f"Bearer {key}"}, timeout=60)
            if g.status_code in (429, 502, 503, 504):
                time.sleep(5)
                continue
            res = g.json()
            st = str(res.get("status") or "").lower()
            if st in ("completed", "succeeded", "success", "done"):
                break
            if st in ("failed", "timeout", "error", "cancelled", "canceled"):
                rr = res.get("result") or {}
                raise TopAPIError(f"TopAPI tạo ảnh thất bại: {rr.get('error') or rr.get('code') or res.get('error') or st}"[:400])
            wait = float(res.get("poll_after_ms") or 3000) / 1000
            time.sleep(min(10.0, max(2.0, wait)))
    url = _find_image_url(res.get("result") if isinstance(res.get("result"), (dict, list, str)) else res) \
        or _find_image_url(res)
    if not url:
        raise TopAPIError(f"TopAPI không trả về link ảnh: {str(res)[:300]}")
    if url.startswith("data:image"):
        return base64.b64decode(url.split(",", 1)[1])
    d = requests.get(url, timeout=120)
    if not d.ok:
        raise TopAPIError(f"Không tải được ảnh TopAPI ({d.status_code})")
    return d.content


def topapi_check_key(key: str) -> dict:
    """Kiểm tra key: hỏi một job không tồn tại -> 404 là key đúng, 401 là sai."""
    try:
        r = requests.get(f"{TOPAPI_BASE}/public/v1/jobs/kiem-tra-key", headers={"Authorization": f"Bearer {key}"},
                         timeout=30)
    except Exception as e:
        return {"ok": False, "error": f"Không kết nối được TopAPI: {e}"}
    if r.status_code == 401:
        return {"ok": False, "error": "Key TopAPI sai (401). Key đúng có dạng pk_..."}
    svc = topapi_service("auto")
    names = {"gemini": "Banana 2", "chatgpt": "ChatGPT Image 2.6", "grok": "Grok Imagine"}
    return {"ok": True, "service": svc, "service_name": names.get(svc, svc)}


def cutout_bg(data: bytes):
    """Tách nhân vật khỏi nền trơn (hồng sen hoặc trắng) -> ảnh RGBA đã cắt sát."""
    import io

    import numpy as np

    im = Image.open(io.BytesIO(data)).convert("RGB")
    if max(im.size) > 1400:
        k = 1400 / max(im.size)
        im = im.resize((int(im.width * k), int(im.height * k)), Image.LANCZOS)
    a = np.asarray(im).astype(np.int32)
    border = np.concatenate([a[0], a[-1], a[:, 0], a[:, -1]])
    bg = np.median(border, axis=0)
    dist = np.sqrt(((a - bg) ** 2).sum(-1))
    chroma = bg.max() - bg.min() > 110
    if chroma:  # nền màu rực: xoá mọi chỗ cùng màu (kể cả khe giữa tay và người)
        near = dist < 95
        alpha = np.clip((dist - 70) / 70.0, 0, 1)
    else:  # nền trắng/xám: chỉ xoá vùng nền nối liền mép ảnh (giữ áo trắng, mắt trắng)
        near = dist < 40
        alpha = np.ones(dist.shape)
    lab = Image.fromarray((near * 255).astype(np.uint8), "L")
    h, w = near.shape
    seeds = [(x, y) for x in range(0, w, 16) for y in (0, h - 1)] + [(x, y) for y in range(0, h, 16) for x in (0, w - 1)]
    for s in seeds:
        if lab.getpixel(s) == 255:
            ImageDraw.floodfill(lab, s, 128)
    outside = np.asarray(lab) == 128
    if chroma:
        alpha = np.where(near, 0.0, alpha)
    alpha = np.where(outside, 0.0, alpha)
    rgb = a.astype(np.float64)
    edge = (alpha > 0) & (alpha < 1)
    rgb[edge] = rgb[edge] * 0.25 + np.array([30, 25, 25]) * 0.75  # mép lẫn màu nền -> viền tối
    out = np.dstack([np.clip(rgb, 0, 255), alpha * 255]).astype(np.uint8)
    img = Image.fromarray(out, "RGBA")
    am = img.getchannel("A").filter(ImageFilter.MinFilter(3))
    img.putalpha(am)
    # bỏ chấm lẻ: chỉ giữ phần chính
    box = am.point(lambda v: 255 if v > 40 else 0).getbbox()
    if not box:
        raise TopAPIError("Ảnh nhân vật không tách được nền")
    return img.crop(box)


def normalize_pose(img, pose: str):
    """Đưa ảnh tư thế về cùng cỡ với nhân vật tự vẽ (đứng cao ~990px)."""
    mode, size = TP_POSE_SIZE.get(pose, ("h", TP_STAND_H))
    k = size / (img.height if mode == "h" else img.width)
    k = min(k, 1000 / img.width) if mode == "h" else k
    return img.resize((max(1, int(img.width * k)), max(1, int(img.height * k))), Image.LANCZOS)


def merge_talk_head(stand, talk):
    """Ghép phần đầu (miệng mở) của ảnh talk lên ảnh stand để nhép miệng mà thân không bị giật."""
    import numpy as np

    if talk is None:
        return None
    # phần đầu: tới cổ (hàng hẹp nhất trong khoảng 18-50% chiều cao), cộng thêm một chút
    al = np.asarray(stand.getchannel("A"), dtype=np.uint8) > 100
    widths = al.sum(1).astype(np.float32)
    r0, r1 = int(stand.height * 0.18), int(stand.height * 0.5)
    neck = r0 + int(np.argmin(widths[r0:r1])) if r1 > r0 else int(stand.height * 0.32)
    hb = min(int(stand.height * 0.55), neck + int(stand.height * 0.03))
    sa = np.asarray(stand.getchannel("A").resize((stand.width // 4, stand.height // 4)), dtype=np.float32) / 255
    best = None
    for sc in (0.94, 0.97, 1.0, 1.03, 1.06):
        t2 = talk.resize((max(1, int(talk.width * stand.height / talk.height * sc)),
                          max(1, int(stand.height * sc))), Image.LANCZOS)
        ta = np.asarray(t2.getchannel("A").resize((max(1, t2.width // 4), max(1, t2.height // 4))),
                        dtype=np.float32) / 255
        for dy in range(-10, 11, 1):
            for dx in range(-12, 13, 1):
                # dịch ảnh talk (căn giữa theo trục x) rồi so phần đầu
                ox = (sa.shape[1] - ta.shape[1]) // 2 + dx
                hh = hb // 4
                ys0, ys1 = max(0, dy), hh
                if ys1 - ys0 < 10:
                    continue
                canvas = np.zeros((hh, sa.shape[1]), np.float32)
                src = ta[ys0 - dy: ys1 - dy]
                x0, x1 = max(0, ox), min(sa.shape[1], ox + ta.shape[1])
                if x1 <= x0:
                    continue
                canvas[ys0:ys0 + src.shape[0], x0:x1] = src[:, x0 - ox: x1 - ox]
                err = float(np.abs(canvas - sa[:hh]).mean())
                if best is None or err < best[0]:
                    best = (err, sc, dx * 4, dy * 4, t2)
    if best is None or best[0] > 0.12:  # đầu hai ảnh lệch nhiều quá: không nhép miệng bằng ảnh
        return None
    _, sc, dx, dy, t2 = best
    layer = Image.new("RGBA", stand.size, (0, 0, 0, 0))
    layer.paste(t2, ((stand.width - t2.width) // 2 + dx, dy), t2)
    mask = Image.new("L", stand.size, 0)
    md = ImageDraw.Draw(mask)
    fe = int(stand.height * 0.04)
    for y in range(hb):
        md.line([(0, y), (stand.width, y)], fill=255 if y < hb - fe else int(255 * (hb - y) / fe))
    out = stand.copy()
    head = Image.composite(layer, stand, mask)
    out.paste(head, (0, 0))
    return out


def _char_meta(cid: str):
    try:
        return chars_store.get(cid)
    except Exception:
        return None


def _save_meta(meta: dict):
    try:
        chars_store[meta["id"]] = meta
    except Exception:
        pass


def list_chars() -> list:
    out = []
    try:
        for k in chars_store.keys():
            m = chars_store.get(k)
            if isinstance(m, dict):
                out.append(m)
    except Exception:
        pass
    return sorted(out, key=lambda m: -m.get("created", 0))


def char_prompt(meta: dict, pose: str) -> str:
    who = "man" if meta.get("gender") == "male" else ("woman" if meta.get("gender") == "female" else "person")
    age = str(meta.get("age") or "").strip()
    desc = (meta.get("desc") or "").strip()
    base = f"A Vietnamese {who}" + (f", about {age} years old" if age.isdigit() else "") + (f": {desc}" if desc else "")
    if pose == "stand":
        return f"{TP_CHAR_STYLE}. Character: {base}. Pose: {TP_POSES['stand']}."
    return (f"Use the character in the reference image: keep exactly the same face, hairstyle, clothes, colors and "
            f"drawing style. {TP_CHAR_STYLE}. Pose: {TP_POSES[pose]}.")


def make_char_sheet(folder: Path) -> bytes:
    """Ảnh xem trước các tư thế (JPEG nhỏ) để hiện trên giao diện."""
    import io

    files = [folder / f"{p}.png" for p in TP_POSES if p not in MOTION_BASE and (folder / f"{p}.png").exists()]
    tw, th = 150, 190
    cols = 4
    rows = max(1, (len(files) + cols - 1) // cols)
    sheet = Image.new("RGB", (cols * tw, rows * th), (236, 228, 214))
    for i, f in enumerate(files):
        im = Image.open(f).convert("RGBA")
        k = min((tw - 12) / im.width, (th - 12) / im.height)
        im = im.resize((max(1, int(im.width * k)), max(1, int(im.height * k))), Image.LANCZOS)
        sheet.paste(im, ((i % cols) * tw + (tw - im.width) // 2, (i // cols) * th + (th - im.height) // 2), im)
    b = io.BytesIO()
    sheet.save(b, "JPEG", quality=82)
    return b.getvalue()


def build_character(meta: dict, key: str, service: str = "auto", log=print, poses_wanted=None,
                    keep_existing: bool = False) -> dict:
    """Tạo bộ tư thế cho một nhân vật, tách nền, lưu vào Volume. Ảnh lỗi thì thử lại 1 lần, vẫn lỗi thì bỏ qua."""
    import io
    from concurrent.futures import ThreadPoolExecutor

    cid = meta["id"]
    folder = Path(ASSETS_DIR, AI_CHAR_DIR, cid)
    folder.mkdir(parents=True, exist_ok=True)
    have = {p for p in TP_POSES if (folder / f"{p}.png").exists()} if keep_existing else set()
    if not keep_existing:
        meta.update(status="working", error="", progress="đang vẽ dáng gốc", poses=[])
        _save_meta(meta)

    def one(pose, refs):
        err = None
        for attempt in range(2):
            try:
                raw = topapi_image(key, char_prompt(meta, pose), refs=refs, aspect="9:16" if pose != "lie" else "4:3",
                                   service=service, log=log)
                (folder / f"{pose}.raw.png").write_bytes(raw)
                with _cut_slots:
                    cut = normalize_pose(cutout_bg(raw), pose)
                cut.save(folder / f"{pose}.png")
                return pose, None
            except TopAPIError as e:
                err = e
                if "401" in str(e) or "credits" in str(e) or ("quá lâu" in str(e) and pose in MOTION_BASE):
                    break  # khung phụ mà kẹt thì bỏ qua, video sau dùng tới sẽ vẽ lại
            except Exception as e:
                err = e
            time.sleep(3)
        return pose, f"{type(err).__name__}: {str(err)[:200]}"

    try:
        if "stand" not in have or not (folder / "stand.raw.png").exists():
            pose, err = one("stand", None)
            if err:
                raise TopAPIError(f"Không vẽ được dáng gốc: {err}")
        def ref_of(pose):
            im = Image.open(folder / f"{pose}.raw.png").convert("RGB")
            k = 768 / max(im.size)
            b = io.BytesIO()
            im.resize((int(im.width * k), int(im.height * k)), Image.LANCZOS).save(b, "PNG")
            return b.getvalue()
        ref = [ref_of("stand")]
        meta["progress"] = "đang vẽ các tư thế"
        _save_meta(meta)
        # có khớp xương thì tay chân tự cử động, khỏi vẽ khung thứ hai cho đi, nói, gọi điện
        full_set = [p for p in TP_POSES if puppet is None or p not in ("walk_b", "talk_b", "phone_b")]
        want = [p for p in TP_POSES if p in (poses_wanted or full_set) and p not in have and p != "stand"]
        # Ảnh vẽ dựa trên ảnh khác: mệt mỏi (cùng bàn, cùng laptop với ảnh gõ máy) và khung hành động thứ 2
        parent = {**MOTION_BASE, "tired": "type"}

        def chain(base):
            """Vẽ một tư thế gốc rồi vẽ ngay các ảnh dựa trên nó, không chờ các tư thế khác."""
            out = [one(base, ref)] if base in want else []
            kids = [p for p in want if parent.get(p) == base]
            if kids and (folder / f"{base}.raw.png").exists():
                refs = ref + [ref_of(base)]
                with ThreadPoolExecutor(max_workers=len(kids)) as kx:
                    out += kx.map(lambda p: one(p, refs), kids)
            return out
        errors = []
        bases = list(dict.fromkeys(parent.get(p, p) for p in want))
        with ThreadPoolExecutor(max_workers=max(1, len(bases))) as ex:  # số ảnh cùng lúc do _tp_slots giới hạn
            for res in ex.map(chain, bases):
                errors += [f"{pose}: {err}" for pose, err in res if err]
        poses = [p for p in TP_POSES if (folder / f"{p}.png").exists()]
        stand = Image.open(folder / "stand.png").convert("RGBA")
        if "talk" in poses:  # nhép miệng: ghép đầu miệng mở lên thân dáng đứng
            merged = merge_talk_head(stand, Image.open(folder / "talk.png").convert("RGBA"))
            if merged is not None:
                merged.save(folder / "talk_merged.png")
        sheet = make_char_sheet(folder)
        try:
            assets_volume.commit()
        except Exception:
            pass
        meta.update(status="ready", poses=poses, progress="", sheet=sheet,
                    error=("Một số tư thế lỗi (dùng dáng đứng thay): " + " | ".join(errors))[:600] if errors else "")
        _save_meta(meta)
        log(f"Đã tạo nhân vật {meta['name']}: {len(poses)}/{len(TP_POSES)} tư thế")
    except Exception as e:
        meta.update(status="failed", progress="", error=f"{type(e).__name__}: {str(e)[:400]}")
        _save_meta(meta)
        raise
    return meta


def new_char_meta(name: str, gender: str, age: str, desc: str, auto: bool = False) -> dict:
    import uuid

    return {"id": uuid.uuid4().hex[:10], "name": (name or "Nhân vật").strip()[:24], "gender": gender,
            "age": str(age or "").strip()[:3], "desc": (desc or "").strip()[:600], "status": "queued",
            "created": time.time(), "auto": auto, "poses": [], "error": "", "progress": "đang chờ"}


def load_ai_char(cid: str):
    """Ảnh các tư thế của nhân vật đã lưu: {tư thế: RGBA}."""
    folder = Path(ASSETS_DIR, AI_CHAR_DIR, cid)
    out = {}
    for p in list(TP_POSES) + ["talk_merged"]:
        f = folder / f"{p}.png"
        if f.exists():
            try:
                out[p] = Image.open(f).convert("RGBA")
            except Exception:
                pass
    return out if "stand" in out else None


def ai_pose_image(aiset: dict, pose: str, emotion: str, mouth: bool, alt: bool = False):
    """Chọn ảnh cho tư thế + cảm xúc + khẩu hình; alt = khung hành động thứ 2 (tay chân ở vị trí khác)."""
    if pose == "stand":
        if emotion in ("angry", "shock", "sad") and emotion in aiset:
            return aiset[emotion]
        if alt and "talk_b" in aiset:
            return aiset["talk_b"]
        if mouth and "talk_merged" in aiset:
            return aiset["talk_merged"]
        return aiset["stand"]
    if pose == "type" and emotion in ("sad", "tired") and "tired" in aiset:
        return aiset["tired"]
    if alt and f"{pose}_b" in aiset:
        return aiset[f"{pose}_b"]
    if pose in aiset:
        return aiset[pose]
    if pose == "type" and "write" in aiset:
        return aiset["write"]
    if pose in ("write", "eat", "type") and "sit" in aiset:
        return aiset["sit"]
    return aiset["stand"]


def poses_used(pose: str, emotion: str, speaking: bool) -> set:
    """Những ảnh ai_pose_image có thể lấy cho một hành động (kể cả ảnh gốc cần để vẽ ra nó)."""
    if pose == "walk" and emotion in ("shock", "angry", "sad"):
        if puppet is not None:
            return {"walk", emotion}  # đi vào rồi dừng lại với nét mặt đó
        pose = "stand" if emotion != "sad" else pose  # SceneRenderer cho đứng lại
    second = {"talk_b", "walk_b", "phone_b"} if puppet is None else set()  # có khớp xương thì khỏi vẽ khung thứ hai
    if pose not in TP_POSES or pose == "stand":
        if emotion in ("angry", "shock", "sad") and pose == "stand":
            return {emotion}
        return {"talk"} | (second & {"talk_b"}) if speaking else set()
    if pose == "type" and emotion == "sad":
        return {"type", "tired"}
    return {pose, f"{pose}_b"} & (set(TP_POSES) - {"walk_b", "phone_b"} | second)


class _AnyChar(dict):
    """Giả như nhân vật nào cũng đã có ảnh, để hỏi story_cast xem mỗi câu dùng tư thế gì."""

    def get(self, *_):
        return True


def missing_poses(story: dict) -> dict:
    """{tên nhân vật: tư thế video này dùng mà chưa có ảnh}. Tư thế không dùng thì để dành, không vẽ."""
    need = {}
    for sc in story["shots"]:
        if sc.get("kind") != "scene":
            continue
        for a in story_cast(story, sc, _AnyChar()):
            use = need.setdefault(a["name"], {"stand"})
            for pose in {p for _, p in a["timeline"]} | {a["pose"]}:
                use |= poses_used(pose, a["emotion"], a["speaking"])
        for nm in sc.get("cast", []):
            need.setdefault(nm, {"stand"})
    for sc in story["shots"]:  # tranh vẽ riêng chỉ cần ảnh gốc để giữ mặt
        for nm in sc.get("cast", []):
            need.setdefault(nm, {"stand"})
    out = {}
    for c in story["characters"]:
        folder = Path(ASSETS_DIR, AI_CHAR_DIR, c.get("ai_id") or "-")
        todo = {p for p in need.get(c["name"], ()) if not (folder / f"{p}.png").exists()}
        if todo:
            out[c["name"]] = todo
    return out


def assign_ai_chars(script: dict, metas: list) -> None:
    """Gắn nhân vật đã lưu vào nhân vật của kịch bản: trùng tên trước, rồi theo thứ tự (ưu tiên cùng giới tính)."""
    chars = script.get("characters", [])
    free = list(metas)
    for c in chars:
        m = next((m for m in free if m["name"].strip().lower() == c["name"].strip().lower()), None)
        if m:
            c["ai_id"] = m["id"]
            free.remove(m)
    for c in chars:
        if c.get("ai_id") or not free:
            continue
        m = next((m for m in free if not c.get("gender") or m.get("gender") == c.get("gender")), free[0])
        c["ai_id"] = m["id"]
        free.remove(m)


def cast_hint(metas: list) -> str:
    if not metas:
        return ""
    parts = []
    for m in metas:
        g = {"male": "nam", "female": "nữ"}.get(m.get("gender"), "")
        parts.append(f"{m['name']}" + (f" ({g}" + (f", {m['age']} tuổi" if m.get('age') else "") + ")" if g else ""))
    return ("Bắt buộc dùng đúng các nhân vật sau, giữ nguyên tên (nhân vật đầu là nhân vật chính): "
            + "; ".join(parts) + ". Có thể thêm tối đa 1 nhân vật phụ nếu thật cần.")


def prepare_tp_backgrounds(script: dict, setting: str, key: str, service: str, log=print) -> dict:
    """Nền 2D phẳng cho từng cảnh qua TopAPI. Lưu trong /assets/bg_tp, mỗi địa điểm tối đa 6 nền rồi dùng lại."""
    import hashlib
    from concurrent.futures import ThreadPoolExecutor

    folder = Path(ASSETS_DIR, TP_BG_DIR)
    folder.mkdir(parents=True, exist_ok=True)
    plan, todo, budget = {}, {}, TP_BG_NEW_PER_VIDEO
    used = set()
    for i, sc in enumerate(script["scenes"]):
        loc = detect_location(sc, SETTING_DEFAULT_LOC.get(setting, setting))
        place = (sc.get("background") or "").strip()
        have = sorted(folder.glob(f"{loc}_*.png"))
        key_ = f"{loc}_" + hashlib.md5((place or loc).lower().encode()).hexdigest()[:10]
        if (folder / f"{key_}.png").exists():
            plan[i] = folder / f"{key_}.png"
        elif key_ in todo:
            plan[i] = todo[key_][0]
        elif len(have) + sum(1 for k in todo if k.startswith(loc + "_")) < TP_BG_MAX_PER_LOC and budget > 0:
            budget -= 1
            path = folder / f"{key_}.png"
            todo[key_] = (path, f"{place or AI_BG_PLACES.get(loc, loc)}. {TP_BG_STYLE}")
            plan[i] = path
        elif have:
            fresh = [h for h in have if h not in used] or have
            plan[i] = random.choice(fresh)
        else:
            plan[i] = None
        if plan[i] is not None:
            used.add(plan[i])

    def work(item):
        k, (path, prompt) = item
        try:
            raw = topapi_image(key, prompt, aspect="9:16", service=service, log=log)
            import io

            im = Image.open(io.BytesIO(raw)).convert("RGB")
            fit_cover(im, W, H).save(path)
            return k, None
        except Exception as e:
            return k, f"{type(e).__name__}: {str(e)[:200]}"

    errors = []
    if todo:
        log(f"TopAPI: tạo {len(todo)} nền mới")
        with ThreadPoolExecutor(max_workers=4) as ex:
            for k, err in ex.map(work, list(todo.items())):
                if err:
                    errors.append(err)
        try:
            assets_volume.commit()
        except Exception:
            pass
    out = {}
    for i, p in plan.items():
        if p is not None and Path(p).exists():
            out[i] = Image.open(p).convert("RGB")
        else:
            loc = detect_location(script["scenes"][i], SETTING_DEFAULT_LOC.get(setting, setting))
            have = sorted(folder.glob(f"{loc}_*.png"))
            if have:
                out[i] = Image.open(random.choice(have)).convert("RGB")
    if errors:
        log("Nền TopAPI lỗi: " + errors[0])
    return out


# ---------------------------------------------------------------------------
# Kiểu video "tranh minh hoạ từng câu" (giống kênh kể chuyện mẫu): mỗi câu ~2 giây là một bức tranh
# 2D phẳng vẽ riêng bằng TopAPI, nhân vật giữ mặt nhờ ảnh tham chiếu, phụ đề 2 dòng có chữ tô vàng.
# ---------------------------------------------------------------------------

STORY_PROMPT = """Bạn là biên kịch kiêm đạo diễn phân cảnh cho video kể chuyện TikTok tiếng Việt kiểu tranh minh hoạ 2D phẳng: mỗi câu kể ngắn (khoảng 2 giây) đi kèm MỘT khung hình minh hoạ riêng, cắt nhanh liên tục.
Chỉ trả về MỘT object JSON hợp lệ, không thêm chữ nào khác:
{
  "title": "tiêu đề ngắn, gây tò mò",
  "genre": "hien_dai | co_trang | kinh_di",
  "characters": [
    {"name": "tên", "gender": "male | female", "age": 25, "look": "IN ENGLISH: hair, clothes, colors, accessories"}
  ],
  "shots": [
    {
      "text": "một câu kể hoặc câu thoại NGẮN, 5-14 chữ, đọc thành tiếng và hiện làm phụ đề",
      "speaker": "narrator hoặc đúng tên nhân vật nếu là câu nhân vật nói",
      "emotion": "normal | angry | shock | sad",
      "highlight": "MỘT từ nằm trong text để tô vàng (từ quan trọng nhất, ưu tiên con số)",
      "cast": ["tên nhân vật có mặt trong khung hình (có thể rỗng)"],
      "kind": "scene | insert",
      "place": "chỉ với scene - IN ENGLISH: the empty place behind the characters, no people (e.g. 'office corridor on the 14th floor with an elevator door on the left and a glass office door on the right'). Same place = copy the exact same sentence",
      "poses": {"tên nhân vật": "stand | sit | walk | run | type | phone | write | eat | lie"},
      "moves": {"tên nhân vật": "chỉ khi hợp: wave | point | nod | shake | shrug | think | cheer | laugh | bow | tremble"},
      "image": "chỉ với insert - IN ENGLISH: exactly what this frame shows: shot type, objects, who, colors. One or two sentences.",
      "same_as": -1,
      "reuse": "",
      "time_label": "chỉ khi câu nói tới giờ: ví dụ 08:58 SÁNG; không thì chuỗi rỗng",
      "sign": "biển nhỏ nếu cần, ví dụ TẦNG 14; không thì chuỗi rỗng"
    }
  ]
}
Quy tắc:
- 20 đến 32 shots, tổng khoảng 50-80 giây. Ngôi kể thứ hai ("bạn") như kể lại một ngày, giọng kể cuốn, chi tiết đời thường cụ thể (giờ giấc, con số, đồ vật), có cao trào và twist ở cuối, câu cuối kêu gọi theo dõi.
- Một câu dài thì tách thành nhiều shot liên tiếp, mỗi shot một khung khác nhau.
- Hai loại khung, xen kẽ nhau:
  * "scene" (ít nhất 75% số khung): nhân vật CHUYỂN ĐỘNG trên nền một nơi chốn: đi vào, đứng nói, ngồi làm việc, gọi điện, ghi chép, ăn, nằm. Ghi "place" (nền trống, không người) và "poses" đúng hành động trong câu. Nhiều khung liên tiếp ở cùng nơi thì chép y nguyên "place".
  * "insert" (tối đa 25%): tranh vẽ riêng: cận cảnh đồ vật (màn hình máy tính, điện thoại, thẻ, ly cà phê, bàn tay); chân dung cận mặt nhân vật trong một vòng tròn màu lớn trên nền trơn khi nói câu quan trọng hoặc phản ứng mạnh; khung minh hoạ ý tưởng đơn giản (biểu tượng, mũi tên) trên nền màu trơn.
- "image"/"place" phải cụ thể, không vẽ chữ hay phụ đề vào tranh. Tranh insert có nhân vật (kể cả chỉ thấy bàn tay, cánh tay) thì ghi tên nhân vật đó vào "cast" để vẽ đúng quần áo. Màn hình chỉ có các dòng kẻ, khối màu, biểu tượng.
- "same_as": nếu khung này gần như giống hệt một khung trước đó (cùng cảnh, chỉ đổi lời) thì ghi số thứ tự (bắt đầu từ 0) của khung đó để dùng lại tranh, không thì -1. Dùng lại khoảng 1/4 số khung để tiết kiệm.
- "reuse": nếu có "Kho tranh đã vẽ" bên dưới và một tranh trong kho đúng với khung này (cùng nhân vật, cùng nơi, cùng hành động) thì ghi mã tranh đó để dùng lại, không phải vẽ mới (tiết kiệm tiền); không có thì chuỗi rỗng. Nên dùng lại tranh trong kho cho các cảnh quen thuộc (vào văn phòng, ngồi bàn làm việc, cận màn hình, chân dung nhân vật...).
- emotion đúng giọng điệu từng câu VÀ đúng nét mặt nhân vật: mệt, mỏi, buồn, chán, thất vọng = sad; hoảng, sợ, giật mình, khựng lại = shock; tức, bực = angry. Chỉ dùng normal khi nhân vật bình thường hoặc vui.
- moves: động tác thêm vào tư thế để nhân vật luôn diễn đúng lời: wave = vẫy tay, point = chỉ tay, nod = gật đầu, shake = lắc đầu hoặc ngó quanh, shrug = nhún vai, think = gãi đầu suy nghĩ, cheer = nhảy mừng, laugh = cười rung người, bow = cúi đầu, tremble = run sợ. Dùng cho khoảng một nửa số khung scene; khung còn lại để {}.
- Ưu tiên hành động nhìn thấy được: đi vào, chạy đi, bật dậy, gọi điện, gõ máy. Hạn chế nhiều khung liên tiếp chỉ đứng yên.
- poses: "type" = ngồi gõ máy tính/laptop (code, sửa lỗi, nhìn màn hình); "sit" chỉ là ngồi ghế không làm gì. Không emoji."""


STORY_SIZE_LINE = "20 đến 32 shots, tổng khoảng 50-80 giây"  # câu trong STORY_PROMPT được thay theo độ dài đã chọn
STORY_LENGTHS = {"ngan": "12 đến 16 shots, tổng khoảng 30-40 giây", "vua": STORY_SIZE_LINE,
                 "dai": "38 đến 46 shots, tổng khoảng 95-120 giây"}
STORY_MAX_SHOTS = 48
# Video dài: viết dàn ý rồi viết từng phần, mỗi phần cỡ một video vừa. Khoá là số phút.
LONG_CHAPTERS = {"10": 4, "15": 6, "20": 8}  # đo thật: 6 phần ra 16 phút
LONG_SIZE = "40 đến 44 shots"
LONG_MAX_SHOTS = 640
AUDIO_MAX_SHOTS = 1300  # truyện audio 60 phút, mỗi khung một câu
LONG_INSERT_SHARE = 0.2  # video dài: ít tranh vẽ riêng hơn, chủ yếu là cảnh động dùng lại nhân vật và nền
IMAGE_PRICE = 45  # đồng mỗi ảnh, bảng giá TopAPI ngày 22/12/2026

OUTLINE_PROMPT = """Bạn là biên kịch truyện dài cho video kể chuyện tiếng Việt trên TikTok, chuyên giữ người xem tới phút cuối.
Lập dàn ý cho MỘT câu chuyện chia thành {n} phần nối liền nhau trong cùng một video. Chỉ trả về MỘT object JSON:
{{"title": "tiêu đề ngắn, gây tò mò", "genre": "hien_dai | co_trang | kinh_di",
 "characters": [{{"name": "tên", "gender": "male | female", "age": 25, "look": "IN ENGLISH: hair, clothes, colors, accessories"}}],
 "places": ["IN ENGLISH: an empty place, no people, one concrete sentence"],
 "secret": "bí mật lớn của truyện, chỉ lộ ở phần áp chót hoặc phần cuối",
 "chapters": [{{"title": "tên phần, dưới 40 ký tự", "events": "3-5 câu: chuyện gì xảy ra, ai muốn gì, bị chặn thế nào", "turn": "biến cố lật tình thế trong phần này", "cliff": "câu hỏi hoặc nguy hiểm bỏ lửng ở cuối phần"}}]}}
Quy tắc:
- Đúng {n} phần. 2 đến 4 nhân vật, nhân vật chính đứng đầu. 5 đến 8 nơi chốn, dùng đi dùng lại.
- Mỗi phần có một mục tiêu mới và làm cái giá phải trả lớn hơn phần trước. Không phần nào chỉ kể lại hay lấp chỗ trống.
- Phần 1 vào thẳng biến cố trong câu đầu tiên. Cứ hai phần thì hé một manh mối về bí mật, có manh mối đánh lạc hướng.
- Giữa truyện có một cú lật làm thay đổi cách hiểu toàn bộ phần trước. Phần áp chót là lúc tuyệt vọng nhất.
- Phần cuối trả lời hết các câu hỏi, twist phải hợp lý với các chi tiết đã gài.
- Các sự việc nối nhau bằng nguyên nhân và hậu quả, mốc thời gian và con số khớp nhau. Không emoji."""


def generate_story(topic: str, setting_name: str, api_key: str, base_url: str, model: str, hint: str = "",
                   length: str = "vua") -> dict:
    system = STORY_PROMPT.replace(STORY_SIZE_LINE, STORY_LENGTHS.get(length, STORY_SIZE_LINE))
    user = f"Bối cảnh: {setting_name}.\nChủ đề / nội dung: {topic}\n" + (hint + "\n" if hint else "") \
        + "Viết JSON theo đúng cấu trúc."
    return normalize_story(llm_json(system, user, api_key, base_url, model))


def normalize_story(data) -> dict:
    if isinstance(data, list):
        data = {"shots": data}
    raw = data.get("shots") or data.get("scenes") or []
    chars = normalize_characters(data)
    shots = []
    for s in raw:
        if not isinstance(s, dict):
            continue
        text = re.sub(r"\s+", " ", str(s.get("text") or s.get("voice_text") or "")).strip()
        if not text:
            continue
        emo = str(s.get("emotion") or "normal").strip().lower()
        try:
            same = int(s.get("same_as", -1))
        except (TypeError, ValueError):
            same = -1
        sc = {"voice_text": text[:220], "emotion": emo if emo in EMOTIONS else "normal",
              "highlight": str(s.get("highlight") or "").strip()[:30],
              "image": str(s.get("image") or s.get("image_prompt") or "").strip()[:700],
              "same_as": same if 0 <= same < len(shots) else -1,
              "reuse": re.sub(r"[^0-9a-f]", "", str(s.get("reuse") or "").lower())[:16],
              "time_label": str(s.get("time_label") or "").strip()[:30], "sign": str(s.get("sign") or "").strip()[:24],
              "kind": "scene" if str(s.get("kind") or "").strip().lower() == "scene" and str(s.get("place") or "").strip()
              else "insert", "place": str(s.get("place") or "").strip()[:300],
              "poses": {str(k).strip(): POSE_ALIASES[str(v).strip().lower()] for k, v in (
                  s.get("poses").items() if isinstance(s.get("poses"), dict) else [])
                        if str(v).strip().lower() in POSE_ALIASES}, "actions": [],
              "events": [e for e in (s.get("events") or []) if isinstance(e, dict)],
              "moves": {**{str(k).strip(): "run" for k, v in (
                  s.get("poses").items() if isinstance(s.get("poses"), dict) else [])
                           if str(v).strip().lower() in ("run", "running", "chạy")}, **read_moves(s.get("moves"))},
              "speaker": s.get("speaker"), "cast": s.get("cast") or [],
              "chapter": str(s.get("chapter") or "").strip()[:60]}
        if sc["emotion"] == "normal":  # AI hay để normal (mặt cười) cho câu mệt mỏi/hoảng sợ
            low = f" {text.lower()} "
            if any(w in low for w in EMO_WORDS["sad"]):
                sc["emotion"] = "sad"
            elif any(w in low for w in EMO_WORDS["shock"]):
                sc["emotion"] = "shock"
        normalize_cast(sc, chars)
        if sc["speaker"] != "narrator":  # "Hùng: 'Đi đi'" -> chỉ giữ lời nói, không thì đọc luôn cả tên
            said = re.fullmatch(rf"(?i:{re.escape(sc['speaker'])}|tôi)(?: nói)?\s*:\s*['\"“‘]?(.{{2,}}?)['\"”’]?", text)
            sc["voice_text"] = (said[1] if said else text)[:220]
        if not (s.get("cast") or []) and sc["speaker"] == "narrator":
            sc["cast"] = []  # khung chỉ có đồ vật
        shots.append(sc)
    if not shots:
        raise ValueError("Kịch bản rỗng: AI không trả về khung hình nào.")
    for i, sc in enumerate(shots):  # dùng lại tranh: trỏ về tranh gốc
        if sc["same_as"] >= 0 and shots[sc["same_as"]]["same_as"] >= 0:
            sc["same_as"] = shots[sc["same_as"]]["same_as"]
    is_long = any(sc["chapter"] for sc in shots)
    if is_long:
        balance_shots(shots, LONG_INSERT_SHARE, strict=True)
    else:
        balance_shots(shots)
    genre = str(data.get("genre") or "").strip().lower()
    return {"title": str(data.get("title") or "").strip(), "genre": genre if genre in GENRES else "",
            "characters": chars, "char_tag": chars[0]["tag"], "shots": shots[:LONG_MAX_SHOTS if is_long else STORY_MAX_SHOTS],
            "story": True}


def generate_long_story(topic: str, setting_name: str, api_key: str, base_url: str, model: str, hint: str = "",
                        length: str = "10", log=print, prompt: str = "", clean=None, parts: int = 0) -> dict:
    """Truyện 10-20 phút: dàn ý trước, rồi viết lần lượt từng phần theo dàn ý và nối vào phần vừa viết.
    prompt, clean: câu lệnh và hàm chuẩn hoá riêng của phong cách khác (stick_story.py)."""
    clean = clean or (lambda d: story_to_raw(normalize_story(d)))
    n = parts or LONG_CHAPTERS[length]
    ask = f"Bối cảnh: {setting_name}.\nChủ đề / nội dung: {topic}\n{hint}"
    for last in (False, True):
        plan = llm_json(OUTLINE_PROMPT.format(n=n), ask + "\nViết dàn ý JSON.", api_key, base_url, model)
        chapters = [c for c in plan.get("chapters") or [] if isinstance(c, dict)][:n]
        if len(chapters) == n and plan.get("characters"):
            break
        if last:
            raise LLMError("AI viết không lập được dàn ý đủ phần")
    system = ((prompt or STORY_PROMPT).replace(STORY_SIZE_LINE, f"{LONG_SIZE}, chỉ cho phần đang viết")
              .replace("ít nhất 70% số khung", "ít nhất 80% số khung").replace("tối đa 30%", "tối đa 20%"))
    base = {"title": plan.get("title"), "genre": plan.get("genre"), "style": plan.get("style"), "characters": plan["characters"]}
    shots, tail = [], ""
    for k, ch in enumerate(chapters, 1):
        rules = [f"Dàn ý cả truyện:\n{json.dumps(plan, ensure_ascii=False)}",
                 f"Bây giờ chỉ viết PHẦN {k}/{n}: {json.dumps(ch, ensure_ascii=False)}",
                 "Giữ nguyên title, characters trong dàn ý. "
                 + ("" if prompt else "place chỉ lấy đúng nguyên văn một câu trong places. ") + "Bám dàn ý, không kể trước chuyện của phần sau, không để lộ bí mật sớm. Mỗi câu là một chi tiết mới, "
                 "không lặp ý, không tóm tắt lại.",
                 "Mỗi câu 10-14 từ." if prompt else
                 "Mỗi câu 10-14 từ. Chỉ dùng lại tranh trong kho khi tranh vẽ đúng điều câu đó nói; không đúng thì viết "
                 "image mới. Không dùng một tranh quá hai lần trong truyện."]
        if tail:
            rules.append(f"Lời kể ngay trước đó (viết nối liền mạch, không lặp lại):\n{tail}")
        rules.append("Đây là phần cuối của video: trả lời các câu hỏi đã gài, rồi kết đúng như yêu cầu ở trên "
                     "(không nói gì về tập sau thì kết trọn vẹn), câu cuối cùng kêu gọi theo dõi." if k == n else
                     "Phần này CHƯA hết truyện: kết phần bằng đúng chỗ bỏ lửng trong dàn ý. Không kêu gọi theo dõi, "
                     "không nói 'phần sau', 'phần tiếp theo'.")
        for last in (False, True):
            part = llm_json(system, ask + "\n" + "\n".join(rules) + "\nViết JSON theo đúng cấu trúc.", api_key, base_url,
                            model)
            got = [x for x in part.get("shots") or [] if isinstance(x, dict) and str(x.get("text") or "").strip()]
            if len(got) >= 25 or last:
                break
        if not got:
            raise LLMError(f"AI viết để trống phần {k}")
        got = clean({**base, "shots": [dict(got[0], chapter=ch.get("title") or f"Phần {k}"), *got[1:]]})["shots"]
        shots += shift_same_as(got, len(shots))
        tail = " ".join(x["text"] for x in got[-14:])
        log(f"Đã viết phần {k}/{n}: {len(got)} câu", flush=True)
    return {**base, "shots": shots} if prompt else normalize_story({**base, "shots": shots})


def shift_same_as(shots: list, by: int, size: int = None) -> list:
    """Dời số thứ tự tranh dùng lại khi cắt hoặc ghép các phần; trỏ ra ngoài phần thì bỏ."""
    out = []
    for sc in shots:
        j = sc.get("same_as", -1)
        j = j + by if j >= 0 else -1
        out.append(dict(sc, same_as=j if j >= 0 and (size is None or j < size) else -1))
    return out


def chapter_starts(shots: list) -> list:
    """Vị trí câu đầu của từng phần. Video ngắn không chia phần: chỉ có [0]."""
    return sorted({0} | {i for i, sc in enumerate(shots) if sc.get("chapter")})


def story_to_raw(story: dict) -> dict:
    """Ngược lại normalize_story: trả về đúng cấu trúc JSON mà AI viết, để lưu, sửa rồi đọc lại không mất gì."""
    keep = ("speaker", "emotion", "highlight", "cast", "kind", "place", "poses", "image", "same_as", "reuse",
            "time_label", "sign", "events", "chapter", "moves")
    return {"title": story["title"], "genre": story["genre"],
            "characters": [{"name": c["name"], "gender": c["gender"], "age": c["age"], "look": c.get("desc", ""),
                            **({"ai_id": c["ai_id"]} if c.get("ai_id") else {})}
                           for c in story["characters"]],
            "shots": [{"text": sc["voice_text"], **{k: sc[k] for k in keep if sc.get(k) not in (None, "", [], {})}}
                      for sc in story["shots"]]}


def link_saved_chars(story: dict, picked: list) -> None:
    """Gắn nhân vật đã chọn, rồi nhân vật trùng tên đã lưu từ trước (dùng lại, không vẽ mới)."""
    for c in story["characters"]:  # truyện nhiều tập ghi sẵn mặt từng người; ảnh đã bị xoá thì tìm lại từ đầu
        if c.get("ai_id") and (_char_meta(c["ai_id"]) or {}).get("status") != "ready":
            del c["ai_id"]
    assign_ai_chars(story, picked)
    saved = {}
    for m in list_chars():
        if m.get("status") == "ready":
            saved.setdefault(m.get("name", "").strip().lower(), m)
    for c in story["characters"]:
        if not c.get("ai_id") and saved.get(c["name"].strip().lower()):
            c["ai_id"] = saved[c["name"].strip().lower()]["id"]


def chars_to_draw(story: dict) -> list:
    """Nhân vật có mặt trong video nhưng chưa có ảnh: phải vẽ mới."""
    used = {n for sc in story["shots"] for n in sc.get("cast", [])}
    return [c for c in story["characters"] if not c.get("ai_id") and c["name"] in used][:3]


MAX_INSERT_SHARE = 0.25
EMO_WORDS = {"sad": ("mệt", "mỏi", "kiệt sức", "uể oải", "buồn", "chán", "thất vọng", "thở dài", "rã rời", "bơ phờ"),
             "shock": ("hoảng", "giật mình", "khựng", "sững", "toát mồ hôi", "lạnh sống lưng", "tái mặt", "run ")}


def balance_shots(shots: list, share: float = None, strict: bool = False):
    """AI hay cho quá nhiều tranh tĩnh: đổi bớt khung có nhân vật thành cảnh động (nhân vật cử động trên nền).
    strict: đổi cả khung đồ vật cho tới khi không quá giới hạn (video dài, đỡ phải vẽ cả trăm tranh)."""
    places = [sc["place"] if sc["kind"] == "scene" else "" for sc in shots]
    if not any(places):
        return
    referenced = {sc["same_as"] for sc in shots if sc["same_as"] >= 0}
    limit = int(len(shots) * (MAX_INSERT_SHARE if share is None else share))
    inserts = [i for i, sc in enumerate(shots) if sc["kind"] == "insert"]
    worn = []  # video dài: cùng một tranh trong kho hiện lần thứ ba trở đi thì đổi thành cảnh động
    if strict:
        used = {}
        for i in inserts:
            key = shots[i]["reuse"]
            used[key] = used.get(key, 0) + 1
            if key and used[key] > 2 and i not in referenced:
                worn.append(i)
    extra = len(inserts) - len(worn) - limit
    if extra <= 0 and not worn:
        return
    def rank(i):  # chân dung nhân vật đổi trước, cận cảnh bàn tay/đồ vật đổi sau
        img = shots[i]["image"].lower()
        return (0 if "portrait" in img or "face" in img else 1 if not re.search(r"\bhand|screen|monitor|phone|cup", img)
                else 2, i)
    cands = sorted((i for i in inserts if shots[i]["cast"] and i not in referenced
                    and shots[i]["same_as"] < 0 and not shots[i]["reuse"]), key=rank)
    if strict:
        rest = [i for i in inserts if i not in cands and i not in referenced and not shots[i]["reuse"]]
        step = max(1, len(rest) // max(1, extra - len(cands))) if extra > len(cands) else 1
        cands += rest[::step]  # rải đều cả video
    last_pose = {}
    pose_at = []
    for sc in shots:
        if sc["kind"] == "scene":
            last_pose.update(sc["poses"])
        pose_at.append(dict(last_pose))
    for i in worn + cands[:max(0, extra)]:
        sc = shots[i]
        prev = next((places[j] for j in range(i, -1, -1) if places[j]), "")
        place = prev or next(p for p in places[i:] if p)
        sc["kind"], sc["place"], sc["image"], sc["same_as"], sc["reuse"] = "scene", place, "", -1, ""
        if not sc["cast"]:  # khung đồ vật: cho nhân vật của cảnh gần nhất đứng kể tiếp
            near = [j for j in (*range(i - 1, -1, -1), *range(i + 1, len(shots))) if places[j] and shots[j]["cast"]]
            sc["cast"] = list(shots[near[0]]["cast"]) if near else []
        sc["poses"] = {n: pose_at[i].get(n, "stand") for n in sc["cast"]}


TP_SHOT_STYLE = ("flat 2D vector cartoon illustration, a frame from a TikTok storytelling animation, thick bold black "
                 "outlines, flat solid colors with no gradients and no textures, clean simple shapes, warm beige and "
                 "brown palette with blue and yellow accents, characters have big round heads, beige faces, small "
                 "round ears, small black dot eyes, short thick eyebrows, simple mouths, vertical 9:16 composition, "
                 "leave the bottom 25% of the image calm and simple (floor, desk front or plain color) because "
                 "subtitles go there, absolutely no captions, no subtitles, no speech bubbles with text, no readable "
                 "words, no letters, no numbers, no logos, no watermark")


def shot_prompt(story: dict, sc: dict, ref_names: list) -> str:
    chars = {c["name"]: c for c in story["characters"]}
    what = sc["image"] or (f"{sc['place']}. {sc['voice_text']}" if sc.get("place") else sc["voice_text"])
    parts = [f"Frame: {what}"]
    who = []
    for i, n in enumerate(ref_names):
        c = chars.get(n, {})
        g = {"male": "man", "female": "woman"}.get(c.get("gender"), "person")
        who.append(f"{n} ({g}) looks exactly like reference image {i + 1}: same face, hair, clothes and colors")
    for n in sc.get("cast", []):
        if n not in ref_names and chars.get(n):
            c = chars[n]
            who.append(f"{n}: {c.get('gender') or 'person'}, {c.get('age') or ''} years old, {c.get('desc') or ''}")
    if who:
        parts.append("Characters: " + "; ".join(who))
    mood = {"angry": "the character looks angry", "shock": "the character looks shocked",
            "sad": "the mood is sad"}.get(sc["emotion"])
    if mood:
        parts.append(mood)
    parts.append(TP_SHOT_STYLE)
    return ". ".join(parts)


def gen_story_images(story: dict, key: str, service: str, workdir: str, refs: dict, log=print) -> dict:
    """Vẽ song song các khung (bỏ qua khung dùng lại). refs: {tên nhân vật: bytes ảnh gốc}. Trả về {i: path}."""
    from concurrent.futures import ThreadPoolExecutor

    todo = [i for i, sc in enumerate(story["shots"]) if sc["same_as"] < 0 and not sc.get("reuse")
            and (sc.get("kind") != "scene" or sc.get("needs_image"))]

    def work(i):
        sc = story["shots"][i]
        names = [n for n in sc.get("cast", []) if n in refs][:4]
        prompt = shot_prompt(story, sc, names)
        err = None
        for attempt in range(2):
            try:
                data = topapi_image(key, prompt, refs=[refs[n] for n in names], aspect="9:16", service=service, log=log)
                path = os.path.join(workdir, f"shot_{i:02d}.png")
                import io

                fit_cover(Image.open(io.BytesIO(data)).convert("RGB"), W, H).save(path)
                try:
                    save_library_shot(story, sc, path)
                except Exception:
                    pass
                return i, path, None
            except TopAPIError as e:
                err = e
                if "401" in str(e) or "credits" in str(e):
                    break
            except Exception as e:
                err = e
            time.sleep(3)
        return i, None, err

    out, errors = {}, []
    for i, sc in enumerate(story["shots"]):  # tranh lấy từ kho
        if sc.get("reuse") and sc["same_as"] < 0 and sc.get("kind") != "scene":
            f = Path(ASSETS_DIR, SHOT_DIR, f"{sc['reuse']}.jpg")
            if f.exists():
                out[i] = str(f)
            else:
                todo.append(i)
                sc["reuse"] = ""
    todo.sort()
    if any(s_.get("reuse") for s_ in story["shots"]):
        log(f"Dùng lại {len([s for s in story['shots'] if s.get('reuse')])} tranh trong kho, vẽ mới {len(todo)} tranh")
    with ThreadPoolExecutor(max_workers=8) as ex:
        for i, path, err in ex.map(work, todo):
            if path:
                out[i] = path
            else:
                errors.append(f"khung {i + 1}: {type(err).__name__}: {str(err)[:160]}")
    if errors:
        log(f"Vẽ lỗi {len(errors)}/{len(todo)} khung (dùng lại khung trước): " + errors[0])
    if not out and todo:
        raise TopAPIError("Không vẽ được khung nào. " + (errors[0] if errors else ""))
    try:
        assets_volume.commit()
    except Exception:
        pass
    return out


SHOT_DIR = "shots"  # kho tranh đã vẽ: /assets/shots/<mã>.jpg, thông tin trong Dict story-2d-shots
shots_store = modal.Dict.from_name("story-2d-shots", create_if_missing=True)


def save_library_shot(story: dict, sc: dict, path: str):
    import uuid

    sid = uuid.uuid4().hex[:8]
    folder = Path(ASSETS_DIR, SHOT_DIR)
    folder.mkdir(parents=True, exist_ok=True)
    Image.open(path).convert("RGB").save(folder / f"{sid}.jpg", quality=90)
    chars = {c["name"]: c for c in story["characters"]}
    cast_ids = sorted({chars[n].get("ai_id") for n in sc.get("cast", []) if chars.get(n, {}).get("ai_id")})
    if len(cast_ids) < len([n for n in sc.get("cast", []) if n in chars]):
        return  # có nhân vật không lưu (vẽ theo mô tả): không đưa vào kho vì lần sau mặt sẽ khác
    names = {chars[n]["ai_id"]: n for n in sc.get("cast", []) if chars.get(n, {}).get("ai_id")}
    shots_store[sid] = {"id": sid, "desc": sc["image"][:300], "cast": cast_ids, "names": names,
                        "emotion": sc["emotion"], "created": time.time()}
    sc["saved_id"] = sid


_DULL_WORDS = {"a", "an", "the", "of", "on", "in", "at", "with", "and", "to", "is", "are", "his", "her", "its", "from",
               "for", "by", "no", "people", "small", "large", "big", "some", "there", "behind", "near", "next", "empty"}
# Khác nhau ở một trong các chữ này là khác cảnh, dù phần còn lại giống hệt
_PLACE_WORDS = {"office", "meeting", "corridor", "hallway", "lobby", "elevator", "hospital", "clinic", "school",
                "classroom", "kitchen", "bedroom", "bathroom", "living", "dining", "street", "alley", "park", "market",
                "factory", "workshop", "warehouse", "restaurant", "cafe", "coffee", "shop", "store", "house", "villa",
                "apartment", "garden", "village", "field", "bus", "car", "station", "airport", "hotel", "police", "court",
                "bank", "forest", "beach", "bridge", "roof", "rooftop", "stairs", "staircase", "parking", "gate",
                "outside", "inside", "night", "day", "morning", "evening", "sunset", "rain", "rainy", "dark"}


def _same_picture(a: str, b: str) -> bool:
    """Hai câu mô tả (tiếng Anh) nói về gần như cùng một hình."""
    wa, wb = ({w for w in re.findall(r"\w+", x.lower()) if w not in _DULL_WORDS} for x in (a, b))
    if not wa or not wb or wa & _PLACE_WORDS != wb & _PLACE_WORDS:
        return False
    return len(wa & wb) / len(wa | wb) >= 0.7


def reuse_library(story: dict) -> None:
    """AI hay tả lại cảnh cũ bằng câu hơi khác, hoặc quên ghi mã tranh. Dò cả kho để dùng lại nền và tranh gần như
    trùng, khỏi vẽ mới. Gọi sau link_saved_chars."""
    try:
        items = [m for m in (shots_store.get(k) for k in shots_store.keys()) if isinstance(m, dict)]
    except Exception:
        return
    items.sort(key=lambda m: -m.get("created", 0))
    places = [m["place"] for m in items if m.get("place") and Path(ASSETS_DIR, TP_BG_DIR, f"{m['id']}.png").exists()]
    pics = [m for m in items if m.get("desc") and Path(ASSETS_DIR, SHOT_DIR, f"{m['id']}.jpg").exists()]
    ids = {c["name"]: c.get("ai_id") for c in story["characters"]}
    for sc in story["shots"]:
        if sc["kind"] == "scene":
            if place_key(sc["place"]) not in {place_key(p) for p in places}:
                sc["place"] = next((p for p in places if _same_picture(p, sc["place"])), sc["place"])
        elif sc["same_as"] < 0 and not any(m["id"] == sc["reuse"] for m in pics):
            cast = [ids.get(n) for n in sc["cast"]]
            sc["reuse"] = next((m["id"] for m in pics if sorted(m.get("cast") or []) == sorted(map(str, cast))
                                and (not cast or m.get("emotion") == sc["emotion"])
                                and _same_picture(m["desc"], sc["image"])), "")


def library_hint(char_ids: list, limit: int = 100) -> tuple:
    """Danh sách tranh trong kho dùng được cho các nhân vật đã chọn (hoặc không có nhân vật)."""
    ok = set(char_ids)
    items = []
    try:
        for k in shots_store.keys():
            m = shots_store.get(k)
            if isinstance(m, dict) and m.get("desc") and not str(k).startswith("place_") \
                    and set(m.get("cast") or []) <= ok:
                items.append(m)
    except Exception:
        return "", {}
    items = sorted(items, key=lambda m: -m.get("created", 0))[:limit]
    if not items:
        return "", {}
    metas = {}
    try:
        for cid in ok:
            mm = _char_meta(cid)
            if mm:
                metas[cid] = mm.get("name")
    except Exception:
        pass
    lines = []
    for m in items:
        desc = m["desc"]
        for cid, old in (m.get("names") or {}).items():  # đổi tên cũ sang tên nhân vật hiện tại
            if metas.get(cid) and old != metas[cid]:
                desc = desc.replace(old, metas[cid])
        lines.append(f"{m['id']}: {desc}")
    return "Kho tranh đã vẽ (ghi mã vào reuse để dùng lại):\n" + "\n".join(lines), {m["id"]: m for m in items}


SUB_BOTTOM_Y = 1590  # tâm phụ đề (khoảng 83% chiều cao, như video mẫu)


class StorySubtitle:
    """Phụ đề 2 dòng chữ trắng viền đen dày; chữ đang đọc tô vàng (chạy theo giọng)."""

    def __init__(self, text: str, words: list):
        probe = ImageDraw.Draw(Image.new("RGB", (1, 1)))
        self.toks = text.split()
        for size in (78, 70, 62, 56, 50):
            font = load_font(size)
            space = probe.textlength(" ", font=font)
            lines, cur, cur_w = [], [], 0.0
            for j, w in enumerate(self.toks):
                ww = probe.textlength(w, font=font)
                if cur and cur_w + space + ww > W - 150:
                    lines.append(cur)
                    cur, cur_w = [], 0.0
                cur.append((j, w, ww))
                cur_w += (space if len(cur) > 1 else 0) + ww
            if cur:
                lines.append(cur)
            if len(lines) <= 2:
                break
        self.font, self.space, self.lines, self.size = font, space, lines, size
        # thời điểm bắt đầu từng chữ trong text (theo mốc giọng đọc nếu có)
        n = len(self.toks)
        if words and len(words) == n:
            self.starts = [w["start"] for w in words]
        elif words:
            self.starts = [words[min(len(words) - 1, int(j * len(words) / n))]["start"] for j in range(n)]
        else:
            self.starts = None
        self.cache = {}

    def current(self, t: float, dur: float) -> int:
        if self.starts is None:
            return min(len(self.toks) - 1, int(t / max(0.1, dur - 0.3) * len(self.toks)))
        wi = 0
        for j, st in enumerate(self.starts):
            if t >= st - 0.03:
                wi = j
        return wi

    def image(self, wi: int):
        if wi in self.cache:
            return self.cache[wi]
        lh = int(self.size * 1.22)
        img = Image.new("RGBA", (W, lh * len(self.lines) + 40), (0, 0, 0, 0))
        d = ImageDraw.Draw(img)
        y = 20 + lh // 2
        for line in self.lines:
            x = (W - (sum(ww for _, _, ww in line) + self.space * (len(line) - 1))) / 2
            for j, w, ww in line:
                col = (255, 214, 40) if j == wi else (255, 255, 255)
                d.text((x + 3, y + 5), w, font=self.font, fill=(0, 0, 0, 120), stroke_width=11,
                       stroke_fill=(0, 0, 0, 120), anchor="lm")
                d.text((x, y), w, font=self.font, fill=col, stroke_width=11, stroke_fill=(18, 16, 20), anchor="lm")
                x += ww + self.space
            y += lh
        self.cache[wi] = img
        return img


class StoryOverlay:
    """Lớp chữ chung cho mọi khung: đồng hồ / biển + phụ đề chạy chữ vàng."""

    def __init__(self, sc: dict, words: list, dur: float):
        self.dur = dur
        self.sub = StorySubtitle(sc["voice_text"], words)
        self.chip = self.clock = None
        if sc.get("time_label") or sc.get("sign"):
            chip, clock = make_time_chip(sc.get("time_label") or sc.get("sign"))
            if chip.width > W - 80:
                k = (W - 80) / chip.width
                chip = chip.resize((W - 80, int(chip.height * k)), Image.LANCZOS)
            self.chip, self.clock = chip, clock
        self.anim_chip = not sc.get("chip_static")
        self.clock_y = sc.get("clock_y", 120)

    def __call__(self, img, t):
        if self.chip is not None:
            k = ease_out_back(min(1.0, t / 0.35)) if self.anim_chip else 1.0
            c = self.chip
            if self.clock:
                img.paste(c, (W // 2 - c.width // 2, int(-c.height + (self.clock_y + c.height) * k)), c)
            else:
                img.paste(c, (int(-c.width + (50 + c.width) * k), 330), c)
        s = self.sub.image(self.sub.current(t, self.dur))
        img.paste(s, (W // 2 - s.width // 2, SUB_BOTTOM_Y - s.height // 2), s)
        return img


class ShotRenderer:
    """Khung tranh vẽ sẵn (cận đồ vật, chân dung...): máy đẩy nhẹ, rung khi sốc, nhún nhẹ như đang thở."""

    def __init__(self, img, sc: dict, dur: float, idx: int, overlay):
        self.dur = dur
        self.img = img
        self.overlay = overlay
        self.zoom_in = idx % 3 != 2
        self.side = 1 if idx % 2 else -1
        self.shake = sc["emotion"] in ("shock", "angry")
        self.rng = random.Random(idx)

    def frame(self, t):
        p = ease_in_out(min(1.0, t / max(0.5, self.dur)))
        z = 1.03 + 0.11 * (p if self.zoom_in else 1 - p)
        if t < 0.18:  # nảy nhẹ lúc vào khung
            z += 0.035 * (1 - t / 0.18) ** 2
        z = max(1.0, z + 0.006 * math.sin(2 * math.pi * t * 0.9))  # nhịp thở
        cw, ch = W / z, H / z
        sx = sy = 0.0
        if self.shake and t < 0.5:
            a = 12 * (1 - t / 0.5)
            sx, sy = self.rng.uniform(-a, a), self.rng.uniform(-a, a)
        drift = (p - 0.5) * self.side  # lia ngang nhẹ như máy quay cầm tay
        x0 = min(max(0.0, (W - cw) * (0.5 + 0.8 * drift) + sx), W - cw)
        y0 = min(max(0.0, (H - ch) * 0.45 + 5 * math.sin(2 * math.pi * t * 0.4) + sy), H - ch)
        img = zoom_box(self.img, x0, y0, cw, ch)
        return self.overlay(img, t)


def place_key(place: str) -> str:
    import hashlib

    return "place_" + hashlib.md5(re.sub(r"\s+", " ", place.strip().lower()).encode()).hexdigest()[:12]


def place_backgrounds(story: dict, key: str, service: str, log=print) -> dict:
    """Nền (không người) cho các khung cảnh rộng, lưu /assets/bg_tp/place_<mã>.png để video sau dùng lại."""
    from concurrent.futures import ThreadPoolExecutor

    folder = Path(ASSETS_DIR, TP_BG_DIR)
    folder.mkdir(parents=True, exist_ok=True)
    places = {}
    for sc in story["shots"]:
        if sc.get("kind") == "scene" and sc.get("place"):
            places.setdefault(place_key(sc["place"]), sc["place"])
    todo = [(k, p) for k, p in places.items() if not (folder / f"{k}.png").exists()]

    def work(item):
        k, p = item
        try:
            import io

            raw = topapi_image(key, f"{p}. {TP_BG_STYLE}", aspect="9:16", service=service, log=log)
            fit_cover(Image.open(io.BytesIO(raw)).convert("RGB"), W, H).save(folder / f"{k}.png")
            try:
                shots_store[k] = {"id": k, "place": p, "created": time.time()}
            except Exception:
                pass
            return k, None
        except Exception as e:
            return k, f"{type(e).__name__}: {str(e)[:160]}"
    if todo:
        log(f"Vẽ {len(todo)} nền mới, dùng lại {len(places) - len(todo)} nền đã lưu")
        with ThreadPoolExecutor(max_workers=4) as ex:
            for k, err in ex.map(work, todo):
                if err:
                    log(f"Nền lỗi: {err}")
    out = {}
    for k in places:
        f = folder / f"{k}.png"
        if f.exists():
            out[k] = Image.open(f).convert("RGB")
    return out


def places_hint(limit: int = 60) -> str:
    items = []
    try:
        for k in shots_store.keys():
            if str(k).startswith("place_"):
                m = shots_store.get(k)
                if isinstance(m, dict) and m.get("place"):
                    items.append(m)
    except Exception:
        return ""
    items = sorted(items, key=lambda m: -m.get("created", 0))[:limit]
    if not items:
        return ""
    return ("Nơi đã vẽ nền (cảnh ở nơi giống vậy thì chép y nguyên câu mô tả vào place để dùng lại nền, khỏi vẽ mới):\n"
            + "\n".join(f"- {m['place']}" for m in items))


def story_cast(story: dict, sc: dict, ai_sets: dict) -> list:
    chars = {c["name"]: c for c in story["characters"]}
    out = []
    names = [n for n in sc.get("cast", []) if n in chars][:3]
    low = sc.get("voice_text", "").lower()
    named = [n for n in names if n.lower() in low]  # lời kể nhắc tên ai thì người đó làm hành động trong câu
    subject = min(named, key=lambda n: low.find(n.lower())) if named else (names[0] if names else None)
    for nm in names:
        c = chars[nm]
        speaking = sc.get("speaker") == nm
        lead = sc.get("speaker") == "narrator" and nm == subject
        emo = sc["emotion"] if (speaking or lead) else "normal"
        ai = ai_sets.get(c.get("ai_id"))
        pose, tl = pose_for(sc, nm, speaking or lead), pose_timeline(sc, nm, speaking or lead)
        if not ai:  # nhân vật tự vẽ không có dáng gõ máy: dùng dáng ngồi bàn viết
            pose = "write" if pose == "type" else pose
            tl = [(w, "write" if p == "type" else p) for w, p in tl]
        out.append({"name": nm, "tag": c["tag"], "look": c["look"], "speaking": speaking, "emotion": emo,
                    "pose": pose, "timeline": tl, "ai": ai, "moves": move_timeline(sc, nm, speaking or lead),
                    "run": is_running(sc, nm)})
    return out


def story_voices(story: dict, voice: str, workdir: str, tts=synth_voice) -> list:
    """Đọc giọng cho mọi câu cùng lúc (chạy song song với lúc vẽ tranh). Trả về mốc chữ của từng câu."""
    if hasattr(tts, "whole_story"):
        return tts.whole_story(story, voice, workdir)
    from concurrent.futures import ThreadPoolExecutor

    def one(i):
        sc = story["shots"][i]
        sdir = os.path.join(workdir, f"shot_{i:02d}")
        os.makedirs(sdir, exist_ok=True)
        audio = os.path.join(sdir, "voice.mp3")
        if getattr(tts, "story_aware", False):
            return tts(sc["voice_text"], voice, audio, sc["emotion"], shot=sc) or []
        if tts is synth_voice:
            v, shift = speaker_voice(story, sc, voice)
            for wait in (20, 60, 0):  # video dài có hàng trăm câu: nghẽn một lúc thì chờ rồi đọc tiếp
                try:
                    return synth_voice(sc["voice_text"], v, audio, sc["emotion"], pitch_shift=shift) or []
                except EdgeTTSError:
                    if not wait:
                        raise
                    time.sleep(wait)
        return tts(sc["voice_text"], voice, audio, sc["emotion"]) or []
    # Edge trả lời mỗi câu 5-15 giây nhưng nhận 20 câu cùng lúc vẫn ổn (đo 22/12/2026); dịch vụ khác thì gửi ít hơn
    out, n = [], len(story["shots"])
    with ThreadPoolExecutor(max_workers=16 if tts is synth_voice else 4) as ex:
        for marks in ex.map(one, range(n)):
            out.append(marks)
            if len(out) % 5 == 0 or len(out) == n:
                print(f"Đã đọc {len(out)}/{n} câu", flush=True)  # tien_do.py đọc dòng này
    return out


STORY_TAIL, STORY_XFADE = 0.25, 0.06  # giây: phần đệm sau mỗi câu, độ dài chuyển cảnh


def build_shot(job: tuple) -> tuple:
    """Dựng clip cho một câu. Nằm ngoài render_story để chạy được trong tiến trình riêng."""
    (i, kind, src, cast), sc, voice_words, adur, total, sdir, marks, first = job
    audio = os.path.join(sdir, "voice.mp3")
    dur = adur + STORY_TAIL
    env = audio_envelope(audio)
    words = pick_words(sc["voice_text"], voice_words, env, adur)
    overlay = StoryOverlay(sc, words, dur)
    if kind == "scene":
        scn = {**sc, "overlay_text": "", "time_label": "", "location": "", "dark": False}
        r = SceneRenderer(src, "van_phong", scn, i, total, cast[0]["tag"], words, dur, None, env, None, cast)
        r.overlay = overlay
        sfx_ = [(te, k) for te, k, _, _ in r.events]
    else:
        img = src if not isinstance(src, (str, Path)) else Image.open(src).convert("RGB")
        if img.size != (W, H):
            img = fit_cover(img, W, H)
        r = ShotRenderer(img, sc, dur, i, overlay)
        n_words = max(1, len(sc["voice_text"].split()))
        sfx_ = [(words[min(wi, len(words) - 1)]["start"] if words else dur * wi / n_words, k)
                for wi, k in sc["event_marks"]]
    clip = os.path.join(sdir, "clip.mp4")
    build_scene_video(r, audio, clip, dur, marks, first)
    return clip, sfx_, kind, dur


def render_story(story: dict, voice: str, workdir: str, images: dict, tts=synth_voice, log=print,
                 music_on: bool = True, places: dict = None, ai_sets: dict = None, voices: list = None,
                 music_pick: str = "", label: str = "", label_pos: str = "tl") -> str:
    from concurrent.futures import ProcessPoolExecutor, ThreadPoolExecutor

    shots = story["shots"]
    places = places or {}
    ai_sets = ai_sets or {}
    marks = load_marks(log, label, label_pos)
    label = logo.clean_label(label)
    wide = label_pos != "bl" and any(m[1] == label_pos and m[0].width > 215 for m in marks)
    if voices is None:
        voices = story_voices(story, voice, workdir, tts)
    jobs, last, prev_chip = [], None, None
    for i, sc in enumerate(shots):  # chọn tranh / cảnh cho từng câu (theo thứ tự)
        if label and re.fullmatch(r"TẬP \d+", sc.get("sign") or ""):
            sc["sign"] = ""  # số tập đã ghi ở góc suốt video
        sc["clock_y"] = 250 if wide else 120  # đồng hồ ở giữa phía trên: hạ xuống cho khỏi đè chữ dài ở góc
        chip = sc.get("time_label") or sc.get("sign")
        sc["chip_static"] = bool(chip) and chip == prev_chip  # cùng đồng hồ với khung trước: không trượt vào lại
        prev_chip = chip
        sc["event_marks"] = detect_events(sc)
        bg = places.get(place_key(sc["place"])) if sc.get("kind") == "scene" and sc.get("place") else None
        cast = story_cast(story, sc, ai_sets) if bg is not None else []
        if bg is not None and cast and all(a["ai"] for a in cast):
            jobs.append((i, "scene", bg, cast))
            continue
        src = images.get(sc["same_as"] if sc["same_as"] >= 0 else i) or images.get(i)
        if src is None and bg is not None:
            jobs.append((i, "still", bg, None))
            continue
        src = src or last or (images[min(images)] if images else None)
        if src is None:
            raise TopAPIError("Không có tranh nào để dựng khung")
        last = src
        jobs.append((i, "still", src, None))

    adurs = [media_duration(os.path.join(workdir, f"shot_{i:02d}", "voice.mp3")) for i in range(len(shots))]
    starts = chapter_starts(shots)
    firsts, at = [], 0  # khung đầu của từng câu trong cả video
    for a, b in zip(starts, starts[1:] + [len(shots)]):
        ns = [math.ceil((d + STORY_TAIL) * FPS) for d in adurs[a:b]]
        for n in ns:
            firsts.append(at)
            at += n - overlap(ns, STORY_XFADE)
        at += overlap(ns, STORY_XFADE)  # hết phần thì nối thẳng, không chồng

    clips, emos, sfx = [], [], []
    tasks = [(job, shots[i], voices[i], adurs[i], len(shots), os.path.join(workdir, f"shot_{i:02d}"), marks, firsts[i])
             for job in jobs for i in job[:1]]
    # máy nhiều nhân: mỗi câu một tiến trình, vì các luồng Python phải thay nhau vẽ. VPS ít RAM nên vẫn dùng luồng.
    pool = ProcessPoolExecutor if os.environ.get("SONG_SONG") and parallel() > 4 else ThreadPoolExecutor
    progress(f"đang dựng hình 0/{len(shots)} câu")
    with pool(max_workers=max(3, parallel())) as ex:  # dựng nhiều câu cùng lúc
        for (i, *_), (clip, sfx_, kind, dur) in zip(jobs, ex.map(build_shot, tasks)):
            clips.append(clip)
            sfx.append(sfx_)
            emos.append(shots[i]["emotion"])
            if i % 10 == 9:
                progress(f"đang dựng hình {i + 1}/{len(shots)} câu")
            log(f"Khung {i + 1}/{len(shots)} ({'cảnh động' if kind == 'scene' else 'tranh'}): {dur:.1f}s")
    final = os.path.join(workdir, "final.mp4")
    if len(starts) == 1:
        concat_videos(clips, final, workdir, emos, music_on=music_on, genre=story.get("genre") or "", log=log,
                      scene_sfx=sfx, xfade=STORY_XFADE, music_pick=music_pick)
        return final
    sections, at = [], 0.0  # video dài: ghép từng phần rồi nối lại, để RAM và ổ đĩa không tăng theo độ dài
    for k, (a, b) in enumerate(zip(starts, starts[1:] + [len(shots)])):
        progress(f"đang ghép phần {k + 1}/{len(starts)}")
        out = os.path.join(workdir, f"section_{k:02d}.mp4")
        concat_videos(clips[a:b], out, workdir, emos[a:b], music_on=music_on, genre=story.get("genre") or "", log=log,
                      scene_sfx=sfx[a:b], xfade=STORY_XFADE, music_pick=music_pick, music_at=at, draft=True)
        at += media_duration(out)
        sections.append(out)
        for f in [*clips[a:b], os.path.join(workdir, "joined.mp4"), *map(str, Path(workdir).glob("join_*.mp4"))]:
            Path(f).unlink(missing_ok=True)
    join_sections(sections, final, workdir)
    for f in sections:
        Path(f).unlink(missing_ok=True)
    return final


def story_refs(story: dict) -> dict:
    """Ảnh gốc (dáng đứng, chưa tách nền) của nhân vật đã gắn, thu nhỏ làm ảnh tham chiếu."""
    import io

    out = {}
    for c in story["characters"]:
        cid = c.get("ai_id")
        if not cid:
            continue
        f = Path(ASSETS_DIR, AI_CHAR_DIR, cid, "stand.raw.png")
        if not f.exists():
            continue
        im = Image.open(f).convert("RGB")
        k = 640 / max(im.size)
        im = im.resize((int(im.width * k), int(im.height * k)), Image.LANCZOS)
        b = io.BytesIO()
        im.save(b, "PNG")
        out[c["name"]] = b.getvalue()
    return out


# ---------------------------------------------------------------------------
# Modal: worker chạy ngầm
# ---------------------------------------------------------------------------

@app.function(volumes={ASSETS_DIR: assets_volume}, timeout=2400, cpu=4.0, memory=4096)
def make_video(job: dict):
    token = job.get("telegram_bot_token", "")
    chat_id = job.get("telegram_chat_id", "")
    setting = job.get("setting", "van_phong")
    started = time.time()
    try:
        assets_volume.reload()
        if not job.get("quiet_start"):
            tg_send_message(token, chat_id, f"Đã nhận yêu cầu, đang tạo video...\n"
                                            f"Bối cảnh: {SETTINGS.get(setting, setting)}\nChủ đề: {job['topic'][:300]}")
        tp_key = (job.get("topapi_key") or "").strip()
        tp_service = job.get("tp_service") or "auto"
        picked = []
        for cid in (job.get("char_ids") or [])[:3]:
            m = _char_meta(cid)
            if m and m.get("status") == "ready":
                picked.append(m)
        if tp_key and job.get("video_style", "story") == "story":
            return run_story_job(job, picked, tp_key, tp_service, started)
        script = script_from_json(job["topic"])
        if script is None:
            script = generate_script(job["topic"], SETTINGS.get(setting, setting), job["api_key"],
                                     job.get("base_url") or "https://api.deepseek.com", job.get("model") or "deepseek-flash",
                                     hint=cast_hint(picked))
        print("Kịch bản:", json.dumps(script, ensure_ascii=False))
        notes = []
        ai_sets, bg_images = {}, {}
        if picked or (tp_key and job.get("auto_chars", True)):
            assign_ai_chars(script, picked)
            if tp_key and job.get("auto_chars", True):  # nhân vật chưa có: tạo bằng TopAPI rồi lưu lại
                need = []
                used_names = {n for sc in script["scenes"] for n in sc.get("cast", [])}
                for c in script.get("characters", []):
                    if not c.get("ai_id") and c["name"] in used_names and len(need) < 3:
                        need.append(c)
                if need:
                    tg_send_message(token, chat_id, "Đang tạo nhân vật mới bằng TopAPI: " + ", ".join(c["name"] for c in need)
                                    + " (lưu lại để dùng cho video sau, mất vài phút)...")
                    from concurrent.futures import ThreadPoolExecutor

                    def mk(c):
                        meta = new_char_meta(c["name"], c.get("gender", ""), c.get("age", ""),
                                             c.get("desc") or (script.get("character_desc") if c is script["characters"][0]
                                                               else ""), auto=True)
                        try:
                            build_character(meta, tp_key, tp_service)
                            return c, meta, None
                        except Exception as e:
                            return c, meta, e
                    with ThreadPoolExecutor(max_workers=3) as ex:
                        for c, meta, err in ex.map(mk, need):
                            if err is None:
                                c["ai_id"] = meta["id"]
                            else:
                                notes.append(f"Không tạo được nhân vật {c['name']} (dùng nhân vật tự vẽ): {str(err)[:200]}")
            for c in script.get("characters", []):
                if c.get("ai_id"):
                    s_ = load_ai_char(c["ai_id"])
                    if s_:
                        ai_sets[c["ai_id"]] = s_
            print("Nhân vật AI:", {c["name"]: c.get("ai_id") for c in script.get("characters", [])})
        if tp_key and job.get("bg_mode", "ai_free") == "topapi":
            tg_send_message(token, chat_id, "Đang lấy ảnh nền 2D (TopAPI)...")
            bg_logs = []
            try:
                bg_images = prepare_tp_backgrounds(script, setting, tp_key, tp_service, log=bg_logs.append)
            except Exception as e:
                bg_logs.append(f"Nền TopAPI lỗi: {type(e).__name__}: {str(e)[:200]}")
            notes += [m for m in bg_logs if "lỗi" in m]
        with tempfile.TemporaryDirectory() as wd:
            images = {}
            if job.get("img_api_key"):
                tg_send_message(token, chat_id, f"Kịch bản xong ({len(script['scenes'])} cảnh). Đang vẽ ảnh AI...")
                res = gen_images(script, job, wd)
                images = res["images"]
                if res["errors"]:
                    notes.append(f"Ảnh AI lỗi {len(res['errors'])}/{len(script['scenes'])} cảnh (dùng nền tự vẽ): "
                                 + res["errors"][0])
            tts_log = []
            render_notes = []
            render_bg = "ai_free" if job.get("bg_mode") == "topapi" else job.get("bg_mode", "ai_free")

            def render_log(m):
                print(m)
                render_notes.append(m)
            if job.get("tts_provider") == "omnivoice":
                tg_send_message(token, chat_id, "Đang đọc giọng bằng OmniVoice (chạy CPU nên hơi lâu, vài phút)...")
                tts = make_omnivoice_tts(script, job.get("voice", "vi-VN-HoaiMyNeural"), log=tts_log.append)
            else:
                tts = make_tts(job, log=tts_log.append)
            try:
                final = render_video(script, setting, job.get("voice", "vi-VN-HoaiMyNeural"), wd, tts=tts, images=images,
                                     bg_mode=render_bg, log=render_log,
                                     music_on=job.get("music", "on") != "off", bg_images=bg_images, ai_sets=ai_sets)
            except EdgeTTSError as e:
                if job.get("tts_provider") == "omnivoice":
                    raise RuntimeError(f"Cả OmniVoice và Edge đều lỗi. {' | '.join(tts_log)} | {e}")
                # Edge bị chặn -> đọc lại toàn bộ bằng OmniVoice (miễn phí, chạy CPU)
                tg_send_message(token, chat_id, "Giọng Edge đang bị lỗi, chuyển sang OmniVoice (chậm hơn, vài phút)...")
                notes.append(f"Giọng Edge lỗi nên dùng OmniVoice: {str(e)[:200]}")
                tts = make_omnivoice_tts(script, job.get("voice", "vi-VN-HoaiMyNeural"), log=tts_log.append)
                if tts is synth_voice:
                    raise RuntimeError(f"Edge lỗi và OmniVoice cũng lỗi. {' | '.join(tts_log)} | {e}")
                final = render_video(script, setting, job.get("voice", "vi-VN-HoaiMyNeural"), wd, tts=tts, images=images,
                                     bg_mode=render_bg, log=render_log,
                                     music_on=job.get("music", "on") != "off", bg_images=bg_images, ai_sets=ai_sets)
            notes += tts_log + [m for m in render_notes if "lỗi" in m]
            size_mb = os.path.getsize(final) / 1024 / 1024
            dur = media_duration(final)
            caption = f"{script.get('title') or 'Video kể chuyện'}\n{len(script['scenes'])} cảnh • {dur:.0f}s • {size_mb:.1f}MB • " \
                      f"xong sau {time.time() - started:.0f}s"
            if notes:
                tg_send_message(token, chat_id, "Lưu ý:\n" + "\n".join(notes))
            if size_mb > 49:
                raise RuntimeError(f"Video {size_mb:.1f}MB vượt giới hạn 50MB của Telegram Bot API.")
            tg_send_video(token, chat_id, final, caption)
        return {"ok": True, "title": script.get("title"), "scenes": len(script["scenes"])}
    except Exception as e:
        tb = traceback.format_exc()
        print(tb)
        tg_send_message(token, chat_id, f"LỖI khi tạo video: {type(e).__name__}: {e}\n\n{tb[-1500:]}")
        raise


def ensure_poses(story: dict, key: str, service: str, log=print):
    """Vẽ các tư thế video này cần mà nhân vật chưa có, giữ nguyên dáng gốc và những ảnh đã vẽ."""
    from concurrent.futures import ThreadPoolExecutor

    todo = missing_poses(story)
    chars = [(c, _char_meta(c["ai_id"])) for c in story["characters"] if c.get("ai_id") and c["name"] in todo]

    def work(x):
        c, m = x
        try:
            if m:
                build_character(m, key, service, poses_wanted=todo[c["name"]], keep_existing=True)
        except Exception as e:
            log(f"Không vẽ thêm được tư thế cho {c['name']}: {str(e)[:150]}")
    if chars:
        with ThreadPoolExecutor(max_workers=len(chars)) as ex:
            list(ex.map(work, chars))


def draw_new_chars(story: dict, key: str, service: str, log=print):
    """Vẽ dáng gốc cho nhân vật chưa có rồi lưu lại; các tư thế khác do ensure_poses vẽ."""
    from concurrent.futures import ThreadPoolExecutor

    def work(c):
        meta = new_char_meta(c["name"], c.get("gender", ""), c.get("age", ""), c.get("desc", ""), auto=True)
        try:
            build_character(meta, key, service, poses_wanted={"stand"})
            c["ai_id"] = meta["id"]
        except Exception as e:
            log(f"Không vẽ được nhân vật {c['name']}: {str(e)[:200]}")
    need = chars_to_draw(story)
    if need:
        with ThreadPoolExecutor(max_workers=len(need)) as ex:
            list(ex.map(work, need))


def count_new_images(story: dict) -> int:
    """Số ảnh phải vẽ mới cho kịch bản: tư thế nhân vật, tranh, nền."""
    n = sum(len(p) for p in missing_poses(story).values())
    for sc in story["shots"]:
        if sc["kind"] != "scene" and sc["same_as"] < 0:
            n += not (sc["reuse"] and Path(ASSETS_DIR, SHOT_DIR, f"{sc['reuse']}.jpg").exists())
    places = {place_key(sc["place"]) for sc in story["shots"] if sc["kind"] == "scene"}
    return n + sum(not Path(ASSETS_DIR, TP_BG_DIR, f"{k}.png").exists() for k in places)


def prepare_story_actors(story: dict) -> dict:
    """Ảnh tư thế của nhân vật đã lưu; khung "scene" thiếu nhân vật AI thì đánh dấu để vẽ thành tranh."""
    ai_sets = {}
    for c in story["characters"]:
        if c.get("ai_id"):
            s_ = load_ai_char(c["ai_id"])
            if s_:
                ai_sets[c["ai_id"]] = s_
    chars = {c["name"]: c for c in story["characters"]}
    for sc in story["shots"]:
        if sc.get("kind") == "scene":
            sc["needs_image"] = any(ai_sets.get(chars.get(n, {}).get("ai_id")) is None for n in sc.get("cast", []))
    return ai_sets


def draw_story_assets(story: dict, key: str, service: str, wd: str, log=print, new_chars: bool = True) -> tuple:
    """Vẽ mọi thứ video cần, cái gì không phụ thuộc nhau thì vẽ cùng lúc:
    nền ngay từ đầu; dáng gốc của nhân vật mới, rồi các tư thế và tranh có mặt nhân vật.
    Trả về (tranh, nền, ảnh nhân vật)."""
    from concurrent.futures import ThreadPoolExecutor

    with ThreadPoolExecutor(max_workers=3) as ex:
        f_bg = ex.submit(place_backgrounds, story, key, service, log)
        if new_chars:
            draw_new_chars(story, key, service, log)
        refs = story_refs(story)
        f_poses = ex.submit(ensure_poses, story, key, service, log)
        images = ex.submit(gen_story_images, story, key, service, wd, refs, log).result()
        places = f_bg.result()
        f_poses.result()
    ai_sets = prepare_story_actors(story)
    # Khung cảnh động mà thiếu nhân vật hoặc nền: vẽ thành tranh
    redo = {i for i, sc in enumerate(story["shots"]) if sc.get("kind") == "scene"
            and (sc.get("needs_image") or place_key(sc["place"]) not in places)}
    if redo:
        shots = []
        for i, sc in enumerate(story["shots"]):
            if i in redo:
                sc["needs_image"] = True
                src = sc["same_as"]  # tranh gốc có sẵn hoặc cũng đang vẽ thì dùng chung, không vẽ thêm
                shots.append(dict(sc, reuse="", same_as=src if src in images or src in redo else -1))
            else:
                shots.append(dict(sc, kind="scene", needs_image=False))
        try:
            images.update(gen_story_images({**story, "shots": shots}, key, service, wd, refs, log))
        except Exception as e:
            log(f"Không vẽ được khung thay cảnh động: {str(e)[:150]}")
    return images, places, ai_sets


def run_story_job(job: dict, picked: list, tp_key: str, tp_service: str, started: float) -> dict:
    """Video kiểu tranh minh hoạ từng câu (giống video mẫu)."""
    token, chat_id = job.get("telegram_bot_token", ""), job.get("telegram_chat_id", "")
    setting = job.get("setting", "van_phong")
    voice = job.get("voice", "vi-VN-HoaiMyNeural")
    lib_text, _ = library_hint([m["id"] for m in picked])
    lib_text = "\n".join(x for x in (lib_text, places_hint()) if x)
    t = job["topic"].strip()
    if t.startswith("{") and parse_json_loose(t).get("style"):  # kịch bản người que
        import stick_story

        return stick_story.run_job(job, parse_json_loose(t), started)
    if t.startswith(("{", "[")):
        story = normalize_story(parse_json_loose(t))
    else:
        story = generate_story(t, SETTINGS.get(setting, setting), job["api_key"],
                               job.get("base_url") or "https://api.deepseek.com", job.get("model") or "deepseek-flash",
                               hint="\n".join(x for x in (cast_hint(picked), lib_text) if x))
    print("Kịch bản:", json.dumps(story, ensure_ascii=False))
    notes = []
    link_saved_chars(story, picked)
    reuse_library(story)
    auto_chars = job.get("auto_chars", True)  # nhân vật chưa có: vẽ rồi lưu lại cho lần sau
    fresh = [c["name"] for c in chars_to_draw(story)] if auto_chars else []
    tg_send_message(token, chat_id, f"Kịch bản xong ({len(story['shots'])} câu). Đang vẽ {count_new_images(story)} ảnh bằng TopAPI"
                    + (f", có nhân vật mới: {', '.join(fresh)}" if fresh else "") + "...")
    with tempfile.TemporaryDirectory() as wd:
        from concurrent.futures import ThreadPoolExecutor

        logs = []
        tts_log = []
        if job.get("tts_provider") == "omnivoice":
            tts = make_omnivoice_tts({"scenes": story["shots"]}, voice, log=tts_log.append)
        elif job.get("tts_provider") == "topapi":
            try:
                tts = make_topapi_tts(story, voice, tp_key, log=tts_log.append,
                                      service=job.get("tp_tts_service") or "chatgpt-tts",
                                      narrator_pick=job.get("tp_voice") or "")
            except Exception as e:
                tts_log.append(f"Không lấy được danh sách giọng TopAPI, dùng giọng Edge: {str(e)[:150]}")
                tts = synth_voice
        else:
            tts = make_tts(job, log=tts_log.append)
        progress("đang vẽ ảnh và đọc giọng")
        with ThreadPoolExecutor(max_workers=1) as ex:  # đọc giọng trong lúc chờ vẽ tranh
            f_voice = ex.submit(story_voices, story, voice, wd, tts)
            images, places, ai_sets = draw_story_assets(story, tp_key, tp_service, wd, log=logs.append,
                                                        new_chars=auto_chars)
            try:
                voices = f_voice.result()
            except EdgeTTSError:
                voices = None
        notes += logs

        def render_log(m):
            print(m)
            if "logo" in m:
                notes.append(m)
        try:
            final = render_story(story, voice, wd, images, tts=tts, music_on=job.get("music", "on") != "off",
                                 places=places, ai_sets=ai_sets, voices=voices, music_pick=job.get("music_pick") or "",
                                 label=job.get("label") or "", label_pos=job.get("label_pos") or "tl",
                                 log=render_log)
        except EdgeTTSError as e:
            notes.append(f"Giọng Edge lỗi nên dùng OmniVoice: {str(e)[:200]}")
            tts = make_omnivoice_tts({"scenes": story["shots"]}, voice, log=tts_log.append)
            if tts is synth_voice:
                raise
            final = render_story(story, voice, wd, images, tts=tts, music_on=job.get("music", "on") != "off",
                                 places=places, ai_sets=ai_sets, music_pick=job.get("music_pick") or "",
                                 label=job.get("label") or "", label_pos=job.get("label_pos") or "tl", log=render_log)
        notes += tts_log
        progress("đang nén và gửi video")
        final = fit_telegram(final, wd, notes.append, always=len(chapter_starts(story["shots"])) > 1)
        size_mb = os.path.getsize(final) / 1024 / 1024
        dur = media_duration(final)
        reused = len([s_ for s_ in story["shots"] if s_.get("reuse")])
        caption = (f"{story.get('title') or 'Video kể chuyện'}\n{len(story['shots'])} câu • {dur:.0f}s • {size_mb:.1f}MB • "
                   f"vẽ mới {len(images) - reused} tranh, dùng lại {reused} tranh trong kho • xong sau {time.time() - started:.0f}s")
        if notes:
            tg_send_message(token, chat_id, "Lưu ý:\n" + "\n".join(notes)[:3500])
        if size_mb > 49:
            raise RuntimeError(f"Video {size_mb:.1f}MB vượt giới hạn 50MB của Telegram Bot API.")
        tg_send_video(token, chat_id, final, caption)
    return {"ok": True, "title": story.get("title"), "shots": len(story["shots"])}


@app.function(volumes={ASSETS_DIR: assets_volume}, timeout=1800)
def create_character(meta: dict, key: str, service: str = "auto"):
    """Tạo nhân vật (chạy ngầm khi bấm "Tạo nhân vật" trên giao diện)."""
    assets_volume.reload()
    build_character(meta, key, service)
    return {"ok": True, "id": meta["id"]}


# ---------------------------------------------------------------------------
# Giao diện Web (FastAPI)
# ---------------------------------------------------------------------------

INDEX_HTML = r"""<!doctype html>
<html lang="vi"><head>
<meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1,viewport-fit=cover">
<meta name="theme-color" content="#0f1115"><title>Story 2D Video</title>
<style>
:root{--bg:#0f1115;--card:#1a1d24;--line:#2b303b;--txt:#e8eaf0;--mut:#9aa3b2;--acc:#ff3b6b}
*{box-sizing:border-box}body{margin:0;background:var(--bg);color:var(--txt);font:16px/1.45 system-ui,-apple-system,Segoe UI,Roboto,sans-serif}
main{max-width:520px;margin:0 auto;padding:18px 16px calc(24px + env(safe-area-inset-bottom))}
h1{font-size:22px;margin:4px 0 2px}p.sub{color:var(--mut);margin:0 0 16px;font-size:14px}
.card{background:var(--card);border:1px solid var(--line);border-radius:16px;padding:14px;margin-bottom:14px}
label{display:block;font-size:13px;color:var(--mut);margin:10px 0 6px}label:first-child{margin-top:0}
textarea,input,select{width:100%;background:#11141a;color:var(--txt);border:1px solid var(--line);border-radius:12px;padding:12px;font-size:16px;font-family:inherit}
textarea{min-height:130px;resize:vertical}
.seg{display:grid;grid-template-columns:repeat(3,1fr);gap:8px}.seg.two{grid-template-columns:1fr 1fr}
.seg input{display:none}.seg span{display:block;text-align:center;padding:11px 6px;border:1px solid var(--line);border-radius:12px;font-size:14px;background:#11141a}
.seg input:checked+span{border-color:var(--acc);background:#2a1620;color:#fff;font-weight:600}
details summary{cursor:pointer;font-weight:600;list-style:none}details.inner{margin-top:12px;border-top:1px solid var(--line);padding-top:10px}
.chars{display:grid;gap:10px}.ch{display:flex;gap:10px;align-items:center;border:1px solid var(--line);border-radius:12px;padding:8px;background:#11141a}
.ch.on{border-color:var(--acc);background:#2a1620}.ch img{width:96px;height:auto;border-radius:8px;flex:none;background:#ece4d6}.ch .i{flex:1;min-width:0;font-size:14px}
.ch .i b{display:block}.ch .i small{color:var(--mut);display:block}.ch .b{display:flex;flex-direction:column;gap:6px}.ch .b button{padding:7px 10px;font-size:13px;margin:0;width:auto}
label.chk{display:flex;gap:8px;align-items:center;color:var(--txt);font-size:14px}label.chk input{width:auto}details summary::after{content:" ▾";color:var(--mut)}
.hint{font-size:12px;color:var(--mut);margin-top:8px}
button{width:100%;padding:16px;border:0;border-radius:14px;background:var(--acc);color:#fff;font-size:17px;font-weight:700}
button:disabled{opacity:.55}button.sec{margin-top:12px;padding:12px;background:#2b303b;font-size:15px}#tmsg{margin-top:8px;font-size:13px;white-space:pre-wrap;word-break:break-word}#msg{margin-top:12px;font-size:14px;white-space:pre-wrap}.ok{color:#5be39a}.err{color:#ff7b7b}
</style></head><body><main>
<h1>Video kể chuyện 2D</h1><p class="sub">Dọc 1080×1920 cho TikTok / Shorts. Gửi xong có thể đóng trang, video sẽ về Telegram.</p>
<div class="card">
  <label for="topic">Chủ đề / nội dung câu chuyện</label>
  <textarea id="topic" placeholder="VD: Cô công nhân bị tổ trưởng chèn ép, cuối tháng phát hiện ra sự thật bất ngờ...  (hoặc dán kịch bản JSON tự viết)"></textarea>
  <label>Bối cảnh</label>
  <div class="seg">
    <label><input type="radio" name="setting" value="xuong_may" checked><span>Xưởng may</span></label>
    <label><input type="radio" name="setting" value="mam_com"><span>Mâm cơm gia đình</span></label>
    <label><input type="radio" name="setting" value="van_phong"><span>Văn phòng</span></label>
    <label><input type="radio" name="setting" value="truong_hoc"><span>Trường học</span></label>
    <label><input type="radio" name="setting" value="benh_vien"><span>Bệnh viện</span></label>
    <label><input type="radio" name="setting" value="que"><span>Làng quê</span></label>
    <label><input type="radio" name="setting" value="biet_thu"><span>Nhà giàu</span></label>
    <label><input type="radio" name="setting" value="co_trang"><span>Cổ trang</span></label>
    <label><input type="radio" name="setting" value="kinh_di"><span>Kinh dị</span></label>
  </div>
  <label>Giọng đọc</label>
  <div class="seg two">
    <label><input type="radio" name="voice" value="vi-VN-NamMinhNeural"><span>Nam Minh (nam)</span></label>
    <label><input type="radio" name="voice" value="vi-VN-HoaiMyNeural" checked><span>Hoài My (nữ)</span></label>
  </div>
</div>
<div class="card"><details id="tp"><summary>Nhân vật &amp; nền AI (TopAPI)</summary>
  <div class="hint">Vẽ nhân vật và ảnh nền kiểu hoạt hình 2D phẳng, viền đen dày (giống video mẫu) bằng TopAPI. Nhân vật tạo một lần rồi lưu lại, chọn lại cho các video sau, không phải tạo lại. Đồng hồ, biển tên, phụ đề do tool tự chèn.</div>
  <label for="tp_key">Key TopAPI (pk_...)</label><input id="tp_key" type="password" autocomplete="off" placeholder="pk_...">
  <button id="tp_test" type="button" class="sec">Kiểm tra key TopAPI</button><div id="tp_msg" class="hint"></div>
  <label>Model vẽ ảnh</label>
  <div class="seg">
    <label><input type="radio" name="tp_service" value="auto" checked><span>Tự chọn</span></label>
    <label><input type="radio" name="tp_service" value="gemini"><span>Banana 2</span></label>
    <label><input type="radio" name="tp_service" value="chatgpt"><span>ChatGPT Image</span></label>
  </div>
  <div class="hint">"Tự chọn": dùng Banana 2 khi TopAPI đang mở, không thì ChatGPT Image 2.6.</div>
  <label>Nhân vật đã lưu (chọn tối đa 3, chọn trước = nhân vật chính)</label>
  <div id="chars" class="chars"><div class="hint">Đang tải...</div></div>
  <label class="chk"><input type="checkbox" id="auto_chars" checked> Tự tạo nhân vật còn thiếu bằng TopAPI và lưu lại</label>
  <label>Kiểu video (khi có key TopAPI)</label>
  <div class="seg two">
    <label><input type="radio" name="video_style" value="story" checked><span>Tranh từng câu (giống video mẫu)</span></label>
    <label><input type="radio" name="video_style" value="anim"><span>Nhân vật chuyển động</span></label>
  </div>
  <div class="hint">"Tranh từng câu": mỗi câu kể (~2 giây) là một tranh vẽ riêng, nhân vật giữ nguyên mặt. Tranh đã vẽ được lưu vào kho, video sau AI tự dùng lại cảnh quen (vào văn phòng, ngồi bàn, cận màn hình...) nên càng làm nhiều càng rẻ. Video 1 phút lần đầu khoảng 20-30 tranh.</div>
  <details id="newc" class="inner"><summary>+ Tạo nhân vật mới</summary>
    <label for="c_name">Tên</label><input id="c_name" maxlength="24" placeholder="VD: Minh">
    <div class="seg two" style="margin-top:8px">
      <label><input type="radio" name="c_gender" value="male" checked><span>Nam</span></label>
      <label><input type="radio" name="c_gender" value="female"><span>Nữ</span></label>
    </div>
    <label for="c_age">Tuổi</label><input id="c_age" inputmode="numeric" maxlength="3" placeholder="25">
    <label for="c_desc">Ngoại hình, quần áo</label><textarea id="c_desc" style="min-height:80px" maxlength="600" placeholder="VD: tóc đen ngắn, áo len xanh dương cổ chữ V, quần jean, đeo balo xanh lá"></textarea>
    <button id="c_make" type="button" class="sec">Tạo nhân vật (19 ảnh tư thế, khoảng 4-6 phút)</button><div id="c_msg" class="hint"></div>
  </details>
</details></div>
<div class="card"><details id="cfg"><summary>Cài đặt API &amp; Telegram</summary>
  <label for="api_key">DEEPSEEK_API_KEY</label><input id="api_key" type="password" autocomplete="off" placeholder="sk-...">
  <label for="base_url">Base URL</label><input id="base_url" type="url" placeholder="https://api.deepseek.com">
  <label for="model">Model name</label><input id="model" placeholder="deepseek-flash">
  <label for="tg_token">TELEGRAM_BOT_TOKEN</label><input id="tg_token" type="password" autocomplete="off" placeholder="123456:ABC...">
  <label for="tg_chat">TELEGRAM_CHAT_ID</label><input id="tg_chat" inputmode="numeric" placeholder="123456789">
  <button id="test" type="button" class="sec">Kiểm tra key</button><div id="tmsg"></div>
  <div class="hint">Key được tự lưu (trên máy này và trên máy chủ của bạn) sau lần kiểm tra hoặc tạo video đầu tiên. Lần sau không cần nhập lại. Muốn đổi key thì nhập key mới vào ô là xong.</div>
  <button id="forget" type="button" class="sec">Xoá key đã lưu</button>
  <div class="hint">Các key chỉ được lưu trong localStorage của trình duyệt này và gửi kèm mỗi lần tạo video.</div>
</details></div>
<div class="card"><details id="ai"><summary>Ảnh AI &amp; Giọng AI (tuỳ chọn, tốn phí)</summary>
  <div class="hint">Có key ảnh thì mỗi cảnh là một bức ảnh AI (nhân vật giữ nguyên ngoại hình). Để trống thì dùng hình tự vẽ.</div>
  <label for="img_key">Key API ảnh (chuẩn OpenAI)</label><input id="img_key" type="password" autocomplete="off" placeholder="sk-... (để trống = không dùng)">
  <label for="img_base">Base URL ảnh</label><input id="img_base" type="url" placeholder="https://api.openai.com/v1">
  <label for="img_model">Model ảnh</label><input id="img_model" placeholder="gpt-image-1">
  <label>Phong cách ảnh</label>
  <div class="seg">
    <label><input type="radio" name="img_style" value="cartoon" checked><span>Hoạt hình 2D</span></label>
    <label><input type="radio" name="img_style" value="anime"><span>Anime</span></label>
    <label><input type="radio" name="img_style" value="real"><span>Ảnh thật</span></label>
  </div>
  <label>Ảnh nền (khi không dùng ảnh AI trả phí)</label>
  <div class="seg">
    <label><input type="radio" name="bg_mode" value="topapi" checked><span>2D phẳng (TopAPI)</span></label>
    <label><input type="radio" name="bg_mode" value="ai_free"><span>AI miễn phí</span></label>
    <label><input type="radio" name="bg_mode" value="ai_photo"><span>AI ảnh thật</span></label>
    <label><input type="radio" name="bg_mode" value="drawn"><span>Tự vẽ (nhanh)</span></label>
  </div>
  <div class="hint">"2D phẳng (TopAPI)": nền giống video mẫu, cần key TopAPI. Nền được lưu lại, mỗi địa điểm tối đa 6 nền rồi dùng lại nên không tốn thêm. Chưa có key thì tự dùng nền AI miễn phí. Nền AI miễn phí (Pollinations, không cần key): mỗi cảnh một ảnh nền riêng. "AI hoạt hình 2D" (mặc định) cùng phong cách với nhân vật, tool đã tạo sẵn nhiều nền cho mỗi địa điểm. Mỗi video tự tạo thêm tối đa 2 nền mới (khoảng 45 giây mỗi nền), còn lại dùng bộ nền 2D đã tạo sẵn.</div>
  <label>Nhạc nền</label>
  <div class="seg two">
    <label><input type="radio" name="music" value="on" checked><span>Tự thêm nhạc</span></label>
    <label><input type="radio" name="music" value="off"><span>Không nhạc</span></label>
  </div>
  <div class="hint">Tool tự sáng tác nhạc theo cảm xúc từng cảnh (vui, buồn, căng thẳng, kinh dị, cổ trang) nên không lo bản quyền. Nhạc tự nhỏ lại khi nhân vật nói, có tiếng vút khi chuyển cảnh và tiếng bùm khi bất ngờ.</div>
  <label>Giọng AI</label>
  <div class="seg">
    <label><input type="radio" name="tts_provider" value="edge" checked><span>Edge (miễn phí)</span></label>
    <label><input type="radio" name="tts_provider" value="topapi"><span>TopAPI (giống người thật, ~45đ/phút)</span></label>
    <label><input type="radio" name="tts_provider" value="elevenlabs"><span>ElevenLabs</span></label>
    <label><input type="radio" name="tts_provider" value="openai"><span>Chuẩn OpenAI</span></label>
  </div>
  <div class="seg two" style="margin-top:8px">
    <label><input type="radio" name="tts_provider" value="omnivoice"><span>OmniVoice (miễn phí, chậm hơn)</span></label>
  </div>
  <div class="hint">OmniVoice: giọng AI mã nguồn mở chạy trên máy chủ Modal (trừ vào credit miễn phí, mỗi video lâu hơn vài phút), dùng Nam/Nữ ở mục Giọng đọc phía trên. Trọng số chỉ cho phép dùng phi thương mại.</div>
  <label for="tts_key">Key giọng AI</label><input id="tts_key" type="password" autocomplete="off" placeholder="để trống = dùng Edge">
  <label for="tts_base">Base URL giọng (để trống = mặc định)</label><input id="tts_base" type="url" placeholder="ElevenLabs: https://api.elevenlabs.io · OpenAI: https://api.openai.com/v1">
  <label for="tts_model">Model giọng (để trống = mặc định)</label><input id="tts_model" placeholder="eleven_multilingual_v2 / gpt-4o-mini-tts">
  <label for="tts_voice">Voice (ElevenLabs: voice ID · OpenAI: coral, nova...)</label><input id="tts_voice" placeholder="để trống = mặc định">
</details></div>
<div class="card"><details><summary>Ảnh nền của bạn (không bắt buộc)</summary>
  <div class="hint">Chụp ảnh dọc nơi thật (xưởng, nhà, văn phòng...) rồi tải lên. Cảnh ở địa điểm đó sẽ luôn dùng ảnh của bạn thay cho nền AI.</div>
  <label for="up_loc">Địa điểm</label>
  <select id="up_loc"><option value="xuong_may">Xưởng may</option><option value="mam_com">Mâm cơm gia đình (nhà)</option><option value="van_phong">Văn phòng</option><option value="phong_tro">Phòng trọ</option><option value="ngoai_duong">Ngoài đường</option></select>
  <label for="up_file">Ảnh</label>
  <input id="up_file" type="file" accept="image/*">
  <button class="sec" id="up_btn" type="button">Tải ảnh lên</button>
  <button class="sec" id="up_del" type="button">Xoá ảnh của địa điểm này (dùng lại nền AI)</button>
  <div id="upmsg" class="hint"></div>
</details></div>
<button id="go">Tạo video</button><div id="msg"></div>
</main><script>
async function upBg(del){
  const m=document.getElementById("upmsg"), loc=document.getElementById("up_loc").value, f=document.getElementById("up_file").files[0];
  const fd=new FormData(); fd.append("location",loc);
  if(!del){ if(!f){m.textContent="Chọn ảnh trước đã";return;} fd.append("file",f); }
  m.textContent=del?"Đang xoá...":"Đang tải lên...";
  try{ const r=await fetch(del?"/delete-bg":"/upload-bg",{method:"POST",body:fd}); const j=await r.json();
    m.textContent=r.ok?(del?"Đã xoá, địa điểm này dùng lại nền AI":"Đã lưu! Video sau sẽ dùng ảnh này"):("Lỗi: "+(j.detail||r.status));
  }catch(e){m.textContent="Lỗi: "+e}
}
document.getElementById("up_btn").onclick=()=>upBg(false);
document.getElementById("up_del").onclick=()=>upBg(true);
const KEYS={api_key:"DEEPSEEK_API_KEY",base_url:"BASE_URL",model:"MODEL_NAME",tg_token:"TELEGRAM_BOT_TOKEN",tg_chat:"TELEGRAM_CHAT_ID",
  tp_key:"TOPAPI_KEY",img_key:"IMG_API_KEY",img_base:"IMG_BASE_URL",img_model:"IMG_MODEL",tts_key:"TTS_API_KEY",tts_base:"TTS_BASE_URL",tts_model:"TTS_MODEL",tts_voice:"TTS_VOICE"};
const DEF={base_url:"https://api.deepseek.com",model:"deepseek-flash",img_base:"https://api.openai.com/v1",img_model:"gpt-image-1"};
const $=id=>document.getElementById(id);
for(const [id,k] of Object.entries(KEYS)){ $(id).value=localStorage.getItem(k)??DEF[id]??""; $(id).addEventListener("input",()=>localStorage.setItem(k,$(id).value.trim())); }
if(!localStorage.getItem("UI_bg_v3")){localStorage.removeItem("UI_bg_mode");localStorage.setItem("UI_bg_v3","1");}
for(const n of ["setting","voice","img_style","tts_provider","bg_mode","music","tp_service","video_style"]){ const v=localStorage.getItem("UI_"+n); if(v){const el=document.querySelector(`input[name=${n}][value="${v}"]`); if(el) el.checked=true;}
  document.querySelectorAll(`input[name=${n}]`).forEach(el=>el.addEventListener("change",()=>localStorage.setItem("UI_"+n,el.value))); }
const SRV={}; const FMAP={api_key:"api_key",base_url:"base_url",model:"model",tg_token:"telegram_bot_token",tg_chat:"telegram_chat_id",tp_key:"topapi_key"};
const needCfg=()=>["api_key","tg_token","tg_chat"].some(id=>!$(id).value&&!SRV[id]);
fetch("saved-keys").then(r=>r.json()).then(j=>{
  for(const [id,f] of Object.entries(FMAP)){ const s=j[f]; if(!s) continue; SRV[id]=true;
    if(s.value&&!$(id).value){ $(id).value=s.value; }
    if(!s.value) $(id).placeholder="Đã lưu trên máy chủ (…"+s.tail+"). Để trống là dùng key này";
  }
  $("cfg").open=needCfg();
  if(!SRV.tp_key&&!$("tp_key").value) $("tp").open=true;
}).catch(()=>{ if(needCfg()) $("cfg").open=true; });
if(needCfg()) $("cfg").open=true;
$("forget").onclick=async()=>{ if(!confirm("Xoá key đã lưu trên máy chủ và trên máy này?")) return;
  await fetch("forget-keys",{method:"POST"}); for(const [id,k] of Object.entries(KEYS)){ if(FMAP[id]) {localStorage.removeItem(k); $(id).value=""; SRV[id]=false;} }
  $("api_key").placeholder="sk-..."; $("tg_token").placeholder="123456:ABC..."; $("tp_key").placeholder="pk_..."; $("tmsg").className="ok"; $("tmsg").textContent="Đã xoá key đã lưu."; };
const radio=n=>document.querySelector(`input[name=${n}]:checked`).value;
let SEL=JSON.parse(localStorage.getItem("UI_chars")||"[]"); let CH=[]; let pollT=null;
const esc=t=>String(t??"").replace(/[&<>"]/g,c=>({"&":"&amp;","<":"&lt;",">":"&gt;",'"':"&quot;"}[c]));
function drawChars(){
  const box=$("chars"); SEL=SEL.filter(id=>CH.some(c=>c.id===id&&c.status==="ready"));
  localStorage.setItem("UI_chars",JSON.stringify(SEL));
  if(!CH.length){box.innerHTML='<div class="hint">Chưa có nhân vật nào. Tạo nhân vật mới ở dưới, hoặc để tool tự tạo khi làm video.</div>';return;}
  box.innerHTML=CH.map(c=>{const n=SEL.indexOf(c.id); const g=c.gender==="female"?"nữ":(c.gender==="male"?"nam":"");
    const st=c.status==="ready"?(n>=0?(n===0?"Đang chọn: nhân vật chính":"Đang chọn: nhân vật "+(n+1)):"Bấm để chọn")
      :(c.status==="failed"?"Lỗi: "+esc(c.error):"Đang tạo... "+esc(c.progress||""));
    return `<div class="ch${n>=0?" on":""}" data-id="${c.id}">${c.status==="ready"?`<img src="char-sheet/${c.id}?v=${Math.round(c.created)}" alt="">`:""}
      <div class="i"><b>${esc(c.name)}${g?" ("+g+(c.age?", "+esc(c.age)+"t":"")+")":""}${c.auto?" · tự tạo":""}</b><small>${st}</small>${c.status==="ready"&&c.error?`<small>${esc(c.error).slice(0,160)}</small>`:""}</div>
      <div class="b"><button class="sec" data-act="redo">Vẽ lại</button><button class="sec" data-act="del">Xoá</button></div></div>`}).join("");
}
async function loadChars(){
  try{ CH=await (await fetch("chars")).json(); }catch(e){ return; }
  drawChars(); clearTimeout(pollT);
  if(CH.some(c=>c.status==="queued"||c.status==="working")) pollT=setTimeout(loadChars,5000);
}
$("chars").onclick=async e=>{
  const row=e.target.closest(".ch"); if(!row) return; const id=row.dataset.id; const act=e.target.dataset.act;
  if(act==="del"){ if(!confirm("Xoá nhân vật này?")) return; await fetch(`chars/${id}/delete`,{method:"POST"}); SEL=SEL.filter(x=>x!==id); return loadChars(); }
  if(act==="redo"){ if(!confirm("Vẽ lại toàn bộ tư thế của nhân vật này (tốn credits TopAPI)?")) return;
    const r=await fetch(`chars/${id}/redo`,{method:"POST",headers:{"Content-Type":"application/json"},body:JSON.stringify({topapi_key:$("tp_key").value.trim()})});
    if(!r.ok){ alert("Lỗi: "+((await r.json()).detail||r.status)); } return loadChars(); }
  const c=CH.find(x=>x.id===id); if(!c||c.status!=="ready") return;
  if(SEL.includes(id)) SEL=SEL.filter(x=>x!==id); else { if(SEL.length>=3) SEL.shift(); SEL.push(id); }
  drawChars();
};
$("c_make").onclick=async()=>{
  const m=$("c_msg"), name=$("c_name").value.trim();
  if(!name){m.textContent="Nhập tên nhân vật trước đã";return;}
  if(!$("tp_key").value.trim()&&!SRV.tp_key){m.textContent="Nhập key TopAPI ở trên trước đã";return;}
  $("c_make").disabled=true; m.textContent="Đang gửi...";
  try{ const r=await fetch("chars",{method:"POST",headers:{"Content-Type":"application/json"},body:JSON.stringify({name,
      gender:radio("c_gender"),age:$("c_age").value.trim(),desc:$("c_desc").value.trim(),topapi_key:$("tp_key").value.trim(),tp_service:radio("tp_service")})});
    const j=await r.json(); if(!r.ok) throw new Error(j.detail||r.status);
    if($("tp_key").value.trim()) SRV.tp_key=true;
    m.textContent="Đã bắt đầu tạo. Khoảng 3-5 phút, danh sách ở trên tự cập nhật (có thể đóng trang)."; $("c_name").value=""; $("c_desc").value=""; loadChars();
  }catch(e){ m.textContent="Lỗi: "+e.message; } finally{ $("c_make").disabled=false; }
};
$("tp_test").onclick=async()=>{
  const m=$("tp_msg"); m.className="hint"; m.textContent="Đang kiểm tra...";
  try{ const r=await fetch("test-topapi",{method:"POST",headers:{"Content-Type":"application/json"},body:JSON.stringify({topapi_key:$("tp_key").value.trim()})});
    const j=await r.json(); m.className=j.ok?"hint ok":"hint err";
    m.textContent=j.ok?("OK: key dùng được, đã lưu. Model vẽ ảnh đang dùng: "+j.service_name):("LỖI: "+j.error);
    if(j.ok) SRV.tp_key=true;
  }catch(e){ m.className="hint err"; m.textContent="Lỗi: "+e.message; }
};
loadChars();
const show=(t,c)=>{$("msg").className=c;$("msg").textContent=t};
$("test").onclick=async()=>{
  const body={api_key:$("api_key").value.trim(),base_url:$("base_url").value.trim(),model:$("model").value.trim()};
  if(!body.api_key&&!SRV.api_key) return ($("tmsg").className="err",$("tmsg").textContent="Chưa nhập API key.");
  $("test").disabled=true; $("tmsg").className=""; $("tmsg").textContent="Đang thử gọi API...";
  try{ const r=await fetch("test-key",{method:"POST",headers:{"Content-Type":"application/json"},body:JSON.stringify(body)}); const j=await r.json();
    let t=(j.ok?"OK: key dùng được với model "+(body.model||"đã lưu")+".\nTrả lời thử: "+j.reply:"LỖI: "+j.error);
    if(j.models&&j.models.length) t+="\n\nCác model nhà cung cấp này có ("+j.models.length+"): "+j.models.slice(0,40).join(", ");
    $("tmsg").className=j.ok?"ok":"err"; $("tmsg").textContent=t;
  }catch(e){ $("tmsg").className="err"; $("tmsg").textContent="Lỗi: "+e.message; } finally{ $("test").disabled=false; }
};
$("go").onclick=async()=>{
  const body={topic:$("topic").value.trim(),setting:document.querySelector("input[name=setting]:checked").value,
    voice:document.querySelector("input[name=voice]:checked").value,api_key:$("api_key").value.trim(),
    base_url:$("base_url").value.trim(),model:$("model").value.trim(),
    telegram_bot_token:$("tg_token").value.trim(),telegram_chat_id:$("tg_chat").value.trim(),
    img_api_key:$("img_key").value.trim(),img_base_url:$("img_base").value.trim(),img_model:$("img_model").value.trim(),
    img_style:document.querySelector("input[name=img_style]:checked").value,
    tts_provider:document.querySelector("input[name=tts_provider]:checked").value,tts_api_key:$("tts_key").value.trim(),
    tts_base_url:$("tts_base").value.trim(),tts_model:$("tts_model").value.trim(),tts_voice:$("tts_voice").value.trim(),
    bg_mode:document.querySelector("input[name=bg_mode]:checked").value,
    music:document.querySelector("input[name=music]:checked").value,
    topapi_key:$("tp_key").value.trim(),tp_service:radio("tp_service"),char_ids:SEL,auto_chars:$("auto_chars").checked,video_style:radio("video_style")};
  if(!body.topic) return show("Hãy nhập chủ đề câu chuyện.","err");
  const isJson=/^[\[{]/.test(body.topic);
  if((!isJson&&!body.api_key&&!SRV.api_key)||(!body.telegram_bot_token&&!SRV.tg_token)||(!body.telegram_chat_id&&!SRV.tg_chat)){$("cfg").open=true;return show("Thiếu API key hoặc thông tin Telegram.","err");}
  $("go").disabled=true; show("Đang gửi yêu cầu...","");
  try{ const r=await fetch("create",{method:"POST",headers:{"Content-Type":"application/json"},body:JSON.stringify(body)});
    const j=await r.json(); if(!r.ok) throw new Error(j.detail||JSON.stringify(j));
    show("Đã nhận! Video đang được tạo ngầm (khoảng 2-6 phút).\nBạn có thể đóng trang, video sẽ gửi về Telegram.\nMã job: "+j.job_id,"ok");
  }catch(e){ show("Lỗi: "+e.message,"err"); } finally{ $("go").disabled=false; }
};
</script></body></html>"""


@app.function(volumes={ASSETS_DIR: assets_volume}, timeout=3000)
def prewarm_backgrounds(per_place: int = AI_BG_VARIANTS):
    """Tạo sẵn bộ nền 2D cho mọi địa điểm (chạy sau mỗi lần deploy, có rồi thì bỏ qua). Trả về ảnh xem trước."""
    import io

    assets_volume.reload()
    folder = Path(ASSETS_DIR, AI_BG_DIR)
    report = []
    for loc in AI_BG_PLACES:
        n = len(list(folder.glob(f"{ai_bg_prefix(loc)}_*.png"))) if folder.is_dir() else 0
        tries = 0
        while n < per_place and tries < per_place + 2:
            tries += 1
            try:
                ai_free_background(loc, force_new=True)
                n += 1
            except Exception as e:
                report.append(f"{loc}: lỗi {type(e).__name__}: {str(e)[:200]}")
                time.sleep(20)
        report.append(f"{loc}: {n} nền")
    files = sorted(f for loc in AI_BG_PLACES for f in folder.glob(f"{ai_bg_prefix(loc)}_*.png")) if folder.is_dir() else []
    sheet = None
    if files:
        tw, th = 216, 384
        cols = min(6, len(files))
        rows = (len(files) + cols - 1) // cols
        im = Image.new("RGB", (cols * tw, rows * th), (0, 0, 0))
        for i, f in enumerate(files):
            im.paste(Image.open(f).convert("RGB").resize((tw, th)), ((i % cols) * tw, (i // cols) * th))
        b = io.BytesIO()
        im.save(b, "JPEG", quality=85)
        sheet = b.getvalue()
    return {"report": report, "sheet": sheet}


DEMO_STORY = {
    "title": "Một buổi sáng của dev",
    "characters": [
        {"name": "Minh", "gender": "male", "age": 25,
         "look": "short black hair, blue sweater with a red V-neck collar, white shirt collar, dark blue jeans, "
                 "staff ID card on a red lanyard, olive green backpack"},
        {"name": "Hùng", "gender": "male", "age": 35,
         "look": "round glasses, short messy black hair, mustard yellow sweater, big red over-ear headphones"}],
    "shots": [
        {"text": "08 giờ 58 phút sáng.", "speaker": "narrator", "highlight": "58", "cast": ["Minh"], "kind": "scene",
         "time_label": "08:58 SÁNG", "place": "office corridor on the 14th floor: a dark elevator door on the left, a glass office door on the right, a card reader on the wall, a potted plant", "poses": {"Minh": "walk"}},
        {"text": "Bạn quẹt thẻ nhân viên, bước vào văn phòng.", "speaker": "narrator", "highlight": "vào",
         "cast": ["Minh"], "kind": "scene", "time_label": "08:58 SÁNG", "place": "office corridor on the 14th floor: a dark elevator door on the left, a glass office door on the right, a card reader on the wall, a potted plant", "poses": {"Minh": "stand"}},
        {"text": "Máy chấm công kêu một tiếng bíp ngắn.", "speaker": "narrator", "highlight": "bíp", "cast": [],
         "kind": "insert", "image": "Close-up: a hand in a blue sleeve holds a staff ID card against a dark card reader "
                                    "on a light grey wall, the reader glows green with a check mark icon and sound waves."},
        {"text": "Bạn ngồi xuống ghế, bật hai màn hình máy tính.", "speaker": "narrator", "highlight": "hai",
         "cast": ["Minh"], "kind": "scene", "place": "small IT office: two wooden desks side by side with computer monitors and office chairs, a low partition between them, a window with a city view and a round wall clock behind", "poses": {"Minh": "sit"}},
        {"text": "Và đặt ly cà phê nâu giá 36.000 đồng.", "speaker": "narrator", "highlight": "36.000",
         "cast": [], "kind": "insert", "image": "Close-up: a hand puts a plastic cup of iced brown coffee with a straw on "
                                                "a wooden desk next to a keyboard, a monitor behind."},
        {"text": "Chỉ mất đúng 14 phút, bạn đã sửa xong việc.", "speaker": "narrator", "highlight": "14",
         "cast": [], "kind": "insert", "image": "A big computer monitor on a desk showing a dark code editor with colored "
                                                "lines, a round stopwatch icon floating at the top right."},
        {"text": "Hùng, người ngồi bàn bên cạnh, gõ cộc cộc.", "speaker": "narrator", "highlight": "Hùng",
         "cast": ["Minh", "Hùng"], "kind": "scene", "place": "small IT office: two wooden desks side by side with computer monitors and office chairs, a low partition between them, a window with a city view and a round wall clock behind", "poses": {"Minh": "sit", "Hùng": "sit"},
         "events": [{"at": "cộc cộc", "type": "knock"}]},
        {"text": "Mới hơn 9 giờ, mày bấm gửi đi làm gì?", "speaker": "Hùng", "emotion": "angry",
         "highlight": "9", "cast": ["Hùng"], "kind": "insert", "image": "Close-up portrait of Hùng inside a big yellow "
                                                                        "circle on a plain beige background, mouth open, pointing forward."},
        {"text": "Bạn quay sang, không hiểu chuyện gì.", "speaker": "narrator", "emotion": "shock",
         "highlight": "quay", "cast": ["Minh", "Hùng"], "kind": "scene", "place": "small IT office: two wooden desks side by side with computer monitors and office chairs, a low partition between them, a window with a city view and a round wall clock behind",
         "poses": {"Minh": "stand", "Hùng": "sit"}},
        {"text": "Theo dõi để xem phần tiếp theo nhé!", "speaker": "narrator", "highlight": "Theo",
         "cast": ["Minh", "Hùng"], "kind": "scene", "place": "small IT office: two wooden desks side by side with computer monitors and office chairs, a low partition between them, a window with a city view and a round wall clock behind", "poses": {"Minh": "phone", "Hùng": "sit"}},
    ],
}


@app.function(volumes={ASSETS_DIR: assets_volume}, timeout=2400, cpu=4.0, memory=4096)
def tp_demo_run():
    """Chạy thử TopAPI bằng key đã lưu: vẽ nhân vật mẫu (lưu lại) + video tranh từng câu ngắn, gửi Telegram."""
    import io

    assets_volume.reload()
    keys = merge_saved_keys({})
    key = keys.get("topapi_key")
    if not key:
        return {"error": "Chưa lưu key TopAPI"}
    log = []
    story = normalize_story(json.loads(json.dumps(DEMO_STORY)))
    have = {m.get("name"): m for m in list_chars() if m.get("status") == "ready"}
    from concurrent.futures import ThreadPoolExecutor

    def mk(c):
        if c["name"] in have:
            return c, have[c["name"]]
        meta = new_char_meta(c["name"], c["gender"], c["age"], c.get("desc", ""))
        build_character(meta, key, "auto", log=log.append)
        return c, meta
    metas = {}
    with ThreadPoolExecutor(max_workers=2) as ex:
        for c, meta in ex.map(mk, story["characters"]):
            c["ai_id"] = meta["id"]
            metas[c["name"]] = meta
    with tempfile.TemporaryDirectory() as wd:
        images, places, ai_sets = draw_story_assets(story, key, "auto", wd, log=log.append)
        try:
            final = render_story(story, "vi-VN-HoaiMyNeural", wd, images, log=log.append, places=places,
                                 ai_sets=ai_sets)
        except EdgeTTSError as e:
            log.append(f"Edge lỗi, dùng OmniVoice: {e}")
            final = render_story(story, "vi-VN-HoaiMyNeural", wd, images, log=log.append, places=places,
                                 ai_sets=ai_sets, tts=make_omnivoice_tts({"scenes": story["shots"]}, "vi-VN-HoaiMyNeural", log=log.append))
        frames = []
        dur = media_duration(final)
        for k in range(8):
            fp = os.path.join(wd, f"f{k}.png")
            subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-ss", f"{dur * (k + 0.5) / 8:.2f}", "-i", final,
                            "-frames:v", "1", "-vf", "scale=270:480", fp], check=False)
            if os.path.exists(fp):
                frames.append(Image.open(fp).convert("RGB"))
        sheet = Image.new("RGB", (270 * 4, 480 * 2))
        for k, f in enumerate(frames):
            sheet.paste(f, ((k % 4) * 270, (k // 4) * 480))
        b = io.BytesIO()
        sheet.save(b, "JPEG", quality=80)
        tg_send_video(keys.get("telegram_bot_token", ""), keys.get("telegram_chat_id", ""), final,
                      "Video thử kiểu tranh từng câu (TopAPI). Nhân vật Minh và Hùng đã được lưu để dùng lại.")
        video = open(final, "rb").read()
    return {"log": log, "frames": b.getvalue(), "chars": {n: m.get("sheet") for n, m in metas.items()},
            "video": video}


@app.local_entrypoint()
def tp_demo():
    r = tp_demo_run.remote()
    if r.get("error"):
        print("DEMO LỖI:", r["error"])
        return
    print("\n".join(r["log"]))
    Path("demo-frames.jpg").write_bytes(r["frames"])
    Path("demo.mp4").write_bytes(r["video"])
    for n, sh in r["chars"].items():
        if sh:
            Path(f"char-{'minh' if n == 'Minh' else 'hung'}.jpg").write_bytes(sh)


@app.local_entrypoint()
def prewarm():
    r = prewarm_backgrounds.remote()
    print("\n".join(r["report"]))
    if r["sheet"]:
        Path("bg-preview.jpg").write_bytes(r["sheet"])


@app.function(scaledown_window=300, volumes={ASSETS_DIR: assets_volume})
@modal.concurrent(max_inputs=50)
@modal.asgi_app()
def web():
    from fastapi import FastAPI, File, Form, HTTPException, UploadFile
    from fastapi.responses import HTMLResponse
    from pydantic import BaseModel, Field

    api = FastAPI(title="Story 2D Video Tool")

    class CreateReq(BaseModel):
        topic: str = Field(min_length=1, max_length=4000)
        setting: str = "xuong_may"
        voice: str = "vi-VN-HoaiMyNeural"
        api_key: str = ""
        base_url: str = ""
        model: str = ""
        telegram_bot_token: str = ""
        telegram_chat_id: str = ""
        img_api_key: str = ""
        img_base_url: str = ""
        img_model: str = ""
        img_style: str = "cartoon"
        tts_provider: str = "edge"
        tts_api_key: str = ""
        tts_base_url: str = ""
        tts_model: str = ""
        tts_voice: str = ""
        bg_mode: str = "topapi"
        music: str = "on"
        topapi_key: str = ""
        tp_service: str = "auto"
        char_ids: list = []
        auto_chars: bool = True
        video_style: str = "story"

    @api.get("/", response_class=HTMLResponse)
    def index():
        return INDEX_HTML

    @api.post("/create")
    def create(req: CreateReq):
        if req.setting not in SETTINGS:
            raise HTTPException(400, f"Bối cảnh không hợp lệ: {req.setting}")
        if req.voice not in VOICES:
            raise HTTPException(400, f"Giọng đọc không hợp lệ: {req.voice}")
        job = merge_saved_keys(req.model_dump())
        is_json = req.topic.strip().startswith(("{", "["))
        if is_json:
            try:
                script_from_json(req.topic)
            except Exception as e:
                raise HTTPException(400, str(e))
        elif not job["api_key"]:
            raise HTTPException(400, "Thiếu API key (hoặc dán kịch bản JSON vào ô chủ đề)")
        if not job["telegram_bot_token"] or not job["telegram_chat_id"]:
            raise HTTPException(400, "Thiếu TELEGRAM_BOT_TOKEN hoặc TELEGRAM_CHAT_ID")
        call = make_video.spawn(job)  # chạy ngầm, trả về ngay
        return {"ok": True, "job_id": call.object_id}

    class TestKeyReq(BaseModel):
        api_key: str = ""
        base_url: str = ""
        model: str = ""

    @api.post("/test-key")
    def test_key(req: TestKeyReq):
        from openai import OpenAI

        req = TestKeyReq(**{k: v for k, v in merge_saved_keys(req.model_dump()).items() if k in TestKeyReq.model_fields})
        if not req.api_key:
            return {"ok": False, "error": "Chưa nhập API key.", "models": []}
        client = OpenAI(api_key=req.api_key, base_url=req.base_url or None, timeout=40, max_retries=0)
        models = []
        try:
            models = sorted(m.id for m in client.models.list())
        except Exception:
            pass
        try:
            r = client.chat.completions.create(
                model=req.model, max_tokens=20,
                messages=[{"role": "user", "content": "Trả lời đúng một từ: OK"}],
            )
            return {"ok": True, "reply": (r.choices[0].message.content or "").strip()[:200], "models": models}
        except Exception as e:
            msg = f"{type(e).__name__}: {e}"
            code = getattr(e, "status_code", None)
            if code == 401:
                msg += "\n=> Key sai hoặc key không thuộc Base URL này. Key mua bên thứ 3 phải dùng Base URL của bên đó."
            elif code == 404 or "model" in str(e).lower():
                msg += "\n=> Có thể sai Model name. Xem danh sách model bên dưới (nếu có)."
            elif "Connection" in type(e).__name__:
                msg += "\n=> Không kết nối được Base URL. Kiểm tra lại địa chỉ (thường kết thúc bằng /v1)."
            return {"ok": False, "error": msg[:1500], "models": models}

    @api.post("/upload-bg")
    async def upload_bg(location: str = Form(...), file: UploadFile = File(...)):
        import io

        if location not in LOCATION_NAMES:
            raise HTTPException(400, "Địa điểm không hợp lệ")
        data = await file.read()
        if len(data) > 25 * 1024 * 1024:
            raise HTTPException(400, "Ảnh quá lớn (tối đa 25MB)")
        try:
            from PIL import ImageOps

            im = ImageOps.exif_transpose(Image.open(io.BytesIO(data))).convert("RGB")
        except Exception:
            raise HTTPException(400, "Không đọc được ảnh (dùng JPG hoặc PNG)")
        folder = Path(ASSETS_DIR, "bg")
        folder.mkdir(parents=True, exist_ok=True)
        for e in ("png", "jpg", "jpeg"):
            Path(folder, f"{location}.{e}").unlink(missing_ok=True)
        fit_cover(im, W, H).save(Path(folder, f"{location}.jpg"), quality=92)
        assets_volume.commit()
        return {"ok": True}

    @api.post("/delete-bg")
    def delete_bg(location: str = Form(...)):
        if location not in LOCATION_NAMES:
            raise HTTPException(400, "Địa điểm không hợp lệ")
        for e in ("png", "jpg", "jpeg"):
            Path(ASSETS_DIR, "bg", f"{location}.{e}").unlink(missing_ok=True)
        assets_volume.commit()
        return {"ok": True}

    @api.get("/saved-keys")
    def saved_keys():
        """Cho trình duyệt biết key nào đã lưu (key bí mật chỉ trả về 4 ký tự cuối)."""
        try:
            saved = dict(keys_store.get("main", {}) or {})
        except Exception:
            saved = {}
        out = {}
        for f, secret in SAVED_FIELDS.items():
            v = saved.get(f) or ""
            if v:
                out[f] = {"saved": True, "value": "" if secret else v, "tail": v[-4:] if secret else ""}
        return out

    @api.post("/forget-keys")
    def forget_keys():
        try:
            keys_store.pop("main", None)
        except Exception:
            pass
        return {"ok": True}

    class TopKeyReq(BaseModel):
        topapi_key: str = ""

    @api.post("/test-topapi")
    def test_topapi(req: TopKeyReq):
        key = merge_saved_keys({"topapi_key": req.topapi_key.strip()})["topapi_key"]
        if not key:
            return {"ok": False, "error": "Chưa nhập key TopAPI."}
        return topapi_check_key(key)

    @api.get("/chars")
    def chars_list():
        out = []
        for m in list_chars():
            if m.get("status") in ("queued", "working") and time.time() - m.get("created", 0) > 3600:
                m["status"], m["error"] = "failed", "Quá lâu không xong, hãy tạo lại"
            out.append({k: m.get(k) for k in ("id", "name", "gender", "age", "desc", "status", "progress", "error",
                                              "auto", "poses", "created")})
        return out

    @api.get("/char-sheet/{cid}")
    def char_sheet(cid: str):
        from fastapi.responses import Response

        m = _char_meta(cid)
        if not m or not m.get("sheet"):
            raise HTTPException(404, "Chưa có ảnh")
        return Response(m["sheet"], media_type="image/jpeg", headers={"Cache-Control": "max-age=60"})

    class CharReq(BaseModel):
        name: str = Field(min_length=1, max_length=24)
        gender: str = ""
        age: str = ""
        desc: str = Field(default="", max_length=600)
        topapi_key: str = ""
        tp_service: str = "auto"

    @api.post("/chars")
    def char_create(req: CharReq):
        key = merge_saved_keys({"topapi_key": req.topapi_key.strip()})["topapi_key"]
        if not key:
            raise HTTPException(400, "Chưa nhập key TopAPI")
        meta = new_char_meta(req.name, req.gender if req.gender in ("male", "female") else "", req.age, req.desc)
        _save_meta(meta)
        create_character.spawn(meta, key, req.tp_service)
        return {"ok": True, "id": meta["id"]}

    @api.post("/chars/{cid}/redo")
    def char_redo(cid: str, req: TopKeyReq):
        m = _char_meta(cid)
        if not m:
            raise HTTPException(404, "Không có nhân vật này")
        key = merge_saved_keys({"topapi_key": req.topapi_key.strip()})["topapi_key"]
        if not key:
            raise HTTPException(400, "Chưa nhập key TopAPI")
        m.update(status="queued", progress="đang chờ", error="", created=time.time())
        _save_meta(m)
        create_character.spawn(m, key, "auto")
        return {"ok": True}

    @api.post("/chars/{cid}/delete")
    def char_delete(cid: str):
        import shutil

        try:
            chars_store.pop(cid, None)
        except Exception:
            pass
        if re.fullmatch(r"[0-9a-f]{6,20}", cid):
            shutil.rmtree(Path(ASSETS_DIR, AI_CHAR_DIR, cid), ignore_errors=True)
            try:
                assets_volume.commit()
            except Exception:
                pass
        return {"ok": True}

    @api.get("/health")
    def health():
        return {"ok": True}

    return api
