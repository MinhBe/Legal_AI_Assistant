# LawVN — Knowledge Graph UI/UX Color Specification (Minh, 1.0, 2026-11-23)

> **Minh 23/11, 14:53:** Graph chỉ hiện trong điều hướng Admin và Developer (Khách/Luật sư không thấy), không cổng đăng nhập trong giai đoạn demo.
>
> **Minh 23/11, 14:32 (đã thay):** giai đoạn demo KHÔNG giới hạn quyền xem graph: mọi vai và khách công khai đều mở được, không ẩn theo vai, không cổng đăng nhập. Ranh giới nội bộ (Graph chỉ Admin/Developer, xác thực server) để khi scale up mới làm.

## 1. Mục tiêu
- Chỉ thay ngôn ngữ thị giác, theme, phân cấp và hành vi trình bày. KHÔNG đổi tập node, cạnh, thuật toán bố cục, luật nghiệp vụ, số node/edge.
- Graph là công cụ chuyên sâu: canvas mặc định tối graphite, điểm nhấn emerald; có bản sáng.
- 847/847 nodes · 1401/1401 edges: phân biệt được loại node ở toàn cảnh và khi zoom.
- Graph nội bộ chỉ cho Admin/Developer. Bản demo tĩnh công khai: gắn nhãn "Dữ liệu demo (bản chụp)".

## 2. Palette Graphite + Emerald
Tối (mặc định): --kg-bg #121815; --kg-panel #1B241F; --kg-panel-hover #27342C; --kg-border #344239; --kg-text #F0F3F0; --kg-muted #A3AEA6; --kg-accent #5CB88A; --kg-accent-strong #79D7A5; --kg-grid #718477 (opacity 4–6%); --kg-warning #D2A464; --kg-error #CB8177.
Sáng: --kg-bg #F7F9F7; --kg-panel #FFFFFF; --kg-panel-hover #EBF2ED; --kg-border #D9E3DC; --kg-text #18221C; --kg-muted #637269; --kg-accent #2F6B53; --kg-accent-strong #23543F; --kg-grid #83978A (5%); --kg-warning #9D7033; --kg-error #A14D47.
Không dùng: vàng neon, hồng neon, cyan phát sáng toàn bản đồ, gradient bão hòa, glow quanh mọi node.

Màu loại node (chỉ cho loại dữ liệu): Văn bản (document) #BBC8BE; Chương (chapter) #A8A0BD; Điều (article) #82A9C4; Khoản (clause) #65B79A; Điểm (point) #D2AD73.
Ưu tiên node fill trung tính + viền/điểm nhận diện theo type, không tô cả node màu bão hòa. Node chọn: viền/halo emerald rõ, không đổi màu type. Không dùng màu làm tín hiệu duy nhất: luôn có tên/tooltip/bộ lọc type. Không đảo màu type giữa các góc nhìn.

## 3. Cạnh
chứa (contains) #708077 liền mảnh, opacity 0.22–0.35 toàn cảnh. dẫn chiếu (references) #62B998, sáng lên khi chọn. sửa đổi (reworded/tightened) #D0A365, mũi tên, chỉ nổi cạnh liên quan khi hover. thay thế (replaces/superseded_by) #AC9ABC nét đứt. kế tiếp (sibling) #93A09A liền mảnh, ưu tiên thấp.
Mặc định mọi cạnh mờ; chỉ cạnh kề node hover/selected và đường truy vết lên opacity 0.8–1.0.

## 4. Bố cục
1. Topbar: "Đồ thị tri thức", bộ lọc lĩnh vực "Lao động", số node/edge, nút theme.
2. Canvas trái ~70–75%: pan/zoom tự do (không khoá zoom).
3. Inspector phải ~25–30%, thu gọn được, chữ dễ đọc. Chưa chọn node: tổng quan + chú giải 5 loại node và các quan hệ. Chọn node: title, loại, nguồn, quan hệ kề, hiệu lực (nếu có), thao tác theo vai.
4. Trạng thái: "Không tìm thấy node", "Đang tải đồ thị", "Không thể truy xuất dữ liệu"; không bịa số liệu khi lỗi.

## 5. Tương tác
Hover: tăng radius/halo nhẹ (không nở 20%), làm mờ node không liên quan, tooltip gần con trỏ. Click: khoá chọn, mở inspector, nổi cạnh liên quan; click nền bỏ chọn. Double-click/nút trong inspector: mở láng giềng nếu đã có. Search theo Điều, Khoản, từ khoá, mã tài liệu; chọn kết quả thì camera focus node. Filter: group-by Chương, type, lĩnh vực. Fit khi khởi tạo nhưng giữ zoom/pan; không ép auto-fit liên tục. prefers-reduced-motion giảm animation.

## 6. Admin / Developer
Cùng node_id, inspector khác: Admin ưu tiên trạng thái duyệt, nguồn, phiên bản, lỗi metadata, người chịu trách nhiệm, lịch sử. Developer ưu tiên trace_id, doc_id, node_id, score, rank, timestamp, index/model/prompt version, raw vs reranked. Trường chưa có dữ liệu thì ghi "chưa có dữ liệu" hoặc giá trị demo có nhãn.

## 7. Nghiệm thu
Màu type thống nhất canvas và inspector; cạnh phân biệt được khi chọn, không ngập ở mặc định; hover/selected/truy vết phân cấp rõ; PC/tablet/mobile không tràn ngang, mobile inspector thành bottom sheet; zoom/pan/search/filter chạy; sáng/tối đổi đủ token; Admin/Developer inspector khác nhau; số node/edge không đổi; dữ liệu demo có nhãn.
