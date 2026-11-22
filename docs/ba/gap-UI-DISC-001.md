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
| FR-003 Chọn persona demo | CHƯA CÓ | Không có trang chọn persona (frontend/app/page.tsx:1-12 chỉ render Chat) | Cần trang chọn 6 persona (visitor, individual, professional, lawyer_demo, admin_demo, developer_demo) | M | UI-004 |
| FR-004 Tách demo persona khỏi auth role | MỘT PHẦN | backend/app/auth/roles.py:1-45 định nghĩa role; frontend/lib/auth.tsx:1-83 dùng perms từ API | Persona demo hiện chưa tồn tại; backend role không bị leo thang, nhưng UI chưa có nơi chọn persona | S | UI-004 |
| FR-005 Bỏ qua cá nhân hóa | CHƯA CÓ | Không có onboarding nên không có skip | Cần nút "Bỏ qua" tại bước consent (ONB-03) | S | UI-004 |
| FR-006 Chọn locale và xác định luật Việt Nam | CHƯA CÓ | Không có locale picker; frontend/app/layout.tsx:8 hardcode lang="vi" | Cần chọn UI language (vi/en/ja/zh) và hiển thị rõ "Phạm vi hỗ trợ: pháp luật Việt Nam" | M | UI-004 |
| FR-007 Chọn nhiệm vụ ưu tiên | CHƯA CÓ | Không có trang chọn nhu cầu | Cần trang chọn tối đa 3 nhu cầu (ONB-05) | M | UI-004 |
| FR-008 Chuẩn bị workspace có trạng thái thật | MỘT PHẦN | frontend/components/voice/VoiceIntake.tsx:108-112 có loading model embedding; backend/main.py:42-47 warm-up thread | Chưa có trang "Preparing your workspace" với trạng thái deterministic (onboarding steps) + indeterminate (backend cold start) | M | UI-004 |
| FR-009 App Shell dùng chung | MỘT PHẦN | frontend/app/layout.tsx:1-17 có AuthProvider; globals.css:126-140 `.shell` layout; nhưng các page (tinh, soan-thao, ra-soat-hop-dong, etc.) mỗi trang tự layout | Các page độc lập (18 trang) chưa dùng chung AppShell + Sidebar + Header + ModeSwitcher | L | UI-001 |
| FR-010 Sidebar collapse/expand/mobile drawer | MỘT PHẦN | frontend/components/chat/Sidebar.tsx:1-133 có `open` prop, `.sidebar.closed { margin-left: -264px }` globals.css:143; Chat.tsx:23 `sidebarOpen` state | Chưa có mobile drawer overlay (hamburger menu); collapse chỉ ẩn sidebar chứ không thu gọn thành rail 64-76px | M | UI-001 |
| FR-011 Search chats/files/cases theo scope | CHƯA CÓ | Sidebar.tsx chỉ có danh sách convos; không có search chats/files/cases | Cần component search (Ctrl/Cmd+K) lọc theo scope user/case | M | UI-002 |
| FR-012 Mode Chat / Tra cứu / Work | CHƯA CÓ | frontend/lib/mode.ts:1-46 chỉ có 2 mode: "law" | "pv" (phỏng vấn); chưa có 3 mode Chat/Tra cứu/Văn bản + ModeSwitcher | L | UI-003 |
| FR-013 Prompt carousel cuộn ngang | CHƯA CÓ | Chat.tsx:58-63 render demo chips cố định (không cuộn, không hover pause) | Cần PromptCarousel component: auto-scroll, hover/focus pause, swipe mobile, reduced-motion | M | UI-003 |
| FR-014 Overflow menu theo quyền | MỘT PHẦN | Chat.tsx:33-40 có Link /thu-thap, /soan-thao, /graph (hardcode); Sidebar.tsx:56-95 dùng `can()` guard | Cần OverflowMenu component `...` nhóm công cụ nâng cao, lọc theo permission | M | UI-003 |
| FR-015 Chat trích dẫn có kiểm chứng hiệu lực | CÓ | frontend/components/chat/AnswerParts.tsx:224–267 (CitationList, citation panel với asOf/eventDate); backend/app/api/routes.py:217 `law_as_of_route`; backend/amend/store.py `law_as_of` | Citation hiển thị node_id, doc, article; panel mở ra có badge "Áp dụng tại thời điểm {asOf}" + nguyên văn điều khoản | M | UI-003 |
| FR-016 Live STT interim/final | CÓ | frontend/components/chat/Composer.tsx:1-148 `LiveMic`, `partial` state, `insertFinal` (cursor-aware); frontend/components/voice/VoiceIntake.tsx:200–217 interim/final handling | Đã có interim (màu xám) và final chèn vào textarea; cần kiểm tra không nhân đôi text khi interim thay đổi | S | UI-005 |
| FR-017 Kiểm soát permission mic và lỗi | CÓ | Composer.tsx:80-105 `toggleMic` try/catch, `micError` state; VoiceIntake.tsx:195-210 error handling | Đã có trạng thái denied/unavailable; cần test A-E01→A-E10 từ BA §9.6 | S | UI-005 |
| FR-018 Drag-drop/chọn file âm thanh | CÓ | VoiceIntake.tsx:58-85 `vi-drop` zone, `addFiles`, dragOver state; Composer.tsx:18-22 onDrop handler | Đã hỗ trợ drag-drop + chọn file; cần validate MIME/size theo policy | S | UI-006 |
| FR-019 ASR file + transcript review | CÓ | VoiceIntake.tsx:70–85 upload → transcribing → done; textarea sửa transcript ở 215–217; step "review" ở 226–260 cho sửa transcript | Đã có pipeline upload → ASR → review transcript → consent → save | S | UI-006 |
| FR-020 Chính sách dữ liệu với audio/file | MỘT PHẦN | VoiceIntake.tsx:360-390 consent_case/consent_train checkboxes; `kept > 0` disable training consent; `/api/intake/submit` | Có consent matrix cơ bản; cần audit data classification A/B/C và routing policy thực tế | M | KHÁC (backend) |
| FR-021 Work document preview + edit | CHƯA CÓ | frontend/app/soan-thao, /ra-soat-hop-dong, /bieu-mau là trang riêng; không có DocumentEditor component | Cần DocumentCanvas + AI side panel (BA §11.3); preview DOCX/PDF, edit trực tiếp, autosave | XL | UI-007 |
| FR-022 AI suggestion/redline accept/reject | CHƯA CÓ | Không có component suggestion/redline | Cần RedlineSuggestion component: before/after, rationale, citations, accept/reject, không âm thầm áp dụng | L | UI-007 |
| FR-023 Original/template version bất biến | CHƯA CÓ | Không có TemplateVersion/Draft model ở frontend; backend/db/models.py có legal_document, legal_node | Cần tách TemplateVersion (immutable) vs DocumentDraft (editable) ở cả FE/BE | M | UI-007 |
| FR-024 Document history/undo/export | CHƯA CÓ | Không có version history, undo/redo, export | Cần DocumentHistory panel, undo stack, export (DOCX/PDF) | L | UI-007 |
| FR-025 Role-aware navigation | MỘT PHẦN | Sidebar.tsx:48-95 dùng `can("review")`, `can("graph")`, `can("upload")` guard các link | Menu ẩn theo perm nhưng direct URL vẫn bị chặn bởi backend (auth.require); chưa có demo sandbox cho admin_demo/dev_demo | S | UI-002 |
| FR-026 Logout/invalidate session | MỘT PHẦN | frontend/lib/auth.tsx:63–68 `logout()` clear token + refresh; backend/app/auth/tokens.py không có revocation/blacklist (token hết hạn tự invalid) | Client-side clear token; server-side không có danh sách thu hồi — token cũ còn dùng được cho đến hết hạn (12h) | S | KHÁC (auth) |
| FR-027 Không mất data khi route/mode switch | CHƯA CÓ | Composer.tsx:52-57 `cursor.current` lưu vị trí con trỏ; Chat.tsx không persist draft khi chuyển route | Cần autosave draft vào localStorage/sessionStorage; prompt confirm khi có unsaved changes | M | UI-001 |
| FR-028 Mobile 375/390 px usable | MỘT PHẦN | globals.css có @media (max-width: 640px) cho dash-stats, dash-grid; Chat.tsx sidebar closed state | Sidebar mobile overlay chưa có; composer keyboard handling chưa test iOS Safari/Android Chrome | M | UI-001 |
| FR-029 Cold-start state | MỘT PHẦN | backend/app/main.py:46 warm-up thread (_warm_up); frontend/components/chat/Composer.tsx:75 "Đang khởi động micro (lần đầu khoảng 30 giây)" | Chưa có trang "Preparing your space" với trạng thái thực; cần loading skeleton + retry | M | UI-004 |
| FR-030 Telemetry phục vụ đo UX và lỗi | CHƯA CÓ | frontend/components/help/Coach.tsx `emit()` cho một số event (dictation-started, review-shown, mask-chosen, asked); backend/obs/metrics.py | Cần event schema chuẩn: session_id, correlation_id, FR_id, action, outcome, latency; không lộ PII | M | KHÁC (obs) |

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

1. **Persona demo vs auth role**: Hiện có `guest1` → `guest_vip` hardcode (Sidebar.tsx:12); nếu thêm persona `admin_demo` mà không sandbox dữ liệu → rủi ro leo thang đặc quyền (R-01 BA §21).
2. **ASR browser engine gửi audio ra ngoài**: `LiveMic` dùng Web Speech API (frontend/lib/voice/mic.ts); Chrome gửi audio lên Google Cloud → vi phạm dữ liệu mức A/B (R-02 BA §21).
3. **Interim transcript nhân đôi/lặp**: `Composer.tsx:88-92` `insertFinal` dùng `cursor.current` nhưng `partial` render riêng; race condition khi user gõ + nói đồng thời (R-03 BA §21).
4. **File upload chỉ có UI, thiếu ASR backend hoàn chỉnh**: `/api/stt/file` (VoiceIntake.tsx:17) → cần verify backend ASR job queue, error handling, retry (R-04 BA §21).
5. **Progress bar giả**: VoiceIntake.tsx:233 `progress` chỉ đo upload byte, không có progress ASR; onboarding progress (FR-002) cần deterministic steps (R-05 BA §21).
6. **Editor ghi đè dữ liệu khi suggestion trả muộn**: Chưa có DocumentEditor; khi có cần version guard (base_version) như BA §11.6 AC-16 (R-06 BA §21).
7. **Template master bị sửa theo draft**: Chưa tách TemplateVersion vs DocumentDraft ở BE/FE (R-07 BA §21).
8. **Mobile bàn phím che composer**: `Composer.tsx` fixed bottom; iOS Safari viewport height thay đổi khi keyboard mở → cần `env(safe-area-inset-bottom)` (R-08 BA §21).
9. **Citation đúng văn bản nhưng sai ngày hiệu lực**: CitationCard hiện node_id/article; cần resolve `effective_from/to` + `as_of_date` từ backend (R-09 BA §21).
10. **Cold start 1-2 phút bị user coi là lỗi**: Backend warm-up thread (main.py:42) nhưng FE không có trang "Preparing your space" với trạng thái thực (R-10 BA §21).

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