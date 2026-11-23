# Kế hoạch nâng cấp giao diện LawVN (Minh chốt 23/11/2026)

Chuẩn giao diện: prototype `docs/ba/lawvn_uiux_trai_nghiem.html` (bộ 6 ảnh Minh đã duyệt) và bản phân tích `docs/ba/phan-tich-uiux-mong-muon.md`.
Tài liệu BA cũ (`LawVN_BA_Reverse_Engineering_UX_Requirements_v1.0.md`, `quyet-dinh-PO.md`) chỉ để tham khảo; chỗ nào khác prototype thì theo prototype.

## Giai đoạn 1 — Chốt UI/UX trước (đang làm)
Hoàn thiện toàn bộ giao diện theo prototype, chạy được với **dữ liệu mẫu** (không gọi backend):
- Onboarding: Chào mừng → Chọn vai trò → Ngôn ngữ → Chọn tính năng hướng dẫn → Khởi tạo → Workspace.
- Workspace tối giản phong cách ChatGPT, sáng/tối.
- Sidebar thu gọn, mở rộng; menu chuyển vai trò ở góc dưới bên trái.
- Giao diện riêng cho khách, luật sư, quản lý, lập trình viên.
- Chat, Tra cứu, Kiểm tra hợp đồng, Soạn văn bản và các công cụ khác.
- Responsive trên PC, tablet, mobile.
- Trạng thái tương tác: hover, click, loading, thông báo, chuyển màn hình, kéo thả file.
Đầu ra: một bản UI/UX hoàn chỉnh, thao tác và kiểm tra được các luồng bằng dữ liệu mẫu. Minh duyệt xong mới coi là chốt.

Nguyên tắc kỹ thuật cho giai đoạn 1 (Claude đề xuất):
- Làm ngay trong app Next.js hiện có (`frontend/`), nhánh `ui-upgrade`. Dữ liệu mẫu đặt sau một lớp `frontend/lib/mock/` có cùng hình dạng với API thật, để giai đoạn 2 chỉ thay lớp này.
- Persona ở giai đoạn 1 chỉ đổi giao diện, không cấp quyền thật.
- Giữ phần đã làm còn dùng được (token thiết kế UI-001a, khung thích ứng UI-001b); bỏ phần lệch prototype.
- Các câu hỏi ở mục 6 của bản phân tích: ở giai đoạn 1 chọn theo prototype và dữ liệu mẫu; phần nào cần backend thì để giai đoạn 2.

## Giai đoạn 2 — Tích hợp và hoàn thiện chức năng (sau khi chốt UI)
Kết nối API/backend LawVN hiện có; ghi âm và chuyển giọng nói real-time, xử lý file âm thanh; tra cứu theo ngày hiệu lực có trích dẫn; PDF/DOCX, sửa tài liệu bằng AI, lưu bản nháp; đa ngôn ngữ, công cụ tính, theo dõi văn bản mới; phân quyền thật, bảo mật, lưu trữ; kiểm thử toàn luồng frontend–backend.
Các chức năng này vẫn trong phạm vi dự án, không bị loại hay để vô thời hạn.
