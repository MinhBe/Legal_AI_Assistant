# LAWVN — BÁO CÁO PHÂN TÍCH NGHIỆP VỤ VÀ ĐẶC TẢ TRẢI NGHIỆM SẢN PHẨM

**Chủ đề:** Phân tích ngược trải nghiệm AI Lawyer; thiết kế lại luồng tiếp nhận người dùng, không gian làm việc, Chat / Tra cứu / Văn bản, nhập liệu âm thanh và phân quyền của LawVN  
**Loại tài liệu:** Business Analysis + UX Functional Specification + Interaction Contract  
**Phiên bản:** `1.0 — Working Draft`  
**Ngày lập:** 22/11/2026  
**Sản phẩm:** LawVN — Trợ lý AI tư vấn pháp luật Việt Nam  
**Website LawVN:** https://tuvanphapluatvn.vercel.app/  
**Website đối chiếu:** https://app.ailawyer.pro/  
**Trạng thái:** Đặc tả phân tích phục vụ xác nhận yêu cầu; **chưa phải xác nhận rằng các chức năng To-Be đã tồn tại**.

---

## 0. CÁCH ĐỌC VÀ GIỚI HẠN BẰNG CHỨNG

### 0.1. Mục tiêu tài liệu

Tài liệu này chuyển các mô tả bằng lời, 16 ảnh chụp và tài liệu BA hiện trạng LawVN thành một bản mô tả đủ chặt để các nhóm BA, Product Owner, UI/UX, frontend, backend, QA và bảo mật cùng sử dụng.

Một yêu cầu được xem là đủ rõ khi ít nhất xác định được **người thực hiện → điều kiện đầu vào → thao tác → thay đổi trạng thái → dữ liệu tạo ra/lưu lại → hành vi lỗi → quyền thực hiện → cách nghiệm thu**. Câu như “làm giống ChatGPT/Claude/AI Lawyer” chỉ được xem là *tham chiếu thiết kế*, không phải tiêu chí nghiệm thu.

### 0.2. Ba cấp bằng chứng và ký hiệu

| Nhãn | Ý nghĩa | Có thể dùng để khẳng định điều gì? |
|---|---|---|
| **[O] Observed** | Quan sát trực tiếp trên ảnh chụp do chủ sản phẩm cung cấp | Hình thái, nhãn, vị trí, bố cục và trạng thái đúng thời điểm chụp; **không suy ra** animation hoặc logic backend |
| **[D] Documented** | Được mô tả trong tài liệu BA hiện trạng của LawVN hoặc tài liệu công khai AI Lawyer | Hệ thống/tác giả **tuyên bố** có chức năng; chưa phải kiểm thử độc lập |
| **[R] Requested** | Yêu cầu đích được chủ sản phẩm diễn đạt trong cuộc trao đổi | Đây là hành vi mong muốn của LawVN, **chưa được xác nhận đã triển khai** |
| **[P] Proposed** | Đặc tả bổ sung do BA đưa ra để làm rõ yêu cầu, có thể chấp nhận hoặc hiệu chỉnh | Chưa phải quyết định chính thức của Product Owner |
| **[U] Unverified** | Chưa có nguồn, mã nguồn, kiểm thử hoặc truy cập đủ để kết luận | Không dùng làm cơ sở tuyên bố hệ thống đã hoạt động |

**Nguyên tắc quan trọng:** Ảnh có biểu tượng micro chỉ chứng minh rằng UI có nút micro, **không chứng minh** có streaming speech-to-text. Ảnh có thanh phần trăm chỉ chứng minh có cách hiển thị phần trăm, **không chứng minh** số đó phản ánh tiến độ xử lý thật.

### 0.3. Tài liệu và ảnh được đối chiếu

**Nguồn phía LawVN:**

1. Tệp `Pasted text.txt`: *LawVN – Phân tích BA: UI và tính năng hiện tại*, ngày 22/11/2026; cung cấp mô tả 16 màn hình, 24 chức năng, 7 vai trò, API hiện có, ràng buộc bảo mật và phạm vi demo.
2. `image.png` — 1919×989 px: trang chat LawVN, sidebar, header, vùng gợi ý, ô chat và nút micro.
3. `image(1).png` — 1460×618 px: máy tính lao động với nhiều nhóm phép tính.
4. `image(2).png` — 1396×465 px: trang theo dõi văn bản mới.
5. `image(3).png` — 1141×983 px: trang soạn hợp đồng từ mẫu khóa, biểu mẫu dài.
6. `image(4).png` — 1454×551 px: màn hình Hiểu hệ thống, lesson, sơ đồ và nội dung mô tả.

**Nguồn tham chiếu AI Lawyer — ảnh người dùng cung cấp:**

7. `image(5).png` — 668×673 px: màn hình Welcome / Loading.
8. `image(6).png` — 582×852 px: chọn nhóm người dùng.
9. `image(7).png` — 606×866 px: đề nghị cá nhân hóa workflow và nút đồng ý/bỏ qua.
10. `image(8).png` — 606×831 px: chọn jurisdiction.
11. `image(9).png` — 596×866 px: chọn tác vụ ưu tiên.
12. `image(10).png` — 561×845 px: chọn tần suất sử dụng.
13. `image(20261122-153328).png` — 548×739 px: màn hình “Preparing your space”.
14. `image(20261122-153737).png` — 1919×785 px: workspace desktop AI Lawyer.
15. `image(20261122-153747).png` — 637×326 px: menu dấu ba chấm với Web search / Explain / Deep research.
16. `image(20261122-153753).png` — 213×206 px: nút micro ở khung nhập.
17. `image(20261122-153800).png` — 390×743 px: lát cắt sidebar workspace.

**Chú ý đếm nguồn:** Có **5 ảnh LawVN + 11 ảnh AI Lawyer = 16 ảnh**; tệp BA là nguồn bổ sung, không tính là ảnh.

**Nguồn web tham khảo trực tiếp:**

- AI Lawyer App: https://app.ailawyer.pro/ — công cụ web chỉ đọc được trang HTML hạn chế; không xác nhận được animation, ASR hoặc workflow bên trong ứng dụng đang chạy.
- AI Lawyer — Chats page: https://cms.ailawyer.pro/docs/what-you-can-do-with-ai-lawyer-s-chat-features/
- AI Lawyer — Docs page: https://cms.ailawyer.pro/docs/what-you-can-do-with-ai-lawyer-s-docs-features/
- AI Lawyer — Quick Start Guide: https://ailawyer.pro/docs
- AI Lawyer — Changelog: https://cms.ailawyer.pro/changelog/
- AI Lawyer — Privacy Policy: https://cms.ailawyer.pro/privacy-policy/

**Giới hạn kiểm chứng trực tiếp:** Truy cập bằng công cụ web đến trang gốc và `/demo` của LawVN trong phiên nghiên cứu này không thành công. Nhận định *As-Is* vì vậy dựa trên ảnh và tệp BA do chủ sản phẩm cung cấp, không phải kiểm thử độc lập trên hệ thống đang chạy. Nội dung pháp lý, API và số liệu nội bộ trong tệp BA phải được đối chiếu riêng khi nghiệm thu.

---

## 1. EXECUTIVE SUMMARY — TỔNG QUAN CHO NGƯỜI RA QUYẾT ĐỊNH

### 1.1. Vấn đề kinh doanh

LawVN có định hướng xây dựng trợ lý pháp lý Việt Nam có khả năng trả lời kèm căn cứ Điều–Khoản–Điểm, xác định hiệu lực pháp luật theo thời điểm, xử lý tài liệu, tính quyền lợi và đưa trường hợp cần thiết sang luật sư. Tuy nhiên, giao diện hiện tại đang biểu diễn sản phẩm như **một tập hợp trang chức năng độc lập**. Việc điều hướng, điền biểu mẫu, xem công cụ và trò chuyện chưa hợp nhất thành một trải nghiệm xuyên suốt.

Từ góc độ người dùng mới, vấn đề không đơn thuần là “giao diện xấu”. Vấn đề là **người dùng phải hiểu kiến trúc sản phẩm trước khi có thể giải quyết vấn đề pháp lý của mình**. Họ phải tự đoán nên chọn “Máy tính”, “Rà soát hợp đồng”, “Theo dõi văn bản mới”, “Soạn văn bản”, “Hiểu hệ thống” hay nhập câu hỏi. Số lượng và độ nổi bật của các entry point khiến luồng hành động chính bị phân tán.

Chủ sản phẩm muốn thay đổi mô hình này theo hướng **chat-first, task-oriented, role-aware workspace**:

- Có một điểm bắt đầu đơn giản như trợ lý hội thoại; các công cụ chuyên biệt xuất hiện đúng ngữ cảnh.
- Có onboarding bằng tiếng Việt, một câu hỏi/một màn hình, thanh tiến độ và khả năng bỏ qua thu thập thông tin không thiết yếu.
- Người trải nghiệm chọn persona và nhu cầu để được dẫn tới không gian làm việc tương ứng.
- Các chế độ Chat, Tra cứu và Văn bản/Work có workflow riêng, nhưng vẫn chia sẻ hồ sơ, file và lịch sử.
- Nhập giọng nói dạng **incremental real-time transcription**; hỗ trợ kéo thả/tải file âm thanh rồi chuyển thành văn bản.
- Trong chế độ văn bản, người dùng vừa xem, vừa sửa trực tiếp, vừa nhận đề xuất chỉnh sửa từ AI, có kiểm soát phiên bản.
- Giao diện desktop và mobile nhất quán, tự thích ứng theo kích thước và thiết bị.
- Persona demo **không đồng nghĩa** với vai trò xác thực hoặc quyền backend.

### 1.2. Tuyên bố bài toán (Problem Statement)

> Người mới truy cập LawVN chưa có một hành trình rõ ràng từ việc mô tả vấn đề pháp lý đến nhận kết quả có thể kiểm chứng hoặc tài liệu có thể chỉnh sửa. Các chức năng nằm ở những trang tách rời; thông tin trên màn hình nhiều và nhỏ; những nút thuộc chuyên gia/quản trị có thể xuất hiện trong trải nghiệm khách; nhập liệu âm thanh chưa đạt hành vi mong muốn; và luồng tài liệu chưa hỗ trợ chỉnh sửa liên tục trong cùng không gian làm việc.

### 1.3. Mục tiêu sản phẩm (Outcome, không đồng nghĩa với feature)

| Mã | Outcome kỳ vọng | Cách đo đề xuất | Baseline |
|---|---|---|---|
| G01 | Người dùng hiểu họ cần bắt đầu ở đâu | Tỷ lệ hoàn thành nhiệm vụ đầu tiên, first-click success | Chưa đo |
| G02 | Giảm sự phân tán trong điều hướng | Số quyết định bắt buộc để bắt đầu một tác vụ phổ biến; số lần quay lại | Chưa đo |
| G03 | Nói bằng micro tạo transcript hữu dụng | Tỷ lệ phiên STT có transcript; WER/CER trên bộ audio tiếng Việt; độ trễ từ giọng nói đến hiển thị chữ | Chưa đo |
| G04 | File âm thanh có thể đi qua toàn bộ pipeline | Tỷ lệ upload → decode → ASR → duyệt → chèn vào workflow thành công | Chưa đo |
| G05 | Sửa văn bản không đứt mạch công việc | Tỷ lệ hoàn thành một sửa đổi từ tài liệu gốc đến bản xuất; tỷ lệ khôi phục bản nháp | Chưa đo |
| G06 | Người dùng thấy căn cứ và hiệu lực pháp luật | Tỷ lệ câu trả lời có citation hợp lệ, mở được nguyên văn và ngày hiệu lực | Nguồn BA nêu kiểm thử nội bộ; chưa audit độc lập |
| G07 | Không có leo thang đặc quyền qua chọn persona | Số tình huống truy cập chéo vai trò thành công | Mục tiêu 0; chưa pentest |
| G08 | Giao diện hoạt động được ở mobile | Tỷ lệ hoàn thành các kịch bản trọng tâm trên viewport 375/390 px | Chưa đo |

**Không chấp nhận** dùng tính từ “đẹp”, “mượt”, “giống ChatGPT” hoặc “thông minh” làm tiêu chí nghiệm thu duy nhất. Mỗi nhận định đó phải gắn với hành vi có thể quan sát hoặc chỉ số đo được.

### 1.4. Nguyên tắc thiết kế chủ đạo

1. **One primary action:** mỗi trạng thái màn hình có một hành động chính dễ nhận ra.
2. **Progressive disclosure:** chức năng hiển thị theo nhiệm vụ và quyền, không bày tất cả ngay từ đầu.
3. **Preserve context:** hội thoại, hồ sơ, tài liệu, tác vụ và bản nháp có liên kết rõ.
4. **Explain legal provenance:** kết quả pháp lý phải hiển thị căn cứ, hiệu lực và nguồn.
5. **No silent privilege escalation:** lựa chọn giao diện không cấp đặc quyền backend.
6. **Explicit data handling:** trước upload, ghi âm hoặc xử lý dữ liệu nhạy cảm phải minh bạch hành động và quyền riêng tư.
7. **Recoverable workflows:** sự cố mạng, reload, đổi thiết bị hoặc thao tác nhầm không được âm thầm làm mất dữ liệu đã lưu.

---

## 2. PHÂN TÍCH AS-IS: LAWVN HIỆN TẠI

### 2.1. Inventory năng lực đang được mô tả

Tài liệu BA nêu **24 tính năng (F01–F24), 16 màn hình, 7 vai trò**, tổ chức theo năm nhóm chính: hỏi đáp, công cụ tính, rà soát/soạn thảo, theo dõi pháp luật, quản trị tri thức. Những con số là **[D] tài liệu mô tả**, không được hiểu là từng tính năng đã vượt qua E2E test.

Dữ liệu nghiệp vụ theo BA: 21.978 đơn vị điều luật và 200 bản án/án lệ; truy xuất Postgres/pgvector, triển khai Vercel/Modal/Neon; bảo vệ thông tin nhạy cảm A/B; trích dẫn hiệu lực theo thời gian. Các con số/cấu hình cần xác nhận bằng truy vấn hệ thống và phiên bản mã khi audit kỹ thuật.

### 2.2. Màn hình chat hiện tại — `image.png` (1919×989)

**Bố cục quan sát [O]:**

- Sidebar nền tối chiếm xấp xỉ **356/1919 ≈ 18,6% bề rộng** ảnh chụp.
- Header phía trên vùng phải cao khoảng **72/989 ≈ 7,3% chiều cao** ảnh.
- Khu vực nội dung chính chiếm khoảng **81,4% bề rộng** còn lại, nhưng vùng bắt đầu hội thoại được đặt như landing page, không phải một workspace tác vụ đa chế độ.
- Phần gợi ý ở giữa màn hình có tiêu đề và bốn chip câu hỏi; khu nhập ở phía dưới được bao bởi một dải chiều cao lớn so với nội dung thực.
- Các hành động “Đồ thị”, “Tải lên”, “Thu thập”, “Soạn thảo” nằm trên header; ở sidebar cũng có “Soạn văn bản”, “Máy tính”, “Rà soát hợp đồng”, “Theo dõi luật mới”, “Hiểu hệ thống”.
- Có nút ghim/tệp, mic, gửi và ô checkbox “Dùng tài liệu đã duyệt”.

**Diễn giải BA:** Các chức năng đang cạnh tranh sự chú ý. Trạng thái màn hình không làm rõ câu hỏi “Tôi là người lao động, tôi muốn hỏi một vấn đề; bước đầu tiên là gì?”. Hơn nữa, trong ảnh chưa có phân biệt trực quan đầy đủ giữa “hành động chat”, “chế độ nghiên cứu”, “mở công cụ”, “tải tài liệu” và “chuyển đến trang quản trị”.

**Không kết luận từ ảnh [U]:** micro thực sự tạo transcript hay không; upload có ASR hay không; sidebar đã responsive chưa; chat có streaming token hay không; các nút header có thật sự gọi được API quản trị không.

### 2.3. Máy tính lao động — `image(1).png` (1460×618)

**Quan sát [O]:** Một thanh tiêu đề độc lập, hộp mô tả, sáu tab tính toán (“Báo trước”, “Thời gian làm việc”, “Trợ cấp thôi việc”, “Trợ cấp mất việc”, “Sa thải trái luật”, “Thời hiệu”), tiếp đến là biểu mẫu. Mọi thành phần hiển thị theo một phong cách trang công cụ riêng, ít liên hệ với ngữ cảnh chat.

**Phân tích:** Công cụ tính có giá trị khi cần dữ liệu đầu vào có cấu trúc và công thức; nhưng việc tách thành một trang độc lập làm đứt mạch trao đổi nếu người dùng vừa hỏi “Tôi bị chấm dứt hợp đồng được bao nhiêu tiền?”. Một workflow đầy đủ cần giữ được ngữ cảnh câu hỏi, dữ liệu nhập, giả định, căn cứ tính và khả năng quay lại hội thoại.

**Phân biệt:** Không phải mọi phép tính đều phù hợp đặt vào chat thuần túy. Phần **form tính toán** vẫn cần tồn tại, nhưng được quản lý như một công cụ/không gian nhiệm vụ trong cùng sản phẩm.

### 2.4. Theo dõi văn bản mới — `image(2).png` (1396×465)

**Quan sát [O]:** Trang có layout cơ bản: liên kết quay lại, tiêu đề lớn, mô tả, các checkbox lĩnh vực, một ô từ khóa, nút Đăng ký, thông báo chưa có đăng ký. Mẫu typography, spacing và cấu trúc khác rõ so với chat dark theme.

**Phân tích:** Vấn đề là mất tính liên tục thiết kế. Người dùng chuyển từ một giao diện chatbot tối sang một form trông như trang HTML nền tảng. Điều này tạo cảm giác đang đi qua nhiều sản phẩm ghép nối thay vì một hệ thống.

### 2.5. Soạn thảo mẫu — `image(3).png` (1141×983)

**Quan sát [O]:** Cột danh sách mẫu bên trái rộng xấp xỉ 300 px (~26% ảnh), khu form bên phải chiếm khoảng 66% ảnh, các trường kéo dài theo một cột: số hợp đồng, ngày ký, địa điểm, thông tin Bên A, người lao động, thời hạn, mô tả, địa điểm làm việc, tiền lương... Các nhãn và trường tương đối nhỏ, mật độ cao.

**Phân tích:** Người dùng phải điền một danh sách trường dài trước khi nhìn thấy rõ cấu trúc tài liệu cuối. Trải nghiệm mong muốn lại là **soạn và sửa trong tài liệu thật**, kết hợp trợ lý chat, form thông tin và bản xem trước. Cần nhận diện hai thực thể: `TemplateVersion` bị khóa và `DocumentDraft` có thể chỉnh sửa.

### 2.6. Hiểu hệ thống — `image(4).png` (1454×551)

**Quan sát [O]:** Lesson navigation cột trái, vùng nội dung lớn chứa tiêu đề, badge tiến độ, sơ đồ xử lý và cột hướng dẫn. Nội dung tập trung giải thích kiến trúc hoạt động của sản phẩm, không phục vụ ngay nhu cầu tư vấn pháp lý của khách mới.

**Phân tích:** Đây là màn hình giới thiệu công nghệ phù hợp với demo kỹ thuật, nhưng không nên bị đặt ngang với thao tác “Tôi cần hỏi luật” trong hệ điều hướng dành cho người dùng phổ thông.

### 2.7. Root causes — giả thuyết nghiệp vụ (không phải kết luận mã nguồn)

| Mã | Hiện tượng | Giả thuyết nguyên nhân | Bằng chứng hiện có | Cần xác minh |
|---|---|---|---|---|
| PA-01 | UI mỗi trang một kiểu | Màn hình được phát triển độc lập, thiếu design system | Ảnh; BA tự nêu | Component inventory và CSS tokens |
| PA-02 | Quá nhiều lối vào | Điều hướng dựa theo module kỹ thuật thay vì nhiệm vụ | Sidebar/header ảnh | Usability test đầu tiên |
| PA-03 | Chức năng hiển thị chưa theo vai | Menu mang tính tĩnh, phân vai chưa gắn IA | BA hiện trạng | Route guards, menu config |
| PA-04 | Chuyển file/audio chưa tốt | Pipeline ASR/upload chưa được kiểm soát đầu-cuối | Chủ sản phẩm báo lỗi | Logs, API, MIME, ASR provider |
| PA-05 | Thiếu thao tác sửa văn bản tại chỗ | Soạn thảo ưu tiên biểu mẫu, không có editor workflow | Ảnh form | Kiểm tra frontend/editor/API |
| PA-06 | Không có mobile hoàn chỉnh | Responsive chưa có tiêu chí nghiệm thu | Chủ sản phẩm/BA | Test viewport & device |
| PA-07 | Quyền demo dễ nhầm với quyền thực | Persona, role, permissions chưa tách khái niệm | Mô tả onboarding | Auth/session/RBAC code |

---

## 3. REVERSE ENGINEERING AI LAWYER: HÌNH THÁI VÀ HÀNH VI

### 3.1. Phạm vi phân tích ngược

Đây là **experience reverse engineering** dựa trên UI quan sát và tài liệu công khai. Không khẳng định biết source code, DOM thực tế, thư viện animation, database schema, protocol ASR hoặc logic phân quyền nội bộ của AI Lawyer.

**Bằng chứng tài liệu chính thức [D]:** AI Lawyer mô tả chat, sắp xếp hội thoại theo folder/case, tệp ở mức folder, voice messages, lịch sử, các công cụ tài liệu tóm tắt/so sánh/soạn và phiên bản mobile. Không có bằng chứng độc lập xác nhận live partial transcript như yêu cầu của LawVN. Tài liệu/FAQ của AI Lawyer về lưu tệp có thông tin chưa hoàn toàn nhất quán giữa các trang; vì vậy không dùng tuyên bố lưu trữ đó làm đặc tả an toàn cho LawVN.

### 3.2. Onboarding — tỷ lệ và bố cục quan sát

Các ảnh onboarding rộng 548–668 px, cao 673–866 px. Đây là **kích thước file ảnh**, chưa phải CSS viewport hay giá trị pixel thực của thiết bị. Có thể mô tả cấu trúc tỷ lệ như sau:

| Vùng | Hình thái quan sát [O] | Tỷ lệ To-Be tham khảo [P], không phải đo chính xác từ AI Lawyer |
|---|---|---|
| Top progress | Đường mảnh sát phần đầu, có đoạn đã hoàn thành | Lề ngang 7–10% khung; chiều dày 3–4 px trên viewport mobile |
| Trung tâm nội dung | Icon, tiêu đề lớn, mô tả hoặc các lựa chọn xếp dọc | Cột nội dung ~82–90% chiều rộng khung; tối đa 480–560 px trên desktop |
| Khoảng thở phía trên | Nhiều khoảng trắng trước tiêu đề/trường nhập | Phân bổ linh hoạt theo chiều cao, tránh cố định `margin-top` cứng |
| Khu lựa chọn | Các thẻ bo tròn, mỗi hàng một phương án, nút radio cuối hàng | Một lựa chọn / hàng; chiều cao tương tác khuyến nghị 48–56 px |
| Footer hành động | Back/Skip bên trái, Next bên phải; cố định gần đáy | Hai hành động trong một hàng khi đủ chỗ; cách mép ~24–40 px |
| Typography | Tiêu đề nổi bật, nội dung phụ mờ hơn | Đề xuất 28–34 px / 16 px / 14 px theo desktop-mobile; kiểm tra accessibility |

**Quan sát trình tự 7 ảnh:**

1. Welcome/Loading — lời chào “Hi, I'm AI Lawyer”, dòng giới thiệu và phần trăm.
2. “Who are you?” — Individual, Legal professional, Business owner, Other; radio selection.
3. Giới thiệu cá nhân hóa — cho chọn “No, thanks” hoặc “Yes, fine by me”.
4. “Select your jurisdiction” — lựa chọn phạm vi pháp luật; có Skip.
5. “What do you need most?” — soạn tài liệu, kiểm tra hợp đồng, nghiên cứu pháp lý, compliance, khác.
6. “How often will you use AI Lawyer?” — Daily, Weekly, Occasionally; có Skip.
7. “Preparing your space” — mô phỏng/cập nhật tiến độ chuẩn bị workspace.

**Nhận định nghiệp vụ:** Onboarding tạo cảm giác hệ thống “đã hiểu tôi” trước khi mở vào workspace. Mỗi lần nhấn Next có một ý nghĩa riêng. Số bước nhiều nhưng gánh nặng nhận thức trên mỗi bước nhỏ. Tuy nhiên onboarding nhiều bước cũng là điểm gây rơi rụng; không được giả định rằng copy nguyên số màn hình sẽ tự động làm tăng tỷ lệ hoàn thành.

### 3.3. Workspace — desktop screenshot `1919×785`

**Tỷ lệ ước lượng từ screenshot [O]:**

- Sidebar trái xấp xỉ 380–390 px, tương đương **19,8–20,3%** chiều rộng ảnh.
- Main workspace xấp xỉ **80%** chiều rộng ảnh.
- Khung composer trải từ khoảng x ≈ 600 đến x ≈ 1700; tương đương **~1.100 px**, **~57% bề rộng ảnh**; đây là ước lượng từ ranh giới nhìn thấy, không phải số đo DOM.
- Vùng tiêu đề/prompt ở giữa main; nền tương đối phẳng; số lượng nút lớn được giảm bằng cách cho phần lớn chức năng đi vào sidebar hoặc overflow menu.

**Cấu trúc:**

```text
┌────────────────── Sidebar (~20%) ──────────────────┬──────────────────── Main (~80%) ─────────────────────┐
│ Workspace, menu                                   │                                        Account/Status │
│ Search                                            │                                                       │
│ New chat                                          │           Welcome / prompt suggestions              │
│ Workspace files                                   │         [chip] [chip] [chip] [chip] →               │
│ Agreement summary                                 │         [chip] [chip] [chip] [chip] →               │
│ Compare agreements                                │                                                       │
│ Create agreement                                  │                                                       │
│ Cases [ + ]                                       │      ┌──────── Composer (~57% viewport) ─────────┐  │
│ Chats [ + ]                                       │      │ Ask anything                             │  │
│                                                   │      │  paperclip  analyze  ...             mic │  │
│ Profile / Exit                                    │      └───────────────────────────────────────────┘  │
└───────────────────────────────────────────────────┴───────────────────────────────────────────────────────┘
```

**Lưu ý:** Đây là minh họa cấu trúc ảnh, không phải giao diện chạy và không phải bản vẽ kỹ thuật pixel-perfect.

### 3.4. Prompt carousel

Ảnh workspace có các prompt chip trải theo hàng ngang; phần ở hai bên dần khuất hoặc mờ. Chủ sản phẩm muốn các chip **tự trượt liên tục**, **dừng khi hover**, sau đó **tiếp tục khi con trỏ rời khỏi**. Hiệu ứng chuyển động là **[R] yêu cầu LawVN**, chưa xác minh được trực tiếp từ ảnh tĩnh AI Lawyer.

### 3.5. Overflow menu

Ảnh có nút `...`, khi mở hiện: `Web search`, `Explain`, `Deep research`. Chỉ có bằng chứng về **nhãn và vị trí** của menu [O], không suy ra pipeline bên dưới. LawVN cần cùng một nguyên lý: công cụ nâng cao được nhóm sau dấu `...`, với nhãn và hành vi Việt hóa phù hợp quyền người dùng.

### 3.6. Kết luận đối chiếu

AI Lawyer tham chiếu tốt cho: **onboarding có tiến độ; phân luồng dựa trên nhu cầu; workspace gọn; sidebar có hồ sơ/tệp/lịch sử; prompt suggestions; overflow menu; document tasks**. Không dùng AI Lawyer làm bằng chứng rằng cần hoặc có sẵn: ASR partial streaming, RBAC an toàn, redaction dữ liệu, provenance pháp luật Việt Nam hay editor cộng tác thời gian thực.

---

## 4. VISION TO-BE: KIẾN TRÚC TRẢI NGHIỆM LAWVN

### 4.1. Tầm nhìn sản phẩm

**Một trợ lý AI pháp lý có cửa vào đơn giản như chat, nhưng khi người dùng cần tính toán, tra cứu theo hiệu lực, soạn hoặc sửa hợp đồng thì hệ thống chuyển sang công cụ chuyên môn phù hợp, giữ nguyên hồ sơ và ngữ cảnh.**

### 4.2. Các không gian chức năng

| Không gian | Đối tượng | Mục đích thực tế | Hình thức UI chính |
|---|---|---|---|
| **Chat** | Tất cả persona có quyền chat | Hỏi đáp, giải thích, làm rõ tình tiết, hỏi tiếp | Conversation thread + composer |
| **Tra cứu** | Người dùng, luật sư | Tra cứu pháp luật có nguồn, hiệu lực theo ngày, đối chiếu án lệ | Search/research panel + citations + timeline |
| **Văn bản (Work)** | Người dùng, HR, luật sư | Upload, phân tích, tạo, sửa, so sánh, xuất văn bản | Document canvas + AI side panel + revisions |
| **Hồ sơ** | Người dùng xác thực, luật sư | Gắn chat/tệp/kết quả vào một vụ việc | Case explorer |
| **Chuyên gia** | Lawyer/review-authorized | Duyệt câu khó, xử lý ca, kết luận | Work queue, case detail, review controls |
| **Kho tri thức/Quản trị** | Admin/dev có quyền tương ứng | Duyệt luật, mẫu, OCR, thu thập nguồn, graph | Administrative workspace |

### 4.3. Nguyên tắc IA

- **Giao diện chức năng không đồng nghĩa với route độc lập.** Các route đang có có thể được giữ làm entry/deep link, nhưng chúng phải dùng chung App Shell.
- **Chọn persona không mở trực tiếp backend permission.** Persona điều chỉnh UI/flow; quyền do server xác thực.
- **Tác vụ dùng chung ngữ cảnh.** Một file có thể thuộc workspace, một hồ sơ và/hoặc một cuộc trò chuyện; quyền truy cập được tính từ chủ sở hữu và chính sách chia sẻ.
- **Các công cụ được gọi theo nhu cầu.** “Tính trợ cấp” từ chat có thể mở calculator bên trong Work, thay vì ném người dùng sang trang hoàn toàn khác.
- **Điều kiện pháp lý là lớp dữ liệu bắt buộc.** Citation, version, effective date và tình trạng phê duyệt tài liệu phải đi cùng kết quả nghiệp vụ, không chỉ thêm bằng vài dòng chú thích UI.

### 4.4. Đề xuất cấu trúc điều hướng theo vai trò [P]

```text
LawVN
├── Onboarding / Demo experience
│   ├── Welcome
│   ├── Select persona
│   ├── Consent / Skip
│   ├── Jurisdiction + UI language
│   ├── Needs / Tasks
│   ├── Frequency
│   └── Workspace setup
├── Main workspace (role-aware)
│   ├── Chat
│   ├── Tra cứu pháp luật
│   ├── Văn bản / Work
│   ├── Hồ sơ (Cases)
│   ├── Tệp (Files)
│   ├── Lịch sử (Chats)
│   └── Công cụ / More
├── Expert workspace (authorized)
│   ├── Hàng chờ duyệt
│   ├── Chuyển chuyên gia
│   ├── Phân tích hồ sơ từ ghi âm
│   └── Tin pháp luật chuyên gia
└── Admin workspace (authorized)
    ├── Nạp / Duyệt văn bản
    ├── Thư viện mẫu và phiên bản
    ├── Thu thập nguồn
    ├── Knowledge Graph
    └── Công cụ kỹ thuật (dev only)
```

### 4.5. Những đối tượng khác nhau cần có tên chính xác

- **Persona:** vai trò trải nghiệm được chọn khi onboarding.
- **Role:** vai trò kỹ thuật đã được xác thực bởi server.
- **Permission:** quyền được cấp thực tế cho một hành động/tài nguyên.
- **Mode:** Chat / Tra cứu / Văn bản.
- **Tool:** hành động chuyên biệt, ví dụ tính trợ cấp hoặc so sánh hợp đồng.
- **Case:** hồ sơ/vụ việc; không phải chat.
- **Chat:** luồng hội thoại; có thể thuộc một case.
- **File:** tệp nguồn; metadata về chủ sở hữu, trạng thái xử lý, loại dữ liệu.
- **Template:** mẫu chuẩn có phiên bản và quy trình phê duyệt.
- **Draft:** tài liệu phát sinh từ mẫu hoặc file gốc, có thể sửa.

Nhầm lẫn các khái niệm này là nguyên nhân phổ biến khiến UX và backend không khớp nhau.

---

## 5. ONBOARDING LAWVN — ĐẶC TẢ CHI TIẾT TỪNG MÀN

### 5.1. Quy tắc chung của luồng

- Mỗi màn chỉ tập trung vào **một câu hỏi chính** hoặc một hành động chính.
- Mỗi bước có tiêu đề rõ, nội dung phụ ngắn (ưu tiên một đến hai câu), thanh tiến độ và vùng hành động cố định ở cuối.
- `Back` phải quay lại bước trước mà không làm mất lựa chọn.
- `Next` chỉ kích hoạt khi thỏa điều kiện của bước; không bắt buộc với lựa chọn có `Skip`.
- `Skip` không được ngầm hiểu là “đã đồng ý”.
- Nếu reload, hệ thống có thể khôi phục trạng thái onboarding bằng **non-sensitive session context**; không bắt buộc lưu vào tài khoản khi chưa có consent.
- Người dùng bàn phím có thể chọn radio, di chuyển focus, đọc được nhãn và nhận diện được lỗi.

### 5.2. ONB-01 — Welcome / Giới thiệu

**Mục đích:** Giải thích LawVN là gì, giá trị chính, tính chất demo và giới hạn pháp lý. **Không biến welcome thành trang quảng cáo dài.**

**Bố cục:** trên cùng là progress/brand, vùng giữa là biểu tượng nhận diện + tiêu đề 1–2 dòng + mô tả ngắn; footer chỉ một CTA “Bắt đầu trải nghiệm” và một liên kết thông tin phù hợp.

**Copy gợi ý [P]:**

> **Chào mừng đến với LawVN**  
> Trợ lý AI hỗ trợ tra cứu pháp luật Việt Nam, kiểm tra hợp đồng và soạn văn bản có căn cứ. Đây là phiên bản demo; các kết quả cần được đối chiếu trước khi sử dụng cho quyết định pháp lý quan trọng.

**Input:** click CTA.  
**Output:** tạo onboarding session chưa đặc quyền; chuyển ONB-02.  
**Lỗi:** tải cấu hình thất bại → retry hoặc chế độ demo offline có giới hạn và thông báo đúng.

### 5.3. ONB-02 — Chọn vị trí muốn trải nghiệm

**Yêu cầu [R]:** Người dùng chọn thử vai: khách vãng lai, người dùng, khách chuyên nghiệp, luật sư, admin/quản lý, lập trình viên. 

**Đặc tả [P]:**

| Persona hiển thị | Persona key | Mô tả ngắn trên UI | Quyền thực tế khi tự chọn |
|---|---|---|---|
| Khách vãng lai | `visitor` | Hỏi thử nhanh, không cần lưu tài khoản | Quyền public/anonymous |
| Người dùng | `individual` | Tra cứu và quản lý câu hỏi cá nhân | Quyền tùy phiên xác thực; không tự tăng |
| Khách chuyên nghiệp / HR | `professional` | Hợp đồng, tính quyền lợi, theo dõi văn bản | Trải nghiệm phù hợp; vẫn chịu RBAC |
| Luật sư | `lawyer_demo` | Xem quy trình tư vấn và duyệt hồ sơ | Mô phỏng nếu chưa đăng nhập lawyer thật |
| Quản trị viên | `admin_demo` | Xem quy trình quản trị dữ liệu | Sandbox/read-only demo nếu không xác thực |
| Lập trình viên | `developer_demo` | Xem cơ chế kỹ thuật, trạng thái và API mẫu | Không cho điều khiển production |

**Tương tác:** chỉ chọn một; hàng được chọn có nền/viền/radio rõ ràng; Next kích hoạt; Back giữ lựa chọn.

**Acceptance:** Sửa `demo_persona` trong request hoặc client storage không làm thay đổi server-side `permissions`.

### 5.4. ONB-03 — Đề nghị cá nhân hóa và đồng ý

**Mục đích:** Hỏi thêm thông tin để cá nhân hóa công cụ và hướng dẫn ban đầu; giải thích rõ lý do.

**Hai lựa chọn:**

- `Không, bỏ qua` → lưu `personalization_consent = declined`, chuyển trực tiếp tới workspace mặc định hoặc bỏ qua các bước tùy chọn theo chính sách product.
- `Đồng ý, tiếp tục` → lưu `personalization_consent = granted` cùng version nội dung thông báo và thời điểm; chuyển ONB-04.

**Không được đánh đồng:** consent cá nhân hóa ≠ consent ghi âm ≠ consent gửi nội dung cho mô hình bên thứ ba ≠ consent lưu hồ sơ. Những hoạt động này có mục đích/luồng xử lý khác nhau; cần xem xét cơ sở pháp lý thích hợp và minh bạch riêng.

### 5.5. ONB-04 — Quốc gia, phạm vi luật và ngôn ngữ

**Điểm nghiệp vụ quan trọng:** “Bạn đến từ quốc gia nào?” và “Bạn muốn tra cứu pháp luật của quốc gia nào?” là **hai câu khác nhau**. AI Lawyer hỏi `jurisdiction`; LawVN hiện tập trung pháp luật Việt Nam. Không nên cho chọn Nhật/Trung rồi để người dùng hiểu sai rằng hệ thống đã hỗ trợ luật Nhật/Trung.

**Đề xuất trường [P]:**

| Trường | Giá trị | Quy tắc |
|---|---|---|
| `country_of_residence` | Việt Nam / Nhật Bản / Trung Quốc / Khác / Bỏ qua | Dùng cá nhân hóa nếu có mục đích và consent phù hợp |
| `ui_locale` | `vi`, `en`, `ja`, `zh` | Ngôn ngữ UI; không tự thay nguồn luật |
| `legal_jurisdiction` | `VN` trong phạm vi demo hiện tại | Hiển thị rõ “Phạm vi hỗ trợ: pháp luật Việt Nam” |
| `legal_language` | Mặc định tiếng Việt | Ngôn ngữ văn bản luật gốc; bản dịch phải có nhãn |

**Ràng buộc:** Tài liệu BA hiện trạng xác định UI tiếng Việt; đọc được câu hỏi không dấu và vài ngoại ngữ không có nghĩa là toàn bộ localization đã được triển khai. Bốn ngôn ngữ giao diện là **yêu cầu mới cần công sức dịch và kiểm thử**.

### 5.6. ONB-05 — Nhu cầu chính

**Các lựa chọn [R] + chuẩn hóa [P]:**

- Hỏi đáp pháp luật lao động.
- Tra cứu văn bản pháp luật theo ngày hiệu lực.
- Tính quyền lợi lao động.
- Kiểm tra / rà soát hợp đồng.
- Soạn / chỉnh sửa văn bản.
- Theo dõi thay đổi pháp luật.
- Chuẩn bị hồ sơ / chuyển tư vấn luật sư.
- Khác.

**Mô hình chọn:** [P] Cho phép tối đa 3 nhu cầu ưu tiên, nhưng không khóa các công cụ khác được phép dùng. Nếu muốn chỉ chọn một như ảnh AI Lawyer, cần chốt trong thiết kế cuối. Kết quả ảnh hưởng **thứ tự công cụ gợi ý**, không ảnh hưởng quyền truy cập.

### 5.7. ONB-06 — Tần suất

- Hằng ngày (`daily`).
- Hằng tuần (`weekly`).
- Thỉnh thoảng (`occasionally`).
- Bỏ qua (`unknown`).

Dữ liệu này chỉ nhằm gợi ý trải nghiệm và nhắc việc khi người dùng tự bật thông báo. **Không tự tạo lịch gửi thông báo** chỉ vì người dùng chọn “Hằng ngày”.

### 5.8. ONB-07 — Chuẩn bị workspace

**Yêu cầu [R]:** hiển thị phần trăm tiến độ thay vì để màn hình trống khi cấu hình workspace.

**Phân loại tiến độ [P]:**

1. **Tiến độ onboarding (deterministic):** số bước đã hoàn tất / số bước bắt buộc và tùy chọn đã tham gia. Có thể tính chính xác.
2. **Tiến độ chuẩn bị client:** tải cấu hình, dựng local session, chuẩn hóa menu/locale. Chỉ hiện % khi biết được từng task và trọng số.
3. **Tiến độ khởi động backend:** Modal có thể cold start 1–2 phút (theo BA); khi không biết tỷ lệ hoàn thành, phải dùng spinner/status thực (“Đang khởi động dịch vụ”), **không giả phần trăm**.

**Trạng thái:** initializing → loading_preference → checking_session → ready; hoặc error/retry/degraded_demo.  
**Không chặn quá lâu:** Nếu không có tác vụ thực sự cần chờ, không nên tạo animation giả chỉ để kéo dài onboarding.

### 5.9. Luồng onboarding tổng hợp

```mermaid
flowchart TD
 A[Welcome] --> B[Chọn demo persona]
 B --> C{Đồng ý cá nhân hóa?}
 C -- Có --> D[Quốc gia / Ngôn ngữ]
 D --> E[Nhu cầu sử dụng]
 E --> F[Tần suất]
 F --> G[Chuẩn bị workspace]
 C -- Không --> G
 G --> H{Phiên sẵn sàng?}
 H -- Có --> I[Workspace theo persona và permissions]
 H -- Chưa --> J[Thông báo trạng thái / Retry]
 J --> H
```

---

## 6. APP SHELL VÀ DESIGN SYSTEM — TỶ LỆ, KHÔNG GIAN, TYPOGRAPHY

### 6.1. Nguyên tắc đo tỷ lệ

Các con số dưới đây là **đề xuất layout LawVN [P]**, xuất phát từ tỷ lệ tham chiếu screenshot, không phải claim CSS gốc AI Lawyer. Khi triển khai, ưu tiên breakpoint và điều kiện nội dung hơn là khóa mọi pixel.

### 6.2. Desktop 1440–1920 px

| Thành phần | Giá trị đề xuất [P] | Ý nghĩa |
|---|---|---|
| Sidebar mở | `280–320 px` (không nên luôn là 20% vì quá rộng ở 1920 px) | Điều hướng, Files, Cases, Chats |
| Sidebar thu gọn | `64–76 px` | Icon + tooltip; giữ vùng làm việc rộng |
| Header | `56–64 px` | Mode switch, trạng thái phiên, hành động ngữ cảnh |
| Nội dung Chat | `max-width: 880–1000 px` | Độ dài dòng vừa đọc, tránh kéo chữ tràn toàn màn |
| Composer Chat | `width: min(100%, 880–1000 px)` | Nằm trong khung hội thoại, không phụ thuộc chính xác độ rộng viewport |
| Composer tối thiểu | Hai hàng / có thể tăng chiều cao theo text | File, công cụ, mic, gửi không chen nhau |
| Work split | Document canvas 60–70%; AI panel 30–40% *của vùng Work* | Không gồm sidebar; cho kéo thay đổi tỷ lệ nếu cần |
| Khoảng cách chung | base spacing 4/8/12/16/24/32 px | Bậc spacing rõ ràng |
| Bo góc | input/card 12–16 px; composer 20–28 px | Dùng design tokens, không tùy tiện từng trang |
| Vùng bấm tối thiểu | 44×44 CSS px cho action quan trọng | Tương tác chuột/chạm |

**Ví dụ tại viewport 1440 px:** sidebar 288 px → main còn 1152 px; chat 920 px đặt giữa main → lề hai bên khoảng (1152−920)/2 = 116 px. Ở Work, phần main 1152 px có thể chia document 720 px và panel 432 px (tỷ lệ 62,5/37,5). Đây chỉ là phương án hình học, phải điều chỉnh theo nội dung thực tế.

### 6.3. Tablet 768–1199 px

- Sidebar trở thành drawer hoặc rail; không giữ cột 300 px cố định nếu làm canvas quá hẹp.
- Work có thể đổi sang tab `Tài liệu / Trợ lý` hoặc panel xếp dọc khi điều khoản quá dài.
- Composer ưu tiên đủ không gian để nhập text; các công cụ phụ đưa vào menu.

### 6.4. Mobile 320–767 px

| Thành phần | Hành vi [P] |
|---|---|
| Sidebar | Ẩn mặc định; mở bằng hamburger; overlay có close button và focus trap |
| Header | Một hàng gọn: menu, mode hiện tại, hành động theo ngữ cảnh |
| Chat | Chiếm chiều ngang còn lại, padding 12–16 px |
| Composer | Bám theo bố cục khi bàn phím ảo mở; không che nút gửi |
| Prompt carousel | Vuốt ngang; hỗ trợ swipe; không cần hover |
| Work | Document/AI assistant luân phiên hoặc dùng sheet có thể mở/đóng |
| Footer | Không đặt nút pháp lý quan trọng sau thanh điều hướng trình duyệt |
| Audio | Hiển thị mic status rõ, kích thước chạm đủ lớn, có nút dừng dễ thấy |

**Điều kiện nghiệm thu:** kiểm tra tại tối thiểu 320, 375, 390, 768, 1024, 1440 và 1920 CSS px; trên cả Safari iOS và Chrome Android với các chức năng mic/upload nếu triển khai hỗ trợ.

### 6.5. Typography

**Scale tham khảo [P]:** Title onboarding 30–34 px desktop / 26–30 px mobile; heading workspace 24–28 px; body 16 px; label 14–15 px; helper text 13–14 px; metadata 12–13 px **chỉ khi không chứa thông tin pháp lý quan trọng**.

Cỡ chữ tối thiểu không phải là một con số bất biến cho mọi thiết bị, nhưng nguyên tắc là **nội dung pháp lý, điều kiện, lời cảnh báo và nguồn trích dẫn không được đẩy xuống loại chữ quá nhỏ đến mức khó đọc**. Line-height body nên khoảng 1,45–1,65; chiều dài dòng hội thoại tránh quá dài.

### 6.6. Thành phần chuẩn dùng lại

`AppShell`, `Sidebar`, `Header`, `RoleBadge`, `ModeSwitcher`, `ChatComposer`, `VoiceCaptureControl`, `UploadDropzone`, `PromptCarousel`, `CitationCard`, `LegalValidityBadge`, `CaseExplorer`, `FileList`, `TaskPanel`, `DocumentEditor`, `RedlineSuggestion`, `ProgressStatus`, `ConsentDialog`, `EmptyState`, `ErrorBanner`, `Toast`, `Skeleton`, `ConfirmDialog`, `MobileDrawer`.

Các trang phải sử dụng cùng token màu sắc, spacing, typography, radius, icon, nút primary/secondary/destructive, error, loading và empty state. Việc dùng dark mode/light mode cần đồng bộ **tất cả** các trang, tránh trường hợp LawVN chat tối nhưng trang theo dõi luật trông như một website khác.

---

## 7. SIDEBAR — MÔ HÌNH QUẢN LÝ NGỮ CẢNH

### 7.1. Cấu trúc khuyến nghị [P]

```text
[Logo LawVN] [Thu gọn]
[Tìm kiếm]  Ctrl/Cmd+K
[+ Cuộc trò chuyện mới]

CHẾ ĐỘ
  Chat
  Tra cứu pháp luật
  Văn bản / Work

CÔNG VIỆC CỦA TÔI
  Tệp của tôi
  Hồ sơ / Vụ việc  [+]
  Hội thoại gần đây [+]

CÔNG CỤ NHANH (tùy nhiệm vụ/quyền)
  Tính quyền lợi
  Kiểm tra hợp đồng
  Soạn văn bản
  Theo dõi luật mới

CHUYÊN GIA (chỉ role thích hợp)
  Hàng chờ duyệt
  Ca chuyển luật sư

QUẢN TRỊ (chỉ role thích hợp)
  Kho tri thức
  Duyệt và nạp văn bản
  Thu thập nguồn

[Ảnh/biểu tượng tài khoản] [Vai trò] [Đăng xuất]
```

### 7.2. Khác biệt giữa Case và Chat

Một `Case` là hồ sơ vụ việc; nó có thể chứa nhiều chat, nhiều file, nhiều phiên bản tài liệu, kết quả tính toán và nhật ký xử lý. Một `Chat` là một dòng hội thoại cụ thể, có thể liên kết tới Case hoặc đứng độc lập. `Workspace files` là kho file theo phạm vi người dùng/tổ chức, không tự động cho mọi cuộc chat quyền truy cập mọi file.

### 7.3. Hành vi Sidebar

- Có trạng thái `expanded`, `collapsed`, `mobile_overlay`.
- Khi thu gọn trên desktop, biểu tượng có tooltip/aria-label.
- Danh sách chat dài có search/filter hoặc virtualization; không đẩy nút đăng xuất ra khỏi vùng truy cập.
- Điều hướng không xóa draft, transcript chưa gửi hoặc thay đổi văn bản chưa lưu mà không báo.
- Chuyển case phải chỉ rõ context đã đổi; không vô tình lấy file Case A đưa vào câu hỏi Case B.
- Các mục không có permission phải **không xuất hiện** trong menu thông thường, nhưng backend vẫn luôn kiểm soát quyền khi truy cập trực tiếp URL/API.

---

## 8. CHAT / TRA CỨU / VĂN BẢN — HỢP ĐỒNG TƯƠNG TÁC

### 8.1. Ba mode không phải ba theme

| Thành phần | Chat | Tra cứu | Văn bản / Work |
|---|---|---|---|
| Input chính | Văn bản, audio, file | Câu hỏi pháp lý, mốc thời gian, nguồn/đối tượng | File, template, đoạn văn cần sửa |
| UI chính | Message thread | Kết quả nghiên cứu + bộ lọc + citation | Document canvas + AI tools |
| Output | Câu trả lời/hỏi tiếp | Điều luật, hiệu lực, nguồn, lập luận | Bản draft, revision, bảng phát hiện lỗi |
| Kiểm chứng | Citation ở câu trả lời | Citation/hiệu lực/timeline ở mức kết quả | Citation gắn theo đoạn, lịch sử sửa |
| Trạng thái lưu | Conversation | Research session/report | Document version/draft |

### 8.2. Mode Switcher

**Đầu vào:** người dùng chọn một mode từ header hoặc thanh gần composer.  
**Đầu ra:** chuyển layout và toolset, đồng thời giữ/khôi phục context cho phép.  
**Trạng thái:** switching; unsaved_changes; mode_ready; permission_denied.  
**Quy tắc:** không âm thầm submit câu hỏi đang gõ khi chuyển mode. Nếu đang ghi âm, xử lý audio state trước khi đổi.

### 8.3. Câu trả lời pháp lý: cấu trúc tối thiểu

Một answer tốt không chỉ là văn bản trả lời. Đề xuất kiểu đối tượng kết quả:

```json
{
  "answer_id": "...",
  "question_id": "...",
  "as_of_date": "YYYY-MM-DD",
  "jurisdiction": "VN",
  "text": "...",
  "citations": [
    {
      "document_id": "...",
      "document_title": "...",
      "article": "...",
      "clause": "...",
      "point": "...",
      "effective_from": "YYYY-MM-DD",
      "effective_to": null,
      "status_at_as_of_date": "effective | expired | unclear",
      "source_url": "...",
      "source_excerpt": "..."
    }
  ],
  "verification_status": "verified | needs_review | unable_to_verify",
  "expert_review_available": true
}
```

*Đây là schema khái niệm [P], không phải contract API hiện tại.*

**Quy tắc nghiệp vụ:** Không coi một citation được AI tự tạo là đã kiểm chứng. Phải resolve được tới dữ liệu văn bản, điều/khoản/điểm và tình trạng hiệu lực tương ứng với `as_of_date`.

### 8.4. Bộ câu hỏi gợi ý dạng carousel

**Yêu cầu [R]:** các chip nằm thành một hoặc hai hàng ngang, trượt liên tục, có vùng nội dung bị cắt ở hai mép, hover dừng, rời hover tiếp tục, click chọn câu.

**Các trạng thái cần có:**

- `idle`: dữ liệu prompt đã sẵn sàng.
- `auto_scrolling`: dịch chuyển được quản lý, có thể lặp tuần hoàn mà không nhảy hình.
- `paused_by_hover`: dừng tức thì; không reset vị trí.
- `paused_by_focus`: dừng khi focus bằng bàn phím.
- `dragging` / `swiping`: người dùng tự di chuyển.
- `reduced_motion`: không tự cuộn khi thiết bị ưu tiên giảm chuyển động.
- `empty`: không có gợi ý, không hiển thị khung rỗng.

**Sự kiện:** `pointerenter`, `pointerleave`, `focusin`, `focusout`, `touchstart/move/end`, click chip.

**Điểm phải chốt [U]:** click chip sẽ **chèn vào composer** hay **gửi ngay**? BA đề xuất mặc định *chèn vào composer* để người dùng kiểm tra và chỉnh sửa trước khi gửi, phù hợp ngữ cảnh pháp lý.

### 8.5. Overflow menu `...`

Menu chỉ chứa các công cụ thực sự có ý nghĩa riêng. Ví dụ:

- **Tra cứu nguồn:** chuyển tìm kiếm sang bộ kiểm tra pháp luật.
- **Giải thích dễ hiểu:** trình bày lại kết quả bằng ngôn ngữ dễ hiểu, vẫn giữ citation.
- **Phân tích chuyên sâu:** workflow nhiều bước có nguồn và nhật ký lập luận nghiệp vụ ở mức có thể công bố, không hứa công khai suy luận nội bộ mô hình.
- **Tính quyền lợi:** mở calculator có các trường bắt buộc và công thức.
- **Kiểm tra hợp đồng:** yêu cầu file/văn bản và tạo task review.
- **Soạn văn bản:** mở document workflow và template catalog.

Mỗi menu item cần: `tool_id`, label, icon, role/permission, input contract, output contract, loading state, empty/error state và điều kiện hiển thị.

---

## 9. GHI ÂM REAL-TIME — ĐẶC TẢ NGHIỆP VỤ VÀ TRẠNG THÁI

### 9.1. Phân biệt ba tính năng bị nhầm lẫn

| Mã | Tính năng | Kỳ vọng người dùng | Không được đánh đồng với |
|---|---|---|---|
| AUD-01 | **Live dictation** | Bấm mic, nói đến đâu chữ xuất hiện cập nhật đến đó | Upload ghi âm rồi chờ transcript hoàn chỉnh |
| AUD-02 | **Audio file transcription** | Kéo thả/chọn file có sẵn → nhận transcript | Ghi âm mic trực tiếp |
| AUD-03 | Voice conversation | AI nghe/nói hai chiều trực tiếp | Không bắt buộc cho phạm vi yêu cầu này |

### 9.2. User story AUD-01

> Với tư cách người dùng LawVN, tôi muốn nhấn biểu tượng micro rồi nói bằng tiếng Việt và nhìn thấy nội dung đang được nhận dạng trong ô nhập mà không phải chờ kết thúc cả đoạn; khi dừng, tôi có thể sửa bản chép lời trước khi quyết định gửi.

### 9.3. Sequence hành vi mic [P]

1. Người dùng chạm/click mic.
2. Kiểm tra `secure_context`, quyền micro và khả năng ASR trên trình duyệt/thiết bị.
3. Nếu chưa được cấp quyền, trình duyệt hiển thị yêu cầu. UI LawVN chờ, không giả trạng thái đang ghi.
4. Khi quyền được cấp và engine sẵn sàng, hiển thị `Đang nghe...`, hiệu ứng ghi âm và `Stop`.
5. Audio được nhận ở dạng stream/chunk phù hợp engine.
6. Engine trả các **interim hypotheses**; UI thay thế vùng interim hiện thời, không cộng dồn mù quáng.
7. Khi engine xác nhận một segment, đoạn đó chuyển sang **finalized transcript**.
8. Người dùng có thể dừng; hệ thống chốt phần còn lại trong giới hạn hỗ trợ engine.
9. Người dùng rà soát, sửa lỗi thuật ngữ, chọn xóa hoặc gửi.
10. Khi gửi, hệ thống phân loại/che thông tin theo policy trước khi định tuyến đến AI hoặc lưu trữ.

### 9.4. State machine

```mermaid
stateDiagram-v2
 [*] --> Idle
 Idle --> PermissionPending: Click mic
 PermissionPending --> Listening: Permission granted + engine ready
 PermissionPending --> PermissionDenied: Denied
 PermissionPending --> Error: Device/engine unavailable
 Listening --> ReceivingInterim: Speech detected
 ReceivingInterim --> ReceivingInterim: Interim update
 ReceivingInterim --> Listening: Final segment committed
 Listening --> Stopping: Click Stop
 ReceivingInterim --> Stopping: Click Stop
 Stopping --> DraftReady: Transcript finalized
 DraftReady --> Submitted: User clicks Send
 DraftReady --> Idle: Discard
 PermissionDenied --> Idle: Close/help
 Error --> Idle: Retry/close
 Submitted --> [*]
```

### 9.5. Những bất biến kỹ thuật quan trọng

- `finalTranscript` chỉ chứa segment đã chốt; `interimTranscript` có thể bị thay thế nhiều lần.
- Text hiển thị được tính từ `existingManualText + finalTranscript + interimTranscript`, với quy tắc gắn vị trí rõ ràng; không nối toàn bộ interim vào input mỗi event.
- `Stop` phải đóng/giải phóng audio tracks và hủy listener không còn dùng.
- Một thời điểm chỉ có một phiên ghi mic cho cùng một composer, trừ khi có đặc tả khác.
- Các callback đến muộn từ session cũ không được cập nhật UI session mới; cần session identifier/generation guard.
- Lỗi mạng không được xóa phần transcript đã final nếu dữ liệu còn trong client.
- Khi người dùng chuyển mode/route hoặc đóng trang, phải có chính sách cụ thể về dừng mic và lưu draft.
- Không tự động gửi transcript khi người dùng vừa dừng ghi.

### 9.6. Trường hợp biên

| ID | Điều kiện | Hành vi kỳ vọng |
|---|---|---|
| A-E01 | User từ chối quyền micro | Báo rõ quyền bị từ chối; không quay vô hạn; cho nhập tay |
| A-E02 | Không có micro | Báo không có thiết bị; hướng dẫn kiểm tra |
| A-E03 | Người dùng im lặng | Có trạng thái chờ; không tự gửi nội dung rỗng |
| A-E04 | Mạng mất khi đang ghi cloud ASR | Báo mất kết nối; giữ final segments; có retry theo policy |
| A-E05 | User nhấn Stop liên tiếp | Idempotent; không crash hoặc tạo transcript lặp |
| A-E06 | User sửa từ trong lúc đang ghi | Không ghi đè text được người dùng sửa |
| A-E07 | Đổi tab/app trên mobile | Hành vi dừng/khôi phục có thông báo rõ |
| A-E08 | Câu có số điều, tên luật, tên người | Không khẳng định accuracy 100%; cho sửa và có đánh dấu phần không chắc nếu engine hỗ trợ |
| A-E09 | Trình duyệt không hỗ trợ ASR cần thiết | Chuyển sang upload ghi âm hoặc thông báo chức năng chưa khả dụng |
| A-E10 | Người dùng bật mic nhưng không đồng ý chính sách cần thiết | Không bắt đầu xử lý không được phép |

### 9.7. Độ trễ và chất lượng

**SLO đề xuất để phê duyệt, không phải kết quả thực tế:**

- Đo `time_to_first_interim` từ lúc audio bắt đầu được nhận đến lúc text đầu tiên xuất hiện (p50/p95 theo trình duyệt/thiết bị).
- Đo `finalization_delay` sau khi người dùng bấm Stop.
- Đo WER/CER trên bộ âm thanh tiếng Việt thông thường và thuật ngữ pháp lý; không dùng một demo nói trơn tru làm minh chứng chất lượng toàn hệ thống.
- Theo dõi số phiên `permission_denied`, `ASR_unavailable`, `network_failure`, `zero_transcript`, `duplicated_segment`.
- Ngưỡng p95, tỷ lệ lỗi chấp nhận và tập mẫu đánh giá phải chốt sau baseline; **không gán số “đạt” khi chưa đo**.

### 9.8. Quyền riêng tư khi nhận dạng giọng nói

Web Speech API có thể phụ thuộc engine nhận dạng từ xa tùy trình duyệt. Nếu chính sách LawVN yêu cầu dữ liệu mức A/B không được gửi đến mô hình/dịch vụ ngoài, không thể chỉ dựa trên lời hứa “xử lý trong máy” khi chưa kiểm chứng đường đi của audio.

**Cần xác định:** engine/client/server; nơi audio đi qua; có lưu bản gốc hay không; log có chứa âm thanh/transcript hay không; cách kiểm soát dữ liệu A/B trước khi gọi bên thứ ba; chính sách retention và xóa.

---

## 10. UPLOAD / DRAG-AND-DROP ÂM THANH

### 10.1. User story AUD-02

> Tôi đã có một file ghi âm buổi trao đổi. Tôi muốn kéo file vào LawVN hoặc bấm nút đính kèm, biết hệ thống đã nhận file, biết đang nhận dạng lời nói đến đâu, xem và sửa transcript, xác nhận thông tin nhạy cảm, rồi dùng nội dung này để hỏi luật hoặc tạo hồ sơ.

### 10.2. Luồng nghiệp vụ

```mermaid
flowchart TD
 A[Select / Drag-drop audio] --> B{File valid?}
 B -- No --> X[Hiển thị lỗi có thể sửa]
 B -- Yes --> C[Check consent / route privacy]
 C --> D[Upload / Local processing]
 D --> E[Decode / Normalize audio]
 E --> F[ASR job]
 F --> G[Transcript preview]
 G --> H[User edit / Redaction review]
 H --> I{User confirm?}
 I -- No --> J[Discard or save permitted draft]
 I -- Yes --> K[Attach to Chat / Case / Work]
```

### 10.3. UI state contract

| State | Thông tin cần hiển thị | Hành động người dùng |
|---|---|---|
| `drag_over` | Overlay nhận file, mô tả định dạng được hỗ trợ | Thả file / thoát vùng |
| `validating` | Tên, dung lượng, loại file, trạng thái xác minh | Hủy |
| `invalid` | Lý do không hợp lệ, giới hạn cụ thể | Chọn file khác |
| `uploading` | Phần trăm **byte uploaded nếu đo được**, tốc độ/trạng thái | Hủy |
| `processing` | “Đang xử lý âm thanh”, không giả % nếu không có progress event | Chờ/hủy theo khả năng backend |
| `transcribing` | Có thể hiện đoạn transcript đang hình thành nếu engine hỗ trợ | Theo dõi/hủy |
| `review` | Transcript có thể chỉnh sửa; đánh dấu redaction | Xác nhận / bỏ |
| `completed` | File/transcript gắn đúng context | Mở tài liệu / đưa vào chat |
| `failed` | Giai đoạn lỗi, mã tương quan, retry an toàn | Retry / thay file |

### 10.4. Các ràng buộc cần chốt trước khi code

- Định dạng audio được hỗ trợ: `mp3`, `wav`, `m4a`, `ogg`, `webm`...? Đây là **ứng viên**, không phải danh sách đã kiểm thử.
- Giới hạn dung lượng, độ dài, số kênh, sample rate: **TBD**, phải dựa trên ASR engine, chi phí và timeout backend.
- Hỗ trợ video và cách trích xuất audio: BA hiện trạng nói có file video, nhưng yêu cầu tối thiểu của vòng này tập trung file âm thanh.
- Dùng presigned upload hay API proxy; phương pháp kiểm tra file signature, malware, extension/mime.
- Retry có resume từ offset hay upload lại từ đầu; tránh tạo job trùng khi client retry.
- Chính sách lưu file gốc, transcript và thời gian xóa; phân loại A/B/C và quyền xem.
- Xác định có cần phân biệt người nói (speaker diarization) hay không; **không mặc định có**.

### 10.5. Không dùng API upload chung mà bỏ ngữ nghĩa dữ liệu

Tài liệu BA ghi `/api/uploads` phục vụ tệp; điều đó **không chứng minh** endpoint đã có xử lý ASR hoàn chỉnh. Upload file là lớp nhận dữ liệu. ASR là bước decode/nhận dạng. Redaction/consent là lớp chính sách. Tạo Case/Chat là lớp nghiệp vụ. Mỗi lớp có trạng thái và lỗi riêng.

---

## 11. VĂN BẢN / WORK — EDITOR TƯƠNG TÁC VỚI AI

### 11.1. Bài toán thực tế

Người dùng đưa hợp đồng vào LawVN không nhất thiết muốn ngồi hỏi đáp. Họ có thể muốn:

1. Hệ thống đọc và đánh dấu các điều khoản có vấn đề.
2. Chọn một điều khoản để xem vì sao có rủi ro và căn cứ luật.
3. Tự gõ thêm một câu ngay trong tài liệu.
4. Yêu cầu AI đề xuất sửa một đoạn cụ thể.
5. So sánh bản cũ và bản mới; chấp nhận/từ chối sửa.
6. Lưu bản nháp, mở lại và xuất file.

Đây là **document-centered workflow**. Nếu chỉ gửi văn bản qua chat rồi trả một khối markdown, tính năng chưa đạt yêu cầu.

### 11.2. Làm rõ “real-time”

Có hai nghĩa khác nhau:

- **Immediate local editing [R]:** người dùng gõ, nội dung document canvas thay đổi ngay; AI đề xuất có thể hiển thị ngay ở bên cạnh. Đây là trọng tâm yêu cầu hiện tại.
- **Multi-user collaborative editing [U]:** nhiều người cùng sửa một tài liệu, có con trỏ theo user, conflict resolution/CRDT/OT. **Chưa được yêu cầu đủ rõ**; không tự đưa vào scope.

### 11.3. Bố cục Work [P]

```text
┌─────────────────────────────── Main Work Area ─────────────────────────────────┐
│ [Tên hồ sơ] [Tên tài liệu] [Draft v3] [Đã lưu] [Xuất]                         │
├──────────────────────────────────────┬──────────────────────────────────────────┤
│ DOCUMENT CANVAS (~60–70%)            │ AI ASSISTANT (~30–40%)                  │
│                                      │                                          │
│ Điều 1. ...                          │ Phát hiện 3 vấn đề                      │
│ Điều 2. ... [highlight risk]          │ - Điều 2: cần kiểm tra ...             │
│ Điều 3. ...                          │ - Điều 5: thiếu dữ liệu ...            │
│                                      │                                          │
│ [Người dùng sửa trực tiếp]            │ [Yêu cầu sửa điều đang chọn]           │
│                                      │ [Đề xuất thay đổi]                      │
│                                      │ [Chấp nhận] [Từ chối]                   │
├──────────────────────────────────────┴──────────────────────────────────────────┤
│ [Bản gốc] [Thay đổi] [Lịch sử phiên bản] [Nguồn luật]                          │
└─────────────────────────────────────────────────────────────────────────────────┘
```

### 11.4. Ba lớp nội dung không được ghi đè lên nhau

| Lớp | Có thể sửa? | Tác dụng |
|---|---|---|
| `SourceFile` / Original | Không, lưu bất biến theo hash/phiên bản | Chứng cứ nguồn |
| `DocumentDraft` | Có, qua editor | Bản làm việc |
| `AiSuggestion` | Có thể chấp nhận/từ chối, không tự ghi đè | Đề xuất sửa có lý do và nguồn |

Nếu tài liệu được sinh từ template khóa: `TemplateVersion` là đối tượng bất biến; `DocumentDraft` sinh ra từ một phiên bản mẫu. Người dùng sửa draft **không sửa** template master.

### 11.5. Các loại thao tác chỉnh sửa

| ID | Tác vụ | Hành vi kỳ vọng |
|---|---|---|
| DOC-01 | Edit trực tiếp | Gõ, xóa, dán và định dạng trong draft |
| DOC-02 | Chọn đoạn | AI panel nhận đúng selection và context |
| DOC-03 | AI rewrite | Sinh suggestion có before/after, không âm thầm áp dụng |
| DOC-04 | Accept suggestion | Áp dụng đúng range/version; tạo undo entry |
| DOC-05 | Reject suggestion | Bản nháp giữ nguyên; suggestion chuyển trạng thái rejected |
| DOC-06 | Undo/Redo | Khôi phục thao tác tương ứng, không phá citation link |
| DOC-07 | Auto-save | Hiển thị Saving/Saved/Failed; có cơ chế tránh ghi đè phiên bản mới |
| DOC-08 | Version history | Xem lại bản cũ, tác giả/chủ thể sửa, timestamp |
| DOC-09 | Citation link | Mở căn cứ pháp luật gắn với nhận xét/suggestion |
| DOC-10 | Export | Xuất phiên bản được chọn; giữ được định dạng cần thiết |
| DOC-11 | Conflict | Nếu client cũ ghi lên server version mới, cảnh báo và xử lý conflict |
| DOC-12 | Invalid source | OCR yếu hoặc file không trích xuất được → báo rõ, không bịa nội dung |

### 11.6. Ví dụ acceptance cho AI rewrite

**Given:** tài liệu có đoạn `Điều 4. ...`, draft version `v4`, người dùng chọn đúng đoạn.  
**When:** chọn “Đề xuất diễn đạt lại theo quy định áp dụng”.  
**Then:** hệ thống trả về đề xuất gồm `target_range`, `base_version=v4`, `before`, `after`, `rationale`, `citations`; document canvas chỉ hiển thị preview/redline.  
**And:** chỉ khi click `Chấp nhận` mới ghi vào draft; thao tác có thể undo.  
**And:** nếu draft đã đổi sang `v5` và target không còn tương ứng, không được tự áp dụng patch cũ; hiển thị conflict.

### 11.7. Tính pháp lý của editor

- AI không tự khẳng định một điều khoản “bất hợp pháp” nếu thiếu căn cứ hoặc bối cảnh; nên sử dụng trạng thái “cần kiểm tra”, “rủi ro”, “có căn cứ”, tùy logic xác minh.
- Các chỉnh sửa gắn với văn bản luật phải ghi `as_of_date` và version nguồn.
- Khi tài liệu chứa dữ liệu nhạy cảm, không gửi toàn bộ file tới model ngoài nếu policy không cho phép.
- Chỉ hiển thị “Đã lưu” khi có xác nhận từ cơ chế lưu; không dựa trên việc bấm nút.

---

## 12. PERSONA, AUTHENTICATION, AUTHORIZATION, SESSION

### 12.1. Năm đối tượng cần tách

| Khái niệm | Ví dụ | Nguồn tin cậy |
|---|---|---|
| `demo_persona` | `lawyer_demo` | Lựa chọn user, **không tin cậy để cấp quyền** |
| `account_id` | user đã đăng nhập | Auth backend |
| `authenticated_role` | `lawyer`, `admin` | Auth/role service backend |
| `permissions` | `review:approve`, `document:upload` | Policy server-side |
| `data_scope` | case A, workspace X, document Y | Resource ownership + access control |

### 12.2. Bảy role kỹ thuật theo tài liệu BA [D]

| Role | Quyền mô tả trong BA (rút gọn) | Ghi chú UI/UX |
|---|---|---|
| `anonymous` | Chat, tính; 10 câu/ngày; không lưu lịch sử | Trải nghiệm thử không tài khoản |
| `guest` | Chat, tính; 20 câu/ngày; có lịch sử | Đã có demo account/phiên trong BA |
| `guest_vip` | Chat, tính, chuyển chuyên gia; không giới hạn theo BA | Không đồng nghĩa quyền admin |
| `user` | Chat, tính, chuyển chuyên gia; 50 câu/ngày | Có dữ liệu cá nhân riêng |
| `lawyer` | Các chức năng trước + duyệt | Cần auth cho queue/case thật |
| `admin` | Các chức năng trước + tải lên, graph | Quyền duyệt nguồn tri thức |
| `dev` | Toàn bộ trên + công cụ dev | Tuyệt đối không cấp qua persona công khai |

*Số lượt theo BA là hiện trạng được mô tả; không mặc nhiên là chính sách thương mại tương lai.*

### 12.3. Quy tắc đổi vai

**Yêu cầu [R]:** người dùng có thể thoát ở góc dưới sidebar rồi chọn vai trò khác; không được tự ý chuyển quyền bằng cách đổi UI hoặc sửa URL.

**Luồng hợp lệ [P]:**

1. Người dùng chọn `Thoát phiên` hoặc `Đổi trải nghiệm demo`.
2. Nếu có draft/mic/upload chưa hoàn tất, xác nhận cách xử lý trước khi thoát.
3. Với session đã xác thực, client gọi logout để vô hiệu hóa phiên theo chính sách backend; xóa state nhạy cảm client.
4. Chuyển về Welcome/Select persona; chọn persona mới chỉ thay đổi demo context.
5. Nếu cần quyền lawyer/admin thật, yêu cầu đăng nhập với tài khoản có quyền tương ứng.

**Không chấp nhận:** gửi `role=admin` từ frontend rồi backend tin tưởng; chỉ giấu nút admin trong CSS; hoặc chỉ đổi URL mà không có guard backend.

### 12.4. Token và session security

Yêu cầu cần kiểm tra ở code thực:

- Session identifier đủ ngẫu nhiên; transport qua HTTPS.
- Cookie/token có lifetime và cơ chế thu hồi; nếu dùng cookie, cân nhắc `HttpOnly`, `Secure`, `SameSite` theo kiến trúc; không mặc định token ở localStorage là an toàn.
- Backend kiểm tra **permission + resource ownership** cho từng request, kể cả direct API request.
- Authorization policy được kiểm thử với trường hợp `anonymous`, `guest`, `lawyer_demo`, `lawyer` thật, `admin_demo`, `admin` thật.
- Server-side quotas; không thể tăng quota chỉ bằng sửa localStorage.
- Có CSRF protection thích hợp nếu xác thực bằng cookie và có request thay đổi trạng thái.
- Logs có correlation ID nhưng không làm lộ token hoặc dữ liệu nhạy cảm.

### 12.5. Demo sandbox

Đối với persona `admin_demo` hoặc `developer_demo`, phương án an toàn [P] là **dữ liệu mẫu/sandbox**, phân quyền read-only hoặc thao tác giả lập với kết quả tách biệt production. Nếu demo sử dụng account có quyền admin thật và mật khẩu công khai, cần coi đó là rủi ro bắt buộc xử lý trước khi mở thí điểm.

---

## 13. DỮ LIỆU, ĐỒNG Ý, QUYỀN RIÊNG TƯ VÀ TRUY VẾT

### 13.1. Dòng đời dữ liệu

```text
User input / Audio / File
  → Browser validation + explicit user action
  → Server-side policy check (identity, permission, data class)
  → Upload/ASR/OCR/Document parsing (approved route)
  → Sensitive-data processing / masking / user review
  → Legal retrieval with temporal validity
  → AI task dispatch within permitted processing boundary
  → Result + citations + provenance + version
  → Save to Chat/Case/Document only under applicable consent/policy
```

### 13.2. Data classification

Tệp BA mô tả dữ liệu mức **A/B/C** và ràng buộc dữ liệu A/B không gửi đến model AI ngoài. Tuy nhiên **định nghĩa phân loại chi tiết và toàn bộ seven-field PII taxonomy chưa có trong nguồn được cung cấp**; vì vậy cần kiểm tra policy thực tế. Không tự gán một loại PII vào A/B/C bằng suy đoán.

### 13.3. Consent matrix [P]

| Purpose | Thời điểm xin phép/giải thích | Ghi nhận |
|---|---|---|
| Cá nhân hóa onboarding | Trước khi hỏi dữ liệu tùy chọn | `purpose`, `granted/declined`, `notice_version`, timestamp |
| Sử dụng mic | Trước khi bắt đầu capture; quyền hệ điều hành/trình duyệt | Quyền thiết bị và product notice cần phân biệt |
| Upload & lưu file/audio | Trước thao tác có xử lý/lưu theo policy | Mục đích, retention, nơi xử lý |
| Chuyển nội dung ra AI bên ngoài | Trước routing khi policy yêu cầu | Thông tin minh bạch và cơ sở xử lý phù hợp |
| Chia sẻ hồ sơ với luật sư | Trước escalation/chuyển quyền truy cập | Case scope, người nhận, quyền xem |

### 13.4. Retention và quyền xóa

Cần xác định riêng cho: bản ghi âm gốc, transcript, file đã OCR, chat, case, draft, lịch sử phiên bản, log, vector embedding. Một nút “Xóa cuộc trò chuyện” không đương nhiên xóa các bản sao khác nếu không có retention/delete workflow.

### 13.5. Audit trail tối thiểu

Khi có câu trả lời hoặc đề xuất sửa văn bản pháp lý, hệ thống cần có khả năng truy lại: user/session, input reference, mode/task, thời điểm pháp luật áp dụng, nguồn/citation, phiên bản dữ liệu, mô hình/route, output reference, trạng thái review và phiên bản draft. Nội dung audit phải tuân thủ chính sách bảo mật, không lưu thừa dữ liệu nhạy cảm.

### 13.6. Ghi chú pháp lý

Tệp BA hiện trạng viện dẫn các văn bản pháp luật về bảo vệ dữ liệu cá nhân và thời điểm hiệu lực. Tài liệu này **không tự xác nhận tính đúng/sai, tính hiện hành hoặc diễn giải các văn bản đó**; trước khi sử dụng làm căn cứ tuân thủ cần kiểm tra trực tiếp bản gốc, phạm vi áp dụng và ý kiến chuyên gia pháp lý.

---

## 14. ÁNH XẠ CHỨC NĂNG LAWVN HIỆN TẠI SANG WORKSPACE TO-BE

| Mã BA | Hiện trạng mô tả | Điểm đến UX đề xuất | Ghi chú migration |
|---|---|---|---|
| F01 | Hỏi đáp trích dẫn `/api/chat` | Chat + CitationCard | Giữ data/citation contract nếu đúng |
| F02 | Multi-agent chat | More tools / Deep analysis | Tránh expose thuật ngữ “agents” cho khách nếu không cần |
| F03 | Phỏng vấn `/pv` | Chat mode: làm rõ tình tiết | Giữ route cũ làm deep link nếu cần |
| F04 | Mic browser | Composer VoiceCapture | Cần audit lại live partial STT |
| F05 | Upload audio/video | Composer/Files → ASR job | Cần xác nhận pipeline và consent |
| F06 | Chuyển chuyên gia | Chat/Case action | Quyền và context case đi cùng |
| F07 | `/tinh` | Tool tính bên trong Chat/Work | Biểu mẫu riêng, chia sẻ kết quả vào chat |
| F08 | `/ra-soat-hop-dong` | Work: Contract Review | Redline/citation theo đoạn |
| F09 | `/soan-thao` | Work: Create Document | Form + preview + editor |
| F10 | Quản mẫu khóa | Admin Template Studio | Tách master template/draft |
| F11 | `/bieu-mau` | Work template library | Có version và owner |
| F12 | `/tin-moi` | Expert/Intel | Có lọc lĩnh vực/trạng thái |
| F13 | `/theo-doi` | My subscriptions | Thống nhất App Shell |
| F14 | `/review` | Expert Review Queue | Xác thực luật sư |
| F15 | `/bai-toan` | Expert Case workflow | Audio/transcript nguồn, redaction |
| F16 | `/dashboard` | Expert Dashboard | Không nhầm dashboard với chat |
| F17 | `/upload` | Admin Knowledge Intake | Không trùng upload file cá nhân |
| F18 | `/graph` | Admin/Dev Knowledge Explorer | Tách graph nghiệp vụ khỏi quảng bá UI |
| F19 | `/thu-thap` | Admin Source Collection | Permission `collect` |
| F20 | `/hieu-he-thong` | Help / About / Demo Tour | Không chiếm lối vào chính của guest |
| F21 | Tour | Onboarding/contextual help | Không bật tự động mọi lần |
| F22 | `/login` | Account/Session | Tách demo persona và auth thật |
| F23 | `/demo` | Public demo entry | Fallback phải ghi rõ là kết quả mẫu |
| F24 | MCP | Internal integration | Không nhất thiết hiện UI public |

**Lưu ý:** Bảng trên là *mapping về trải nghiệm*, không phải chỉ thị xóa route/API hiện có. Migration phải dùng feature flags/compatibility để không phá chức năng đang chạy.

---

## 15. CHI TIẾT WORKFLOW CỦA CÁC NHÓM NGƯỜI DÙNG

### 15.1. Khách vãng lai — hỏi nhanh từ trang đầu

**Trigger:** truy cập website chưa đăng nhập.  
**Goal:** hỏi một vấn đề và đọc được câu trả lời có nguồn.  
**Happy path:** Welcome → chọn Khách → bỏ qua cá nhân hóa → Chat → nhập/giọng nói → gửi → đọc answer → mở citation → hỏi tiếp.  
**Failure:** hết lượt; backend cold start; answer chưa có nguồn; mic không hoạt động.  
**Quyền:** chỉ public/anonymous.  
**Dữ liệu:** không tự lưu lịch sử tài khoản.

### 15.2. Người lao động — tính thời hạn báo trước

**Trigger:** hỏi “Công ty cho tôi nghỉ việc thì cần báo trước bao lâu?”  
**Happy path:** Chat tiếp nhận → xác định loại hợp đồng và chủ thể chấm dứt → mở tool Báo trước → hỏi dữ liệu thiếu → tính theo căn cứ và ngày hiệu lực → trả kết quả vào chat + công thức/nguồn.  
**Failure:** loại hợp đồng chưa rõ, ngày chưa đủ, văn bản luật thay đổi, dữ liệu nhập bất hợp lệ.  
**Giá trị:** không bắt người dùng tự tìm đúng route `/tinh`.

### 15.3. HR — rà soát hợp đồng

**Trigger:** tải hợp đồng DOCX/PDF.  
**Happy path:** Work → upload/parse → document preview → chạy 13 quy tắc (nếu rule set đã hoạt động) → highlights → mở nhận xét → chọn AI đề xuất sửa → accept/reject → save/export.  
**Failure:** file có password, OCR kém, format không hỗ trợ, model không chắc, quyền dữ liệu không phù hợp.  
**Kiểm chứng:** nguồn luật áp dụng theo thời điểm văn bản/hồ sơ.

### 15.4. Luật sư — duyệt ca cần chuyên gia

**Trigger:** có escalation.  
**Happy path:** login đúng role → Expert Queue → chọn case → xem question, evidence, AI reasoning summary có thể công bố, citations, transcript nếu được cấp quyền → annotate → approve/reject/request more info → lưu audit.  
**Failure:** hết quyền, case bị người khác nhận, phiên hết hạn, SLA quá hạn.  
**Không để persona demo làm quyền duyệt thật.**

### 15.5. Admin — duyệt văn bản pháp luật

**Trigger:** có văn bản mới từ thu thập hoặc upload.  
**Happy path:** xác thực admin → Knowledge Intake → OCR/metadata → so sánh hiệu lực, đối chiếu nguồn → approve → indexing → provenance.  
**Failure:** văn bản thiếu nguồn, trùng, hiệu lực mâu thuẫn, OCR thấp, index lỗi.  
**Quyền:** quy trình sản xuất thực tế không mở cho người chỉ chọn `admin_demo`.

---

## 16. YÊU CẦU CHỨC NĂNG CHÍNH (FR) — CÓ THỂ CHUYỂN THÀNH TICKET

Quy ước ưu tiên: **P0** chặn an toàn/luồng chính; **P1** cần cho trải nghiệm mục tiêu; **P2** mở rộng và tối ưu. Mức này là *đề xuất BA*, chưa phải cam kết lịch thực hiện.

| ID | Yêu cầu phải có | Priority | Kiểm chứng tối thiểu |
|---|---|---|---|
| FR-001 | Onboarding một bước/màn, tiếng Việt | P1 | Hoàn tất theo chuỗi và Back không mất state |
| FR-002 | Thanh tiến độ onboarding | P1 | Phản ánh số bước, không giả % backend |
| FR-003 | Chọn persona demo | P1 | Lưu persona và điều hướng đúng workspace |
| FR-004 | Tách demo persona khỏi auth role | P0 | Thử persona admin không mở API admin |
| FR-005 | Bỏ qua cá nhân hóa | P0 | Decline không tự thành granted |
| FR-006 | Chọn locale và xác định luật Việt Nam | P1 | UI ngôn ngữ được chọn, pháp luật không đổi jurisdiction ngầm |
| FR-007 | Chọn nhiệm vụ ưu tiên | P1 | Shortcut được sắp xếp phù hợp, không nâng quyền |
| FR-008 | Chuẩn bị workspace có trạng thái thật | P1 | Loading/retry/error đúng với hệ thống |
| FR-009 | App Shell dùng chung | P0 | Trang public và role-authorized nhất quán |
| FR-010 | Sidebar collapse/expand/mobile drawer | P1 | Không mất context, mobile hoạt động |
| FR-011 | Search chats/files/cases theo scope | P2 | Không thấy dữ liệu của account khác |
| FR-012 | Mode Chat / Tra cứu / Work | P1 | Khác biệt workflow/input/output thực |
| FR-013 | Prompt carousel cuộn ngang | P2 | Hover/focus pause, swipe mobile, reduced motion |
| FR-014 | Overflow menu theo quyền | P1 | Tool xuất hiện đúng role/permission |
| FR-015 | Chat trích dẫn có kiểm chứng hiệu lực | P0 | Mở được nguồn và ngày hiệu lực |
| FR-016 | Live STT interim/final | P1 | Nói đến đâu chữ dần xuất hiện, không nhân đôi |
| FR-017 | Kiểm soát permission mic và lỗi | P0 | Denied/unavailable không làm treo UI |
| FR-018 | Drag-drop/chọn file âm thanh | P1 | Upload hợp lệ, lỗi định dạng có lý do |
| FR-019 | ASR file + transcript review | P1 | File được nhận dạng và chỉnh transcript trước gửi |
| FR-020 | Chính sách dữ liệu với audio/file | P0 | Không gửi A/B ra ngoài theo policy |
| FR-021 | Work document preview + edit | P1 | Sửa trực tiếp, lưu/khôi phục được |
| FR-022 | AI suggestion/redline accept/reject | P1 | Không âm thầm thay văn bản |
| FR-023 | Original/template version bất biến | P0 | Edit draft không thay master |
| FR-024 | Document history/undo/export | P1 | Có bản xuất và khôi phục phiên bản |
| FR-025 | Role-aware navigation | P0 | Không lộ lối vào sai vai, API vẫn chặn |
| FR-026 | Logout/invalidate session | P0 | Token cũ không dùng lại được |
| FR-027 | Không mất data khi route/mode switch | P1 | Có autosave/prompt phù hợp |
| FR-028 | Mobile 375/390 px usable | P1 | Chat/mic/upload/work có thể thao tác |
| FR-029 | Cold-start state | P1 | Không nhầm server khởi động với trang hỏng |
| FR-030 | Telemetry phục vụ đo UX và lỗi | P1 | Có event/correlation, không lộ PII |

---

## 17. PHI CHỨC NĂNG (NFR) VÀ TIÊU CHÍ ĐO

| Mã | Nhóm | Nội dung | Cách xác nhận |
|---|---|---|---|
| NFR-01 | Accessibility | Tương tác bàn phím, focus, ARIA, tương phản, target chạm | Automated a11y + manual keyboard/mobile |
| NFR-02 | Responsive | Viewport 320–1920; keyboard mobile; không tràn ngang không chủ ý | Visual regression và device testing |
| NFR-03 | Reliability | Không mất draft hoặc transcript final khi lỗi có thể phục hồi | Failure injection / reload test |
| NFR-04 | Performance | TTFT/chat, first-interim ASR, upload, parse, editor keystroke latency | p50/p95 đo thật |
| NFR-05 | Privacy | Route A/B/C tuân thủ policy; consent, retention, delete | Data-flow test/log inspection |
| NFR-06 | Authorization | Deny-by-default, object-level access control | IDOR/RBAC test matrix |
| NFR-07 | Provenance | Citation chỉ tới đúng phiên bản luật và hiệu lực theo ngày | Golden tests + source lookup |
| NFR-08 | Security | Không lộ token/PII trong URL/log; validate file; chống injection | Security review |
| NFR-09 | Observability | Có session/task/job correlation và phân loại lỗi | Dashboard/event audit |
| NFR-10 | Internationalization | vi/en/ja/zh nếu chốt scope; phân biệt translation với jurisdiction | Linguistic QA |
| NFR-11 | Cost control | Upload/audio/AI có quota/rate limit server-side | Load/cost test |
| NFR-12 | Demo honesty | Câu dự phòng, simulated data, giả lập role đều được gắn nhãn rõ | Manual QA |

**Baseline trước khi đặt KPI:** đo 20–30 phiên thao tác trên desktop/mobile có điều kiện đầu vào được ghi nhận; đo các ca audio đủ đa dạng, không dùng các con số trong BA cũ làm baseline UX. Các chỉ số Recall@5, số câu đúng, tỷ lệ chặn PII do BA nêu cần audit bằng bộ test và logs tương ứng trước khi quảng bá.

---

## 18. KỊCH BẢN NGHIỆM THU GIVEN–WHEN–THEN

### 18.1. Onboarding

**AC-01 — Chọn persona:** Given chưa đăng nhập; When chọn “Quản trị viên” trong onboarding; Then UI có thể mô phỏng workspace quản trị, nhưng mọi API quản trị sản xuất đều trả 401/403 phù hợp nếu không có quyền.

**AC-02 — Skip:** Given người dùng ở bước đồng ý cá nhân hóa; When chọn “Bỏ qua”; Then tiếp tục được trải nghiệm tối thiểu và không tạo bản ghi consent đồng ý.

**AC-03 — Back:** Given đã chọn ngôn ngữ và nhu cầu; When quay lại rồi chuyển tới; Then các lựa chọn đã có vẫn còn trong cùng onboarding session.

**AC-04 — Cold start:** Given backend đang ngủ; When vào workspace và gọi chat; Then hiển thị trạng thái đang khởi động kèm retry; không hiển thị percent không có cơ sở đo.

### 18.2. Chat / Carousel / Menu

**AC-05 — Hover carousel:** Given prompt carousel đang tự chạy; When pointer enters; Then chuyển động dừng tại vị trí hiện tại; When pointer leaves; Then tiếp tục mà không nhảy về đầu.

**AC-06 — Mobile carousel:** Given màn 390 px; When vuốt ngang chip; Then vị trí cuộn thay đổi theo thao tác, không kéo cả viewport.

**AC-07 — Overflow menu:** Given user không có quyền tool admin; When mở `...`; Then không hiển thị tool admin; direct API request vẫn bị từ chối.

**AC-08 — Citation:** Given answer có citation; When mở citation; Then thấy tên văn bản, Điều/Khoản/Điểm nếu có, ngày áp dụng, phiên bản nguồn và trạng thái hiệu lực theo ngày câu hỏi.

### 18.3. Audio

**AC-09 — Partial STT:** Given mic được cho phép và engine chạy; When user nói nhiều cụm liên tục; Then chữ xuất hiện trước khi người dùng nhấn Stop; khi interim thay đổi không phát sinh đoạn trùng.

**AC-10 — Manual edit:** Given có transcript từ mic; When user sửa một từ rồi nói tiếp; Then phần vừa sửa không bị async callback ghi đè.

**AC-11 — Upload file:** Given file audio hợp lệ; When kéo thả; Then file đi qua các trạng thái validating/uploading/processing/review và có transcript có thể chỉnh.

**AC-12 — Unsupported file:** Given file không hỗ trợ; When upload; Then hiển thị định dạng/vấn đề cụ thể và không tạo job ASR vô ích.

**AC-13 — Sensitive route:** Given file/đoạn thoại thuộc nhóm dữ liệu bị hạn chế; When gửi xử lý; Then policy routing không chuyển dữ liệu sang dịch vụ ngoài bị cấm; có audit trace phù hợp.

### 18.4. Work

**AC-14 — Manual edit:** Given draft version v2 đang mở; When gõ vào điều khoản; Then UI hiển thị ngay, autosave báo Saving → Saved sau khi server xác nhận.

**AC-15 — AI redline:** Given đoạn được chọn; When yêu cầu AI chỉnh; Then thấy before/after và giải thích; draft chưa thay cho tới lúc người dùng accept.

**AC-16 — Version conflict:** Given draft đã thay đổi sau khi suggestion được tạo; When accept suggestion cũ; Then phải detect mismatch hoặc rebase có xác nhận, không ghi đè dữ liệu mới.

**AC-17 — Template protection:** Given draft sinh từ mẫu khóa v3; When sửa và lưu draft; Then template master v3 không thay đổi byte/content.

### 18.5. Phiên và Mobile

**AC-18 — Logout:** Given user có phiên đã xác thực; When đăng xuất; Then phiên cũ bị vô hiệu hóa theo chính sách; refresh/direct API không thể đọc dữ liệu riêng bằng phiên cũ.

**AC-19 — Mobile keyboard:** Given màn hình 375 px; When focus composer và bàn phím bật; Then nút gửi và phần text đang nhập vẫn truy cập được.

**AC-20 — Mobile Work:** Given hợp đồng dài; When chuyển giữa document và AI panel; Then selection/draft không mất; mỗi panel có thể thao tác độc lập.

---

## 19. KIỂM THỬ ROLE × DATA × ACTION

Đây là ma trận test an toàn tối thiểu, không thay thế policy backend thực tế.

| Action | Anonymous | Guest/User | Lawyer thật | Admin thật | Persona demo chưa auth |
|---|---|---|---|---|---|
| Chat public | Có theo quota | Có theo quota | Có | Có | Chỉ quyền nền của phiên |
| Xem tài liệu riêng của mình | Không nếu chưa có owner/session phù hợp | Có nếu owner/permission | Có trong phạm vi được cấp | Có trong phạm vi được cấp | Không tăng quyền |
| Duyệt ca chuyên gia | Không | Không, trừ quyền đặc biệt được cấp | Có với case được assign | Theo policy | Không |
| Duyệt nguồn luật | Không | Không | Không mặc định | Có | Không |
| Tải nguồn luật vào kho production | Không | Không | Không mặc định | Theo policy | Không |
| Truy cập công cụ dev | Không | Không | Không | Không mặc định | Không; cần dev thật |
| Chuyển chuyên gia | Theo quota/policy | Theo quota/policy | Theo policy | Theo policy | Không tăng quyền |

Không được suy luận role hierarchy `admin > lawyer > user` cho mọi thao tác. Ở cấp tài nguyên, `admin` không mặc nhiên phải thấy hồ sơ cá nhân nhạy cảm của mọi người nếu business policy không cho phép. **Role-based** cần kết hợp **resource/attribute-based checks** khi xử lý Case, Document, Recording.

---

## 20. MÔ HÌNH DỮ LIỆU KHÁI NIỆM

| Entity | Thuộc tính trọng tâm | Quan hệ |
|---|---|---|
| User/Account | id, auth role, policy scope | owns workspaces/cases |
| OnboardingSession | session id, persona, step, locale, preferences, consent | optionally attaches to account |
| Workspace | id, owner, members, settings | contains cases/files/chats |
| Case | id, owner, category, status, confidentiality | has many chats/files/documents |
| Chat | id, case_id, mode, messages | may reference files/results |
| FileAsset | id, owner/scope, MIME, hash, retention, classification | source for OCR/ASR/docs |
| AudioJob | id, file_id/session_id, ASR state, engine, errors | yields Transcript |
| Transcript | id, segments, edits, redactions, status | referenced in chat/case |
| TemplateVersion | id, immutable version, approval, legal scope | creates DocumentDraft |
| DocumentDraft | id, source, current version, editor state | has revisions/suggestions |
| AiSuggestion | target range, base version, before/after, citations, status | belongs to draft |
| LegalSource | title, norm identifier, valid dates, version/source | linked by citations |
| Citation | source/version/article/clause/point/as_of_date | linked by answers/revisions |
| AccessGrant | actor/resource/action/scope | enforced by backend |
| AuditEvent | who/when/what/resource/correlation | records important transitions |

**Mối quan hệ cần kiểm chứng:** File có thuộc nhiều case cùng lúc không? Chat được “move” giữa cases không? Một case có nhiều owner/luật sư cộng tác không? Những quan hệ này phải quyết định trước khi thiết kế share/permission.

---

## 21. RỦI RO, PHỤ THUỘC VÀ GIẢ ĐỊNH

| ID | Rủi ro | Xác suất/tác động | Kiểm tra phải làm |
|---|---|---|---|
| R-01 | Persona demo bị dùng như authorization | Chưa đánh giá / Rất cao | Kiểm tra auth boundary với request giả mạo |
| R-02 | ASR browser gửi audio đến dịch vụ ngoài | Phụ thuộc engine / Rất cao | Trace network và kiểm tra policy A/B |
| R-03 | Mic interim làm lặp/mất chữ | Có cơ sở kỹ thuật / Cao | Test multi-event, edited input, stop/restart |
| R-04 | File upload chỉ có UI, thiếu ASR backend | Chưa biết / Cao | E2E upload → ASR → review |
| R-05 | “Progress 80%” nhưng backend chưa chạy | Dễ xảy ra nếu mock / Trung bình | Event-based progress hoặc indeterminate |
| R-06 | Editor ghi đè dữ liệu khi suggestion trả muộn | Có cơ sở / Cao | Test version conflict/undo |
| R-07 | Template master bị sửa theo draft | Phụ thuộc model dữ liệu / Cao | Write protection test |
| R-08 | Mobile bàn phím che composer | Phổ biến / Trung bình | Test iOS Safari/Chrome Android |
| R-09 | Citation đúng văn bản nhưng sai ngày hiệu lực | Có tính đặc thù pháp lý / Rất cao | Temporal retrieval golden test |
| R-10 | Cold start bị người dùng coi là lỗi | BA ghi 1–2 phút / Cao | Test backend sleeping state |
| R-11 | Bốn ngôn ngữ UI bị nhầm với bốn nước luật | Cao nếu copy UI không giải thích / Cao | Localization/jurisdiction test |
| R-12 | Scope UI phình to trước demo | Có nhiều chức năng / Cao | Chốt MVP theo giá trị và tiêu chí nghiệm thu |

**Các giả định chưa chốt:**

- LawVN chỉ tư vấn sâu về pháp luật Việt Nam trong phạm vi bản demo hiện tại.
- Admin/dev chỉ có trải nghiệm demo công khai qua dữ liệu giả lập, không sử dụng account production.
- Người dùng có thể bỏ qua cá nhân hóa mà vẫn vào được Chat cơ bản.
- “Real-time editor” trước hết nghĩa là một người dùng chỉnh sửa tức thời, chưa có cộng tác nhiều người.
- Việc chuyển từ Chat sang Work không mặc định mang toàn bộ file nhạy cảm nếu không được cấp phép.
- Tự cuộn gợi ý là yêu cầu chủ sản phẩm, không phải chức năng xác minh của AI Lawyer.
- Dữ liệu onboarding chỉ phục vụ trải nghiệm, không sử dụng để tự cấp quota/role.

---

## 22. PHÂN NHÓM TRIỂN KHAI VÀ DEPENDENCY (KHÔNG PHẢI ƯỚC LƯỢNG NGÀY CÔNG)

### 22.1. Nhóm phụ thuộc nền tảng

**Lớp nền bắt buộc trước khi bật tính năng nhạy cảm:** phân quyền server-side, session/logout, phân loại và route dữ liệu, thiết kế data scope của workspace/case/file, audit logging.

### 22.2. Các vertical slices có thể demo độc lập

1. **Slice A — Onboarding + role-safe Chat shell:** welcome → persona → skip/consent → workspace → chat public → logout.
2. **Slice B — Live dictation:** click mic → interim/final transcript → edit → send; có test mạng/quyền.
3. **Slice C — Audio upload:** drop → validate/upload → ASR → transcript review → attach vào chat/case.
4. **Slice D — Document Work:** upload DOCX → preview → edit → AI suggestion → accept/reject → save/export.
5. **Slice E — Legal provenance:** answer/review suggestion → mở trích dẫn và kiểm tra hiệu lực theo ngày.
6. **Slice F — Mobile parity:** thực hiện trọn vẹn các slice cần thiết ở 375/390 px.

**Ưu tiên BA [P]:** Phân quyền và bảo vệ dữ liệu phải được thiết kế từ đầu; giao diện chat-first là cửa vào; mic/upload và document editor là các capability riêng, không thể giả định sẽ “tự chạy” sau khi thay CSS. Không ước lượng deadline khi chưa có repo, E2E logs và tài nguyên thực tế.

### 22.3. Definition of Ready cho mỗi ticket

Một ticket chỉ sẵn sàng triển khai khi có: Actor, Trigger, Preconditions, UI state, Input schema, Output schema, API/side effect, Error states, Permissions, Data handling, Acceptance tests, Analytics event và phạm vi responsive tương ứng.

### 22.4. Definition of Done

- UI đúng chức năng và state, không chỉ đúng screenshot.
- Unit/component tests cho logic quan trọng.
- Integration/E2E tests với API có thật hoặc mock có contract minh bạch.
- Kiểm tra RBAC/IDOR/consent đối với tác vụ liên quan.
- Test mobile và accessibility đủ phạm vi.
- Có log/correlation ID cho lỗi quan trọng; không lộ dữ liệu nhạy cảm.
- Có kiểm chứng không làm giảm chất lượng trích dẫn pháp luật trên bộ câu hỏi chuẩn.
- Có video/ảnh/test evidence chứng minh từng acceptance criteria đã đạt.

---

## 23. MA TRẬN QUYẾT ĐỊNH CẦN PRODUCT OWNER XÁC NHẬN

| ID | Cần quyết định | Phương án đang hiểu | Hệ quả nếu không quyết định |
|---|---|---|---|
| Q01 | Persona admin/dev demo có được thao tác với dữ liệu thật không? | Không; sandbox là mặc định an toàn [P] | Rủi ro phân quyền nghiêm trọng |
| Q02 | “Khách chuyên nghiệp” có đồng nghĩa `guest_vip`? | Chưa xác nhận | Sai quota/permission và thông điệp |
| Q03 | Bỏ qua cá nhân hóa đi thẳng Chat hay vẫn hỏi locale? | Đi thẳng Chat mặc định tiếng Việt [P] | Onboarding không nhất quán |
| Q04 | Chọn quốc gia có nghĩa residence hay jurisdiction? | Tách riêng; luật VN là scope hiện tại [P] | Hứa sai phạm vi tư vấn |
| Q05 | Bốn ngôn ngữ là UI hoàn chỉnh hay chỉ input/output? | Chưa xác nhận | Scope localization tăng đáng kể |
| Q06 | Click prompt gợi ý: điền ô hay gửi ngay? | Điền ô [P] | Hành vi sai kỳ vọng |
| Q07 | Tự cuộn carousel có cần luôn bật? | Tắt với reduced motion [P] | Kém accessibility |
| Q08 | Mic dùng browser engine hay ASR backend? | Chưa xác nhận | Rủi ro dữ liệu/cross-browser |
| Q09 | Có lưu audio gốc không? | Chưa xác nhận | Không thể định retention và consent |
| Q10 | Audio file tối đa bao lâu/dung lượng bao nhiêu? | TBD theo engine/cost | Không thể viết validator/UX lỗi |
| Q11 | Work hỗ trợ DOCX rich-text, PDF annotation hay cả hai? | Chưa xác nhận | Sai lựa chọn editor/parser |
| Q12 | “Real-time sửa” có multiuser không? | Chưa, hiểu là local immediate edit | Nguy cơ over-engineering |
| Q13 | Draft autosave vào đâu đối với anonymous? | Cần policy rõ | Rủi ro mất dữ liệu/PII |
| Q14 | Khi câu không chắc, AI tự chuyển luật sư không? | Chưa xác nhận; cần thao tác/đồng ý rõ | Không rõ SLA và quyền chia sẻ |
| Q15 | Khi server ngủ, dùng đáp án mẫu ở mức nào? | Chỉ rõ “minh họa” [P] | Người dùng nhầm output mẫu là kết quả thật |
| Q16 | Tên chính thức của mode: Chat/Tra cứu/Work hay Chat/Pháp luật/Văn bản? | Đề xuất “Chat / Tra cứu / Văn bản” | Không nhất quán thuật ngữ |
| Q17 | Tính năng theo dõi luật mới dành role nào? | Guest/user đăng ký; expert có tin chuyên sâu | Menu và notification sai đối tượng |
| Q18 | Có cho đổi persona mà không logout khỏi account thật? | Chỉ đổi *demo experience*, không đổi quyền | Trộn role và persona |

Đối với những mục chưa chốt, frontend/backend **không được tự chọn phương án có nguy cơ mở quyền hoặc xử lý dữ liệu nhạy cảm**. Có thể dùng phương án bảo thủ trong demo và ghi rõ flag/config chờ quyết định.

---

## 24. PHỤ LỤC — CÁC MÔ TẢ MICROINTERACTION ĐỂ UI/DEV KHÔNG HIỂU SAI

### 24.1. Radio card ở onboarding

**Bình thường:** nền trung tính, icon trong vùng vuông bo góc, label căn trái, vòng radio căn phải.  
**Hover desktop:** viền/nền đổi nhẹ, con trỏ pointer; không làm layout dịch chuyển.  
**Selected:** một dấu lựa chọn rõ, `aria-checked=true`, được phép tiếp tục.  
**Keyboard:** Space/Arrow theo behavior của radio group; có focus visible.  
**Disabled:** lý do được thông báo; không dùng màu mờ làm tín hiệu duy nhất.

### 24.2. Thanh tiến độ onboarding

Progress bar ở gần đầu trang, track kéo dài phần lớn cột nội dung; fill tăng theo số bước hoàn thành. Khi quay lại, có thể giữ phần trăm tối đa đã đi qua hoặc tính theo bước hiện tại; **cần định nghĩa nhất quán**. Không sử dụng progress onboarding để giả trạng thái server readiness.

### 24.3. Composer

Bên trong composer nên tách **vùng nhập nội dung** và **toolbar**. Khi người dùng gõ nhiều dòng, composer tăng chiều cao tới giới hạn rồi scroll riêng. File đính kèm có chip xem trước và nút xóa. Nút mic có trạng thái Idle/Active/Stopping/Error; nút Send có trạng thái Enabled/Disabled/Sending. Nút `...` chỉ mở menu, không tự kích hoạt công cụ.

### 24.4. Sidebar collapse

Khi bấm Collapse, sidebar giảm rộng, nội dung chính nở sang trái mượt; tên mục ẩn nhưng vẫn có tooltip và accessible label. Khi chuyển sang mobile, hành vi trở thành overlay drawer — không đơn giản là sidebar hẹp 64 px chiếm vĩnh viễn trên màn 375 px.

### 24.5. Prompt chips trượt ngang

Chuyển động được xử lý ở clip container để không tạo horizontal overflow cho toàn viewport. Khi hover/focus, trạng thái pause giữ nguyên offset. Trên touch, người dùng chủ động vuốt. Nếu tự động loop thì điểm nối phải liên tục; không để chip nhảy vị trí khi quay vòng. Nếu thiết bị chọn `prefers-reduced-motion`, dừng auto animation.

### 24.6. Document suggestion

Khi AI trả suggestion, dùng biểu diễn diff theo mức đoạn/câu, phân biệt `before` và `after` rõ bằng màu *và* ký hiệu chữ/đường gạch; có lý do, citation, accept/reject. Khi áp dụng patch, hiện trạng thái save và cập nhật version; khi thất bại, không làm mất draft đang có.

### 24.7. Audio status

Không chỉ thay màu biểu tượng. Nên hiện chữ `Đang nghe`, `Đang nhận dạng`, `Đã dừng`, `Không có quyền micro`, `Không thể nhận dạng`. Người dùng có khả năng xác định hệ thống có đang thu âm hay không mà không phải đoán từ icon chuyển động.

### 24.8. Empty / Loading / Error

- **Empty** mô tả giá trị đầu tiên người dùng có thể làm; không lặp một đoạn hướng dẫn dài.
- **Loading** nêu hệ thống đang làm gì, trong giới hạn có thể biết.
- **Error** mô tả phần nào thất bại và người dùng có thể làm gì; không chỉ hiện “Có lỗi xảy ra”.
- **Legal uncertainty** là trạng thái nghiệp vụ riêng, không được hiển thị như lỗi hạ tầng.

---

## 25. PHỤ LỤC — THÔNG ĐIỆP GIAO DIỆN TIẾNG VIỆT THAM KHẢO

| Ngữ cảnh | Nội dung đề xuất [P] |
|---|---|
| Welcome | “Chào mừng đến với LawVN” |
| Persona | “Bạn muốn trải nghiệm LawVN với vai trò nào?” |
| Consent | “Bạn có muốn trả lời vài câu hỏi để chúng tôi sắp xếp công cụ phù hợp hơn không?” |
| Skip | “Bỏ qua” |
| Language | “Bạn muốn sử dụng giao diện bằng ngôn ngữ nào?” |
| Jurisdiction | “Phạm vi pháp luật đang hỗ trợ: Việt Nam” |
| Needs | “Bạn muốn LawVN giúp việc gì trước tiên?” |
| Frequency | “Bạn dự định sử dụng LawVN thường xuyên đến mức nào?” |
| Setup | “Đang chuẩn bị không gian làm việc của bạn” |
| Cold start | “Dịch vụ xử lý đang khởi động. Bạn vẫn có thể xem các tính năng minh họa.” |
| Mic ready | “Nhấn để bắt đầu ghi âm” |
| Mic active | “Đang nghe… Nói để chuyển thành văn bản” |
| ASR review | “Kiểm tra và chỉnh sửa nội dung đã nhận dạng trước khi gửi” |
| Audio upload | “Kéo thả file âm thanh vào đây hoặc chọn từ thiết bị” |
| Work empty | “Tải một tài liệu lên hoặc chọn mẫu để bắt đầu” |
| Suggestion | “AI đề xuất chỉnh sửa đoạn đã chọn” |
| Citation | “Xem căn cứ pháp luật và hiệu lực tại thời điểm áp dụng” |
| Logout | “Thoát phiên trải nghiệm” |
| Role-safety | “Đây là chế độ mô phỏng. Bạn chưa có quyền thao tác với dữ liệu quản trị thật.” |

Các câu trên là **copy gợi ý**, phải qua UX writing review; tránh tự quảng bá mức độ chính xác hoặc bảo mật bằng các khẳng định tuyệt đối chưa có bằng chứng.

---

## 26. KẾT LUẬN BA

LawVN hiện có **độ rộng tính năng** đáng kể theo tài liệu nội bộ, nhưng trải nghiệm bề mặt chưa tổ chức theo **hành trình nghiệp vụ của từng nhóm người dùng**. AI Lawyer cho thấy một cách đóng gói khác: giới thiệu ngắn gọn, thu thập tối thiểu thông tin phục vụ cá nhân hóa, dẫn vào một workspace gọn có chat, files, cases và document tools. Đặc điểm đáng lấy làm chuẩn không phải từng pixel hoặc icon, mà là cách chuyển một sản phẩm có nhiều module thành một môi trường làm việc mà người dùng không phải học kiến trúc kỹ thuật trước.

Yêu cầu LawVN mới có ba nút thắt thực chất:

1. **Mô hình sản phẩm và quyền:** onboarding chọn persona, nhưng quyền thật phải do backend quyết định; UI theo vai trò không được biến thành lỗ hổng authorization.
2. **Pipeline tương tác thực:** microphone streaming STT, upload âm thanh/ASR và document editor là những luồng dữ liệu có trạng thái, không phải một tập hợp nút trang trí.
3. **Độ tin cậy pháp lý:** trích dẫn theo thời điểm, nguồn luật đã duyệt, an toàn dữ liệu A/B, chỉnh sửa có phiên bản và chuyển chuyên gia phải được bảo toàn dù UI đơn giản hơn.

**Định nghĩa hoàn thành:** LawVN được xem là đã chuyển sang trải nghiệm mới khi một người mới có thể đi từ onboarding → vào đúng workspace → nhập câu hỏi bằng chữ/giọng nói hoặc tài liệu → nhận và kiểm chứng kết quả → sửa/lưu/tiếp tục công việc mà không phải tự điều phối qua nhiều website nhỏ; đồng thời các ranh giới về quyền, dữ liệu và hiệu lực pháp luật được thực thi thực sự.

---

## 27. DANH SÁCH NGUỒN VÀ CHÚ GIẢI

**A. Nguồn sơ cấp do chủ sản phẩm cung cấp:** `Pasted text.txt` và 16 ảnh được liệt kê ở mục 0.3, cùng phần mô tả yêu cầu bằng lời trong cuộc trao đổi ngày 22/11/2026. Nội dung này là cơ sở chủ đạo cho phân tích As-Is và Requested To-Be.

**B. Nguồn công khai AI Lawyer (truy cập phục vụ đối chiếu chức năng):**

- https://app.ailawyer.pro/ — ứng dụng tham chiếu; công cụ đọc web không truy cập đầy đủ hành vi client.
- https://cms.ailawyer.pro/docs/what-you-can-do-with-ai-lawyer-s-chat-features/ — mô tả Chats, files, folders, history, voice messages.
- https://cms.ailawyer.pro/docs/what-you-can-do-with-ai-lawyer-s-docs-features/ — mô tả Docs và các tác vụ tài liệu.
- https://ailawyer.pro/docs — mô tả nhóm tính năng, mobile, research/chat/docs/storage.
- https://cms.ailawyer.pro/changelog/ — lịch sử tính năng công bố.
- https://cms.ailawyer.pro/privacy-policy/ — nội dung chính sách công khai về xử lý dữ liệu; không thay thế chính sách LawVN.

**C. Tham khảo thực hành kỹ thuật (cần đối chiếu phiên bản khi triển khai):**

- MDN Web Speech API — https://developer.mozilla.org/en-US/docs/Web/API/Web_Speech_API
- MDN `SpeechRecognition.interimResults` — https://developer.mozilla.org/en-US/docs/Web/API/SpeechRecognition/interimResults
- MDN HTML Drag and Drop API — https://developer.mozilla.org/en-US/docs/Web/API/HTML_Drag_and_Drop_API
- OWASP Authorization Cheat Sheet — https://cheatsheetseries.owasp.org/cheatsheets/Authorization_Cheat_Sheet.html
- OWASP Session Management Cheat Sheet — https://cheatsheetseries.owasp.org/cheatsheets/Session_Management_Cheat_Sheet.html
- W3C WCAG 2.2 — https://www.w3.org/TR/WCAG22/

**Quy tắc trích dẫn trong tài liệu:** `[O]` và `[D]` cho biết xuất xứ quan sát/tài liệu, `[R]` là yêu cầu chủ sản phẩm, `[P]` là đặc tả đề xuất và `[U]` là nội dung chưa kiểm chứng. Không lấy các con số nội bộ hoặc tuyên bố sản phẩm của bên thứ ba làm bằng chứng đo lường nếu chưa có log/test report.

---

*Hết báo cáo — LawVN BA Reverse Engineering & UX Functional Specification, v1.0.*
