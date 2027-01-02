"""Việc viết lách cho bot Telegram: gợi ý ý tưởng, viết/sửa kịch bản, viết tiêu đề và hashtag YouTube/TikTok.

vps_bot.py chạy file này trong tiến trình riêng (thư viện vẽ ảnh khá nặng, xong là trả lại RAM):
    python story_task.py <vào.json> <ra.json>
Vào: {"task": "source" | "video_words" | "video_pick" | "ideas" | "write" | "edit" | "post" | "remember" | "cover" | "char" | "bg" | "delete", ...}. Ra: {"ok": true, ...} hoặc {"ok": false, "error": "..."}.
Key lấy từ biến môi trường LLM_API_KEY, LLM_BASE_URL, LLM_MODEL. Chỉ ba việc cuối (thêm nhân vật,
thêm ảnh nền của người dùng, xoá) mới ghi vào kho nhân vật/tranh.
"""
import base64
import io
import json
import os
import re
import shutil
import sys
import time
import traceback
import unicodedata
from pathlib import Path

import anh_bia
import app
import ban_hang_viet
import doc_link
import hoc_tiktok
import audio_story
import tro_ly
import doi_thu
import local_run
import stick_story
from stories import episode, script_text
from youtube_title import TITLE_MAX, clean, youtube_line

IDEAS_PROMPT = """Bạn là người nghĩ ý tưởng cho một kênh TikTok kể chuyện hoạt hình 2D tiếng Việt có nhiều video triệu view.
Đưa ra 5 ý tưởng thật cuốn, đủ sức giữ người xem tới giây cuối.
Chỉ trả về MỘT object JSON: {"ideas": [{"title": "tên gây tò mò, dưới 60 ký tự", "hook": "câu mở đầu đọc trong 3 giây đầu, dưới 15 chữ", "idea": "2-3 câu: nhân vật là ai, muốn gì, chuyện gì chặn lại, twist cuối là gì"}]}
Một ý tưởng cuốn phải có đủ:
- Hook gây sốc hoặc mở ra một câu hỏi mà người xem phải xem tiếp mới biết. Vào thẳng chuyện, không chào hỏi, không giới thiệu.
- Cái giá thật và gần gũi: mất việc, mất tiền, mất mặt, mất người thân, bị phản bội, bị coi thường. Có con số hoặc thời hạn cụ thể.
- Căng dần: mỗi bước lại tệ hơn hoặc lạ hơn bước trước.
- Twist lật ngược điều người xem đang tin, nhưng nghĩ lại thấy hợp lý vì đã có chi tiết gài từ đầu.
- Người xem thấy mình trong đó hoặc muốn cãi nhau ở phần bình luận.
Tránh: truyện đạo lý chung chung, twist "hoá ra là mơ", người nghèo hoá ra là chủ tịch, kết ai cũng đoán được.
5 ý tưởng khác hẳn nhau về cảm xúc (hả hê, hồi hộp, rợn người, xúc động, hài). Mỗi chuyện 1-3 nhân vật và vài địa điểm đời thường. Không emoji."""

HOOK_HINT = """Mục tiêu số một là giữ người xem tới giây cuối:
- Câu đầu tiên là hook: gây sốc hoặc mở một câu hỏi ngay trong 3 giây, vào thẳng chuyện, không chào hỏi, không tả cảnh dài. Khung hình đầu cũng phải lạ hoặc căng.
- Câu hỏi mở ra ở đầu chỉ được trả lời ở gần cuối. Trả lời xong một điều thì mở ngay một điều mới.
- Cứ 4-6 câu lại có một biến cố làm tình huống căng hơn. Bỏ mọi câu không đẩy chuyện đi tới.
- Gài sớm một chi tiết nhỏ để twist cuối vừa bất ngờ vừa hợp lý.
- Máy có tiếng cười, khóc, thở dài của người thật và tự phát khi lời kể viết đúng các cụm: "bật cười", "cười phá lên", "bật khóc", "khóc nức nở", "thở dài"; hoặc câu thoại mở đầu bằng "Ha ha ha!", "Hu hu hu!". Dùng 1-3 lần ở chỗ cảm xúc mạnh nhất, đặt cụm đó ở cuối câu. Không gượng ép."""

EDIT_PROMPT = """Bạn sửa kịch bản video theo yêu cầu của người dùng. Kịch bản hiện tại là JSON đúng cấu trúc dưới đây.
Trả về TOÀN BỘ kịch bản sau khi sửa, cùng cấu trúc JSON. Chỉ đổi những gì người dùng yêu cầu, các shot khác chép y nguyên từng trường (kể cả place, image, reuse, same_as).
Người dùng gọi shot là "câu", đánh số từ 1: câu 1 là shots[0]. Đổi lời một câu thì đổi cả image/poses/cast/highlight cho khớp lời mới, và bỏ reuse/same_as của câu đó nếu tranh cũ không còn hợp. Thêm hay bớt câu thì tính lại same_as (đánh số từ 0) của các câu sau.
Người dùng đưa nguyên văn lời mới thì dùng đúng từng chữ. Nếu họ muốn dài hơn hoặc ngắn hơn thì thêm hoặc bớt câu, tối đa 46 câu.

Cấu trúc và quy tắc của kịch bản gốc:
"""

POST_PROMPT = """Bạn viết nội dung đăng YouTube và TikTok cho một video kể chuyện tiếng Việt. Chỉ trả về MỘT object JSON:
{"titles": ["3 tiêu đề gây tò mò khác nhau, hay nhất đứng đầu, mỗi cái 8-14 chữ, tối đa 65 ký tự, là câu trọn ý"], "description": "1-2 câu mời xem, không lộ twist, kết bằng một câu hỏi để người xem bình luận", "hashtags": ["#..."]}
Đúng 5 hashtag, viết liền không dấu cách, mỗi cái dưới 18 ký tự, sát nội dung nhất đứng đầu: 2-3 cái sát nội dung video, còn lại là hashtag kể chuyện phổ biến ở Việt Nam. Không emoji, không hứa hẹn sai nội dung video."""
DEFAULT_TAGS = ["#kechuyen", "#hoathinh2d", "#chuyendoithuong", "#truyenngan", "#xuhuong"]
MAX_TAGS = 5  # TikTok chỉ nhận tối đa 5 hashtag mỗi bài


def ask_json(system: str, user: str, temperature: float = 0.9) -> dict:
    return app.llm_json(system, user, os.environ["LLM_API_KEY"], os.environ.get("LLM_BASE_URL"),
                        os.environ.get("LLM_MODEL") or app.KEY_DEFAULTS["model"], temperature)


def saved_chars() -> list:
    """Nhân vật dùng được, mỗi tên một người (mới nhất)."""
    out = {}
    for m in app.list_chars():
        if m.get("status") == "ready":
            out.setdefault(m.get("name", "").strip().lower(), m)
    return list(out.values())


def picked_chars(ids: list) -> list:
    metas = [app._char_meta(c) for c in ids[:3]]
    return [m for m in metas if m and m.get("status") == "ready"]


def story_hint(picked: list, series=None) -> str:
    """Nhân vật phải dùng (nếu đã chọn), và những thứ đã vẽ sẵn để AI ưu tiên dùng lại cho đỡ tốn tiền ảnh."""
    going = bool(series and series.get("past"))
    if going:  # tập sau: chỉ người của truyện này và người vừa được chọn thêm
        known = [m for m in (app._char_meta(c["ai_id"]) for c in series["characters"] if c.get("ai_id")) if m]
        known += [m for m in picked if m not in known]
    else:
        known = picked or saved_chars()[:8]
    if going:
        cast = ("Người dùng muốn những người này có mặt trong tập, dùng đúng tên: " + ", ".join(m["name"] for m in picked) + "."
                if picked else "")
    elif picked:
        cast = app.cast_hint(picked)
    elif known:
        gt = {"male": "nam", "female": "nữ"}
        cast = ("Nhân vật đã vẽ sẵn, vẽ nhân vật mới rất tốn tiền nên hãy dùng lại đúng tên những người này khi hợp vai: "
                + "; ".join(", ".join(str(x) for x in (m["name"], gt.get(m.get("gender")), m.get("age") and
                                                       f"{m['age']} tuổi") if x) for m in known) + ".")
    else:
        cast = ""
    lib, _ = app.library_hint([m["id"] for m in known])
    return "\n".join(x for x in (HOOK_HINT, series_hint(series), cast, lib, app.places_hint(), own_places_hint()) if x)


def own_places_hint() -> str:
    own = [m["place"] for m in (app.shots_store.get(k) for k in app.shots_store.keys())
           if isinstance(m, dict) and m.get("own") and m.get("place")]
    return ("Ảnh nền người dùng tự đưa, ưu tiên dùng cho khung scene ở nơi hợp, chép y nguyên vào place:\n"
            + "\n".join(f"- {p}" for p in own)) if own else ""


def memory_text(series) -> str:
    """Phần ghi nhớ của truyện, viết ra cho AI đọc."""
    m = series.get("memory") or {}
    return "\n".join(f"{title}:\n{m[k]}" for k, title in (
        ("plot", "CỐT TRUYỆN CẢ BỘ (bắt buộc bám theo; bí mật chưa tới lúc thì không được để lộ)"),
        ("cast", "NHÂN VẬT VÀ TÌNH TRẠNG HIỆN TẠI"), ("facts", "CHI TIẾT ĐÃ KỂ, KHÔNG ĐƯỢC NÓI KHÁC ĐI"),
        ("open", "CHUYỆN ĐANG BỎ LỬNG")) if m.get(k))


def past_text(series) -> str:
    """Các tập trước: tập cũ là bản tóm tắt, tập ngay trước là nguyên lời kể."""
    out = []
    for p in series["past"]:
        if p is not series["past"][-1]:
            out.append(f"Tập {p['ep']}: {p.get('recap') or shorten(p['text'], 4000)}")
        else:
            out.append(f"NGUYÊN LỜI TẬP {p['ep']}, tập ngay trước:\n{shorten(p['text'], 26000)}")
    return "\n".join(out)


def series_hint(series) -> str:
    if series is None:
        return ""
    k, past = episode(series), series.get("past") or []
    out = [f"Đây là TẬP {k} của một truyện nhiều tập, mỗi tập một video.", memory_text(series)]
    if past:
        out.append("CÁC TẬP TRƯỚC:\n" + past_text(series))
        if series.get("characters"):
            out.append("Nhân vật đã có trong truyện. Ai có mặt trong tập này thì chép lại đúng y tên, tuổi, ngoại hình vào characters, "
                       "gọi đúng một tên đó trong mọi câu, xưng hô đúng nam nữ, không đặt tên khác cho người cũ: "
                       + json.dumps([{a: b for a, b in c.items() if a != "ai_id"} for c in series["characters"]],
                                    ensure_ascii=False))
        places = list(dict.fromkeys(x for p in reversed(past) for x in p.get("places") or []))[:12]
        if places:
            out.append("Nơi chốn đã có trong truyện, cảnh quay lại nơi cũ thì chép y nguyên vào place:\n"
                       + "\n".join(f"- {x}" for x in places))
        out.append("Câu đầu nối thẳng vào đúng tình huống ở câu cuối tập trước: cùng người, cùng lúc hoặc nói rõ đã qua bao lâu, "
                   "vừa là hook vừa nhắc chỗ bỏ lửng để người chưa xem tập trước vẫn hiểu. Không kể lại chuyện cũ quá 2 câu. "
                   "Ai chưa biết điều gì thì tập này vẫn chưa biết cho tới khi truyện kể ra. Mỗi biến cố mới phải là hậu quả của "
                   "chuyện đã kể. Nếu tập trước đã kết trọn vẹn thì mở biến cố mới nảy sinh trực tiếp từ cái kết đó.")
    elif k > 1:
        out.append("Các tập trước người dùng làm ở nơi khác. Kể sao cho người mới xem vẫn hiểu.")
    if series.get("last"):
        out.append("Đây là TẬP CUỐI: giải đáp hết các câu hỏi còn treo, có twist mạnh nhất truyện và cái kết trọn vẹn. "
                   "Câu cuối mời theo dõi kênh, không hứa hẹn tập sau.")
    else:
        out.append("Tập này CHƯA kết thúc truyện (thay cho quy tắc twist kết ở cuối): vẫn có một cao trào riêng, rồi dừng "
                   f"đúng lúc gay cấn nhất, bỏ lửng một câu hỏi lớn. Câu cuối kêu gọi theo dõi để xem tập {k + 1}.")
    return "\n".join(x for x in out if x)


def topic_of(t: dict) -> str:
    """Từ tập 2, ý tưởng gốc là chuyện đã kể rồi: đưa làm chủ đề thì AI viết lại tập 1."""
    s = t.get("series")
    if not s or not (s.get("past") or (s.get("memory") or {}).get("plot")):
        return t["topic"]
    out = f"Viết tập {episode(s)} của truyện \"{s.get('name', '')}\".\nNội dung tập này: " + (
        s.get("want") or "tự nghĩ diễn biến kế tiếp hợp lý nhất, bám cốt truyện và các chuyện đang bỏ lửng.")
    if s.get("topic") and not (s.get("memory") or {}).get("plot"):
        out += f"\nÝ tưởng gốc của cả truyện (các tập trước đã kể một phần, không kể lại): {s['topic']}"
    return out


TITLES = {"anh", "chị", "cô", "chú", "bác", "ông", "bà", "sếp", "thầy", "em", "cậu", "dì", "mẹ", "bố"}


def _bare(name: str) -> str:
    words = name.lower().split()
    while len(words) > 1 and words[0] in TITLES:
        words = words[1:]
    return " ".join(words)


def keep_characters(raw: dict, series) -> dict:
    """AI hay đổi tuổi, quần áo hoặc gọi "Minh" thành "Anh Minh": trả nhân vật cũ về đúng tên, ngoại hình và ảnh đã vẽ."""
    old = (series or {}).get("characters") or []
    if not old or not series.get("past"):
        return raw
    by_name, names = {c["name"].lower(): c for c in old}, {c["name"].lower() for c in raw["characters"]}
    bare = {}
    for c in old:
        bare.setdefault(_bare(c["name"]), []).append(c)
    rename = {}
    for i, c in enumerate(raw["characters"]):
        was = by_name.get(c["name"].lower())
        if not was:
            like = bare.get(_bare(c["name"]), [])
            if len(like) == 1 and like[0]["name"].lower() not in names:
                was = like[0]
                names.add(was["name"].lower())
        if was:
            rename[c["name"]] = was["name"]
            raw["characters"][i] = {**c, **{k: v for k, v in was.items() if v}}
    for sc in raw["shots"]:
        if sc.get("speaker") in rename:
            sc["speaker"] = rename[sc["speaker"]]
        if sc.get("cast"):
            sc["cast"] = [rename.get(n, n) for n in sc["cast"]]
        for k in ("poses", "moves"):
            if sc.get(k):
                sc[k] = {rename.get(n, n): v for n, v in sc[k].items()}
    return raw


CHECK_PROMPT = """Bạn soát lỗi mạch truyện cho một truyện nhiều tập. So tập mới với phần ghi nhớ và các tập trước.
Chỉ trả về MỘT object JSON: {"errors": [{"line": số câu, "why": "mâu thuẫn với chi tiết nào", "text": "câu đã sửa, 5-14 chữ"}]}
Chỉ báo lỗi chắc chắn: sai tên, quan hệ, con số, mốc thời gian, đồ vật, nơi chốn so với tập trước; người đã đi hoặc đã chết lại xuất hiện vô lý; nhân vật biết điều chưa ai cho họ biết; kể lại như mới một chuyện đã xảy ra; câu đầu không nối với chỗ tập trước dừng.
Sai cả xưng hô nam nữ cũng là lỗi. Đã sửa một chi tiết thì sửa luôn mọi câu khác nhắc tới chi tiết đó. Câu sửa giữ nguyên người nói, ý chính và độ dài, chỉ đổi chỗ sai, và phải nối được với câu trước và câu sau. Câu chỉ khác cách diễn đạt, hoặc tình tiết mới không mâu thuẫn, thì không phải lỗi. Không có lỗi thì trả về {"errors": []}."""
MAX_FIXES = 10


def check_story(raw: dict, series) -> None:
    """Soát tập vừa viết với các tập trước, sửa thẳng những câu mâu thuẫn. Soát không được thì giữ nguyên bản viết."""
    if not series or not series.get("past"):
        return
    lines = "\n".join(f"{i}. " + x for i, x in enumerate(script_text(raw).split("\n"), 1))
    try:
        got = ask_json(CHECK_PROMPT, f"{memory_text(series)}\n\nCÁC TẬP TRƯỚC:\n{past_text(series)}\n\n"
                       f"Nhân vật trong hình: {cast_text(raw['characters'])}\n\n"
                       f"TẬP {episode(series)} VỪA VIẾT:\n{lines}", temperature=0.2).get("errors")
    except Exception as e:
        print("Không soát được mạch truyện:", type(e).__name__, str(e)[:200], flush=True)
        return
    for x in [x for x in got if isinstance(x, dict)][:MAX_FIXES] if isinstance(got, list) else []:
        i, text = _index(x.get("line")) - 1, re.sub(r"\s+", " ", str(x.get("text") or "")).strip()
        if not 0 <= i < len(raw["shots"]) or not 4 <= len(text) <= (stick_story.TEXT_MAX_AUDIO if raw.get("audio") else 160):
            continue
        sc = raw["shots"][i]
        if (sc.get("speaker") or "narrator") != "narrator":
            text = text.removeprefix(f"{sc['speaker']} nói: ")
        if text == sc["text"]:
            continue
        print(f"Sửa mạch truyện câu {i + 1} ({str(x.get('why'))[:150]}): {sc['text']} -> {text}", flush=True)
        sc["text"] = text
        if str(sc.get("highlight") or "").lower() not in text.lower():
            sc.pop("highlight", None)


REMEMBER_PROMPT = """Bạn là người giữ mạch cho một truyện nhiều tập. Đọc tập vừa làm và phần ghi nhớ cũ, rồi cập nhật để người viết tập sau không kể sai.
Chỉ trả về MỘT object JSON, mọi giá trị là chuỗi tiếng Việt (trừ characters):
{"recap": "tóm tắt tập này trong 4-7 câu theo đúng thứ tự, giữ tên người, con số, kết quả; câu cuối nói rõ truyện dừng ở tình huống nào, ai đang ở đâu",
 "plot": "cốt truyện cả bộ trong 5-8 câu: tiền đề, nhân vật chính muốn gì, mâu thuẫn chính, bí mật lớn là gì, truyện đang đi về đâu",
 "cast": "mỗi dòng một người, dạng Tên: vai trò, quan hệ với người khác, đang muốn gì, đang ở tình trạng nào, đã biết và chưa biết điều gì",
 "facts": "mỗi dòng một chi tiết các tập sau không được nói khác: số tiền, ngày giờ, đồ vật, nơi chốn, lời hứa, luật lệ",
 "open": "mỗi dòng một câu hỏi, manh mối hoặc nguy hiểm chưa giải quyết",
 "characters": [{"name": "tên", "gender": "male | female", "age": 25, "look": "IN ENGLISH: hair, clothes, colors"}]}
Quy tắc: phần ghi nhớ cũ có thể do chính tác giả sửa, nên giữ mọi dòng còn đúng, chỉ thêm điều mới, sửa tình trạng đã đổi, và bỏ khỏi open những chuyện đã giải đáp. Chỉ ghi điều truyện có kể; riêng plot được dựa vào ý tưởng gốc. Trong facts, giữ lại các chi tiết của những tập cũ, chỉ gộp cho gọn, không bỏ. facts tối đa 25 dòng ngắn, cast và open mỗi mục tối đa 12 dòng. characters là người có mặt trong tập này."""


def cast_text(chars: list) -> str:
    """Nam hay nữ, bao nhiêu tuổi theo đúng hình đã vẽ. Truyện xưng "tôi" không nói rõ thì AI hay đoán sai."""
    return "; ".join(f"{c['name']} ({'nữ' if c.get('gender') == 'female' else 'nam' if c.get('gender') else 'không rõ'}"
                     + (f", {c['age']} tuổi" if c.get("age") else "") + ")" for c in chars) + (
        f". Người kể xưng \"tôi\" hoặc gọi \"bạn\" thường là {chars[0]['name']}. Xưng hô phải đúng nam nữ như trên." if chars else "")


def remember(t: dict) -> dict:
    """Rút phần ghi nhớ từ một tập đã làm. t: name, topic, memory, ep, text, script_characters, style."""
    m, chars = t["memory"], t.get("script_characters") or []
    people = f"Nhân vật trong hình: {cast_text(chars)}\n\n" if chars else ""
    data = ask_json(REMEMBER_PROMPT, f"Truyện: {t['name']}\nÝ tưởng gốc: {t.get('topic') or '(không có)'}\n\nPhần ghi nhớ cũ:\n"
                    f"{memory_text({'memory': m}) or '(chưa có gì)'}\n\n{people}LỜI TẬP {t['ep']}:\n{shorten(t['text'], 26000)}",
                    temperature=0.3)

    def text(v) -> str:
        if isinstance(v, dict):
            v = [f"{a}: {b}" for a, b in v.items()]
        return "\n".join(str(x).strip() for x in v) if isinstance(v, list) else str(v or "").strip()
    out = {k: text(data.get(k)) for k in ("recap", "plot", "cast", "facts", "open")}
    if not out["recap"]:
        raise ValueError("AI không tóm tắt được tập này")
    if not chars:  # tập do người dùng tự kể lại: chỉ có lời, nhân vật do AI rút ra
        chars = [c for c in data.get("characters") or [] if isinstance(c, dict) and str(c.get("name") or "").strip()]
    if not t.get("style") and chars:  # ghi luôn mã ảnh của từng người để tập sau không lấy nhầm mặt người trùng tên
        story = {"characters": app.normalize_characters({"characters": chars}), "shots": []}
        if t.get("script_characters"):
            app.link_saved_chars(story, [])
        chars = app.story_to_raw({"title": "", "genre": "", **story})["characters"]
    return {"ok": True, **out, "characters": chars}


def strip_episode(title: str) -> str:
    return re.sub(r"[\s\-–:|,(]*\btập\s+(\d+|cuối)\b\)?(\s*\(cuối\))?", "", title, flags=re.I).strip(" :-–|,") or title


def mark_episode(story: dict, series, name: str = "") -> dict:
    """Ghi số tập vào tên video và biển nhỏ ở đầu video."""
    k = episode(series)
    if k:
        label = f"Tập {k}" + (" (cuối)" if series.get("last") else "")
        story["title"] = f"{name or strip_episode(story['title'])} - {label}"
        first = story["shots"][0]
        if not first.get("time_label"):
            first["sign"] = f"TẬP {k}"
    return story


def describe(story: dict, picked: list) -> dict:
    """Kịch bản đã chuẩn hoá -> bản để lưu, kèm số ảnh phải vẽ mới."""
    if story.get("style"):  # người que: mọi thứ vẽ sẵn, trừ vài thứ lạ
        return {"ok": True, "script": story, "new_chars": [], "new_images": stick_story.new_images(story)}
    app.link_saved_chars(story, picked)
    app.reuse_library(story)
    raw = app.story_to_raw(story)
    new_chars = app.chars_to_draw(story)
    return {"ok": True, "script": raw, "new_chars": sorted(c["name"] for c in new_chars),
            "new_images": app.count_new_images(story)}


def source(t: dict) -> dict:
    """Đọc lời kể của một video YouTube. retry: máy ở mạng khác có thể đọc được."""
    try:
        return {"ok": True, **doi_thu.fetch(t["vid"])}
    except doi_thu.SourceError as e:
        return {"ok": False, "error": str(e), "retry": e.retry}


def from_source(t: dict, work) -> dict:
    """Nháp viết lại từ video có sẵn: rút dàn ý (một lần), rồi viết theo dàn ý đó thay cho ý tưởng."""
    src = t.get("source")
    if not src:
        return work(t)
    b = src.get("brief") or {}
    if "kind" not in b:  # nháp của bản cũ chưa ghi thể loại
        b = doi_thu.brief(src, lambda s, u: ask_json(s, u, temperature=0.4))
    src, light = {**src, "brief": b}, bool(b["kind"]) and b["kind"] not in doi_thu.DARK
    if light and t["task"] == "write" and not t.get("series") and (t.get("style") == "que" or (
            t.get("length") in audio_story.PARTS and t.get("style") in (None, "2d"))):
        t = {**t, "style": "b1"}  # AI tự chọn kiểu người que hay chọn kiểu nền đêm
    res = work({**t, "topic": doi_thu.learn_hint(src) if t["task"] == "ideas" else doi_thu.topic(src, ask_json)})
    res["brief"] = src["brief"]
    if res.get("script"):
        if light and res["script"].get("genre") == "kinh_di":  # thể loại quyết định nhạc nền và cảnh tối
            res["script"]["genre"] = "co_trang" if b["kind"] == "co_trang" else "hien_dai"
        res["dark_look"] = light and res["script"].get("style") == "b4"
        res["shared"] = doi_thu.shared_lines(res["script"]["shots"], src["text"])
    return res


def ideas(t: dict) -> dict:
    old = "\nĐã gợi ý rồi, đừng lặp lại: " + "; ".join(t["avoid"]) if t.get("avoid") else ""
    if t.get("series") is not None:
        old += ("\nĐây là ý tưởng cho truyện NHIỀU TẬP: mâu thuẫn đủ lớn để kéo dài ít nhất 3-5 tập, có một bí ẩn chính chỉ lộ "
                "ở tập cuối. Trong idea nói thêm cuối tập 1 bỏ lửng ở đâu.")
    if t.get("length") in audio_story.PARTS:
        old += (f"\nĐây là ý tưởng cho TRUYỆN AUDIO dài {t['length']} phút để nghe trên YouTube, không phải video TikTok ngắn: cần câu chuyện nhiều lớp, "
                "nhân vật có chiều sâu, đủ biến cố để kể lâu mà vẫn cuốn.")
    data = ask_json(IDEAS_PROMPT, f"Chủ đề: {t['topic']}{old}", temperature=1.0)
    out = []
    for x in data.get("ideas") or []:
        if isinstance(x, dict) and str(x.get("idea") or "").strip():
            idea = str(x["idea"]).strip()[:500]
            out.append({"title": str(x.get("title") or idea).strip()[:80], "idea": idea,
                        "hook": str(x.get("hook") or "").strip()[:150]})
    if not out:
        raise ValueError("AI không đưa ra ý tưởng nào")
    return {"ok": True, "ideas": out[:5]}


MIN_SHOTS = 8  # AI thỉnh thoảng trả về kịch bản cụt vài câu: coi như hỏng, viết lại


def whole(story: dict) -> dict:
    if len(story["shots"]) < MIN_SHOTS:
        raise ValueError("AI viết kịch bản bị cụt")
    return story


def write(t: dict) -> dict:
    picked, series, topic = picked_chars(t.get("chars") or []), t.get("series"), topic_of(t)
    going = bool(series and series.get("past"))  # có tập trước để nối theo
    for last in (False, True):
        try:
            length = t.get("length") or "vua"
            style = t.get("style") or "2d"
            audio = length in audio_story.PARTS
            if audio and style == "2d":
                style = "que"
            if style != "2d":
                if style == "que":  # các tập sau giữ kiểu của tập đầu
                    style = (series or {}).get("style") or style
                story = whole(stick_story.generate(
                    topic, app.SETTINGS.get(t.get("setting"), "tự chọn cho hợp câu chuyện"), style, length,
                    "\n".join(x for x in ("" if audio else HOOK_HINT, series_hint(series)) if x), os.environ["LLM_API_KEY"],
                    os.environ.get("LLM_BASE_URL"), os.environ.get("LLM_MODEL") or app.KEY_DEFAULTS["model"]))
                if going:
                    check_story(story, series)
                    story = stick_story.normalize(keep_characters(story, series), story["style"])
                return describe(mark_episode(story, series, (series or {}).get("name", "")), [])
            story = whole((app.generate_long_story if length in app.LONG_CHAPTERS else app.generate_story)(
                topic, app.SETTINGS.get(t.get("setting"), "tự chọn cho hợp câu chuyện"), os.environ["LLM_API_KEY"], os.environ.get("LLM_BASE_URL"),
                os.environ.get("LLM_MODEL") or app.KEY_DEFAULTS["model"], hint=story_hint(picked, series),
                length=length))
            if going:
                raw = app.story_to_raw(story)
                check_story(raw, series)
                # mặt từng người đã ghi sẵn trong truyện: không gán nhân vật đã chọn theo thứ tự nữa
                story, picked = app.normalize_story(keep_characters(raw, series)), []
            return describe(mark_episode(story, series, (series or {}).get("name", "")), picked)
        except ValueError:  # AI trả lời hỏng hoặc rỗng: viết lại một lần
            if last:
                raise


def edit(t: dict) -> dict:
    """Sửa theo yêu cầu. Truyện dài thì chỉ đưa cho AI những phần liên quan, các phần khác giữ nguyên."""
    old, want, series = t["script"], t["request"].strip(), t.get("series")
    going = bool(series and series.get("past"))
    names = [{k: v for k, v in c.items() if k != "ai_id"} for c in old["characters"]]
    mind = f"\nKhông sửa thành mâu thuẫn với các tập trước:\n{memory_text(series)}\n" if going else ""
    starts = app.chapter_starts(old["shots"])
    ends = starts[1:] + [len(old["shots"])]
    todo = [0] if len(starts) == 1 else pick_chapters(old, want, starts, ends)
    exact = re.fullmatch(r"câu\s+(\d+)\s*:\s*(.+)", want, re.I | re.S)  # "câu 3: lời mới" -> đúng từng chữ
    shots = []
    for k, (a, b) in enumerate(zip(starts, ends)):
        part = app.shift_same_as(old["shots"][a:b], -a, b - a)
        if k in todo:
            note = "" if len(starts) == 1 else (
                f"\nĐây là phần {k + 1}/{len(starts)} của truyện dài, gồm câu {a + 1} đến câu {b}: câu {a + 1} là shots[0]. "
                "Chỉ sửa trong phần này, giữ số câu gần như cũ nếu không được yêu cầu khác.")
            data = ask_json(EDIT_PROMPT + (audio_story.prompt(old["style"]) if old.get("audio") else stick_story.prompt(old["style"]) if old.get("style") else app.STORY_PROMPT), f"Kịch bản hiện tại:\n"
                            f"{json.dumps({**old, 'characters': names, 'shots': part}, ensure_ascii=False)}\n{mind}{note}\nYêu cầu sửa: {want}",
                            temperature=0.5)
            new = [x for x in data.get("shots") or [] if isinstance(x, dict)]
            if not new:
                raise ValueError("AI trả về kịch bản rỗng")
            if exact and len(new) == b - a and a < int(exact[1]) <= b:
                new[int(exact[1]) - 1 - a]["text"] = exact[2]
            for x in new:
                x.pop("chapter", None)
            if part[0].get("chapter"):
                new[0]["chapter"] = part[0]["chapter"]
            if len(starts) == 1:
                old = {**data, "characters": data.get("characters") or old["characters"], "style": old.get("style"), "audio": bool(old.get("audio"))}
            part = new
        shots += app.shift_same_as([{**x, "same_as": _index(x.get("same_as"))} for x in part], len(shots))
    old["shots"] = shots
    if going:
        old = keep_characters(old, series)
    name = (series or {}).get("name", "")
    if old.get("style"):
        return describe(mark_episode(stick_story.normalize(old, old["style"]), series, name), [])
    return describe(mark_episode(app.normalize_story(old), series, name), [] if going else picked_chars(t.get("chars") or []))


def _index(v) -> int:
    try:
        return int(v)
    except (TypeError, ValueError):
        return -1


def pick_chapters(script: dict, want: str, starts: list, ends: list) -> list:
    """Yêu cầu sửa đụng tới phần nào: theo số câu, số phần người dùng nói; không nói thì hỏi AI."""
    nums = [int(x) - 1 for x in re.findall(r"câu\s+(\d+)", want, re.I)]
    hit = {k for k, (a, b) in enumerate(zip(starts, ends)) if any(a <= x < b for x in nums)}
    hit |= {int(x) - 1 for x in re.findall(r"phần\s+(\d+)", want, re.I) if 1 <= int(x) <= len(starts)}
    if hit:
        return sorted(hit)
    text = "\n".join(f"PHẦN {k + 1}: " + " ".join(x["text"] for x in script["shots"][a:b])
                     for k, (a, b) in enumerate(zip(starts, ends)))
    got = ask_json("Người dùng muốn sửa một kịch bản dài. Chỉ trả về JSON {\"chapters\": [số thứ tự các phần phải sửa]}. "
                   "Chọn ít phần nhất có thể; yêu cầu áp dụng cho cả truyện thì liệt kê tất cả.",
                   f"{text}\n\nYêu cầu: {want}", temperature=0.2).get("chapters") or []
    hit = {_index(x) - 1 for x in got} & set(range(len(starts)))
    if not hit:
        raise app.LLMError("Chưa rõ cần sửa chỗ nào, bạn ghi thêm số câu hoặc số phần nhé")
    return sorted(hit)


def shorten(text: str, limit: int = 6000) -> str:
    """Lời kể quá dài thì giữ phần đầu và phần cuối."""
    return text if len(text) <= limit else text[:limit // 2] + " (...) " + text[-limit // 2:]


def clean_post(data: dict, title: str, ep: int = 0, extra=None) -> dict:
    tags = data.get("hashtags")
    titles = data.get("titles")
    titles = [x for x in map(clean, titles if isinstance(titles, list) else [titles or data.get("title") or ""]) if x]
    out = []
    for h in (tags if isinstance(tags, list) else str(tags or "").split()) + (extra or DEFAULT_TAGS):
        h = "#" + re.sub(r"\W", "", unicodedata.normalize("NFC", str(h)))
        if len(h) > 1 and h.lower() not in [x.lower() for x in out]:
            out.append(h)
    names = [x if not ep or re.search(rf"tập\s+{ep}\b", x, re.I) else f"{x} - Tập {ep}" for x in titles or [clean(title)]]
    name = next((x for x in names if len(x) <= TITLE_MAX), names[0])
    return {"ok": True, "title": name, "youtube": youtube_line(name, out[:MAX_TAGS], extra),
            "description": str(data.get("description") or "").strip()[:1000], "hashtags": out[:MAX_TAGS]}


def post(t: dict) -> dict:
    title = t["script"].get("title") or "Video kể chuyện"
    if t["script"].get("ban_hang"):
        return ban_hang_viet.bai_dang(t["script"])
    text = shorten(" ".join(s["text"] for s in t["script"]["shots"]))
    ep = episode(t.get("series"))
    note = f"\nĐây là tập {ep} của truyện nhiều tập: ghi \"Tập {ep}\" trong tiêu đề." if ep else ""
    if t["script"].get("audio"):
        note += ("\nĐây là truyện audio dài, video ngang trên YouTube: tiêu đề nên có chữ \"Truyện audio\" hoặc \"Nghe truyện\", "
                 "hashtag có #truyenaudio.")
    try:
        return clean_post(ask_json(POST_PROMPT, f"Tên kịch bản: {title}\nLời kể: {text}{note}"), title, ep)
    except Exception as e:  # AI lỗi thì vẫn có tiêu đề và hashtag cơ bản
        print("Không viết được nội dung đăng:", type(e).__name__, str(e)[:200])
        return clean_post({}, title, ep)


def cover(t: dict) -> dict:
    """Ảnh bìa YouTube cho một truyện audio đã dựng xong. t: script, title, video, out, channel."""
    text = shorten(" ".join(s["text"] for s in t["script"]["shots"]), 9000)
    got = anh_bia.make(t["title"], text, t["video"], t["out"], app.ASSETS_DIR, lambda s, u: ask_json(s, u, temperature=0.8),
                       lambda want: app.topapi_image(os.environ.get("TOPAPI_KEY") or "", want, aspect="16:9", timeout=300), t.get("channel") or "")
    return {"ok": True, **got}


def char(t: dict) -> dict:
    """Vẽ dáng gốc của nhân vật mới rồi lưu lại. Các tư thế khác được vẽ khi có video cần tới."""
    meta = app.new_char_meta(t["name"], t["gender"], t["age"], t["desc"])
    try:
        app.build_character(meta, os.environ["TOPAPI_KEY"], poses_wanted={"stand"})
    except Exception:  # không để lại nhân vật hỏng trong kho
        app.chars_store.pop(meta["id"], None)
        raise
    return {"ok": True, "id": meta["id"]}


def bg(t: dict) -> dict:
    """Ảnh nền của người dùng: lưu như một nơi chốn đã vẽ, AI viết kịch bản sẽ gọi đúng tên để dùng."""
    from PIL import ImageOps

    im = ImageOps.exif_transpose(app.Image.open(io.BytesIO(base64.b64decode(t["data"])))).convert("RGB")
    key = app.place_key(t["name"])
    folder = Path(app.ASSETS_DIR, app.TP_BG_DIR)
    folder.mkdir(parents=True, exist_ok=True)
    app.fit_cover(im, app.W, app.H).save(folder / f"{key}.png")
    app.shots_store[key] = {"id": key, "place": t["name"], "created": time.time(), "own": True}
    return {"ok": True, "id": key}


def delete(t: dict) -> dict:
    cid = t["id"]
    if t["kind"] == "char":
        app.chars_store.pop(cid, None)
        shutil.rmtree(Path(app.ASSETS_DIR, app.AI_CHAR_DIR, cid), ignore_errors=True)
    elif (app.shots_store.get(cid) or {}).get("own"):
        app.shots_store.pop(cid, None)
        Path(app.ASSETS_DIR, app.TP_BG_DIR, f"{cid}.png").unlink(missing_ok=True)
    return {"ok": True}


WORDS_PROMPT = """Bạn chọn cảnh quay làm nền cho một video truyện audio tiếng Việt. Người dùng đưa tiêu đề. Chỉ trả về MỘT object JSON: {"words": ["..."]}
Viết đúng %d cụm từ TIẾNG ANH, mỗi cụm 1-3 từ thông dụng, để tìm trong kho video miễn phí (Pixabay, Coverr).
- Tiêu đề nói về một loại cảnh (nấu ăn, mưa, làm bánh, phố đêm...) thì cả %d cụm đều là cảnh đó, nhìn từ các góc khác nhau.
- Tiêu đề là tên một câu chuyện, không nói tới loại cảnh nào, thì ĐỪNG tìm theo cốt truyện: hình chỉ là nền êm dịu cho người nghe. Khi đó chia đều giữa nấu ăn ở nhà và dọn dẹp nhà cửa, ví dụ "cooking hands", "home cooking", "washing dishes", "cleaning kitchen".
- Nấu ăn và dọn nhà thì ưu tiên cận cảnh đôi tay, bếp gia đình, kiểu châu Á.
- Mỗi cụm phải là thứ quay phim được, dễ có nhiều kết quả. Không tên riêng, không chữ trừu tượng, không người nổi tiếng, không nhãn hiệu."""

PICK_PROMPT = """Bạn lọc video nền cho một truyện audio. Người dùng đưa tiêu đề và danh sách video đánh số (mô tả tiếng Anh, trong ngoặc là từ đã tìm).
Chỉ trả về MỘT object JSON: {"pick": [các số]}. Chọn %d video hợp nhất, hợp nhất đứng đầu: đúng loại cảnh đã tìm, dễ nhìn lâu, hợp nhau về không khí. Ưu tiên cận cảnh đôi tay, bếp và nhà ở gia đình, kiểu châu Á.
Tiêu đề là tên một câu chuyện thì đừng xét cốt truyện, chỉ xét cảnh nấu ăn, dọn nhà nhìn êm mắt.
Bỏ những cái lạc đề, có nhãn hiệu, hoạt hình, hình đồ hoạ. Không đủ thì trả ít hơn."""


def video_words(t: dict) -> dict:
    n = int(t["n"])
    got = ask_json(WORDS_PROMPT % (n, n), f"Tiêu đề: {t['title']}", .5).get("words")
    words = [" ".join(re.sub(r"[^A-Za-z0-9 -]", " ", str(w)).split())[:60] for w in got] if isinstance(got, list) else []
    return {"ok": True, "words": list(dict.fromkeys(w for w in words if w))[:n]}


def video_pick(t: dict) -> dict:
    listed = "\n".join(f"{i}. {x}" for i, x in enumerate(t["videos"]))
    got = ask_json(PICK_PROMPT % int(t["n"]), f"Tiêu đề: {t['title']}\n\n{listed}", .2).get("pick")
    return {"ok": True, "pick": [int(i) for i in got if str(i).strip().isdecimal()] if isinstance(got, list) else []}


def main() -> int:
    task = json.loads(Path(sys.argv[1]).read_text(encoding="utf-8"))
    try:
        local_run.use_store()
        res = {"source": source, "video_words": video_words, "video_pick": video_pick, "ideas": lambda t: from_source(t, ideas), "write": lambda t: from_source(t, write), "edit": edit, "post": post, "cover": cover, "remember": remember, "char": char, "bg": bg, "delete": delete, "ban_hang_viet": ban_hang_viet.viet, "ban_hang_nhieu": ban_hang_viet.viet_nhieu, "ban_hang_sua": ban_hang_viet.sua, "ban_hang_hoc": hoc_tiktok.viet, "ban_hang_nghe": ban_hang_viet.nghe, "ban_hang_link": doc_link.tu_link, "ban_hang_chup": doc_link.tu_anh_chup, "tro_ly": tro_ly.tra_loi, "tro_ly_chon": tro_ly.chon, "tro_ly_pt": tro_ly.phan_tich, "tro_ly_hang": tro_ly.chon_hang, "ma_sp": doc_link.ma_san_pham}[task["task"]](task)
    except app.LLMError as e:
        res = {"ok": False, "error": str(e)}
    except Exception as e:
        traceback.print_exc()
        res = {"ok": False, "error": f"{type(e).__name__}: {str(e)[:300]}"}
    Path(sys.argv[2]).write_text(json.dumps(res, ensure_ascii=False), encoding="utf-8")
    return 0


if __name__ == "__main__":
    sys.exit(main())
