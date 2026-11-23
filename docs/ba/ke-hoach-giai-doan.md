# Kế hoạch nâng cấp giao diện LawVN (Minh chốt 23/11/2026, cập nhật V5.5)

## Chuẩn giao diện đã chốt (Minh 23/11, 12:26)
- Bản hình ảnh và hành vi: `docs/ba/LawVN_UIUX_Demo.html` (V5.5). Giữ nguyên bố cục, design token, onboarding, sidebar, các trang theo vai và flow viewer 2.5D. Không dựng lại theo ý khác.
- Đặc tả: `docs/ba/LawVN_BA_UIUX_V5_5_Handoff.md` (AC-01 đến AC-30, mục 10 mock data, mục 11 state và event, mục 13 P0/P1/P2, Phụ lục B).
- Thay thế mọi chuẩn cũ: `lawvn_uiux_trai_nghiem.html`, `phan-tich-uiux-mong-muon.md`, `LawVN_BA_Reverse_Engineering_UX_Requirements_v1.0.md`, `quyet-dinh-PO.md` chỉ còn để tham khảo. Contract UI-002a, UI-002b viết theo chuẩn cũ: Lead đánh giá lại, phần nào lệch V5.5 thì đánh dấu SUPERSEDED.

## Khoá 100% (Minh 23/11, 13:20)
V5.5 đã khoá, hạn chế thay đổi. Chuyển sang React là **chép trung thành**: giữ nguyên markup, class, CSS, microcopy, màu, khoảng cách, animation của `LawVN_UIUX_Demo.html`; chỉ tách thành component và thay dữ liệu cứng bằng mock store. Không tự thiết kế lại, không đổi chữ, không thêm hiệu ứng. Reviewer so với file gốc ở cùng kích thước màn hình; lệch hình ảnh là REJECT. Bản gốc xem được tại `/v55.html` của bản preview.

## Yêu cầu của Minh: đóng gói component để scale và ghép với tính năng đã có
- Tách V5.5 thành component React/TypeScript trong app Next.js hiện có (`frontend/`), nhánh `ui-upgrade`. Không nhúng nguyên file HTML hay iframe.
- Thư mục gợi ý: `frontend/components/ui/` (nút, badge, card, modal, toast, dropzone: không biết gì về nghiệp vụ), `frontend/components/shell/` (AppShell, Sidebar, RoleSwitcher, ThemeToggle, MobileDrawer), `frontend/components/onboarding/`, `frontend/components/workspace/<vai>/`, `frontend/components/flow/` (FlowViewer 2.5D, Timeline, EvidencePanel). Linh kiện dùng chung theo mục 13 P1: `RoleSwitcher`, `CaseList`, `StatusBadge`, `FlowViewer`, `Timeline`, `EvidencePanel`, `SourceReference`.
- Design token V5.5 thành CSS variables một nơi duy nhất (sáng/tối), component chỉ dùng token.
- Dữ liệu đi qua một lớp duy nhất `frontend/lib/data/` có interface theo mục 10 và 11 của handoff. Giai đoạn 1 cài bằng mock store (`frontend/lib/data/mock/`); giai đoạn 2 cài bằng API thật mà không sửa component.
- Ghép với tính năng đã triển khai: component màn Chat, tra cứu, giọng nói, file, đồ thị dùng lại logic sẵn có (`frontend/components/chat`, `voice`, `graph`, `help`, `lib/`) qua lớp data/adapter, không viết lại logic gọi backend. Nút nào chưa nối API phải hiện "Chưa tích hợp" (AC-29).
- Persona chỉ đổi giao diện, không cấp quyền thật (AC-30, R-01).

## Giai đoạn 1 — Chốt UI/UX (đang làm)
Thứ tự:
1. Bản đồ component: `docs/ba/component-map.md` (đã xong, 93ef86c). Contract tiếp theo viết đúng thứ tự và giới hạn file ở mục 6 của bản đồ; UI-002a, UI-002b đã SUPERSEDED (mục 5).
2. Token + shell + RoleSwitcher + theme + responsive.
3. Onboarding ONB-01..05 (AC-01..06).
4. Workspace bốn vai với mock store chung (AC-07..13, AC-22..27).
5. Flow viewer 2.5D "Hiểu hệ thống" (AC-14..21).
6. Trạng thái tương tác, nhãn demo (AC-28..30), test theo AC.
Đầu ra: UI/UX thao tác được bằng dữ liệu mẫu, đạt mục 15 Definition of Done. Minh duyệt xong mới coi là chốt.

## Giai đoạn 2 — Tích hợp (sau khi chốt UI)
Theo mục 13 P2: Chat/RAG có trích dẫn và hiệu lực; ASR real-time và file âm thanh; PDF/DOCX, OCR, editor, diff, phiên bản; agentic có duyệt người; kho luật, template, theo dõi; trace/eval; phân quyền backend, bảo mật, lưu trữ; kiểm thử toàn luồng. Các chức năng này vẫn trong phạm vi dự án.
