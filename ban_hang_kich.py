"""Phần AI của kiểu "Truyện hài" trong mục Bán hàng: viết một câu chuyện có vai, có phản diện, có cú lật cuối; rồi làm đạo diễn, chọn vai và màn diễn cho từng đoạn lời.

ban_hang_viet.py gọi vào đây khi t["kieu"] == "truyen". Các màn diễn và cách dựng nằm trong ban_hang_truyen.py."""
import json
import re

import ban_hang_dung as D
import ban_hang_hinh as B
import ban_hang_truyen as T
import ban_hang_truyen_ve as V

KIEU = "truyen"
IT, NHIEU = 110, 165

VIET = """Bạn viết lời đọc cho một video bán hàng dọc 40 giây kiểu PHIM HOẠT HÌNH HÀI trên TikTok. Người ta xem hết vì chuyện vui và lạ, chứ không phải vì quảng cáo. Mỗi sản phẩm phải có một chuyện riêng.

BƯỚC 1, NGHĨ RA PHÉP VÍ (quan trọng nhất). Chuyện khó chịu mà sản phẩm giải quyết xảy ra ở một chỗ (da mặt, chân tóc, sợi vải, ống thoát, kẽ răng, đế giày, căn bếp...). Biến chỗ đó thành một THẾ GIỚI NHỎ rất quen với người Việt (con hẻm, khu trọ, quán nhậu, bến xe, chợ, đám cưới, lớp học, ký túc xá, quán cà phê, sân bóng...). Biến thủ phạm thành PHẢN DIỆN có mục đích buồn cười của con người (đi tìm phòng trọ, mở tiệc, xí chỗ, tụ tập nhậu, thu tiền bảo kê, đậu xe sai chỗ...). Sản phẩm bước vào như MỘT NHÂN VẬT với nghề hợp chuyện (cảnh sát, siêu nhân, võ sĩ, người dọn dẹp, thợ sửa, đầu bếp, bảo vệ). Cả lời chỉ dùng MỘT phép ví này từ đầu tới cuối, câu nào cũng ở trong thế giới đó. Nghĩ thầm ba phép ví, chọn cái lạ và dễ hiểu nhất.

BƯỚC 2, VIẾT, đúng thứ tự, mỗi câu gắn một "phan":
1. "mo" (1-2 câu): câu nghịch lý làm người ta khựng lại, đúng chuyện của họ. Ngắn. KHÔNG nhắc sản phẩm.
2. "lat" (1 câu): kéo người xem vào thế giới nhỏ. Kiểu "Phóng to ... lên coi, nó y chang ...".
3. "nguyen_nhan" (2-4 câu): phản diện hành động từng bước, có động từ mạnh, bước sau tệ hơn bước trước, dẫn tới đúng chuyện khó chịu ở đầu. Phải đúng kiến thức phổ thông.
4. "cach" (1-2 câu): làm sai kiểu nhiều người hay làm thì phản diện càng hả hê; làm đúng thì sao. Mẹo có ích kể cả khi không mua.
5. "san_pham" (3-4 câu, 32 đến 50 chữ): sản phẩm vào vai, câu đầu nói đúng TÊN và nó làm gì với phản diện. Các câu sau mỗi câu một điều CÓ TRONG THÔNG TIN SHOP, vẫn kể bằng thế giới đó.
6. "ket" (2-4 câu): cú lật quay lại đúng phép ví (tưởng xong rồi mà còn một chuyện buồn cười, phản diện dọn đi đâu, người chính gặp lại nó ở chỗ khác...). Rồi rủ gửi cho một người bạn cụ thể, buồn cười ("Gửi cho đứa bạn lúc nào cũng..."). Câu cuối cùng, 6 đến 11 chữ, chỉ giỏ hàng ở góc dưới bên trái.

CÁCH VIẾT
- Cả bài 120 đến 150 chữ (đếm từng tiếng), 13 đến 16 câu. Mỗi câu 4 đến 13 chữ, một hơi là xong, một hình ảnh, vẽ được thành cảnh.
- Kể như đang tám chuyện, tỉnh bơ, có duyên. Xưng "mình" hoặc không xưng, gọi "bạn". Dùng được: nè, luôn, ủa, trời, y chang, xí chỗ. Không chửi thề, không chê người xem, không đùa về ngoại hình, bệnh tật, vùng miền.
- Hài nằm ở việc phản diện cư xử y như người, không phải ở từ ngữ cường điệu. Không dùng "siêu phẩm", "đỉnh cao", "thần thánh", "cam kết", "số một", "tốt nhất".
- Câu nối câu có lý: cái này làm cái kia xảy ra. Đọc một lần là hiểu.
- Số viết bằng chữ (hai mươi gam). Chữ nước ngoài hay tên riêng khó đọc thì viết ngay sau nó cách đọc trong ngoặc nhọn, ví dụ: Vaseline {va dơ lin}. Chữ gốc luôn đứng trước ngoặc. Chữ tiếng Việt thì không cần.
- "cam_xuc" của câu: normal, shock (bất ngờ), sad (than thở), angry (phản diện lộng hành). Đa số là normal.

TRUNG THỰC, quan trọng hơn hay
- Về sản phẩm CHỈ nói điều có trong thông tin shop. Không bịa thành phần, con số, giá, giảm giá, quà, chứng nhận, lời khách khen. Shop đưa ít thì nói ít. Không nói như khách đã dùng.
- Phép ví không được thành lời hứa quá mức: sản phẩm "ra phân luồng", "dắt đi bớt", "đứng canh", chứ không "xoá sổ vĩnh viễn", "hết sạch một trăm phần trăm", "trị dứt điểm". Nói "hỗ trợ", "giúp".
- Không doạ người xem, không giục giã giả ("chỉ hôm nay", "sắp hết hàng").

VÍ DỤ để hiểu độ dí dỏm (sản phẩm tưởng tượng, phép ví này coi như đã dùng, KHÔNG lặp lại):
mo: "Giày mới giặt hôm qua, sao hôm nay mở ra cả phòng nín thở?" / lat: "Chui vào trong giày coi, nó y chang cái quán karaoke." / nguyen_nhan: "Mồ hôi tới trước, bao trọn phòng." "Vi khuẩn nghe có nước uống miễn phí, kéo cả hội tới." "Hát hò tới khuya, mùi bốc ra tận cửa." / cach: "Bạn xịt nước hoa vô, tụi nó tưởng quán lên đèn mới." "Phơi giày chỗ thoáng, tắt nhạc cái đã." / san_pham: "Rồi mời anh quản lý này, xịt giày Êm Chân." "Ảnh đi một vòng, nhắc khách về bớt." "Chai một trăm mi li, bỏ túi thể thao vừa in." / ket: "Quán vắng tanh rồi, mà sao còn nghe hát?" "À, đôi vớ hôm qua còn nằm trong ba lô." "Gửi cho đứa bạn cứ cởi giày là cả nhóm mở cửa sổ." "Giỏ hàng ở góc dưới bên trái nè!"

Trả về JSON: {"vi_von": "một câu: chỗ nào giống thế giới nào, phản diện là ai muốn gì, sản phẩm vào vai gì, cú lật cuối là gì", "tieu_de": "tiêu đề đăng bài dưới 80 ký tự, gợi tò mò, không giật tít sai", "suc_khoe": true nếu là thực phẩm chức năng, thuốc, mỹ phẩm hay đồ chăm sóc cơ thể, "dong": [{"phan": "mo", "cau": "...", "cam_xuc": "normal"}]}"""

SOAT_THEM = """
Đây là truyện hài nhân hoá: phép ví, phản diện, câu đùa là cố ý, giữ NGUYÊN, đừng sửa cho nghiêm túc. Phần "ket" được nhắc giỏ hàng. Chỉ soát điều nói thật về sản phẩm, kiến thức sai hoặc có hại, và lời hứa quá mức."""


def _ds(d, k) -> str:
    return "; ".join(f"{a} ({v[k]})" for a, v in d.items())


def dao_dien(ve_ai: bool) -> str:
    vat = {k: v for k, v in B.VAT.items() if k != "nu_cuoi"}
    return f"""Bạn là đạo diễn phim hoạt hình hài. Lời đọc đã chia thành các đoạn đánh số, mỗi đoạn là MỘT cảnh dài 1,2 đến 4 giây. Bạn chọn dàn vai cố định cho cả phim, rồi chọn màn diễn cho từng đoạn, để tắt tiếng vẫn hiểu chuyện và thấy buồn cười.

A. DÀN VAI ("vai"), 3 đến 6 vai, dùng lại suốt phim để người xem nhận ra:
Mỗi vai một mã ngắn không dấu, ví dụ "chinh", "trum", "dan", "ban".
- Người: {{"loai": "nguoi", "kieu": một trong {", ".join(B.NGUOI)} (ban_nu, ban_nam: bạn bè; be: trẻ con)}}. Vai "chinh" là người gặp chuyện khó chịu.
- Đồ vật thành nhân vật (tự có mặt, tay, chân): {{"loai": một trong các vật sau, "ten": tên hiện trên bảng, 1 đến 3 chữ, "mau": "#rrggbb" nếu cần đổi màu, "do": 0 đến 2 món đồ cho ra dáng nhân vật}}
  Vật: {_ds(vat, 3)}
  Đồ: {"; ".join(f"{k} ({v})" for k, v in V.DO.items())}
  Phản diện phải là đúng thứ gây chuyện trong lời (dầu thừa: giot màu vàng; mảng bám, bụi bẩn: vet_ban; vi khuẩn: vi_khuan; mùi: vet_ban hoặc dam_may đổi màu...) và nên có đồ như vuong_mien, kinh_den. Lính của nó là vai khác hoặc màu khác.
  Nạn nhân cũng nên là một vai (rang, ao, soi_toc, lan_da, da_day, giay...).
"vai_sp": sản phẩm (ảnh thật, tự mọc tay chân) vào vai gì: {"; ".join(f"{k} ({v})" for k, v in V.VAI_SP.items())}. Trong cảnh gọi nó là "san_pham".

B. MÀN DIỄN ("man") của mỗi cảnh, một trong:
{chr(10).join(f"- {k}: {v[1]}" for k, v in T.MAN.items())}

C. MỖI CẢNH LÀ MỘT OBJECT
"so": số của đoạn; "man": màn diễn
"nen": bối cảnh: {_ds(V.NEN, 1)}. Chuyện ngoài đời ở phòng hoặc phố. Thế giới nhỏ thì chọn MỘT bối cảnh hợp phép ví (hem, hang, rung, pho, dem, vuon) và giữ nguyên nó, cùng "mau", cùng "bien".
"mau": đổi màu cho hem, hang, rung, và nền khoe, thanh_phan: {", ".join(T.MAU)}
"bien": bảng tên của thế giới nhỏ, 2 đến 4 chữ, buồn cười, ví dụ "Hẻm lỗ chân lông"
"ai": danh sách vai, đúng thứ tự màn diễn cần. Mỗi vai là mã, hoặc object {{"vai": mã, "mood": vẻ mặt, "mood2": vẻ mặt sau khi đọc tới "luc", "dang": dáng, "lam": cử động, "thoai": lời thoại dưới 7 chữ, "luc": cụm chữ}}
  mood: {", ".join(f"{k} ({v})" for k, v in B.MOODS.items())}
  dang: {", ".join(f"{k} ({v})" for k, v in V.DANG.items())}
  lam (chỉ cho màn dien, doi_thoai, so_sanh): {", ".join(f"{k} ({v})" for k, v in T.LAM.items() if k)}
"luc": cụm 1 đến 3 chữ chép ĐÚNG trong đoạn, đọc tới đó thì việc chính xảy ra
"cho": với soi_vao, chỗ phóng vào: {", ".join(T.CHO)}
"xe": true để cả đàn đi xe máy (keo_toi, chan_duong, phinh_to, dep_loan)
"chu": với so_sanh, bang_tin
"bang": 0 đến 2 bảng chữ to [{{"chu": "ĐỪNG CHÀ", "mau": {" | ".join(T.MAU_BANG)}, "luc": "cụm chữ"}}], 1 đến 4 chữ, là ý chốt hoặc câu đùa, KHÔNG chép lại phụ đề. Khoảng một nửa số cảnh có bảng. Không bịa số liệu, công dụng.

D. CÁCH CHỌN
- Diễn đúng điều câu đang nói, đúng kẻ nào làm gì. Mỗi cảnh một việc xảy ra.
- Hai cảnh liền nhau khác màn diễn. Cả phim dùng ít nhất 8 màn khác nhau, màn "dien" không quá một phần ba.
- Đoạn "mo": giat_minh hoặc dien ở bối cảnh đời thường, đúng chỗ xảy ra chuyện. Đoạn "lat": soi_vao, rồi cảnh sau là mo_canh hoặc keo_toi trong thế giới nhỏ.
- "nguyen_nhan": keo_toi, chan_duong, am_muu, vao_nha, phinh_to. "cach": lam_sai, cang_lam_cang_te rồi lam_dung, so_sanh.
- Sản phẩm chỉ xuất hiện từ phần "san_pham". Cảnh đầu của nó là cuu; sau đó dep_loan, duoi_chay, cam_dung, khoe, thanh_phan. Mọi cảnh phần này đều phải có sản phẩm.
- Phần "ket": thanh_thoi, doi_thoai, dien (phản diện gặp chuyện buồn cười), nhan_tin cho câu rủ gửi bạn, gio_hang cho câu nhắc giỏ hàng.
- Câu gọi tên một thứ cụ thể (trái cây, mùi hương, con vật, đồ dùng) thì hiện đúng thứ đó, không lấy vật khác thay.
""" + ("""- Cần một vai không có trong danh sách vật (tối đa 3): khai vai {"loai": "ve", "mo_ta": "mô tả bằng tiếng Anh, một vật, không chữ, không nhãn hiệu", "ten": "..."}. Có vật gần giống thì đừng vẽ.
""" if ve_ai else "") + """
VÍ DỤ hai cảnh: {"so": 4, "man": "keo_toi", "nen": "hem", "mau": "da", "bien": "Hẻm lỗ chân lông", "ai": [{"vai": "dau", "mood": "cuoi"}], "xe": true, "luc": "chạy ra"} và {"so": 10, "man": "nhan_tin", "nen": "phong_ngu", "ai": [{"vai": "ban", "mood": "buon", "mood2": "ngac", "thoai": "Mày nè, coi đi!"}], "luc": "thở dài"}

Trả về JSON: {"vai": {...}, "vai_sp": "...", "canh": [đủ mọi đoạn, đúng thứ tự]}"""


TEN_PHAN = {"mo": "mở đầu", "lat": "vào thế giới nhỏ", "nguyen_nhan": "phản diện", "cach": "sai và đúng", "san_pham": "SẢN PHẨM", "ket": "kết"}


def loi_doan(doan, words) -> str:
    return "\n".join(f"{i + 1}. [{words[d['tu']]['start']:.1f}s, dài {words[d['den'] - 1]['end'] - words[d['tu']]['start']:.1f}s, {TEN_PHAN.get(d['phan'], '')}] {_cau(d, words)}" for i, d in enumerate(doan))


def _cau(d, words) -> str:
    return " ".join(w["text"] for w in words[d["tu"]:d["den"]])


def _co_that(chu: str, nguon: str) -> bool:
    """Chữ trên bảng về sản phẩm phải có trong lời hoặc thông tin shop: mọi con số, và ít nhất hai phần ba số chữ."""
    tu = D.bot_dau(chu).split()
    co = set(nguon.split())
    return all(x in co for x in tu if re.search(r"\d", x)) and sum(x in co for x in tu) * 3 >= len(tu) * 2


def _phan_dien(vai: dict, canh: list) -> str:
    """Vai đồ vật xuất hiện nhiều nhất ở các màn của phản diện."""
    dem = {}
    for c in canh:
        for k, v in enumerate(c.get("ai") or []):
            if vai.get(v["vai"], {}).get("loai") not in (None, "nguoi"):
                dem[v["vai"]] = dem.get(v["vai"], 0) + (3 if c["man"] in ("am_muu", "phinh_to", "chan_duong", "vao_nha") and not k else 1)
    return max(dem, key=dem.get) if dem else next((k for k, v in vai.items() if v["loai"] != "nguoi"), next(iter(vai), "chinh"))


def hoan_thien(kich: dict, doan: list, words: list, t: dict) -> dict:
    """Vá những chỗ AI chọn thiếu để phim luôn liền mạch: sản phẩm hiện đúng phần, bối cảnh không trống, thứ được gọi tên thì có mặt."""
    from ban_hang_vi import nhac_toi

    vai, canh = kich["vai"], kich["canh"]
    if not any(v["loai"] == "nguoi" for v in vai.values()):
        vai["chinh" if "chinh" not in vai else "nguoi1"] = {"loai": "nguoi", "kieu": t.get("nguoi") if t.get("nguoi") in B.NGUOI else "nu"}
    chinh = next(k for k, v in vai.items() if v["loai"] == "nguoi")
    trum = _phan_dien(vai, canh)
    loi_het = D.bot_dau(" ".join(w["text"] for w in words) + " " + t.get("ten", "") + " " + (t.get("thong_tin") or ""))
    truoc, nho, sp_dau = {"nen": "phong_khach"}, {}, True
    khoe = 0
    for i, (c, d) in enumerate(zip(canh, doan)):
        cau, ai = _cau(d, words), c["ai"]
        co_sp = c["man"] in T.CO_SP or any(v["vai"] == T.SP for v in ai)
        if d["phan"] in ("mo", "lat", "nguyen_nhan", "cach") and co_sp:   # chưa tới lúc sản phẩm ra mặt
            c["ai"] = ai = [v for v in ai if v["vai"] != T.SP]
            c["man"] = c["man"] if c["man"] not in T.CO_SP and ai else "dien"
        if d["phan"] == "san_pham":
            if sp_dau and c["man"] not in ("cuu", "dep_loan", "duoi_chay"):
                c["man"], c["ai"] = "cuu", [v for v in ai if vai.get(v["vai"], {}).get("loai") not in (None, "nguoi")][:2] or [{"vai": trum, "mood": "gian"}]
            elif not co_sp:
                c["man"] = ("cam_dung", "khoe")[khoe % 2]
                c["ai"] = [v for v in ai if vai.get(v["vai"], {}).get("loai") == "nguoi"][:1] or [{"vai": chinh, "mood": "cuoi"}]
            khoe += c["man"] in ("cam_dung", "khoe")
            sp_dau = False
        if i == len(canh) - 1 and "gio hang" in D.bot_dau(cau):
            c["man"] = "gio_hang"
        elif c["man"] == "gio_hang" and "gio hang" not in D.bot_dau(cau):
            c["man"] = "khoe" if d["phan"] == "san_pham" else "thanh_thoi" if c["ai"] else "dien"
        if c["man"] == "gio_hang":
            c["nen"], c["bien"] = "cho", ""
            c.setdefault("luc", "giỏ hàng")
        if c["man"] in ("cam_dung", "lam_sai", "lam_dung") and not any(vai.get(v["vai"], {}).get("loai") == "nguoi" for v in c["ai"][:1]):
            c["ai"] = [{"vai": chinh}] + [v for v in c["ai"] if v["vai"] != chinh]
        if len(c["ai"]) < T.MAN[c["man"]][0]:
            if c["man"] in ("chan_duong", "so_sanh", "doi_thoai"):
                c["man"] = "dien"
            c["ai"] = c["ai"] or [{"vai": trum if d["phan"] in ("nguyen_nhan", "san_pham") else chinh}]
        if c["man"] == "dien" and not c["ai"]:
            c["ai"] = [{"vai": chinh}]
        if c["man"] == "soi_vao" and (i + 1 == len(canh) or d["phan"] in ("san_pham", "ket")):
            c["man"] = "giat_minh"
        # bối cảnh: thiếu thì ở lại chỗ cũ; quay lại thế giới nhỏ thì giữ đúng màu và bảng tên
        if not c.get("nen"):
            c["nen"] = truoc["nen"]
        if c["nen"] not in V.TRONG_NHA and c["man"] not in T.FULL:
            cu = nho.setdefault(c["nen"], {})
            for k in ("mau", "bien"):
                if c.get(k) and k not in cu:
                    cu[k] = c[k]
                c[k] = cu.get(k, c.get(k) or "")
        elif c["man"] not in T.FULL:
            c["bien"] = c["mau"] = ""
        if c["man"] not in (*T.FULL, "so_sanh", "gio_hang"):
            truoc = c
        # bảng chữ ở phần sản phẩm phải là điều có thật
        if d["phan"] == "san_pham":
            c["bang"] = [q for q in c["bang"] if _co_that(q["chu"], loi_het)]
        if c.get("chu") and c["man"] == "bang_tin":
            c["chu"] = [q for q in c["chu"] if _co_that(q, loi_het)]
            if len(c["chu"]) < 2:
                c["man"] = "khoe" if d["phan"] == "san_pham" else "dien"
                c["ai"] = c["ai"] or [{"vai": chinh}]
        # thứ được gọi tên trong câu mà chưa có trong cảnh
        co = {vai[v["vai"]]["loai"] for v in c["ai"] if v["vai"] in vai}
        ten = [q for q in nhac_toi(cau.lower()) if q[0] in B.VAT and q[0] not in co][:3]
        nhac = []
        for vat, chu, mau in ten:
            truoc_chu = cau.lower()[:cau.lower().index(chu)].split()[-4:] if chu in cau.lower() else []
            nhac.append({"vai": vat, "luc": chu, **({"mau": mau} if mau else {}), **({"cam": True} if "không" in truoc_chu else {})})
        if nhac and c["man"] in T.FULL and not any(q.get("cam") for q in nhac):   # hương, thành phần thì bay quanh sản phẩm
            c["man"], c["ai"] = "thanh_phan", c["ai"] if c["man"] == "thanh_phan" else []
            for q in nhac:
                ma = "tp_" + q["vai"]
                vai[ma] = {"loai": q["vai"], **({"mau": q["mau"]} if q.get("mau") else {})}
                c["ai"].append({"vai": ma, "luc": q["luc"], "mood": "cuoi"})
            nhac = []
        c["nhac"] = nhac
    return kich


def che(kich: dict, doan: list) -> list:
    """Những chỗ đạo diễn chọn chưa đạt, để bảo nó sửa."""
    loi, canh = [], kich["canh"]
    trong = [i + 1 for i, c in enumerate(canh) if not c]
    if trong:
        loi.append(f"Thiếu các cảnh {trong}.")
    if len(kich["vai"]) < 2:
        loi.append('Khai "vai" có ít nhất người chính và phản diện, đúng tên vật trong danh sách.')
    c0 = [c or {"man": "", "ai": []} for c in canh]
    lap = [i + 1 for i in range(1, len(c0)) if c0[i]["man"] and c0[i]["man"] == c0[i - 1]["man"] and [v["vai"] for v in c0[i]["ai"]] == [v["vai"] for v in c0[i - 1]["ai"]]]
    if lap:
        loi.append(f"Các cảnh {lap} giống hệt cảnh ngay trước: đổi màn diễn.")
    if len(doan) > 9 and len({c["man"] for c in c0}) < 7:
        loi.append("Quá ít màn diễn khác nhau: dùng ít nhất 8 màn.")
    if sum(c["man"] == "dien" for c in c0) > max(3, len(c0) * .42):
        loi.append('Quá nhiều màn "dien": đổi bớt sang màn có hành động.')
    if not any(c["man"] in ("chan_duong", "phinh_to", "keo_toi", "am_muu", "vao_nha") for c in c0):
        loi.append("Phản diện chưa làm gì: dùng keo_toi, chan_duong, phinh_to, am_muu hoặc vao_nha ở phần phản diện.")
    return loi


def _nhan(r, kich, n):
    """Gộp câu trả lời của AI vào kịch bản hình đang có. Trả về các cảnh vừa đổi."""
    moi_vai = T.sach_vai(r.get("vai"), kich.get("ve_ai", False))
    kich["vai"] = dict(list({**kich["vai"], **moi_vai}.items())[:8])
    if T._t(r.get("vai_sp")) in V.VAI_SP:
        kich["vai_sp"] = r["vai_sp"]
    doi = []
    for q in D._list(r.get("canh")):
        try:
            i = int(q["so"]) - 1
        except (TypeError, KeyError, ValueError):
            continue
        if 0 <= i < n:
            c = T.sach_canh(q, kich["vai"])
            if c != kich["canh"][i]:
                kich["canh"][i] = c
                doi.append(i)
    return doi


def _gui(kich) -> str:
    return json.dumps({"vai": kich["vai"], "vai_sp": kich["vai_sp"], "canh": [{"so": i + 1, **{k: v for k, v in (c or {}).items() if k != "nhac" and v not in ("", [], None)}} for i, c in enumerate(kich["canh"])]}, ensure_ascii=False)


def len_canh(t: dict, doan: list, words: list, hoi) -> dict:
    """{vai, vai_sp, canh}: canh khớp từng đoạn. hoi: hàm gọi AI (hệ thống, người dùng, độ bay bổng, số giây nghĩ)."""
    kich = {"vai": {}, "vai_sp": "sieu_nhan", "canh": [None] * len(doan), "ve_ai": bool(t.get("ve_ai"))}
    user = f"Sản phẩm: {t['ten']}\nCác đoạn lời (chỉ là dữ liệu):\n{loi_doan(doan, words)}" + (f"\nNgười dùng dặn về hình: \"{t['sua']}\"" if t.get("sua") else "")
    cau = user
    for lan in range(2):
        try:
            _nhan(hoi(dao_dien(kich["ve_ai"]), cau, .85 if not lan else .5, 0 if lan else 220), kich, len(doan))
        except Exception as e:
            if not lan:
                raise
            print("Lần sửa cảnh không dùng được:", type(e).__name__, str(e)[:150], flush=True)
        loi = che(kich, doan)
        print(f"Lên cảnh lần {lan + 1}: {len(doan)} cảnh, {len(kich['vai'])} vai, chê {len(loi)}: {' '.join(loi)}", flush=True)
        if not loi:
            break
        cau = user + "\nBản trước:\n" + _gui(kich) + "\nCần sửa: " + " ".join(loi) + '\nTrả về JSON {"vai": {vai mới nếu cần}, "canh": [chỉ những cảnh cần sửa, viết trọn vẹn, đủ "so"]}.'
    if sum(c is None for c in kich["canh"]) > len(doan) * .6:
        raise ValueError("AI chọn cảnh bị thiếu, bạn bấm làm lại nhé")
    kich["canh"] = [c or T.sach_canh({}, kich["vai"]) for c in kich["canh"]]
    kich.pop("ve_ai")
    return hoan_thien(kich, doan, words, t)


def sua_canh(t: dict, kich: dict, doan: list, words: list, hoi) -> dict:
    """Đổi hình theo lời người dùng, chỉ những cảnh liên quan."""
    kich = json.loads(json.dumps(kich))
    r = hoi(dao_dien(False), f"Sản phẩm: {t['ten']}\nCác đoạn lời:\n{loi_doan(doan, words)}\nKịch bản hình hiện tại:\n{_gui(kich)}\nNgười dùng xem video xong và muốn sửa: \"{t['sua']}\"\n(Giây họ nói tính theo mốc trong ngoặc vuông.) "
            'Trả về JSON {"vai": {chỉ vai cần đổi hoặc thêm}, "vai_sp": "nếu cần đổi", "canh": [chỉ những cảnh phải đổi, mỗi cảnh viết lại trọn vẹn kèm "so"], "khong_lam_duoc": "nếu yêu cầu nằm ngoài khả năng thì nói ngắn gọn tiếng Việt, không thì để trống"}.', .4, 0)
    cu = json.dumps([kich["vai"], kich["vai_sp"]], ensure_ascii=False)
    doi = _nhan(r, kich, len(doan))
    print(f"Đổi hình các cảnh {[i + 1 for i in doi]}. {str(r.get('khong_lam_duoc') or '')[:200]}", flush=True)
    if not doi and json.dumps([kich["vai"], kich["vai_sp"]], ensure_ascii=False) == cu:
        raise ValueError(str(r.get("khong_lam_duoc") or "").strip()[:200] or "AI chưa hiểu cần đổi cảnh nào, bạn ghi rõ giây thứ mấy và muốn đổi thành gì nhé")
    return hoan_thien(kich, doan, words, t)
