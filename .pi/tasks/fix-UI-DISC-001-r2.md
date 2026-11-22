# Vòng sửa 2 (lần làm lại cuối) — UI-DISC-001 (Dev)

Reviewer vòng 2 vẫn kết luận CHANGES. Đây là lần làm lại thứ 2, cũng là lần cuối trước khi chuyển về Lead.
Chỉ sửa `docs/ba/gap-UI-DISC-001.md`. Bỏ qua phần Oracle 1 về file `.pi/` và `docs/design/chi-phi.csv`: đó là file của harness, không phải lỗi của bạn.

Quy tắc bắt buộc cho MỌI dòng của bảng (không chỉ các dòng Reviewer nêu):
1. Trước khi ghi một `file:dòng`, chạy `ls <file>` để chắc file tồn tại, rồi `read` file đó với offset/limit quanh dòng đó và thấy đúng nội dung.
2. Đường dẫn backend luôn bắt đầu bằng `backend/app/` (không có `backend/main.py`, `backend/amend/`).
3. Không chứng minh được thì ghi UNKNOWN, không đoán.
Xong tạo đúng một commit: `docs(ba): gap list UI-DISC-001, sửa theo review vòng 2`. Không push.

## Nhận xét của Reviewer vòng 2
**CHANGES**

Đã chạy lại 4 bước Oracle trên `836f5ba`. **Oracle 1 không đạt ở cấp nhánh:** ngoài file gap và các file có trước khi giao việc, `main...HEAD` còn đổi cấu hình `.pi`, các file review và `docs/design/chi-phi.csv`. Riêng `836f5ba` chỉ sửa file gap. **Oracle 2 và 4 đạt về hình thức:** đủ 30 FR, trạng thái hợp lệ, cả 5 dòng `CÓ` đều có `file:dòng`.

**Lỗi vòng trước chưa sửa hết:**
- **FR-015:** đã sửa dòng route, nhưng `backend/amend/store.py` không tồn tại; đúng là `backend/app/amend/store.py:88`. Badge hiển thị ngày tra cứu `asOf`, không chứng minh UI hiển thị ngày hiệu lực của nguồn được trích dẫn.
- **FR-019:** ô sửa transcript ở `frontend/components/voice/VoiceIntake.tsx:215–217` là đúng; bước `review` ở `226–260` chỉ chọn phần làm mờ, không sửa trực tiếp transcript.
- **FR-026:** đã hạ đúng xuống `MỘT PHẦN`, nhưng `logout()` ở `frontend/lib/auth.tsx:70–73`, không phải `63–68`.
- **FR-029:** dòng warm-up đã đúng; thông báo micro ở `frontend/components/chat/Composer.tsx:55`, không phải `:75`.

**Oracle 3 không đạt:** mẫu ngẫu nhiên thêm gồm FR-008, 009, 014, 018, 028. FR-008 vẫn dẫn `backend/main.py` không tồn tại; FR-009 bỏ sót `.shell` ở `frontend/app/globals.css:125`; FR-014 dẫn các link ở `frontend/components/Chat.tsx:33–40` thay vì `:51–57`; FR-018 dẫn sai vị trí kéo-thả ở cả hai component; FR-028 thiếu số dòng cho CSS responsive (`:535`, `:547`) và trạng thái sidebar (`Chat.tsx:25`).

Không sửa file.
