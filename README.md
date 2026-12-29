# Meme Studio (V1)

Yêu cầu: Python 3.11+, FFmpeg và ffprobe (trong PATH hoặc đặt trong `.env`).

```bash
python -m venv .venv
.venv\Scripts\activate
pip install -r requirements.txt
copy .env.example .env
python app.py
```

Luồng: Channel Setup → Ideas (tạo ý tưởng) → tạo kịch bản → Scripts & Assets (sửa, chọn ảnh/audio, duyệt) → Render & Export (render, xem trước, duyệt, xuất gói).

## V2 – AI Automation

Sau khi duyệt kịch bản, tab **Job Queue** → "Tạo batch 5 video" sẽ tự chạy nền: tạo ảnh cho từng cảnh, tạo giọng đọc (mỗi nhân vật một giọng), tạo clip zoom chậm, rồi render MP4 có phụ đề. Mỗi job thử tối đa 3 lần, chờ 10s rồi 20s giữa các lần. Asset đã tạo được giữ lại, nên retry chỉ làm phần còn thiếu. Sau khi job xong, video nằm ở trạng thái chờ duyệt trong tab Render & Export.

Cảnh đã có ảnh hoặc audio (import tay ở V1) sẽ không bị tạo lại. Clip chuyển động là hiệu ứng zoom bằng FFmpeg, chưa phải text-to-video. Muốn dùng dịch vụ video AI, thêm một `VideoProvider` mới trong `src/providers/video_provider.py`.

## V3 – Social Media Manager

Tab **Publish Center**: kết nối tài khoản bằng OAuth, chọn video đã duyệt, lên lịch hoặc đăng ngay. Tab **Analytics**: số liệu theo series, bài tốt nhất và đề xuất ý tưởng dựa trên hiệu suất.

Chuẩn bị:
1. **TikTok**: tạo app tại developers.tiktok.com, bật Login Kit và Content Posting API, thêm `http://localhost:8765/callback/tiktok` vào Redirect URI, điền `TIKTOK_CLIENT_KEY/SECRET`. App chưa qua audit của TikTok chỉ đăng được chế độ riêng tư (`SELF_ONLY`) và tài khoản phải để riêng tư. Muốn đăng công khai phải gửi app đi duyệt.
2. **Instagram**: cần tài khoản Business/Creator liên kết với một Facebook Page, một Meta app có quyền `instagram_content_publish`, và `http://localhost:8765/callback/instagram` trong Valid OAuth Redirect URIs. Quyền đầy đủ cho người dùng ngoài team cần App Review. Chỉ đăng Reels.
3. Điền khóa vào `.env`, mở Publish Center, bấm Kết nối.

Cách hoạt động:
- Chỉ video ở trạng thái đã duyệt mới đăng được. Mỗi lần lên lịch có hộp thoại xác nhận.
- Lịch đăng chỉ chạy khi app đang mở. Tắt app thì bài đến hạn sẽ được đăng khi mở lại.
- Token được mã hóa bằng khóa lưu trong kho bí mật của hệ điều hành (keyring).
- Lỗi mạng khi bắt đầu đăng được thử lại tối đa 3 lần. Sau khi nền tảng đã nhận video, hoặc khi app bị tắt giữa lúc đăng, bài chuyển sang FAILED và không tự thử lại, để tránh đăng trùng.
- Chưa có quyền API: dùng gói xuất ở tab Render & Export, đăng tay, rồi bấm "Ghi nhận đăng thủ công" và nhập URL.
- Bài gắn nhãn nội dung AI mặc định (`AI_CONTENT_LABEL`).
- Số liệu được đồng bộ mỗi 6 giờ hoặc bấm tay. Chỉ lưu chỉ số API trả về. Bài đăng thủ công cần nhập số liệu tay.

## Web app
Bản chạy trên trình duyệt, dùng chung database, services và hàng đợi job với bản desktop. Không cần PySide6.
```bash
pip install -r requirements-web.txt
python web_app.py
```
Mở http://127.0.0.1:8000. Có các trang Dashboard, Channel Setup, Ideas, Scripts & Render (sửa kịch bản, duyệt, tạo video, xem trước, duyệt/từ chối, xuất gói) và Job Queue. Publish Center và Analytics vẫn chỉ có ở bản desktop.
Web app chỉ nghe trên localhost vì chưa có đăng nhập. Không nên chạy đồng thời với bản desktop, vì mỗi bản có job runner riêng và có thể nhận cùng một job.

Không có `LLM_API_KEY` thì app dùng dữ liệu mẫu offline. Cảnh không có ảnh dùng nền màu thương hiệu, cảnh không có audio để im lặng.
