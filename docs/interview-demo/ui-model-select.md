# Chọn model cho chat V5.5 (:8766)

Cả hai API dùng header tài khoản demo `X-LawVN-Demo-Account` (đã có trong `demoFetch`).

- **`GET /api/models`**: mọi tài khoản demo. Trả mảng gồm `unicorn`, `glm`, `minimax`, `deepseek`. Unicorn dùng `/health` (cache 30 giây, timeout 3 giây); `endpoint_host` chỉ là hostname hoặc `null`, `expires_hint` chỉ có khi cấu hình `DEMO_PRIMARY_LLM_EXPIRES_AT` dạng ISO. Các model DAHL chỉ báo `configured` khi có cấu hình khóa, không thử sinh văn bản. DeepSeek đi qua DAHL.
- **`POST /api/chat`**: giữ quyền khách hàng. Thêm `model` tùy chọn; bỏ qua để tự chọn Unicorn nếu online, nếu không dùng GLM. ID sai trả `422`. Event SSE `model` báo `requested` (`null` nếu tự chọn), `used`, `route` và `fallback_reason`; nếu Unicorn rơi về GLM có `fallback_from`. Nếu không gọi model, `used` có thể là `null`, hoặc không có event (ví dụ `/luatsu`, bị chặn trước RAG, dịch vụ lỗi).
- **`POST /api/assistant/research/file`**: thêm `model` tùy chọn vào `FormData` cùng `file` và `question`. Kết quả JSON có object `model` cùng cấu trúc. OCR và tra cứu tệp hiện vẫn xử lý cục bộ, không gửi nội dung tệp vào LLM; `used: null`, `route: "local_extract"` khi có đoạn trích.

Ví dụ từ test dùng stub (một phần của mảng `GET /api/models` khi Unicorn offline):

```json
[{"id":"unicorn","label":"Unicorn-R3 8B (Kaggle, fine-tune)","provider":"Kaggle","wire_model":"unicorn-r3","status":"offline","default":false,"note":"Khi Unicorn không khả dụng, dùng GLM qua DAHL.","endpoint_host":"localhost"}]
```

Body `POST /api/chat` và event thu được:

```json
{"message":"Xin cho tôi hỏi về thời gian thử việc là bao lâu?","model":"unicorn"}
```

```text
event: model
data: {"requested":"unicorn","used":"glm","route":"dahl","fallback_from":"unicorn","fallback_reason":"kaggle_unicorn:unhealthy"}
```

**Vị trí cho Minh:** `deploy/app-v55/index.html`, đặt `<select>` cạnh `#messageInput` và vùng thông báo model cạnh ô soạn. Gắn vào `streamAnswer(question, ans)`: chỗ gửi `demoFetch('/api/chat', …)` và chỗ đang phân tích `ev`/`d`; các đoạn này được nối bằng `render_demo()` trong `backend/app/legal_b/local_v55.py`. Nhánh đính kèm dùng `v55ResearchFile(file, question)` trong `backend/app/legal_b/local_v55_media.js`, tại chỗ tạo `FormData`. Ô chat luật sư/quản lý nằm ở `mgAssistant()` trong `backend/app/legal_b/local_v55_management.js` (khối tạo `textarea`); nhánh **tệp** dùng chung API trên, còn nhánh **chữ** dùng `assistant/message`, không nhận selector `/api/chat`. Dropdown cấu hình nhân sự vẫn đọc `provider.models` và giá trị profile cũ.

Mẫu ghép vào composer hiện có (giữ parser SSE và các field cũ):

```js
const modelPicker = document.createElement('select');
modelPicker.setAttribute('aria-label', 'Model tra cứu');
const modelUsed = document.createElement('span');
modelUsed.setAttribute('role', 'status');
$('messageInput').before(modelPicker, modelUsed);
modelPicker.append(new Option('Tự động', ''));
async function loadModels() {
  const catalog = await demoFetch('/api/models');
  if (catalog.ok) for (const row of await catalog.json())
    modelPicker.append(new Option(`${row.label} (${row.status})`, row.id));
}
loadModels().catch(() => { modelUsed.textContent = 'Chưa tải được danh mục'; });
function requestChat(body) {
  if (modelPicker.value) body = { ...body, model: modelPicker.value };
  modelUsed.textContent = '';
  return demoFetch('/api/chat', {
    method: 'POST', headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify(body),
  });
}
function onChatEvent(ev, d) { // gọi từ parser SSE hiện có
  if (ev === 'model') modelUsed.textContent = d.used
    ? `Đã dùng ${d.used}${d.fallback_from ? ` (thay ${d.fallback_from})` : ''}`
    : 'Không dùng LLM';
}
```
