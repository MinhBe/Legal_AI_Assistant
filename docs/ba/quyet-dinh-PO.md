# Quyết định PO cho đợt nâng cấp giao diện (23/11/2026)

Minh (23/11): tài liệu BA do Minh tự soạn, có thể chưa khớp thực tế; Claude được linh hoạt quyết định miễn là đúng ý Minh.
Nguyên tắc chọn: an toàn quyền và dữ liệu trước; chọn phương án nhỏ nhất làm được trước demo và mở rộng sau; không mở quyền theo persona.
Đối chiếu: mục 23 của `LawVN_BA_Reverse_Engineering_UX_Requirements_v1.0.md`.

| ID | Câu hỏi | Quyết định | Ghi chú |
|---|---|---|---|
| Q01 | Persona admin/dev demo có thao tác dữ liệu thật? | Không. Persona chỉ đổi trải nghiệm; quyền luôn lấy từ phiên đăng nhập. | Theo [P] của BA |
| Q02 | "Khách chuyên nghiệp" = `guest_vip`? | Có, ánh xạ vào `guest_vip` sẵn có (không giới hạn câu, được chuyển chuyên gia). | Không tạo vai mới |
| Q03 | Bỏ qua cá nhân hoá thì đi đâu? | Vào thẳng Chat, tiếng Việt, không hỏi thêm. | Theo [P] |
| Q04 | Chọn quốc gia là nơi ở hay phạm vi luật? | Không hỏi quốc gia. Phạm vi luật cố định là Việt Nam, ghi rõ trên giao diện. | Bớt một màn onboarding |
| Q05 | 4 ngôn ngữ là UI đầy đủ? | Đợt này UI chỉ tiếng Việt. Đa ngôn ngữ để sau. | Giảm phạm vi |
| Q06 | Bấm câu gợi ý: điền ô hay gửi ngay? | Điền vào ô, người dùng bấm Gửi. | Theo [P]; không gửi nhầm |
| Q07 | Carousel tự cuộn? | Không tự cuộn; vuốt hoặc bấm mũi tên. | Dễ tiếp cận, ít lỗi |
| Q08 | Mic dùng engine trình duyệt hay ASR backend? | ASR backend (faster-whisper/PhoWhisper sẵn có), ghi âm là dữ liệu mức A, không gửi ra ngoài. Hiện chữ từng đoạn (gửi từng đoạn ngắn), không dùng Web Speech API. | Giữ thiết kế hiện tại |
| Q09 | Có lưu audio gốc? | Không. Xoá ngay sau khi có transcript. | Quyền riêng tư |
| Q10 | Giới hạn file âm thanh? | Tối đa 25 MB và 15 phút; định dạng mp3, m4a, wav, webm, ogg. | Báo lỗi rõ khi vượt |
| Q11 | Văn bản: DOCX hay PDF? | Đợt này soạn và sửa dạng văn bản có định dạng, xuất DOCX. PDF chỉ xem, chưa chú thích. | |
| Q12 | "Sửa real-time" có nhiều người? | Không. Một người sửa, lưu tức thì trên máy. | Tránh làm quá |
| Q13 | Bản nháp của khách vãng lai lưu đâu? | Chỉ trong trình duyệt (localStorage), không lưu máy chủ. | Không giữ dữ liệu cá nhân |
| Q14 | Câu không chắc có tự chuyển luật sư? | Không tự chuyển. Hiện nút "Hỏi luật sư"; chỉ gửi khi người dùng bấm và đồng ý. | |
| Q15 | Máy chủ ngủ thì dùng đáp án mẫu thế nào? | Màn hình chờ "Đang khởi động máy chủ (khoảng 1–2 phút)". Đáp án ghi sẵn chỉ ở /demo, luôn gắn nhãn "Bản ghi sẵn". | Đã có nhãn |
| Q16 | Tên chế độ? | Chat / Tra cứu / Văn bản. | Theo [P] |
| Q17 | Theo dõi luật mới cho ai? | Khách và người dùng đăng ký theo lĩnh vực; luật sư và quản trị thấy thêm phân tích ảnh hưởng. | Theo [P] |
| Q18 | Đổi persona không cần đăng xuất? | Được, nhưng chỉ đổi trải nghiệm demo, không đổi quyền. | Theo [P] |

## Thứ tự làm (quyết định 23/11)
Ưu tiên nâng cấp giao diện trước benchmark (Minh 23/11). Làm phần nền trước vì mọi màn hình khác dựa vào nó:
1. UI-001 design tokens + app shell (desktop/tablet/mobile), màn hình chờ máy chủ thức (Q15).
2. UI-002 sidebar theo quyền thật; UI-003 ba chế độ + câu trả lời 2 tầng + carousel.
3. UI-004 onboarding (rút gọn theo Q03–Q05); UI-005/006 micro và file âm thanh; UI-007 editor Văn bản.
4. Module "Hiểu hệ thống" 2.5D (tài liệu thứ hai) sau khi app shell ổn.
Mọi thứ trên nhánh `ui-upgrade`; `main` giữ nguyên cho demo 24/11.
