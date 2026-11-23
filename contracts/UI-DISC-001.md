# UI-DISC-001 — Khám phá: đối chiếu yêu cầu UX với code hiện có
> **ĐÃ XONG (23/11), chỉ để tham khảo.** Không giao tiếp.

- **Cỡ:** /med · **Vai:** Dev (`pi-role dev`) · **Nhánh:** `ui-upgrade` · **Loại:** chỉ đọc, chỉ ghi 1 file kết quả
- **Trần:** 60 request, 150.000 token đầu vào không cache, 45 phút. Chạm trần thì dừng và nộp phần đã có, ghi rõ còn thiếu gì.
- **Cách làm:** tạo file kết quả ngay sau khi đọc mục 16 (30 dòng, cột Trạng thái tạm `UNKNOWN`), rồi cập nhật từng nhóm FR. Như vậy chạm trần vẫn còn bảng dở dang để nộp.
- **Người viết contract:** Claude (giai đoạn chuyển giao; từ UI-001 do Codex Lead viết)

## Mục tiêu
Lập bảng gap giữa 30 yêu cầu chức năng FR-001…FR-030 (tài liệu UX, mục 16) và code LawVN hiện tại, để Lead chia các contract UI-001…UI-007 đúng thực tế, không đoán.

## Đầu vào (chỉ đọc đúng những chỗ này)
- `docs/ba/LawVN_BA_Reverse_Engineering_UX_Requirements_v1.0.md`: mục 16 (bảng FR), mục 22 (phụ thuộc), mục 23 (quyết định chờ PO). Không cần đọc cả file.
- `AGENTS.md` (bản đồ code).
- `frontend/app/*/page.tsx` (18 trang), `frontend/components/chat/*`, `frontend/lib/auth*`, `frontend/lib/chat/*`, `frontend/app/globals.css`.
- `backend/app/auth/roles.py`, `backend/app/main.py` (danh sách router).
- Đọc file theo đoạn (`read` có offset/limit) hoặc `grep`; **không đọc trọn file trên 300 dòng** (Chat.tsx, globals.css, các page dài): grep tên hàm/nhãn trước, rồi đọc đúng đoạn.

## Kết quả phải nộp
Một file duy nhất `docs/ba/gap-UI-DISC-001.md`, gồm:

1. Bảng 30 dòng, mỗi FR một dòng:

| FR | Trạng thái | Bằng chứng (file:dòng) | Việc còn thiếu | Cỡ ước | Contract dự kiến |
|---|---|---|---|---|---|

   - Trạng thái chỉ dùng: `CÓ` (đã có, ghi bằng chứng), `MỘT PHẦN`, `CHƯA CÓ`, `UNKNOWN` (không tìm được bằng chứng; ghi đã tìm ở đâu).
   - Bằng chứng phải là đường dẫn file và số dòng có thật. Không có bằng chứng thì không được ghi `CÓ`.
   - Contract dự kiến chọn trong: UI-001 (tokens + app shell), UI-002 (sidebar + điều hướng theo quyền), UI-003 (3 mode + câu trả lời 2 tầng), UI-004 (onboarding), UI-005 (micro real-time), UI-006 (file âm thanh), UI-007 (editor Văn bản), hoặc `KHÁC`.
2. Danh sách component dùng lại được cho app shell mới (tên file, chức năng, dùng ở đâu).
3. Các quyết định PO (mục 23, Q01–Q18) chặn contract nào.
4. Rủi ro kỹ thuật thấy khi đọc code (tối đa 10 dòng).

## Oracle (Reviewer tự chạy, không tin báo cáo của Dev)
1. Các commit của Dev (`git log --author` hoặc theo message `docs(ba): gap list UI-DISC-001…`) chỉ đổi `docs/ba/gap-UI-DISC-001.md`. File của harness (`.pi/`, `docs/design/chi-phi.csv`, `contracts/`) không tính.
2. Bảng có đúng 30 dòng FR-001…FR-030, cột Trạng thái chỉ chứa 4 giá trị cho phép.
3. Kiểm ngẫu nhiên 5 dòng `CÓ` hoặc `MỘT PHẦN`: file:dòng tồn tại và nội dung khớp mô tả.
4. Không dòng nào ghi `CÓ` mà thiếu bằng chứng.

## Ngoài phạm vi
- Không sửa code, không chạy dev server, không cài package, không gọi API ngoài.
- Không đề xuất thiết kế giao diện (đó là việc của UI-001 trở đi).
- Không đọc `.env`, `keys/`, `data/`.

## Định nghĩa xong
Oracle 1–4 đạt; Reviewer kết luận READY; một commit `docs(ba): gap list UI-DISC-001` trên `ui-upgrade`.
