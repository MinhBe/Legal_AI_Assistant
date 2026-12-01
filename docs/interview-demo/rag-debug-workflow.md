# RAG trả sai: chẩn đoán và đo lại

Chỉ dùng trong demo nội bộ. Corpus V7 là staging, chưa được luật sư duyệt. Điểm hồi quy đo lỗi kỹ thuật, không xác nhận tính đúng của tư vấn pháp luật.

## Quy trình 5 bước

```text
[1. Lấy trace_id của chat] → [2. Xem trace và diagnose] → [3. Gắn nhãn, lưu ca và chạy baseline]
                                                        → [4. Sửa đúng lớp] → [5. Chạy lại và so điểm]
```

1. Chạy Chat trong `/runner`, hoặc lấy `trace_id` từ kết quả `/api/demo/chat`. Developer có thể dán ID của chat khác vào panel **Chẩn đoán**.
2. Chọn **Xem chẩn đoán** (`GET /api/demo/diagnose/{trace_id}`). Xem top-k, điều khoản, mốc ngày và tín hiệu lỗi. Trace cache hit dẫn về trace đã tạo căn cứ. Trace cũ có thể thiếu bằng chứng: `issues: []` không có nghĩa câu trả lời đúng.
3. Chọn nhãn và **Gắn nhãn lỗi** (`POST /api/demo/feedback`). API ghi `data/demo/feedback.jsonl`, gửi categorical score `lawvn_feedback` kèm comment lên trace và thêm item vào `lawvn-regressions`. Nếu Langfuse chưa kết nối, CLI có thể gửi lại từ JSONL bằng cùng ID. Chạy một lượt baseline trước khi sửa.
4. Sửa theo `layer` và `suggestion`; không chỉnh đồng thời nhiều lớp vì sẽ khó quy kết thay đổi.
5. Chạy lại dataset với tên run mới. So `regression_pass`, `scored`, `total` và `dataset_items_sha256`; chỉ so trực tiếp khi cùng cohort, mô hình và cấu hình ngoài thay đổi đang đo. Mở **Mở lượt hồi quy** trong Runner hoặc mở link do CLI in. Với lỗi ngữ nghĩa, đọc lại câu trả lời và căn cứ thay vì suy từ điểm kỹ thuật.

| Tín hiệu trace | Nhãn và nơi sửa |
| --- | --- |
| Top-k có nguồn `superseded` tại mốc truy xuất | `data_stale` — phiên bản, quan hệ thay thế/bãi bỏ, payload. |
| Câu trùng nhãn eval nhưng không có chunk đúng trong top-k | `retrieval_miss` — nhãn/corpus, `candidate_k`, xếp hạng, ngưỡng RRF. `expected_ranks_at_50` là hạng đã ghi trong chính lượt đó, không phải tái tìm bằng cấu hình mới. |
| Phản hồi model đề xuất ID ngoài căn cứ đã qua ngưỡng | `wrong_citation` — căn cứ gửi model, prompt version `lawvn-demo-chat` và trình xác minh; trace chỉ ghi số ID sai. |
| Guard mask/block làm mất từ khoá | `guard_false_positive` — xem rule và lý do; có thể là mask đúng. Mask PII đơn thuần không được báo là lỗi; block injection cần nhãn eval độc lập để thành gợi ý. |
| Nhận định không có căn cứ dù ID hợp lệ | `hallucination` — nhãn thủ công, đối chiếu với luật sư; không có điểm tự động. |

### Gọi API và đo lại

Hai API chẩn đoán/phản hồi chỉ cho developer đã xác thực; các vai user, lawyer và admin nhận 403. Header `X-Demo-Role: developer` chỉ có tác dụng chọn vai **trên local demo server**. Ví dụ body (dùng ID của chat trên máy đang chạy, không dùng ID minh hoạ bên dưới):

```json
{
  "trace_id": "<32 ký tự hex>",
  "label": "data_stale",
  "note": "Top-k lẫn Điều 27 trong truy xuất hiện tại.",
  "replay_question": "Thời gian thử việc tối đa là bao lâu?"
}
```

Không nhập PII hoặc bí mật vào ghi chú và câu tái hiện. Trace không lưu câu hỏi gốc; khớp nhãn eval qua dấu vân tay chuẩn hoá. Với ca không khớp eval, điền `replay_question` đã ẩn danh. Feedback thiếu câu tái hiện vẫn được lưu nhưng không thể chạy lại; CLI báo `missing_anonymized_repro`. Ca hội thoại nhiều lượt cần diễn đạt lại thành một câu độc lập có đủ ngữ cảnh.

```powershell
# Langfuse local phải được project owner cấu hình và xác thực trước.
$env:TEMPORAL_MODE='all'; .venv\Scripts\python.exe -X utf8 scripts\demo\regression_eval.py --run r2-before
$env:TEMPORAL_MODE='current'; .venv\Scripts\python.exe -X utf8 scripts\demo\regression_eval.py --run r2-after
# Nếu không có DEMO_LLM_KEYS_DIR, CLI tự dùng LLM giả; có thể ép bằng --fake-llm.
```

### Đồng bộ dữ liệu và chọn mốc thời gian

`build_corpus.py` sinh metadata nguồn, tài liệu và chunk từ ngày/quan hệ V7; dùng `unknown` khi thiếu bằng chứng thay vì đoán. `current` (mặc định) loại nguồn đã hết hoặc chưa đến hiệu lực, nhưng giữ `unknown` để không bỏ hết căn cứ chưa đối chiếu. Với một mốc `năm 2015`, truy xuất dùng ngày quy ước `2015-12-31`. Muốn ngày chính xác dùng `TEMPORAL_MODE=as_of:YYYY-MM-DD`. `all` giữ nguyên thứ tự cơ sở để kiểm tra; `explain.temporal_reason` chỉ ra nguồn hết/chưa đến hiệu lực hoặc nguồn ưu tiên khi chọn lại nguồn cho chunk trùng text. Lọc dense sau giới hạn ứng viên, nên có thể còn ít kết quả với mốc lịch sử hiếm.

```powershell
.venv\Scripts\python.exe -X utf8 scripts\demo\build_corpus.py
.venv\Scripts\python.exe -X utf8 scripts\demo\refresh_temporal_payload.py qdrant  # QDRANT_URL/QDRANT_PATH của staging
.venv\Scripts\python.exe -X utf8 scripts\demo\refresh_temporal_payload.py pgvector  # PGHOST, PGPORT, PGDATABASE, PGUSER
.venv\Scripts\python.exe -X utf8 scripts\demo\eval_retrieval.py --compare-temporal
```

Cả hai bước đồng bộ kiểm ID/text và không tính lại vector. Tiến trình demo giữ corpus trong RAM; người vận hành cần nạp lại tiến trình theo quy trình của họ để phục vụ corpus/code mới. Không dùng chế độ `all` cho chat hiện tại.

## Ví dụ đo: Điều 27 lẫn Điều 25

Câu: “Thời gian thử việc tối đa là bao lâu?” Đo in-process ngày 02/12/2026 với E5/Qdrant thật, **LLM giả và Langfuse mock**. Trace lưu local, không phải link Langfuse thật.

| Lượt | Trace ID | Quan sát | Regression `data_stale` |
| --- | --- | --- | --- |
| `all` | `7a9ffba6a2104416912c5252e39e8959` | Top 5 có hai khoản Điều 25 và ba khoản Điều 27. Diagnose: `data_stale`, lớp dữ liệu. | `r2-before-mock`: 0/1 |
| `current` | `bc775d0c1be34ec38064869fe23d39c8` | Không còn Điều 27 trong top 5. LLM giả trích Điều 25 khoản 2. | `r2-after-mock`: 1/1 |
| `current`, hỏi “năm 2015” | `7774f442133d4de98634a33515c3fcbf` | `as_of=2015-12-31`, Điều 27 được giữ là `current` tại mốc đó. | Đối chứng lịch sử; không tính vào run trên. |

Điều 25 được giữ lại với `effective_status=unknown` vì dữ liệu không xác nhận khoảng kết thúc của từng nguồn tại ngày đo. Top-5 sạch chunk *biết* hết hiệu lực không đồng nghĩa xác nhận các chunk còn lại đang có hiệu lực. Bằng chứng local: `.pi/runs/R2-VERIFY.json`, `data/demo/eval/r2_temporal_eval.json`.

## Thành phần nào cho người dùng?

| Thành phần | Người dùng | Developer |
| --- | --- | --- |
| LangChain | Không có UI trực tiếp; nhận kết quả và trích dẫn đã kiểm. | Retriever, chain, tool và điểm/xếp hạng. |
| LangGraph | Không thấy state nội bộ; dùng chat hoặc luồng nghiệp vụ được cấp quyền. | Node, checkpoint, cache hit và interrupt. |
| Langfuse | Không mở trace, feedback hay dataset. | Trace, prompt version, score và dataset run. |
| Studio | Không. | Quan sát/kiểm tra đồ thị nội bộ. |
| Runner | Không; không phải trang chat người dùng. | Chạy kịch bản demo, gắn nhãn, đọc chẩn đoán, mở trace/run. |
