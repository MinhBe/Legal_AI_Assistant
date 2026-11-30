# Chuyển cấp UI-DISC-001 về Lead

Dev đã làm lại 2 lần (giới hạn của harness). Reviewer vòng 3 vẫn kết luận CHANGES, nhưng chỉ còn lỗi nhận định ở vài dòng; mọi đường dẫn và số dòng đã đúng.
Bạn là Lead. Việc của bạn:
1. Đọc `contracts/UI-DISC-001.md` và nhận xét Reviewer vòng 3 bên dưới.
2. Tự kiểm từng điểm Reviewer nêu (mở đúng file:dòng). Điểm nào Reviewer đúng thì sửa trực tiếp trong `docs/ba/gap-UI-DISC-001.md` (bạn được ghi trong docs/); điểm nào Reviewer sai thì ghi lý do.
3. Tạo đúng một commit: `docs(ba): gap list UI-DISC-001, Lead sửa sau chuyển cấp`. Không push.
4. Kết luận ngắn: bảng gap đã đủ tin cậy để chia contract UI-001…UI-007 chưa; nếu chưa, còn thiếu gì.

## Nhận xét Reviewer vòng 3
**CHANGES** — commit `2ebab4b`.

- **Oracle 1, 2, 4 đạt:** cả 3 commit Dev chỉ đổi `docs/ba/gap-UI-DISC-001.md`; bảng đủ 30 FR, trạng thái hợp lệ; cả 4 dòng `CÓ` đều có dẫn chứng.
- Đã đối chiếu lại cả 9 mục vòng 2. Các đường dẫn và vị trí đã sửa khớp; FR-015 đã phân biệt ngày tra cứu với ngày hiệu lực của nguồn trích dẫn.
- **Oracle 3 không đạt.** Kiểm thêm FR-010, 017, 020, 023, 025; còn 3 lỗi:
  - **FR-017:** `frontend/components/chat/Composer.tsx:76–78` chỉ báo lỗi chung, không chứng minh có trạng thái riêng cho `denied` và `unavailable`.
  - **FR-023:** “Frontend không có UI phiên bản” sai: `frontend/app/soan-thao/page.tsx:172–182` có lịch sử phiên bản và nhãn bản khóa. Phần thiếu là bản nháp tài liệu, không phải UI phiên bản mẫu.
  - **FR-025:** `backend/app/auth/deps.py:35–46` chặn **API** khi bật kiểm tra quyền, không chặn URL trang. Ví dụ, `/graph` dùng `RequirePerm` tại `frontend/app/graph/page.tsx:35–40`.

Ngoài ra, mục rủi ro 4 ghi upload “chỉ có UI”, nhưng `backend/app/intake/routes.py:101–122` đã nhận tệp, kiểm tra giới hạn và chạy ASR.

Không sửa file.
