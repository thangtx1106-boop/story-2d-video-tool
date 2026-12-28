"""Mạch của truyện audio dài: lập dàn ý thành từng cảnh khác nhau và chặn lời kể lặp lại.

Truyện 30-60 phút phải hỏi AI nhiều lần. Trước đây mỗi lần đều đưa trọn dàn ý của cả phần nên AI kể lại cả phần từ đầu, người nghe
nghe đi nghe lại một chuyện. Nay mỗi lần chỉ giao vài cảnh chưa kể, kèm danh sách cảnh đã kể; lời trả về được so với mọi câu trước đó.
"""
import json
import re
from collections import Counter, defaultdict

SCENES = 5        # số cảnh mỗi phần, mỗi cảnh khoảng một phút
SAME = .5         # hai câu chung từ ngần này số cụm 3 tiếng trở lên là kể lại
OFTEN = 3         # cụm từ đã dùng ngần này lần thì cấm dùng nữa

OUTLINE = """Bạn là tác giả truyện dài chuyên viết truyện audio tiếng Việt cho người nghe lúc làm việc hoặc trước khi ngủ. Người nghe bỏ đi ngay khi truyện dậm chân tại chỗ.
Lập dàn ý cho MỘT câu chuyện hoàn chỉnh, tối đa {minutes} phút, chia {least} đến {n} phần, mỗi phần 5 phút. Chỉ trả về MỘT object JSON:
{{"title": "tên truyện, gợi tò mò, dưới 60 ký tự", "genre": "hien_dai | co_trang | kinh_di", "style": "b1 (đời thường, tình cảm, hài) | b4 (bí ẩn, rùng rợn, sinh tồn)",
 "characters": [{{"name": "tên riêng", "gender": "male | female", "age": 25, "hair": "", "extra": "", "color": ""}}],
 "world": "4-6 câu: thời gian, nơi chốn, hoàn cảnh, quan hệ giữa các nhân vật, mỗi người muốn gì và giấu gì, các con số và mốc thời gian phải giữ đúng",
 "secret": "bí mật lớn của truyện, chỉ lộ ở gần cuối",
 "chapters": [{{"title": "tên phần, dưới 40 ký tự", "event": "2-3 câu: việc lớn xảy ra trong phần này, do ai làm, vì muốn gì", "reveal": "điều người nghe biết thêm mà trước đó chưa biết", "change": "hết phần này tình thế khác hẳn lúc đầu phần ở chỗ nào", "question": "câu hỏi mới khiến người nghe muốn nghe tiếp"}}]}}
Quy tắc:
- Số phần theo sức của câu chuyện: đủ biến cố thật cho {n} phần thì viết {n} phần, không đủ thì viết ít phần hơn. Không bao giờ thêm phần chỉ để cho dài.
- Mỗi phần là hậu quả của phần trước và không thể đảo chỗ. Bỏ một phần đi mà truyện vẫn hiểu được thì phần đó thừa.
- Mỗi phần một kiểu chuyện khác nhau: đi tìm, đối đầu, trốn chạy, mặc cả, phản bội, tai nạn, thú nhận, hồi tưởng, lập mưu, trả giá... Không có hai phần cùng kiểu "phát hiện manh mối rồi bị đe doạ".
- reveal của các phần không trùng nhau. Bí mật nhỏ được trả lời ngay trong 1-2 phần sau và mở ra câu hỏi lớn hơn, không giữ một câu hỏi suốt cả truyện.
- Nhân vật chính chủ động: tự quyết định, làm sai, trả giá, thay đổi. Không chỉ đi hỏi rồi sợ.
- 3 đến 5 nhân vật có tên, nhân vật chính đứng đầu, tính cách và ước muốn khác hẳn nhau. Người phụ không cần tên thì gọi bằng vai (bác bảo vệ, cô y tá).
- hair là một trong: {hairs}. extra là một trong: {extras}, hoặc để trống. color là một trong: {colors}. Mỗi người một kiểu tóc khác nhau.
- Gài chi tiết nhỏ từ sớm để bí mật vừa bất ngờ vừa hợp lý. Giữa truyện có một cú lật làm hiểu lại mọi chuyện trước đó. Phần áp chót là lúc khó khăn nhất. Phần cuối trả lời hết các câu hỏi và để lại dư âm.
- Tình tiết đời thường cụ thể, người thật việc thật kiểu Việt Nam; tránh cốt truyện sáo mòn (tổng tài, người nghèo hoá ra chủ tịch, hoá ra là mơ, tin nhắn bí ẩn từ số lạ).
- Không chép lại truyện, phim có sẵn. Không emoji."""

SCENE = """Bạn chia dàn ý truyện audio thành từng cảnh. Chỉ trả về MỘT object JSON:
{{"scenes": [{{"chapter": số phần, "place": "ở đâu, lúc nào", "who": "những ai có mặt", "happens": "2-3 câu: việc cụ thể nhìn thấy được, ai làm gì, ai nói điều gì quan trọng, bị cản ra sao", "new": "sau cảnh này có điều gì mới mà trước đó chưa có"}}]}}
Quy tắc:
- Đúng {k} cảnh cho mỗi phần được giao, theo thứ tự thời gian. Cảnh cuối của phần dẫn tới câu hỏi của phần đó.
- Mỗi cảnh làm câu chuyện nhích lên một bước không quay lại được. Không có cảnh chỉ để nghĩ ngợi, nhớ lại, đi tới đi lui, hỏi lại điều đã hỏi, tìm lại thứ đã tìm.
- Không lặp kiểu cảnh đã có: đã có một lần bị bắt gặp, một cuộc gọi đe doạ, một lần tìm thấy giấy tờ thì lần sau chuyện phải xảy ra theo cách khác, ở nơi khác, với người khác.
- Phần 1 phải giữ được người nghe ngay: cảnh 1 đang ở giữa một việc lạ, có người muốn một thứ và gặp trở ngại; hết cảnh 2 đã rõ nhân vật chính có thể mất gì; hết cảnh 3 có một chuyện ngoài dự đoán; cảnh 5 khiến không thể quay lại như cũ. Không mở bằng giới thiệu, đi dạo quanh hay tả trời.
- Thay đổi nhịp: xen cảnh căng với cảnh ấm áp, buồn cười, tranh cãi, hành động.
- Điều đã lộ ra thì nhân vật nhớ và dùng nó, không phát hiện lại lần nữa."""

REVIEW = """Bạn là biên tập viên khó tính, đọc danh sách cảnh của một truyện audio trước khi viết. Tìm những cảnh trùng nhau về việc xảy ra, trùng cách xảy ra (cùng kiểu bắt gặp, đe doạ, tìm thấy giấy tờ, gõ cửa, điện thoại reo), cảnh không đem lại điều gì mới, hoặc mâu thuẫn với cảnh trước.
Chỉ trả về MỘT object JSON: {"scenes": [{"n": số thứ tự cảnh cần thay, "why": "trùng với cảnh nào, hoặc thừa vì sao", "place": "", "who": "", "happens": "2-3 câu, việc mới hẳn, vẫn khớp với cảnh trước và cảnh sau", "new": ""}]}
Giữ lại cảnh sớm hơn, thay cảnh muộn hơn. Cảnh đã tốt thì không liệt kê. Không có gì phải thay thì trả về danh sách rỗng."""

POLISH = """Bạn là biên tập viên truyện audio, đọc một phần truyện và cắt mọi chỗ làm người nghe thấy lặp. Lời đánh số từng câu.
Chỉ trả về MỘT object JSON: {"cut": [số câu bỏ hẳn], "rewrite": [{"line": số câu, "text": "câu mới 8-20 tiếng, đọc nối liền với câu trước và câu sau"}]}
Bỏ hẳn: câu nói lại điều câu trước hoặc phần trước đã nói, câu tả lại nơi chốn hay cảm giác đã tả, câu hỏi tu từ nhắc lại điều người nghe đã biết, câu tóm tắt chuyện đã qua.
Viết lại: câu dùng cụm từ mòn hoặc cụm đã dùng nhiều lần; thay bằng một cử chỉ, một vật, một lời cụ thể chỉ có trong truyện này.
Không bỏ câu chứa việc mới, lời thoại cần cho mạch, hay câu mở đầu và câu kết của phần. Bỏ xong đọc vẫn liền mạch. Không sửa câu đang tốt."""

RULES = """- Kể đúng những cảnh được giao, kể tới đâu xong tới đó. Cảnh ĐÃ KỂ thì người nghe đã biết: không kể lại, không tóm tắt lại, không cho nhân vật phát hiện lại. Cảnh SẼ KỂ SAU thì chưa được nhắc.
- Mỗi câu thêm một điều mới: một việc, một lời, một chi tiết. Không nói một ý hai lần bằng hai câu khác chữ. Không kéo dài bằng tả mưa gió, tiếng bước chân, thở dài, nhìn nhau.
- Tả nơi chốn một lần lúc mới tới, bằng một hai chi tiết riêng của nơi đó.
- Cảm xúc hiện qua việc làm cụ thể. Tránh cụm mòn: tim đập thình thịch, mồ hôi lạnh, lạnh sống lưng, nuốt nước bọt, tay run run, nhìn chằm chằm, chết lặng, trong lòng dấy lên, không hiểu sao."""


def tokens(text: str) -> list:
    return re.findall(r"\w+", text.lower())


class Told:
    """Nhớ mọi câu đã kể để nhận ra câu kể lại và cụm từ dùng quá nhiều."""

    def __init__(self, names=()):
        self.size, self.where, self.phrases = [], defaultdict(set), Counter()
        self.names = {w for n in names for w in tokens(n)}

    def again(self, text: str) -> bool:
        g = self.grams(text)
        if len(g) < 3:  # câu rất ngắn ("Dạ, em hiểu rồi.") thì lặp cũng tự nhiên
            return False
        near = Counter(i for x in g for i in self.where.get(x, ()))
        return any(n >= 3 and n >= SAME * min(len(g), self.size[i]) for i, n in near.items())

    def add(self, text: str):
        g, t = self.grams(text), tokens(text)
        for x in g:
            self.where[x].add(len(self.size))
        self.size.append(len(g))
        self.phrases.update({" ".join(x) for n in (3, 4) for x in zip(*(t[i:] for i in range(n)))})

    @staticmethod
    def grams(text: str) -> set:
        t = tokens(text)
        return set(zip(t, t[1:], t[2:]))

    def fresh(self, shots: list) -> tuple:
        """(các câu mới, các câu kể lại). Câu mới được ghi nhớ luôn."""
        keep, old = [], []
        for s in shots:
            if self.again(s["text"]):
                old.append(s["text"])
            else:
                self.add(s["text"])
                keep.append(s)
        return keep, old

    def worn(self, most: int = 40) -> list:
        """Các cụm từ đã dùng nhiều lần, bỏ cụm chỉ là tên người."""
        out = []
        for p, n in sorted(self.phrases.items(), key=lambda x: (-x[1], -len(x[0]))):
            if n < OFTEN or len(out) >= most:
                break
            if len(set(p.split()) - self.names) >= 3 and not any(p in q for q in out):
                out.append(p)
        return out


def brief(scenes: list) -> str:
    return "\n".join(f"{s['n']}. [phần {s['chapter']}; {s['place']}; {s['who']}] {s['happens']} Điều mới: {s['new']}" for s in scenes)


def _scene(x: dict, old: dict) -> dict:
    return {**old, **{k: str(x[k]).strip() for k in ("place", "who", "happens", "new") if str(x.get(k) or "").strip()}}


def scenes(plan: dict, ask, log=print) -> list:
    """Dàn ý từng phần -> danh sách cảnh, đã được soát trùng. ask(system, user) trả về dict."""
    chapters, out = plan["chapters"], []
    head = "Dàn ý:\n" + json.dumps({k: plan.get(k) for k in ("title", "world", "secret", "characters")}, ensure_ascii=False)
    parts = "\n".join(f"Phần {i}: {json.dumps(c, ensure_ascii=False)}" for i, c in enumerate(chapters, 1))
    system = SCENE.format(k=SCENES)
    for a in range(0, len(chapters), 3):
        todo = list(range(a + 1, min(a + 3, len(chapters)) + 1))
        done = f"\n\nCác cảnh đã có, không được lặp lại:\n{brief(out)}" if out else ""
        for last in (False, True):
            got = ask(system, f"{head}\n{parts}{done}\n\nBây giờ chia cảnh cho phần {', '.join(map(str, todo))}, đúng {SCENES} cảnh mỗi phần.").get("scenes")
            by = defaultdict(list)
            for x in got if isinstance(got, list) else []:
                if isinstance(x, dict) and str(x.get("happens") or "").strip() and str(x.get("chapter")).strip().isdecimal():
                    by[int(x["chapter"])].append(x)
            if all(len(by[k]) >= 2 for k in todo):
                break
            if last:
                raise ValueError("AI không chia được cảnh")
        for k in todo:
            for x in by[k][:SCENES]:
                out.append(_scene(x, {"n": len(out) + 1, "chapter": k, "place": "", "who": "", "new": ""}))
    try:
        fixes = ask(REVIEW, f"{head}\n\nDanh sách cảnh:\n{brief(out)}").get("scenes")
    except Exception as e:
        print("Không soát được dàn ý:", type(e).__name__, str(e)[:200], flush=True)
        fixes = []
    n = 0
    for x in fixes if isinstance(fixes, list) else []:
        if isinstance(x, dict) and str(x.get("n")).isdecimal() and 1 <= int(x["n"]) <= len(out) and str(x.get("happens") or "").strip():
            i = int(x["n"]) - 1
            out[i], n = _scene(x, out[i]), n + 1
    print(brief(out), flush=True)
    log(f"Dàn ý: {len(chapters)} phần, {len(out)} cảnh, thay {n} cảnh trùng hoặc thừa", flush=True)
    return out


def polish(shots: list, before: list, worn: list, ask) -> list:
    """Biên tập một phần đã viết: bỏ câu thừa, thay câu mòn. Lỗi thì giữ nguyên."""
    lines = "\n".join(f"{i}. {'' if s['speaker'] == 'narrator' else '[' + s['speaker'] + ' nói] '}{s['text']}" for i, s in enumerate(shots, 1))
    told = f"Chuyện người nghe đã biết từ các phần trước:\n{brief(before)}\n\n" if before else ""
    try:
        got = ask(POLISH, f"{told}Cụm từ đã dùng quá nhiều: {'; '.join(worn) or 'chưa có'}\n\nPhần cần biên tập:\n{lines}")
    except Exception as e:
        print("Không biên tập được:", type(e).__name__, str(e)[:200], flush=True)
        return shots
    num = lambda x: int(x) - 1 if str(x).isdecimal() else -1  # noqa: E731
    cut = {i for i in map(num, got.get("cut") if isinstance(got.get("cut"), list) else []) if 0 < i < len(shots) - 1}
    cut = set(sorted(cut)[:len(shots) // 3])
    out, n = [dict(s) for s in shots], 0
    for x in got.get("rewrite") if isinstance(got.get("rewrite"), list) else []:
        i = num(x.get("line")) if isinstance(x, dict) else -1
        text = " ".join(str(x.get("text") or "").split()) if i >= 0 else ""
        if 0 <= i < len(out) and i not in cut and 3 <= len(text.split()) <= 40:
            out[i]["text"], n = re.sub(r"^\[[^\]]*\]\s*", "", text), n + 1
    print(f"Biên tập: bỏ {len(cut)}, viết lại {n} trên {len(shots)} câu", flush=True)
    return [s for i, s in enumerate(out) if i not in cut]
