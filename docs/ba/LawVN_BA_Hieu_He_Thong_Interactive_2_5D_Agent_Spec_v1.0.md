# LAWVN — ĐẶC TẢ BA / UX / TECH HANDOFF
## Module “Hiểu hệ thống”: bài học trực quan tương tác 2.5D, phân tầng theo vai trò

> **Tài liệu làm việc cho Product Owner, BA, UI/UX, Code Agent, Frontend, Backend, QA và Security.**  
> **Mã tài liệu:** `LAWVN-BA-SYS-EXPLAIN-001`  
> **Phiên bản:** `1.0` (baseline; thay đổi bằng phụ lục cuối tài liệu)  
> **Ngày xác lập:** 22/11/2026  
> **Trạng thái:** `SPECIFICATION / PROPOSED`; **chưa phải** báo cáo chức năng đã triển khai.  
> **Phạm vi:** `/hieu-he-thong` và khả năng truy cập module từ workspace LawVN.  
> **Tài liệu nền:** `LawVN_BA_Reverse_Engineering_UX_Requirements_v1.0.md`; tài liệu BA hiện trạng do chủ sản phẩm cung cấp; ba ảnh Designed to Scale và ảnh hiện trạng LawVN.

---

<!-- CACHEABLE_PREFIX_START: maintain exact wording/order across agent tasks; keep changing instructions at end. -->

# PHẦN A — HỢP ĐỒNG YÊU CẦU ỔN ĐỊNH CHO CODE AGENT

## A0. Quy tắc đọc, thứ tự ưu tiên và nhãn bằng chứng

**Thứ tự ưu tiên khi có xung đột:** (1) quyền riêng tư / xác thực / phân quyền thật; (2) yêu cầu chủ sản phẩm đã xác nhận; (3) hành vi hiện có đo được từ source và E2E; (4) đặc tả đề xuất trong tài liệu này; (5) ảnh và dự án tham khảo. **Ảnh tham khảo không thay thế kết quả khảo sát mã nguồn.**

| Nhãn | Ý nghĩa | Cách dùng bắt buộc |
|---|---|---|
| `[O]` | Quan sát từ screenshot | Chỉ xác nhận bố cục, nhãn, màu, trạng thái tại thời điểm chụp; không suy ra animation hoặc code |
| `[D]` | Nêu trong tài liệu/repo chính thức hoặc BA hiện trạng | Là tuyên bố của nguồn; chưa phải kết quả kiểm thử LawVN |
| `[R]` | Chủ sản phẩm yêu cầu | Cần thể hiện trong thiết kế đích |
| `[P]` | BA đề xuất cụ thể hóa | Là mặc định triển khai có thể sửa sau khi PO duyệt |
| `[U]` | Chưa được xác minh | Không viết thành lời khẳng định hoặc số liệu thật |

**Quy tắc đối với code agent:**

1. Đọc tài liệu này **trước** khi sửa code; đọc file context và README/skills của repository LawVN có liên quan, rồi khảo sát các route/component/auth/data đang có. Đừng vội tạo SPA mới hoặc thay nền tảng hiện hữu.
2. **Không được** sao chép ảnh, logo, nội dung bài học hoặc mã nguồn của Designed to Scale hay repository không có license được xác minh. Có thể học từ pattern UI/UX, tự viết engine / scene.
3. Không gán thẩm quyền thật theo lựa chọn `demo_persona`; quyền luôn lấy từ session + backend. Không làm lộ secret, prompt nội bộ, thông tin định danh, dữ liệu luật sư, audit log, tài liệu khách qua module giới thiệu.
4. Không giả lập metrics có vẻ như telemetry production mà không gắn nhãn **“Dữ liệu minh họa”**; không tự bịa node backend hoặc vẽ đường luồng không tồn tại như một sơ đồ thực.
5. Không được gỡ các chức năng chat, ASR, tài liệu, RBAC hiện có khi thêm tính năng này. Ưu tiên thay đổi cô lập và có thể rollback.
6. Khi chưa chứng minh bằng code/log, ghi `UNKNOWN` và đề xuất test; **không âm thầm điền giá trị**.
7. Bắt buộc có build/test/lint/kiểm tra phân quyền; khi không chạy được, ghi lỗi và bằng chứng, không ghi “đã pass”.

## A1. Executive summary — kết luận nghiệp vụ

LawVN đang có mục **“Hiểu hệ thống”** trình bày pipeline dưới dạng sơ đồ, bước giảng giải, chữ nhỏ và rất nhiều thông tin trong một màn hình `[O]`. Người dùng phổ thông không cần đọc kiến trúc kỹ thuật để hiểu được vì sao câu trả lời có trích dẫn; luật sư cần hiểu sâu hơn chuỗi chứng cứ pháp lý, còn quản trị viên và lập trình viên cần mô hình hoạt động, dữ liệu, ranh giới tin cậy, trạng thái lỗi và vận hành `[R]`.

Mục tiêu **không phải chuyển nội dung cũ sang mô hình 3D chỉ để đẹp**, mà là xây một **interactive explanation engine** dựa trên bài học, phân vai và tương tác: **tình huống → sơ đồ isometric → animation có nguyên nhân → chỉ số/tình trạng → giải thích theo bước → kiểm tra hiểu biết → ghi tiến độ**. Tham chiếu UX chính: https://designed-to-scale.vercel.app/ (Designed to Scale); đây không phải nguồn để sao chép nguyên UI hoặc mã nguồn.

**Một câu định nghĩa sản phẩm:** *“Hiểu hệ thống” là môi trường mô phỏng có hướng dẫn, giải thích có kiểm chứng Luồng Xử Lý của LawVN ở độ sâu tương ứng với quyền và nhu cầu người xem.*

**Phạm vi v1 [P]:** một engine chung, một bài học nền hoàn chỉnh với các biến thể nội dung theo role, khung điều hướng/timeline/panel mô tả, biểu diễn 2.5D bằng SVG, tương tác desktop/mobile, kiểm thử RBAC/khả dụng và hạ tầng dữ liệu để thêm bài học mà không sửa lõi engine. **Không** xây đồng thời một “Design Lab” cho người dùng tự sửa topology production.

## A2. Đối tượng, kết quả cần đạt và giới hạn

### A2.1. Problem statement

| ID | Hiện trạng / hệ quả | Cơ hội cải thiện có thể đo |
|---|---|---|
| `P-01` | Sơ đồ hiện tại dày chữ, khó phân tầng ngữ cảnh | Giảm text hiển thị mỗi bước, tăng hiểu luồng chính |
| `P-02` | Bài học thiên về liệt kê quy trình kỹ thuật | Gắn từng bước với tình huống và hậu quả người dùng hiểu được |
| `P-03` | Khách, luật sư, admin, dev nhìn gần cùng một “mặt tiền” kiến thức | Nội dung và khả năng xem chi tiết theo nhóm + quyền thực |
| `P-04` | Thiếu chứng cứ cho tính tương tác, responsiveness, trạng thái lỗi | Có E2E hover/click/touch/keyboard, đo tải và phương án fallback |
| `P-05` | Dễ tạo sơ đồ minh họa khác luồng thực tế | Mapping scene đến kiến trúc / code đã kiểm chứng, ghi phiên bản |
| `P-06` | Code agent dễ dựng giao diện khác mẫu và hiểu sai “3D” | Định nghĩa tỉ lệ, token, event, scene schema, acceptance cases |

### A2.2. Mục tiêu và chỉ số (đề xuất, cần baseline)

| Mã | Mục tiêu | Phép đo và cách diễn giải |
|---|---|---|
| `KPI-01` | Người dùng nhận ra chức năng đúng của ít nhất 3 node chính | Bài kiểm tra sau 1 lesson; **mục tiêu thí điểm ≥80%** [P], không phải hiện trạng |
| `KPI-02` | Hoàn tất bài học nền | `lesson_completed / lesson_started`; lấy baseline rồi chốt mục tiêu |
| `KPI-03` | Bắt đầu một bài học không bị che UI | Kiểm tra E2E tại 375, 768, 1280, 1720 px; 0 overflow ngang ngoài vùng có chủ ý |
| `KPI-04` | Tránh rò rỉ thông tin qua role | 0 truy cập thành công nội dung đặc quyền qua guest, URL trực tiếp, API hoặc asset tĩnh |
| `KPI-05` | Tương tác tiến/lùi không lệch dữ liệu | 100% bước test có diagram/metrics/panel/timeline cùng `stepId` |
| `KPI-06` | Hình ảnh tải đủ nhanh trên máy phổ thông | Có đo LCP/INP và FPS thiết bị mục tiêu; ngân sách ở §H là dự kiến |
| `KPI-07` | Agent hoạt động hiệu quả với ngữ cảnh ổn định | `cached_input_tokens / eligible_input_tokens`, token và chi phí tính trên cùng bộ tác vụ; không tự tuyên bố cache hit 100% |

### A2.3. Trong phạm vi / ngoài phạm vi

**Trong phạm vi:** menu bài học, lesson viewer, isometric renderer 2.5D, playback, next/back, scrub timeline, metrics minh họa, inspector khi click node, phù hợp vai trò, hỗ trợ thiết bị cảm ứng, trạng thái loading/error/empty/offline theo phạm vi hợp lý, quản lý tiến độ cơ bản, telemetry ẩn danh tối thiểu, unit/E2E/security tests, cấu hình lesson data.

**Ngoài phạm vi v1:** xây engine game 3D tự do, tải và thực thi mã tùy ý do khách gửi, truy cập log production từ tài khoản khách, mở schema nội bộ hoặc prompt hệ thống, dựng dashboard hiệu năng realtime nếu backend chưa có, chỉnh sửa topology chạy thật, bài kiểm thử về mật mã nội bộ, dịch toàn bộ luật sang bốn ngôn ngữ, thay thế `Knowledge Graph` hiện có.

## A3. Khảo sát hiện trạng LawVN (AS-IS)

Nguồn `[O]`: ảnh `image(4).png` trong bộ ảnh LawVN, khoảng 1454×551 px, có thanh “LawVN – Hiểu hệ thống”, sidebar năm bài học, sơ đồ ngang, panel bên phải, nút Tiếp/Lùi, badge bước, tiến độ “Đã có / Đang làm / Lộ trình”. Ảnh **không** chứng minh chuyển cảnh, role filtering, schema bài học hoặc kiểm tra câu hỏi hoạt động.

Nguồn `[D]`: BA hiện trạng LawVN có route `/hieu-he-thong` và tính năng F20 “Hiểu hệ thống”, công khai; phần giới thiệu quy trình gồm phân loại câu hỏi, bảo vệ dữ liệu, tìm văn bản theo thời điểm, chọn mô hình, kiểm chứng trích dẫn, luật sư duyệt. Nguồn cũng mô tả 7 role (`anonymous`, `guest`, `guest_vip`, `user`, `lawyer`, `admin`, `dev`) và ranh giới dữ liệu A/B/C. Các cấu hình backend, số điều luật, tài khoản và metric cần audit runtime trước khi hiển thị.

### A3.1. Các giả định KHÔNG được suy diễn

- `[U]` Chưa biết framework/frontend chính xác của route `/hieu-he-thong` trong repo hiện tại.
- `[U]` Chưa biết auth, permissions, policy của từng endpoint lesson.
- `[U]` Chưa biết chính xác trình diễn hiện tại chạy CSS, canvas, SVG hay framework đồ thị.
- `[U]` Chưa biết user-agent mobile, accessibility hay progressive loading đã đủ hay chưa.
- `[U]` Chưa xác minh sơ đồ hiện tại khớp hết các code path ở production.

**Discovery gate `DG-01`:** trước commit UI mới, code agent phải ghi thành `DISCOVERY.md`: framework, file route, providers, auth guard, API liên quan, naming conventions, test command, thư mục static assets, viewport hoạt động và những gì chưa xác minh.

## A4. Benchmark: Designed to Scale — cái gì thực sự đáng học

Nguồn `[O]`: 3 screenshot được cung cấp (1727×888 px xấp xỉ), mô tả bài **Caching** và **Content Delivery**. Có header, left course tree, canvas isometric lớn, metric cards, Pause/Replay, timeline bước dưới canvas, panel phải mô tả vấn đề/giải pháp và checklist “You’ll learn”. Trên một hình, `p95 latency = 450 ms`, cache hit `0%`, Database CPU `92%`; ảnh khác ở bước mô phỏng giải pháp hiển thị `30 ms`, `97%`, `9%`. **Các số liệu này là số của bài giảng minh họa trên screenshot, không phải số của LawVN.**

### A4.1. “3D” ở đây là mô hình biểu đạt

- **2.5D isometric:** 3 mặt hình hộp được vẽ bằng polygon trong SVG, có bóng, icon, nhãn, thành phần “đứng” trên mặt phẳng; có thể zoom/pan/hover/click mà không phải dựng camera 3D WebGL.
- **Animation có ngữ nghĩa:** chấm tròn trên cạnh biểu thị request, response, cache hit/miss, phân luồng, invalidate; màu gắn với legend.
- **Progressive disclosure:** một bước đặt tình huống, tiếp theo giải thích nguyên nhân, bước sau thêm node/cơ chế, hiển thị khác biệt và chỉ số.
- **System state:** toàn bộ panel/sơ đồ/chỉ số/timeline phải lấy từ **cùng một state step**.
- **Không suy ra từ ảnh:** hover có dừng animation không; cách engine render DOM; FPS, API, storage, license code gốc, hoặc khả năng truy cập role-based.

### A4.2. Bảng anatomy UI và tỉ lệ

**Tỉ lệ tính từ vị trí vùng nhìn trong ảnh, không phải trích CSS:**

| Vùng | Chiều rộng tham chiếu trên desktop 1727 px | Thiết kế LawVN v1 [P] |
|---|---:|---|
| Global header | toàn bề ngang, cao xấp xỉ 48–56 px | Dùng header/tokens ứng dụng chính; 48–64 px desktop |
| Sidebar trái | khoảng 250–270 px (**~15%**) | `clamp(220px, 16vw, 280px)` nếu đủ rộng |
| Stage ở giữa | khoảng 1110–1130 px (**~65%**) | `minmax(0, 1fr)`; là vùng ưu tiên |
| Panel giải thích phải | khoảng 315–330 px (**~19%**) | 300–360 px nếu viewport ≥1280 px |
| Timeline | chạy ngang cuối stage | 56–90 px, có cuộn ngang nếu nhiều bước |
| Metrics | dải cards góc trên stage | 3–4 cards, số và đơn vị đủ lớn |
| Canvas | phần lớn stage, có khoảng thở | tỉ lệ canvas theo nội dung, zoom-to-fit |

**Điểm quan trọng:** không cố “chụp” pixel của trang tham khảo. Dùng tỉ lệ như **ràng buộc bố cục đề xuất**, tiếp đó đo trên screenshot ở breakpoint mục tiêu. Hệ thống LawVN có header/sidebar chính của ứng dụng; tránh nested sidebar làm giảm vùng trung tâm.

### A4.3. Style tokens đề xuất (không phải màu/pixel gốc)

| Token | Light [P] | Dark [P] | Ghi chú |
|---|---|---|---|
| `--sys-bg` | `#F6F3ED` | `#121922` | Nền canvas nhẹ, không cản nhãn |
| `--sys-surface` | `#FFFCF7` | `#1D2732` | Thẻ, panel |
| `--sys-border` | `#D5D0C7` | `#3E4A56` | Đường khung mảnh |
| `--sys-text` | `#21252A` | `#F1F4F7` | Chữ chính |
| `--sys-muted` | `#5D646C` | `#ADB7C2` | Nội dung phụ cần đủ contrast |
| `--sys-request` | `#E8A169` | `#E8A169` | Request packet |
| `--sys-response` | `#7CBD83` | `#7CBD83` | Response packet |
| `--sys-warning` | `#C95650` | `#FF817A` | Lỗi/rủi ro |
| `--sys-action` | `#7DA7D8` | `#7DA7D8` | Active/selection |
| `--sys-radius` | `12px` | `12px` | Thẻ/khung; tùy design system LawVN |
| `--sys-unit` | `4px` | `4px` | Spacing theo bội 4/8 |

Typography đề xuất: title `clamp(24px, 2vw, 32px)`, body `15–16px`, nhãn sơ đồ `13–15px`, metadata `12–13px`, line-height body `1.45–1.6`. Tránh sao chép kiểu mono nhỏ toàn giao diện vì nội dung tiếng Việt dài hơn tiếng Anh và nhiều dấu; có thể dùng mono cho ID/metric/step label.

## A5. Phân vai: “biết một phần” khác với “được cấp quyền”

### A5.1. Mapping kỹ thuật thành bốn tầng trình bày

| Vai trò thật của LawVN | View profile UI [P] | Mục tiêu hiểu biết | Độ sâu mặc định |
|---|---|---|---|
| `anonymous`, `guest` | `public` | Vì sao câu trả lời có trích dẫn, giới hạn AI, dữ liệu cá nhân được bảo vệ thế nào | 3–5 bước, không hiện hạ tầng nội bộ |
| `guest_vip`, `user` | `public_plus` | Như public + cách dùng tài liệu, quản lý hồ sơ, khi nào chuyển chuyên gia | 4–6 bước, thông tin sản phẩm được phép công khai |
| `lawyer` | `legal_workflow` | Tra cứu luật theo thời điểm, căn cứ, đánh giá câu hỏi khó, hàng đợi duyệt, trách nhiệm chuyên gia | 6–8 bước theo nghiệp vụ |
| `admin` | `operations` | Luồng dữ liệu nguồn, OCR/duyệt/văn bản, hiệu lực, bảo mật, lỗi nguồn và quản lý nội dung | 7–10 bước, **chỉ những phần được phép** |
| `dev` | `engineering` | Data-flow, API boundary, model routing, queues, observability, kiểm chứng code path | 8–12 bước, chỉ xem metadata đã cho phép |

Số bước là đề xuất để thiết kế nội dung, **không phải quota cứng**. `admin` và `dev` có quyền khác nhau chứ không phải mặc định `dev` là superuser. Có nội dung admin cần xem mà dev không có quyền, và ngược lại.

### A5.2. Cơ chế xác thực trình bày

```text
selected_demo_persona  ≠  authenticated_role  ≠  effective_permissions

UI mode/role preference:
  guest tự chọn vai → chọn nội dung demo phù hợp, KHÔNG đổi ACL.

Backend authorization:
  session verified → effective_permissions → lọc lesson/scene/metadata.

Server response:
  trả payload tối thiểu tương ứng quyền, KHÔNG gửi dữ liệu cấm rồi ẩn bằng CSS.
```

**V1 policy [P]:** nội dung `public` có thể xem không đăng nhập; nội dung `legal_workflow`, `operations`, `engineering` chỉ trả thật theo `authenticated_role`/permission. Nếu muốn người chưa đăng nhập xem thử “vài bước luật sư/admin” thì cần **bản demo được biên tập thủ công (sanitized public snapshot)**, không dùng nội dung protected thật.

**Deep-link safety:** yêu cầu `/hieu-he-thong/lessons/admin-ingestion` bằng guest phải nhận redirect sang lesson công khai hoặc thông báo 403 hợp lý; API và static assets chứa nội dung đặc quyền cũng phải bị kiểm soát. Không trả toàn bộ lesson catalog đặc quyền rồi ẩn sidebar.

### A5.3. Content ACL không đồng nhất với feature ACL

- `lesson:view:public`
- `lesson:view:legal_workflow`
- `lesson:view:operations`
- `lesson:view:engineering`
- `lesson:progress:read_own`, `lesson:progress:write_own`
- `lesson:author:write`, `lesson:author:publish` (chưa mở v1 trừ khi có module CMS)

Tên permission là **đề xuất mô hình**; code agent phải map sang hệ thống `roles.py` hiện tại, không tự tạo RBAC song song độc lập. Nếu backend không có permission này, đánh dấu cần migration và chưa được mở route nhạy cảm.

## A6. Kiến trúc thông tin / màn hình đích (TO-BE)

### A6.1. Sitemap chức năng

```text
LawVN main workspace
└── Trợ giúp / Hiểu hệ thống  [public entry; không chiếm vị trí ưu tiên của chat]
    ├── Tổng quan “LawVN giúp tôi như thế nào?”
    ├── Danh sách bài học (lọc theo quyền và mục tiêu)
    │   ├── 01. Từ câu hỏi đến câu trả lời có trích dẫn
    │   ├── 02. Văn bản pháp luật được chọn theo thời điểm
    │   ├── 03. AI không chắc chắn thì điều gì xảy ra?
    │   ├── 04. Tải file / âm thanh và bảo vệ dữ liệu [chỉ giải thích logic đã xác minh]
    │   ├── 05. Luật sư nhận và duyệt ca [authorized]
    │   ├── 06. Nạp, kiểm tra và duyệt luật mới [authorized]
    │   ├── 07. Kiến trúc truy xuất & phân phối [authorized]
    │   └── 08. Theo dõi lỗi / fallback / truy vết [authorized]
    └── Lesson viewer
        ├── Header: tên bài, breadcrumb, thời gian ước lượng
        ├── Scene: metrics + canvas 2.5D + legend + replay/pause
        ├── Sidebar: danh sách bài và tiến độ
        ├── Inspector: node đang chọn / giải thích chi tiết
        ├── Right panel: tình huống, diễn giải, cảnh báo, Next/Back
        └── Timeline: các bước 1...N + trạng thái hoàn thành
```

**Không tự tạo 8 lesson giả để lấp giao diện.** Bài nền `L01` là bắt buộc v1; các lesson còn lại là **catalog backlog** với `status: planned`, không hiển thị như đã hoàn thành. Nếu chưa có chứng cứ thực về một bước của backend, bài học phải ghi **minh họa khái niệm**.

### A6.2. Một bài học v1 phải trả lời được gì?

1. Khi nào người dùng kích hoạt quy trình?
2. Dữ liệu đầu vào là gì và người dùng cho phép xử lý gì?
3. Bước nào diễn ra, theo đúng thứ tự thực tế hay chỉ mô phỏng?
4. Thành phần nào xử lý, đầu ra đưa sang đâu?
5. Điều kiện thành công và lỗi phổ biến?
6. Có căn cứ để tin kết quả không (citation/temporal validity)?
7. Khi AI không đủ chắc chắn, ai phải quyết định?
8. Thông tin nào được lưu, bao lâu, ai xem được? (chỉ khẳng định chính sách đã kiểm chứng)

## A7. Functional requirements — chuẩn đưa vào backlog

Mọi FR dưới đây ở trạng thái **`PROPOSED`** trừ `R` được chủ sản phẩm mô tả trực tiếp. Dùng P0/P1/P2 là mức độ ưu tiên đề xuất, không phải cam kết thời gian.

| ID | Requirement | Priority | Nguồn | Observable outcome |
|---|---|---|---|---|
| `SYS-FR-001` | Route `/hieu-he-thong` tích hợp với shell/đăng nhập LawVN | P0 | R/P | Điều hướng từ workspace và deep link chạy |
| `SYS-FR-002` | Lesson catalog lọc theo quyền server-side | P0 | R/P | Guest không nhận nội dung admin trong payload |
| `SYS-FR-003` | Lesson viewer có 3 vùng sidebar / stage / panel | P0 | O/P | Tương thích breakpoint xác định |
| `SYS-FR-004` | Stage render SVG isometric 2.5D node/cạnh/nhãn | P0 | R/P | Bài L01 có scene thật, không là ảnh tĩnh |
| `SYS-FR-005` | Next/Back/Jump chọn step | P0 | O/R | Cùng `activeStepId` cập nhật 4 vùng |
| `SYS-FR-006` | Pause/Play/Replay animation | P0 | O/R | Dừng/khởi động đúng, không race |
| `SYS-FR-007` | Packet chạy trên edges với legend | P0 | O/R | Màu/nhãn request/response/fallback |
| `SYS-FR-008` | Click/hover/focus node mở Inspector | P0 | R/P | Node có giải thích và trạng thái phù hợp |
| `SYS-FR-009` | Metrics cards có nguồn/đơn vị/nhãn minh họa | P0 | O/P | Không metric nào giả dạng production |
| `SYS-FR-010` | Nội dung khác nhau theo audience/permission | P0 | R | Guest/lawyer/admin/dev thấy đúng giới hạn |
| `SYS-FR-011` | Zoom-to-fit/pan hợp lý trên desktop | P1 | R/P | Không che nội dung, có Reset view |
| `SYS-FR-012` | Mobile touch hỗ trợ chạm chọn node/swipe timeline | P0 | R | 375/390 px dùng không cần hover |
| `SYS-FR-013` | Keyboard navigation/ARIA/reduced motion | P0 | P | Có equivalent cho click/hover/motion |
| `SYS-FR-014` | Ghi và khôi phục tiến độ bài học phù hợp chế độ đăng nhập | P1 | P | Không rò lịch sử người khác |
| `SYS-FR-015` | Chi tiết step có ví dụ input/processing/output/failure | P0 | R/P | Nội dung bám vào một trường hợp cụ thể |
| `SYS-FR-016` | Trạng thái `not_ready`, `loading`, `empty`, `failed` | P0 | P | Không canvas trắng vô hạn |
| `SYS-FR-017` | Asset/version invalidation theo release | P1 | P | Không ghép old lesson với new schema |
| `SYS-FR-018` | Tìm bài học/chủ đề trong catalog | P2 | O/P | Tìm text tiếng Việt có dấu/không dấu |
| `SYS-FR-019` | Kiểm tra hiểu biết sau bài học | P1 | P | Mục tiêu/đáp án tương ứng nội dung đã học |
| `SYS-FR-020` | Provenance link nội bộ từ node đến quy trình code đã kiểm chứng | P1 (dev) | P | Không khẳng định code path không tồn tại |
| `SYS-FR-021` | Sơ đồ nhiều lớp nhưng không chia sẻ data sai quyền | P0 | R/P | Không phát tán API topology qua tệp public |
| `SYS-FR-022` | Visual regression/E2E/permission matrix | P0 | P | CI có test report xác minh |

### A7.1. Rule of synchronization

`LessonState.activeStepId` là **single source of truth**. Các thành phần sau phải đọc cùng một step: `{scene, visibleNodes, visibleEdges, animation, metrics, narration, panel, objectives, timeline}`. Không được tạo nhiều state step rời rồi tự đồng bộ bằng timeout.

### A7.2. Rule of metric integrity

Metric có `source_type`: `illustrative` / `snapshot` / `live`.

- `illustrative`: giá trị do tác giả bài học khai báo, có nhãn hiển thị “Dữ liệu minh họa”; không dùng với tên “latency của LawVN”.
- `snapshot`: dữ liệu đã được xuất và xác nhận ở thời điểm `observed_at`, có nguồn và version, **không** gắn “thời gian thực”.
- `live`: chỉ khi backend có telemetry API và permission đọc; bắt buộc hiển thị đồng hồ và trạng thái lỗi/stale. **Không yêu cầu cho v1.**

### A7.3. Motion rules

- Mỗi `flow` có `from`, `to`, `kind`, `durationMs` (đề xuất 800–1800 ms), `repeat`, `startDelayMs`, `id` duy nhất.
- `playbackState` = `playing | paused | completed | reduced_motion`.
- On step change: dừng animation cũ, giải phóng timer/requestAnimationFrame, reset selectedNode khi node không còn có mặt.
- `Replay` đưa animation và event thuộc step trở về thời điểm 0, **không** xóa progress lưu.
- Khi tab mất focus: cho phép pause để giảm CPU; khôi phục theo quy tắc rõ, không nhân đôi timer.
- Với `prefers-reduced-motion: reduce`: giữ đường nối/nhãn và trạng thái cuối; mọi thông tin vẫn đọc được.
- Animation chỉ biểu thị quan hệ đã khai báo, không đại diện cho network request thật nếu không có telemetry.

## A8. Interaction contract — bảng chuyển trạng thái

| Event | Precondition | State transition | UI | Failure/edge case |
|---|---|---|---|---|
| `OPEN_LESSON(id)` | lesson tồn tại, đã authorize | `idle → loading → ready(step0)` | Load schema, fit view | 403/404/validation error có thông báo |
| `STEP_NEXT` | `ready`, chưa đến cuối | `step_i → step_i+1` | Scene + panel + timeline cập nhật cùng lúc | At final: hoàn thành, không tăng tràn index |
| `STEP_PREV` | `ready`, i>0 | `step_i → step_i-1` | Cập nhật đồng bộ | At first: nút disabled |
| `STEP_GOTO(id)` | id thuộc lesson allowed | `current → target` | Thanh tiến độ phản ánh đã xem/chưa xem | Không cho bypass quiz bắt buộc nếu có |
| `SELECT_NODE(id)` | node thuộc step hiện tại | `selectedNode=id` | Inspector, focus/outline | Node ẩn: ignore và log debug tối thiểu |
| `PAUSE` | playback đang chạy | `playing → paused` | Paused visual | Chỉ dừng animation, không ngăn navigation |
| `RESUME` | paused | `paused → playing` | Tiếp tục tại offset hợp lệ | Nếu bước đổi, không resume flow cũ |
| `REPLAY` | ready | reset step animations | Chạy lại step hiện tại | Không reset toàn khóa học |
| `TOGGLE_SIDEBAR` | mọi kích thước | open/closed | Stage tự co/giãn | Không che nút Next |
| `TOGGLE_INSPECTOR` | node đã chọn | open/closed | Tooltip/panel tùy viewport | Escape đóng, focus trở về node |
| `SET_VIEWPORT` | ready | giữ step, cập nhật fit | Desktop ↔ mobile layout | Không restart lesson, không mất progress |
| `ROLE_CHANGED` | backend session thay đổi | reauthorize/fetch | Thoát nội dung không còn quyền | Không giữ protected content trong client cache |
| `LOAD_FAILED` | request lỗi | `loading → failed` | Retry + thông điệp | Không retry vô hạn |

**State invariants:**

- `stepId` luôn thuộc `lesson.steps`; mọi `nodeId` của `edge` và `flow` phải tồn tại.
- Một flow hướng dẫn có thể bị ẩn do permission, nhưng không làm phát sinh “cạnh trơ” trong scene.
- Chuyển role phải xóa dữ liệu content đặc quyền khỏi state và bộ nhớ client theo chính sách xác thực.
- Không lưu answer/quiz/nội dung riêng của user vào public CDN cache.

## A9. Lesson L01 — kịch bản nghiệp vụ tối thiểu bắt buộc

**ID:** `lawvn-answer-provenance-v1`  
**Tên:** “Từ câu hỏi đến câu trả lời có căn cứ”  
**Bản chất:** bài học giải thích khái niệm; chỉ đổi nhãn sang “Đây là cách LawVN đang triển khai” nếu từng code path được xác nhận.  
**Tình huống minh họa:** “Tôi đang thử việc. Công ty yêu cầu thử việc quá lâu; quy định nào áp dụng cho tôi?”  
**Phạm vi:** không trả lời một kết luận pháp lý cụ thể chưa tra cứu nguồn. Bài học giải thích *cơ chế*; muốn chèn nguyên văn Điều–Khoản–Điểm phải kiểm chứng nguồn và ngày hiệu lực.

| Step ID | Tên / mục tiêu một câu | Node/edge focus | Hành vi nhìn thấy | Nội dung panel / đầu ra | Failure branch |
|---|---|---|---|---|---|
| `s01` | Người dùng đưa câu hỏi | `user`, `ui` | Packet `question` từ user tới UI | Xác nhận đầu vào, câu hỏi, ngày hỏi | Câu hỏi quá mơ hồ |
| `s02` | Nhận diện thông tin cần bảo vệ | `ui`, `privacy_gate` | Packet màu riêng qua gate | Phân loại dữ liệu theo chính sách thực tế; thông báo về redaction | Thiếu consent / không cho phép route |
| `s03` | Xác định phạm vi và ngày áp dụng | `privacy_gate`, `time_scope` | Node “thời điểm” sáng | Phân biệt luật tại ngày sự kiện và luật hiện hành | Người dùng không nêu ngày |
| `s04` | Truy xuất căn cứ | `time_scope`, `retriever`, `law_store` | Query và response gắn màu | Tài liệu, phiên bản, hiệu lực; chưa tự coi mọi match là đúng | Không tìm được căn cứ |
| `s05` | Sinh câu trả lời có giới hạn | `retriever`, `model` | Context packet đi tới model | Model dự thảo dựa trên căn cứ; không tự bịa Điều–Khoản | Kết quả không đủ chắc |
| `s06` | Đối chiếu citation | `model`, `citation_check` | Kiểm tra citation, có nhánh fail | Căn cứ có điều/khoản/điểm và ngày hiệu lực cần đối chiếu | Citation sai/mất hiệu lực |
| `s07` | Trả kết quả hoặc chuyển chuyên gia | `citation_check`, `answer`, `lawyer_review` | Fork pass/fail | Khách nhận câu trả lời có nguồn hoặc nhận cảnh báo, đường chuyển chuyên gia khi được phép | Backend chậm / hàng đợi chờ |

**Yêu cầu làm rõ vai trò:**

- **Guest:** nhấn mạnh ý nghĩa kiểm tra văn bản hiệu lực và những điều AI có thể không biết; chỉ 4–5 bước rút gọn (có thể nhóm `s02+s03`, `s05+s06`), không show model identifier hoặc topology thật.
- **Lawyer:** mở đủ các bước nghiệp vụ cần thiết; bổ sung “quy trình kiểm chứng, tình tiết và ca chuyển duyệt”, không đưa dữ liệu hồ sơ khách thật vào ví dụ.
- **Admin:** thêm lesson khác về ingestion, OCR, phê duyệt và rollback; **không** mặc định quyền xem mọi hội thoại.
- **Dev:** mở thông tin API/queues/db ở mức được phép; file path/source mapping chỉ hiện khi quyền cho phép; phân biệt cơ chế có thật và mock.

### A9.1. “Biến động kịch bản” thay vì hứa hệ thống hoàn hảo

Trong bài học L01, người dùng có thể chọn một nhánh minh họa trong các tình huống: `có căn cứ`, `không tìm được`, `văn bản đã hết hiệu lực`, `dữ liệu nhạy cảm`, `API chưa sẵn sàng`. Mỗi nhánh phải có nguyên nhân và outcome khác nhau, không phải đổi màu ngẫu nhiên.

Đối với demo: nhánh failure mô phỏng được chấp nhận nếu gắn nhãn **Mô phỏng tình huống**. Không được tuyên bố “đã bảo vệ toàn bộ dữ liệu A/B” hoặc “đã ngăn mọi hallucination” khi chưa có kiểm thử bằng chứng.

### A9.2. Mini quiz (đề xuất)

Câu hỏi sau bài: “Một câu trả lời có tên luật nhưng không chứng minh được điều khoản còn hiệu lực tại ngày sự kiện đã đủ tin cậy chưa?” → đáp án mục tiêu “Chưa”; giải thích cần kiểm chứng nguồn, phiên bản, thời điểm áp dụng. Không đánh giá pháp lý theo số đo tự bịa.

## A10. Thiết kế dữ liệu bài học / content contract

**Nguyên tắc:** bài học là **data**, renderer là **engine**. Không hardcode từng tình huống thành component riêng; mỗi bước chỉ mô tả hiện cảnh, diễn giải, metric, focus, animation, nhánh và permission. Tránh đưa HTML tùy ý từ backend.

### A10.1. Typescript interface đề xuất (không khẳng định là schema hiện hữu)

```ts
export type Audience = 'public' | 'public_plus' | 'legal_workflow' | 'operations' | 'engineering';
export type MetricSource = 'illustrative' | 'snapshot' | 'live';
export type NodeKind =
  | 'person' | 'browser' | 'api' | 'privacy_gate' | 'clock' | 'retriever'
  | 'database' | 'model' | 'validator' | 'lawyer' | 'document' | 'queue';
export type FlowKind = 'request' | 'response' | 'lookup' | 'evidence' | 'warning' | 'error';

export interface DiagramNode {
  id: string;
  kind: NodeKind;
  label: string;
  position: { x: number; y: number; z?: number }; // logical isometric grid
  description: string;                      // plain text, never raw HTML
  contentAccess?: Audience[];               // server enforces; UI for defense in depth
  sourceRef?: string;                       // only approved, non-secret reference
}
export interface DiagramEdge {
  id: string;
  from: string;
  to: string;
  label?: string;
  kind: FlowKind;
  direction: 'forward' | 'reverse' | 'bidirectional';
}
export interface FlowAnimation {
  id: string;
  edgeId: string;
  kind: FlowKind;
  durationMs: number;
  delayMs?: number;
  loop?: boolean;
}
export interface LessonMetric {
  id: string;
  label: string;
  value: string | number;
  unit?: string;
  sourceType: MetricSource;
  observedAt?: string;
  sourceRef?: string;
  explanation?: string;
}
export interface LessonStep {
  id: string;
  title: string;
  scenario: string;
  explanation: string;
  caution?: string;
  visibleNodeIds: string[];
  visibleEdgeIds: string[];
  focusNodeIds?: string[];
  animations: FlowAnimation[];
  metrics: LessonMetric[];
  objectiveIds?: string[];
  branchIds?: string[];
}
export interface LessonDefinition {
  schemaVersion: 1;
  id: string;
  revision: string;
  title: string;
  summary: string;
  status: 'draft' | 'published';
  audience: Audience;
  evidenceStatus: 'conceptual' | 'code_verified' | 'telemetry_verified';
  steps: LessonStep[];
  nodes: DiagramNode[];
  edges: DiagramEdge[];
  objectives: { id: string; text: string }[];
  sourceRefs?: string[]; // documented references, not credentials
  durationEstimateMin?: number;
}
```

### A10.2. Ví dụ payload nhỏ nhất để agent triển khai test

```json
{
  "schemaVersion": 1,
  "id": "lawvn-answer-provenance-v1",
  "revision": "r1",
  "title": "Câu hỏi đến câu trả lời có căn cứ",
  "summary": "Mô phỏng các bước truy xuất và kiểm chứng trích dẫn",
  "status": "published",
  "audience": "public",
  "evidenceStatus": "conceptual",
  "nodes": [
    { "id": "user", "kind": "person", "label": "Người hỏi", "position": { "x": 0, "y": 0 }, "description": "Đặt câu hỏi pháp luật" },
    { "id": "ui", "kind": "browser", "label": "LawVN", "position": { "x": 2, "y": 0 }, "description": "Tiếp nhận câu hỏi" }
  ],
  "edges": [
    { "id": "q1", "from": "user", "to": "ui", "kind": "request", "direction": "forward" }
  ],
  "objectives": [
    { "id": "obj1", "text": "Biết vì sao cần kiểm tra căn cứ và thời điểm" }
  ],
  "steps": [
    {
      "id": "s01",
      "title": "Người dùng đặt câu hỏi",
      "scenario": "Tôi muốn hỏi về thời gian thử việc",
      "explanation": "Hệ thống tiếp nhận nội dung câu hỏi trước khi tìm văn bản liên quan.",
      "visibleNodeIds": ["user", "ui"],
      "visibleEdgeIds": ["q1"],
      "focusNodeIds": ["ui"],
      "animations": [
        { "id": "a1", "edgeId": "q1", "kind": "request", "durationMs": 1100, "loop": true }
      ],
      "metrics": [
        { "id": "m1", "label": "Trạng thái", "value": "Đang tiếp nhận", "sourceType": "illustrative" }
      ]
    }
  ]
}
```

**Ví dụ JSON chỉ là fixture 1 bước cho test schema.** Bản `L01` nghiệm thu phải có đầy đủ các bước ở §A9 (hoặc biến thể rút gọn theo role) và có hình khối/animation tương ứng.

### A10.3. Validation rules bắt buộc

- `schemaVersion=1` do parser được hỗ trợ; revision bắt buộc khi nội dung thay đổi.
- `id` không trùng; vị trí hữu hạn; node/edge reference phải toàn vẹn.
- `visibleEdgeIds` chỉ chứa edges mà hai đầu tồn tại và được render hoặc có lý do hiển thị riêng.
- `animations` phải tham chiếu `visibleEdgeIds` trong step.
- Text được escape, không `dangerouslySetInnerHTML` với payload không tin cậy.
- Field quyền được kiểm tra bởi server/filter; một fixture public không chứa node protected.
- Nếu metric `snapshot/live`, yêu cầu sourceRef và observedAt có thể kiểm chứng.
- `durationMs` phải trong range hợp lý, chống tạo quá nhiều animation/DOM nodes.
- Event ID và lesson progress có version để không trộn dữ liệu sau migration.

## A11. UI/UX theo breakpoint và hành vi chạm

### A11.1. Desktop rộng ≥ 1280px [P]

```text
┌────────────────────────────────────────────────────────────────────────────┐
│ LawVN shell/header                      [Tên bài] [Role hiện có] [Trợ giúp] │
├──────────────┬────────────────────────────────────────────┬─────────────────┤
│ LEARN        │ STAGE                                     │ EXPLANATION     │
│ - Module     │ [Metric A][Metric B][Metric C]  [Replay]  │ STEP 3/7       │
│ - Lesson     │                                            │ Tình huống     │
│ - Progress   │     Isometric scene + moving packets       │ Giải thích     │
│              │                                            │ Rủi ro/nguồn   │
│              │ [Legend] [Zoom] [Reset]                    │                 │
│              ├────────────────────────────────────────────┤ [Back] [Next]   │
│              │ TIMELINE ①—②—③—④—⑤—⑥—⑦               │                 │
└──────────────┴────────────────────────────────────────────┴─────────────────┘
```

- Nếu đã có outer sidebar LawVN, lesson sidebar phải **collapse/replace** theo cùng shell; không xếp hai sidebar cố định.
- Vùng stage ưu tiên lớn nhất, panel phải dùng `max-width` để không chèn vào canvas.
- Canvas có `zoom to fit` khi mở bài hoặc resize; cho phép pan/zoom nhưng không vô tình làm mất vị trí đọc.
- Card metric đặt trên canvas/stage, không che node và nhãn.

### A11.2. Tablet 768–1279px [P]

- Lesson list thu gọn thành drawer hoặc danh sách popover.
- Stage lên đầu, panel giải thích đặt dưới stage hoặc sang drawer một phần; timeline luôn ở khu vực liên quan stage.
- Chỉ có **một panel chồng** mở mỗi lúc để tránh che nội dung.
- Không bắt buộc 3 cột song song khi dưới 1280 px.

### A11.3. Mobile 320–767px [P]

```text
┌─────────────────────────┐
│ ☰  Hiểu hệ thống    ?   │
│ Bài 1: Câu hỏi → trả lời│
│ Bước 2/7                │
├─────────────────────────┤
│ [Metric] [Metric]  →    │
│                         │
│  [SVG / Fit / Tap node] │
│                         │
│ [Legend]                │
├─────────────────────────┤
│ ① ② ③ ④ ⑤ ⑥ ⑦  →       │
├─────────────────────────┤
│ Tên bước                │
│ 2–4 câu giải thích      │
│ [Chi tiết node...]      │
│ [Trước]       [Tiếp]    │
└─────────────────────────┘
```

- Scene phải co về viewport nhưng giữ khả năng đọc; nếu chữ trong node quá nhỏ, dùng label HTML ngoài node hoặc click/tap mở sheet.
- Dùng `tap` thay `hover`. Tối thiểu 44×44 CSS px cho mục tiêu tương tác chính [P].
- Drawer/sidebar không khóa cuộn toàn bộ trang khi đóng và có focus trap đúng khi mở.
- Timeline nhiều bước vuốt ngang; có indicator vùng còn tiếp, không để nút Next trôi khỏi màn hình.
- Khi quay dọc/ngang: giữ `lessonId`, `activeStepId`, state đã hoàn thành và lựa chọn node nếu còn hợp lệ.

### A11.4. Accessibility & localization

- Tất cả button có accessible name tiếng Việt; icon mic/pause/replay không chỉ hiện màu.
- Mọi bước có mô tả bằng text độc lập với màu/animation; không chỉ dựa vào chấm chạy để truyền đạt ý nghĩa.
- Hỗ trợ Tab/Shift+Tab, Enter/Space, Escape, Arrow Left/Right với focus khi phù hợp; không cướp phím khi user đang ở text input.
- Không dùng màu đỏ/lục là cách phân biệt duy nhất; có icon/nhãn trạng thái.
- `aria-live=polite` chỉ cho thông báo đổi bước ngắn, không đọc lại toàn trang liên tục.
- Giao diện v1 tiếng Việt; `locale` được tách khỏi lesson identity để bổ sung ngôn ngữ sau.
- Theme light/dark dùng chung design tokens; tôn trọng reduced motion và high contrast.

## A12. Mô hình thực thi, integration và an toàn

### A12.1. Architecture contract đề xuất

```text
LawVN app shell / authenticated session
  └─ GET /hieu-he-thong (public shell)
       ├─ Lesson catalog UI ──► authorized catalog query
       ├─ Lesson viewer ──────► authorized lesson content
       │    ├─ scene renderer 2.5D (SVG)
       │    ├─ step state machine
       │    ├─ playback controller
       │    ├─ inspector + explanation + metrics
       │    └─ progress write (if authenticated)
       └─ audit/telemetry [no sensitive content by default]

Source-of-truth: editorial lesson definitions + checked content provenance.
Server: identity/authorization/redaction/data filtering.
Client: visuals, navigation, interaction — never authoritative permission checks.
```

Đây là **mô hình logic**, không phải file path/API đã được xác nhận. Code agent phải survey repo để quyết định dùng file lessons được build tĩnh hay API riêng. Public lessons có thể dùng static JSON (chỉ khi chắc chắn không lộ protected payload), còn protected lessons không được nằm trong public frontend bundle.

### A12.2. API contract logic (route tùy thuộc discovery)

| Operation | Auth & permission | Response | Error case |
|---|---|---|---|
| `GET /api/system-lessons` | Public/registered | catalog đã lọc | 401/403 tùy chính sách |
| `GET /api/system-lessons/:id` | `lesson:view:*` | lesson đã redacted | 404 đối với ID không tồn tại, 403 hoặc 404 nhất quán khi không được quyền |
| `GET /api/system-lessons/:id/progress` | Auth + own resource | progress/revision | 401/403 |
| `PUT /api/system-lessons/:id/progress` | Auth + own resource | server-validated progress | 400 malformed, 409 version conflict |

Với guest: state tiến độ chỉ lưu trong phiên hiện tại nếu được phép; không định danh xuyên thiết bị. Nếu localStorage chứa tiến độ anonymous, không coi đó là bằng chứng một người đã hoàn thành khóa học hoặc quyền truy cập.

### A12.3. Bảo mật thông tin kỹ thuật

**Không bao giờ đưa vào client payload:** API keys, env vars, service tokens, prompt nội bộ, private connection string, dữ liệu người dùng khác, nội dung hồ sơ đang duyệt, logs chi tiết có PII, policy bypass, endpoint quản trị chưa công khai. Hạ tầng tên sản phẩm/cloud vendor chỉ đưa vào diagram protected khi được duyệt phát hành thông tin; ưu tiên khái niệm “Dịch vụ truy xuất” với khách.

Bắt buộc kiểm thử **IDOR** cho lesson ID, step deep-link, progress, thumbnail, JSON static/CDN, sourceRef và role switching. Cảnh báo: ẩn node bằng CSS hoặc lọc array trong browser **không phải kiểm soát truy cập**.

### A12.4. Provenance và tình trạng sơ đồ

Mỗi lesson có `evidenceStatus`:

- `conceptual`: minh họa ý tưởng; chưa xác minh mã hoặc vận hành.
- `code_verified`: có commit/ref/code paths đã đối chiếu (không cần lộ path cho guest).
- `telemetry_verified`: có số liệu quan sát, nguồn và thời gian xác minh.

Chỉ được đổi trạng thái sau review; trước release cần artifact mapping `step_id → component/API → evidence` trong gói nội bộ. Khi code path đổi, đánh dấu “cần rà soát” và không âm thầm tiếp tục khẳng định phiên bản cũ.

## A13. Non-functional requirements

| ID | Yêu cầu đề xuất | Tiêu chí kiểm thử / giới hạn |
|---|---|---|
| `SYS-NFR-01` | Security | Deny-by-default; không lộ protected lesson payload ở guest |
| `SYS-NFR-02` | Accessibility | Keyboard/ARIA/reduced-motion; test manual + automated |
| `SYS-NFR-03` | Responsive | 320, 375, 390, 768, 1024, 1280, 1727 px; không overflow ngoài cuộn có chủ ý |
| `SYS-NFR-04` | Initial load | Đo LCP/INP trên thiết bị mục tiêu; **đề xuất** LCP p75 ≤2.5s cho trang tĩnh v1; không coi là đã đạt |
| `SYS-NFR-05` | Smoothness | Đo frame drops/FPS trên thiết bị thực; giảm/loại animation ngoài viewport |
| `SYS-NFR-06` | Stability | Rapid Next/Back/Replay không tạo timer leak hoặc crash |
| `SYS-NFR-07` | Determinism | Cùng lesson revision + step + branch tạo cùng graph/metrics text |
| `SYS-NFR-08` | Observability | Log lesson_id, step_id, event, build/revision, error code; không log nội dung câu hỏi tư vấn |
| `SYS-NFR-09` | Internationalization readiness | Không hardcode chuỗi trong scene renderer; tiếng Việt đầy đủ |
| `SYS-NFR-10` | Compatibility | Ưu tiên browser phổ biến được dự án hỗ trợ; test touch và keyboard |
| `SYS-NFR-11` | Testability | Schema validator, unit state machine, E2E interaction, screenshot diff |
| `SYS-NFR-12` | Reversibility | Feature flag mới; rollback route/module không phá chat, backend luật, tài liệu |

## A14. Visual and functional acceptance tests

| AC | Setup/action | Expected result |
|---|---|---|
| `SYS-AC-01` | Guest mở trang `/hieu-he-thong` | Thấy catalog public và L01, không thấy dữ liệu protected |
| `SYS-AC-02` | Guest truy cập URL lesson operations | 403/404/redirect hợp lý, không có payload ops trong Network |
| `SYS-AC-03` | Thay cookie/selected persona thành `admin` nhưng backend vẫn guest | Không được cấp protected lesson hoặc progress của admin |
| `SYS-AC-04` | Mở L01, Next 3 lần | 4 vùng đồng bộ `activeStepId` và nội dung step |
| `SYS-AC-05` | Back từ step 1 | Không âm index, nút disabled |
| `SYS-AC-06` | Chọn step ở timeline | Stage, metric, panel cùng cập nhật, không hiện dữ liệu step cũ |
| `SYS-AC-07` | Click/tap node | Inspector đúng ID/nội dung, Escape đóng trên desktop |
| `SYS-AC-08` | Pause trong lúc flow chạy | Gói tin đứng lại; Resume không nhân đôi packet |
| `SYS-AC-09` | Replay 10 lần và chuyển step nhanh | Không leak timer, animation đúng scene cuối |
| `SYS-AC-10` | Bật reduced-motion | Scene đọc được, thông tin không phụ thuộc animation |
| `SYS-AC-11` | Kéo viewport từ 1727 xuống 375 | Chuyển sang bố cục mobile, không mất step |
| `SYS-AC-12` | Trên mobile, chạm node và vuốt timeline | Hoạt động không cần hover |
| `SYS-AC-13` | Mất mạng khi tải lesson | Lỗi có Retry; không hiện spinner vô hạn |
| `SYS-AC-14` | Payload có edge trỏ node không tồn tại | Validator từ chối, không crash toàn app |
| `SYS-AC-15` | Payload chứa `<script>` trong description | Render như text; không thực thi script |
| `SYS-AC-16` | Role bị thu hồi khi tab còn mở | Dữ liệu protected không còn xem được sau reauth/revalidation |
| `SYS-AC-17` | Mở guest lesson bằng devtools Network | Không có secrets, token, private topology trong response/assets |
| `SYS-AC-18` | Metric mock hiển thị | Có nhãn “Dữ liệu minh họa” và đơn vị/ý nghĩa |
| `SYS-AC-19` | Guest refresh/reopen L01 | Tiến độ hoạt động đúng chính sách session; không xem của user khác |
| `SYS-AC-20` | Build/lint/test và visual regression | Có báo cáo pass/fail đầy đủ, ảnh desktop/mobile, không claim pass khi không chạy |

---

# PHẦN B — NGHIÊN CỨU REPO VÀ QUYẾT ĐỊNH KỸ THUẬT CÓ ĐIỀU KIỆN

## B1. Repositories được kiểm tra — trạng thái ngày 22/11/2026

| Repository | Khả năng phù hợp theo README/source metadata đã đọc | Công nghệ | Tình trạng giấy phép xác minh |
|---|---|---|---|
| [Designed to Scale](https://designed-to-scale.vercel.app/) | Benchmark screenshot / UX | Chưa audit source gốc | **Chưa xác minh repo gốc công khai có license** |
| [ravichow/system-design-labs](https://github.com/ravichow/system-design-labs) | Course, vector isometric, metrics, flow packets, Design Lab | React 19, TypeScript, Vite, SVG 2.5D theo README | Không tìm thấy `LICENSE` tại root khi kiểm tra; **không tự sao chép** |
| [vsthakur101/scale-atlas](https://github.com/vsthakur101/scale-atlas) | Lessons/steps/metrics/animated scenes; rất sát UI tham chiếu | TypeScript, Vite; README nêu `src/course/lessons` | Không tìm thấy `LICENSE` tại root; **không tự sao chép** |
| [Mjebreen/scaleboard](https://github.com/Mjebreen/scaleboard) | Scene DSL, editor, 96 components, animate packets, present steps | Vite, JavaScript/DOM frontend theo repo | Không tìm thấy `LICENSE` tại root; **không tự sao chép** |
| [DaanV2/isometric-diagrams](https://github.com/DaanV2/isometric-diagrams) | Isometric SVG, YAML schema, groups/typed edges, node inspect, viewer | Svelte 5 / SvelteKit | `LICENSE` MIT đã đọc, phải giữ notice |
| [xyflow/xyflow](https://github.com/xyflow/xyflow) | React Flow: node/edge interaction, pan/zoom/custom node | React/TypeScript | MIT theo README chính thức |

**Ghi chú bằng chứng:** Tôi đã đọc `README.md`, `package.json` và thử truy xuất `LICENSE` qua GitHub đối với bốn repo đầu. Việc không thấy file `LICENSE` tại root **không đủ để chứng minh toàn bộ project không có bất cứ cấp phép nào**; code agent phải kiểm tra mọi notice/giấy phép và lịch sử tại commit cụ thể trước khi dùng.

### B1.1. Đọc repo như mẫu học, không copy mù

- `scale-atlas`: học cấu trúc lesson → steps → metrics → objectives → UI state; đọc `src/course/lessons` và các file engine có thật trong branch đang checkout. Tên file từ README có thể đổi theo commit.
- `scaleboard`: học mô hình graph declarative và scene DSL, trình diễn theo bước; ưu tiên chuyển thành schema LawVN riêng thay vì copy code.
- `system-design-labs`: học cách gắn packet/cable với ý nghĩa, dữ liệu telemetry mô phỏng, bước giảng giải.
- `isometric-diagrams`: có thể nghiên cứu code vì MIT, nhưng **không nhất thiết đưa SvelteKit vào React/Vite/Next app hiện có**. Tách thuật toán SVG projection khỏi framework hoặc chọn React Flow nếu repo LawVN đã có React.
- `React Flow`: suitable khi cần editor/graph nhiều node; không mặc định có isometric 2.5D và lesson semantics.

### B1.2. Quyết định công nghệ ADR-001 [P]

**Mặc định:** SVG 2.5D isometric + declarative lesson schema + step state machine dùng framework hiện hữu của LawVN.

**Chỉ dùng Three.js/WebGL nếu** POC chứng minh yêu cầu quay camera 3D, occlusion/dynamic lighting thực, scene hàng nghìn vật thể hoặc tương tác 3D thực không thể đạt với SVG. Các ảnh hiện tại **chưa yêu cầu** những điểm đó.

**Chỉ tích hợp nguyên package code thứ ba nếu:** license hợp lệ; build/test tương thích; bundle/perf chấp nhận được; review security; không làm thay đổi hệ auth. Khuyến nghị làm spike độc lập trước khi chọn engine.

### B1.3. Checklist audit candidate

1. Pin repository URL + commit SHA + license + transitive dependencies.
2. Build/test được trên môi trường sạch; log thời gian và bundle.
3. Dựng đúng 1 scene LawVN gồm 6–8 node và 7 steps; cần thay đổi bao nhiêu code để đổi nội dung?
4. Có click/tap/keyboard/reduced-motion; có thể render text tiếng Việt không?
5. Có thể lọc protected nodes **trước khi payload đến client** không?
6. Animation pause/replay/rapid stepping có leak hay lệch không?
7. Screenshot 375/768/1727 so sánh bố cục; kiểm tra trình duyệt phổ biến.
8. Báo cáo trade-offs bằng dữ liệu; không chốt dựa theo số star hoặc ảnh README.

---

# PHẦN C — CACHE & NGỮ CẢNH ỔN ĐỊNH CHO AI CODING AGENT

## C1. Hai loại cache KHÁC NHAU

**(1) Prompt cache của code agent:** tái sử dụng phần **prefix token giống hệt** giữa các request ở nhà cung cấp model hỗ trợ. Mục tiêu: giảm token input tính lại, độ trễ/chi phí xử lý ngữ cảnh. Không phải HTTP cache và không làm code tốt hơn tự động.

**(2) App cache của LawVN:** cache static assets, content bài học, metadata theo version và permission; mục tiêu tốc độ UI. Cấu hình HTTP/CDN/React Query/SWR... tùy stack và security. Không dùng chung metric “cache hit” cho hai cơ chế.

**(3) Cache mô phỏng trong bài học Caching:** chỉ là **nội dung giảng dạy** từ site tham chiếu; không phải bằng chứng app LawVN hiện có Redis hoặc CDN edge caching.

## C2. Chiến lược tối ưu prompt cache (đúng theo cơ chế, không hứa tỉ lệ tuyệt đối)

Tài liệu OpenAI hiện tại mô tả cache hoạt động trên **prefix giống hệt**, với điều kiện về model, tool schema, prompt setting, breakpoints và thời gian lưu. Thay đổi một phần đầu có thể giảm vùng tái sử dụng. Xem nguồn chính thức: https://developers.openai.com/api/docs/guides/prompt-caching và https://developers.openai.com/api/docs/guides/keep-prefix-unchanged.

### C2.1. Bố trí context theo thứ tự bất biến → thay đổi

```text
[STABLE PREFIX]                 ← versioned, exact text across turns
  1. System/tool instructions (platform-managed)
  2. Repo coding standards / security policies / definition of done
  3. This BA spec: Part A stable, validated interface contracts
  4. Approved schema / role mapping / verified architecture snapshot
  5. Tool definitions in stable order (if agent runtime allows)
[CACHE BREAKPOINT if supported by chosen API/model]
  6. Dynamic discovery: repo diffs, logs, build errors
  7. Current task ID, changed paths, current test output
  8. Next action / acceptance criteria for this task
```

**Không đặt ở đầu prefix:** timestamp mỗi turn, progress/status thay đổi, git diff, random ID, ngữ cảnh riêng theo người dùng, tool output mới, screenshot chưa xử lý, nhắc đi nhắc lại toàn bộ tài liệu nhưng mỗi lần sửa vài chữ.

### C2.2. Cách agent nhận task

- Luôn dùng bản spec đã pin phiên bản `v1.0` làm base; cập nhật bằng `CHANGELOG/DECISIONS` ở cuối hoặc file riêng, không sửa text prefix giữa phiên làm việc.
- Tránh đổi tên/order tool và schema giữa các lần gọi khi không cần.
- Dùng `append-only` hội thoại/tool output khi runtime hỗ trợ; nếu compact/summarize, biết rằng prefix reuse có thể giảm.
- Phân nhỏ nhiệm vụ theo **vertical slice**: một task có các file được phép sửa, test, output. Không phải mỗi turn nạp lại một bản BA được viết lại.
- Khi đã xác nhận kiến trúc thật, tạo một `REPO_FACTS_LOCKED.md` ổn định gồm file paths, framework, schemas, constraints, commands với git commit SHA. Không ghi vào phần ổn định dữ liệu nhạy cảm.
- Với OpenAI API, chế độ breakpoint/TTL/cache key phụ thuộc phiên bản model và API. **Không hardcode một cấu hình từ tài liệu này mà không đọc docs cho model đang sử dụng.**

### C2.3. Công thức đo, không dùng khẩu hiệu “cache hit tối đa”

```text
prompt_cached_token_ratio = sum(cached_input_tokens) / sum(total_input_tokens)

cache_reuse_on_eligible_prefix = cached_eligible_prefix_tokens
                                  / total_eligible_prefix_tokens

request_cache_hit_rate = requests_with_cached_tokens_gt_0 / eligible_requests

cost_per_accepted_task = (input_cost + cached_write_cost + cached_read_cost
                          + output_cost + tool_cost) / accepted_tasks
```

Các công thức tùy loại usage fields và cách provider tính; token/tỷ lệ đếm theo cùng model, cùng chính sách, không trộn các model khác nhau rồi kết luận. Đếm `total_input_tokens` trong một khoảng task có thể gồm phần không đủ điều kiện cache; **ratio cao không tự động đồng nghĩa chi phí thấp nhất** (prefix quá dài cũng tốn tiền và chiếm context). Dùng cache dashboard và diagnostics chính thức nếu có.

### C2.4. Thí nghiệm A/B để chứng minh hiệu quả

| Nhánh | Setup | Đo |
|---|---|---|
| `Baseline` | Agent nạp tài liệu thay đổi theo từng task; tool order/config thay đổi nếu workflow thực sự đang vậy | cached tokens, tổng token, chi phí, thời gian, số lỗi, pass rate |
| `Stable-prefix` | Pin Part A và repo facts; dynamic suffix, append-only, tool schema ổn định | cùng metrics, cùng bộ task, cùng model |

- Tối thiểu **10 tác vụ tương đương** là ngưỡng thử nghiệm ban đầu [P], chưa đủ làm suy luận thống kê chắc chắn.
- Đo cả **độ chính xác/code quality**: task success, build/test, regression, security. Đừng tăng cache hit bằng cách bỏ bớt thông tin cần thiết.
- Không đặt target như `100% cache hit`, `97%` hoặc `30ms` vì đó là con số bài giảng Caching bên ngoài, không phải KPI khả thi mặc định cho coding agent.

## C3. Application caching: lesson, role và media

| Resource | Chính sách khả thi [P] | Điều phải tránh |
|---|---|---|
| Public compiled SVG/icon/font JS/CSS | Fingerprinted assets, cache lâu, immutable nếu tên có content hash | Không deploy không đổi tên asset nhưng giữ CDN bản cũ |
| Public lesson JSON revisioned | Cache có version/ETag/conditional request | Không nhúng dữ liệu protected vào public JSON |
| Protected lesson payload | `private`, permission-aware, cache theo session nếu được phép; thường `no-store` ở shared cache | Không dùng `public, max-age` qua CDN chung |
| Progress cá nhân | Private/no-store hoặc revalidate theo user/session | Không reuse progress cross-user |
| Live metrics (nếu có về sau) | short TTL, stale marker, RBAC | Không trình bày như live khi chỉ có snapshot |
| Animation state | In-memory client, deterministic by step | Không phát HTTP request theo từng frame |

**Cache invalidation:** key có `lessonId + revision + locale + audience + schemaVersion`, nhưng **authorization phải được kiểm tra thực sự**; một cache key có role không tự làm dữ liệu an toàn. Khi quyền giảm, clear state/query cache phù hợp và reauthorize. Khi nội dung luật thay đổi, cập nhật lesson revision/citation metadata theo review; không tự cache câu pháp lý cũ vô hạn.

---

# PHẦN D — EXECUTION PLAN, QA, HANDOFF CHO CODE AGENT

## D1. Quy trình triển khai bắt buộc — discovery trước implementation

| Gate | Việc thực hiện | Artifact có thể kiểm tra | Không được bỏ qua khi |
|---|---|---|---|
| `G0 Discovery` | Đọc repo, xác nhận framework, route, auth, design tokens, test command; bản đồ thành phần hiện hữu | `DISCOVERY.md` + `REPO_FACTS_LOCKED.md` | Luôn bắt buộc |
| `G1 Security design` | Xác nhận guest / lawyer / admin / dev permission mapping và payload filtering | permission matrix, threat notes, API contract | Có protected content |
| `G2 Engine spike` | One scene, 6–8 nodes, packet flow, panel, Next/Back, touch | POC + screenshot + perf + license assessment | Trước khi chọn engine |
| `G3 Vertical slice` | L01 public end-to-end theo 7 bước + schema validation | E2E + snapshots + demo link/local evidence | Trước khi mở thêm lesson |
| `G4 Role variations` | public/public_plus/lawyer/admin/dev sanitized content | unauthorized request tests | Trước khi bật protected lessons |
| `G5 Hardening` | responsive, keyboard, reduced motion, errors, progress, metrics provenance | test logs + audit findings | Trước release |
| `G6 Publish` | feature flag, changelog, rollback, screenshot desktop/mobile | build artifacts + release notes | Production/demo release |

**Quan trọng:** Đây là thứ tự phụ thuộc kỹ thuật, **không phải cam kết ngày hoàn tất**. Không triển khai G4 trước khi G1 pass; không chọn codebase thứ ba trước license check.

## D2. Task decomposition để giảm context churn

Các work packages có thể chuyển cho code agent độc lập và dùng chung **Part A** làm stable prefix:

| Task | Input tối thiểu | Output phải nộp | Kiểm thử bắt buộc |
|---|---|---|---|
| `TASK-SYS-001` | Repo + Part A / D1 | Discovery, code map, gaps | Lệnh build hiện hữu, route smoke |
| `TASK-SYS-002` | 001 + license refs | Engine ADR + POC 2.5D | render/touch/keyboard/build |
| `TASK-SYS-003` | 002 + §A10 | Schema/types/validator/fixtures | unit invalid refs, XSS |
| `TASK-SYS-004` | 003 + §A8 | Step state controller | rapid step, replay, lifecycle |
| `TASK-SYS-005` | 004 + §A9 | L01 public | 7 steps E2E + provenance label |
| `TASK-SYS-006` | 005 + permission map | Protected variants | guest IDOR and payload inspection |
| `TASK-SYS-007` | UI + screenshots | Responsive + a11y polish | mobile, reduced motion, visual regressions |
| `TASK-SYS-008` | all verified artifacts | docs, release, telemetry, rollback | CI report, demo evidence |

**Không dùng song song nhiều agent sửa chung file lớn** nếu không có ownership rõ. Có thể song song `schema validation` và `UX copy` khi interface đã đóng băng; merge qua tests chứ không qua cảm quan.

## D3. Definition of Ready / Definition of Done

### Ready (không code khi còn thiếu)

- Đã phân biệt `[O]/[D]/[R]/[P]/[U]`, xác nhận yêu cầu lõi v1.
- Đã biết repo, framework, entry route và auth guard thật.
- Đã định nghĩa permission matrix, không dựa vào demo persona.
- Đã chọn engine có license/kiến trúc đủ phù hợp sau spike.
- Đã có source of truth cho lesson L01 và nhãn conceptual vs verified.
- Đã có cách chạy tests hoặc ghi blocker cụ thể.

### Done (phải có bằng chứng)

- Build/lint/typecheck/unit/E2E đã chạy (hoặc blockers được báo trung thực).
- L01 có scene SVG, 7 bước hoặc số bước đã được PO duyệt, legend, metrics đúng nhãn, inspector và timeline đồng bộ.
- Guest không truy cập protected JSON; admin/dev chỉ thấy nội dung được cấp quyền.
- Desktop/tablet/mobile, touch, keyboard, reduced-motion và error state đạt criteria.
- Visual regression có 3 screenshot tương ứng các trạng thái; diff được giải thích.
- Không đổi behavior chat/upload/ASR/document editor cũ ngoài phạm vi.
- Có file thay đổi, test command/output, security notes, rollback, open questions.

## D4. Mẫu báo cáo cuối mỗi task của Code Agent

```markdown
## TASK-SYS-XXX — Implementation Report
### 1. Grounded repository facts
- Branch / commit:
- Framework, route, auth:
- Files inspected:
- Unknowns:

### 2. Changes (scope)
- Changed files:
- Added functions/components:
- Deliberately untouched:

### 3. Evidence
- Build: [command] [exit code] [output excerpt]
- Unit: ...
- E2E: ...
- Security (guest/API/IDOR): ...
- Visual screenshots: path, viewport, state
- Performance: measured numbers + hardware/conditions (or NOT MEASURED)

### 4. Requirement traceability
| FR/AC | implementation reference | evidence | status |

### 5. Cache/cost when relevant
- Provider/model:
- eligible requests:
- cached input tokens:
- total input tokens:
- actual cost / latency comparison:

### 6. Risks / regressions / rollback
- Known failures:
- Unverified claims:
- How to revert:
- Next concrete gate:
```

## D5. Quyết định còn mở — BA phải không giấu

| ID | Câu hỏi / chưa xác minh | Default để tránh chặn thiết kế | Cần chứng cứ nào để chốt |
|---|---|---|---|
| `OPEN-01` | Framework thực tế LawVN là gì? | Reuse existing framework | package.json, route files |
| `OPEN-02` | Route bảo vệ lesson sẽ nằm ở backend nào? | Giữ route hiện hữu, thêm API khi cần | auth/API audit |
| `OPEN-03` | Những phần nào được xem ở lawyer/admin/dev? | Deny-by-default, public L01 | owner approval / threat model |
| `OPEN-04` | Có cho khách thử vai admin ở nội dung demo không? | Chỉ sanitized public demo | PO acceptance |
| `OPEN-05` | Dữ liệu metric nào thật, cái nào minh họa? | V1 chỉ illustrative, labelled | logging/telemetry evidence |
| `OPEN-06` | Đã có kho progress không? | client session cho guest, server cho auth nếu available | schema + privacy policy |
| `OPEN-07` | Bản báo cáo kiến trúc chính xác đến commit nào? | `conceptual` | code audit, evidence mapping |
| `OPEN-08` | Dùng engine bên thứ ba nào? | POC SVG native; so sánh license | spike report |
| `OPEN-09` | Bài học có cần đánh giá định lượng không? | Một quiz cuối L01 | user test |
| `OPEN-10` | Thời gian/chi phí/hiệu quả prompt cache thực tế? | Không giả target hit | usage logs cùng model/provider |

---

# PHẦN E — NGUỒN, GIẤY PHÉP, QUY TẮC DẪN CHỨNG

## E1. Nguồn do chủ sản phẩm cung cấp

1. Ba screenshot Designed to Scale: bài Content Delivery, Caching ở bước vấn đề và bước giải pháp; cung cấp bằng chứng hình thái [O].
2. Ảnh màn “LawVN - Hiểu hệ thống” trong bộ ảnh dự án; nguồn [O].
3. `LawVN_BA_Reverse_Engineering_UX_Requirements_v1.0.md`: tổng hợp BA, 24 chức năng và bảy vai trò; nguồn [D].
4. Bản mô tả BA hiện trạng LawVN do chủ sản phẩm cung cấp: route `/hieu-he-thong`, F20, dữ liệu A/B/C, vai trò; nguồn [D].
5. Yêu cầu mới của chủ sản phẩm: khách chỉ thấy một phần, luật sư một phần, admin/coder sâu hơn; muốn UI tương tác dễ hiểu, chạm/chọn; nguồn [R].

## E2. Liên kết nghiên cứu công khai — kiểm tra 22/11/2026

- **Benchmark website:** https://designed-to-scale.vercel.app/
- **System Design Labs:** https://github.com/ravichow/system-design-labs ; README: https://github.com/ravichow/system-design-labs/blob/main/README.md
- **Scale Atlas:** https://github.com/vsthakur101/scale-atlas ; README default `dev`: https://github.com/vsthakur101/scale-atlas/blob/dev/README.md
- **Scaleboard:** https://github.com/Mjebreen/scaleboard ; README: https://github.com/Mjebreen/scaleboard/blob/main/README.md
- **Isometric Diagrams (MIT):** https://github.com/DaanV2/isometric-diagrams ; license: https://github.com/DaanV2/isometric-diagrams/blob/main/LICENSE
- **React Flow / xyflow (MIT):** https://github.com/xyflow/xyflow ; README: https://github.com/xyflow/xyflow/blob/main/README.md
- **OpenAI Prompt caching:** https://developers.openai.com/api/docs/guides/prompt-caching
- **Keep prompt prefix unchanged:** https://developers.openai.com/api/docs/guides/keep-prefix-unchanged

Các URL và trạng thái repo có thể thay đổi sau ngày kiểm tra. Khi bắt đầu triển khai phải pin commit và kiểm tra giấy phép một lần nữa. Số token, phiên bản model, giá cache được xác định theo provider hiện thời, không dựa vào các số cache hit minh họa của hình Caching.

---

# PHẦN F — AGENT HANDOFF PROMPT (DÁN NGUYÊN VĂN LÀM SUFFIX CHO TÁC VỤ ĐẦU)

> **Lưu ý cache:** phần này là prompt mẫu task đầu, khi đã chạy một phiên thì giữ phần A không đổi và chỉ điều chỉnh phần task cuối. Không đẩy các thông tin động lên đầu context.

```text
NHIỆM VỤ: TASK-SYS-001 — Discovery & Implementation Readiness cho module Hiểu hệ thống LawVN.

ĐỌC TRƯỚC: LawVN_BA_Hieu_He_Thong_Interactive_2_5D_Agent_Spec_v1.0.md,
đặc biệt Part A và Sections D1/D3. Đọc tiếp các README/skills/context của repository.

RÀNG BUỘC:
- Chưa viết lại UI trước khi hoàn thành khảo sát code hiện có.
- Không làm thay đổi chat, ASR, auth, document workflows.
- Demo persona không được dùng làm quyền thật.
- Không sao chép repository không xác minh license.
- Không khẳng định có feature/API nếu chưa thấy code hoặc log.
- Không công khai secret, prompt, source protected.

HÃY THỰC HIỆN:
1) Xác định branch/commit, framework, route Hiểu hệ thống, component, CSS, asset,
   auth, permission config, test commands và những phần đã hoạt động.
2) Đọc các file thật được xác định ở bước 1, tạo bản đồ dependency.
3) So sánh As-Is với SYS-FR-001..022, ghi achieved/missing/unknown theo bằng chứng.
4) Kiểm tra license/khả năng tích hợp của candidate hoặc đề xuất native SVG POC.
5) Đề xuất changeset nhỏ nhất cho TASK-SYS-002; không tự thay kiến trúc LawVN.
6) Chạy các lệnh kiểm tra chỉ đọc/ít rủi ro có thể chạy ngay; ghi output thực tế.

NỘP:
- DISCOVERY.md
- REPO_FACTS_LOCKED.md (không chứa dữ liệu nhạy cảm)
- Gap matrix / evidence / risks
- Danh sách file dự định sửa và test của bước tiếp theo
- Kết luận có đủ điều kiện qua Gate G0/G1 hay chưa.
```

<!-- CACHEABLE_PREFIX_END: later agent task details and change records append below rather than modifying Parts A-C. -->

# PHẦN G — CHANGELOG / DECISION LOG (APPEND-ONLY)

| Version | Ngày | Thay đổi | Tình trạng |
|---|---|---|---|
| `1.0` | 2026-11-22 | Baseline BA/UX/agent handoff cho “Hiểu hệ thống” 2.5D, role-aware, prompt cache | Draft for implementation discovery |

**Định nghĩa cuối:** tài liệu này là **đặc tả có thể giao việc và kiểm thử**, không phải cam kết mọi yêu cầu đã làm xong, cũng không phải quyền sử dụng source/UI/brand bên thứ ba.
