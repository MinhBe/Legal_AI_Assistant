# Gap Analysis: UI-DISC-001 — Khám phá đối chiếu yêu cầu UX với code hiện tại

**Ngày tạo:** 2025-11-23  
**Phạm vi:** 30 FR từ mục 16 tài liệu BA v1.0 vs code LawVN hiện tại (nhánh `ui-upgrade`)  
**Tác giả:** Dev (pi-role dev)

---

## 1. Bảng Gap 30 FR

| FR | Trạng thái | Bằng chứng (file:dòng) | Việc còn thiếu | Cỡ ước | Contract dự kiến |
|---|---|---|---|---|---|
| FR-001 Onboarding một bước/màn, tiếng Việt | CHƯA CÓ | Không tìm thấy file/page onboarding | Cần tạo luồng ONB-01→ONB-07 (Welcome, Persona, Consent, Locale/Jurisdiction, Needs, Frequency, Workspace setup) | L | UI-004 |
| FR-002 Thanh tiến độ onboarding | CHƯA CÓ | Không có component progress bar onboarding | Cần progress bar phản ánh số bước, không giả % backend | M | UI-004 |
| FR-003 Chọn persona demo | CHƯA CÓ | Không có trang chọn persona (frontend/app/page.tsx:1-5 chỉ render Chat) | Cần trang chọn 6 persona (visitor, individual, professional, lawyer_demo, admin_demo, developer_demo) | M | UI-004 |
| FR-004 Tách demo persona khỏi auth role | MỘT PHẦN | backend/app/auth/roles.py:9-29 định nghĩa role; frontend/lib/auth.tsx:16,75 lấy perms từ API và kiểm bằng `can()` | Persona demo hiện chưa tồn tại; backend role không bị leo thang, nhưng UI chưa có nơi chọn persona | S | UI-004 |
| FR-005 Bỏ qua cá nhân hóa | CHƯA CÓ | Không có onboarding nên không có skip | Cần nút "Bỏ qua" tại bước consent (ONB-03) | S | UI-004 |
| FR-006 Chọn locale và xác định luật Việt Nam | CHƯA CÓ | Không có locale picker; frontend/app/layout.tsx:13 hardcode lang="vi" | Cần chọn UI language (vi/en/ja/zh) và hiển thị rõ "Phạm vi hỗ trợ: pháp luật Việt Nam" | M | UI-004 |
| FR-007 Chọn nhiệm vụ ưu tiên | CHƯA CÓ | Không có trang chọn nhu cầu | Cần trang chọn tối đa 3 nhu cầu (ONB-05) | M | UI-004 |
| FR-008 Chuẩn bị workspace có trạng thái thật | MỘT PHẦN | frontend/components/voice/VoiceIntake.tsx:204-214 trạng thái tệp uploading/transcribing/done; backend/app/main.py:46 warm-up thread | Chưa có trang "Preparing your workspace" với trạng thái deterministic (onboarding steps) + indeterminate (backend cold start) | M | UI-004 |
| FR-009 App Shell dùng chung | MỘT PHẦN | frontend/app/layout.tsx:15 có AuthProvider; frontend/app/globals.css:125 `.shell`; chỉ frontend/components/Chat.tsx:40 dùng `.shell` | Các page độc lập (17 trang) chưa dùng chung AppShell + Sidebar + Header + ModeSwitcher | L | UI-001 |
| FR-010 Sidebar collapse/expand/mobile drawer | MỘT PHẦN | frontend/components/chat/Sidebar.tsx:10-11,41 có `open` prop; `.sidebar.closed { margin-left: -264px }` frontend/app/globals.css:139; frontend/components/Chat.tsx:25 `sidebarOpen` state | Chưa có mobile drawer overlay (hamburger menu); collapse chỉ ẩn sidebar chứ không thu gọn thành rail 64-76px | M | UI-001 |
| FR-011 Search chats/files/cases theo scope | CHƯA CÓ | frontend/components/chat/Sidebar.tsx:122-135 chỉ có danh sách convos; không có search chats/files/cases | Cần component search (Ctrl/Cmd+K) lọc theo scope user/case | M | UI-002 |
| FR-012 Mode Chat / Tra cứu / Work | CHƯA CÓ | frontend/lib/mode.ts:5,33-48 chỉ có 2 mode "law" và "pv" | Chưa có 3 mode Chat/Tra cứu/Văn bản + ModeSwitcher | L | UI-003 |
| FR-013 Prompt carousel cuộn ngang | CHƯA CÓ | frontend/components/Chat.tsx:72-80 render demo chips cố định (không cuộn, không hover pause) | Cần PromptCarousel component: auto-scroll, hover/focus pause, swipe mobile, reduced-motion | M | UI-003 |
| FR-014 Overflow menu theo quyền | MỘT PHẦN | frontend/components/Chat.tsx:51-57 có Link /graph, /upload, /thu-thap, /soan-thao (hardcode); frontend/components/chat/Sidebar.tsx:75-104 dùng `can()` guard | Cần OverflowMenu component `...` nhóm công cụ nâng cao, lọc theo permission | M | UI-003 |
| FR-015 Chat trích dẫn có kiểm chứng hiệu lực | MỘT PHẦN | frontend/components/chat/AnswerParts.tsx:224-269 (CitationList; badge "Áp dụng tại thời điểm {asOf}" ở 257-262); frontend/components/chat/AnswerParts.tsx:283-309 (TimeFrameBox hiện hiệu lực văn bản); backend/app/api/routes.py:216-223 `law_as_of_route`; backend/app/amend/store.py:88-100 `law_as_of` | Citation panel chỉ hiện ngày tra cứu `asOf` (ngày hỏi/ngày sự việc); chưa hiện `effective_from`/`effective_to` của chính nguồn được trích dẫn | M | UI-003 |
| FR-016 Live STT interim/final | CÓ | frontend/components/chat/Composer.tsx:27,43-59 (`partial`, `insertFinal` chèn tại con trỏ); frontend/components/voice/VoiceIntake.tsx:90-94,218 (interim/final) | Đã có interim (màu xám) và final chèn vào textarea; cần kiểm tra không nhân đôi text khi interim thay đổi | S | UI-005 |
| FR-017 Kiểm soát permission mic và lỗi | MỘT PHẦN | frontend/lib/voice/mic.ts:46-47 gọi `getUserMedia`; frontend/components/chat/Composer.tsx:76-78 và frontend/components/voice/VoiceIntake.tsx:109-111 báo lỗi chung khi không khởi động được | Chưa phân biệt `denied` (từ chối quyền) với `unavailable` (mic không khả dụng); cần kiểm thử cả hai và các ca A-E01→A-E10 từ BA §9.6 | S | UI-005 |
| FR-018 Drag-drop/chọn file âm thanh | CÓ | frontend/components/voice/VoiceIntake.tsx:55,72-83,191-203 (`vi-drop`, `addFiles`, dragOver); frontend/components/chat/Composer.tsx:93-100 onDrop | Đã hỗ trợ drag-drop + chọn file; cần validate MIME/size theo policy | S | UI-006 |
| FR-019 ASR file + transcript review | CÓ | frontend/components/voice/VoiceIntake.tsx:72-83 upload → transcribing → done; textarea sửa transcript ở 215-217; step "review" ở 226-260 chỉ chọn phần làm mờ | Đã có pipeline upload → ASR → sửa transcript ở bước capture → chọn làm mờ → consent → save | S | UI-006 |
| FR-020 Chính sách dữ liệu với audio/file | MỘT PHẦN | frontend/components/voice/VoiceIntake.tsx:263-276 consent_case/consent_train checkboxes; `kept > 0` disable training consent; `/api/intake/submit` ở 170-177 | Có consent matrix cơ bản; cần audit data classification A/B/C và routing policy thực tế | M | KHÁC (backend) |
| FR-021 Work document preview + edit | CHƯA CÓ | frontend/app/soan-thao/page.tsx:35, frontend/app/ra-soat-hop-dong/page.tsx:54, frontend/app/bieu-mau/page.tsx:58 là trang riêng; không có DocumentEditor component | Cần DocumentCanvas + AI side panel (BA §11.3); preview DOCX/PDF, edit trực tiếp, autosave | XL | UI-007 |
| FR-022 AI suggestion/redline accept/reject | CHƯA CÓ | Không có component suggestion/redline | Cần RedlineSuggestion component: before/after, rationale, citations, accept/reject, không âm thầm áp dụng | L | UI-007 |
| FR-023 Original/template version bất biến | MỘT PHẦN | frontend/app/soan-thao/page.tsx:172-182 có lịch sử phiên bản mẫu và nhãn bản khoá; backend/app/db/models.py:664-681 có `DocTemplateVersion`; backend/app/docgen/service.py:139-155 tạo phiên bản mới thay vì sửa bản đã khoá | Chưa có bản nháp tài liệu chỉnh sửa độc lập; cần tách bản nháp khỏi bản gốc/mẫu và kiểm thử sửa nháp không đổi bản gốc/mẫu | M | UI-007 |
| FR-024 Document history/undo/export | CHƯA CÓ | Không có version history, undo/redo, export | Cần DocumentHistory panel, undo stack, export (DOCX/PDF) | L | UI-007 |
| FR-025 Role-aware navigation | MỘT PHẦN | frontend/components/chat/Sidebar.tsx:75-104 lọc một số link bằng `can()`, còn frontend/components/Chat.tsx:51-57 hiển thị link không kiểm quyền; frontend/app/graph/page.tsx:35-40 và frontend/lib/auth.tsx:91-106 dùng `RequirePerm` để chặn nội dung trang `/graph`; backend/app/auth/deps.py:35-46 chỉ chặn API dùng `require()` khi bật `auth_required`, không chặn URL trang | Cần đồng bộ điều hướng theo quyền và rà soát guard cho từng trang/API; chưa có demo sandbox cho admin_demo/dev_demo | S | UI-002 |
| FR-026 Logout/invalidate session | MỘT PHẦN | frontend/lib/auth.tsx:70-73 `logout()` clear token + refresh; backend/app/auth/tokens.py:63-80 không có revocation/blacklist (token hết hạn tự invalid) | Client-side clear token; server-side không có danh sách thu hồi — token cũ còn dùng được cho đến hết hạn (12h) | S | KHÁC (auth) |
| FR-027 Không mất data khi route/mode switch | CHƯA CÓ | frontend/components/chat/Composer.tsx:35,70,118 `cursor.current` lưu vị trí con trỏ; frontend/components/Chat.tsx không persist draft khi chuyển route | Cần autosave draft vào localStorage/sessionStorage; prompt confirm khi có unsaved changes | M | UI-001 |
| FR-028 Mobile 375/390 px usable | MỘT PHẦN | frontend/app/globals.css:535,547,553 có @media (max-width: 640px) cho dash-stats, dash-grid, dash-card.span2; frontend/components/Chat.tsx:25 sidebarOpen state | Sidebar mobile overlay chưa có; composer keyboard handling chưa test iOS Safari/Android Chrome | M | UI-001 |
| FR-029 Cold-start state | MỘT PHẦN | backend/app/main.py:46,54-62 warm-up thread (_warm_up); frontend/components/chat/Composer.tsx:55 "Đang khởi động micro (lần đầu khoảng 30 giây)" | Chưa có trang "Preparing your space" với trạng thái thực; cần loading skeleton + retry | M | UI-004 |
| FR-030 Telemetry phục vụ đo UX và lỗi | CHƯA CÓ | frontend/components/help/Coach.tsx:9-11 `emit()`; gọi ở frontend/components/chat/Composer.tsx:75,88, frontend/components/chat/SendReview.tsx:49, frontend/components/Chat.tsx:36 (dictation-started, review-shown, mask-chosen, asked); backend/app/obs/metrics.py:39-161 | Cần event schema chuẩn: session_id, correlation_id, FR_id, action, outcome, latency; không lộ PII | M | KHÁC (obs) |

---

## 2. Component dùng lại được cho App Shell mới

| File | Chức năng | Dùng ở đâu |
|---|---|---|
| `frontend/components/chat/Sidebar.tsx` | Sidebar điều hướng, auth user, quick links, thread list | AppShell Sidebar (cần thêm collapse rail, mobile drawer, search) |
| `frontend/components/chat/Composer.tsx` | Ô nhập chat + mic live STT + file drop + token counter + useUploads checkbox | Chat mode Composer (cần tách VoiceCaptureControl, UploadDropzone) |
| `frontend/components/voice/VoiceIntake.tsx` | Full voice intake modal: capture, review, consent, save, analysis | VoiceCaptureControl (mic), UploadDropzone (file), RedactionReview (consent step) |
| `frontend/components/chat/AnswerParts.tsx` | Render câu trả lời: citations, verifier, timeframe, facts, calc-res, risk, reading, record-link | Chat mode message bubbles (cần tách CitationCard, LegalValidityBadge) |
| `frontend/components/chat/MessageList.tsx` | Danh sách tin nhắn, suggestions, escalate/deny | Chat mode thread |
| `frontend/lib/auth.tsx` | AuthProvider, useAuth, RequirePerm, login/logout, can(perm) | Toàn app (cần thêm demo persona context) |
| `frontend/lib/mode.ts` | Mode detection (law/pv), MODE_TEXT cho copy | ModeSwitcher (cần mở rộng 3 mode) |
| `frontend/app/globals.css` | Design tokens (oklch colors, radius, spacing), dark/light, component styles | AppShell theme (cần extract token file, thêm mobile breakpoints) |
| `frontend/components/chat/icons.tsx` | Icon components (Menu, Plus, Search, Graph, Dash, Sun, Moon, Send) | AppShell UI components |
| `frontend/components/help/Coach.tsx` | `emit()` telemetry events | Telemetry pipeline (cần schema chuẩn) |

---

## 3. Quyết định PO (mục 23) chặn contract nào

| Q-ID | Cần quyết định | Contract bị chặn |
|---|---|---|
| Q01 | Admin/dev demo có thao tác dữ liệu thật không? | UI-002 (sidebar admin), UI-007 (admin template studio) |
| Q02 | "Khách chuyên nghiệp" = `guest_vip`? | UI-004 (onboarding persona mapping), UI-002 (quota display) |
| Q03 | Skip cá nhân hóa → thẳng Chat hay vẫn hỏi locale? | UI-004 (onboarding flow) |
| Q04 | Chọn quốc gia = residence hay jurisdiction? | UI-004 (ONB-04), UI-003 (legal jurisdiction badge) |
| Q05 | 4 ngôn ngữ = UI hoàn chỉnh hay chỉ input/output? | UI-001 (i18n tokens), UI-004 (locale picker scope) |
| Q06 | Click prompt gợi ý: điền ô hay gửi ngay? | UI-003 (PromptCarousel onClick behavior) |
| Q07 | Tự cuộn carousel có luôn bật? | UI-003 (PromptCarousel auto-scroll config) |
| Q08 | Mic dùng browser engine hay ASR backend? | UI-005 (LiveMic implementation, data privacy) |
| Q09 | Có lưu audio gốc không? | UI-006 (VoiceIntake retention policy), KHÁC (backend storage) |
| Q10 | Audio file tối đa bao lâu/dung lượng? | UI-006 (UploadDropzone validation), KHÁC (backend limit) |
| Q11 | Work hỗ trợ DOCX rich-text, PDF annotation hay cả hai? | UI-007 (DocumentEditor parser choice) |
| Q12 | "Real-time sửa" có multiuser không? | UI-007 (DocumentEditor architecture) |
| Q13 | Draft autosave cho anonymous lưu đâu? | UI-001 (AppShell draft persistence), KHÁC (backend anon storage) |
| Q14 | AI tự chuyển luật sư khi không chắc? | UI-003 (OverflowMenu escalate), UI-005 (SendReview flow) |
| Q15 | Server ngủ: dùng đáp án mẫu mức nào? | UI-004 (Cold-start UI), UI-003 (Demo badge honesty) |
| Q16 | Tên mode: Chat/Tra cứu/Work hay Chat/Pháp luật/Văn bản? | UI-003 (ModeSwitcher labels), UI-001 (AppShell nav) |
| Q17 | Theo dõi luật mới cho role nào? | UI-002 (Sidebar intel link), UI-004 (onboarding needs mapping) |
| Q18 | Cho đổi persona mà không logout account thật? | UI-004 (Persona switcher), UI-002 (Auth guard) |

---

## 4. Rủi ro kỹ thuật (tối đa 10)

1. **Persona demo vs auth role**: Hiện có `guest1` → `guest_vip` hardcode (frontend/components/chat/Sidebar.tsx:20; backend/app/auth/roles.py:33); nếu thêm persona `admin_demo` mà không sandbox dữ liệu → rủi ro leo thang đặc quyền (R-01 BA §21).
2. **ASR gửi audio ra khỏi trình duyệt**: `LiveMic` thu PCM và đẩy qua WebSocket `/api/stt/live` tới máy chủ LawVN (frontend/lib/voice/mic.ts:1-5); không dùng Web Speech API. Backend chép lời cục bộ bằng faster-whisper (backend/app/intake/stt.py:47-65) — rủi ro là audio rời máy khách tới server, cần khớp chính sách dữ liệu mức A/B (R-02 BA §21).
3. **Interim transcript nhân đôi/lặp**: `frontend/components/chat/Composer.tsx:43-52` `insertFinal` dùng `cursor.current` nhưng `partial` render riêng; race condition khi user gõ + nói đồng thời (R-03 BA §21).
4. **ASR tệp xử lý trong cùng request**: `/api/stt/file` nhận tệp, kiểm tra dung lượng/thời lượng, chuyển đổi và chờ ASR rồi trả transcript (backend/app/intake/routes.py:101-124). Cần kiểm thử timeout, thông báo lỗi và thử lại; xác định khi nào cần chuyển sang luồng chép lời nền (R-04 BA §21).
5. **Progress bar giả**: frontend/components/voice/VoiceIntake.tsx:209 `progress` chỉ đo upload byte, không có progress ASR; onboarding progress (FR-002) cần deterministic steps (R-05 BA §21).
6. **Editor ghi đè dữ liệu khi suggestion trả muộn**: Chưa có DocumentEditor; khi có cần version guard (base_version) như BA §11.6 AC-16 (R-06 BA §21).
7. **Template master bị sửa theo draft**: Chưa có model draft tài liệu; bản mẫu đã khoá bất biến (backend/app/db/models.py:664-681) nhưng FE chưa phân biệt bản gốc/bản nháp (R-07 BA §21).
8. **Mobile bàn phím che composer**: `.composer-wrap` nằm trong luồng trang (frontend/app/globals.css:270), chưa dùng `env(safe-area-inset-bottom)`; chưa test bàn phím ảo iOS Safari/Android Chrome (R-08 BA §21).
9. **Citation đúng văn bản nhưng sai ngày hiệu lực**: CitationList hiện node_id/article và `asOf` (frontend/components/chat/AnswerParts.tsx:224-269); cần resolve `effective_from/to` của nguồn được trích dẫn (R-09 BA §21).
10. **Cold start 1-2 phút bị user coi là lỗi**: Backend warm-up thread (backend/app/main.py:46) nhưng FE không có trang "Preparing your space" với trạng thái thực (R-10 BA §21).

---

## 5. Tóm tắt phạm vi contract dự kiến

| Contract | FR liên quan | Ưu tiên |
|---|---|---|
| UI-001 (tokens + app shell) | FR-009, FR-010, FR-027, FR-028 | P0 |
| UI-002 (sidebar + điều hướng theo quyền) | FR-011, FR-025 | P1 |
| UI-003 (3 mode + câu trả lời 2 tầng) | FR-012, FR-013, FR-014, FR-015 | P1 |
| UI-004 (onboarding) | FR-001, FR-002, FR-003, FR-004, FR-005, FR-006, FR-007, FR-008, FR-029 | P0 |
| UI-005 (micro real-time) | FR-016, FR-017 | P1 |
| UI-006 (file âm thanh) | FR-018, FR-019, FR-020 | P1 |
| UI-007 (editor Văn bản) | FR-021, FR-022, FR-023, FR-024 | P2 |
| KHÁC (auth, obs, backend) | FR-020, FR-026, FR-030 | P1 |

---

*File này được tạo để phục vụ việc chia contract UI-001…UI-007. Không sửa code, không chạy dev server, không cài package.*