"""Phần AI của kiểu "Truyện hài" trong mục Bán hàng: viết một câu chuyện có vai, có phản diện, có cú lật cuối; rồi làm đạo diễn, chọn vai và màn diễn cho từng đoạn lời.

ban_hang_viet.py gọi vào đây khi t["kieu"] == "truyen". Các màn diễn và cách dựng nằm trong ban_hang_truyen.py."""
import json
import re

import ban_hang_boi_canh as BC
import ban_hang_dung as D
import ban_hang_hinh as B
import ban_hang_truyen as T
import ban_hang_xe_sac as XS
import ban_hang_truyen_ve as V

KIEU = "truyen"
IT, NHIEU = 110, 168
# độ dài video: số chữ ít nhất, nhiều nhất, khoảng cần viết. Khoảng 3,45 chữ mỗi giây.
DAI = {"25": (82, 110, "88 đến 102"), "40": (IT, NHIEU, "125 đến 155"), "60": (185, 230, "195 đến 215")}

VIET = """Bạn viết lời đọc cho một video bán hàng dọc 40 giây kiểu PHIM HOẠT HÌNH HÀI trên TikTok. Người nghe lướt điện thoại, nghe MỘT lần, có khi không nhìn hình. Nghe xong họ phải kể lại được: ai, gặp chuyện gì, tại sao, sản phẩm giúp gì. Hai việc phải đạt cùng lúc: nghe là HIỂU, và phải BẬT CƯỜI ít nhất hai lần. Vui mà khó hiểu thì vẫn hỏng.

GIỌNG KỂ: chuyện đời thường, nói thẳng, tỉnh bơ, như kể cho bạn nghe lúc uống cà phê. Buồn cười vì ĐÚNG QUÁ và vì phản ứng của người thật, không phải vì ví von. Câu ngắn, có nhịp: việc này, mà kết quả ngược lại. Được bỏ chủ ngữ khi ai cũng hiểu là người kể. Mẫu nhịp để bắt chước (không chép): "Rửa chén xong, nước trong bồn đứng im re. Tưởng ống hư, kêu thợ tới, thợ cười: ống có sao đâu, tại dầu mỡ."

MỘT NGƯỜI, MỘT CHUYỆN. Cả bài kể đúng một chuyện xảy ra với một người chính, ở một chỗ, trong một lúc. Người chính là người kể ("mình" hoặc bỏ chủ ngữ), hoặc một người có cách gọi rõ ngay câu đầu ("chị Lan"); đã chọn cách nào thì giữ tới cuối. Thủ phạm là ĐÚNG THỨ có thật gây ra chuyện (dầu mỡ, mồ hôi, cái gối cũ), gọi đúng tên thật.

CHỖ CƯỜI. Cả bài chỉ có MỘT trò cười, gài sớm, trả cuối, không nhồi nhiều trò:
- GÀI ở "mo" hoặc "lat": một câu nói, một lời đổ lỗi hay một thói quen của người chính, nghe qua thấy bình thường.
- ĐẨY LÊN ở "cach": người chính tiếc tiền, sĩ diện hay lười nên chữa kiểu tự làm khổ mình, rồi kể đúng cái cảnh ngớ ngẩn mà nó gây ra (cả nhà phải nhón chân, phải đứng một chân, phải nín thở). Cảnh phải cụ thể, vẽ ra được.
- TRẢ ở "ket": sản phẩm làm xong việc rồi mà cái tật của NGƯỜI vẫn còn đó. Câu nói đã gài quay lại, lần này đổi người nói hoặc đổi nghĩa. Hay nhất là hai câu hỏi đáp ngắn, người trả lời tỉnh bơ.
- Chữ gây cười nằm ở CUỐI câu. Nói xong thì dừng, không giải thích, không thêm "haha", không báo trước là buồn cười.
- Người chính tự cười mình. Trò cười đến từ tật rất người: lười, sĩ diện, tiếc của, hay quên, hay đổ thừa. Bỏ trò cười ra khỏi bài thì câu chuyện vẫn phải hiểu được.

THỨ TỰ, mỗi câu gắn một "phan":
1. "mo" (1-2 câu): người chính là ai, đang làm gì thì gặp chuyện khó chịu gì. Vào thẳng chuyện, đúng lúc tệ nhất. KHÔNG nhắc sản phẩm.
2. "lat" (1 câu): đổ lỗi nhầm cho thứ khác, hoặc một người thân nói một câu làm lộ ra chuyện buồn cười.
3. "nguyen_nhan" (3-4 câu): thì ra tại cái gì (gọi đúng tên), và vì sao ra chuyện đó, kể theo thứ tự xảy ra: vì cái này nên cái kia. Phải đúng kiến thức phổ thông.
4. "cach" (1-2 câu): thử cách nhiều người hay làm, và vì sao không ăn thua. Hoặc một mẹo có ích kể cả khi không mua.
5. "san_pham" (3-4 câu, 32 đến 50 chữ): câu đầu nói TÊN sản phẩm và dùng nó thế nào. Câu kế nói rõ nó giải quyết đúng chuyện ở đầu ra sao. Các câu sau mỗi câu một điều CÓ TRONG THÔNG TIN SHOP, nói bằng lời thường.
6. "ket" (4-5 câu): chuyện đã yên, rồi TRẢ trò cười đã gài ở trên, quay lại đúng câu nói hoặc thói quen đó. Rồi rủ gửi cho một người có tật cụ thể, ai nghe cũng nghĩ ra ngay một cái tên. Câu ÁP CHÓT là một CÂU HỎI cho người xem để họ muốn bình luận: 5 đến 12 chữ, hỏi thẳng chuyện của họ trong đúng câu chuyện này, trả lời được bằng vài chữ, ai cũng có câu trả lời riêng. Đừng hỏi "bạn thấy hay không", đừng đòi "bình luận để nhận", đừng hỏi bệnh tật, tiền bạc. Câu cuối cùng, 6 đến 11 chữ, chỉ giỏ hàng ở góc dưới bên trái.

NGHE LÀ HIỂU
- Câu sau là chuyện xảy ra TIẾP THEO hoặc là HẬU QUẢ của câu trước. Đọc hai câu liền nhau mà không chen được "nên", "rồi", "nhưng", "tại vì" vào giữa thì viết lại.
- Câu nào cũng rõ AI làm GÌ. Trong bài có từ hai thứ gọi được bằng "nó" thì phải gọi tên ra, đừng để người nghe đoán.
- Không thêm nhân vật hay chỗ mới giữa chừng. Nhiều nhất: người chính, một người quen (vợ, bạn, thợ, người ngồi kế bên), thủ phạm, sản phẩm. Cả bài có hai đến bốn câu người thật NÓI, ngắn, y như ngoài đời. Đồ vật thì không nói.
- KHÔNG dựng thế giới tưởng tượng (vương quốc, đám cưới, con hẻm, cảnh sát phân luồng...) để ví von. Không gọi đồ vật bằng tên bóng gió ("ông trùm", "anh cảnh sát", "vị khách"). Cần ví thì ví bằng một câu ngắn rồi thôi.
- Chữ dùng hằng ngày, như kể cho mẹ nghe qua điện thoại. Chữ kỹ thuật thì nói luôn nó giúp gì, bằng đúng điều shop ghi, không thì bỏ.
- Không dùng chữ thô hoặc hiểu được sang nghĩa tục, nhất là động từ: nói "bỏ tiền vào heo đất", đừng nói "nhét vô lỗ heo".
- Không nói nửa chừng kiểu bí hiểm ("chuyện chưa dừng ở đó", "cái giá phải trả"). Nói thẳng chuyện gì xảy ra.

CÁCH VIẾT
- Cả bài 125 đến 155 chữ (đếm từng tiếng), 14 đến 17 câu. Mỗi câu 5 đến 13 chữ, đủ ý, đọc một hơi là xong, vẽ được thành cảnh: một người làm một việc, hoặc một đồ vật nhìn thấy được.
- Kể tỉnh bơ, có duyên, như đang tám chuyện. Dùng vừa phải: nè, luôn, ai dè, tại, vô. Không chửi thề, không chê người xem, không đùa về ngoại hình, bệnh tật, vùng miền.
- Đọc to lên phải xuôi tai: không cụt lủn, không đảo chữ, không giống câu dịch, không nhồi hai ý vào một câu.
- Câu phải bỏ: nói lại ý câu trước; khẩu hiệu ("tạm biệt mùi hôi", "tự tin toả sáng"); câu thay sản phẩm khác vào vẫn đúng. Không dùng "siêu phẩm", "đỉnh cao", "thần thánh", "cam kết", "số một", "tốt nhất".
- KHÔNG lấy chuyện thuê phòng, khu trọ, chủ trọ: đã có kênh khác làm nổi tiếng.
- Số viết bằng chữ (hai mươi gam). Chữ nước ngoài hay tên riêng khó đọc thì viết ngay sau nó cách đọc trong ngoặc nhọn, ví dụ: Vaseline {va dơ lin}. Chữ gốc luôn đứng trước ngoặc. Chữ tiếng Việt thì không cần.
- "cam_xuc" của câu: normal, shock (bất ngờ), sad (than thở), angry (thủ phạm lộng hành). Đa số là normal.

TRUNG THỰC, quan trọng hơn hay
- Về sản phẩm CHỈ nói điều có trong thông tin shop. Không bịa thành phần, con số, giá, giảm giá, quà, chứng nhận, lời khách khen. Shop đưa ít thì nói ít. Người chính là nhân vật kể chuyện, không phải khách thật: không cho họ khen hay làm chứng cho sản phẩm.
- Không hứa quá mức: "hỗ trợ", "giúp", "đỡ", chứ không "hết sạch một trăm phần trăm", "trị dứt điểm", "vĩnh viễn".
- Không doạ người xem, không giục giã giả ("chỉ hôm nay", "sắp hết hàng").

VÍ DỤ để hiểu cách kể rõ ràng (sản phẩm tưởng tượng, KHÔNG lặp lại chuyện, không chép câu nào):
Ví dụ 1, bột thông cống. mo: "Rửa chén xong, nước trong bồn đứng im re." "Đợi mười phút, nước vẫn còn y nguyên." / lat: "Tưởng ống hư, kêu thợ tới, thợ cười." / nguyen_nhan: "Thợ nói: ống có sao đâu, tại dầu mỡ." "Bữa nào chiên cá, mình cũng đổ dầu xuống bồn." "Dầu nguội lại, bám vô ống, mỗi ngày dày thêm." / cach: "Lấy cây chọc, mỡ lủng một lỗ rồi khép lại." / san_pham: "Đổ gói bột thông cống Thông Lẹ xuống bồn." "Bột sủi bọt, làm mỡ mềm ra rồi trôi theo nước." "Mỗi lần một gói, chờ ba mươi phút rồi xả." / ket: "Nước rút cái ào, vợ khen: anh giỏi dữ!" "Mừng quá, chiên cá ăn mừng, xong đổ dầu xuống bồn." "Vợ không nói gì, đưa luôn gói thứ hai." "Gửi cho người nhà hay đổ dầu vô bồn nha." "Nhà bạn đổ dầu ăn thừa ở đâu?" "Giỏ hàng ở góc dưới bên trái nè!"
Ví dụ 2, kem chống muỗi. mo: "Ngồi cà phê năm người, muỗi cắn có một mình mình." / lat: "Nhỏ bạn hỏi: bộ máu bạn ngọt lắm hả?" / nguyen_nhan: "Không, tại mới đá banh xong, mồ hôi đầy người." "Muỗi tìm người theo mùi mồ hôi." "Chưa uống hết ly nước, hai chân đã nổi đầy nốt đỏ." / cach: "Đập được một con, ba con khác bay tới." "Mình vừa uống cà phê vừa vỗ đùi, cả quán tưởng đang hát." / san_pham: "Thoa kem chống muỗi Vắng Muỗi lên tay chân." "Kem có mùi sả, muỗi bay tới là né ra." "Tuýp sáu mươi gam, bốn tiếng thoa lại một lần." / ket: "Giờ mình ngồi yên uống hết ly cà phê." "Quay qua thấy nhỏ bạn đang gãi sột sột." "Mình hỏi: bộ máu bạn ngọt lắm hả?" "Gửi cho đứa bạn đi đâu cũng bị muỗi cắn." "Nhóm bạn ai hay bị muỗi cắn nhất?" "Giỏ hàng ở góc dưới bên trái nha!"

Trả về JSON: {"vi_von": "một câu: người chính là ai, gặp chuyện gì, thủ phạm là gì, sản phẩm giúp thế nào, trò cười gài ở đâu và trả ở cuối thế nào", "tieu_de": "tiêu đề đăng bài dưới 80 ký tự, gợi tò mò, không giật tít sai", "suc_khoe": true nếu là thực phẩm chức năng, thuốc, mỹ phẩm hay đồ chăm sóc cơ thể, "dong": [{"phan": "mo", "cau": "...", "cam_xuc": "normal"}]}"""

Y_TUONG = """Bạn là người nghĩ ý tưởng cho phim hoạt hình hài 40 giây trên TikTok, mỗi phim lồng một sản phẩm. Người xem ở lại vì thấy đúng chuyện của mình và buồn cười. Bạn chỉ nghĩ ý chuyện, chưa viết lời.

Một ý chuyện gồm:
- "the_gioi": người chính là ai (tên gọi, nghề hoặc tuổi), đang ở đâu, làm gì thì gặp chuyện khó chịu mà sản phẩm giải quyết được. Một người, một chỗ, một lúc.
- "phan_dien": thứ CÓ THẬT gây ra chuyện đó (gọi đúng tên thật), và lúc đầu người ta đổ lỗi nhầm cho cái gì.
- "qua_da": ba việc xảy ra nối nhau, việc trước gây ra việc sau, việc cuối là lúc tệ nhất.
- "hieu_lam": người chính vì tiếc, lười hay sĩ diện mà chữa kiểu gì, và cái cảnh ngớ ngẩn nó gây ra.
- "san_pham": người chính dùng sản phẩm thế nào, nó giúp đúng chuyện ở đầu ra sao, đúng với công dụng shop ghi.
- "gai": một câu nói, lời đổ lỗi hay cái tật của người chính, kể ra ở đầu chuyện, nghe qua thấy bình thường.
- "lat_cuoi": xong chuyện rồi, cái đã gài quay lại và đổi nghĩa hoặc đổi người nói, làm người nghe bật cười. Viết ra đúng câu đó.
- "cau_mo": câu mở đầu dưới 14 chữ, nói ngay chuyện khó chịu, kiểu: làm việc này mà kết quả ngược lại.

YÊU CẦU
- Nghĩ SÁU ý, sáu tình huống khác hẳn nhau: khác người (tuổi, nghề, nam nữ), khác chỗ, khác lúc.
- Kể bằng ba câu cho một người chưa biết gì là họ hiểu liền. Phải dừng lại giải thích thì bỏ.
- Chuyện thật ngoài đời, KHÔNG phải thế giới tưởng tượng: không vương quốc, đám cưới, con hẻm, cảnh sát, quân đội để ví von.
- Vẽ ra được: người, đồ vật, nơi chốn quen thuộc. Chuyện buồn cười vì đúng quá, ai cũng từng gặp hoặc biết người như vậy.
- Không đùa về ngoại hình, bệnh tật, vùng miền, tôn giáo, chuyện người lớn. Không hứa quá công dụng shop ghi.
- Không dùng: thuê phòng, khu trọ, chủ trọ.

Trả về JSON: {"y": [{"the_gioi": "", "phan_dien": "", "qua_da": ["", "", ""], "hieu_lam": "", "san_pham": "", "gai": "", "lat_cuoi": "", "cau_mo": ""}]}"""

CHAM_Y = """Bạn là người xem TikTok bình thường, lướt nhanh, chỉ nghe một lần. Dưới đây là các ý chuyện đánh số. Chấm từng ý từ 1 đến 10 cho mỗi mục, chấm chặt, 7 đã là hay:
- "de_hieu": kể một lần là hiểu ngay ai, gặp chuyện gì, tại sao. Có thế giới tưởng tượng, nhiều nhân vật, hay phải suy ra thì dưới 5.
- "khop": chuyện có thật ngoài đời, việc trước gây ra việc sau, sản phẩm giúp đúng chuyện đó.
- "la": có muốn nghe tiếp sau câu mở không.
- "cuoi": có bật cười thật không. Chỉ thấy "cũng vui vui" thì tối đa 5. Chi tiết cuối đoán trước được, hoặc không dính tới điều đã gài ở đầu, thì tối đa 4.
Trả về JSON: {"cham": [{"so": 1, "la": 0, "khop": 0, "cuoi": 0, "de_hieu": 0, "gop_y": "một câu: sửa gì thì rõ và vui hơn"}]}"""

CHAM_LOI = """Bạn là biên tập khó tính. Dưới đây là hai bản lời đọc cho video hoạt hình 40 giây. Chọn bản mà nghe một lần là hiểu trọn câu chuyện VÀ bật cười nhiều hơn. Bản khó hiểu thì loại; hai bản đều hiểu được thì lấy bản buồn cười hơn. Rồi chỉ ra những câu yếu nhất của bản đó. Câu yếu là câu: không rõ ai làm gì; không nối với câu trước; ví von bóng gió; nghe trúc trắc, như dịch, không ai nói miệng vậy; nói lại ý câu trước; khẩu hiệu quảng cáo; cảnh hay câu thoại đáng lẽ buồn cười mà kể nhạt; hoặc câu cuối chuyện không trả lại điều đã gài ở đầu. Đừng chê điều đúng với thông tin shop.
Trả về JSON: {"chon": 1, "vi_sao": "một câu", "yeu": [{"cau": "chép đúng câu yếu", "loi": "yếu chỗ nào", "goi_y": "câu thay, cùng ý chuyện, rõ và tự nhiên hơn, 5 đến 13 chữ"}]}, tối đa 5 câu yếu, xếp câu cần sửa nhất lên đầu."""

NGHE = """Bạn đang NGHE một video ngắn qua loa, KHÔNG nhìn thấy hình, chưa biết gì về sản phẩm, chỉ nghe một lần. Dưới đây là các câu theo đúng thứ tự. Trả lời đúng theo những gì nghe được, không suy đoán giùm người viết.
Rồi chỉ ra những câu làm bạn khựng lại: không rõ ai làm gì hay "nó" là cái gì; nhảy sang chuyện, người, chỗ khác mà không có lý do; ví von phải đoán; chữ lạ không hiểu giúp được gì; nghe trúc trắc, không giống người ta nói. Câu nào nghe hiểu ngay thì đừng nêu.
Trả về JSON: {"ai": "người chính là ai (người kể thì ghi người kể), không rõ thì ghi không rõ", "chuyen": "gặp chuyện gì", "vi_sao": "tại cái gì", "giup": "sản phẩm giúp gì", "diem": 1 đến 10 cho mức dễ hiểu và xuôi tai (chấm chặt: có một câu phải đoán thì không quá 7), "mo_ho": [{"cau": "chép đúng câu", "loi": "vướng chỗ nào", "goi_y": "câu thay, 5 đến 13 chữ"}], "vui": 1 đến 10 cho mức buồn cười (chấm chặt: không bật cười lần nào thì tối đa 4, một lần thì tối đa 6), "cho_cuoi": ["chép đúng những câu làm bạn cười"], "nhat": [{"cau": "chép đúng câu đáng lẽ vui mà nhạt", "loi": "vì sao nhạt", "goi_y": "câu thay buồn cười hơn mà vẫn dễ hiểu, 5 đến 13 chữ"}]}, tối đa 6 câu mo_ho, 3 câu nhat."""

SAO = ("siêu phẩm", "đỉnh cao", "thần thánh", "cam kết", "số một", "tốt nhất", "vị khách không mời", "nói lời tạm biệt", "tạm biệt mùi", "tự tin toả sáng", "giải pháp hoàn hảo", "đánh bay", "xoá sổ", "dứt điểm")


# câu chữ trong lời dặn đổi theo độ dài video
_NGAN = [("40 giây", "25 đến 30 giây"), ("(1-2 câu): người chính là ai", "(1 câu): người chính là ai"), ('"nguyen_nhan" (3-4 câu)', '"nguyen_nhan" (2 câu)'), ('"cach" (1-2 câu)', '"cach" (1 câu)'), ("(3-4 câu, 32 đến 50 chữ)", "(2-3 câu, 22 đến 34 chữ)"),
         ('"ket" (4-5 câu)', '"ket" (3 câu: cú lật, câu hỏi, giỏ hàng)'), ("Rồi rủ gửi cho một người có tật cụ thể, ai nghe cũng nghĩ ra ngay một cái tên. ", ""), ("125 đến 155 chữ (đếm từng tiếng), 14 đến 17 câu", "88 đến 102 chữ (đếm từng tiếng), 9 đến 11 câu, ngắn hơn hẳn các ví dụ bên dưới")]
_DAI = [("40 giây", "60 giây"), ("(1-2 câu): người chính là ai", "(2 câu): người chính là ai"), ('"lat" (1 câu)', '"lat" (2 câu)'), ('"nguyen_nhan" (3-4 câu)', '"nguyen_nhan" (5-6 câu)'), ('"cach" (1-2 câu)', '"cach" (3 câu)'), ("(3-4 câu, 32 đến 50 chữ)", "(4-5 câu, 45 đến 66 chữ, shop đưa ít thì ít hơn)"),
        ('"ket" (4-5 câu)', '"ket" (5-6 câu)'), ("125 đến 155 chữ (đếm từng tiếng), 14 đến 17 câu", "195 đến 215 chữ (đếm từng tiếng), 20 đến 24 câu, dài hơn các ví dụ bên dưới: thêm việc xảy ra, không kéo dài câu")]


def theo_dai(loi_dan: str, dai) -> str:
    """Lời dặn AI viết, đổi số câu số chữ theo độ dài video người dùng chọn."""
    for a, b in {"25": _NGAN, "60": _DAI}.get(str(dai), []):
        loi_dan = loi_dan.replace(a, b)
    return loi_dan


SOAT_THEM = """
Đây là truyện hài: nhân vật, câu đùa, lời thoại là cố ý, giữ NGUYÊN, đừng sửa cho nghiêm túc. Phần "ket" được nhắc giỏ hàng. Chỉ soát điều nói thật về sản phẩm, kiến thức sai hoặc có hại, và lời hứa quá mức."""


def nghi_y(t: dict, tin: str, hoi, so: int = 2) -> list:
    """Mấy ý chuyện hay nhất (so), chữ để đưa cho người viết. Nghĩ sáu ý, một lượt khác chấm chặt rồi mới chọn."""
    dung = [str(q)[:200] for q in t.get("da_dung") or []][-12:]
    r = hoi(theo_dai(Y_TUONG, t.get("dai")).replace("Nghĩ SÁU ý, sáu tình huống", "Nghĩ TÁM ý, tám tình huống" if so > 3 else "Nghĩ SÁU ý, sáu tình huống"), tin + ("\nCác chuyện đã làm rồi, phải khác hẳn:\n" + "\n".join("- " + q for q in dung) if dung else "") + f"\nNghĩ {'tám' if so > 3 else 'sáu'} ý chuyện.", 1.0, 150)
    y = [q for q in D._list(r.get("y")) if isinstance(q, dict) and q.get("the_gioi") and q.get("phan_dien")][:8]
    if not y:
        raise ValueError("không có ý chuyện nào")
    diem, gop = {}, {}
    try:
        for q in D._list(hoi(CHAM_Y, tin + "\n" + "\n".join(f"Ý {i + 1}: {json.dumps(q, ensure_ascii=False)}" for i, q in enumerate(y)), .2, 60).get("cham")):
            try:
                i = int(q["so"]) - 1
                diem[i] = float(q["la"]) + float(q["khop"]) * 1.3 + float(q["cuoi"]) * 1.8 + float(q["de_hieu"]) * 2 - 12 * (float(q["de_hieu"]) < 6)   # nghe không hiểu thì hay mấy cũng bỏ
                gop[i] = str(q.get("gop_y") or "")[:200]
            except (TypeError, KeyError, ValueError):
                continue
    except Exception as e:   # không chấm được thì lấy theo thứ tự AI đưa
        print("Không chấm được ý chuyện:", type(e).__name__, str(e)[:120], flush=True)
    xep = sorted(range(len(y)), key=lambda i: -diem.get(i, 0))[:so]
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
        elif D.tho(c, True):
            loi.append({"cau": c, "loi": "nghe thô hoặc hiểu được sang nghĩa tục, đổi động từ và cách gọi"})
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
  "loai" phải là đúng thứ mà "ten" gọi: chăn là chan, ví là vi_tien, gối là goi. Không có vật đó thì đừng lấy vật khác rồi đặt tên cho nó.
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
"chi_tiet": với can_canh: {", ".join(T.CHI_TIET)}
"xe": true để cả đàn đi xe máy (keo_toi, chan_duong, phinh_to, dep_loan)
"chu": với so_sanh, bang_tin
"bang": 0 đến 2 bảng chữ to [{{"chu": "ĐỪNG CHÀ", "mau": {" | ".join(T.MAU_BANG)}, "luc": "cụm chữ"}}], 1 đến 4 chữ, là ý chốt hoặc câu đùa, KHÔNG chép lại phụ đề, KHÔNG dùng chữ thô hoặc đọc riêng ra thành nghĩa tục (viết "BỎ HEO ĐẤT", đừng viết "NHÉT LỖ HEO"). Khoảng một nửa số cảnh có bảng. Không bịa số liệu, công dụng.

D. CÁCH CHỌN
- Tắt tiếng đi vẫn phải thấy đúng động tác trong câu: nói nằm thì người nằm (nam_ngu), nói đau cổ thì cổ đỏ lên, nói lăn thì lăn. Không thay bằng người đứng cạnh bảng chữ.
- Chuyện kể ở đời thật thì cảnh ở đời thật: phản diện, đồ vật đứng ngay trong căn phòng, con phố đó, cạnh người chính. CHỈ dùng thế giới nhỏ (có bien) khi câu nói về bên trong một thứ không nhìn thấy được: trong ống nước, lỗ chân lông, sợi vải, kẽ răng. Người chính không đứng trong thế giới nhỏ.
- Lời gọi người chính là anh, chị, chú, bà nào thì vai "chinh" đúng là người đó, và mọi câu nói về họ đều là vai "chinh", không đưa người khác vào thay.
- "xe" chỉ dùng ở hem, pho, dem. Trong hang, rừng, nhà thì không có xe.
- "soi_vao": "cho" là đúng chỗ câu nói tới. Nói trần, máy lạnh, cửa gió thì "tran"; gầm, sàn, góc nhà thì "san".
- Sản phẩm là áo, váy, mũ, túi xách, gối cổ thì cam_dung nghĩa là người chính MẶC, đội, đeo nó. Câu nói về túi, khoá, cổ, tay áo, lớp lót, nắp thì dùng can_canh.
- "bang_tin" nhiều nhất một lần cả phim, chỉ cho câu hướng dẫn dùng hoặc thông tin có số.
- Người luôn có "dang" hợp câu nói, không để buông tay.
- Diễn đúng điều câu đang nói, đúng kẻ nào làm gì. Mỗi cảnh một việc xảy ra.
- Ngoài vai "chinh", cho thêm ít nhất hai người khác nhau về tuổi và giới (bạn, hàng xóm, đồng nghiệp, mẹ, em bé, ông bà), mỗi người một hai cảnh, đúng lúc lời kể nhắc tới hoặc hợp chỗ đó.
- Nơi đời thường đổi theo câu nói: nói đi làm thì văn phòng, nói tắm thì phòng tắm, nói đi chơi thì ra ngoài. Câu không nói sang chỗ khác thì người vẫn ở nơi đang kể: đang ngồi trên xe thì các câu sau vẫn trên xe.
- "dang" theo đúng chữ trong câu, dáng nào cũng chỉ dùng một hai lần cả phim. Ôm đầu, ôm má, hoan hô nhiều nhất một lần mỗi thứ.
- Hai cảnh liền nhau khác màn diễn. Cả phim dùng ít nhất 8 màn khác nhau, màn "dien" không quá một phần ba.
- Đoạn "mo": giat_minh hoặc dien ở bối cảnh đời thường, đúng chỗ xảy ra chuyện. Đoạn "lat": cho thấy thủ phạm: am_muu, vao_nha, phinh_to, dien; chỉ dùng soi_vao khi câu nói về bên trong một thứ.
- "nguyen_nhan": keo_toi, chan_duong, am_muu, vao_nha, phinh_to. "cach": lam_sai, cang_lam_cang_te rồi lam_dung, so_sanh.
- Sản phẩm chỉ xuất hiện từ phần "san_pham". Cảnh đầu của nó là cuu; sau đó dep_loan, duoi_chay, cam_dung, khoe, thanh_phan. Mọi cảnh phần này đều phải có sản phẩm.
- Phần "ket": thanh_thoi, doi_thoai, dien (phản diện gặp chuyện buồn cười), nhan_tin cho câu rủ gửi bạn, hoi cho câu hỏi người xem ngay trước câu giỏ hàng, gio_hang cho câu nhắc giỏ hàng.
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


_GOI = {   # cách gọi người chính trong lời, loại người
    "nam": r"(?<!các )(?<!mấy )anh(?! (?:em|cảnh sát|hàng xóm|bảo vệ|chị))|chàng|chú|cậu|bác tài|thằng nhỏ", "nu": r"(?<!các )(?<!mấy )(?<!anh )chị(?! (?:em|hàng xóm))|cô(?! (?:đơn|đặc|lập|giáo))|nàng|mẹ bỉm|bà mẹ",
    "ba": r"bà (?:nội|ngoại|cụ|ba|tư|năm|sáu|bảy|tám|hai)|cụ bà", "ong": r"ông (?:nội|ngoại|cụ|ba|tư|năm|sáu|bảy|tám|hai)|cụ ông|lão"}
GOI = {k: re.compile(rf"(?<!\w)(?:{v})(?!\w)") for k, v in _GOI.items()}
NGUOI_KHAC = re.compile(r"(?<!\w)(?:khách|bạn|đứa|người|vợ|chồng|mẹ|con|sếp|thợ|bác|nhân viên|thầy|em|ba|má|đồng nghiệp|hàng xóm|nhỏ|thằng|cô|chị|anh|bà|ông|chú)(?!\w)")


def nguoi_trong_loi(loi: list, giong: str = "") -> str:
    """Lời kể về ai: nam, nu, ba, ong. Người kể xưng mình, hay có vợ có chồng thì theo đó, không thì theo giọng đọc (nam, nu). Trống nếu không rõ."""
    ca = " ".join(loi).lower()
    minh = bool(re.search(r"(?<!\w)(?:mình|tôi|tui|tao)(?!\w)", re.sub(r"(?:một|mỗi|chỉ) mình|tụi mình|nhà mình", " ", ca)))
    vo, chong = re.search(r"(?<!\w)(?:vợ|bà xã)(?!\w)", ca), re.search(r"(?<!\w)(?:chồng|ông xã)(?!\w)", ca)
    if bool(vo) != bool(chong):
        return "nam" if vo else "nu"
    ke = [re.sub(r":.*", "", c.lower()) for c in loi]   # trong lời thoại thì anh, chị là cách xưng hô, không tính
    dem = {k: sum(len(m.findall(c)) * (3 if i < 2 else 1) for i, c in enumerate(ke)) for k, m in GOI.items()}
    k = max(dem, key=lambda q: dem[q])
    if not minh and dem[k] >= 2 and dem[k] >= 1.5 * max(v for q, v in dem.items() if q != k):
        return k
    return giong if minh or not any(dem.values()) else ""


def cach_dung(ten: str) -> str:
    """Sản phẩm này người ta dùng bằng cách mặc, đội hay đeo: ao, vay, mu, tui, co. Trống nếu là thứ khác."""
    c = " " + re.sub(r"\s+", " ", ten.lower()) + " "
    if re.search(r"gối (?:kê |tựa |đeo |ôm )?cổ|gối (?:hình )?chữ u|khăn (?:choàng|quàng|len)", c) and "cao su" not in c:
        return "co"
    if re.search(r"(?<!\w)(giặt|nước xả|móc|treo|kệ|tủ|hộp|máy (?:sấy|ủi|là|may|đầm)|bàn ủi|bàn là|tẩy|xịt|phơi|khăn|bột|viên|gối|gấp|khử|miếng|cho mèo|cho chó|chó mèo|thú cưng|búp bê|trùm đầu|phòng tắm|áo lót|áo ngực|bơm)(?!\w)", c):
        return ""
    for mau, n in (("váy|đầm", "vay"), ("áo|hoodie|sweater|cardigan|sơ mi|blazer|jacket|vest", "ao"), ("mũ|nón", "mu"), ("túi xách|túi đeo|túi tote|túi chéo", "tui")):
        if re.search(rf"(?<!\w)(?:{mau})(?!\w)", c):
            return "" if n == "ao" and re.search(r"(?<!\w)(quần|đồ bộ|bộ đồ|sơ sinh)(?!\w)", c) else n
    return ""


def net_ve(viec: dict, cu: str | None = None) -> str:
    """Nét vẽ của video: "xom" (Xóm Việt, mặc định) hay "" (nét cũ). Người dùng chọn thì theo họ; chưa chọn mà chỉ sửa hình thì giữ nét của video đó."""
    return {"xom": "xom", "cu": ""}.get(viec.get("net") or "", "xom" if cu is None else cu)


def bo_chu_tho(canh: list):
    """Bỏ chữ thô tục, hai nghĩa khỏi cảnh đã lưu từ trước, để sửa hoặc dựng lại video cũ cũng sạch."""
    for c in canh:
        c["bang"] = [q for q in c.get("bang") or [] if not D.tho(q.get("chu"))]
        if D.tho(c.get("bien")):
            c["bien"] = ""
        for v in c.get("ai") or []:
            if D.tho(v.get("thoai")):
                v.pop("thoai")


NOI_SP = [(re.compile(rf"(?<!\w)(?:{a})(?!\w)"), n) for a, n in (   # thứ này người ta dùng ở đâu, khi lời không nói
    ("chảo|nồi|dao|thớt|bếp|nước mắm|gia vị|hạt nêm|dầu ăn|rửa chén|rửa bát|máy xay|lò vi sóng|bát|chén|đũa|hộp cơm|mì", "bep"), ("kem đánh răng|bàn chải|sữa tắm|dầu gội|dầu xả|xà phòng|khăn tắm|sữa rửa mặt|tẩy trang|nước súc miệng|bồn cầu", "phong_tam"),
    ("gối|nệm|đệm|chăn|mền|ga giường|đèn ngủ|tinh dầu ngủ", "phong_ngu"), ("nước xả|nước giặt|bột giặt|móc áo|sào phơi|viên giặt", "san_thuong"), ("sofa|thảm|robot|hút bụi|lau nhà|mèo|chó|quạt|loa|đèn", "phong_khach"), ("tạ|yoga|whey|dây kháng lực", "gym"),
    ("bút|vở|cặp|balo|ba lô", "lop_hoc"), ("chống nắng|kính bơi|phao|đồ bơi", "bien"))]
CHI_TIET = [(re.compile(rf"(?<!\w)(?:{a})(?!\w)"), n) for a, n in (("túi", "tui"), ("khoá|khóa|dây kéo|phéc mơ tuya|nút|cúc", "khoa"), ("cổ áo|cổ cao|cổ bẻ|cổ dựng|mũ trùm|có mũ", "co"), ("tay áo|cổ tay|ống tay", "tay"), ("lót|hai lớp|lớp trong|lớp ngoài|bên trong", "lot"), ("gấu|lai áo|bo dưới|chân váy", "gau"))]
CHI_TIET_KHAC = [(re.compile(rf"(?<!\w)(?:{a})(?!\w)"), n) for a, n in (("nắp|vòi|đầu xịt", "nap"), ("nhãn|tem|hạn dùng|in trên", "nhan"), ("đáy|đế", "gau"))]
CHO_NOI = [(re.compile(rf"(?<!\w)(?:{a})(?!\w)"), n) for a, n in (("nách", "nach"), ("má|da mặt|lỗ chân lông|da dầu|mụn", "da_mat"), ("mũi", "mui"), ("răng|miệng|lưỡi|môi|nướu", "mieng"), ("tóc|da đầu|gàu", "toc"), ("lỗ tai|tai", "tai"), ("bụng|dạ dày|bao tử", "bung"),
    ("lưng", "lung"), ("bàn chân|gót chân|chân|đế giày|giày", "chan"), ("bàn tay|ngón tay|móng", "tay"), ("cổ|gáy", "co"), ("sợi vải|vải|áo", "ao"), ("mắt|mí", "mat_nhin"))]
LAM_CHU = [(re.compile(rf"(?<!\w)(?:{a})(?!\w)"), n) for a, n in (("run cầm cập|run rẩy|run lập cập|lạnh cóng|rét run", "rung"), ("té ngã|ngã lăn|té nhào|ngã nhào|xỉu", "nga"), ("nhảy|tưng tưng", "nhay"), ("chạy theo|chạy quanh|chạy tới lui|đi qua đi lại|đi tới đi lui", "di_lai"), ("lơ lửng|bay lượn", "bay"))]
O_TREN = re.compile(r"(?<!\w)(?:trần|máy lạnh|điều hoà|điều hòa|cửa gió|khe gió|trên cao|trên đầu)(?!\w)")
O_DUOI = re.compile(r"(?<!\w)(?:gầm|dưới sàn|sàn nhà|góc nhà|góc bếp|góc tủ|kẽ gạch|dưới đất)(?!\w)")


def soat(kich: dict, doan: list, words: list, t: dict) -> dict:
    """Soát từng cảnh với đúng câu đang đọc trước khi dựng: sai nơi, thiếu đồ, sản phẩm không được dùng thì thay. Cảnh người dùng tự sửa thì để nguyên."""
    vai, canh, bo, giu = kich["vai"], kich["canh"], kich.get("bo") or {}, set(kich.get("giu_dang") or [])
    if not bo:   # video làm từ trước, chỉ đổi cảnh được dặn
        return kich
    kich["cach_dung"] = dung = cach_dung(t.get("ten", ""))
    chinh = vai_chinh(vai)
    goi = t.get("nguoi_loi") or ""
    if goi and "dien" not in vai[chinh] and (t.get("nguoi") in (goi, None, "")):   # lời kể về anh thì người chính là anh
        vai[chinh]["kieu"] = goi
    if dung == "vay" and vai[chinh].get("kieu") not in ("nu", "ban_nu", "ba", "be") and "dien" not in vai[chinh]:   # váy thì phải có người nữ mặc
        vai[chinh]["kieu"] = "nu"
    loi = [_cau(d, words) for d in doan]
    toi = bool(re.search(r"(?<!\w)(đêm|khuya|tối)(?!\w)", " ".join(loi).lower()))
    o_dau, dem_ct, goc = BC.goc_nhin(bo.get("goc") or "", 0, toi), 0, bo.get("goc") or ""
    noi = goc
    ca = " ".join(loi).lower()
    di_xe = bool(XS.CO_XE.search(ca)) and goc not in BC.XE
    kich["la_sac"] = la_sac = bool(XS.LA_SAC.search(t.get("ten", "").lower()))
    ke_sac = la_sac or "điện thoại" in ca and bool(re.search(r"(?<!\w)(?:sạc|hết pin|pin yếu|tắt nguồn)(?!\w)", ca))
    trum, so_sac, ct_da = _phan_dien(vai, canh), 0, set()
    for i, (c, d, cau) in enumerate(zip(canh, doan, loi)):
        thap = cau.lower()
        ten = BC.noi_trong(cau)
        if ten:
            noi = ten
        if i in giu:
            continue
        # câu nói về người chính thì trong hình phải là người chính, không phải một người khác
        khac = NGUOI_KHAC.search(GOI[goi].sub("", thap) if goi else thap)
        if (goi and GOI[goi].search(thap) or not khac and d["phan"] != "ket") and not any(v["vai"] == chinh for v in c["ai"]):
            la = [k for k, v in enumerate(c["ai"]) if vai.get(v["vai"], {}).get("loai") == "nguoi"]
            if la and (len(la) > 1 or c["man"] != "nhan_tin") and (len(la) == 1 or not khac):
                c["ai"][la[0]] = {**c["ai"][la[0]], "vai": chinh}
        # chạy xe, mở cốp, cắm sạc: có màn riêng
        if di_xe and c["man"] not in ("gio_hang", "hoi", "nhan_tin") and not (d["phan"] == "san_pham" and c["man"] == "cuu"):
            if XS.MO_COP.search(thap):
                do = [v for v in c["ai"] if vai.get(v["vai"], {}).get("loai") not in ("nguoi", None)][:1] or ([{"vai": trum, "mood": "cuoi"}] if vai.get(trum, {}).get("loai") != "nguoi" and d["phan"] != "ket" else [])
                c.update(man="mo_cop", ai=[{"vai": chinh, "mood": "lo"}, *do])
            elif XS.CHAY.search(thap):
                if khac and not any(v["vai"] != chinh and vai.get(v["vai"], {}).get("loai") == "nguoi" for v in c["ai"]):   # câu nói có người khác cùng chạy
                    c["ai"] = [{"vai": k} for k, v in vai.items() if v["loai"] == "nguoi" and k != chinh][:1] or c["ai"]
                c.update(man="chay_xe", ai=([{"vai": chinh, "mood": "vui" if d["phan"] in ("san_pham", "ket") else "lo"}] + [v for v in c["ai"] if v["vai"] != chinh])[:3])
            if c["man"] in ("mo_cop", "chay_xe"):
                noi = ten if ten in XS.DUONG else "pho" if c["man"] == "chay_xe" or noi not in XS.DUONG else noi
        if XS.RON_REN.search(thap) and c["man"] not in ("gio_hang", "cuu") and d["phan"] != "san_pham":
            ng = [v for v in c["ai"] if vai.get(v["vai"], {}).get("loai") == "nguoi"]
            if khac or "cả nhà" in thap or "ai cũng" in thap:   # cả nhà thì phải đông người
                co = {v["vai"] for v in ng}
                ng += [{"vai": k} for k, v in vai.items() if v["loai"] == "nguoi" and k not in co]
            c.update(man="ron_ren", ai=ng[:3] or [{"vai": chinh}], bien="")
        elif XS.NGUOI_HET_PIN.search(thap) and c["man"] in ("dien", "doi_thoai", "giat_minh", "thanh_thoi", "cam_sac"):
            ng = [v for v in c["ai"] if vai.get(v["vai"], {}).get("loai") == "nguoi"][:2]
            if not any(v["vai"] == chinh for v in ng):
                ng = [{"vai": chinh}, *ng[:1]]
            [v.update(het_pin=True, mood="met", dang="dut_tui") for v in ng if v["vai"] == chinh]
            [v.pop("mood2", None) for v in ng]
            c.update(man="dien", ai=ng)
        if la_sac and c["man"] not in ("cuu", "gio_hang", "hoi", "nhan_tin", "chay_xe") and d["phan"] == "san_pham" and (ct := next((n for mau, n in XS.SOI_SAC if mau.search(thap)), "")) and ct not in ct_da:
            ct_da.add(ct)
            c.update(man="can_canh", chi_tiet=ct, ai=[])
            continue
        if ke_sac and i and so_sac < 4 and d["phan"] != "ket" and c["man"] not in ("cuu", "mo_cop", "chay_xe", "can_canh", "doi_thoai", "vao_nha", "am_muu", "ron_ren") and not any(v.get("het_pin") for v in c["ai"]) and (canh[i - 1]["man"] != "cam_sac" or XS.TAT.search(thap)) and XS.KE_SAC.search(thap) and (d["phan"] != "san_pham" or la_sac):
            so_sac += 1
            c.update(man="cam_sac", tot=d["phan"] == "san_pham", tat=bool(XS.TAT.search(thap)) and d["phan"] != "san_pham", ai=[v for v in c["ai"] if vai.get(v["vai"], {}).get("loai") not in (None, "nguoi")][:1])
        elif c["man"] == "cam_sac":
            c.update(tot=d["phan"] in ("san_pham", "ket"), tat=bool(XS.TAT.search(thap)) and d["phan"] not in ("san_pham", "ket"))
        # câu nói về túi, khoá, cổ, nắp: soi gần đúng chỗ đó
        if d["phan"] == "san_pham" and c["man"] in ("khoe", "cam_dung", "thanh_phan", "dien", "can_canh", "thanh_thoi", "bang_tin"):
            ct = next((n for mau, n in (CHI_TIET if dung in ("ao", "vay") else CHI_TIET_KHAC) if mau.search(thap)), "")
            if ct and dem_ct < 3 and (c["man"] != "cam_dung" or not dung or ct in ("tui", "lot")) and (c["man"] == "can_canh" or not i or canh[i - 1]["man"] != "can_canh"):
                c.update(man="can_canh", chi_tiet=ct, ai=[])
                dem_ct += 1
            elif c["man"] == "can_canh":
                c["man"], c["ai"] = "cam_dung", [{"vai": chinh, "mood": "cuoi"}]
        elif c["man"] == "can_canh":
            c["man"], c["ai"] = ("khoe", []) if d["phan"] == "ket" else ("dien", [{"vai": chinh}])
        # câu nói về trần, máy lạnh, gầm, góc nhà: nhìn đúng chỗ đó chứ không soi vào mặt
        if c["man"] == "soi_vao":
            if O_TREN.search(thap) or O_DUOI.search(thap):
                c["cho"] = "tran" if O_TREN.search(thap) else "san"
                c["vat_soi"] = ("cua_gio" if noi in BC.XE or "cửa gió" in thap else "may_lanh" if re.search("lạnh|điều ho", thap) else "") if c["cho"] == "tran" else ""
            elif c.get("cho") in ("tran", "san"):
                c["vat_soi"] = "cua_gio" if noi in BC.XE and c["cho"] == "tran" else ""
            elif cho := next((n for mau, n in CHO_NOI if mau.search(thap)), ""):
                c["cho"] = cho
            if c.get("cho") in ("tran", "san") and not O_TREN.search(thap) and not O_DUOI.search(thap):   # chỉ vào chỗ trống thì không ai hiểu
                if XS.MAY.search(thap):
                    c["cho"] = "dien_thoai"
                elif i + 1 < len(canh) and canh[i + 1].get("bien"):
                    c["cho"] = "mat"
                else:
                    c["man"] = "giat_minh"
        # nơi chốn: lời gọi tên nơi nào thì ở nơi đó, không gọi thì vẫn ở nơi đang kể
        thuong = c["nen"] in BC.DOI_THUONG | {"pho", "dem", "cho"} and not c.get("bien") and c["man"] not in (*T.FULL, "so_sanh", "gio_hang", "nam_ngu")
        if thuong and noi:
            c["nen"], c["mau"] = noi, ""
            if noi in ("pho", "nga_tu") and i > 1 and all(canh[i - k]["nen"] == noi for k in (1, 2)):   # ở ngoài đường mãi thì đổi sang góc đường khác
                c["nen"] = noi = "nga_tu" if noi == "pho" else "pho"
        if c["man"] in ("chay_xe", "mo_cop") and c["nen"] not in XS.DUONG:
            c["nen"], c["bien"], c["mau"] = noi if noi in XS.DUONG else "pho", "", ""
        c["do_xe"] = di_xe and c["nen"] in XS.DUONG and c["man"] in ("dien", "giat_minh", "doi_thoai", "cam_dung", "hoi", "lam_sai", "lam_dung") and any(v["vai"] == chinh for v in c["ai"])
        if noi in BC.XE and c["man"] == "nam_ngu":   # trên xe không có giường: ngồi ghế
            c["man"] = "dien"
            c["nen"], c["ai"] = noi, [{**v, "dang": "ngu" if "ngu" in V.DANG else v.get("dang", "")} for v in c["ai"][:1]]
        if c["nen"] in BC.XE:
            c["nen"] = BC.goc_nhin(c["nen"], i, toi)
        # việc trong câu là chạy, nhảy, run, té thì nhân vật phải cử động như vậy
        if c["man"] == "dien" and c["ai"] and not any(v.get("lam") for v in c["ai"]):
            if lam := next((n for mau, n in LAM_CHU if mau.search(thap)), ""):
                next((v for v in c["ai"] if vai.get(v["vai"], {}).get("loai") != "nguoi"), c["ai"][0])["lam"] = lam
                if lam == "rung":
                    [v.setdefault("mood", "lo") for v in c["ai"]]
        # chăn, giấy, lá mà câu nói bay thì phải bay
        for v in c["ai"]:
            if vai.get(v["vai"], {}).get("loai") in ("chan", "ao", "la_cay") and re.search(r"(?<!\w)(bay|cuốn|thổi)(?!\w)", thap) and c["man"] in ("dien", "doi_thoai"):
                v["lam"] = "bay"
    if o_dau:
        bo["nha"] = o_dau
    return kich


NAM = re.compile(r"(?<!\w)(?:trở mình|trằn trọc|nằm (?:xuống|ngủ|nghiêng|sấp|ngửa|mãi|hoài|xem|lướt|coi|dài|là|nệm|giường|trên giường|lên)|(?:bạn|mình|đang|khi|lúc|cứ|vừa|vẫn) nằm|ngủ ngon|ngủ thẳng)(?!\w)")
NGUOI_LA = {"nu": "cô gái", "nam": "chàng trai", "be": "em bé", "ba": "bà lớn tuổi", "ong": "ông lớn tuổi", "ban_nu": "bạn nữ", "ban_nam": "bạn nam"}


def ta_canh(kich: dict, i: int) -> str:
    """Kể lại bằng chữ những gì cảnh này thật sự vẽ ra, để soát với lời đọc."""
    c, vai, V_ = kich["canh"][i], kich["vai"], []
    for v in c["ai"]:
        q = vai.get(v["vai"]) or {}
        la = "SẢN PHẨM" if v["vai"] == T.SP else f"người ({NGUOI_LA.get(q.get('kieu'), q.get('kieu'))})" if q.get("loai") == "nguoi" else f"{B.VAT[q['loai']][3] if q.get('loai') in B.VAT else q.get('loai')}" + (f" tên \"{q['ten']}\"" if q.get("ten") else "")
        V_.append(f"{v['vai']}: {la}" + "".join(f", {k} {v[k]}" for k in ("mood", "mood2", "dang", "lam", "thoai") if v.get(k)))
    s = f"man {c['man']}; " + ("nền màu, không có nơi chốn" if c["man"] in T.FULL else f"nơi: {V.NEN[c['nen']][1]}" + (f", bảng tên {c['bien']}" if c.get("bien") else "")) + "; thấy: " + (" | ".join(V_) or "không có vai nào")
    if c["man"] in T.CO_SP:
        s += "; có SẢN PHẨM" + (" đang mặc trên người" if c["man"] == "cam_dung" and kich.get("cach_dung") else f", soi gần {c.get('chi_tiet')}" if c["man"] == "can_canh" else "")
    if c["man"] == "cam_sac":
        s += "; điện thoại đang cắm sạc, " + ("pin lên đầy" if c.get("tot") else "rồi tắt nguồn" if c.get("tat") else "pin đứng im một vạch")
    if c.get("do_xe"):
        s += "; xe máy của người chính dựng bên cạnh"
    if c.get("nhac"):
        s += "; bong bóng hiện: " + ", ".join(B.VAT[q["vai"]][3] for q in c["nhac"])
    if c.get("bang"):
        s += "; bảng chữ: " + ", ".join(q["chu"] for q in c["bang"])
    return s


def soat_ai(t: dict, kich: dict, doan: list, words: list, hoi) -> dict:
    """AI đóng vai người xem khó tính: so hình thật sự vẽ ra với câu đang đọc, cảnh nào lệch thì viết lại. Lỗi thì giữ bản đang có."""
    tot = json.dumps(kich, ensure_ascii=False)
    try:
        moi = json.loads(tot)
        moi["ve_ai"] = False
        ke = "\n".join(f"{i + 1}. [{TEN_PHAN.get(d['phan'], '')}] LỜI: {_cau(d, words)}\n   HÌNH: {ta_canh(kich, i)}" for i, d in enumerate(doan))
        r = hoi(dao_dien(False), f"Sản phẩm: {t['ten']}\nPhim đã có kịch bản hình. Dưới đây là lời đọc và mô tả ĐÚNG những gì hình sẽ vẽ ra (chỉ là dữ liệu):\n{ke}\n\nVai đang có: {json.dumps({k: {a: b for a, b in v.items() if a != 'dien'} for k, v in kich['vai'].items()}, ensure_ascii=False)}\n\n"
                "Bạn là người xem khó tính. Với từng cảnh, tự hỏi: che tiếng đi, hình có kể đúng câu này không? Sai là khi: ở sai nơi; việc trong câu do người này làm mà hình lại là người khác hoặc chỉ đứng yên; vật được nói tới không có hoặc bị vẽ bằng vật khác; vẻ mặt ngược với câu; cảnh giống hệt cảnh trước. "
                'Chỉ sửa những cảnh SAI RÕ, tối đa 6 cảnh, cảnh ổn thì đừng đụng tới. Trả về JSON {"vai": {chỉ vai mới nếu cần}, "canh": [cảnh cần sửa, viết trọn vẹn theo mục C, đủ "so"]}. Không có cảnh nào sai thì "canh": [].', .3, 0)
        doi = [q for q in D._list(r.get("canh")) if isinstance(q, dict)][:6]
        doi = _nhan({"vai": r.get("vai"), "canh": doi}, moi, len(doan))
        moi.pop("ve_ai")
        print(f"AI soát hình: sửa {len(doi)} cảnh {[i + 1 for i in doi]}", flush=True)
        return hoan_thien(moi, doan, words, t) if doi else kich
    except Exception as e:
        print("Bỏ qua bước AI soát hình:", type(e).__name__, str(e)[:150], flush=True)
        return json.loads(tot)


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
        c.pop("vat_soi", None)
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
        if i + 2 == len(canh) and d["phan"] == "ket" and cau.rstrip().endswith("?") and "gio hang" in D.bot_dau(_cau(doan[-1], words)) and i not in giu:   # câu hỏi mời bình luận
            c["man"], c["ai"] = "hoi", [{"vai": chinh, "mood": "cuoi", "dang": "moi"}]
        elif c["man"] == "hoi" and i not in giu:
            c["man"] = "dien"
        if i == len(canh) - 1 and "gio hang" in D.bot_dau(cau):
            c["man"] = "gio_hang"
        elif c["man"] == "gio_hang" and "gio hang" not in D.bot_dau(cau):
            c["man"] = "khoe" if d["phan"] == "san_pham" else "thanh_thoi" if c["ai"] else "dien"
        if c["man"] == "gio_hang":
            c["nen"], c["bien"], c["mau"] = bo.get("ket", "cho") if i not in giu or not c.get("nen") else c["nen"], "", ""
            c.setdefault("luc", "giỏ hàng")
        if c["man"] in ("cam_dung", "lam_sai", "lam_dung", "hoi") and not any(vai.get(v["vai"], {}).get("loai") == "nguoi" for v in c["ai"][:1]):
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
        if c["man"] in ("dien", "giat_minh", "bang_tin", "lam_sai", "cam_dung") and NAM.search(cau.lower()) and i and d["phan"] != "ket":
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
        if (c.get("nen") or truoc["nen"]) not in ("hem", "pho", "dem", "cho", "nga_tu"):   # trong hang, trong nhà không có xe máy, cũng không có đoàn người lái xe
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
            if noi := BC.noi_trong(cau):   # lời gọi tên nơi nào thì ở đúng nơi đó
                c["nen"] = noi
            elif not bo.get("goc") and i > 1 and c["nen"] in BC.CHUNG and all(canh[i - k]["nen"] == c["nen"] for k in (1, 2)):   # ở mãi một chỗ thì chán: đổi nơi sau hai cảnh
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
    soat(kich, doan, words, t)
    for c, d in zip(canh, doan):
        cau = _cau(d, words)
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
            if vat == "xe_khach" and c["nen"] in BC.XE or vat == "ly_ca_phe" and c["nen"] == "ca_phe" and "quán" in truoc_chu + chu.split():   # đang ở trong đó rồi
                continue
            nhac.append({"vai": vat, "luc": chu, **({"mau": mau} if mau else {}), **({"cam": True} if "không" in truoc_chu else {})})
        if nhac and c["man"] in ("khoe", "thanh_phan") and not any(q.get("cam") for q in nhac):   # hương, thành phần thì bay quanh sản phẩm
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
AI_LA = {"nu": "một cô gái (kieu nu)", "nam": "một chàng trai (kieu nam)", "ba": "một bà lớn tuổi (kieu ba)", "ong": "một ông lớn tuổi (kieu ong)"}


def _nhan(r, kich, n):
    """Gộp câu trả lời của AI vào kịch bản hình đang có. Trả về các cảnh vừa đổi."""
    moi_vai = T.sach_vai(r.get("vai"), kich.get("ve_ai", False))
    for k, v in moi_vai.items():   # vai người giữ nguyên hình dáng, trừ khi được dặn đổi người
        cu = kich["vai"].get(k) or {}
        if not v.pop("nguoi_moi", False) and v.get("kieu") and v["kieu"] == cu.get("kieu") and "dien" in cu:
            v["dien"] = cu["dien"]
    kich["vai"] = dict(list({**kich["vai"], **moi_vai}.items())[:14])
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
    bo = BC.bo_moi(gan)
    if goc := BC.goc_chuyen([_cau(d, words) for d in doan]) or next((n for mau, n in NOI_SP if mau.search(t["ten"].lower())), ""):   # chuyện xảy ra ở đâu: theo lời, không thì theo sản phẩm
        bo.update(goc=goc, nha=goc)
    kich = {"vai": {}, "vai_sp": "sieu_nhan", "canh": [None] * len(doan), "ve_ai": bool(t.get("ve_ai")), "bo": bo}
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
    return soat_ai(t, hoan_thien(kich, doan, words, t), doan, words, hoi)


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
