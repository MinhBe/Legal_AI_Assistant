/* Test adapter Chat công khai của workspace Khách (UI-003b1).

Không mạng, không dependency mới. Module TS được nạp bằng typescript.transpileModule
(alias "@/..." trỏ vào frontend/), còn global.fetch được mock trả Response SSE thật nên
đường đi là adapter -> lib/sse.ts -> lib/api.ts -> fetch (không có tầng giả nào chen giữa).

Mọi giá trị ở đây là tổng hợp (không lấy từ trình duyệt thật): token/thread/citation giả,
chỉ câu mẫu và bản ghi /demo đọc từ chính repo vì đó là thứ adapter phát lại.
*/

const test = require("node:test");
const assert = require("node:assert/strict");
const fs = require("node:fs");
const path = require("node:path");
const Module = require("node:module");
const ts = require("typescript");

const ROOT = path.resolve(__dirname, "..");
const TOKEN_FAKE = "token-dang-nhap-gia-lap";
const CLIENT_FAKE = "ma-khach-gia-lap";

// --- nạp TS trong Node: "@/..." -> frontend/, .ts -> CommonJS ---
const resolveFilename = Module._resolveFilename;
Module._resolveFilename = function (request, parent, ...rest) {
  const target = typeof request === "string" && request.startsWith("@/")
    ? path.join(ROOT, request.slice(2))
    : request;
  return resolveFilename.call(this, target, parent, ...rest);
};

require.extensions[".ts"] = function (mod, filename) {
  const source = fs.readFileSync(filename, "utf8");
  const { outputText } = ts.transpileModule(source, {
    fileName: filename,
    compilerOptions: {
      module: ts.ModuleKind.CommonJS,
      target: ts.ScriptTarget.ES2020,
      esModuleInterop: true,
      resolveJsonModule: true,
    },
  });
  mod._compile(outputText, filename);
};

// phiên đăng nhập giả: nếu adapter đọc token thì request sẽ có bearer
globalThis.localStorage = {
  store: new Map([
    ["lawvn_token", TOKEN_FAKE],
    ["lawvn_client_id", CLIENT_FAKE],
  ]),
  getItem(key) { return this.store.has(key) ? this.store.get(key) : null; },
  setItem(key, value) { this.store.set(key, String(value)); },
  removeItem(key) { this.store.delete(key); },
};

process.env.NEXT_PUBLIC_API_BASE_URL = "";

// đếm lời gọi mạng phát sinh ngay lúc nạp module: adapter phải không có side effect
const bootCalls = [];
const bootFetch = globalThis.fetch;
globalThis.fetch = (url, init) => {
  bootCalls.push(String(url));
  return bootFetch(url, init);
};
const { runCustomerChat } = require(path.join(ROOT, "lib/data/customerChat.ts"));
const { apiFetch } = require(path.join(ROOT, "lib/api.ts"));
const { streamChat } = require(path.join(ROOT, "lib/sse.ts"));
globalThis.fetch = bootFetch;

const CASES = JSON.parse(fs.readFileSync(path.join(ROOT, "lib/demo/cases.json"), "utf8"));
const SAMPLE = CASES[0];
const SAMPLE_RECORDING = JSON.parse(
  fs.readFileSync(path.join(ROOT, "public/demo", `${SAMPLE.id}.json`), "utf8"),
);
const RECORDED_ANSWER = SAMPLE_RECORDING.events
  .filter((e) => e.event === "token")
  .map((e) => e.data.text)
  .join("");
const RECORDED_TIMEFRAME = SAMPLE_RECORDING.events.find((e) => e.event === "timeframe");
const RECORDED_CITATIONS = SAMPLE_RECORDING.events
  .filter((e) => e.event === "citation")
  .map((e) => e.data);

const encoder = new TextEncoder();

function sseChunk(event, data) {
  return encoder.encode(`event: ${event}\ndata: ${JSON.stringify(data)}\n\n`);
}

function sseResponse(events) {
  const body = new ReadableStream({
    start(controller) {
      for (const [event, data] of events) controller.enqueue(sseChunk(event, data));
      controller.close();
    },
  });
  return new Response(body, { status: 200, headers: { "Content-Type": "text/event-stream" } });
}

/* Đẩy từng event khi có người đọc, rồi để luồng đứt — mô phỏng mạng rơi giữa chừng. */
function brokenStreamResponse(events, message) {
  let sent = 0;
  const body = new ReadableStream({
    pull(controller) {
      if (sent < events.length) {
        const [event, data] = events[sent++];
        controller.enqueue(sseChunk(event, data));
      } else {
        controller.error(new Error(message));
      }
    },
  });
  return new Response(body, { status: 200 });
}

/* Luồng không bao giờ đóng: máy chủ ngủ, không có token nào. */
function hangingResponse(events = []) {
  const body = new ReadableStream({
    start(controller) {
      for (const [event, data] of events) controller.enqueue(sseChunk(event, data));
    },
  });
  return new Response(body, { status: 200 });
}

function jsonResponse(status, payload) {
  return new Response(JSON.stringify(payload), {
    status,
    headers: { "Content-Type": "application/json" },
  });
}

/* Phản hồi lỗi có thân JSON tới muộn: mô phỏng máy chủ chậm trả {"detail"} cho mã 429.
   Dùng với đồng hồ giả để không phải chờ thật. */
function delayedJsonResponse(status, payload, delayMs) {
  const body = new ReadableStream({
    start(controller) {
      setTimeout(() => {
        controller.enqueue(encoder.encode(JSON.stringify(payload)));
        controller.close();
      }, delayMs);
    },
  });
  return new Response(body, { status, headers: { "Content-Type": "application/json" } });
}

/* Gắn fetch giả cho một test; trả mảng lời gọi (url + init) để kiểm đường dẫn và body. */
function useFetch(t, impl) {
  const calls = [];
  const previous = globalThis.fetch;
  globalThis.fetch = (url, init) => {
    const target = String(url);
    calls.push({ url: target, init });
    return impl(target, init);
  };
  t.after(() => { globalThis.fetch = previous; });
  return calls;
}

/* Máy chủ của API Chat; bản ghi /demo đọc từ tệp thật trong repo. */
function apiAndRecording(callApi) {
  return (url) => {
    if (url.startsWith("/demo/")) {
      return new Response(JSON.stringify(SAMPLE_RECORDING), {
        status: 200,
        headers: { "Content-Type": "application/json" },
      });
    }
    return callApi();
  };
}

test("nạp module không gọi mạng", () => {
  assert.deepEqual(bootCalls, []);
});

test("(a) live: token, trích dẫn, khung thời gian, thread ID; không mang danh tính đăng nhập", async (t) => {
  const timeframe = {
    event_date: null,
    event_date_source: "câu hỏi",
    advice_date: "2025-01-01",
    as_of: "2025-01-01",
    applicable: [{ doc_id: "doc-tong-hop", title: "Văn bản tổng hợp" }],
    changes_after: [],
    upcoming: [],
    transition_rules: [],
    verify: [],
    flags: [],
  };
  const citation = { n: 1, node_id: "node-tong-hop-1", display: "Điều 1 (tổng hợp)" };
  const history = [
    { role: "user", content: "Câu trước (tổng hợp)" },
    { role: "assistant", content: "Đáp trước (tổng hợp)" },
  ];
  const snaps = [];
  const calls = useFetch(t, () => sseResponse([
    ["start", { thread_id: "thread-tong-hop-1" }],
    ["step", { name: "retrieve", label: "Đang tra cứu văn bản" }],
    ["token", { text: "Trả lời " }],
    ["citation", citation],
    ["timeframe", timeframe],
    ["token", { text: "tổng hợp." }],
    ["done", {}],
  ]));

  const result = await runCustomerChat({
    question: "  Câu hỏi tổng hợp về lương?  ",
    history,
    threadId: "thread-cu",
    onSnapshot: (s) => snaps.push(s),
  });

  // một request duy nhất, đúng /api/chat, không ghép API base hai lần
  assert.equal(calls.length, 1);
  assert.equal(calls[0].url, "/api/chat");
  assert.equal(calls[0].init.method, "POST");

  // không mang phiên đăng nhập sản xuất: không bearer, không cookie, có mã khách
  const headers = new Headers(calls[0].init.headers);
  assert.equal(headers.get("authorization"), null);
  assert.equal(headers.get("x-client-id"), CLIENT_FAKE);
  assert.equal(calls[0].init.credentials, "omit");

  const body = JSON.parse(calls[0].init.body);
  assert.equal(body.message, "Câu hỏi tổng hợp về lương?");
  assert.equal(body.mode, "law");
  assert.equal(body.use_uploads, false);
  assert.equal(body.thread_id, "thread-cu");
  assert.deepEqual(body.history, history);
  assert.equal(body.demo, undefined);  // câu tự nhập: không mượn cờ demo
  assert.equal(body.persona, undefined);

  // kết quả live mang đủ nội dung và thread ID cho lượt sau
  assert.equal(result.status, "live");
  assert.equal(result.threadId, "thread-tong-hop-1");
  assert.equal(result.snapshot.source, "live");  // nội dung từ máy chủ, không phải bản ghi
  assert.equal(result.snapshot.answer, "Trả lời tổng hợp.");
  assert.deepEqual(result.snapshot.citations, [citation]);
  assert.deepEqual(result.snapshot.timeframe, timeframe);
  assert.equal(result.snapshot.step, null);  // done xoá bước đang chạy

  // snapshot báo dần, câu trả lời tích luỹ
  assert.ok(snaps.length > 1);
  assert.deepEqual(snaps.at(-1), result.snapshot);
  assert.ok(snaps.some((s) => s.step === "Đang tra cứu văn bản"));
  assert.ok(snaps.some((s) => s.answer === "Trả lời "));
});

test("câu hỏi mẫu gửi cờ demo, câu tự nhập thì không", async (t) => {
  const calls = useFetch(t, () => sseResponse([
    ["token", { text: "Trả lời tổng hợp." }],
    ["done", {}],
  ]));

  const sampleResult = await runCustomerChat({ question: SAMPLE.question });
  const typedResult = await runCustomerChat({ question: "Câu tự nhập tổng hợp?" });

  assert.equal(sampleResult.status, "live");
  assert.equal(typedResult.status, "live");
  assert.equal(JSON.parse(calls[0].init.body).demo, true);
  assert.equal(JSON.parse(calls[1].init.body).demo, undefined);
});

test("(b) 5xx với câu mẫu: phát lại bản ghi, đánh dấu recording", async (t) => {
  const snaps = [];
  const calls = useFetch(t, apiAndRecording(() => jsonResponse(503, {
    detail: "stack-loi-noi-bo-khong-duoc-lo",
  })));

  const result = await runCustomerChat({
    question: SAMPLE.question,
    onSnapshot: (s) => snaps.push(s),
  });

  assert.equal(result.status, "recording");
  assert.equal(result.caseId, SAMPLE.id);
  assert.equal(calls.length, 2);
  assert.equal(calls[1].url, `/demo/${SAMPLE.id}.json`);

  // nội dung là bản ghi thật, không phải câu tự sinh
  assert.equal(result.snapshot.answer, RECORDED_ANSWER);
  assert.ok(result.snapshot.answer.length > 0);
  assert.deepEqual(result.snapshot.citations, RECORDED_CITATIONS);
  assert.deepEqual(result.snapshot.timeframe, RECORDED_TIMEFRAME ? RECORDED_TIMEFRAME.data : null);
  assert.equal("threadId" in result, false);  // bản ghi không cấp thread cho lượt sau

  // không lộ lỗi nội bộ ở bất kỳ snapshot nào
  assert.ok(snaps.every((s) => !s.answer.includes("stack-loi-noi-bo")));

  // snapshot ĐẦU của bản ghi đã mang dấu recording (bên gọi không phải chờ hết nội dung)
  assert.equal(snaps[0].source, "recording");
  assert.equal(snaps[0].answer, "");
  assert.ok(snaps.length > 1);
  assert.equal(result.snapshot.source, "recording");
});

test("(b) 400 với câu mẫu: không phát lại bản ghi", async (t) => {
  const calls = useFetch(t, apiAndRecording(() => jsonResponse(400, {
    detail: "du-lieu-khong-hop-le-tong-hop",
  })));

  const result = await runCustomerChat({ question: SAMPLE.question });

  assert.equal(result.status, "error");
  assert.equal(result.snapshot.source, "live");
  assert.equal(result.snapshot.answer, "");
  assert.deepEqual(calls.map((c) => c.url), ["/api/chat"]);  // không đọc /demo
});

test("(b) 5xx với câu tự nhập: không mượn bản ghi, lỗi tiếng Việt thử lại được", async (t) => {
  const calls = useFetch(t, () => jsonResponse(500, { detail: "loi-noi-bo-tong-hop" }));

  const result = await runCustomerChat({ question: "Câu tự nhập tổng hợp?" });

  assert.equal(result.status, "error");
  assert.equal(result.retryable, true);
  assert.match(result.message, /thử lại/);
  assert.ok(!result.message.includes("loi-noi-bo-tong-hop"));
  assert.deepEqual(calls.map((c) => c.url), ["/api/chat"]);  // không đọc /demo
  assert.equal(result.snapshot.answer, "");
});

test("(b) rơi mạng trước khi có chữ, câu mẫu: phát lại và bỏ snapshot dở", async (t) => {
  const snaps = [];
  useFetch(t, apiAndRecording(() => brokenStreamResponse([
    ["step", { name: "retrieve", label: "Đang tra cứu văn bản" }],
  ], "mạng đứt tổng hợp")));

  const result = await runCustomerChat({
    question: `  ${SAMPLE.question}  `,  // khớp sau trim
    onSnapshot: (s) => snaps.push(s),
  });

  assert.equal(result.status, "recording");
  assert.equal(result.snapshot.answer, RECORDED_ANSWER);

  // lần gọi thật đã báo bước, rồi bản ghi thay hẳn bằng snapshot trống (bỏ phần dở)
  assert.equal(snaps[0].step, "Đang tra cứu văn bản");
  assert.equal(snaps[0].answer, "");
  assert.equal(snaps[1].source, "recording");  // dấu bản ghi có ngay từ snapshot đầu
  assert.deepEqual(snaps[1], {
    source: "recording",
    answer: "",
    step: null,
    citations: [],
    timeframe: null,
  });
  assert.equal(result.snapshot.step, null);
  assert.equal(result.snapshot.source, "recording");
});

test("(b) chờ quá lâu với câu mẫu: phát lại bản ghi, không treo", async (t) => {
  const calls = useFetch(t, apiAndRecording(() => hangingResponse()));

  const started = Date.now();
  const result = await runCustomerChat({
    question: SAMPLE.question,
    firstTokenTimeoutMs: 30,
  });

  assert.equal(result.status, "recording");
  assert.equal(result.snapshot.answer, RECORDED_ANSWER);
  assert.deepEqual(calls.map((c) => c.url), ["/api/chat", `/demo/${SAMPLE.id}.json`]);
  assert.ok(Date.now() - started < 2000);
});

test("(b) chờ quá lâu với câu tự nhập: lỗi thử lại, không đọc /demo", async (t) => {
  const calls = useFetch(t, () => hangingResponse());

  const result = await runCustomerChat({
    question: "Câu tự nhập tổng hợp?",
    firstTokenTimeoutMs: 30,
  });

  assert.equal(result.status, "error");
  assert.equal(result.retryable, true);
  assert.match(result.message, /thử lại/);
  assert.deepEqual(calls.map((c) => c.url), ["/api/chat"]);
});

test("(c) 429 không phát lại bản ghi", async (t) => {
  const calls = useFetch(t, () => jsonResponse(429, { detail: "chi-tiet-han-muc-noi-bo" }));

  const result = await runCustomerChat({ question: SAMPLE.question });

  assert.equal(result.status, "error");
  assert.match(result.message, /lượt hỏi/);
  assert.ok(!result.message.includes("chi-tiet-han-muc-noi-bo"));
  assert.deepEqual(calls.map((c) => c.url), ["/api/chat"]);  // không đọc /demo
});

test("(c) 429 có body chưa đọc xong lúc quá hạn: vẫn là hạn mức, không phát lại", async (t) => {
  // thân lỗi không bao giờ xong: quá hạn chờ token đầu không được che mất mã 429
  const calls = useFetch(t, apiAndRecording(() => new Response(new ReadableStream({}), {
    status: 429,
    headers: { "Content-Type": "application/json" },
  })));

  const started = Date.now();
  const result = await runCustomerChat({
    question: SAMPLE.question,
    firstTokenTimeoutMs: 30,
  });

  assert.equal(result.status, "error");
  assert.match(result.message, /lượt hỏi/);
  assert.deepEqual(calls.map((c) => c.url), ["/api/chat"]);  // không đọc /demo
  assert.ok(Date.now() - started < 2000);
});

test("(c) 401 và 403 không phát lại bản ghi", async (t) => {
  let status = 401;
  const calls = useFetch(t, () => jsonResponse(status, { detail: "khong-duoc-phep" }));

  const unauthorized = await runCustomerChat({ question: SAMPLE.question });
  status = 403;
  const forbidden = await runCustomerChat({ question: SAMPLE.question });

  assert.equal(unauthorized.status, "error");
  assert.equal(forbidden.status, "error");
  assert.match(unauthorized.message, /từ chối/);
  assert.deepEqual(calls.map((c) => c.url), ["/api/chat", "/api/chat"]);
});

test("(c) hủy chủ động: cancelled, không phát lại, không đẩy snapshot nữa", async (t) => {
  const snaps = [];
  const calls = useFetch(t, apiAndRecording(() => hangingResponse()));
  const controller = new AbortController();

  const pending = runCustomerChat({
    question: SAMPLE.question,
    signal: controller.signal,
    onSnapshot: (s) => snaps.push(s),
  });
  setTimeout(() => controller.abort(), 15);
  const result = await pending;

  assert.equal(result.status, "cancelled");
  assert.deepEqual(calls.map((c) => c.url), ["/api/chat"]);
  assert.equal(snaps.length, 0);

  // đã hủy trước khi gọi: không request nào được gửi
  const already = await runCustomerChat({ question: SAMPLE.question, signal: AbortSignal.abort() });
  assert.equal(already.status, "cancelled");
  assert.equal(calls.length, 1);
});

test("(c) hủy khi đang tải bản ghi: cancelled, không đẩy snapshot bản ghi", async (t) => {
  const snaps = [];
  let landRecording;
  const recordingPending = new Promise((resolve) => { landRecording = resolve; });
  const calls = useFetch(t, (url) => {
    if (url.startsWith("/demo/")) return recordingPending;  // bản ghi về muộn
    return hangingResponse();
  });
  const controller = new AbortController();

  const pending = runCustomerChat({
    question: SAMPLE.question,
    signal: controller.signal,
    firstTokenTimeoutMs: 20,
    onSnapshot: (s) => snaps.push(s),
  });
  // chờ adapter rơi vào lượt tải bản ghi rồi mới hủy
  const deadline = Date.now() + 2000;
  while (!calls.some((c) => c.url.startsWith("/demo/")) && Date.now() < deadline) {
    await new Promise((r) => setTimeout(r, 5));
  }
  assert.ok(calls.some((c) => c.url.startsWith("/demo/")));
  controller.abort();
  landRecording(new Response(JSON.stringify(SAMPLE_RECORDING), { status: 200 }));
  const result = await pending;

  assert.equal(result.status, "cancelled");
  assert.equal(snaps.length, 0);  // không đẩy 13-14 snapshot của bản ghi sau khi hủy
});

test("bản ghi hỏng ({events:[null]}) trả lỗi tiếng Việt, không ném TypeError", async (t) => {
  useFetch(t, (url) => {
    if (url.startsWith("/demo/")) return jsonResponse(200, { events: [null] });
    return jsonResponse(503, { detail: "loi-noi-bo-tong-hop" });
  });

  const result = await runCustomerChat({ question: SAMPLE.question });

  assert.equal(result.status, "error");
  assert.equal(result.retryable, true);
  assert.match(result.message, /Bạn thử lại/);
  assert.equal(result.snapshot.answer, "");
});

test("(d) lỗi sau khi đã có chữ: giữ phần đã nhận, không trộn bản ghi", async (t) => {
  const calls = useFetch(t, apiAndRecording(() => brokenStreamResponse([
    ["token", { text: "Phần trả lời đã nhận " }],
  ], "mạng đứt tổng hợp")));

  const result = await runCustomerChat({ question: SAMPLE.question });

  assert.equal(result.status, "error");
  assert.equal(result.snapshot.answer, "Phần trả lời đã nhận ");
  assert.ok(!result.snapshot.answer.includes(RECORDED_ANSWER.slice(0, 20)));
  assert.deepEqual(calls.map((c) => c.url), ["/api/chat"]);  // không đọc /demo
  assert.ok(!result.message.includes("mạng đứt"));
});

test("câu hỏi rỗng trả lỗi ngay, không gọi mạng", async (t) => {
  const calls = useFetch(t, () => jsonResponse(200, {}));

  const result = await runCustomerChat({ question: "   " });

  assert.equal(result.status, "error");
  assert.equal(result.retryable, false);
  assert.deepEqual(calls, []);
});

test("(e) apiFetch mặc định vẫn mang danh tính đăng nhập; anonymous thì không", async (t) => {
  const calls = useFetch(t, () => jsonResponse(200, { ok: true }));

  const res = await apiFetch("/api/echo", { method: "POST" });
  assert.equal(res.status, 200);
  assert.equal(calls[0].url, "/api/echo");
  const headers = new Headers(calls[0].init.headers);
  assert.equal(headers.get("authorization"), `Bearer ${TOKEN_FAKE}`);
  assert.equal(headers.get("x-client-id"), CLIENT_FAKE);
  assert.equal(calls[0].init.credentials, undefined);

  await apiFetch("/api/echo", {}, { anonymous: true });
  const anonymous = new Headers(calls[1].init.headers);
  assert.equal(anonymous.get("authorization"), null);
  assert.equal(anonymous.get("x-client-id"), CLIENT_FAKE);
  assert.equal(calls[1].init.credentials, "omit");

  // bên gọi tự truyền Authorization cũng bị bỏ: khách công khai không mang token
  await apiFetch(
    "/api/echo",
    { headers: { Authorization: `Bearer ${TOKEN_FAKE}`, "X-Client-Id": CLIENT_FAKE } },
    { anonymous: true },
  );
  const stripped = new Headers(calls[2].init.headers);
  assert.equal(stripped.get("authorization"), null);
  assert.equal(stripped.get("x-client-id"), CLIENT_FAKE);
});

/* --- Hồi quy sau khi Reviewer chặn (review-UI-003b1-2) ------------------------- */

test("hồi quy: token chỉ có khoảng trắng không tính là nội dung, no-LLM vẫn phát lại bản ghi", async (t) => {
  const calls = useFetch(t, apiAndRecording(() => sseResponse([
    ["token", { text: "   " }],  // khoảng trắng: không phải nội dung
    ["token", { text: "Chưa cấu hình nhà cung cấp LLM" }],  // no-LLM: vẫn còn đường lui
  ])));

  const result = await runCustomerChat({ question: SAMPLE.question });

  assert.equal(result.status, "recording");
  assert.equal(result.caseId, SAMPLE.id);
  assert.equal(result.snapshot.source, "recording");
  assert.equal(result.snapshot.answer, RECORDED_ANSWER);
  assert.ok(!result.snapshot.answer.includes("Chưa cấu hình"));  // không lộ thông báo nội bộ
  assert.deepEqual(calls.map((c) => c.url), ["/api/chat", `/demo/${SAMPLE.id}.json`]);
});

test("hồi quy: bản ghi có token rồi error trả error, không nhận là recording", async (t) => {
  const brokenRecording = {
    events: [
      { event: "token", data: { text: "Câu trả lời tổng hợp." } },
      { event: "error", data: { message: "loi-noi-bo-tong-hop" } },
      { event: "done", data: {} },
    ],
  };
  const calls = useFetch(t, (url) => (url.startsWith("/demo/")
    ? jsonResponse(200, brokenRecording)
    : jsonResponse(503, { detail: "loi-noi-bo-tong-hop" })));

  const result = await runCustomerChat({ question: SAMPLE.question });

  assert.equal(result.status, "error");
  assert.equal(result.retryable, true);
  assert.equal(result.snapshot.answer, "");  // không dùng bản ghi hỏng
  assert.ok(!JSON.stringify(result).includes("loi-noi-bo-tong-hop"));
  assert.deepEqual(calls.map((c) => c.url), ["/api/chat", `/demo/${SAMPLE.id}.json`]);
});

test("hồi quy: bản ghi có token nhưng thiếu done trả error, không nhận là recording", async (t) => {
  const truncatedRecording = {
    events: [{ event: "token", data: { text: "Câu trả lời tổng hợp." } }],
  };
  useFetch(t, (url) => (url.startsWith("/demo/")
    ? jsonResponse(200, truncatedRecording)
    : jsonResponse(503, { detail: "loi-noi-bo-tong-hop" })));

  const result = await runCustomerChat({ question: SAMPLE.question });

  assert.equal(result.status, "error");
  assert.equal(result.retryable, true);
  assert.equal(result.snapshot.answer, "");
});

test("hồi quy: live có token rồi đóng thiếu done trả error, không phát lại, không cấp thread", async (t) => {
  const calls = useFetch(t, apiAndRecording(() => sseResponse([
    ["start", { thread_id: "thread-tong-hop-1" }],
    ["token", { text: "Phần trả lời đã nhận " }],
  ])));  // luồng đóng bình thường nhưng không có done

  const result = await runCustomerChat({ question: SAMPLE.question });

  assert.equal(result.status, "error");
  assert.equal(result.retryable, true);
  assert.equal(result.snapshot.answer, "Phần trả lời đã nhận ");  // giữ phần đã nhận
  assert.equal("threadId" in result, false);  // lượt tiếp theo không được dùng thread dở
  assert.deepEqual(calls.map((c) => c.url), ["/api/chat"]);  // không đọc /demo
});

test("hồi quy: đường mặc định vẫn giữ detail của HTTP 429 tới sau mốc 3 giây của đường khách", async (t) => {
  t.mock.timers.enable({ apis: ["setTimeout"] });
  t.after(() => t.mock.timers.reset());
  useFetch(t, () => delayedJsonResponse(429, { detail: "chi-tiet-han-muc" }, 3200));

  // đường cũ (người dùng đăng nhập): chờ trọn thân lỗi, detail tới muộn vẫn được giữ
  const signedIn = streamChat("", { message: "x" }, () => {});
  await new Promise((r) => setImmediate(r));
  t.mock.timers.tick(3200);
  const late = await signedIn.then(() => null, (e) => e);
  assert.ok(late instanceof Error);
  assert.equal(late.status, 429);
  assert.equal(late.message, "chi-tiet-han-muc");

  // cùng phản hồi trên đường khách công khai: quá hạn chờ thì chỉ còn mã HTTP
  const anonymous = streamChat("", { message: "x" }, () => {}, undefined, { anonymous: true });
  await new Promise((r) => setImmediate(r));
  t.mock.timers.tick(3000);
  const cut = await anonymous.then(() => null, (e) => e);
  assert.ok(cut instanceof Error);
  assert.equal(cut.status, 429);
  assert.match(cut.message, /Chat request failed: 429/);
  t.mock.timers.tick(400);  // thân lỗi muộn kết thúc, không để treo
});
