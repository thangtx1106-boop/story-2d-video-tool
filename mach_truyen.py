"""Mạch của truyện audio dài: cốt truyện có hình dáng định sẵn, viết từng phần, chặn lời kể lặp lại.

Truyện 30-60 phút phải hỏi AI nhiều lần. Trước đây mỗi phần viết hai lần, lần nào cũng đưa trọn dàn ý của phần nên AI kể lại phần đó từ đầu.
Nay mỗi phần có một vai trò riêng trong truyện (BEATS), viết một lần liền mạch. Trước khi viết, AI đọc lại toàn bộ lời đã kể rồi mới
nghĩ ra các cảnh tiếp theo. Viết xong thì biên tập, và câu nào giống câu trước đó thì bỏ.
"""
import json
import math
import re
from collections import Counter, defaultdict

SAME = .5         # hai câu chung từ ngần này số cụm 3 tiếng trở lên là kể lại
ECHO, NEAR = 6, 12  # trong 12 câu gần nhất không lặp nguyên văn 6 chữ liền nhau
RETOLD = .7       # câu giống câu đã kể tới mức này (tính cả khi viết bằng chữ khác) thì là kể lại, bỏ hẳn
DOUBT = .55       # giống tới mức này thì đưa biên tập xem
OFTEN = 3         # cụm từ đã dùng ngần này lần thì cấm dùng nữa

# Vai trò của từng phần. Mỗi phần làm một việc khác nên không thể kể lại phần trước.
BEATS = {
    "vao": "Mở ngay giữa một việc lạ đang xảy ra với nhân vật chính, thấy rõ người đó muốn gì và sắp mất gì. Hết phần, nhân vật chính lỡ làm một việc không rút lại được.",
    "dan": "Nhân vật chính tự lao vào chuyện bằng cách của mình, tưởng là khôn. Gặp một người mới có mục đích riêng. Cách đó thành công một nửa và để lại hậu quả xấu.",
    "gia": "Hậu quả ập tới từ hướng không ngờ, người thân phải chịu. Nhân vật chính phải chọn giữa hai thứ đều quý và chọn thật.",
    "ho_so": "Ra khỏi nơi quen thuộc, tới một nơi mới gặp người giữ một mảnh chuyện cũ. Chuyện cũ được dựng thành cảnh có người có việc, không chỉ nghe kể vài câu.",
    "than": "Nhịp chậm lại, ấm áp hoặc buồn cười: hai người gần nhau hơn, lộ vết thương riêng. Trong lúc yên ấy, một chi tiết nhỏ cho thấy có người thân đang nói dối.",
    "lat": "Cú lật giữa truyện: một sự thật làm người nghe phải hiểu lại mọi việc từ đầu. Người tưởng là bạn hoặc thù hoá ra khác. Mục tiêu của nhân vật chính đổi hẳn.",
    "muu": "Nhân vật chính lập kế hoạch với mục tiêu mới, kéo người từng chống mình về phe mình bằng một cuộc mặc cả. Kế hoạch được chuẩn bị cụ thể, có chỗ hồi hộp và chỗ hài.",
    "vo": "Kế hoạch chạy, đang tốt thì vỡ vì chính điểm yếu của nhân vật chính. Có người trả giá thật.",
    "day": "Đáy của truyện: nhân vật chính mất gần hết, đối mặt lỗi của mình với người mình làm tổn thương. Từ một chi tiết nhỏ đã kể ở phần đầu, họ hiểu ra điều mọi người bỏ sót.",
    "mat": "Đối mặt người giữ bí mật. Bí mật lớn lộ ra bằng lời qua tiếng lại và bằng chứng cụ thể, người giữ bí mật có lý do rất người.",
    "dinh": "Cao trào: một hành động quyết định, có nguy hiểm thật và thời gian gấp, nhân vật chính dám mất thứ mình giữ khư khư từ đầu truyện.",
    "ket": "Sau cơn bão: từng người nhận kết cục hợp lẽ, mọi câu hỏi được trả lời, một hình ảnh của phần đầu trở lại với nghĩa khác, để lại dư âm.",
}
SHAPES = {6: "vao dan ho_so lat day ket", 9: "vao dan gia ho_so lat muu vo dinh ket", 12: " ".join(BEATS)}

OUTLINE = """Bạn là nhà văn chuyên viết truyện dài đọc trên kênh audio tiếng Việt có hàng triệu lượt nghe. Người nghe bỏ đi ngay khi truyện dậm chân tại chỗ.
Từ ý tưởng được giao, nghĩ ra MỘT câu chuyện hoàn chỉnh {n} phần. Chỉ trả về MỘT object JSON:
{{"title": "tên truyện, gợi tò mò, dưới 60 ký tự", "genre": "hien_dai | co_trang | kinh_di", "style": "b1 (đời thường, tình cảm, hài) | b4 (bí ẩn, rùng rợn, sinh tồn)",
 "characters": [{{"name": "tên riêng", "gender": "male | female", "age": 25, "hair": "", "extra": "", "color": "", "call": "người kể gọi người này thế nào trong lời kể, vd: Hoài, bà Tư, ông Lực", "about": "nghề, muốn gì, giấu gì, cách nói năng riêng"}}],
 "world": "5-7 câu: thời gian, nơi chốn, hoàn cảnh; các con số, ngày giờ, quan hệ phải giữ đúng suốt truyện",
 "tone": "thể loại và không khí của truyện, giọng kể nên thế nào",
 "secret": "3-5 câu kể đúng sự thật đã xảy ra phía sau: ai làm gì, khi nào, vì sao, đang giấu bằng cách nào. Phải hợp lý từng bước",
 "clues": ["3 đến 5 chi tiết nhỏ gài ở phần nào, sau này lộ nghĩa gì ở phần nào"],
 "chapters": [{{"title": "tên phần, dưới 40 ký tự", "place": "nơi chính của phần này", "event": "3 câu ngắn: việc lớn xảy ra, do ai làm, vì muốn gì, dẫn tới đâu", "reveal": "điều người nghe biết thêm mà trước đó chưa biết", "change": "hết phần này tình thế khác hẳn lúc đầu phần ở chỗ nào", "question": "điều khiến người nghe phải nghe tiếp"}}]}}
Vai trò từng phần, theo đúng thứ tự:
{beats}
Quy tắc:
- Đúng thể loại và không khí mà yêu cầu nêu. Vai trò các phần dùng cho mọi thể loại: truyện tình cảm gia đình thì "việc lạ" là một chuyện trớ trêu trong nhà, "bí mật" là một điều thương mà giấu, "nguy hiểm" là sắp mất nhau; truyện hài thì là một hiểu lầm ngày càng to. Không tự biến truyện đời thường thành truyện ma, vụ án hay điều tra.
- Nghe một lần là hiểu: MỘT câu hỏi lớn xuyên truyện, mỗi phần MỘT việc chính. Cả truyện không quá 5 con số cần nhớ. Không hồ sơ, số liệu, thủ tục, thuật ngữ. Trung tâm là con người và tình cảm giữa họ, không phải vụ việc.
- Ý tưởng được giao chỉ là một tình huống. Câu chuyện phải rộng hơn tình huống đó: có quá khứ, có nhiều nơi chốn, nhiều người, thời gian trôi đi. Không để cả truyện quanh quẩn một chỗ, một món đồ, một cuộc cãi nhau.
- Phần nào cũng là hậu quả của phần trước. Ít nhất một nửa số phần diễn ra ở nơi chính khác nhau. Không việc gì xảy ra hai lần, kể cả đổi người hay đổi đồ vật.
- Tên nhân vật dễ nghe, mỗi người một âm đầu khác nhau, không trùng chữ hay dùng trong câu (không đặt Chúng, Đã, Mế, Lại).
- 4 đến 5 nhân vật có tên, nhân vật chính đứng đầu, ước muốn va vào nhau. Người ác cũng có lý lẽ. Người phụ không cần tên thì gọi bằng vai (bác bảo vệ, cô y tá).
- Người nghe chỉ biết điều nhân vật chính biết. Nhân vật chính chủ động, tự quyết, có lúc sai và trả giá.
- hair là một trong: {hairs}. extra là một trong: {extras}, hoặc để trống. color là một trong: {colors}. Mỗi người một kiểu tóc khác nhau.
- Chuyện đời Việt Nam cụ thể: nghề thật, đồ vật thật, tiền bạc, tình thân, lời ăn tiếng nói từng vùng. Luật pháp, bệnh tật, thiên tai, số tiền đều phải hợp lý ngoài đời. Tên làng, xã, công ty đều tự đặt, không lấy nơi có thật, không nhắc cơ quan hay người có thật.
- Tránh: tổng tài, nghèo hoá ra chủ tịch, hoá ra là mơ, tin nhắn từ số lạ, dao kề cổ, bắt cóc, công an tới đúng lúc, sinh đôi, mất trí nhớ.
- Không chép lại truyện, phim có sẵn. Không emoji."""

PLAN = """Bạn là nhà văn đang viết dở một truyện audio dài. Đọc dàn ý và toàn bộ lời đã kể, rồi nghĩ các cảnh cho phần tiếp theo. Chỉ trả về MỘT object JSON:
{"known": "4-6 câu: ngay lúc này ai đang ở đâu, ai biết điều gì, ai chưa biết, đồ vật quan trọng đang ở tay ai", "scenes": [{"place": "ở đâu, lúc nào", "who": "những ai có mặt", "happens": "3-4 câu: ai làm gì, ai nói điều gì, bị cản ra sao, kết quả thế nào", "new": "điều mới mà lời đã kể chưa có"}]}
Quy tắc:
- 4 đến 6 cảnh, theo thứ tự thời gian, nối tiếp đúng chỗ lời kể vừa dừng, đi hết việc của phần này và dừng đúng ở chỗ kết phần. Không lấn sang việc của phần sau.
- Mỗi cảnh làm câu chuyện nhích lên một bước không quay lại được. Không có cảnh chỉ để nghĩ ngợi, nhớ lại, đi tới đi lui, hỏi lại điều đã hỏi, giành lại đúng món đồ đã giành.
- Giữ đúng thể loại và không khí (tone) của truyện.
- Đọc lại lời đã kể: việc nào, kiểu cảnh nào đã có (bị bắt gặp, giằng giấy tờ, đe doạ, tìm thấy đồ giấu, điện thoại reo đúng lúc) thì lần này phải xảy ra theo cách khác hẳn.
- LỜI ĐÃ KỂ đúng hơn dàn ý. Chỗ nào dàn ý của phần này không còn khớp (người đã được cứu, điều đã lộ, việc đã xảy ra, đồ vật đã ở tay người khác) thì đổi việc của phần này cho khớp, vẫn giữ vai trò của phần và tình thế lúc kết phần.
- Khớp mọi chi tiết đã kể. Việc xảy ra phải có lý do, người đọc kỹ không bắt bẻ được.
- Có ít nhất một chỗ người nghe không đoán ra, một chi tiết đời thường đáng nhớ, và một lúc đổi không khí."""

WRITE = """Bạn là nhà văn viết truyện để ĐỌC THÀNH TIẾNG trên kênh truyện audio tiếng Việt. Văn kể gần gũi như người từng trải kể cho bạn nghe lúc đêm, rõ ràng, có duyên, mỗi chi tiết đều đáng nghe.
Chỉ trả về MỘT object JSON: {"scenes": [{"n": số cảnh, "lines": [{"who": "narrator hoặc đúng tên nhân vật nếu là lời người đó nói ra", "text": "MỘT câu 8-22 tiếng"}]}]}
Cách kể:
- Giữ đúng giọng và không khí ghi ở "tone" trong dàn ý: truyện vui thì có tiếng cười, truyện tình cảm thì ấm, truyện rùng rợn mới tối.
- Nghe một lần là hiểu. Mỗi đoạn chỉ đưa một tin mới, ít số, ít tên. Nhân vật mới xuất hiện thì cho biết ngay là ai với nhân vật chính.
- Kể ngôi thứ ba, gọi mọi người đúng như "call" trong dàn ý. Người kể không xưng tôi.
- Kể liền mạch hết các cảnh được giao, đúng thứ tự, mỗi cảnh 14 đến 18 câu: vào cảnh, chuyện xảy ra từng bước có lời qua tiếng lại, rồi hậu quả. Không lướt qua bằng vài câu tóm tắt, cũng không kéo dài bằng ý đã nói.
- Người nghe không nhìn thấy chữ, chỉ nghe. Mở mỗi cảnh phải biết ngay đang ở đâu, lúc nào, có ai. Chuyển cảnh bằng một câu nối tự nhiên.
- Luôn ở bên nhân vật chính, chỉ kể điều người đó thấy, nghe, nghĩ. Không kể việc xảy ra sau lưng họ.
- Kể có nguyên nhân có kết quả: vì sao người ta làm thế, họ được mất gì, trong đầu nghĩ gì. Người nghe phải hiểu và lo cho nhân vật, không chỉ thấy một chuỗi hành động.
- Lời thoại khoảng 1/3 số câu, đúng giọng riêng từng người, có ý ngầm, có lúc nói một đằng nghĩ một nẻo. Câu có who là nhân vật thì text chỉ gồm lời nói. Trước lời thoại phải có câu kể cho biết ai sắp nói (người đó làm gì, quay sang ai). Hai người đối đáp nhau thì được nối tối đa 3 lời thoại liền.
- Người không có trong danh sách nhân vật nói thì who là narrator và ghi rõ ai nói ngay trong câu, vd: Cô y tá bảo: Nằm im cho tôi băng.
- Kể đúng việc và đúng kết quả ghi trong từng cảnh, không thêm biến cố lớn, không để lộ điều cảnh chưa cho lộ.
- Câu dài câu ngắn xen nhau, câu kể nối việc này với việc kia cho có nhịp. Không để ba câu liền mở đầu bằng cùng một tên. Mỗi câu là câu trọn, đủ chủ ngữ. Mỗi câu thêm một điều mới; không nói một ý hai lần bằng hai câu khác chữ.
- Tả bằng chi tiết riêng, cụ thể (món ăn, đồ nghề, thói quen, câu nói quê), không tả mưa gió, bóng tối, tiếng bước chân cho dài.
- Cảm xúc hiện qua việc làm. Cấm các cụm mòn: tim đập thình thịch, mồ hôi lạnh, lạnh sống lưng, nuốt nước bọt, tay run run, nhìn chằm chằm, chết lặng, sững sờ, ánh mắt lóe lên, trong lòng dấy lên, không hiểu sao, như chưa từng có gì xảy ra.
- LỜI ĐÃ KỂ thì người nghe nhớ hết: không kể lại, không tóm tắt lại, không cho nhân vật phát hiện lại, không mở phần bằng cách nhắc chuyện cũ.
- Viết số và ký hiệu sao cho đọc lên tự nhiên. Không viết tắt. Không emoji. Không đọc tên phần, không nói "phần sau"."""

EDIT = """Bạn là biên tập viên khó tính của một kênh truyện audio. Đọc lời đã kể, rồi soát phần mới viết, từng câu có đánh số.
Chỉ trả về MỘT object JSON: {"cut": [số câu bỏ hẳn], "rewrite": [{"line": số câu, "text": "câu mới 8-22 tiếng, nối liền với câu trước và câu sau"}]}
Bỏ hẳn: việc đã kể rồi mà kể thêm lần nữa bằng chữ khác (giữ lần đầu); câu nói lại điều đã nói, câu tả lại điều đã tả, câu hỏi tu từ nhắc điều người nghe đã biết, câu tóm tắt chuyện cũ.
Bỏ lời thoại nào thì bỏ luôn câu kể dẫn vào lời đó. Câu kể nào hứa có lời nói ("hỏi một câu", "nói thêm") mà sau đó không có lời thì bỏ hoặc viết lại.
Viết lại: câu sai với chi tiết đã kể (tên, số tiền, ngày giờ, ai đang giữ cái gì, ai đã biết gì); câu khó hiểu khi chỉ nghe; câu dùng cụm mòn hoặc cụm đã dùng nhiều; câu kể ngay trước lời thoại mà chưa cho biết ai sắp nói; câu dịch gượng, không giống người Việt nói.
Câu [tên nói] thì câu mới cũng chỉ gồm lời người đó nói. Chỉ sửa câu thật sự có lỗi, phần lớn các câu để nguyên."""


def tokens(text: str) -> list:
    return re.findall(r"\w+", text.lower())


class Told:
    """Nhớ mọi câu đã kể để nhận ra câu kể lại, cả khi kể bằng chữ khác, và cụm từ dùng quá nhiều."""

    def __init__(self, names=(), lines=()):
        self.size, self.where, self.phrases, self.whole = [], defaultdict(set), Counter(), set()
        self.words, self.often, self.texts = [], Counter(), []
        self.names = {w for n in names for w in tokens(n)}
        for x in lines:
            self.add(x["text"])

    def weight(self, words: set) -> float:
        """Chữ hiếm nặng hơn chữ hay gặp: hai câu cùng nói "bát vôi", "nắp hộp sữa" thì gần như chắc là một việc."""
        n = max(200, len(self.words))
        return sum(math.log(n / max(1, self.often[w])) for w in words)

    def alike(self, text: str) -> tuple:
        """(mức giống 0-1, câu đã kể giống nhất)."""
        g, t = self.grams(text), tokens(text)
        if len(g) >= 2 and " ".join(t) in self.whole:
            return 1.0, text
        best = (0.0, "")
        near = Counter(i for x in g for i in self.where.get(x, ()))
        for i, n in near.items():
            if n >= 2 and n >= SAME * min(len(g), self.size[i]):
                best = max(best, (max(RETOLD, n / min(len(g), self.size[i])), self.texts[i]))
        mine = set(t)
        w = self.weight(mine)
        for i, other in enumerate(self.words):
            both = mine & other
            if len(both) >= 4:
                least, most = sorted((w, self.weight(other)))
                if 8 < least and most < 2 * least:  # câu ngắn nằm lọt trong câu rất dài thì thường chỉ tình cờ chung chữ
                    best = max(best, (self.weight(both) / least, self.texts[i]))
        return best

    def again(self, text: str) -> bool:
        return self.echo(text) or self.alike(text)[0] >= RETOLD

    def echo(self, text: str) -> bool:
        """Một vế vừa nói xong lại nói nguyên văn lần nữa, dù phần còn lại của câu là mới."""
        def runs(t):
            return set(zip(*(t[i:] for i in range(ECHO))))

        mine = runs(tokens(text))
        return any(mine & runs(tokens(x)) for x in self.texts[-NEAR:])

    def add(self, text: str):
        g, t = self.grams(text), tokens(text)
        for x in g:
            self.where[x].add(len(self.size))
        self.size.append(len(g))
        self.whole.add(" ".join(t))
        self.words.append(set(t))
        self.texts.append(text)
        self.often.update(set(t))
        self.phrases.update({" ".join(x) for n in (3, 4) for x in zip(*(t[i:] for i in range(n)))})

    @staticmethod
    def grams(text: str) -> set:
        t = tokens(text)
        return set(zip(t, t[1:], t[2:]))

    def worn(self, most: int = 40) -> list:
        """Các cụm từ đã dùng nhiều lần, bỏ cụm chỉ là tên người."""
        out = []
        for p, n in sorted(self.phrases.items(), key=lambda x: (-x[1], -len(x[0]))):
            if n < OFTEN or len(out) >= most:
                break
            if len(set(p.split()) - self.names) >= 3 and not any(p in q for q in out):
                out.append(p)
        return out


def shape(n: int) -> list:
    """Vai trò của n phần."""
    return [BEATS[k] for k in SHAPES[n].split()]


def script(lines: list) -> str:
    return "\n".join(x["text"] if x["who"] == "narrator" else f"[{x['who']} nói] {x['text']}" for x in lines)


def speech(text: str, who: str) -> str:
    """Lời thoại chỉ giữ lời nói: "Bà Lụa gõ bàn: Trả đây" -> "Trả đây"."""
    said = re.fullmatch(r"([^:]{2,60}):\s*['\"“]?(.+?)['\"”]?", text)
    if said and (who.lower() in said[1].lower() or re.match(r"(tôi|nó|bà|ông|anh|chị|cô|cậu|hắn|con bé|thằng bé|mẹ|bố|bác|chú)\b", said[1].lower())):
        return said[2][0].upper() + said[2][1:]
    return text


MOVES = re.compile(r"(cô|anh|chị|ông|bà|cậu|hắn|nó) (quay (sang|lại|đi|lưng|đầu)|cúi (xuống|đầu)|gật đầu|lắc đầu|nhìn (sang|xuống|theo|lên)|bước (tới|lại|ra|vào|lên|xuống)|ngẩng (lên|đầu))\b", re.I)


REPORT = re.compile(r"(Ông|Bà|Anh|Chị|Cô|Chú|Bác|Dì|Cậu) [^\W\d_a-z]\w* [^,]{2,25}, (nói|bảo|hỏi|đáp|kể)\b")


def telling(text: str, who: str) -> bool:
    """Câu kể bị AI ghi nhầm là lời thoại của who: "Mai lội tới, ngồi xuống", "Cô quay sang ông, giọng gấp." """
    own = re.match(rf"((ông|bà|anh|chị|cô|chú|bác|dì|cậu) )?{re.escape(who)} (?!đây|nè|nghe|ơi)\w", text, re.I) and not text.endswith(("?", "!"))
    return bool(own or REPORT.match(text) or MOVES.match(text) and "giọng" in text.lower())


def clean(raw, names: list) -> list:
    """Danh sách câu AI trả về -> [{"who", "text"}], bỏ câu hỏng, nhận đúng tên người nói."""
    out = []
    for x in raw if isinstance(raw, list) else []:
        text = " ".join(str(x.get("text") or "").split()).strip("\"“”") if isinstance(x, dict) else ""
        text = re.sub(r"^\[[^\]]*\]\s*", "", text)
        who = str(x.get("who") or "").strip().lower() if text else ""
        who = next((n for n in names if n.lower() == who), "narrator")
        if who != "narrator":
            text = speech(text, who)
            who = "narrator" if telling(text, who) else who
        if text:
            out.append({"who": who, "text": text})
    return out


def unclear(lines: list, me: str = "") -> list:
    """me: nhân vật chính, người kể xưng "tôi" thì cũng là người đó. Số thứ tự các lời thoại nghe không biết ai nói: hai câu kể gần nhất không nhắc tên, cũng không phải đang đối đáp."""
    out = []
    for i, x in enumerate(lines):
        if x["who"] == "narrator":
            continue
        near = lines[max(0, i - 3):i]
        name = x["who"].lower()
        if not any((name in y["text"].lower() or x["who"] == me and "tôi" in y["text"].lower()) if y["who"] == "narrator" else y["who"] == x["who"] for y in near):
            out.append(i + 1)
    return out


def doubles(lines: list, told_lines: list) -> list:
    """Các câu nghi là kể lại: (số câu, câu đã kể giống nó)."""
    told, out = Told(lines=told_lines), []
    for i, x in enumerate(lines, 1):
        much, same = told.alike(x["text"])
        if much >= DOUBT:
            out.append((i, same))
        told.add(x["text"])
    return out


def named(lines: list, me: str, calls: dict) -> list:
    """Lời thoại nào vẫn không rõ ai nói thì để người kể dẫn: "Bà Phận nói: ..."."""
    out = [dict(x) for x in lines]
    for i in unclear(lines, me):
        x = out[i - 1]
        call = calls.get(x["who"]) or x["who"]
        verb = "hỏi" if x["text"].endswith("?") else ("bảo", "nói", "đáp")[i % 3]
        out[i - 1] = {"who": "narrator", "text": f"{call[0].upper()}{call[1:]} {verb}: {x['text']}"}
    return out


LEADS = re.compile(r"\b(nói|hỏi|đáp|bảo|quát|gọi|giọng|thì thầm|lên tiếng|cãi lại|nhắc)\b", re.I)
PROMISE = re.compile(r"\b(nói|hỏi|đáp|kể|bảo)( thêm| tiếp| một câu| lại| khẽ)?(, (như|giọng) [^.,]{1,30})?\s*[.:]$|\bgiọng [^.,]{1,25}[.:]$", re.I)


def without(lines: list, cut: set) -> list:
    """Bỏ các câu trong cut. Lời thoại bị bỏ thì câu dẫn vào nó cũng bỏ, để không còn câu "cô hỏi một câu" mà chẳng có lời nào."""
    cut = set(cut)
    for i in sorted(cut):
        if i and lines[i]["who"] != "narrator" and lines[i - 1]["who"] == "narrator" and LEADS.search(lines[i - 1]["text"]):
            if i + 1 >= len(lines) or i + 1 in cut or lines[i + 1]["who"] == "narrator":
                cut.add(i - 1)
    left = [x for i, x in enumerate(lines) if i not in cut]
    return [x for i, x in enumerate(left) if not (x["who"] == "narrator" and i + 1 < len(left) and left[i + 1]["who"] == "narrator" and i and PROMISE.search(x["text"]))]


def fresh(lines: list, told_lines: list) -> tuple:
    """(các câu mới, các câu kể lại bị bỏ), so với mọi câu đã kể và các câu đứng trước."""
    told, cut = Told(lines=told_lines), set()
    for i, x in enumerate(lines):
        if told.again(x["text"]):
            cut.add(i)
        else:
            told.add(x["text"])
    return without(lines, cut), [lines[i]["text"] for i in sorted(cut)]


def edit(lines: list, told_lines: list, worn: list, me: str, known: str, ask) -> list:
    """Biên tập một phần đã viết: bỏ câu thừa, sửa câu sai hoặc mòn. Lỗi thì giữ nguyên."""
    text = "\n".join(f"{i}. {'' if x['who'] == 'narrator' else '[' + x['who'] + ' nói] '}{x['text']}" for i, x in enumerate(lines, 1))
    who, twice, before = unclear(lines, me), doubles(lines, told_lines), script(told_lines)
    user = "\n\n".join(x for x in (f"LỜI ĐÃ KỂ ở các phần trước:\n{before}\n\n{known}" if before else "", "Cụm từ đã dùng quá nhiều: " + "; ".join(worn) if worn else "",
                                   f"Lời thoại nghe chưa rõ ai nói, cần sửa câu kể ngay trước để có tên người nói: câu {', '.join(map(str, who))}" if who else "",
                                   "Câu nghi là kể lại việc đã kể, xem từng câu: đúng là kể lại thì bỏ, không phải thì viết lại cho khác hẳn:\n"
                                   + "\n".join(f"câu {i} giống câu: {same}" for i, same in twice) if twice else "",
                                   f"PHẦN MỚI VIẾT:\n{text}") if x)
    try:
        got = ask(EDIT, user)
    except Exception as e:
        print("Không biên tập được:", type(e).__name__, str(e)[:200], flush=True)
        return lines

    def num(x) -> int:
        return int(x) - 1 if str(x).isdecimal() else -1

    cut = {num(x) for x in (got.get("cut") if isinstance(got.get("cut"), list) else [])}
    cut = {i for i in cut if 0 < i < len(lines) - 1}  # giữ câu mở và câu kết
    cut = set(sorted(cut)[:len(lines) // 4])
    cut = {i for i in cut if not (lines[i]["who"] == "narrator" and lines[i + 1]["who"] != "narrator" and i + 1 not in cut)}  # câu dẫn vào lời thoại
    out, n = [dict(x) for x in lines], 0
    for x in got.get("rewrite") if isinstance(got.get("rewrite"), list) else []:
        i = num(x.get("line")) if isinstance(x, dict) else -1
        new = clean([x], [])
        if 0 <= i < len(out) and i not in cut and new and 2 <= len(new[0]["text"].split()) <= 40:
            said = new[0]["text"]
            out[i]["text"], n = said if out[i]["who"] == "narrator" else speech(said, out[i]["who"]), n + 1
    print(f"Biên tập: bỏ {len(cut)}, viết lại {n} trên {len(lines)} câu, nghi kể lại {len(twice)}, lời thoại chưa rõ người nói {len(who)}", flush=True)
    return without(out, cut)


def write_part(k: int, plan: dict, told_lines: list, told: Told, hint: str, ask, think) -> list:
    """Viết phần k (từ 1): nghĩ cảnh, viết lời, bỏ câu kể lại, biên tập. ask/think(system, user) trả về dict; think nghĩ kỹ hơn
    nhưng lâu một vài phút, dùng để nghĩ cảnh."""
    n, ch = len(plan["chapters"]), plan["chapters"][k - 1]
    names = [str(c.get("name") or "") for c in plan["characters"] if isinstance(c, dict)]
    before, worn = script(told_lines), told.worn()
    book = json.dumps({x: plan.get(x) for x in ("title", "tone", "characters", "world", "secret", "clues")}, ensure_ascii=False)
    parts = "\n".join(f"Phần {i}: {json.dumps(c, ensure_ascii=False)}" for i, c in enumerate(plan["chapters"], 1))
    job = f"PHẦN {k}/{n}: {json.dumps(ch, ensure_ascii=False)}\nVai trò của phần này: {plan['beats'][k - 1]}"
    head = f"DÀN Ý:\n{book}\n{parts}\n\n" + (f"LỜI ĐÃ KỂ:\n{before}\n\n" if before else "")
    try:
        got = think(PLAN, f"{head}Bây giờ nghĩ các cảnh cho {job}")
        scenes = [x for x in got.get("scenes") or [] if isinstance(x, dict) and str(x.get("happens") or "").strip()][:6]
        known = f"Tình thế lúc này: {got.get('known') or ''}\n"
        scenes = [f"{i}. [{x.get('place') or ''}; {x.get('who') or ''}] {x['happens']} Điều mới: {x.get('new') or ''}" for i, x in enumerate(scenes, 1)]
    except Exception as e:  # không nghĩ được cảnh thì viết thẳng từ dàn ý
        print("Không nghĩ được cảnh:", type(e).__name__, str(e)[:200], flush=True)
        known, scenes = "", []
    print(known + "\n".join(scenes), flush=True)
    extra = []
    if k == 1:
        extra.append("Đây là 5 phút đầu, quyết định người nghe ở lại hay bỏ đi. Hai ba câu đầu là lời nói thẳng điều khó tin nhất hoặc day dứt nhất nhân vật chính đã làm, có tên người, có việc cụ thể, "
                     "đủ để người nghe phải hỏi vì sao, mà không lộ bí mật. Rồi vào ngay cảnh đang diễn ra. "
                     "Không chào hỏi, không tả thời tiết, không kể lý lịch. Trong 10 câu đầu người nghe phải hiểu nhân vật chính là ai, muốn gì, đang kẹt chuyện gì. "
                     "Sau đó cứ vài câu lại có một điều mới làm chuyện khó hơn.")
        if hint:
            extra.append(f"Truyện này thuộc một truyện nhiều tập:\n{hint}")
    if k == n:
        extra.append("Đây là phần cuối: trả lời hết các câu hỏi đã gài, kết có dư âm. Câu cuối cùng cảm ơn người nghe và mời theo dõi kênh."
                     + (f" Riêng truyện nhiều tập thì theo yêu cầu này: {hint}" if hint else ""))
    else:
        extra.append("Truyện CHƯA hết: dừng bằng một việc hay một lời nói khiến phải nghe tiếp, không tổng kết, không chào, không mời theo dõi.")
    if worn:
        extra.append("Cụm từ đã dùng nhiều, không dùng nữa: " + "; ".join(worn))
    # người viết chỉ thấy cảnh của phần này: đưa cả dàn ý thì hay kể lấn sang phần sau và làm lộ bí mật
    people = json.dumps({x: plan.get(x) for x in ("title", "tone", "characters", "world")}, ensure_ascii=False)
    user = (f"TRUYỆN (điều nhân vật đang giấu thì chưa được kể ra khi cảnh chưa cho lộ):\n{people}\n\n" + (f"LỜI ĐÃ KỂ:\n{before}\n\n" if before else "")
            + (f"Bây giờ viết phần {k}/{n}.\n{known}" if scenes else f"Bây giờ viết {job}\n") + ("CÁC CẢNH PHẢI KỂ, mỗi cảnh một lần:\n" + "\n".join(scenes) if scenes else "Kể trọn phần này trong 5 cảnh.")
            + "\n\n" + "\n".join(extra))
    best, count = [], len(scenes) or 5
    for last in (False, True):
        got = ask(WRITE, user).get("scenes")
        new = [x for sc in (got if isinstance(got, list) else [])[:count] if isinstance(sc, dict) for x in clean(sc.get("lines"), names)[:26]]
        best = max(best, new, key=len)
        if len(best) >= count * 9:
            break
    calls = {str(c.get("name") or ""): str(c.get("call") or "").strip() for c in plan["characters"] if isinstance(c, dict)}
    if best:
        best = edit(best, told_lines, worn, names[0], known, ask)
        keep, old = fresh(best, told_lines)
        if old:
            print(f"Bỏ {len(old)}/{len(best)} câu kể lại: " + " | ".join(old[:6]), flush=True)
        best = named(keep, names[0], calls)
        for x in best:
            told.add(x["text"])
    print(f"LỜI KỂ PHẦN {k}:\n{script(best)}", flush=True)
    return best


def last_check(parts: list) -> list:
    """Soát lần cuối cả truyện, sau khi đã biên tập: câu nào giống một câu đã kể thì bỏ hẳn, không để sót câu trùng nào."""
    out, before, n = [], [], 0
    for part in parts:
        keep, old = fresh(part, before)
        out.append(keep or part[:1])
        before, n = before + out[-1], n + len(old)
    print(f"Soát lần cuối: bỏ {n} câu trùng", flush=True)
    return out
