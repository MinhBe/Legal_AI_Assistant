# <ID> — <tên việc>

> **Mức duyệt giai đoạn demo (Minh 23/11: miễn dùng được):** Reviewer chỉ trả CHANGES/REJECT khi: lệch hình ảnh hoặc hành vi so với bản chuẩn, chức năng hỏng, typecheck/build lỗi, hoặc chạm file ngoài phạm vi. Lỗi nhỏ về a11y (focus, Escape, aria-label), icon phụ, tinh chỉnh không làm hỏng việc dùng: ghi dưới mục "Ghi chú để sau" và vẫn trả READY.

- **Cỡ:** /sm | /med | /lg · **Vai:** Dev (`pi-role dev`) · **Nhánh:** `ui-upgrade`
- **Trần:** <n> request, <n> token đầu vào không cache, <n> phút. Chạm trần thì dừng và nộp phần đã có.

## Mục tiêu
<một câu, kèm lý do>

## Phạm vi
- File được sửa (tối đa 5): …
- File cần đọc (đọc theo đoạn, grep trước, không đọc trọn file trên 300 dòng): …

## Oracle (Reviewer tự chạy)
1. Các commit của Dev chỉ đổi file trong phạm vi (file harness `.pi/`, `contracts/`, `docs/design/chi-phi.csv` không tính).
2. Build, lint, typecheck, test của phạm vi: <lệnh>.
3. Nếu kết quả có dẫn chứng `file:dòng`: `python -X utf8 .pi/bin/check-citations.py <file> --repo .` phải báo 0 lỗi. **Dev chạy lệnh này trước khi commit.**
4. <kiểm riêng của việc>

## Ngoài phạm vi
…

## Định nghĩa xong
Oracle đạt; Reviewer kết luận READY; đúng một commit `<type>(<scope>): <mô tả>`. Không push. Tối đa 2 lần làm lại, quá thì chuyển về Lead.
