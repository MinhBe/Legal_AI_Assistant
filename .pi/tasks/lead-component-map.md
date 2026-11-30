Bạn là Lead. Đọc `docs/ba/ke-hoach-giai-doan.md` (bắt buộc theo), `docs/ba/LawVN_BA_UIUX_V5_5_Handoff.md`, và cấu trúc `docs/ba/LawVN_UIUX_Demo.html` (file lớn: dùng rg/grep tìm id, class, hàm, đừng đọc hết một lượt). Xem `frontend/` hiện có (components, lib, app) và các contract trong `contracts/`.

Viết `docs/ba/component-map.md`, ngắn gọn, dạng bảng:
1. Cây component đề xuất (thư mục, tên, props chính, phần V5.5 tương ứng: id/class trong HTML).
2. Design token: danh sách biến cần trích từ V5.5, đặt ở đâu.
3. Lớp dữ liệu `frontend/lib/data/`: interface TypeScript (Case, Assignee, Template, Trace, Flow…) theo mục 10, 11; mock store và event.
4. Ghép với tính năng đã có: bảng "component V5.5 → code hiện có tái dùng (file:dòng) → việc giai đoạn 2".
5. Đánh giá contract UI-001a/b/c, UI-002a/b: giữ, sửa hay SUPERSEDED, lý do một dòng.
6. Danh sách contract giai đoạn 1 theo thứ tự (ID, mục tiêu, file chạm tới ≤5, AC liên quan).
Mỗi trích dẫn file:dòng phải đúng; chạy `python C:/Users/Admin/Documents/pi-dev/tools/check-citations.py --repo . docs/ba/component-map.md` cho tới khi sạch. Rồi commit đúng một commit `docs(ui): bản đồ component V5.5`. Không push. Không sửa code.
