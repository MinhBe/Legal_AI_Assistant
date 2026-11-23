# VERCEL-006 — Nối web cùng origin và mic trình duyệt

> **Mức duyệt giai đoạn demo (Minh 23/11: miễn dùng được):** Reviewer chỉ trả CHANGES/REJECT khi: lệch hình ảnh hoặc hành vi so với bản chuẩn, chức năng chính hỏng khi dùng bình thường, typecheck/build lỗi, hoặc chạm file ngoài phạm vi. Ca biên hiếm (token rỗng, luồng đứt giữa chừng, timeout lạ), lỗi nhỏ về a11y, icon phụ: ghi dưới mục "Ghi chú để sau" và vẫn trả READY.

> **Mức duyệt demo:** CHANGES/REJECT nếu luồng chính hỏng, build/typecheck lỗi hoặc chạm file ngoài phạm vi; lỗi UI nhỏ ghi để sau.

- **Cỡ:** /med · **Vai:** Dev (`pi-role dev`) · **Nhánh:** `demo/vercel-backend`
- **Trần:** 50 request, 32.000 token đầu vào không cache, 45 phút. Chạm trần thì dừng và nộp phần đã có.
- **Bắt đầu:** `VERCEL-005` READY. Bước 6 của `docs/vercel-deploy-plan.md` §6, theo §2–3 và §5.

## Mục tiêu
Web online dùng rewrite Next.js cho login và SSE cùng origin; mic chỉ điền chữ bằng nhận dạng của trình duyệt, không đụng backend STT/intake và vẫn gõ tay được.

## Phạm vi
- File được sửa (5): `frontend/vercel.json`, `frontend/lib/api.ts`, `frontend/lib/voice/mic.ts`, `frontend/components/chat/Composer.tsx`, `frontend/components/Chat.tsx`. `next.config.ts` đã có rewrite đúng, giữ nguyên. Gating ở Composer (nút mic trực tiếp và nơi mount `VoiceIntake`), không sửa modal local; dùng chỗ còn lại để bỏ liên kết/luồng ngoài demo trong chat header.
- File cần đọc (`rg -n` trước với file >300 dòng): năm file trên; `frontend/next.config.ts`, `frontend/lib/{auth.tsx,sse.ts,mode.ts}`, `frontend/lib/chat/useChat.ts` (SSE/ghi sẵn), `frontend/components/chat/SendReview.tsx` (intake detect/apply), `frontend/components/voice/VoiceIntake.tsx` (file/XHR), `frontend/package.json`.
- `vercel.json`: giữ preset Next.js, bỏ rewrite hardcode sang HF. Với Root Directory `frontend/`, `API_INTERNAL_URL` là origin API không có `/` cuối; dùng rewrite `/api/:path*` hiện có. `api.ts` export cờ `VERCEL_DEMO` từ so sánh tường minh `NEXT_PUBLIC_VERCEL_DEMO === "true"`; khi bật, `API_BASE` rỗng kể cả khi có cấu hình base cũ. Không đổi cách `apiFetch` chuyển bearer, `X-Client-Id`, body, signal hay Response streaming. Khi cờ tắt, giữ cấu hình API base local đã có.
- `LiveMic`: khi demo, rẽ nhánh **trước** `getUserMedia`/WebSocket/MediaRecorder; dùng `SpeechRecognition` hoặc `webkitSpeechRecognition` (`vi-VN`, kiểu TS cục bộ, không thêm dependency). Chỉ đưa kết quả interim vào dòng xem trước và chèn mỗi đoạn final một lần vào ô nhập qua các `SttEvent` hiện có. Không tự gửi chat. Dừng/đóng dọn nhận dạng, trả `null` thay vì bản ghi; kết thúc tự nhiên hoặc lỗi phải thoát trạng thái đang nghe. Thiếu hỗ trợ/từ chối quyền: hiện `Chưa hỗ trợ trên bản online` kèm hướng dẫn gõ tay; không fallback sang backend. Ghi rõ nhận dạng có thể dùng dịch vụ của trình duyệt, chỉ dùng văn bản mẫu, không nhận dữ liệu hồ sơ thật.
- `Composer`: demo không mount `VoiceIntake` (kể cả kéo thả), không hiện chọn tài liệu upload và không gọi `detectSpans`/`SendReview` khi gửi; thay thế bằng nhắc chỉ nhập câu hỏi luật công khai/hư cấu. Vẫn cho gửi tay, server phân loại A/B theo `VERCEL-005`. Khi kéo file vào, ngăn trình duyệt mở file và báo không hỗ trợ. Ngoài demo giữ mic WebSocket, kéo thả, rà soát intake như cũ.
- `Chat`: với cờ online dùng `law`, bỏ đường tắt `/pv` và links Tải lên/Thu thập; giữ graph, soạn mẫu và chips câu mẫu nếu có. Bản online không dùng bản ghi sẵn thay cho SSE thật (truyền `demo: false` cho hook online, giữ chips độc lập), không gợi tải/kéo thả file ghi âm. Không sửa graph, hook chat hay thiết kế chung.

## Vòng cuối sau chuyển cấp
Chỉ sửa vòng đời mic demo và thao tác gửi liên quan trong `frontend/lib/voice/mic.ts` và `frontend/components/chat/Composer.tsx`. Giữ nguyên các phần đã đạt; cả hai lỗi dưới đây đã tái hiện trong thao tác bình thường, nên là điều kiện READY, không phải ghi chú để sau.

- Bấm Dừng: chuyển sang trạng thái «Đang hoàn tất giọng nói»; vẫn nhận final của phiên này đúng một lần cho đến `end`/lỗi. Trong lúc chờ, chặn gửi bằng nút, phím Enter và bật lại mic, nhưng vẫn cho gõ. Khi kết thúc, mở lại gửi tay, không tự gửi. Nếu sau 2 giây chưa kết thúc, bỏ phiên, mở lại gửi tay và nhắc kiểm tra đoạn cuối; không chèn kết quả đến sau đó.
- Chỉ callback của phiên hiện hành được thay đổi nội dung hoặc trạng thái mic. Sau khi kết thúc, hủy hoặc đóng, callback đến muộn không được chèn chữ hay tắt trạng thái của phiên mới.

## Oracle (Reviewer tự chạy)
1. `git diff --name-only <base>..HEAD` chỉ gồm năm file trên (không tính `.pi/`, `contracts/`, `docs/design/chi-phi.csv`). Từ `frontend/`, cài dependency Node theo repo, chạy `npx --no-install tsc --noEmit`, `NEXT_PUBLIC_VERCEL_DEMO=true API_INTERNAL_URL=http://localhost:8765 npm run build` (Bash; Windows dùng env tương đương), và `python -m json.tool vercel.json`. `rg -n 'hf\.space|rewrites' vercel.json` không có kết quả. Không commit lockfile/build artifacts sinh ra. Dẫn chứng `file:dòng` nếu có: chạy `python -X utf8 .pi/bin/check-citations.py <file> --repo .` từ gốc repo trước commit, 0 lỗi.
2. Chạy `npm run start` bản build cạnh HTTP stub local trên `localhost`, cổng 8765 (script tạm, không commit). Stub login → token hư cấu, `/me` và chat xác nhận có bearer và `X-Client-Id`, gửi SSE `start`, nghỉ khoảng 1 giây, rồi `token`, `citation`, `done`. Từ trình duyệt login và chat trên cùng origin qua Next; xác nhận request method/body/query gốc, sự kiện tới theo đợt (đo first event và EOF qua stream reader), citation hiển thị, không request HF và không dùng câu ghi sẵn. Có thể kiểm từng đợt bổ sung bằng `curl -N` tới origin Next với credential giả; không in bearer.
3. Trình duyệt hoặc stub `SpeechRecognition` cục bộ: bấm mic → interim không chèn vào input → final chỉ chèn một lần, gõ tiếp/bấm dừng rồi gửi tay. Thử không có cả hai constructor và lỗi `not-allowed`: thấy thông báo và nhập tay vẫn dùng được. Trong Network xác nhận không có `/api/stt/*`, WebSocket, `/api/intake/*` hay upload khi bấm mic, kéo file hoặc gửi tay. Với cờ tắt, smoke render local thấy lại thao tác đính kèm/use uploads, kiểm bằng stub rằng chọn mic đi nhánh cũ; không bật model thật.
4. Stub mic: (a) bấm Dừng, thử gửi bằng nút và Enter trước `final`/`end` → không có request chat; phát `final` rồi `end`, gửi tay → đúng một request chứa đoạn final đúng một lần; (b) cho phiên cũ quá hạn, bật mic mới rồi phát `result`/`end` của phiên cũ → không đổi ô nhập, phiên mới vẫn «Đang nghe»; (c) sau 2 giây không có `end`/lỗi → gửi tay dùng được, có nhắc kiểm tra đoạn cuối. Ghi kết quả từng ca. Hoàn tất kiểm chứng trình duyệt ở mục 2; số đo SSE từ stub riêng không thay thế bằng chứng login qua rewrite và citation hiển thị.

## Ngoài phạm vi
Không sửa backend, cấu hình/tài khoản Vercel thật, các màn hình ở bước 7 hoặc audio local ngoài nhánh demo. Không deploy, push hay đọc khóa. SSE qua proxy local chưa chứng minh SSE qua hai Vercel projects.

## Định nghĩa xong
Oracle cục bộ đạt, Reviewer READY, đúng một commit `feat(ui): nối web và mic cho demo Vercel`. Sau chuyển cấp, Dev có đúng một vòng theo phạm vi thu hẹp ở trên. Nếu vẫn chưa READY, chuyển Minh quyết; không mở thêm vòng.
