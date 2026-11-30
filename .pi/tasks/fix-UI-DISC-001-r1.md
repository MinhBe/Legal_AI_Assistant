# Vòng sửa 1 — UI-DISC-001 (Dev)

Reviewer kết luận CHANGES. Sửa đúng các lỗi dưới đây trong `docs/ba/gap-UI-DISC-001.md`, không sửa file khác.
Với mỗi dẫn chứng bạn ghi: mở đúng file và dòng đó bằng `read` (có offset/limit) để xác nhận trước khi ghi. Không có file/dòng thật thì ghi UNKNOWN.
Rà lại thêm toàn bộ các dòng còn lại theo cùng cách (đường dẫn phải tồn tại, số dòng phải nằm trong file).
Xong tạo đúng một commit: `docs(ba): gap list UI-DISC-001, sửa theo review vòng 1`. Không push.

## Nhận xét của Reviewer
**CHANGES**

Đã tự chạy 4 bước Oracle:
- **1 đạt:** commit chỉ thêm `docs/ba/gap-UI-DISC-001.md`; các file khác đã có ở commit cha.
- **2 đạt:** đủ FR-001…FR-030, trạng thái hợp lệ.
- **3 không đạt:** kiểm ngẫu nhiên FR-004, FR-015, FR-016, FR-019, FR-029; có dẫn chứng sai.
- **4 đạt về hình thức:** cả 6 dòng `CÓ` đều chứa ít nhất một `file:dòng`.

**Lỗi đã đối chiếu trực tiếp:**
1. **FR-029** — `docs/ba/gap-UI-DISC-001.md:41`: `backend/main.py` không tồn tại; warm-up thực ở `backend/app/main.py:46`. Thông báo khởi động micro nằm tại `frontend/components/chat/Composer.tsx:55`, không phải `VoiceIntake.tsx:108`.
2. **FR-019** — `docs/ba/gap-UI-DISC-001.md:31`: dẫn đoạn review `285–350` vượt cuối file (`VoiceIntake.tsx` chỉ 343 dòng). Ô sửa transcript thực ở `frontend/components/voice/VoiceIntake.tsx:215–217`; bước review ở `226–260`.
3. **FR-015** — `docs/ba/gap-UI-DISC-001.md:27`: `backend/app/api/routes.py:96` là `get_law`, không phải `law_as_of_route` (thực ở dòng **217**). Bằng chứng frontend thiếu số dòng; cần dẫn đúng `frontend/components/chat/AnswerParts.tsx:224–267` và phần hiệu lực liên quan.
4. **FR-026** — `docs/ba/gap-UI-DISC-001.md:38`: ghi `CÓ` nhưng chưa chứng minh tiêu chí “token cũ không dùng lại được” của FR. `frontend/lib/auth.tsx:70–73` chỉ xóa token phía client; chính bảng vẫn ghi cần xác minh revocation. Phải hạ xuống `MỘT PHẦN` hoặc bổ sung bằng chứng vô hiệu hóa phía server.

Không sửa file.
