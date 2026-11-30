# VERCEL-007 — Màn hình chỉ dùng dữ liệu demo

> **Mức duyệt giai đoạn demo (Minh 23/11: miễn dùng được):** Reviewer chỉ trả CHANGES/REJECT khi: lệch hình ảnh hoặc hành vi so với bản chuẩn, chức năng chính hỏng khi dùng bình thường, typecheck/build lỗi, hoặc chạm file ngoài phạm vi. Ca biên hiếm (token rỗng, luồng đứt giữa chừng, timeout lạ), lỗi nhỏ về a11y, icon phụ: ghi dưới mục "Ghi chú để sau" và vẫn trả READY.

> **Mức duyệt demo:** CHANGES/REJECT nếu luồng chính hỏng, build/typecheck lỗi hoặc chạm file ngoài phạm vi; lỗi UI nhỏ ghi để sau.

- **Cỡ:** /med · **Vai:** Dev (`pi-role dev`) · **Nhánh:** `demo/vercel-backend`
- **Trần:** 55 request, 34.000 token đầu vào không cache, 45 phút. Chạm trần thì dừng và nộp phần đã có.
- **Bắt đầu:** `VERCEL-006` READY. Bước 7 của `docs/vercel-deploy-plan.md` §6; endpoint chuẩn ở §5.

## Mục tiêu
Giữ các luồng xem tin/theo dõi snapshot, rà soát văn bản mẫu và soạn từ mẫu khóa; không mời người dùng chạy thao tác không hỗ trợ trên online.

## Phạm vi
- File được sửa (5): `frontend/app/tin-moi/page.tsx`, `frontend/app/theo-doi/page.tsx`, `frontend/app/ra-soat-hop-dong/page.tsx`, `frontend/app/soan-thao/page.tsx`, `frontend/components/chat/Sidebar.tsx`.
- File cần đọc: năm file trên (dùng `rg -n` và đoạn liên quan với file >300 dòng); `frontend/lib/{api.ts,auth.tsx}`, `backend/app/api/routes.py` (đọc intel), `backend/app/intel/store.py` (serializer run), `backend/app/intel/subscribe_routes.py`, `backend/app/docgen/{routes,service}.py`. Tái dùng `VERCEL_DEMO` từ bước 6, không thêm flag.
- `/tin-moi`: online chỉ fetch `runs`, `items`, `digest`, `precedents` hiện có. Không fetch scheduler/status/inbox, không polling quét, ẩn quét/crawl/inbox, duyệt/bỏ qua/phân tích lại và link hồ sơ hoặc công cụ gọi API bị chặn. Giữ xem tin/án lệ và link nguồn luật mở được. Gắn nhãn `Ảnh chụp dữ liệu — không cập nhật trực tiếp`, hiện mốc của lượt hoàn tất gần nhất trong dữ liệu `runs` với nhãn đúng nghĩa (không gọi đó là ngày xuất dump); thiếu mốc thì ghi `Chưa rõ mốc dữ liệu`, không lấy ngày hôm nay.
- `/theo-doi`: chọn subscription mẫu và đọc feed; không có tạo/hủy, không POST `/read` tự động; ghi rõ chỉ xem snapshot. Không dùng local storage để giả lập thao tác ghi server.
- `/ra-soat-hop-dong`: giữ nút mẫu, textarea và POST `/api/contract/review` với văn bản; ẩn chọn tệp, guard nhánh file để không gọi `/review-file`. Nhắc chỉ dùng mẫu, không nhập dữ liệu thật. `/soan-thao`: demo chỉ hiển thị mẫu có `locked_version`; giữ chọn mẫu, điền dữ liệu mẫu, lint nếu màn hình cần, soạn và sao chép. Không gửi `version` ghi đè; ẩn/khóa đề xuất, sửa/lưu, khóa và LLM suggest kể cả khi `can(...)` đúng. Không thay API, thuật toán rà soát hay dựng giao diện NĐ30 mới; smoke API preview/export như bên dưới.
- `Sidebar`: giữ login/quota, graph, tin, theo dõi, soạn, rà soát; ẩn links Dashboard, Bài toán, Biểu mẫu, Máy tính và links nào trong file đưa thẳng đến luồng ngoài §5. Không gây thêm request ngoài allowlist; số báo động nếu giữ phải mang nghĩa từ snapshot. Cờ tắt giữ hành vi local của cả năm file.

## Oracle (Reviewer tự chạy)
1. `git diff --name-only <base>..HEAD` của Dev chỉ gồm năm file trên (không tính `.pi/`, `contracts/`, `docs/design/chi-phi.csv`). Từ `frontend/`, chạy `npx --no-install tsc --noEmit` và `NEXT_PUBLIC_VERCEL_DEMO=true API_INTERNAL_URL=http://localhost:8765 npm run build` (Bash; Windows dùng env tương đương). Nếu có dẫn chứng `file:dòng`, chạy `python -X utf8 .pi/bin/check-citations.py <file> --repo .` từ gốc repo trước commit, 0 lỗi. Không commit build artifacts.
2. Dùng browser + HTTP stub local như `VERCEL-006` (hoặc API fixture hư cấu từ bước 5); mở 4 màn hình sau login. Fixture gồm lượt hoàn tất có ngày, tin + feed và mẫu khóa + mẫu nháp. Assert ngày đúng nhãn, đọc tin/feed, review mẫu và generate mẫu khóa có kết quả; mẫu nháp không hiện. Dùng Network hoặc log method/path không kèm payload/headers để chứng minh không gọi status/inbox/scan/crawl, ghi Intel/subscription, review-file, ghi/lock/suggest Docgen hoặc polling khi chờ >5 giây. Không hiện controls ngoài demo, kể cả fixture `/me` có quyền cao hơn; với cờ tắt, smoke render lại controls local cho người có quyền. Nộp lệnh/script stub/capture ngắn, không thêm file tracked.
3. Sau khi Minh duyệt Preview, snapshot và cấu hình: smoke trên đúng cặp Vercel projects + Neon demo. Login → chat live có citation mở được → tra luật/search/graph → NĐ30 preview/DOCX qua API và soạn mẫu khóa qua web → rà soát văn bản mẫu → đọc tin, án lệ và feed. Ghi first-event/EOF SSE ở trình duyệt (không dùng bản ghi sẵn), cold start, kích thước Function bung, thời gian kết thúc và đối chiếu `maxDuration`; lưu kết quả đã lọc thông tin riêng theo nơi Minh duyệt. Nếu chưa được duyệt hoặc thiếu artifact/hạ tầng, ghi **BLOCKED** cho Preview, không biến số đo local thành số đo Vercel và không tự deploy để vượt gate.

## Ngoài phạm vi
Không sửa API, luật, snapshot, auth, routes frontend ngoài năm file, hoặc tạo project/link/deploy/push. Không sử dụng dữ liệu hồ sơ thật, không in URL DB/khóa/bearer. Các đường dẫn trực tiếp ngoài demo không trở thành chức năng được hỗ trợ chỉ vì HTML còn route; nếu một luồng demo vẫn dẫn tới chúng thì ghi rõ và chuyển Lead trước Preview.

## Định nghĩa xong
Oracle cục bộ đạt; Reviewer READY cho code; Preview có bằng chứng hoặc ghi BLOCKED riêng. Đúng một commit `feat(ui): giới hạn màn hình cho demo Vercel`. Tối đa 2 lần làm lại, quá thì chuyển Lead.
