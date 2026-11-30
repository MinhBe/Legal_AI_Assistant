# Lead: phân tích bản giao diện Minh mong muốn

Minh (23/11): hướng nâng cấp theo tài liệu BA trước đó là nhầm. Bản Minh thật sự muốn là prototype `docs/ba/lawvn_uiux_trai_nghiem.html` (một file HTML tự chạy).
Bạn là Lead. Không sửa code sản phẩm. Chỉ viết đúng một file: `docs/ba/phan-tich-uiux-mong-muon.md`, tiếng Việt, cho Minh đọc.

Đọc prototype (HTML, CSS, JS trong cùng file; đọc theo đoạn, grep tên màn hình/chức năng). Đối chiếu nhanh với giao diện hiện tại trong `frontend/app/` và `frontend/components/` (grep là đủ).

Nội dung file phân tích:
1. Tóm tắt 5–8 dòng: prototype muốn LawVN trông và hoạt động thế nào.
2. Danh sách màn hình và luồng trong prototype (onboarding, điều hướng, từng trang): mỗi mục ghi mục đích, thành phần chính, hành vi tương tác, dữ liệu cần từ backend.
3. Hệ thống thiết kế rút ra: màu, chữ, khoảng cách, bo góc, component lặp lại, sáng/tối, responsive (nếu có).
4. Bảng đối chiếu prototype ↔ hiện tại: cái gì đã có (file), cái gì phải làm mới, cái gì phải bỏ hoặc đổi.
5. Điểm khác với tài liệu BA cũ (docs/ba/LawVN_BA_Reverse_Engineering_UX_Requirements_v1.0.md) — đâu là chỗ hiểu nhầm trước đây.
6. Câu hỏi cần Minh xác nhận (chỉ những điểm prototype không nói rõ).
7. Đề xuất chia việc: các contract nhỏ theo thứ tự, mỗi contract tối đa 5 file.
Ghi rõ điều gì quan sát trực tiếp từ prototype, điều gì là suy luận.

Tạo đúng một commit `docs(ba): phân tích prototype UI/UX Minh mong muốn` gồm file phân tích và file prototype. Không push.
