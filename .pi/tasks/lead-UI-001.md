# Lead: viết contract cho UI-001 (design tokens + app shell)

Bạn là Lead. Không sửa code sản phẩm; chỉ viết file trong `contracts/`.

Đọc (theo đoạn, grep trước):
- `docs/ba/quyet-dinh-PO.md` (quyết định PO và thứ tự làm, bắt buộc theo).
- `docs/ba/gap-UI-DISC-001.md` (hiện trạng từng FR, có file:dòng).
- `docs/ba/LawVN_BA_Reverse_Engineering_UX_Requirements_v1.0.md`: mục 6 (App shell và design system), 24.8 (Empty/Loading/Error), và các FR-009, FR-010, FR-028, FR-029.
- `contracts/TEMPLATE.md` (mẫu bắt buộc), `contracts/UI-DISC-001.md` (ví dụ đã chạy).

Việc:
1. Chia phần "design tokens + app shell + màn hình chờ máy chủ thức" thành 1–3 contract nhỏ, mỗi contract sửa tối đa 5 file, làm được bởi model yếu trong ≤ 60 request. Đặt tên `contracts/UI-001a.md`, `UI-001b.md`… theo mẫu.
2. Mỗi contract phải có oracle chạy được trên máy này: trong `frontend/` có `npx tsc --noEmit -p .` và `npx next build` (đã cài node_modules); thêm kiểm bằng grep/script cụ thể cho từng yêu cầu (ví dụ token CSS tồn tại, breakpoint 375/768/1440 có trong CSS). Không yêu cầu công cụ chưa cài.
3. Giữ nguyên hành vi hiện có (chat, mic, upload, phân quyền); thay đổi nằm sau cờ hoặc tương thích ngược. Không đụng `backend/`.
4. Ghi ở đầu mỗi contract: FR liên quan, quyết định PO liên quan.
5. Tạo đúng một commit `docs(contracts): UI-001 split into small contracts`. Không push.
Cuối cùng trả lời ngắn: danh sách contract, thứ tự chạy, rủi ro.
