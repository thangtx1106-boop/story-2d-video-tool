# Story 2D Video Tool (Modal)

Tool tự động tạo video hoạt hình kể chuyện 2D dạng dọc **1080x1920** (TikTok / YouTube Shorts), chạy serverless trên [Modal](https://modal.com), không cần VPS.

Quy trình: LLM (chuẩn OpenAI SDK, mặc định DeepSeek) sinh 5–7 cảnh JSON → `edge-tts` đọc thoại → `Pillow` dựng frame → `FFmpeg` ghép video 30fps → gửi `.mp4` về Telegram.

## Chạy trên VPS (Ubuntu 22.04 trở lên, từ 4 GB RAM), không cần Modal

Đăng nhập root rồi dán:

```bash
bash <(curl -fsSL https://raw.githubusercontent.com/thangtx1106-boop/story-2d-video-tool/claude/project-thread-xqaawd/install.sh)
```

Bộ cài hỏi token Modal để chép key và nhân vật đã lưu (không có thì tự nhập từng key), rồi bật bot. Sau đó nhắn chủ đề hoặc ý tưởng cho bot Telegram rồi bấm nút. Lệnh trong chat: `/app`, `/logo`, `/youtube`, `/facebook`, `/tiktok`, `/ytuong` (kèm chủ đề hoặc không), `/saoluu`, `/trangthai`, `/huy`.
- **Tự sao lưu** (`sao_luu.py`): mỗi ngày khoảng 3:30 sáng bot gửi không chuông vào chat và ghim một bản sao lưu gồm truyện, sản phẩm, kịch bản nháp, lựa chọn, nhân vật và hình đã vẽ, logo, nhạc. Hình chỉ gửi một lần, hôm sau chỉ gửi hình mới. Không có trong bản sao lưu: key, mã đăng nhập các kênh, giọng của chủ máy, video đã làm, video nền. `/saoluu` để sao lưu ngay hoặc khôi phục. VPS mới: cài như thường với đúng token bot và chat ID cũ, bot tự thấy bản đang ghim và hỏi khôi phục. Cần bản cũ hơn thì chuyển tiếp file `sao-luu-....zip` cho bot. Bot cũng báo khi ổ đĩa không ghi được.
- **Giao diện web trong Telegram**: bấm nút **Mở app** ở góc trái ô nhập chữ. Có đủ ý tưởng, bối cảnh, giọng, độ dài, nhạc, nhân vật đã lưu, tạo nhân vật mới, ảnh nền riêng, duyệt và sửa kịch bản, xem và tải video (giữ 30 video mới nhất). Dùng chung hàng chờ với chat.
  - Chỉ tài khoản Telegram có `TELEGRAM_CHAT_ID` mở được (kiểm tra chữ ký của Telegram). App có hai đường vào, đều miễn phí, chạy ở dịch vụ riêng `story-video-tunnel`. Đường chính là địa chỉ cố định `https://<IP của VPS>.sslip.io` (Caddy, chứng chỉ Let's Encrypt), khởi động lại không đổi; cần cổng 443 mở từ ngoài vào. Đường dự phòng là Cloudflare Quick Tunnel, không cần mở cổng nhưng đổi địa chỉ mỗi lần khởi động lại, và có lúc nhiều phút sau địa chỉ mới dùng được; máy Windows ở nhà cũng dùng đường này. App không tải được thì nhắn `/app` để có cả hai nút.
- **Logo**: mọi video (hoạt hình 2D và người que) có logo kênh (`logo-kenh.png`) chạy chậm khắp vùng giữa khung cho khó cắt hay che, tránh phụ đề và nút TikTok. `/logo` để xem trước, đổi sang đứng yên ở góc, đổi cỡ, độ mờ hoặc tắt; gửi ảnh vào chat để thay logo (`logo.py`).
- **Gợi ý 5 ý tưởng** từ một chủ đề, bấm số để chọn. **Viết kịch bản** gửi lời từng câu và số ảnh cần vẽ mới; bấm **Sửa** rồi nhắn điều muốn đổi (`câu 3: lời mới`, `bỏ câu 7`, `kết bất ngờ hơn`), ưng mới bấm **Làm video**.
- **Viết lại từ video YouTube của kênh khác** (`doi_thu.py`): ở mục Tạo mới hoặc mục Audio, mở "Viết lại từ video YouTube của kênh khác" rồi dán link, hoặc gửi link thẳng vào chat. Tool đọc phụ đề của video (không tải hình, tiếng), ghi lại thể loại và cảm xúc để truyện mới giữ đúng (chuyện gia đình vẫn là chuyện gia đình), rút cách làm, lập dàn ý mới (đổi tên, nơi chốn, đồ vật, cú lật) rồi viết kịch bản chỉ từ dàn ý mới đó; câu nào còn trùng dài thì báo số câu để sửa. Chọn "Giữ mạch chuyện" (đổi lời, tên, bối cảnh, cú lật) hoặc "Chỉ học cách làm" (chuyện khác hẳn). YouTube chặn VPS thì tool hỏi dịch vụ Supadata (dán khoá miễn phí một lần ngay trong mục này, 100 lượt mỗi tháng, chỉ xin phụ đề có sẵn), rồi mới nhờ máy Windows ở nhà; chưa có khoá mà máy đó đang tắt thì mục này chờ, bật máy hoặc dán khoá là tự viết tiếp; video không có phụ đề thì dán lời kể vào app.
- Giọng kể mặc định tự chọn nam/nữ theo nhân vật chính, lời nhân vật đọc bằng giọng đúng giới tính. Giọng giống người thật là **Kim Oanh** (nữ) và **Quang Minh** (nam); chọn tay được thêm **Hữu Đức** (nam lớn tuổi, trầm). Riêng mục Audio có thêm Mai Chi, Hà My, Bảo Trang, Gia Huy, Tiến Đạt, bấm ▶ để nghe thử (`giong-mau/`), và hai giọng VieNeu-TTS (Apache-2.0) là **Trúc Ly**, **Đoan Trang**: đọc nhanh, tự nhấn vào chữ quan trọng, lên giọng ở câu hỏi (`STRESS`, `HOLD` trong `giong_that.py`). **Giọng của tôi**: giọng tạo từ bản thu của chính chủ máy, có lời đồng ý (`giong_toi.py`); gửi file giọng vào chat để thêm, `/xoagiong` để xoá, file chỉ nằm trên VPS nên video dùng giọng này luôn do VPS làm. Các giọng còn lại dùng ZeroTTS (mã nguồn mở, MIT) chạy ngay trên máy, miễn phí, nhấn nhá theo cảm xúc từng câu (`giong_that.py`). Lời kể có "bật cười", "khóc nức nở", "thở dài"... hoặc "Ha ha ha!" thì tool chèn tiếng cười, khóc, thở dài thu từ người thật (`tieng/`, CC0), đúng giọng nam hoặc nữ. Video đầu tiên phải tải thêm khoảng 900 MB. Lỗi thì tự dùng giọng Edge cũ và báo trong chat. Nút chọn giọng, độ dài (~35 giây / ~1 phút / ~1 phút 45 / 10 / 15 / 20 phút), nhạc nền, nhân vật đã lưu (tối đa 3); bot nhớ lựa chọn cho lần sau. Gửi file nhạc vào chat để dùng làm nhạc nền.
- Video 10-20 phút: AI lập dàn ý rồi viết từng phần, dựng từng phần rồi nối lại; nặng quá 49 MB thì tự nén cho vừa giới hạn gửi file của Telegram. Sửa kịch bản dài: ghi số câu, số phần hoặc nói ý muốn sửa, chỉ phần đó được viết lại.
- **Phong cách hình** (nút "Phong cách" trong chat hoặc trong app): hoạt hình 2D như cũ, hoặc người que với hai kiểu là nét vẽ tay trên giấy trắng và hồi hộp nền đêm; để "Người que" thì AI tự chọn kiểu hợp truyện. Người que do code vẽ (`stickman.py`, `stick_scenes.py`, `stick_story.py`) với kho tư thế, nơi chốn, đồ vật có sẵn nên không tốn tiền ảnh; truyện cần thứ chưa có thì vẽ thêm một ảnh AI rồi lưu lại dùng lần sau.
- **Ghi tập ở góc video**: trong app có ô để gõ (ví dụ "Tập 1") và chọn góc; chữ hiện suốt video, để trống thì không ghi. Truyện nhiều tập tự tăng số ở tập sau.
- **Truyện nhiều tập** (`stories.py`, mục "Truyện" trong app): mỗi truyện được nhớ cốt truyện, nhân vật, chi tiết đã kể, chuyện đang bỏ lửng và nguyên lời tập trước; xem và sửa được. Tập sau viết theo phần này, AI soát lại câu nào mâu thuẫn với tập trước thì sửa. Video lẻ bấm "Làm tập tiếp theo" để nối thành truyện. Xoá truyện không xoá video và nhân vật đã vẽ. Dữ liệu ở `/opt/story-video/data/stories.json`.
- Kèm mỗi video là một dòng tiêu đề + hashtag dài sát 100 ký tự (không vượt) để dán thẳng vào ô tiêu đề YouTube, và mô tả kèm 5 hashtag cho TikTok (`youtube_title.py`).
- **Tự đăng YouTube** (`youtube_post.py`): mở app, mục Video, "Tự đăng lên YouTube", làm một lần theo 3 bước ngay trên điện thoại. Video xong thì bạn chọn ngày giờ đăng (hoặc để tự đăng) kèm tiêu đề + hashtag (mô tả để trống), chọn được công khai / ai có link / chỉ mình tôi; bot gửi link. `/youtube` để xem đang nối kênh nào.
  - Hẹn giờ ngay lúc tạo (`hen_gio.py`, dùng chung cho YouTube, TikTok, Facebook): ở mục Tạo mới, Audio hoặc Truyện bấm "Hẹn giờ luôn", chọn ngày giờ và nơi đăng. Video xong là tự hẹn đăng. Đổi hoặc bỏ giờ được trên thẻ kịch bản, thẻ chờ và thẻ đang làm. Video xong trễ hơn giờ đã chọn thì không đăng, bot nhắn để chọn giờ mới. Video có giờ riêng thì chỉ đăng lên nơi đã chọn, không theo lựa chọn "Tự đăng" chung.
  - Hẹn giờ: trong mục Video, chọn ngày giờ (giờ Việt Nam) cho từng video. Nếu bật tự đăng thì có thể đặt khung giờ hằng ngày (tối đa 6), mỗi video xong vào khung trống kế tiếp. Video được tải lên ngay ở chế độ riêng tư, tới giờ YouTube tự mở công khai. Đổi giờ sau khi đã tải lên thì vào YouTube Studio.
  - Dùng [chế độ Personal](https://support.google.com/cloud/answer/15544987) của Google: không phải xét duyệt, quyền không hết hạn sau 7 ngày, nhưng chỉ tài khoản tạo mã mới đăng nhập được và không dùng được với kênh thuộc Brand Account. Kênh Brand Account thì tạo dự án External, bấm Publish app rồi tạo mã loại Desktop app; phần dán mã vẫn như trên.
  - Mã và quyền nằm trong `/opt/story-video/data/youtube.json` trên VPS. Rớt mạng hay khởi động lại thì tải tiếp phần còn thiếu. Google cho 100 lượt đăng mỗi ngày; kênh chưa xác minh số điện thoại chỉ đăng được video tới 15 phút.
- **Tự đăng TikTok** (`tiktok_post.py`): TikTok [không duyệt công cụ chỉ đăng lên kênh của chính mình](https://developers.tiktok.com/docs/en/content-sharing-guidelines), nên video đi qua [Buffer](https://buffer.com) (gói miễn phí: 3 kênh, mỗi kênh 10 video chờ giờ). Mở app, mục Video, "Tự đăng lên TikTok": nối TikTok vào Buffer rồi dán khoá API. Sau đó chọn giờ cho từng video, đăng ngay, hoặc để tự đăng theo khung giờ hằng ngày; video lên công khai kèm mô tả và hashtag, tới giờ Buffer tự đăng kể cả khi VPS tắt. Video tối đa 10 phút. Khoá nằm trong `/opt/story-video/data/tiktok.json` trên VPS.
- **Đăng Facebook** (`facebook_post.py`): mở app, mục Video, "Đăng lên Facebook", làm một lần theo 4 bước. Chỉ đăng được lên Trang (Page), không lên trang cá nhân. Mỗi video chọn đăng ngay hoặc hẹn ngày giờ (giờ Việt Nam, trước 20 phút tới 28 ngày), kèm mô tả và hashtag. Tới 90 giây thì lên Reels, dài hơn thì lên dạng video. `/facebook` để xem đang nối Trang nào.
  - Ứng dụng Meta phải ở trạng thái Published thì người khác mới xem được bài; đăng lên Trang của chính mình thì không cần Meta xét duyệt. Link chính sách để điền: `quyen-rieng-tu.md`.
  - Mã nằm trong `/opt/story-video/data/facebook.json` trên VPS. Đổi mật khẩu Facebook thì phải kết nối lại.
- Dán lại lệnh cài để cập nhật (giữ key và nhân vật); thêm ` key` ở cuối để nhập lại key.
- **Nhân vật cử động thật** (`puppet.py`): tool tự tìm vai, khuỷu, hông, gối trong ảnh nhân vật đã vẽ rồi gắn khớp, nên đi, chạy, nhảy mừng, vẫy tay, chỉ tay, gật đầu, lắc đầu, nhún vai, gãi đầu, run sợ, chớp mắt, nhép miệng đều theo lời kể mà không vẽ thêm ảnh. Ảnh nào không tìm được khớp (váy dài, tóc che tay) thì phần đó chỉ uốn nhẹ. Đặt biến môi trường `NO_PUPPET=1` để quay về cách cũ.
- Xem log: `journalctl -u story-video -n 50`, `tail /opt/story-video/data/last_job.log`. Key nằm trong `/opt/story-video/data/keys.json` (chỉ tài khoản chạy tool đọc được). VPS không mở cổng nào, giao diện web cũng đi qua kết nối do VPS gọi ra.

## Máy Windows ở nhà cùng làm video với VPS

Nhắn `/maytinh` cho bot rồi dán dòng bot gửi vào PowerShell trên máy đó. `install-windows.ps1` cài mọi thứ vào một thư mục `story-video` trên ổ còn trống nhiều nhất, không cần quyền quản trị, rồi tự chạy mỗi khi mở máy.

- VPS vẫn là máy chính (`may_phu.py`): nhận lệnh, viết kịch bản, giữ một hàng chờ chung, gửi video vào chat và đăng bài. Máy Windows (`may_windows.py`) nhận trọn từng video để làm, được nhận trước, và nhận truyện audio trước. VPS làm phần còn lại; máy Windows tắt thì VPS làm hết.
- Máy Windows tắt hoặc mất mạng quá 4 phút thì video đang làm được làm lại từ đầu, bạn không cần đặt lại.
- Kho nhân vật, tranh, nhạc, logo được chép qua lại, ảnh vẽ ở máy nào thì máy kia cũng dùng được.
- Máy Windows không lưu key: key vẽ ảnh đi kèm từng việc. Nó chỉ gọi ra ngoài tới địa chỉ web của VPS, kèm mã bí mật riêng. Địa chỉ đổi thì VPS để lại địa chỉ mới, đã mã hoá, trên [ntfy.sh](https://ntfy.sh).
- Máy Windows tự lấy đúng bản đang chạy trên VPS, chỉ cần cập nhật VPS. Muốn đổi số video làm cùng lúc: tạo `tuy-chon.json` trong thư mục cài, ví dụ `{"cung_luc": 2}`. Lúc rảnh máy tự đo xem mấy luồng thì nhanh nhất, ghi vào `do-may.json` (xoá file này để đo lại). Log của video gần nhất: `log-video-gan-nhat.txt`.
- Đo tốc độ một máy: `python thu_toc_do.py`.

## Truyện audio 30-60 phút cho YouTube

Trong app Telegram, mục **Audio**: ghi truyện kể về gì, chọn 30, 45 hoặc 60 phút. `audio_story.py` viết dàn ý rồi viết từng phần
(phần ngắn quá thì tự viết thêm), dựng video ngang 1920×1080, 15 khung mỗi giây, hình người que đổi theo lời kể.
Video đầy đủ nằm ở mục Video của app để xem, tải về hoặc đăng YouTube; chat chỉ nhận một phút xem thử vì Telegram giới hạn 50 MB.
Đầu mỗi truyện, người kể đọc một câu chào có tên kênh (`loi_chao.py`). Câu này sửa hoặc tắt ở ô **Câu chào mở đầu**, được thêm lúc dựng video nên kịch bản viết từ trước cũng có.
Ở ô **Hình trong video** có thể đổi người que thành cảnh quay thật:
- **Nấu ăn**: `nen_nau_an.py` lấy cảnh nấu ăn từ [Coverr](https://coverr.co) qua API chính thức (khoá miễn phí, dán ở mục Audio, chỉ lưu trên VPS).
- **Video của bạn**: bấm **Thêm video** ở mục Audio (mỗi video tới 2 GB, tải lên từng mẩu nên đứt mạng vẫn tiếp được) hoặc gửi video dưới 20 MB vào chat.
  Ô **Tìm video nền** (`tim_video.py`): bấm Nấu ăn hoặc Dọn nhà, hoặc gõ tiêu đề để AI đổi thành từ khoá, tìm ở Pixabay (cần khoá API miễn phí, dán trong app) và Coverr, lọc ra 20 video để xem, mở link hoặc thêm vào kho.
  Video đã thêm nằm trong thư mục **Kho video nền** ở mục Audio, xếp theo Nấu ăn, Dọn nhà, Cảnh khác và Bạn đưa lên; chạm vào ảnh để chọn rồi xoá.
  Hoặc dán link để VPS tự tải (`tai_link.py`): Google Drive, Dropbox, link thẳng tới file video. Không tải từ YouTube, TikTok, Facebook.
  `video_nen.py` cắt thành các đoạn 15 giây không tiếng rồi xoá file gốc, giữ tối đa khoảng 60 phút. Video nằm khung bo góc ở giữa, hai bên là viền có tên kênh (tự gõ) và logo, đều được lưu lại (`khung_vien.py`); video quay dọc cũng dùng được. Kiểu này không có nhân vật, mặc định không hiện phụ đề (chỉ còn tiếng kể, nhạc và logo), bật lại được. Chỉ đưa video bạn quay hoặc được phép dùng.

Cả hai nằm trong kho `nau_an`. Mỗi truyện xáo trộn và ghép lại khác nhau cho đủ độ dài.

**Ảnh bìa** (`anh_bia.py`): video xong là máy tự vẽ một ảnh bìa ngang (TopAPI, khoảng 45đ một ảnh): cảnh hay nhất của truyện, tên truyện chữ cọ lớn,
logo và tên kênh. Ảnh được gửi vào chat và gắn vào video lúc đăng YouTube. Trong mục Video có nút vẽ lại, và nút gắn cho video đã đăng.
TopAPI hỏng thì dùng tạm một cảnh trong video. Video ngắn (Shorts) chưa có ảnh bìa riêng.
Kênh YouTube phải [xác minh số điện thoại](https://www.youtube.com/verify) mới đăng được video dài hơn 15 phút và dùng được ảnh bìa riêng.

## Video bán hàng bằng nhân vật hoạt hình

**AI viết chính**: cuối mục Bán hàng có chỗ dán khoá Gemini (lưu trong `data/gemini.json` trên VPS, không vào bản sao lưu). Có khoá thì Gemini Flash-Lite viết mọi thứ: chat, lời bán hàng, truyện. Hết lượt, lỗi hoặc viết dở dang thì DeepSeek tự viết thay. Đổi AI chính bằng nút Gemini / DeepSeek.

Mục **Bán hàng** trong app: gửi 1-3 ảnh sản phẩm và thông tin của shop, AI viết lời theo độ dài bạn chọn (25 đến 30 giây, khoảng 40 giây hoặc khoảng 1 phút; kiểu Truyện hài: một phép ví, phản diện có mục đích, sản phẩm vào vai giải cứu, cú lật cuối; các kiểu còn lại: câu hỏi gây tò mò, nguyên nhân, cách xử lý, sản phẩm), bạn duyệt hoặc sửa, nghe thử, rồi bấm Làm video. Một lần bấm có thể viết 3 đến 5 chuyện khác nhau cho cùng sản phẩm, xem trước hoặc làm luôn thành video; app báo trước số ký tự Saydi ước tính. Mọi video đều có một câu hỏi mời bình luận ngay trước câu mời mua. Giọng đọc là giọng có sẵn của tool, hoặc giọng của SaydiVoice (`giong_saydi.py`: Adam Hot Tiktok, Ngọc Huyền 2.0, Minh Quân, tự thêm tiếng ồ, thở dài, cười) khi bạn dán khoá API ở cuối mục Bán hàng. Khoá chỉ nằm trong `data/saydi.json` trên VPS, không hiện lại trong app và không vào bản sao lưu.

**Đăng kèm giỏ hàng và tự làm mỗi ngày.** Mục Bán hàng nối với CreatOK (`creatok.py`), dịch vụ có quyền API của TikTok Shop: máy chủ gửi video kèm mã sản phẩm trong gian hàng của kênh, luôn bật nhãn nội dung AI. Chương trình dòng lệnh của CreatOK được tải đúng một phiên bản và kiểm tra mã trước khi chạy; quyền đăng nhập chỉ nằm trong `data/creatok/` trên VPS, không vào bản sao lưu. Nộp bài mà không rõ kết quả thì máy chỉ hỏi lại, không nộp lần hai. `ban_hang_lich.py` giữ danh sách chờ và lịch 1 đến 5 video mỗi ngày, với hai công tắc riêng đều tắt sẵn: tự làm video, và tự đăng (chỉ bật được sau khi đã có một bài kèm giỏ lên thật). 22:45 mỗi ngày bot gửi báo cáo.

**Trợ lý AI** (`tro_ly.py`) trò chuyện trong Telegram: mọi tin chữ đều tới AI, nó nhớ chừng 40 tin gần nhất, trả lời câu hỏi, và tự làm khi được bảo (làm, sửa lời, sửa hình, đổi giờ, đăng, dừng video bán hàng, mở thẻ làm truyện). Link YouTube và kịch bản dán dài trên 1500 chữ cái đi thẳng vào mục làm truyện. Nó không tra mạng được và không xem được hình.

**Tìm hàng nhiều người mua** (`tim_hang.py`): lấy video bán hàng đang hot ở Việt Nam qua CreatOK, xem số đã bán, hoa hồng, còn hàng của sản phẩm gắn trong đó, bỏ hàng bán dưới 1.000, xếp theo lượt mua, rồi AI chọn và thêm vào trang trưng bày (tối đa 10 sản phẩm một ngày). Đang bật tự làm mỗi ngày thì mỗi sáng tự tìm và thêm nhiều nhất 2 cái. Cũng nhận link sản phẩm TikTok Shop dán vào chat. CreatOK không cho biểu đồ 7 ngày và CTR, nên máy ghi số đã bán mỗi ngày để tự tính mức tăng, từ ngày thứ hai mới có.

 Lệnh bán hàng bằng lời thường: "hôm nay làm 5 video bán hàng", "mỗi ngày tự làm 3 video", "dừng hết", "vì sao ít người xem". AI viết của tool tự chọn sản phẩm trong gian hàng, nghĩ ý chuyện, xếp giờ; hỏng thì đổi sản phẩm một lần; xong thì nhắn một tin tổng kết. Mã giới hạn tối đa 5 video một ngày, cách nhau ít nhất 1 tiếng. Sau khi đăng 20 giờ và 72 giờ, máy đọc lượt xem qua CreatOK (gói miễn phí 10 lượt đọc một ngày), mỗi sáng AI so video cao với video thấp, rút vài kinh nghiệm ngắn và đưa vào lời dặn của các video sau. Không có số thời gian xem nên lý do chỉ là phỏng đoán.

- `ban_hang.py` giữ sản phẩm và nối với hàng chờ của bot (VPS đọc giọng và chọn cảnh, máy Windows đang bật thì dựng hình giúp), `ban_hang_viet.py` viết lời, soát lời, chọn hình cho từng câu, tách nền, `ban_hang_dung.py` xếp hình và dựng video, `ban_hang_mem.py` là kiểu vẽ mềm, đổ bóng, nền và phụ đề của nó, `ban_hang_nguoi.py` là các nhân vật của kiểu đó, `ban_hang_vi.py` là trái cây, thảo mộc, con vật và cách nhận ra tên chúng trong lời, `ban_hang_hinh.py` là bộ hình tự vẽ bằng SVG (7 nhân vật, 97 đồ vật, 10 bối cảnh).
- Kiểu mặc định là **Truyện hài có vai**: `ban_hang_kich.py` là phần AI viết chuyện và làm đạo diễn (chọn dàn vai, bối cảnh, một trong 24 màn diễn cho từng đoạn lời, rồi máy vá chỗ thiếu), `ban_hang_truyen.py` là các màn diễn, góc máy, phụ đề từng cụm 1 đến 3 chữ, `ban_hang_truyen_ve.py` là nét vẽ (người, xe, đồ vật và sản phẩm có tay chân, 13 bối cảnh).
- `ban_hang_dien_vien.py` là dàn diễn viên: ghép tóc, áo, nước da, kính, mũ thành người mới cho từng video, nhớ 12 người gần nhất để không lặp lại. Sửa hình thì giữ nguyên người, trừ khi bạn dặn đổi.
- Lời truyện phải nghe là hiểu dù không nhìn hình: AI thử làm người nghe, chấm cả độ dễ hiểu lẫn độ buồn cười, chỗ nào mơ hồ hoặc nhạt thì viết lại tối đa hai lần. Cả bài một trò cười: gài ở đầu, trả ở cuối. Người trong hình theo đúng cách xưng hô trong lời.
- `ban_hang_xe_sac.py` vẽ xe máy, mở cốp, ngã tư có đèn đỏ, điện thoại đang sạc và cận cảnh cáp. Ảnh quảng cáo có chữ, chưa tách nền được thì sản phẩm là hình vẽ (cáp sạc) hoặc hộp hàng dán ảnh đó; ảnh gốc vẫn hiện nguyên tấm.
- Kiểu Truyện hài có hai **nét vẽ**, chọn ở mục Bán hàng: **Xóm Việt** (mặc định, `ban_hang_net_viet.py`, nền ở `assets/nen-viet`) và nét cũ. Cách vẽ mặt, dáng người và các nền (trừ tiệm điện thoại) lấy từ [hoat-hinh-2d-viet](https://github.com/lvhoang90/hoat-hinh-2d-viet) của Lương Việt Hoàng, giấy phép MIT, bản giấy phép ở `assets/nen-viet/LICENSE`. Không dùng nhân vật, tên hay logo của kênh đó.
- `ban_hang_bia.py` là khung tiêu đề của kiểu Truyện hài: dải tím, dòng trắng, dòng vàng in hoa và nhãn trắng nghiêng, hiện hơn một giây từ khung hình đầu tiên để làm ảnh bìa TikTok. AI viết chữ theo từng chuyện; sửa chữ hoặc tắt khung ở mục "Khung tiêu đề đầu video" trên thẻ sản phẩm.
- `ban_hang_boi_canh.py` là bối cảnh: thêm nơi chốn, và mỗi video một bộ màu tường, đồ đạc, dãy phố, nhớ 6 video gần nhất để không lặp nơi. `ban_hang_cu_chi.py` cho tay, thân, đầu của người làm theo chữ đang đọc.
- Video làm xong và Telegram đã nhận thì sản phẩm tự chuyển vào nhóm thu gọn **Đã làm xong** ở cuối danh sách, lấy lại hoặc xoá hẳn được. Không có gì tự xoá, và nhóm này không tính vào giới hạn 30 sản phẩm.
- Lời truyện hài viết qua nhiều lượt: AI nghĩ sáu ý chuyện, chấm điểm, viết hai bản từ hai ý cao nhất, chọn một bản, viết lại câu nhạt, rồi soát điều không có trong thông tin shop. Bước nào hỏng thì dùng kết quả của bước trước. Tool nhớ các chuyện đã kể để lần sau kể chuyện khác.
- AI chỉ được nói điều có trong thông tin bạn ghi; có thêm một bước soát lại. AI không đọc được chữ trên ảnh.
- Lần đầu tách nền máy tải thêm khoảng 170 MB (mô hình IS-Net trong bản phát hành của rembg). Tách nền giữ nguyên ảnh thật, không vẽ lại. Ảnh chụp màn hình điện thoại được tự cắt lấy phần ảnh sản phẩm trước khi tách nền. Ảnh nào tách hỏng (hàng trắng trên nền trắng) thì video dùng ảnh gốc trong khung.
- Không tốn tiền ảnh, trừ khi bật "Cho AI vẽ" (tối đa 3 hình một video, hình được giữ lại dùng sau).
- Trước khi dựng, `ban_hang_kich.soat` so từng cảnh với câu đang đọc: đúng nơi được gọi tên (cả trong xe khách), đúng đồ vật, áo, váy, mũ, túi, gối cổ thì nhân vật mặc hoặc đeo lên người, câu về túi, khoá, nắp thì soi gần chỗ đó. Sau đó `soat_ai` nhờ AI so lại một lần dựa trên bản kể bằng chữ của từng cảnh; bước này lỗi thì bỏ qua.
- `hoc_tiktok.py` viết lời theo cách làm của một video TikTok bán hàng khác: đọc link bằng yt-dlp hoặc nhận file người dùng gửi, nghe tiếng thành chữ ngay trên máy, AI rút ra trình tự, rồi viết lời mới. Người viết không thấy lời gốc, câu nào còn trùng thì viết lại.
- Video bán hàng chỉ đăng lên kênh TikTok bán hàng, kết nối riêng trong mục này qua Buffer (cùng khoá với kênh truyện cũng được, nhưng phải là kênh khác). Không lên YouTube, Facebook hay kênh truyện. Đăng qua Buffer không gắn được giỏ hàng: cần giỏ hàng thì tải video về rồi đăng trong TikTok.
- Thử với AI thật mà không gửi gì: workflow make-video, ô `thu_ban_hang`. Phông chữ trong video: Baloo 2 (giấy phép OFL, `fonts/Baloo2-OFL.txt`).

Có link TikTok Shop thì dán link (và dán nguyên phần mô tả nếu chép được): máy lấy tên, ảnh, lọc ra công dụng và cách dùng để bạn kiểm tra trước khi viết lời. TikTok thường chặn máy đọc phần mô tả; khi đó thêm ảnh mô tả ngay dưới ô mô tả (tối đa 10 ảnh, ảnh chụp màn hình hoặc ảnh shop thiết kế), máy tự đọc chữ trong ảnh (`doc_anh.py`: PP-OCRv6 dò dòng chữ, VietOCR đọc, chạy trên máy, lần đầu tải khoảng 155 MB; chưa tải được thì tạm dùng tesseract).

## Triển khai

```bash
pip install modal
modal setup          # đăng nhập Modal (chỉ lần đầu)
modal deploy app.py
```

Modal in ra URL dạng `https://<workspace>--story-2d-video-tool-web.modal.run`. Mở trên điện thoại, nhập chủ đề, chọn bối cảnh + giọng đọc, điền key (lưu trong `localStorage` của trình duyệt) rồi bấm **Tạo video**. Có thể đóng trang ngay, video sẽ được gửi về Telegram khi xong (khoảng 1–3 phút); nếu lỗi, bot cũng gửi thông báo lỗi.

Các key cần nhập trên giao diện: `DEEPSEEK_API_KEY`, `Base URL` (mặc định `https://api.deepseek.com`), `Model name` (mặc định `deepseek-flash`), `TELEGRAM_BOT_TOKEN`, `TELEGRAM_CHAT_ID`.

## Triển khai chỉ bằng điện thoại (GitHub Actions)

1. Vào modal.com → đăng nhập → Settings → API Tokens → New Token, chép `Token ID` và `Token Secret`.
2. Trên GitHub repo: Settings → Secrets and variables → Actions → New repository secret, tạo `MODAL_TOKEN_ID` và `MODAL_TOKEN_SECRET`.
3. Tab Actions → **Deploy to Modal** → Run workflow. Mỗi lần push code cũng tự deploy lại.
4. Mở lần chạy vừa xong, link web hiện ở phần Summary (dòng `Link web: ...`).

## Ảnh AI & Giọng AI (tuỳ chọn, tốn phí)

Mở mục "Ảnh AI & Giọng AI" trên giao diện:
- **Ảnh AI**: key API chuẩn OpenAI (`/v1/images/generations`), model mặc định `gpt-image-1` (rẻ hơn: `gpt-image-1-mini`). Mỗi cảnh 1 ảnh dọc, nhân vật giữ ngoại hình nhờ mô tả cố định; chọn Hoạt hình 2D / Anime / Ảnh thật. Thiếu key hoặc lỗi thì dùng hình tự vẽ.
- **Giọng AI**: ElevenLabs (voice ID, model `eleven_multilingual_v2`, có mốc thời gian từng chữ) hoặc API giọng chuẩn OpenAI (`gpt-4o-mini-tts`, giọng đổi theo cảm xúc). Hoặc **OmniVoice** (mã nguồn mở, engine mặc định của VoiceStudio) chạy trên GPU T4 của Modal, không cần key; giọng mẫu riêng đặt ở `/assets/voices/female.wav` + `female.txt` (hoặc `male.*`). Trọng số OmniVoice chỉ cho phép dùng phi thương mại. Lỗi thì tự quay về edge-tts. Lỗi sẽ được báo qua Telegram.

## Nhân vật & nền AI bằng TopAPI (topapi.tech)

Mở mục "Nhân vật & nền AI (TopAPI)" trên giao diện, dán key `pk_...` rồi bấm "Kiểm tra key TopAPI" (key được lưu trên máy chủ như các key khác).
- **Nhân vật**: nhập tên, giới tính, tuổi, ngoại hình rồi bấm "Tạo nhân vật". Khi làm video, tool chỉ vẽ những tư thế video đó cần, video sau cần thêm thì vẽ bổ sung. Tạo từ giao diện thì vẽ sẵn cả bộ tư thế (đứng, nói, tức, sốc, buồn, ngồi, đi, gõ máy tính, mệt bên máy tính, gọi điện, ghi chép, ăn, nằm) theo phong cách hoạt hình 2D phẳng viền đen dày, giữ cùng khuôn mặt nhờ ảnh tham chiếu, tách nền rồi lưu lại. Lần sau chỉ cần bấm chọn nhân vật (tối đa 3, chọn trước là nhân vật chính); AI viết kịch bản sẽ dùng đúng tên đó. Nhân vật thiếu có thể được tự tạo và lưu lại.
- **Nền**: chế độ "2D phẳng (TopAPI)" vẽ nền cùng phong cách, lưu trong `/assets/bg_tp`, mỗi địa điểm tối đa 6 nền rồi dùng lại.
- Model: Banana 2 (`gemini-3.1-flash-image`) khi TopAPI đang mở, không thì tự chuyển sang ChatGPT Image 2.6.
- Đồng hồ (`time_label` dạng `08:58 SÁNG`), biển (`TẦNG 14`) và phụ đề do tool tự vẽ, AI không vẽ chữ.
- Chạy thử: Actions → Deploy to Modal → Run workflow, ô "Chạy thử TopAPI" gõ `yes`: tạo nhân vật mẫu Minh + Sếp và gửi video ngắn về Telegram.

## Kịch bản JSON tự viết

Dán JSON vào ô Chủ đề thì tool dùng luôn, không gọi AI viết kịch bản. Mỗi cảnh: `voice_text`, `emotion` (normal/angry/shock/sad), `speaker` (`narrator` hoặc tên nhân vật), `cast` (tối đa 3 nhân vật), `location` (xuong_may / mam_com / van_phong / phong_tro / ngoai_duong / truong_hoc / benh_vien / que / nha_hang / quan_cafe / biet_thu / cho / cung_dien / lang_co / rung / nha_hoang), `overlay_text`, `time_label`, `background` (mô tả nền bằng tiếng Anh), `poses` (tư thế từng nhân vật: `{"Lan": "sit"}`, giá trị stand / sit / lie / walk / write / eat / phone = đứng / ngồi / nằm / đi bộ / ngồi ghi chép / ăn cơm / gọi điện), `actions` (`[{"who": "Lan", "at": "ngồi xuống", "pose": "sit"}]`: đọc tới cụm từ đó thì nhân vật đổi hành động). Không ghi thì tool tự tìm hành động trong lời kể và làm đúng lúc đọc tới chữ đó. `events` (`[{"at": "gõ cửa", "type": "knock"}]`, loại: knock / ring / message / doorbell / slap / bang / slam / shatter / thunder / rain / money / steps / scream / laugh: đọc tới đó thì hiện hình + phát tiếng; không ghi thì tool tự tìm trong lời kể). Ở ngoài cùng có thể ghi `genre`: hien_dai / co_trang (nhân vật mặc áo cổ, búi tóc) / kinh_di (cảnh tối, lạnh màu). Danh sách `characters`: `name`, `gender` (male/female), `age`. Mỗi nhân vật có giọng riêng (giọng Edge), người nói được nhép miệng và máy quay đẩy vào.

## Ảnh PNG tùy chỉnh (Modal Volume)

Volume tên `story-2d-assets`, được gắn vào worker tại `/assets`. Nếu chưa có ảnh, tool tự vẽ nhân vật 2D tối giản và bối cảnh mặc định.

```
/assets/
├── bg/                  # ảnh nền, tự cắt vừa 1080x1920
│   ├── xuong_may.png    # Xưởng may
│   ├── mam_com.png      # Mâm cơm gia đình
│   └── van_phong.png    # Văn phòng
└── chars/               # nhân vật PNG nền trong suốt, theo cảm xúc
    ├── normal.png       # bắt buộc nếu muốn dùng ảnh riêng (dùng làm dự phòng)
    ├── angry.png
    ├── shock.png
    └── sad.png
/assets/logo/            # (tuỳ chọn) logo gửi qua bot, dùng thay logo-kenh.png
/assets/music/           # (tuỳ chọn) nhạc nền .mp3, tự trộn nhỏ dưới giọng đọc
```

Tải ảnh lên:

```bash
modal volume put story-2d-assets ./xuong_may.png /bg/xuong_may.png
modal volume put story-2d-assets ./normal.png /chars/normal.png
modal volume ls story-2d-assets /
```

## Ghi chú

- Video có camera zoom/lia, nhân vật thở, chớp mắt, nhép miệng theo lời; chữ nổi bật nảy lên; phụ đề sáng từng chữ theo giọng đọc; giọng edge-tts đổi tốc độ/cao độ theo cảm xúc.

- Endpoint: `GET /` (giao diện), `POST /create` (gọi worker bằng `.spawn()`, trả về `job_id` ngay), `GET /health`.
- Xem log job: `modal app logs story-2d-video-tool`.
- Telegram Bot API giới hạn file gửi 50MB; video 60–90 giây thường chỉ vài MB.
- URL web là công khai: ai có link đều gửi được yêu cầu (dùng key của chính họ).
