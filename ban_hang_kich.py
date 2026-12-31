"""Phần AI của kiểu "Truyện hài" trong mục Bán hàng: viết một câu chuyện có vai, có phản diện, có cú lật cuối; rồi làm đạo diễn, chọn vai và màn diễn cho từng đoạn lời.

ban_hang_viet.py gọi vào đây khi t["kieu"] == "truyen". Các màn diễn và cách dựng nằm trong ban_hang_truyen.py."""
import json
import re

import ban_hang_boi_canh as BC
import ban_hang_dung as D
import ban_hang_hinh as B
import ban_hang_truyen as T
import ban_hang_truyen_ve as V

KIEU = "truyen"
IT, NHIEU = 110, 165

VIET = """Bạn viết lời đọc cho một video bán hàng dọc 40 giây kiểu PHIM HOẠT HÌNH HÀI trên TikTok. Người ta xem hết vì chuyện vui và lạ, chứ không phải vì quảng cáo. Mỗi sản phẩm phải có một chuyện riêng.

PHÉP VÍ là xương sống. Chỗ xảy ra chuyện khó chịu là một THẾ GIỚI NHỎ quen thuộc, thủ phạm là PHẢN DIỆN muốn một điều rất đời thường, sản phẩm bước vào như MỘT NHÂN VẬT có nghề hợp chuyện. Đưa sẵn ý chuyện thì viết đúng ý đó. Chưa đưa thì nghĩ thầm năm ý, bỏ ba ý hiện ra đầu tiên vì ai cũng nghĩ ra, chọn ý lạ mà vẫn hiểu ngay. Cả lời chỉ dùng MỘT phép ví, câu nào cũng ở trong thế giới đó.

THỨ TỰ, mỗi câu gắn một "phan":
1. "mo" (1-2 câu): câu làm người ta khựng lại, đúng chuyện của họ. Hay nhất là nói một điều vô lý bằng giọng tỉnh bơ ("Bồn rửa nhà bạn không nghẹt đâu. Dưới đó đang có đám cưới."). KHÔNG nhắc sản phẩm.
2. "lat" (1 câu): kéo người xem chui vào thế giới nhỏ, thấy ngay một chi tiết cụ thể ở đó.
3. "nguyen_nhan" (3-4 câu): phản diện đi từng bước để đạt điều nó muốn, bước sau quá đà hơn bước trước, dẫn tới đúng chuyện khó chịu ở đầu. Có ít nhất một câu phản diện TỰ NÓI, ngắn, y như người ("Nó nói: còn chỗ, vô luôn!"). Phải đúng kiến thức phổ thông.
4. "cach" (1-2 câu): làm sai kiểu nhiều người hay làm thì phản diện hiểu lầm một cách buồn cười và càng ở lì; làm đúng thì sao. Mẹo có ích kể cả khi không mua.
5. "san_pham" (3-4 câu, 32 đến 50 chữ): sản phẩm vào vai, câu đầu nói đúng TÊN và nghề của nó trong chuyện. Các câu sau mỗi câu một điều CÓ TRONG THÔNG TIN SHOP, kể bằng việc nhân vật đó làm, không đọc như nhãn chai.
6. "ket" (3-4 câu): tưởng xong mà CHƯA: một chi tiết bất ngờ nhưng có lý, đã nằm sẵn trong đời thật của người xem, quay lại đúng phép ví. Rồi rủ gửi cho một người có tật cụ thể, ai nghe cũng nghĩ ra ngay một cái tên. Câu cuối cùng, 6 đến 11 chữ, chỉ giỏ hàng ở góc dưới bên trái.

- KHÔNG lấy chuyện thuê phòng, khu trọ, chủ trọ làm phép ví: đã có kênh khác làm nổi tiếng.

CÁCH VIẾT
- Cả bài 120 đến 150 chữ (đếm từng tiếng), 13 đến 16 câu. Mỗi câu 4 đến 13 chữ, một hơi là xong, một hình ảnh, vẽ được thành cảnh.
- Kể như đang tám chuyện, tỉnh bơ, có duyên. Xưng "mình" hoặc không xưng, gọi "bạn". Dùng được: nè, luôn, ủa, trời, y chang, xí chỗ. Không chửi thề, không chê người xem, không đùa về ngoại hình, bệnh tật, vùng miền.
- Hài nằm ở việc phản diện cư xử y như người và rất nghiêm túc với việc của nó. Người kể không cười, không tự khen là vui, không giải thích câu đùa.
- CỤ THỂ thắng chung chung: "cái muỗng cà phê rớt từ hồi tháng ba" vui, "một vật lạ" thì không. Mỗi câu phải có một người làm một việc, hoặc một đồ vật nhìn thấy được.
- Câu bị coi là NHẠT, phải bỏ: nói lại ý câu trước; chỉ gọi tên phép ví mà không có việc xảy ra ("vi khuẩn như những vị khách không mời"); khẩu hiệu ("tạm biệt mùi hôi", "tự tin toả sáng"); câu thay sản phẩm khác vào vẫn đúng. Không dùng "siêu phẩm", "đỉnh cao", "thần thánh", "cam kết", "số một", "tốt nhất".
- Câu nối câu có lý: cái này làm cái kia xảy ra. Đọc một lần là hiểu.
- Số viết bằng chữ (hai mươi gam). Chữ nước ngoài hay tên riêng khó đọc thì viết ngay sau nó cách đọc trong ngoặc nhọn, ví dụ: Vaseline {va dơ lin}. Chữ gốc luôn đứng trước ngoặc. Chữ tiếng Việt thì không cần.
- "cam_xuc" của câu: normal, shock (bất ngờ), sad (than thở), angry (phản diện lộng hành). Đa số là normal.

TRUNG THỰC, quan trọng hơn hay
- Về sản phẩm CHỈ nói điều có trong thông tin shop. Không bịa thành phần, con số, giá, giảm giá, quà, chứng nhận, lời khách khen. Shop đưa ít thì nói ít. Không nói như khách đã dùng.
- Phép ví không được thành lời hứa quá mức: sản phẩm "ra phân luồng", "dắt đi bớt", "đứng canh", chứ không "xoá sổ vĩnh viễn", "hết sạch một trăm phần trăm", "trị dứt điểm". Nói "hỗ trợ", "giúp".
- Không doạ người xem, không giục giã giả ("chỉ hôm nay", "sắp hết hàng").

VÍ DỤ để hiểu độ dí dỏm (sản phẩm tưởng tượng, các phép ví này coi như đã dùng, KHÔNG lặp lại, không chép câu nào):
Ví dụ 1, bột thông cống. mo: "Bồn rửa nhà bạn không nghẹt đâu." "Dưới đó đang có đám cưới." / lat: "Chui xuống ống coi, rạp dựng kín cả đường." / nguyen_nhan: "Dầu mỡ là chú rể, tới sớm, đứng ì ngay cổng." "Tóc với cơm thừa là hai họ, nắm tay nhau thành hàng." "Nước xin đi nhờ, cả rạp kêu: ở lại dự tiệc luôn!" / cach: "Bạn lấy cây chọc, họ tưởng mời nhảy, ôm nhau càng chặt." "Dội nước ấm trước đã, chú rể mềm lòng liền." / san_pham: "Rồi mời chị chủ rạp, bột thông cống Thông Lẹ." "Chỉ sủi bọt một vòng, nhắc hai họ nhích ra." "Mỗi lần một gói, chờ ba mươi phút rồi xả nước." / ket: "Rạp dẹp rồi, mà ai còn ngồi khóc dưới kia?" "À, cái muỗng cà phê, rớt xuống từ hồi tháng ba." "Gửi cho người rửa chén xong cứ lùa hết xuống bồn." "Giỏ hàng ở góc dưới bên trái nè!"
Ví dụ 2, kem bôi chống muỗi. mo: "Ngồi chung cả nhóm, sao muỗi chỉ gọi món là bạn?" / lat: "Bay lên cao mà coi, chân bạn là quầy buffet {búp phê}." / nguyen_nhan: "Mồ hôi với hơi thở là bảng hiệu bật đèn sáng trưng." "Con đầu tiên ghé thử, chấm quán này năm sao." "Nửa tiếng sau nó dắt cả công ty tới liên hoan." / cach: "Bạn đập một con, mấy con kia được thêm phần." "Mặc quần dài, úp cái thau đọng nước, quán ế liền." / san_pham: "Rồi giao cửa cho anh bảo vệ, kem bôi Vắng Muỗi." "Ảnh đứng ngay ngoài da, đưa mùi sả ra nói: hết bàn." "Tuýp sáu mươi gam, bốn tiếng đổi ca một lần." / ket: "Quán mình đóng cửa, mà sao vẫn nghe tiếng cụng ly?" "Ủa, thằng em ngồi kế bên vừa mở chi nhánh hai." "Gửi cho đứa bạn đi cà phê lúc nào cũng gãi chân." "Giỏ hàng ở góc dưới bên trái nha!"

Trả về JSON: {"vi_von": "một câu: chỗ nào giống thế giới nào, phản diện là ai muốn gì, sản phẩm vào vai gì, cú lật cuối là gì", "tieu_de": "tiêu đề đăng bài dưới 80 ký tự, gợi tò mò, không giật tít sai", "suc_khoe": true nếu là thực phẩm chức năng, thuốc, mỹ phẩm hay đồ chăm sóc cơ thể, "dong": [{"phan": "mo", "cau": "...", "cam_xuc": "normal"}]}"""

Y_TUONG = """Bạn là người nghĩ ý tưởng cho phim hoạt hình hài 40 giây trên TikTok, mỗi phim lồng một sản phẩm. Người xem ở lại vì chuyện lạ và buồn cười. Bạn chỉ nghĩ ý chuyện, chưa viết lời.

Một ý chuyện gồm:
- "the_gioi": chỗ xảy ra chuyện khó chịu mà sản phẩm giải quyết (kẽ răng, sợi vải, ống nước, chân tóc...) là nơi nào quen thuộc với người Việt.
- "phan_dien": thủ phạm THẬT của chuyện khó chịu là ai trong thế giới đó, muốn điều gì rất đời thường, và nó nghĩ mình hoàn toàn có lý.
- "qua_da": ba bước nó làm, bước sau quá đà hơn bước trước, bước cuối gây ra đúng chuyện khó chịu.
- "hieu_lam": người ta hay làm sai cách nào, và phản diện hiểu lầm việc đó thành gì.
- "san_pham": sản phẩm làm nghề gì trong thế giới đó, và làm gì đúng với công dụng shop ghi. Nghề là một trong: cảnh sát, siêu nhân, võ sĩ, người dọn dẹp, thợ sửa, đầu bếp, bảo vệ.
- "lat_cuoi": tưởng xong mà chưa. Chi tiết bất ngờ, cụ thể, có thật trong đời người xem, và dính với phép ví.
- "cau_mo": câu mở đầu tỉnh bơ mà vô lý, dưới 14 chữ, nghe xong phải muốn biết tiếp.

YÊU CẦU
- Nghĩ SÁU ý, sáu thế giới khác hẳn nhau. Ba ý đầu tiên hiện ra thường là ý ai cũng nghĩ: bỏ, đừng ghi. Tránh lối mòn: quân đội đánh giặc, thành trì bị tấn công, vị khách không mời, kẻ trộm.
- Phép ví phải khớp cả với cơ chế thật: vì sao thủ phạm tới, vì sao nó ở lại, vì sao sản phẩm giúp được. Khớp càng nhiều chi tiết thì càng vui.
- Nghe một lần là hiểu, vẽ ra được bằng nhân vật và đồ vật. Không cần kiến thức riêng.
- Không đùa về ngoại hình, bệnh tật, vùng miền, tôn giáo, chuyện người lớn. Không hứa quá công dụng shop ghi.
- Không dùng ý này, nơi này đã quá quen: thuê phòng, khu trọ, chủ trọ, đám cưới trong ống nước, muỗi ăn buffet.

Trả về JSON: {"y": [{"the_gioi": "", "phan_dien": "", "qua_da": ["", "", ""], "hieu_lam": "", "san_pham": "", "lat_cuoi": "", "cau_mo": ""}]}"""

CHAM_Y = """Bạn là người xem TikTok khó tính, lướt rất nhanh, đã xem hàng nghìn video bán hàng. Dưới đây là các ý chuyện đánh số. Chấm từng ý từ 1 đến 10 cho mỗi mục, chấm chặt, 7 đã là hay:
- "la": nghe câu mở có khựng lại không, có đoán trước được chuyện không (đoán được thì điểm thấp).
- "khop": phép ví khớp với chuyện thật tới đâu, hay gượng ép.
- "cuoi": có chỗ nào buồn cười thật không, nhất là phản diện và cú lật cuối.
- "de_hieu": nghe một lần có hiểu ngay không.
Trả về JSON: {"cham": [{"so": 1, "la": 0, "khop": 0, "cuoi": 0, "de_hieu": 0, "gop_y": "một câu: sửa gì thì vui hơn"}]}"""

CHAM_LOI = """Bạn là biên tập hài khó tính. Dưới đây là hai bản lời đọc cho video hoạt hình 40 giây. Chọn bản khiến người ta xem hết và muốn gửi cho bạn, rồi chỉ ra những câu yếu nhất của bản đó. Câu yếu là câu: nói lại ý câu trước; chung chung không có hình ảnh; khẩu hiệu quảng cáo; ra khỏi phép ví; nghe như dịch, không ai nói miệng vậy; không ăn nhập với câu trước; hoặc cú lật cuối đoán được, không liên quan. Đừng chê điều đúng với thông tin shop.
Trả về JSON: {"chon": 1, "vi_sao": "một câu", "yeu": [{"cau": "chép đúng câu yếu", "loi": "yếu chỗ nào", "goi_y": "câu thay, cùng ý chuyện, cụ thể và buồn cười hơn, 4 đến 13 chữ"}]}, tối đa 5 câu yếu, xếp câu cần sửa nhất lên đầu."""

SAO = ("siêu phẩm", "đỉnh cao", "thần thánh", "cam kết", "số một", "tốt nhất", "vị khách không mời", "nói lời tạm biệt", "tạm biệt mùi", "tự tin toả sáng", "giải pháp hoàn hảo", "đánh bay", "xoá sổ", "dứt điểm")


SOAT_THEM = """
Đây là truyện hài nhân hoá: phép ví, phản diện, câu đùa là cố ý, giữ NGUYÊN, đừng sửa cho nghiêm túc. Phần "ket" được nhắc giỏ hàng. Chỉ soát điều nói thật về sản phẩm, kiến thức sai hoặc có hại, và lời hứa quá mức."""


def nghi_y(t: dict, tin: str, hoi) -> list:
    """Hai ý chuyện hay nhất, chữ để đưa cho người viết. Nghĩ sáu ý, một lượt khác chấm chặt rồi mới chọn."""
    dung = [str(q)[:200] for q in t.get("da_dung") or []][-8:]
    r = hoi(Y_TUONG, tin + ("\nCác chuyện đã làm rồi, phải khác hẳn:\n" + "\n".join("- " + q for q in dung) if dung else "") + "\nNghĩ sáu ý chuyện.", 1.0, 150)
    y = [q for q in D._list(r.get("y")) if isinstance(q, dict) and q.get("the_gioi") and q.get("phan_dien")][:8]
    if not y:
        raise ValueError("không có ý chuyện nào")
    diem, gop = {}, {}
    try:
        for q in D._list(hoi(CHAM_Y, tin + "\n" + "\n".join(f"Ý {i + 1}: {json.dumps(q, ensure_ascii=False)}" for i, q in enumerate(y)), .2, 60).get("cham")):
            try:
                i = int(q["so"]) - 1
                diem[i] = float(q["la"]) * 1.2 + float(q["khop"]) + float(q["cuoi"]) * 1.5 + float(q["de_hieu"])
                gop[i] = str(q.get("gop_y") or "")[:200]
            except (TypeError, KeyError, ValueError):
                continue
    except Exception as e:   # không chấm được thì lấy theo thứ tự AI đưa
        print("Không chấm được ý chuyện:", type(e).__name__, str(e)[:120], flush=True)
    xep = sorted(range(len(y)), key=lambda i: -diem.get(i, 0))[:2]
    print("Ý chuyện:", "; ".join(f"{str(q.get('the_gioi'))[:60]} ({diem.get(i, 0):.0f})" for i, q in enumerate(y)), flush=True)
    return [{"tom": " / ".join(T._t(y[i].get(k)) for k in ("the_gioi", "phan_dien", "lat_cuoi"))[:200], "chu": json.dumps(y[i], ensure_ascii=False) + (f"\nGóp ý để vui hơn: {gop[i]}" if gop.get(i) else "")} for i in xep]


def nhat(dong: list, hien) -> list:
    """Những câu máy tự thấy yếu: quá dài, sáo rỗng, hoặc lặp gần y câu khác."""
    loi, bo = [], []
    for x in dong:
        c = hien(x["cau"])
        tu = set(D.bot_dau(c).split())
        if len(c.split()) > 15:
            loi.append({"cau": c, "loi": "quá dài, cần dưới 14 chữ"})
        elif s := [q for q in SAO if q in c.lower()]:
            loi.append({"cau": c, "loi": f"sáo rỗng hoặc hứa quá: {s[0]}"})
        elif any(len(tu & q) / max(1, min(len(tu), len(q))) > .75 for q in bo if len(q) > 3 and len(tu) > 3):
            loi.append({"cau": c, "loi": "lặp lại câu trước"})
        bo.append(tu)
    return loi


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
"nen": bối cảnh: {_ds(V.NEN, 1)}. Chuyện ngoài đời ở phòng hoặc phố. Thế giới nhỏ thì chọn MỘT bối cảnh hợp phép ví (hem, hang, rung, lau_dai, nha_may, hanh_tinh, pho, dem, vuon) và giữ nguyên nó, cùng "mau", cùng "bien".
"mau": đổi màu cho hem, hang, rung, lau_dai, nha_may, hanh_tinh, và nền khoe, thanh_phan: {", ".join(T.MAU)}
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
- Tắt tiếng đi vẫn phải thấy đúng động tác trong câu: nói nằm thì người nằm (nam_ngu), nói đau cổ thì cổ đỏ lên, nói lăn thì lăn. Không thay bằng người đứng cạnh bảng chữ.
- Người chính sống ở nơi thật (phòng, phố), KHÔNG đứng trong thế giới nhỏ. Trong thế giới nhỏ chỉ có đồ vật, phản diện. Xen kẽ hai nơi: không quá 3 cảnh liền ở cùng một bối cảnh.
- "xe" chỉ dùng ở hem, pho, dem. Trong hang, rừng, nhà thì không có xe.
- "bang_tin" nhiều nhất một lần cả phim, chỉ cho câu hướng dẫn dùng hoặc thông tin có số.
- Người luôn có "dang" hợp câu nói, không để buông tay.
- Diễn đúng điều câu đang nói, đúng kẻ nào làm gì. Mỗi cảnh một việc xảy ra.
- Ngoài vai "chinh", cho thêm ít nhất hai người khác nhau về tuổi và giới (bạn, hàng xóm, đồng nghiệp, mẹ, em bé, ông bà), mỗi người một hai cảnh, đúng lúc lời kể nhắc tới hoặc hợp chỗ đó.
- Nơi đời thường đổi theo câu nói: nói đi làm thì văn phòng, nói tắm thì phòng tắm, nói đi chơi thì ra ngoài. Cả phim có ít nhất 3 nơi đời thường khác nhau.
- "dang" theo đúng chữ trong câu, dáng nào cũng chỉ dùng một hai lần cả phim. Ôm đầu, ôm má, hoan hô nhiều nhất một lần mỗi thứ.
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


def vai_chinh(vai: dict) -> str:
    """Mã của người gặp chuyện."""
    return "chinh" if vai.get("chinh", {}).get("loai") == "nguoi" else next(k for k, v in vai.items() if v["loai"] == "nguoi")


def hoan_thien(kich: dict, doan: list, words: list, t: dict) -> dict:
    """Vá những chỗ AI chọn thiếu để phim luôn liền mạch: sản phẩm hiện đúng phần, bối cảnh không trống, thứ được gọi tên thì có mặt."""
    from ban_hang_vi import nhac_toi

    vai, canh = kich["vai"], kich["canh"]
    if not any(v["loai"] == "nguoi" for v in vai.values()):
        vai["chinh" if "chinh" not in vai else "nguoi1"] = {"loai": "nguoi", "kieu": t.get("nguoi") if t.get("nguoi") in B.NGUOI else "nu"}
    chinh = vai_chinh(vai)
    trum = _phan_dien(vai, canh)
    loi_het = D.bot_dau(" ".join(w["text"] for w in words) + " " + t.get("ten", "") + " " + (t.get("thong_tin") or ""))
    bo, giu = kich.get("bo") or {}, set(kich.get("giu_dang") or [])
    truoc, nho, sp_dau = {"nen": bo.get("nha", "phong_khach")}, {}, True
    khoe, co_bang = 0, False
    nha = next((c["nen"] for c, d in zip(canh, doan) if d["phan"] in ("mo", "lat") and c.get("nen") in BC.DOI_THUONG), bo.get("nha", "phong_khach"))
    the_gioi = {"hang", "rung"} | {c["nen"] for c, d in zip(canh, doan) if c.get("bien") and c.get("nen") and c["nen"] not in BC.DOI_THUONG and d["phan"] != "mo"}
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
            c["nen"], c["bien"], c["mau"] = bo.get("ket", "cho") if i not in giu or not c.get("nen") else c["nen"], "", ""
            c.setdefault("luc", "giỏ hàng")
        if c["man"] in ("cam_dung", "lam_sai", "lam_dung") and not any(vai.get(v["vai"], {}).get("loai") == "nguoi" for v in c["ai"][:1]):
            c["ai"] = [{"vai": chinh}] + [v for v in c["ai"] if v["vai"] != chinh]
        if len(c["ai"]) < T.MAN[c["man"]][0]:
            if c["man"] in ("chan_duong", "so_sanh", "doi_thoai"):
                c["man"] = "dien"
            c["ai"] = c["ai"] or [{"vai": trum if d["phan"] in ("nguyen_nhan", "san_pham") else chinh}]
        loai = [vai.get(v["vai"], {}).get("loai") for v in c["ai"]]
        if c["man"] in ("cuu", "dep_loan", "duoi_chay") and loai[:1] == ["nguoi"] and vai.get(trum, {}).get("loai") != "nguoi":   # kẻ bị dẹp là phản diện, không phải người mua
            c["ai"] = [{"vai": trum, "mood": "gian"}] + [v for v, q in zip(c["ai"], loai) if q != "nguoi" and v["vai"] != trum]
        if c["man"] == "bang_tin" and (co_bang or d["phan"] in ("mo", "lat", "nguyen_nhan")):
            c["man"], c["ai"] = "dien", [{"vai": chinh, "mood": "dau" if d["phan"] == "nguyen_nhan" else "vui"}] + [{"vai": trum, "mood": "cuoi"}] * (d["phan"] == "nguyen_nhan" and trum != chinh)
        co_bang |= c["man"] == "bang_tin"
        if c["man"] in ("dien", "giat_minh", "bang_tin", "lam_sai", "cam_dung") and re.search(r"\b(nằm|trở mình|trằn trọc)\b", cau.lower()) and i and d["phan"] != "ket":
            goi_ = next((k for k, v in vai.items() if v["loai"] == "goi"), None)
            tot = d["phan"] == "san_pham"
            c["man"], c["ai"] = "nam_ngu", [{"vai": chinh, "mood": "cuoi" if tot else "dau"}] + ([{"vai": T.SP}] if tot and re.search(r"\b(gối|nệm|đệm)\b", t.get("ten", "").lower()) else [{"vai": goi_}] if goi_ and not tot else [])
            c.pop("cho", None)
        if c["man"] == "nam_ngu":
            c["nen"], c["bien"] = "phong_ngu", ""
        if c["man"] == "dien" and not c["ai"]:
            c["ai"] = [{"vai": chinh}]
        if c["man"] == "soi_vao" and (i + 1 == len(canh) or d["phan"] in ("san_pham", "ket")):
            c["man"] = "giat_minh"
        # người chính ở nơi thật, thế giới nhỏ là của đồ vật
        doi_nha = c["man"] in ("dien", "giat_minh", "lam_sai", "lam_dung", "cam_dung", "bang_tin", "doi_thoai", "thanh_thoi") and any(v["vai"] == chinh for v in c["ai"]) and (c.get("nen") or truoc["nen"]) in the_gioi
        if doi_nha:
            c["nen"], c["bien"], c["mau"] = nha, "", ""
        if (c.get("nen") or truoc["nen"]) not in ("hem", "pho", "dem", "cho"):   # trong hang, trong nhà không có xe máy, cũng không có đoàn người lái xe
            c.pop("xe", None)
            dan = {"keo_toi": 0, "chan_duong": 1, "phinh_to": 1, "dep_loan": 1, "cuu": 1, "am_muu": 1, "cang_lam_cang_te": 1}.get(c["man"])
            if dan is not None and len(c["ai"]) > dan and vai.get(c["ai"][dan]["vai"], {}).get("loai") == "nguoi":
                c["ai"].pop(dan)
                if len(c["ai"]) < T.MAN[c["man"]][0]:
                    c["man"], c["ai"] = "am_muu" if vai.get(trum, {}).get("loai") != "nguoi" else "dien", [{"vai": trum, "mood": "cuoi"}]
        # bối cảnh: thiếu thì ở lại chỗ cũ; quay lại thế giới nhỏ thì giữ đúng màu và bảng tên
        if not c.get("nen"):
            c["nen"] = truoc["nen"]
        if bo and i not in giu and c["man"] in DOI_CHO and c["nen"] in BC.DOI_THUONG | {"pho", "dem", "cho"} and not c.get("bien") and any(vai.get(v["vai"], {}).get("loai") == "nguoi" for v in c["ai"]):
            if noi := next((n for mau, n in NOI if mau.search(cau.lower())), ""):   # lời gọi tên nơi nào thì ở đúng nơi đó
                c["nen"] = noi
            elif i > 1 and c["nen"] in BC.CHUNG and all(canh[i - k]["nen"] == c["nen"] for k in (1, 2)):   # ở mãi một chỗ thì chán: đổi nơi sau hai cảnh
                ds = [n for n in BC.CHUNG if n != c["nen"]]
                c["nen"] = ds[(bo["so"] + i) % len(ds)]
        if c["nen"] not in BC.DOI_THUONG and c["man"] not in T.FULL:
            cu = nho.setdefault(c["nen"], {})
            for k in ("mau", "bien"):
                if c.get(k) and k not in cu:
                    cu[k] = c[k]
                c[k] = cu.get(k, c.get(k) or "")
        elif c["man"] not in T.FULL:
            c["bien"] = c["mau"] = ""
        if c["man"] not in (*T.FULL, "so_sanh", "gio_hang", "nam_ngu") and not doi_nha:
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


DOI_CHO = {"dien", "giat_minh", "lam_sai", "lam_dung", "cam_dung", "bang_tin", "doi_thoai", "thanh_thoi"}   # màn đời thường, đổi nơi được
NOI = [(re.compile(rf"\b(?:{a})\b"), n) for a, n in (
    ("bãi biển|đi biển|ra biển|tắm biển|du lịch", "bien"), ("công viên|chạy bộ|dắt chó", "cong_vien"), ("siêu thị", "sieu_thi"), ("quán cà phê|đi cà phê|quán nước|hẹn hò", "ca_phe"), ("phòng tập|phòng gym|tập gym|đi gym", "gym"),
    ("lớp học|đi học|tới lớp|cô giáo|thầy giáo", "lop_hoc"), ("văn phòng|công ty|đi họp|cuộc họp|phòng họp|sếp|tăng ca|đồng nghiệp|công sở", "van_phong"), ("nhà bếp|vào bếp|nấu ăn|nấu cơm|rửa bát|rửa chén|chảo", "bep"),
    ("phòng tắm|nhà tắm|đi tắm|gội đầu|đánh răng|rửa mặt|soi gương", "phong_tam"), ("phòng ngủ|trên giường|đi ngủ|nửa đêm|ba giờ sáng", "phong_ngu"), ("phòng khách|sofa|xem phim|ti vi|tivi", "phong_khach"),
    ("sáng ra|thức dậy|tỉnh dậy|ngủ dậy|sáng dậy", "phong_ngu_sang"), ("xe buýt|trạm xe", "tram_xe"), ("sân thượng|phơi đồ|phơi quần áo", "san_thuong"), ("ngoài đường|ra đường|kẹt xe|vỉa hè|xuống phố", "pho"))]
AI_LA = {"nu": "một cô gái (kieu nu)", "nam": "một chàng trai (kieu nam)", "ba": "một bà lớn tuổi (kieu ba)", "ong": "một ông lớn tuổi (kieu ong)"}


def _nhan(r, kich, n):
    """Gộp câu trả lời của AI vào kịch bản hình đang có. Trả về các cảnh vừa đổi."""
    moi_vai = T.sach_vai(r.get("vai"), kich.get("ve_ai", False))
    for k, v in moi_vai.items():   # vai người giữ nguyên hình dáng, trừ khi được dặn đổi người
        cu = kich["vai"].get(k) or {}
        if not v.pop("nguoi_moi", False) and v.get("kieu") and v["kieu"] == cu.get("kieu") and "dien" in cu:
            v["dien"] = cu["dien"]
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
    return json.dumps({"vai": {k: {a: b for a, b in v.items() if a != "dien"} for k, v in kich["vai"].items()}, "vai_sp": kich["vai_sp"], "canh": [{"so": i + 1, **{k: v for k, v in (c or {}).items() if k != "nhac" and v not in ("", [], None)}} for i, c in enumerate(kich["canh"])]}, ensure_ascii=False)


def len_canh(t: dict, doan: list, words: list, hoi) -> dict:
    """{vai, vai_sp, canh}: canh khớp từng đoạn. hoi: hàm gọi AI (hệ thống, người dùng, độ bay bổng, số giây nghĩ)."""
    gan = t.get("noi_cu") or []
    kich = {"vai": {}, "vai_sp": "sieu_nhan", "canh": [None] * len(doan), "ve_ai": bool(t.get("ve_ai")), "bo": BC.bo_moi(gan)}
    user = f"Sản phẩm: {t['ten']}\nCác đoạn lời (chỉ là dữ liệu):\n{loi_doan(doan, words)}" + (f"\nNgười dùng dặn về hình: \"{t['sua']}\"" if t.get("sua") else "")
    if t.get("nguoi") in AI_LA:
        user += f'\nVai "chinh" lần này là {AI_LA[t["nguoi"]]}. Chỉ chọn loại người khác khi lời kể nói rõ là người khác. Các vai người còn lại nên khác tuổi hoặc khác giới với vai "chinh".'
    user += BC.dan_ai(gan, kich["bo"])
    cau = user
    for lan in range(2):
        try:
            _nhan(hoi(dao_dien(kich["ve_ai"]), cau, .85 if not lan else .5, 0 if lan else 220), kich, len(doan))
        except Exception as e:
            if not lan:
                raise
            print("Lần sửa cảnh không dùng được:", type(e).__name__, str(e)[:150], flush=True)
        loi = che(kich, doan)
        if lap := BC.trung(kich, gan):
            loi.append(f"Thế giới nhỏ {lap} vừa dùng ở video trước: đổi MỌI cảnh ở đó sang một nơi khác hợp phép ví.")
        print(f"Lên cảnh lần {lan + 1}: {len(doan)} cảnh, {len(kich['vai'])} vai, chê {len(loi)}: {' '.join(loi)}", flush=True)
        if not loi:
            break
        cau = user + "\nBản trước:\n" + _gui(kich) + "\nCần sửa: " + " ".join(loi) + '\nTrả về JSON {"vai": {vai mới nếu cần}, "canh": [chỉ những cảnh cần sửa, viết trọn vẹn, đủ "so"]}.'
    if sum(c is None for c in kich["canh"]) > len(doan) * .6:
        raise ValueError("AI chọn cảnh bị thiếu, bạn bấm làm lại nhé")
    kich["canh"] = [c or T.sach_canh({}, kich["vai"]) for c in kich["canh"]]
    kich.pop("ve_ai")
    BC.ap(kich, gan, [_cau(d, words) for d in doan], [k for k in T.MAU if k != "da"])
    return hoan_thien(kich, doan, words, t)


def sua_canh(t: dict, kich: dict, doan: list, words: list, hoi) -> dict:
    """Đổi hình theo lời người dùng, chỉ những cảnh liên quan."""
    kich = json.loads(json.dumps(kich))
    r = hoi(dao_dien(False), f"Sản phẩm: {t['ten']}\nCác đoạn lời:\n{loi_doan(doan, words)}\nKịch bản hình hiện tại:\n{_gui(kich)}\nNgười dùng xem video xong và muốn sửa: \"{t['sua']}\"\n(Giây họ nói tính theo mốc trong ngoặc vuông.) "
            'Trả về JSON {"vai": {chỉ vai cần đổi hoặc thêm; họ muốn đổi một vai người sang người khác thì ghi cả vai đó kèm "nguoi_moi": true}, "vai_sp": "nếu cần đổi", "noi_moi": true nếu họ muốn đổi màu, đổi cách bày bối cảnh của cả video, "canh": [chỉ những cảnh phải đổi, mỗi cảnh viết lại trọn vẹn kèm "so"], "khong_lam_duoc": "nếu yêu cầu nằm ngoài khả năng thì nói ngắn gọn tiếng Việt, không thì để trống"}.', .4, 0)
    cu = json.dumps([kich["vai"], kich["vai_sp"]], ensure_ascii=False)
    doi = _nhan(r, kich, len(doan))
    print(f"Đổi hình các cảnh {[i + 1 for i in doi]}. {str(r.get('khong_lam_duoc') or '')[:200]}", flush=True)
    if r.get("noi_moi") is True and kich.get("bo"):   # họ muốn cả video ở chỗ khác, màu khác
        kich["bo"] = BC.bo_moi([{"so": kich["bo"]["so"], "doi_thuong": [kich["bo"]["nha"]], "ket": kich["bo"]["ket"]}])
        cu = ""
    kich["giu_dang"] = sorted({*(kich.get("giu_dang") or []), *doi})
    if not doi and json.dumps([kich["vai"], kich["vai_sp"]], ensure_ascii=False) == cu:
        raise ValueError(str(r.get("khong_lam_duoc") or "").strip()[:200] or "AI chưa hiểu cần đổi cảnh nào, bạn ghi rõ giây thứ mấy và muốn đổi thành gì nhé")
    return hoan_thien(kich, doan, words, t)
