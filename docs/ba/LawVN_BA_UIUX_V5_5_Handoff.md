# LAWVN — BUSINESS ANALYSIS & UI/UX FUNCTIONAL SPECIFICATION

**Tên sản phẩm:** Trợ lý pháp luật — LawVN  
**Phiên bản tài liệu:** BA-UX 1.0 — Baseline cho vòng duyệt UI/UX  
**Ngày lập:** 23/11/2026  
**Prototype tham chiếu:** `LawVN_UIUX_V5_5_Fit_Viewport.html` (bản được duyệt ở vòng hiện tại)  
**Phạm vi:** Onboarding, workspace, điều hướng theo vai trò, mô-đun *Hiểu hệ thống* 2.5D, tương tác và responsive  
**Đối tượng đọc:** BA, UI/UX designer, frontend engineer, QA, backend/AI engineer  
**Trạng thái:** Giao diện đang chốt; dữ liệu và nghiệp vụ thật sẽ tích hợp sau

> **Thông điệp quan trọng:** Không viết lại giao diện theo một phong cách khác. Bản V5.5 là **visual baseline**. Các màn nghiệp vụ là bản mô phỏng để duyệt trải nghiệm; không được suy ra rằng agent, phân quyền, RAG, ASR hay phê duyệt ngoài đời thực đã hoàn thiện.

---

## 0. Cách đọc tài liệu và tình trạng yêu cầu

Các mục có một trong bốn nhãn sau:

| Nhãn | Nghĩa | Hành động của người triển khai |
|---|---|---|
| **[CHỐT]** | Ý tưởng/luồng/thị giác đã được chủ sản phẩm thống nhất | Giữ nguyên, không tự thay đổi |
| **[HTML]** | Có thể xác minh trong prototype V5.5 | Giữ hành vi đang hoạt động hoặc kiểm thử lại |
| **[THIẾT KẾ TIẾP]** | Mô tả UX mục tiêu, chưa hoàn thiện trong V5.5 | Dựng trạng thái UI/dữ liệu mẫu trước, nối API sau |
| **[CẦN CHỐT]** | Quyết định chưa đủ bằng chứng | Không tự giả định thành quy tắc nghiệp vụ |

**Thứ tự triển khai được chốt:**

1. **Phase 1 — UI/UX first:** giữ nguyên theme, hoàn thiện điều hướng, màn hình, flow, mock data nhất quán, responsive và nghiệm thu tương tác.
2. **Phase 2 — Backend integration:** kết nối API, RAG, Agentic, nhận dạng âm thanh, OCR/PDF/DOCX, dữ liệu pháp luật, quyền thật, audit, telemetry và lưu trữ bền vững.

Phase 1 **không** đồng nghĩa loại bỏ Phase 2 khỏi phạm vi sản phẩm.

---

## 1. Executive summary — Bài toán sản phẩm

LawVN có hai mục đích bổ trợ nhau:

- **Trợ lý pháp luật:** hỏi đáp, tra cứu văn bản theo thời điểm, đọc/rà soát hợp đồng, soạn văn bản, tính toán và theo dõi thay đổi pháp luật.
- **Trình diễn vận hành toàn hệ thống:** người bất kỳ có thể xem một yêu cầu pháp lý được tiếp nhận, bảo vệ dữ liệu, xử lý bởi AI/Agentic, chuyển luật sư, cập nhật tri thức hoặc truy vết lỗi như thế nào.

Mục tiêu UX là thống nhất cả hai trong **một workspace** thay vì tập hợp các trang tách rời. Giao diện phải đơn giản như một sản phẩm chat-first, trong khi luồng chuyên sâu được mở theo ngữ cảnh.

### 1.1. Mệnh đề giá trị theo persona

| Persona hiển thị | Câu hỏi người xem muốn trả lời | Kết quả mà UI cần làm rõ |
|---|---|---|
| **Khách** (`customer`) | Tôi có thể hỏi gì, nộp tài liệu thế nào, biết yêu cầu của mình đang được xử lý ra sao? | Hội thoại, file, công cụ, nguồn trích dẫn và trạng thái hồ sơ minh họa |
| **Luật sư** (`lawyer`) | Agent đã chuẩn bị gì? Tôi phải duyệt gì, thiếu gì, đang phụ trách hồ sơ nào? | Hàng đợi, hồ sơ, căn cứ, phương án AI, kế hoạch và quyết định duyệt |
| **Quản lý** (`admin`) | Ai phụ trách khách nào? Bao nhiêu hồ sơ đang ở mỗi trạng thái? Nguồn luật/mẫu nào cần duyệt? | Tổng quan phân công, tiến độ, biểu mẫu, tri thức và lịch sử phê duyệt |
| **Lập trình viên** (`dev`) | Vì sao một câu trả lời sai? Sai nguồn, truy xuất, router, prompt, model hay verifier? | Trace ID, các bước pipeline, input/output, metadata, lỗi và kiểm thử hồi quy |

**[CHỐT]** Chỉ có **bốn** persona hiển thị: Khách, Luật sư, Quản lý, Lập trình viên. Không dùng lại nhãn “Khách vãng lai”, “Khách chuyên nghiệp” ở bộ giao diện này.

### 1.2. Nguyên tắc demo công khai

- **[CHỐT]** Bất kỳ ai mở trang cũng xem và đổi góc nhìn được **mà không cần đăng nhập**.
- **[CHỐT]** Không hỏi họ tên, email, số điện thoại hay tổ chức trong onboarding.
- **[CHỐT]** Người xem có thể chọn persona bất kỳ qua menu góc dưới sidebar mà không phải làm lại onboarding.
- **[THIẾT KẾ TIẾP]** Số liệu, khách hàng, luật sư, trace và hồ sơ xuất hiện khi xem public phải là **dữ liệu giả lập, cố định và nhất quán** giữa các góc nhìn.
- **Quy tắc không được nhầm:** `selected_persona` là *lăng kính xem*; không phải `authenticated_role`. Persona công khai không được làm lộ hồ sơ khách thật, token, log nhạy cảm hoặc API quản trị.

---

## 2. Phạm vi màn hình và sơ đồ điều hướng (Information Architecture)

### 2.1. Luồng cấp cao

```mermaid
flowchart TD
    A[Người xem mở LawVN] --> B{Đã lưu trạng thái onboarding?}
    B -- Chưa --> C[Chào mừng]
    C --> D[Chọn vị trí trải nghiệm]
    D --> E[Chọn ngôn ngữ]
    E --> F{Thử luôn hay thiết lập thêm?}
    F -- Thử luôn --> H[Chuẩn bị workspace]
    F -- Thiết lập thêm --> G[Chọn tính năng quan tâm]
    G --> H
    B -- Đã --> I[Workspace]
    H --> I
    I --> J[Trợ lý pháp luật]
    I --> K[Hiểu hệ thống 2.5D]
    I --> L[Không gian nghiệp vụ theo vai trò]
    K --> M[Chọn quy trình + góc nhìn + bước]
    L --> N[Hồ sơ / Template / Trace]
```

### 2.2. Cấu trúc UI

```text
LawVN / Trợ lý pháp luật
├── Onboarding (first visit)
│   ├── Welcome
│   ├── Select persona: Khách / Luật sư / Quản lý / Lập trình viên
│   ├── Language: VI / EN / 中文
│   ├── Choose feature (optional)
│   └── Warm-up / Workspace preparation
└── Workspace
    ├── App shell (sidebar + topbar)
    │   ├── Role-specific navigation
    │   ├── Gần đây / ngữ cảnh công việc
    │   ├── Role switcher (dưới cùng)
    │   ├── Theme switch
    │   └── Collapse/sidebar drawer
    ├── Khách
    │   ├── Chat
    │   ├── Tra cứu pháp luật
    │   ├── Kiểm tra hợp đồng
    │   ├── Soạn văn bản
    │   ├── Công cụ tính
    │   └── Theo dõi văn bản mới
    ├── Luật sư
    │   ├── Hàng đợi duyệt
    │   ├── Duyệt phương án
    │   └── Kế hoạch xử lý
    ├── Quản lý
    │   ├── Biểu mẫu & Template
    │   ├── Kho tri thức
    │   └── Knowledge Graph
    ├── Lập trình viên
    │   ├── Truy vết hội thoại
    │   ├── Dữ liệu & RAG
    │   └── Đánh giá chất lượng
    └── Hiểu hệ thống (mục dùng chung trong mọi persona)
        ├── Quy trình chung
        ├── Luồng riêng theo góc nhìn
        ├── Chọn bước / node
        └── Giải thích trạng thái
```

**[HTML]** Sidebar và menu header của V5.5 điều hướng tới các màn tương ứng; `Hiểu hệ thống` dùng một `iframe.srcdoc` nạp engine 2.5D tự chứa từ asset nội bộ, không phải route backend độc lập.

**[THIẾT KẾ TIẾP]** Các đường dẫn URL/route thực tế cần map sang router dự án. **Không coi ID nội bộ** như `system_flow`, `lawyer_queue`, `admin_template` là URL sản xuất.

### 2.3. Hành vi chuyển vai trò

| Trigger | Trạng thái trước | Hành vi | Trạng thái sau |
|---|---|---|---|
| Nhấn tên vai trò ở cuối sidebar | Workspace đang mở | Popover hiện **4 lựa chọn**; vai hiện tại có dấu chọn | Chưa đổi dữ liệu |
| Chọn vai trò khác | Popover mở | Cập nhật persona và bộ mục điều hướng | Vào màn mặc định theo vai trò mới |
| Đang xem `Hiểu hệ thống`, chuyển góc nhìn tại module | Flow viewer đang mở | Đổi lens/flow cho vai tương ứng | Hiển thị quy trình và giải thích phù hợp |
| Nhấn “Bắt đầu lại” | Workspace | Xóa trạng thái onboarding sau xác nhận | Trở về màn chào |

**[HTML]** Các màn mặc định hiện là `customer → chat`, `lawyer → lawyer_queue`, `admin → admin_template`, `dev → dev_trace`.

**[THIẾT KẾ TIẾP]** Khi đổi role không tự xóa bản nháp đang dùng; nếu có bản nháp chưa lưu, phải có cách giữ hoặc cảnh báo. Prototype chỉ lưu một số state trong phiên trang.

---

## 3. Onboarding — Đặc tả từng màn

### ONB-01 — Chào mừng

- **Mục đích:** Giới thiệu nhanh: “Xin chào, tôi là Trợ lý pháp luật”.
- **UI:** nền trắng, icon bàn tay, tiêu đề lớn, mô tả ngắn, thanh tiến độ; chỉ một CTA chính.
- **Action:** nhấn “Bắt đầu” → ONB-02.
- **Ràng buộc:** không hiển thị form cá nhân hay giải thích dài; dùng đúng tên **Trợ lý pháp luật**.

### ONB-02 — Chọn vị trí

- **Câu hỏi chốt:** **“Bạn muốn trải nghiệm ở vị trí nào?”**
- **UI:** bốn nút chọn một trong bốn (radio-like toggle): Khách, Luật sư, Quản lý, Lập trình viên.
- **Action:** chọn một mục, trạng thái đánh dấu được cập nhật; nhấn Tiếp tục → ONB-03.
- **Dữ liệu:** `selected_persona` — không tương đương xác thực quyền.

### ONB-03 — Thiết lập nhanh/ngôn ngữ

- **UI:** ba lựa chọn **Tiếng Việt**, **English**, **中文**; nhãn rõ và dễ bấm.
- **Action A — Thử luôn:** chuyển trực tiếp tới ONB-05 (bỏ qua chọn tính năng).
- **Action B — Thiết lập thêm:** chuyển ONB-04.
- **Ghi chú:** UI có thể dịch được theo locale; bản dịch câu trả lời AI là nghiệp vụ giai đoạn 2.

### ONB-04 — Tính năng cần hướng dẫn (tùy chọn)

- **Câu hỏi:** “Bạn muốn tôi hướng dẫn tính năng nào?”
- **Lựa chọn:** Tra cứu pháp luật, Kiểm tra hợp đồng, Soạn văn bản, Tính quyền lợi, Theo dõi văn bản mới (như trong V5.5); cho phép chọn nhiều.
- **Action:** Bỏ qua hoặc Tiếp tục → ONB-05.
- **[THIẾT KẾ TIẾP — QUAN TRỌNG]** Thêm lối vào rõ ràng **“Tôi muốn hiểu hệ thống hoạt động thế nào”** hoặc mục **“Hiểu hệ thống”**. Khi người dùng chọn mục này, sau khi vào app phải mở thẳng flow viewer với góc nhìn đã chọn. Không chỉ lưu lựa chọn và đưa tới màn mặc định.

### ONB-05 — Chuẩn bị không gian làm việc

- **UI:** phần trăm lớn, progress bar, các dòng trạng thái khởi tạo.
- **[HTML]** V5.5 hiện tăng phần trăm bằng bộ đếm phía frontend; **không đo tiến độ khởi động model thực tế**.
- **Yêu cầu tương lai:** khi có backend, tỷ lệ và thông điệp phải theo trạng thái thật hoặc hiển thị loading không phần trăm nếu không có phép đo đáng tin.
- **Action:** đạt trạng thái sẵn sàng → vào workspace hoặc vào flow viewer nếu người dùng đã chọn “Hiểu hệ thống”.

### 3.1. Lưu lựa chọn

| Thuộc tính | Hiện trạng HTML | Định hướng |
|---|---|---|
| Hoàn tất onboarding | `localStorage['lawvn-onboarded']` | Cho phép bỏ qua onboarding ở lượt truy cập tiếp theo cùng trình duyệt |
| Persona/ngôn ngữ/tính năng | `localStorage['lawvn-preferences']` | Lưu lựa chọn giao diện, không lưu định danh cá nhân |
| Theme | `localStorage['lawvn-theme']` | Giữ sáng/tối theo trình duyệt |
| Hồ sơ, tin nhắn, template, trace | Phần lớn là dữ liệu phiên hoặc mẫu tĩnh | Cần hệ thống lưu trữ và quyền thật về sau |

Không dùng cookie hay token định danh chỉ để điều khiển onboarding công khai nếu chưa có nhu cầu nghiệp vụ thực tế.

---

## 4. Visual system — Những gì không được thay đổi

### 4.1. App shell

- **[CHỐT]** Phong cách **Monochrome**: trắng, đen, xám trung tính; không sử dụng cam/gradient/pastel như bộ mockup đã bị bác bỏ.
- **[CHỐT]** Accent **Emerald trầm** chỉ dùng trong **mô-đun sơ đồ** để biểu diễn bước/đường đang hoạt động, hoàn thành hoặc trạng thái có ý nghĩa.
- **[CHỐT]** Typography đơn giản, chữ đủ lớn, tránh các micro-label và dòng phụ “Hỏi đáp có trích dẫn” không cần thiết.
- **[HTML]** Sidebar có thể thu gọn trên desktop, mobile dùng drawer.
- **[HTML]** Topbar có dropdown chế độ, nút sáng/tối và toàn màn hình.
- **[CHỐT]** Giữ theme sáng/tối của LawVN gốc; mọi thêm mới kế thừa design tokens hiện có.

Các token nền tảng đang có trong file HTML:

| Token | Theme sáng | Theme tối | Vai trò |
|---|---|---|---|
| `--bg` | `#FFFFFF` | `#202020` | Nền chính |
| `--panel` | `#F8F8F8` | `#171717` | Sidebar/panel |
| `--soft` | `#F4F4F5` | `#2C2C2C` | Thành phần trung tính |
| `--line` | `#E5E5E7` | `#3B3B3B` | Viền |
| `--text` | `#18181B` | `#F3F3F3` | Chữ chính |
| `--muted` | `#74747C` | `#A9A9AA` | Chữ thứ cấp |

**Khuyến nghị UX:** dùng cùng hệ font của LawVN cho tiêu đề, nội dung và sidebar. Font monospace chỉ dành cho trace ID, code, metric hoặc metadata kỹ thuật; không dùng monospace nhỏ cho cả hệ thống.

### 4.2. Trạng thái UI bắt buộc

- **Normal:** đủ tương phản, có kích thước mục tiêu bấm hợp lý.
- **Hover:** nổi nền nhẹ, không đổi cấu trúc layout.
- **Selected/Active:** trạng thái chọn phải phân biệt bằng đường viền/nền/dấu kiểm, không phụ thuộc mỗi màu.
- **Focus-visible:** có viền tập trung khi dùng bàn phím.
- **Disabled:** có lý do hoặc tooltip nếu người dùng cần hiểu vì sao không thể bấm.
- **Loading:** thể hiện đang xử lý, không báo thành công khi chưa có kết quả.
- **Empty/Error:** có nội dung cụ thể, hành động tiếp theo và lối thoát.

### 4.3. Responsive (desktop/tablet/mobile)

| Thiết bị | Quy tắc | Tiêu chí quan sát |
|---|---|---|
| PC, màn hình đủ rộng | Sidebar và nội dung đồng thời hiện; hệ thống 2.5D nằm trọn chiều cao vùng nhìn | Không cần cuộn **trang tổng** mới thấy canvas và timeline chính |
| Tablet | Thu hẹp panel, ưu tiên khoảng trống cho canvas; không tràn ngang | Điều hướng, node và panel trạng thái vẫn truy cập được |
| Mobile | Sidebar thành drawer; nội dung chính theo một cột; 2.5D ở trên, giải thích ở dưới | Chỉ cuộn dọc phần giải thích khi cần; không ép toàn bộ vào kích thước chữ không đọc được |

**[HTML]** V5.5 đã sửa bố cục `Hiểu hệ thống` theo viewport; cần giữ xử lý chiều cao này khi tách iframe hoặc refactor thành component.

**Kiểm thử tối thiểu được đề xuất:** 1440×900, 1440×650, 1024×768, 768×1024, 390×844, 375×667. Các kích thước này là **bộ test** chứ không phải tuyên bố mọi test đã chạy trong tài liệu.

---

## 5. Workspace dành cho Khách

### 5.1. Màn Chat

- Trang mặc định của Khách là Chat; nội dung chào ở giữa, khung nhập gần đáy, các gợi ý nằm trong carousel ngang.
- Các gợi ý tự dịch chuyển trên thiết bị phù hợp; **dừng** khi hover/focus/tương tác tay; hỗ trợ vuốt mobile và `prefers-reduced-motion`.
- Chat và Tra cứu dùng chung ngữ cảnh hội thoại trong prototype; khác chế độ/placeholder, chưa phải hai pipeline AI đã hoạt động.
- Sidebar có mục gần đây. Trong bản HTML, nội dung gần đây còn giới hạn trong phiên và không thay thế lịch sử hội thoại phía server.

### 5.2. Composer và file

- Ô nhập cho văn bản, nút đính kèm, menu công cụ, microphone và gửi.
- Hỗ trợ chọn file và kéo-thả vào composer; HTML đang nhận các đuôi PDF/DOC/DOCX/TXT/MD, ảnh, âm thanh và MP4; có giới hạn **8 file trong một lượt** ở frontend, **không có giới hạn dung lượng đáng tin được chốt**.
- Audio có trình phát tạm qua object URL; **chưa có pipeline server transcribe file**.
- Công cụ menu `…`: **Web search / Giải thích / Phân tích chuyên sâu**; hiện là UI selection, chưa chứng minh pipeline tương ứng đã kết nối.
- Nút gửi hiện đưa tin nhắn vào feed cùng thông báo chưa có AI; **không phải câu trả lời pháp lý thật**.

### 5.3. Mic thời gian thực

- **[HTML]** Dùng `SpeechRecognition` hoặc `webkitSpeechRecognition` khi trình duyệt hỗ trợ; có `continuous=true`, `interimResults=true`, locale `vi-VN`, `en-US`, `zh-CN`.
- Hiển thị transcript khi đang nói, dừng bằng nút mic, người dùng kiểm tra trước khi gửi.
- **[THIẾT KẾ TIẾP]** Phân tách `interim`/`final` không làm lặp chữ, lỗi quyền mic, lỗi kết nối, bản chép lời sau tải file và chính sách xử lý dữ liệu.

### 5.4. Tra cứu, hợp đồng, soạn thảo, công cụ tính và theo dõi

| Khu vực | UI hiện tại | Trạng thái nghiệp vụ tương lai |
|---|---|---|
| Tra cứu | Chuyển từ Chat sang chế độ tra cứu | Chọn ngày áp dụng, lấy căn cứ có hiệu lực, trích dẫn Điều–Khoản–Điểm |
| Kiểm tra hợp đồng | Màn soạn/đọc tài liệu, bản nháp chỉnh trực tiếp | Nhập PDF/DOCX, phân tích điều khoản, diff, đồng ý/từ chối đề xuất |
| Soạn văn bản | Editor `contenteditable`, có nhập/xuất văn bản đơn giản | Mẫu chuẩn, trường điền, lưu nháp, phiên bản và xuất DOCX/PDF |
| Công cụ tính | Tính chênh lệch **ngày lịch** | Công thức pháp lý riêng, nguồn và biến đầu vào xác định |
| Theo dõi văn bản | Chọn sáu lĩnh vực minh họa và từ khóa | Danh mục từ backend, lịch quét, thông báo thay đổi và hiệu lực |

**Không được ghi trong tài liệu marketing** rằng phiên HTML này đã tính quyền lợi, tra luật theo thời điểm hoặc tự soạn hợp đồng đúng luật nếu chưa có backend kiểm chứng.

---

## 6. Workspace của Luật sư — Human-in-the-loop / Agentic

### 6.1. Bài toán nghiệp vụ

Agent/AI tiếp nhận vụ việc, tổng hợp dữ kiện, tra cứu và đề xuất một hoặc nhiều phương án. Luật sư **không cần tự làm lại toàn bộ từng bước**, mà tập trung đánh giá: dữ kiện đã đủ chưa, nguồn có hợp lệ không, kế hoạch có rủi ro gì và có thể duyệt để thực hiện hay chưa.

### 6.2. Các màn hình

| Màn | Mục đích | Thành phần cần thấy |
|---|---|---|
| `lawyer_queue` — Hàng đợi duyệt | Ưu tiên hồ sơ cần xử lý | Tên ca, khách (dữ liệu giả lập), người phụ trách, mức rủi ro, trạng thái, cập nhật |
| `lawyer_case` — Duyệt phương án | Kiểm tra 1 hồ sơ | Tóm tắt, dữ kiện, căn cứ, nguồn, phương án AI, ghi chú và quyết định |
| `lawyer_plan` — Kế hoạch xử lý | Soạn/chốt việc sẽ làm | Danh sách bước, bổ sung, chỉnh sửa và trạng thái lưu/duyệt |

### 6.3. Luồng quyết định

```mermaid
flowchart TD
    A[Khách gửi vấn đề] --> B[Agent chuẩn hóa + tra cứu]
    B --> C[Đề xuất phương án và kế hoạch]
    C --> D{Đủ dữ kiện / căn cứ?}
    D -- Không --> E[Luật sư yêu cầu bổ sung]
    E --> F[Khách bổ sung / hệ thống thu thập hợp lệ]
    F --> B
    D -- Có --> G[Luật sư xem và sửa]
    G --> H[Luật sư xác nhận duyệt]
    H --> I[Hệ thống thực hiện các bước được duyệt]
    I --> J[Thông báo / lưu kết quả / audit]
```

- **[CHỐT]** Phải tồn tại nhánh **Yêu cầu bổ sung** và nhánh **Duyệt phương án**; không ép AI tự quyết khi hồ sơ thiếu dữ kiện.
- **[CHỐT]** Luật sư có thể chuẩn bị/chỉnh kế hoạch trước, phê duyệt khi phù hợp.
- **[HTML]** V5.5 có checkbox xác nhận đã kiểm tra hồ sơ trước khi nhấn Duyệt; hệ thống chỉ **đánh dấu đã duyệt trong UI**, không gọi thao tác ngoài hệ thống.
- **[THIẾT KẾ TIẾP]** “Duyệt phát là chạy” chỉ có nghĩa là thực thi **các hành động nằm trong phạm vi kế hoạch đã được duyệt**, không phải cấp quyền tự động không giới hạn.

### 6.4. Theo dõi phân công và hiệu suất luật sư

**[THIẾT KẾ TIẾP]** Người xem ở góc nhìn luật sư cần biết:

- Hồ sơ nào được giao cho ai; khách giả lập nào đang được phục vụ.
- Tổng số hồ sơ đang phụ trách, chờ duyệt, cần bổ sung, đã hoàn tất.
- Mỗi hồ sơ đang ở bước nào; ai xử lý bước hiện tại; thời điểm cập nhật.
- Kết quả cuối cùng và lý do duyệt/từ chối.

**Không bịa metric:** các con số hiển thị tại Phase 1 phải xuất phát từ **dataset mock chung**, có thể cộng/đối soát được. Không dùng số riêng cho mỗi màn hình.

---

## 7. Workspace Quản lý — Quản trị, giám sát và tri thức

### 7.1. Các nhiệm vụ

1. **Biểu mẫu / Template:** tiếp nhận file nguồn → nhận dạng và ẩn dữ liệu định danh → trích xuất trường cố định/biến → tạo template nháp → kiểm tra → duyệt → xuất bản phiên bản.
2. **Kho tri thức:** theo dõi nguồn văn bản, OCR, metadata, hiệu lực, trạng thái kiểm duyệt và cập nhật kho.
3. **Knowledge Graph:** xem liên kết văn bản → điều khoản → vấn đề pháp lý → mẫu → tác vụ.
4. **Tổng quan vận hành:** xem người nào đang xử lý yêu cầu cho khách nào, tổng số ca theo trạng thái, cảnh báo quá hạn và tiến độ.

Ba màn đầu có khung giao diện trong V5.5 (`admin_template`, `admin_knowledge`, `admin_graph`). **Màn tổng quan phân công/KPI đa vai trò là yêu cầu bổ sung; chưa hoàn thiện trong HTML.**

### 7.2. Khác biệt Admin và Developer

| Quản lý | Lập trình viên |
|---|---|
| Phê duyệt dữ liệu, template và cấu hình nghiệp vụ | Phân tích code/config/trace và lỗi xử lý |
| Xem trạng thái, tiến độ, phân công, quyền theo chính sách | Xem pipeline cụ thể, model, prompt, retrieval, log đã che |
| Ra quyết định nghiệp vụ/kho tri thức | Đề xuất thay đổi kỹ thuật và kiểm chứng bằng eval |
| Không cần sửa trực tiếp prompt/index hoặc mã nguồn | Không tự trở thành người phê duyệt nghiệp vụ |

### 7.3. Quy tắc dữ liệu biểu mẫu

- Bản gốc **immutable**.
- Template nháp có các trường `{{bien}}` và mô tả nguồn; người quản lý có thể sửa, từ chối hoặc duyệt.
- Template đã duyệt phải có phiên bản, trạng thái, người duyệt và thời điểm duyệt (ở giai đoạn tích hợp).
- Bản văn bản được người dùng điền **không được ghi đè template chuẩn**.

---

## 8. Workspace Lập trình viên — Root-cause analysis

### 8.1. Mục đích

Người dùng phản ánh “AI trả lời linh tinh/sai nguồn/sai ngôn ngữ”. Developer cần đi **ngược từ kết quả** về vết xử lý để xác định lỗi ở đâu, thay vì chỉ đọc đoạn hội thoại.

### 8.2. Quy trình tối thiểu

```mermaid
flowchart LR
    A[Phản hồi lỗi] --> B[Chọn case_id / trace_id]
    B --> C[Input + phân loại dữ liệu]
    C --> D[Retrieval + nguồn trích xuất]
    D --> E[Rerank + score]
    E --> F[Prompt + router + model]
    F --> G[Verifier + câu trả lời]
    G --> H[Giả thuyết nguyên nhân]
    H --> I[Reproduce / Eval / Regression]
```

### 8.3. Dữ liệu phải có khi tích hợp

- `trace_id`, `case_id`, `message_id`, timestamp, trạng thái lỗi.
- Ngôn ngữ input / output; model và prompt version; router decision (không lộ khóa).
- Danh sách văn bản đã truy xuất: `document_id`, `version`, thời điểm áp dụng, thứ tự và điểm phù hợp nếu có.
- Kết quả kiểm tra nguồn và trích dẫn, error/failure mode; latency theo bước khi có telemetry.
- Khả năng so sánh một lần chạy sai với lần đúng; chạy lại trên staging và tạo regression test.

**[HTML]** Demo `dev_trace`/`dev_retrieval` cho thấy các bước **Input → Phân loại → RAG → Rerank → Model → Verifier**, ví dụ trace `TR-2048` bị lệch ngôn ngữ. Dòng log đó là minh họa, **chưa chứng minh nguyên nhân lỗi thật**.

---

## 9. Module Hiểu hệ thống — Interactive 2.5D flow viewer

### 9.1. Vai trò của module

Đây là **màn giải thích quy trình**, mở được từ **mọi persona**, không chỉ admin. Người xem nhìn thấy:

- Một quy trình gồm các bước nối tiếp và đường phụ.
- Node tương ứng với thành phần/tác vụ; link biểu diễn sự phụ thuộc/di chuyển thông tin.
- Khối màu thể hiện trạng thái hoặc phân vùng của hệ thống (không dùng màu để trang trí thuần túy).
- Panel giải thích bước đang chọn và nội dung node; timeline cho phép chọn bước bất kỳ.

### 9.2. Danh mục luồng hiện có trong engine V5.5

| ID | Nhóm | Tên trên giao diện | Khả dụng |
|---|---|---|---|
| `qa` | Chung | Hỏi đáp luật | 4 persona |
| `audio` | Chung | Ghi âm / file | 4 persona |
| `contract` | Chung | Hợp đồng | 4 persona |
| `updates` | Chung | Văn bản mới | 4 persona |
| `review` | Chung | Duyệt chuyên gia | 4 persona |
| `secure` | Chung | Bảo mật & phân quyền | 4 persona |
| `lawyer_agentic` | Chuyên biệt | Luật sư · Agentic | Luật sư |
| `admin_templates` | Chuyên biệt | Quản trị · Biểu mẫu | Quản lý |
| `admin_knowledge` | Chuyên biệt | Quản trị · Kho luật | Quản lý |
| `dev_debug` | Chuyên biệt | Lập trình viên · Trace | Lập trình viên |

**Phân biệt quan trọng:** sơ đồ `admin_knowledge` không thay thế trang Knowledge Graph nghiệp vụ. Một bên giải thích luồng nạp/duyệt tri thức; bên còn lại là công cụ khám phá quan hệ dữ liệu.

### 9.3. Bố cục phải giữ nguyên

```text
┌────────────────────────────────────────────────────────────────────┐
│ Tab quy trình (cuộn ngang)            Góc nhìn: Khách / ...        │
├───────────────────────────────────────┬────────────────────────────┤
│ Bước đang chọn + Trước / Tiếp         │ Panel giải thích           │
│                                       │  - Bước / mô tả           │
│ Canvas sơ đồ 2.5D                     │  - Thay đổi ở bước này    │
│  - Lưới isometric mờ                  │  - Thành phần đang có     │
│  - Node 3D / kết nối                  │  - Chi tiết node         │
│  - Phân vùng dạng hình thoi           │                            │
│                                       │                            │
├───────────────────────────────────────┤                            │
│ Timeline bước — chọn trực tiếp        │                            │
└───────────────────────────────────────┴────────────────────────────┘
```

### 9.4. Đặc tả hình học & theme 2.5D

- **[CHỐT]** Nền lưới chéo **isometric rất mờ**, tạo cảm giác khung sàn 3D, không nổi hơn node.
- **[CHỐT]** Các khung vùng (A/B/C) **nghiêng theo mặt phẳng, dạng hình thoi**, không phải khung chữ nhật phẳng đứng.
- **[CHỐT]** Node có khối 2.5D và đường nối rõ; giữ ý nghĩa màu/đường, hạn chế pastel nổi.
- **[CHỐT]** Palette cho riêng flow: **Monochrome + Emerald trầm**; phần workspace ngoài vẫn giữ monochrome gốc.
- **[CHỐT]** **Auto-fit luôn bật**: không có nút Auto-fit, `+`, `−` hoặc điều khiển zoom để người dùng phải sửa bố cục.
- **[CHỐT]** Khi đổi flow, bước, persona hoặc kích thước màn hình, hệ thống **tự căn lại** để các node liên quan nằm trong vùng xem.
- **[CHỐT]** Desktop canvas và timeline chính fit vào viewport; phần giải thích dài cuộn **riêng**, không đẩy toàn trang xuống.
- **[CHỐT]** Mobile ưu tiên sơ đồ ở trên và phần giải thích bên dưới; cho phép cuộn phần thông tin để đọc rõ, không ép toàn bộ sơ đồ thành chữ li ti.

### 9.5. Interaction contract

| Tương tác | Kết quả mong muốn | Lưu ý |
|---|---|---|
| Chọn tab quy trình | Tải sơ đồ, nhãn và timeline của quy trình mới | Reset bước về trạng thái hợp lệ |
| Nhấn Tiếp / Trước | Chuyển một bước | Disable ở biên đầu/cuối |
| Nhấn bước bất kỳ | Cập nhật node, link, phần giải thích | Không cần phát lại từ bước 1 |
| Nhấn node | Mở chi tiết đúng node | Phân biệt node với label/vùng |
| Đổi góc nhìn | Đổi lens, luồng riêng và chi tiết theo persona | Không tiết lộ dữ liệu thật |
| Thay đổi viewport | Tự fit lại canvas | Không xuất hiện nút zoom |
| Đổi theme ngoài app | Flow iframe cập nhật theme tương ứng | Không gây flash hoặc mất step |
| Dùng bàn phím | Tab đến control, Enter/Space hoạt động, focus rõ | Không buộc thao tác bằng chuột |

**[HTML]** Module đang nhận message `lawvn-perspective` từ app shell; khi tách thành component/API tương lai phải bảo toàn hành vi đồng bộ role và theme nhưng thay cơ chế thông điệp cho an toàn và phù hợp kiến trúc đích.

### 9.6. Ánh xạ khái niệm sang câu hỏi của người xem

- **Khách:** “Câu hỏi của tôi vào đâu? File/âm thanh được xử lý ra sao? Khi nào nhận kết quả?”
- **Luật sư:** “Agent tra cứu và lập phương án ở bước nào? Bằng chứng nào chuyển đến tôi? Tôi duyệt cái gì?”
- **Quản lý:** “Văn bản mới đã được kiểm chứng chưa? Mẫu nào chờ duyệt? Ai chịu trách nhiệm bước này?”
- **Lập trình viên:** “Trace nào đi qua RAG, rerank, model, verifier? Tại node nào chất lượng bắt đầu sai?”

**Mục tiêu UX:** Không cần người xem đọc kiến trúc dài mới hiểu sơ đồ. Họ chọn đúng persona/flow và đọc mô tả đúng một bước đang quan tâm.

---

## 10. Bộ mock data chung dùng cho bốn vai trò

**[THIẾT KẾ TIẾP]** Cần bổ sung **một dataset mock dùng chung**, thay vì mỗi màn tự khai báo danh sách không liên hệ.

### 10.1. Ví dụ cấu trúc dữ liệu (dữ liệu hư cấu)

```json
{
  "cases": [
    {
      "case_id": "HS-1042",
      "customer_id": "KH-001",
      "customer_display_name": "Khách A",
      "assignee_id": "LS-01",
      "assignee_name": "Luật sư 01",
      "topic": "Tranh chấp chấm dứt hợp đồng",
      "status": "WAITING_REVIEW",
      "risk_level": "HIGH",
      "current_step": "LAWYER_REVIEW",
      "trace_id": "TR-2048",
      "source_refs": ["DOC-2019-36", "DOC-2019-41"],
      "updated_at": "2026-11-23T09:30:00+07:00"
    }
  ],
  "templates": [
    {"template_id": "TPL-004", "status": "WAITING_APPROVAL", "owner_role": "admin"}
  ]
}
```

> Tất cả ID, tên và ngày trong ví dụ trên là **dữ liệu để thống nhất cách biểu diễn**, không phải số liệu sản xuất. Các con số KPI trong demo phải được **tính từ mock data** đang sử dụng, không ghi chết trên từng màn.

### 10.2. Một case xuất hiện thế nào trong bốn góc nhìn?

| Đối tượng | Thấy gì với `HS-1042`? |
|---|---|
| Khách | Trạng thái yêu cầu và kết quả đã được công khai cho người gửi (giả lập) |
| Luật sư | HS-1042 đang được LS-01 phụ trách; AI đã chuẩn bị; còn thiếu/chờ duyệt |
| Quản lý | HS-1042 thuộc nhóm `WAITING_REVIEW`; LS-01 phụ trách; có thời gian cập nhật và cảnh báo nếu cần |
| Developer | Dùng `TR-2048` truy xuất pipeline của chính case HS-1042, dữ liệu nội dung đã che |

### 10.3. Chỉ số người quản lý muốn xem

| Chỉ số | Cách tính cần có (khi tích hợp) |
|---|---|
| Đang xử lý | Đếm case ở trạng thái tiến hành |
| Chờ luật sư duyệt | Đếm case `WAITING_REVIEW` |
| Cần bổ sung | Đếm case `NEEDS_INFO` |
| Đã hoàn tất | Đếm case `COMPLETED` |
| Luật sư đang phụ trách | Nhóm case theo `assignee_id` |
| Thời gian xử lý | Chênh lệch giữa timestamp các bước phù hợp |
| Kết quả | Phân nhóm theo disposition/decision đã ghi nhận |

**[CẦN CHỐT]** Định nghĩa SLA, thế nào là một ca hoàn thành thành công và có được tính giờ làm việc ngoài giờ hành chính hay không. Không tự đặt KPI tỷ lệ xử lý thành công hoặc năng suất nếu chưa có định nghĩa và nguồn dữ liệu.

---

## 11. State & event model để nối backend sau này

### 11.1. State frontend đề xuất

| Nhóm state | Thuộc tính tiêu biểu | Nơi sử dụng |
|---|---|---|
| Session UX | `onboarded`, `selected_persona`, `locale`, `theme` | App shell và onboarding |
| Navigation | `page`, `flow_id`, `step_index`, `selected_node` | Workspace và flow viewer |
| Case | `case_id`, `status`, `assignee_id`, `risk_level` | Khách/Luật sư/Admin |
| Agent | `run_id`, `plan_id`, `approval_status`, `allowed_actions` | Luật sư và flow viewer |
| Knowledge | `document_id`, `version`, `effective_at`, `review_status` | Tra cứu/Admin/Graph |
| Diagnostics | `trace_id`, `retrieval_refs`, `prompt_version`, `model_id`, `error_type` | Developer |

### 11.2. Event gợi ý

| Event | Khi phát sinh | Thay đổi UI |
|---|---|---|
| `VIEW_ROLE_CHANGED` | Chọn persona | Sidebar, màn mặc định, lens |
| `FLOW_SELECTED` | Chọn quy trình | Canvas, timeline và mô tả |
| `FLOW_STEP_SELECTED` | Nhấn bước | Node/link/trạng thái bước |
| `CASE_ASSIGNED` | Giao hồ sơ | Người phụ trách, hàng đợi, KPI |
| `CASE_INFO_REQUESTED` | Luật sư yêu cầu bổ sung | Đổi trạng thái và thông báo |
| `PLAN_APPROVED` | Duyệt kế hoạch | Khóa phiên bản kế hoạch, đánh dấu duyệt |
| `TEMPLATE_APPROVED` | Admin duyệt template | Xuất bản theo phiên bản |
| `TRACE_RECORDED` | Pipeline hoàn thành/có lỗi | Developer có thể truy xuất và kiểm thử |

Trong Phase 1, các event có thể thực hiện bằng một **mock data store** thống nhất. Trong Phase 2, event được đồng bộ từ backend, có kiểm tra quyền và audit.

---

## 12. Acceptance criteria — Dành cho QA và người duyệt sản phẩm

### 12.1. Onboarding

- **AC-01:** Trình duyệt chưa có trạng thái onboarding mở màn chào đầu tiên, không yêu cầu đăng nhập.
- **AC-02:** Chỉ có 4 lựa chọn role; một thời điểm chỉ chọn một role.
- **AC-03:** Chọn VI / EN / 中文 làm đổi nhãn giao diện tương ứng.
- **AC-04:** “Thử luôn” bỏ qua phần chọn tính năng; “Thiết lập thêm” mở phần chọn tính năng.
- **AC-05:** Xong onboarding và mở lại trang trong cùng trình duyệt không bị bắt làm lại nếu trạng thái đã lưu còn tồn tại.
- **AC-06 [THIẾT KẾ TIẾP]:** Chọn “Hiểu hệ thống” trong onboarding thì sau phần chuẩn bị mở đúng flow viewer, đúng persona, không chỉ mở trang mặc định.

### 12.2. Workspace và chuyển vai trò

- **AC-07:** Mọi persona đều truy cập mục “Hiểu hệ thống”.
- **AC-08:** Menu đổi vai trò ở dưới cùng sidebar mở lên phía trên, hiển thị đúng vai đang chọn.
- **AC-09:** Đổi role không yêu cầu đăng nhập; sidebar và trang mặc định đổi đúng.
- **AC-10:** Theme sáng/tối không phá vỡ layout hoặc làm biến mất control.
- **AC-11:** Sidebar thu gọn trên PC; trên mobile đóng/mở drawer bằng nút rõ ràng.
- **AC-12:** Gợi ý chat cuộn ngang, dừng khi hover/focus, vuốt được trên mobile.
- **AC-13:** Các trang Khách/Luật sư/Quản lý/Developer không đổi sang theme khác nhau một cách tùy tiện.

### 12.3. Hiểu hệ thống

- **AC-14:** Quy trình chung hiện cho 4 role, flow chuyên biệt chỉ hiện ở role liên quan trong module.
- **AC-15:** Tiếp/Trước, chọn bước bất kỳ và chọn node cập nhật đúng panel giải thích.
- **AC-16:** Auto-fit bật mặc định; không có nút `+`, `−`, Auto-fit.
- **AC-17:** Lưới isometric nhẹ, khung vùng hình thoi nằm trên mặt phẳng 2.5D; không đổi thành hình chữ nhật đứng.
- **AC-18:** Desktop ở viewport thấp vẫn thấy canvas và timeline chính, không buộc cuộn trang tổng.
- **AC-19:** Mobile không tràn ngang toàn ứng dụng; phần giải thích vẫn đọc được và cuộn riêng khi cần.
- **AC-20:** Đổi góc nhìn trên flow viewer làm thay đổi lens và những tab chuyên biệt phù hợp.
- **AC-21:** Đổi theme lúc đang xem sơ đồ không mất flow/step hiện hành.

### 12.4. Nghiệp vụ mẫu theo vai trò

- **AC-22:** Luật sư xem được danh sách hồ sơ mẫu, chi tiết phương án và các nhánh duyệt/yêu cầu bổ sung.
- **AC-23:** Bấm duyệt khi chưa xác nhận kiểm tra hồ sơ phải bị chặn; khi đã duyệt chỉ đổi trạng thái UI, không tự gửi thao tác ngoài hệ thống.
- **AC-24:** Admin có luồng tài liệu nguồn → template nháp → duyệt; không ghi đè bản nguồn trong quá trình trình diễn.
- **AC-25:** Developer mở trace ví dụ và chuyển qua các bước Input/Phân loại/RAG/Rerank/Model/Verifier.
- **AC-26 [THIẾT KẾ TIẾP]:** Một case ID cùng một trace ID liên kết được dữ liệu mock giữa Luật sư/Admin/Developer.
- **AC-27 [THIẾT KẾ TIẾP]:** Admin xem danh sách người phụ trách và số lượng case theo trạng thái; các số cộng đúng từ dataset mock.

### 12.5. Phân biệt demo và dữ liệu thật

- **AC-28:** Giao diện không giả danh dữ liệu mẫu là kết quả từ backend thật.
- **AC-29:** Các nút chưa nối API phản hồi trung thực: “Chưa tích hợp” hoặc hành vi mock có nhãn phù hợp; không báo đã gửi/duyệt trên server.
- **AC-30:** Chọn persona Admin/Developer công khai không làm lộ API/secret/token/dữ liệu khách thật.

---

## 13. Danh sách việc cần thực hiện sau khi chốt UI

### P0 — Phải có để duyệt trải nghiệm

- Bảo toàn bộ V5.5: theme, onboarding, sidebar, các trang theo vai và flow viewer 2.5D.
- Kiểm thử desktop/tablet/mobile, sáng/tối, auto-fit và resize.
- Đưa lối vào “Hiểu hệ thống” vào onboarding, theo đúng ý tưởng **chọn thứ muốn học → mở đúng mô hình**.
- Cố định các nhãn, microcopy và trạng thái active; bỏ chữ thừa/nhỏ không có giá trị.

### P1 — Hoàn thiện bản demo xuyên vai trò (vẫn thuộc UI-first)

- Bộ **mock data chung** cho case/assignee/template/trace.
- Quản lý có **tổng quan vận hành + bảng phân công và tiến độ** bằng dữ liệu mock có thể đối soát.
- Khách có thể xem trạng thái một case mẫu; luật sư xem cùng case trong hàng đợi; coder thấy trace tương ứng.
- Tái sử dụng linh kiện: `RoleSwitcher`, `CaseList`, `StatusBadge`, `FlowViewer`, `Timeline`, `EvidencePanel`, `SourceReference`.

### P2 — Tích hợp nghiệp vụ thật (sau khi chốt UI)

- Chat/RAG có trích dẫn và hiệu lực theo thời gian; pipeline pháp lý có thể kiểm thử.
- Streaming ASR và xử lý file âm thanh; PDF/DOCX, OCR, editor, diff, phiên bản.
- Agentic plan/execution với human approval; lưu lịch sử và audit.
- Kho luật, template, Knowledge Graph, scheduler, đăng ký theo dõi.
- Observability/trace/eval, error triage, phân quyền backend, bảo mật dữ liệu.

---

## 14. Rủi ro, giả định và quyết định chưa chốt

| ID | Loại | Nội dung | Hậu quả nếu không làm rõ |
|---|---|---|---|
| R-01 | Rủi ro | Persona công khai bị nhầm thành quyền backend | Lộ dữ liệu hoặc giả duyệt nghiệp vụ thật |
| R-02 | Rủi ro | Màn quản lý hiển thị KPI mock hard-code không khớp hàng đợi | Mất khả năng giải thích “ai đang phục vụ khách nào” |
| R-03 | Rủi ro | “Duyệt là chạy” không giới hạn phạm vi plan | Hành động không được phê duyệt |
| R-04 | Rủi ro | Warm-up hiển thị phần trăm giả như tiến độ model thật | Người xem hiểu nhầm độ sẵn sàng backend |
| R-05 | Rủi ro | Auto-fit ưu tiên nhỏ toàn bộ sơ đồ trên mobile | Chữ node quá nhỏ, cần panel giải thích rõ |
| R-06 | Rủi ro | Refactor iframe làm hỏng fit-to-viewport/role sync | Hỏng thiết kế V5.5 đã chốt |
| Q-01 | Cần chốt | Đổi role khi có bản nháp chưa lưu thì giữ/cảnh báo thế nào? | Mất dữ liệu UX |
| Q-02 | Cần chốt | Dữ liệu mock tối thiểu bao nhiêu case/assignee để trình diễn? | Mỗi màn có thể thiếu ngữ cảnh |
| Q-03 | Cần chốt | KPI nào được coi là năng suất, hiệu quả, hoàn tất? | Không thể đưa ra thống kê có ý nghĩa |
| Q-04 | Cần chốt | Sau onboarding, nếu chọn nhiều tính năng thì mở tính năng nào trước? | Điều hướng đầu tiên không nhất quán |
| Q-05 | Cần chốt | Quy ước màu/nút cho lỗi/cảnh báo/phê duyệt đã ổn trong cả sáng/tối chưa? | Thiếu khả năng nhận biết trạng thái |

**Khuyến nghị BA:** Với những điểm chưa chốt, ưu tiên quy tắc đơn giản, có thể đổi bằng cấu hình. Không thay đổi theme/bố cục vốn đã được chấp thuận để giải quyết các quyết định nghiệp vụ còn thiếu.

---

## 15. Definition of Done — Khi nào gọi là “chốt UI/UX”?

UI/UX được coi là chốt khi thỏa mãn đồng thời:

1. Tất cả màn onboarding và workspace mở được, đúng theme gốc và đúng bốn vai trò.
2. Chuyển role, theme, công cụ và flow không làm mất bố cục hoặc vỡ responsive.
3. Module 2.5D fit viewport trên desktop, lưới isometric mờ, vùng hình thoi, không nút zoom, đầy đủ thao tác bước/node.
4. Người xem đi được hai hành trình rõ ràng: **sử dụng trợ lý** và **hiểu hệ thống**.
5. Có thể trình diễn một hồ sơ **xuyên vai trò** bằng dữ liệu mock liên kết, trả lời được: *khách nào → luật sư nào → ở bước nào → kết quả gì → trace nào*.
6. Các nút nghiệp vụ chưa tích hợp phản hồi minh bạch, không gửi dữ liệu thật hoặc ngầm thực thi thao tác ngoài hệ thống.
7. BA và developer ký nhận danh sách các phần cần tích hợp backend ở phase 2, **không ngộ nhận prototype là production**.

---

## Phụ lục A — Nguồn baseline và cách kiểm chứng

- **Bản chuẩn giao diện đã chốt:** `LawVN_UIUX_V5_5_Fit_Viewport.html`.
- **Module sơ đồ tương ứng:** `LawVN_System_Design_V5_5_Fit_Viewport.html`.
- **Ảnh kiểm tra:** `LawVN_V5_5_Desktop_Fit_Preview.png`, `LawVN_V5_5_Mobile_Fit_Preview.png`.
- **Nguồn mô tả nghiệp vụ trước đó (bổ trợ, không ghi đè V5.5):** `LawVN_BA_Reverse_Engineering_UX_Requirements_v1.0(1).md`, `LawVN_BA_Hieu_He_Thong_Interactive_2_5D_Agent_Spec_v1.0(1).md`, `Tài liệu thiết kế LawVN tư vấn pháp luật lao động có AI hỗ trợ, một luật sư chịu.md`.

**Phương pháp kiểm chứng BA:** Phân tích cấu trúc HTML/CSS/JavaScript của V5.5 và đối chiếu yêu cầu chốt trong cuộc trao đổi. Một mục được gắn **[HTML]** không có nghĩa nó đã được QA đầy đủ hoặc liên kết backend. Các luồng chưa hiện thực phải giữ nhãn **[THIẾT KẾ TIẾP]** cho đến khi có bằng chứng thực thi.

## Phụ lục B — Bàn giao nhanh cho lập trình viên

> Hãy sử dụng `LawVN_UIUX_V5_5_Fit_Viewport.html` làm chuẩn hình ảnh; giữ nguyên bố cục, design tokens, onboarding và các cơ chế 2.5D. Không dựng lại từ đầu. Công việc UI tiếp theo là: (1) nối lựa chọn “Hiểu hệ thống” ở onboarding vào flow viewer, (2) thống nhất mock data xuyên bốn vai trò, (3) bổ sung màn tổng quan phân công/tiến độ cho Quản lý, (4) hoàn thiện trạng thái tương tác và responsive, (5) viết test theo AC-01 đến AC-30. Những chức năng liên quan AI, ASR, quyền thật, lưu server và dữ liệu pháp luật đều để ở tầng tích hợp riêng, không giả lập thành kết quả thật.
