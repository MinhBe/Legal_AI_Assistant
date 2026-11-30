# Dev: UI-001b
Bạn là Dev. Làm đúng contract `contracts/UI-001b.md` (đọc kỹ trước, đúng phạm vi, đúng trần).
Đây là lượt làm lại. Sửa đúng các lỗi Reviewer nêu trong `.pi/runs/review-UI-001b-2.md`, không làm lại từ đầu.
Trước khi commit, tự chạy các lệnh Oracle trong contract (Git Bash, từ gốc repo); chỉ commit khi đạt.
Có dẫn chứng file:dòng thì chạy `python -X utf8 C:/Users/Admin/Documents/pi-dev/tools/check-citations.py <file> --repo .` trước.
Không commit build output, node_modules, lockfile, tsbuildinfo. Không chạy git stash/restore/clean/checkout -- trên file khác (thư mục .pi/ là của harness). Tạo đúng một commit theo mục Định nghĩa xong. Không push.