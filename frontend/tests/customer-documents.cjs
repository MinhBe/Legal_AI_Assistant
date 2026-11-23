/* Test tầng dữ liệu tài liệu của workspace Khách (UI-003b5).

Không mạng, không dependency mới. Module TS được nạp bằng typescript.transpileModule
giống `customer-chat.cjs` (alias "@/..." trỏ vào frontend/), nên đường đi là
adapter -> lib/api.ts -> fetch, không có tầng giả nào chen giữa.

Fixture ở đây là tổng hợp (nhãn "(QA)", mã giả) và chính là dữ liệu mà chế độ
`--serve` phát lại cho Reviewer:

    node tests/customer-documents.cjs --serve      # stub tại http://localhost:3101

Stub chỉ trả dữ liệu tổng hợp; nó không chứng minh nội dung luật hay máy chủ thật.
*/

const test = require("node:test");
const assert = require("node:assert/strict");
const fs = require("node:fs");
const path = require("node:path");
const http = require("node:http");
const Module = require("node:module");
const ts = require("typescript");

const ROOT = path.resolve(__dirname, "..");
/* Chế độ `--serve` chỉ dựng stub cho Reviewer, không chạy test (stub phải sống tới khi
   Ctrl+C); chạy test thì không mở cổng. */
const SERVE = process.argv.includes("--serve");
const check = SERVE ? () => {} : test;
const CLIENT_FAKE = "ma-khach-gia-lap-tong-hop";
const TOKEN_FAKE = "token-dang-nhap-gia-lap-tong-hop";

// --- nạp TS trong Node: "@/..." -> frontend/, .ts -> CommonJS ---
const resolveFilename = Module._resolveFilename;
Module._resolveFilename = function (request, parent, ...rest) {
  const target =
    typeof request === "string" && request.startsWith("@/")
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

// phiên đăng nhập giả: nếu lớp data đọc token thì request sẽ mang bearer
globalThis.localStorage = {
  store: new Map([
    ["lawvn_token", TOKEN_FAKE],
    ["lawvn_client_id", CLIENT_FAKE],
  ]),
  getItem(key) {
    return this.store.has(key) ? this.store.get(key) : null;
  },
  setItem(key, value) {
    this.store.set(key, String(value));
  },
  removeItem(key) {
    this.store.delete(key);
  },
};

process.env.NEXT_PUBLIC_API_BASE_URL = "";

// đếm lời gọi mạng phát sinh ngay lúc nạp module: lớp data phải không có side effect
const bootCalls = [];
const bootFetch = globalThis.fetch;
globalThis.fetch = (url, init) => {
  bootCalls.push(String(url));
  return bootFetch(url, init);
};
const docs = require(path.join(ROOT, "lib/data/customerDocuments.ts"));
globalThis.fetch = bootFetch;

// ---------------------------------------------------------------- fixture tổng hợp

const TEMPLATE_LOCKED_ID = "mau-hop-dong-thu-viec-qa";
const TEMPLATE_OTHER_ID = "mau-phu-luc-qa";
const TEMPLATE_DRAFT_ID = "mau-con-nhap-qa";

const TEMPLATE_LIST = {
  templates: [
    {
      id: TEMPLATE_LOCKED_ID,
      name: "Mẫu hợp đồng thử việc (QA)",
      status: "locked",
      locked_version: 2,
      internal_note: "ghi-chu-noi-bo-khong-duoc-hien",
    },
    {
      id: TEMPLATE_OTHER_ID,
      name: "Mẫu phụ lục (QA)",
      status: "locked",
      locked_version: 1,
    },
    {
      id: TEMPLATE_DRAFT_ID,
      name: "Mẫu còn nháp (QA)",
      status: "draft",
      locked_version: null,
    },
  ],
};

const TEMPLATE_DETAIL = {
  id: TEMPLATE_LOCKED_ID,
  name: "Mẫu hợp đồng thử việc (QA)",
  locked_version: 2,
  versions: [
    {
      version: 1,
      locked: true,
      fields: [
        { name: "truong_phien_ban_cu", label: "Trường của bản cũ (QA)", type: "text" },
      ],
    },
    {
      version: 2,
      locked: true,
      fields: [
        {
          name: "ten_nguoi_lao_dong",
          label: "Tên người lao động (QA)",
          type: "text",
          required: true,
        },
        { name: "luong", label: "Lương (QA)", type: "money", required: true },
        { name: "ngay_bat_dau", label: "Ngày bắt đầu (QA)", type: "date" },
        { name: "ghi_chu", label: "Ghi chú (QA)", type: "long_text" },
      ],
    },
  ],
};

const GENERATED_TEXT = "HỢP ĐỒNG THỬ VIỆC (QA)\nBên A: Công ty tổng hợp\nBên B: Nguyễn Văn Tổng Hợp";
const GENERATED_BASIS = [
  { node_id: "node-qa-1", display: "Điều 25 Bộ luật Lao động (QA)" },
];

/* Mọi mục đã khóa trong TEMPLATE_LIST đều mở được: danh sách và chi tiết khớp nhau. */
const TEMPLATE_OTHER_DETAIL = {
  id: TEMPLATE_OTHER_ID,
  name: "Mẫu phụ lục (QA)",
  locked_version: 1,
  versions: [
    {
      version: 1,
      locked: true,
      fields: [
        {
          name: "noi_dung_phu_luc",
          label: "Nội dung phụ lục (QA)",
          type: "long_text",
          required: true,
        },
      ],
    },
  ],
};

const TEMPLATE_DETAILS = {
  [TEMPLATE_LOCKED_ID]: TEMPLATE_DETAIL,
  [TEMPLATE_OTHER_ID]: TEMPLATE_OTHER_DETAIL,
};

const REVIEW_FINDINGS = [
  {
    rule: "thu_viec_qua_han_qa",
    severity: "high",
    clause: 3,
    message: "Thời hạn thử việc vượt mức (QA).",
    suggestion: "Rút thời hạn thử việc về mức luật cho phép (QA).",
    quote: "Thời gian thử việc là 90 ngày (QA).",
    basis: [{ node_id: "node-qa-2", display: "Điều 25 khoản 1 (QA)" }],
  },
  {
    rule: "thieu_ngay_hieu_luc_qa",
    severity: "low",
    clause: null,
    message: "Hợp đồng chưa ghi ngày có hiệu lực (QA).",
    suggestion: "Bổ sung ngày có hiệu lực (QA).",
    quote: "",
    basis: [],
  },
];

const REVIEW_BODY = {
  as_of: "2025-01-01",
  clauses: 4,
  verdict: "risky",
  counts: { high: 1, medium: 0, low: 1 },
  findings: REVIEW_FINDINGS,
  facts: { thu_viec_days: 90 },
  note: "Kết quả tổng hợp cho QA (QA).",
};

function jsonResponse(status, payload) {
  return new Response(JSON.stringify(payload), {
    status,
    headers: { "Content-Type": "application/json" },
  });
}

/* Bộ xử lý dùng chung cho fetch giả và stub HTTP của `--serve`. */
function stubHandle({ method, url, body }) {
  const target = new URL(url, "http://stub.local");
  const route = target.pathname;

  if (method === "GET" && route === "/api/docgen/templates") {
    if (target.searchParams.get("status") !== "locked") {
      return { status: 400, payload: { detail: "tham-so-status-khong-hop-le" } };
    }
    return { status: 200, payload: TEMPLATE_LIST };
  }
  const detail = route.match(/^\/api\/docgen\/templates\/([^/]+)$/);
  if (method === "GET" && detail) {
    const found = TEMPLATE_DETAILS[decodeURIComponent(detail[1])];
    return found
      ? { status: 200, payload: found }
      : { status: 404, payload: { detail: "khong-tim-thay-mau" } };
  }
  const generateRoute = route.match(/^\/api\/docgen\/templates\/([^/]+)\/generate$/);
  if (method === "POST" && generateRoute && decodeURIComponent(generateRoute[1]) === TEMPLATE_OTHER_ID) {
    const values = (body && body.values) || {};
    if (body && body.version !== 1) {
      return { status: 409, payload: { detail: "phien-ban-khong-khop-ban-da-khoa" } };
    }
    if (!String(values.noi_dung_phu_luc || "").trim()) {
      return {
        status: 200,
        payload: { ok: false, text: "", errors: ["Thiếu Nội dung phụ lục (QA)"], basis: [] },
      };
    }
    return {
      status: 200,
      payload: {
        ok: true,
        text: "PHỤ LỤC HỢP ĐỒNG (QA)\nNội dung: bản tổng hợp",
        version: 1,
        basis: [],
        as_of: "2025-01-01",
      },
    };
  }
  if (method === "POST" && route === `/api/docgen/templates/${TEMPLATE_LOCKED_ID}/generate`) {
    const values = (body && body.values) || {};
    const missing = ["ten_nguoi_lao_dong", "luong"].filter(
      (name) => !String(values[name] || "").trim(),
    );
    if (body && body.version !== 2) {
      return { status: 409, payload: { detail: "phien-ban-khong-khop-ban-da-khoa" } };
    }
    if (missing.length > 0) {
      return {
        status: 200,
        payload: { ok: false, text: "", errors: ["Thiếu Tên người lao động (QA)"], basis: [] },
      };
    }
    return {
      status: 200,
      payload: {
        ok: true,
        text: GENERATED_TEXT,
        version: 2,
        basis: GENERATED_BASIS,
        as_of: "2025-01-01",
      },
    };
  }
  if (method === "POST" && route === "/api/contract/review") {
    return { status: 200, payload: REVIEW_BODY };
  }
  return { status: 404, payload: { detail: "tuyen-duong-khong-co-trong-stub" } };
}

/* Gắn fetch giả cho một test; trả mảng lời gọi (url + init) để kiểm đường dẫn và body. */
function useFetch(t, impl) {
  const calls = [];
  const previous = globalThis.fetch;
  globalThis.fetch = (url, init = {}) => {
    const landed = { url: String(url), init };
    calls.push(landed);
    return Promise.resolve(impl(landed));
  };
  t.after(() => {
    globalThis.fetch = previous;
  });
  return calls;
}

function stubFetch(landed) {
  const method = (landed.init.method || "GET").toUpperCase();
  const raw = landed.init.body;
  const body = typeof raw === "string" ? JSON.parse(raw) : null;
  const { status, payload } = stubHandle({ method, url: landed.url, body });
  return jsonResponse(status, payload);
}

function assertAnonymous(call) {
  const headers = new Headers(call.init.headers);
  assert.equal(headers.get("authorization"), null);
  assert.equal(headers.get("x-client-id"), CLIENT_FAKE);
  assert.equal(call.init.credentials, "omit");
}

// ---------------------------------------------------------------- test

check("nạp module không gọi mạng", () => {
  assert.deepEqual(bootCalls, []);
});

check("danh sách mẫu: chỉ mục đã khóa, bỏ bản nháp và không lộ ghi chú nội bộ", async (t) => {
  const calls = useFetch(t, stubFetch);

  const result = await docs.listLockedTemplates();

  assert.equal(result.status, "ok");
  assert.deepEqual(result.data, [
    { id: TEMPLATE_LOCKED_ID, name: "Mẫu hợp đồng thử việc (QA)", version: 2 },
    { id: TEMPLATE_OTHER_ID, name: "Mẫu phụ lục (QA)", version: 1 },
  ]);
  assert.equal(calls.length, 1);
  assert.equal(calls[0].url, "/api/docgen/templates?status=locked");
  assertAnonymous(calls[0]);

  const serialized = JSON.stringify(result.data);
  assert.ok(!serialized.includes("internal_note"));
  assert.ok(!serialized.includes("ghi-chu-noi-bo"));
  assert.ok(!serialized.includes(TEMPLATE_DRAFT_ID));
});

check("chi tiết mẫu: lấy đúng phiên bản locked_version, không lấy bản cũ", async (t) => {
  const calls = useFetch(t, stubFetch);

  const result = await docs.loadLockedTemplate(TEMPLATE_LOCKED_ID);

  assert.equal(result.status, "ok");
  assert.equal(result.data.version, 2);
  assert.deepEqual(
    result.data.fields.map((f) => f.name),
    ["ten_nguoi_lao_dong", "luong", "ngay_bat_dau", "ghi_chu"],
  );
  assert.equal(result.data.fields[1].type, "money");
  assert.equal(result.data.fields[1].required, true);
  assert.equal(result.data.fields[2].required, false);
  assert.equal(result.data.fields[3].type, "long_text");
  assert.ok(!JSON.stringify(result.data).includes("truong_phien_ban_cu"));
  assert.equal(calls[0].url, `/api/docgen/templates/${TEMPLATE_LOCKED_ID}`);
  assertAnonymous(calls[0]);
});

check("chi tiết mẫu: mọi mục đã khóa trong danh sách đều mở được, không 404", async (t) => {
  useFetch(t, stubFetch);

  const list = await docs.listLockedTemplates();
  assert.equal(list.status, "ok");
  assert.ok(list.data.length > 1);

  for (const summary of list.data) {
    const detail = await docs.loadLockedTemplate(summary.id);
    assert.equal(detail.status, "ok", `mục ${summary.id} phải mở được`);
    assert.equal(detail.data.version, summary.version);
    assert.ok(detail.data.fields.length > 0);
  }
});

check("chi tiết mẫu không có phiên bản khóa: báo lỗi, không bịa mẫu", async (t) => {
  useFetch(t, () =>
    jsonResponse(200, {
      ...TEMPLATE_DETAIL,
      locked_version: null,
      versions: [{ version: 3, locked: false, fields: [] }],
    }),
  );

  const result = await docs.loadLockedTemplate(TEMPLATE_LOCKED_ID);

  assert.equal(result.status, "error");
  assert.match(result.message, /chưa có phiên bản đã khóa/);
});

check("chi tiết mẫu: phiên bản đúng số nhưng chưa khóa cũng bị từ chối", async (t) => {
  useFetch(t, () =>
    jsonResponse(200, {
      ...TEMPLATE_DETAIL,
      versions: [{ version: 2, locked: false, fields: [] }],
    }),
  );

  const result = await docs.loadLockedTemplate(TEMPLATE_LOCKED_ID);

  assert.equal(result.status, "error");
  assert.match(result.message, /chưa có phiên bản đã khóa/);
});

check("soạn từ mẫu: gửi values + version khóa, trả văn bản và căn cứ thật", async (t) => {
  const calls = useFetch(t, stubFetch);
  const values = {
    ten_nguoi_lao_dong: "Nguyễn Văn Tổng Hợp",
    luong: "10000000",
    ngay_bat_dau: "2025-02-01",
    ghi_chu: "Bản tổng hợp (QA)",
  };

  const result = await docs.generateFromTemplate({
    templateId: TEMPLATE_LOCKED_ID,
    version: 2,
    values,
  });

  assert.equal(result.status, "ok");
  assert.equal(result.data.text, GENERATED_TEXT);
  assert.equal(result.data.version, 2);
  assert.deepEqual(result.data.basis, [
    { node_id: "node-qa-1", display: "Điều 25 Bộ luật Lao động (QA)", label: "Điều 25 Bộ luật Lao động (QA)" },
  ]);

  assert.equal(calls[0].url, `/api/docgen/templates/${TEMPLATE_LOCKED_ID}/generate`);
  assert.equal(calls[0].init.method, "POST");
  assertAnonymous(calls[0]);
  const body = JSON.parse(calls[0].init.body);
  assert.deepEqual(body.values, values);
  assert.equal(body.version, 2);
});

check("soạn từ mẫu: ok:false chỉ trả lỗi trường, không có bản nháp để ghi đè", async (t) => {
  const calls = useFetch(t, stubFetch);

  const result = await docs.generateFromTemplate({
    templateId: TEMPLATE_LOCKED_ID,
    version: 2,
    values: { luong: "10000000" },
  });

  assert.equal(result.status, "error");
  assert.equal("data" in result, false);
  assert.deepEqual(result.fieldErrors, ["Thiếu Tên người lao động (QA)"]);
  assert.match(result.message, /Chưa soạn được từ mẫu/);
  assert.ok(!JSON.stringify(result).includes(GENERATED_TEXT));
  assert.equal(calls.length, 1);
});

check("soạn từ mẫu: 503 báo lỗi thử lại, không sinh văn bản giả", async (t) => {
  useFetch(t, () => jsonResponse(503, { detail: "stack-loi-noi-bo-khong-duoc-lo" }));

  const result = await docs.generateFromTemplate({
    templateId: TEMPLATE_LOCKED_ID,
    version: 2,
    values: { ten_nguoi_lao_dong: "Nguyễn Văn Tổng Hợp", luong: "10000000" },
  });

  assert.equal(result.status, "error");
  assert.equal(result.retryable, true);
  assert.match(result.message, /thử lại/);
  assert.ok(!result.message.includes("stack-loi-noi-bo"));
  assert.equal("data" in result, false);
});

check("danh sách rỗng: ok với mảng rỗng, không bịa mẫu", async (t) => {
  useFetch(t, () => jsonResponse(200, { templates: [] }));

  const result = await docs.listLockedTemplates();

  assert.equal(result.status, "ok");
  assert.deepEqual(result.data, []);
});

check("mất mạng và hủy: phân biệt lỗi thử lại với cancelled", async (t) => {
  useFetch(t, () => Promise.reject(new TypeError("Failed to fetch")));
  const offline = await docs.listLockedTemplates();
  assert.equal(offline.status, "error");
  assert.equal(offline.retryable, true);

  useFetch(t, () => {
    const error = new Error("aborted");
    error.name = "AbortError";
    return Promise.reject(error);
  });
  const aborted = await docs.listLockedTemplates(new AbortController().signal);
  assert.equal(aborted.status, "cancelled");
});

check("rà hợp đồng: gửi text + as_of, chuyển tiếp phát hiện và căn cứ", async (t) => {
  const calls = useFetch(t, stubFetch);
  const text =
    "Điều 3. Thời gian thử việc là 90 ngày đối với vị trí không yêu cầu tay nghề (QA).";

  const result = await docs.reviewContract({ text, asOf: "2025-01-01" });

  assert.equal(result.status, "ok");
  assert.equal(result.data.verdict, "risky");
  assert.deepEqual(result.data.counts, { high: 1, medium: 0, low: 1 });
  assert.equal(result.data.asOf, "2025-01-01");
  assert.equal(result.data.note, "Kết quả tổng hợp cho QA (QA).");
  assert.equal(result.data.findings.length, 2);
  assert.deepEqual(result.data.findings[0], {
    rule: "thu_viec_qua_han_qa",
    severity: "high",
    clause: 3,
    message: "Thời hạn thử việc vượt mức (QA).",
    suggestion: "Rút thời hạn thử việc về mức luật cho phép (QA).",
    quote: "Thời gian thử việc là 90 ngày (QA).",
    basis: [
      { node_id: "node-qa-2", display: "Điều 25 khoản 1 (QA)", label: "Điều 25 khoản 1 (QA)" },
    ],
  });
  assert.equal(result.data.findings[1].clause, null);
  assert.deepEqual(result.data.findings[1].basis, []);

  assert.equal(calls[0].url, "/api/contract/review");
  assert.equal(calls[0].init.method, "POST");
  assertAnonymous(calls[0]);
  const body = JSON.parse(calls[0].init.body);
  assert.equal(body.text, text);
  assert.equal(body.as_of, "2025-01-01");
});

check("rà hợp đồng: as_of trống gửi null; quá ngắn/quá dài không gọi mạng", async (t) => {
  const calls = useFetch(t, stubFetch);

  await docs.reviewContract({ text: "Hợp đồng ngắn (QA) chưa đủ 20 ký tự?", asOf: null });
  assert.equal(JSON.parse(calls.at(-1).init.body).as_of, null);

  const short = await docs.reviewContract({ text: "quá ngắn", asOf: null });
  assert.equal(short.status, "error");
  assert.match(short.message, /ít nhất 20 ký tự/);

  const long = await docs.reviewContract({ text: "x".repeat(60_001), asOf: null });
  assert.equal(long.status, "error");
  assert.match(long.message, /60\.000/);

  assert.equal(calls.length, 1); // chỉ lời gọi hợp lệ ở trên
});

check("rà hợp đồng: 429 báo hạn mức, không lộ chi tiết nội bộ", async (t) => {
  useFetch(t, () => jsonResponse(429, { detail: "chi-tiet-han-muc-noi-bo" }));

  const result = await docs.reviewContract({
    text: "Điều 1. Nội dung tổng hợp đủ dài để gửi rà soát (QA).",
    asOf: null,
  });

  assert.equal(result.status, "error");
  assert.match(result.message, /lượt gọi/);
  assert.ok(!result.message.includes("chi-tiet-han-muc-noi-bo"));
});

check("rà hợp đồng: phản hồi thiếu verdict/findings coi là lỗi, không tự kết luận", async (t) => {
  useFetch(t, () => jsonResponse(200, { as_of: "2025-01-01", note: "thiếu trường" }));

  const result = await docs.reviewContract({
    text: "Điều 1. Nội dung tổng hợp đủ dài để gửi rà soát (QA).",
    asOf: null,
  });

  assert.equal(result.status, "error");
  assert.equal("data" in result, false);
});

// ------------------------------------------------- hồi quy UI-003b5 vòng 2 (nút soạn)

/* Hồi quy lỗi Reviewer nêu: đang "Tải lại mẫu" mà bấm "Soạn từ mẫu" thì request danh
   sách bị hủy nhưng nút tải không được trả về nghỉ, kẹt ở "Đang tải mẫu…". Hành vi
   đúng: trong lúc tải mẫu còn chờ thì nút soạn bị chặn (chuột và bàn phím) và không có
   POST. Quyết định đó nằm ở `canGenerateFromTemplate` — một hàm thuần mà component dùng
   cho cả `disabled` lẫn cửa chặn trước khi gọi generate, nên test được ở Node. */
check("hồi quy: chỉ soạn được khi có mẫu khóa và không lần tải mẫu nào đang chờ", () => {
  const ready = {
    hasTemplate: true,
    listLoading: false,
    detailLoading: false,
    generating: false,
  };

  assert.equal(docs.canGenerateFromTemplate(ready), true);
  for (const key of ["listLoading", "detailLoading", "generating"]) {
    assert.equal(
      docs.canGenerateFromTemplate({ ...ready, [key]: true }),
      false,
      `${key} đang chờ thì phải chặn soạn`,
    );
  }
  assert.equal(docs.canGenerateFromTemplate({ ...ready, hasTemplate: false }), false);
  // Tải lại danh sách + đang mở chi tiết cùng lúc vẫn bị chặn.
  assert.equal(
    docs.canGenerateFromTemplate({ ...ready, listLoading: true, detailLoading: true }),
    false,
  );
  // Tải xong (mọi trạng thái về nghỉ) thì nút soạn hoạt động lại.
  assert.equal(docs.canGenerateFromTemplate({ ...ready }), true);
});

check("hồi quy: component chặn soạn bằng đúng quyết định của nút, không tự hủy tải mẫu", () => {
  const source = fs.readFileSync(
    path.join(ROOT, "components/workspace/customer/CustomerDocuments.tsx"),
    "utf8",
  );

  /* Nút dùng `canGenerate` cho `disabled` (chặn cả bàn phím) ... */
  assert.match(source, /disabled=\{!canGenerate\}/);
  /* ... và hàm soạn chặn lại bằng cùng giá trị, trước khi gọi máy chủ. */
  assert.match(source, /if \(!template \|\| !canGenerate \|\| busyRef\.current\) return;/);

  /* Đường gây kẹt cũ: generate tự gọi `abortRef.current?.abort()` nên hủy lời gọi tải
     danh sách mà không trả `listState` về nghỉ. Chỉ `cancelPending` mới được hủy request. */
  const start = source.indexOf("const generate = useCallback");
  const end = source.indexOf("const importFile = useCallback");
  assert.ok(start > 0 && end > start, "phải tìm thấy thân hàm generate");
  const generateBody = source.slice(start, end);
  assert.ok(
    !/abortRef\.current\?\.abort\(\)/.test(generateBody),
    "generate không được hủy lời gọi tải mẫu (gây kẹt nút tải)",
  );
  assert.match(generateBody, /generateFromTemplate\(/);
});

// ---------------------------------------------------------------- stub cho Reviewer

const STUB_PORT = 3101;

function serve() {
  const server = http.createServer((req, res) => {
    let raw = "";
    req.on("data", (chunk) => {
      raw += chunk;
    });
    req.on("end", () => {
      let body = null;
      try {
        body = raw ? JSON.parse(raw) : null;
      } catch {
        body = null;
      }
      const { status, payload } = stubHandle({
        method: (req.method || "GET").toUpperCase(),
        url: req.url || "/",
        body,
      });
      /* Nhãn QA để không ai nhầm stub với máy chủ thật. */
      res.writeHead(status, {
        "Content-Type": "application/json; charset=utf-8",
        "X-Stub": "customer-documents-qa",
      });
      res.end(JSON.stringify(payload));
    });
  });
  server.listen(STUB_PORT, "127.0.0.1", () => {
    process.stdout.write(
      `Stub QA (dữ liệu tổng hợp) tại http://localhost:${STUB_PORT}\n` +
        "Chạy kèm: API_INTERNAL_URL=http://localhost:3101 npx --no-install next dev -p 3100\n" +
        "Ctrl+C để tắt.\n",
    );
  });
  return server;
}

if (SERVE) {
  serve();
}
