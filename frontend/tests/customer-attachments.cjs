/* Test bộ lọc/nhận tệp của composer Khách (UI-003b4).

Không mạng, không dependency mới. Module TSX được nạp bằng typescript.transpileModule
giống `customer-chat.cjs` (alias "@/..." trỏ vào frontend/), nên đây là chính các hàm
mà component dùng cho cả picker lẫn kéo-thả, không phải bản sao logic.

Tệp trong test là tổng hợp (name/type), chỉ đủ để đi qua nhánh quyết định:
đúng loại, sai loại, MIME rỗng nhưng đuôi hợp lệ, và vượt giới hạn 8 tệp.
*/

const test = require("node:test");
const assert = require("node:assert/strict");
const fs = require("node:fs");
const path = require("node:path");
const Module = require("node:module");
const ts = require("typescript");

const ROOT = path.resolve(__dirname, "..");
const MODULE_PATH = path.join(
  ROOT,
  "components/workspace/customer/ComposerAttachments.tsx",
);

// --- nạp TS/TSX trong Node: "@/..." -> frontend/ ---
const resolveFilename = Module._resolveFilename;
Module._resolveFilename = function (request, parent, ...rest) {
  const target =
    typeof request === "string" && request.startsWith("@/")
      ? path.join(ROOT, request.slice(2))
      : request;
  return resolveFilename.call(this, target, parent, ...rest);
};

function compileModule(mod, filename) {
  const source = fs.readFileSync(filename, "utf8");
  const { outputText } = ts.transpileModule(source, {
    fileName: filename,
    compilerOptions: {
      module: ts.ModuleKind.CommonJS,
      target: ts.ScriptTarget.ES2020,
      esModuleInterop: true,
      resolveJsonModule: true,
      jsx: ts.JsxEmit.ReactJSX,
    },
  });
  mod._compile(outputText, filename);
}

require.extensions[".ts"] = compileModule;
require.extensions[".tsx"] = compileModule;

// đếm lời gọi mạng phát sinh ngay lúc nạp module: composer phải không có side effect
const bootCalls = [];
const bootFetch = globalThis.fetch;
globalThis.fetch = (url, init) => {
  bootCalls.push(String(url));
  return bootFetch(url, init);
};
const attachments = require(MODULE_PATH);
globalThis.fetch = bootFetch;

const {
  ATTACHMENT_ACCEPT,
  MAX_ATTACHMENTS,
  hasFilePayload,
  isAcceptedAttachment,
  isAttachmentAudio,
  planAttachmentAdd,
} = attachments;

/* Tệp giả: chỉ `name`/`type` như `File` mà component đọc. */
function file(name, type) {
  return { name, type };
}

function accepted(file_) {
  return isAcceptedAttachment(file_);
}

test("accept và giới hạn khớp V5.5", () => {
  assert.equal(
    ATTACHMENT_ACCEPT,
    ".pdf,.doc,.docx,.txt,.md,.mp3,.m4a,.wav,.ogg,.webm,.mp4,image/*,audio/*",
  );
  assert.equal(MAX_ATTACHMENTS, 8);
});

test("nhận tệp đúng loại theo MIME hoặc theo đuôi", () => {
  const valid = [
    file("hop-dong.pdf", "application/pdf"),
    file("hop-dong.doc", "application/msword"),
    file("hop-dong.docx", "application/vnd.openxmlformats-officedocument.wordprocessingml.document"),
    file("ghi-chu.txt", "text/plain"),
    file("ghi-chu.md", "text/markdown"),
    file("anh.png", "image/png"),
    file("anh.jpg", "image/jpeg"),
    file("bien-ban.wav", "audio/wav"),
    file("bien-ban.mp3", "audio/mpeg"),
    file("bien-ban.m4a", "audio/x-m4a"),
    file("clip.mp4", "video/mp4"),
  ];

  for (const f of valid) {
    assert.equal(accepted(f), true, `phải nhận ${f.name} (${f.type})`);
  }

  const plan = planAttachmentAdd(0, valid);
  assert.equal(plan.accepted.length, MAX_ATTACHMENTS);
  assert.equal(plan.rejected, 0);
  assert.equal(plan.limitReached, true); // 11 tệp > 8
});

test("bỏ tệp sai loại, kể cả khi MIME khai là octet-stream", () => {
  const invalid = [
    file("setup.exe", "application/x-msdownload"),
    file("du-lieu.zip", "application/zip"),
    file("trang.html", "text/html"),
    file("bang.csv", "text/csv"),
    file("tai-lieu.exe", "application/octet-stream"),
    file("khong-duoi", ""),
    file("khong-duoi", "application/json"),
  ];

  for (const f of invalid) {
    assert.equal(accepted(f), false, `phải bỏ ${f.name} (${f.type})`);
  }

  const plan = planAttachmentAdd(0, invalid);
  assert.equal(plan.accepted.length, 0);
  assert.equal(plan.rejected, invalid.length);
  assert.equal(plan.limitReached, false);
});

test("MIME rỗng nhưng đuôi hợp lệ vẫn nhận; đuôi viết hoa cũng nhận", () => {
  const validNoMime = [
    file("bien-ban.wav", ""),
    file("hop-dong.pdf", ""),
    file("ghi-chu.txt", ""),
    file("clip.mp4", ""),
    file("bien-ban.webm", ""),
    file("HOP-DONG.PDF", ""),
  ];

  for (const f of validNoMime) {
    assert.equal(accepted(f), true, `phải nhận ${f.name} khi MIME rỗng`);
  }

  // Audio phát được bằng object URL cục bộ: nhận cả khi MIME rỗng mà đuôi là audio.
  assert.equal(isAttachmentAudio(file("bien-ban.wav", "")), true);
  assert.equal(isAttachmentAudio(file("bien-ban.m4a", "")), true);
  assert.equal(isAttachmentAudio(file("hop-dong.pdf", "")), false);
  assert.equal(isAttachmentAudio(file("clip.mp4", "")), false);
  assert.equal(isAttachmentAudio(file("bien-ban.wav", "audio/wav")), true);

  // Ảnh không có đuôi trong `accept` (chỉ có `image/*`): nhận theo MIME, không đoán đuôi.
  assert.equal(accepted(file("Anh.PNG", "image/png")), true);
  assert.equal(accepted(file("Anh.PNG", "")), false);

  const plan = planAttachmentAdd(0, validNoMime);
  assert.equal(plan.accepted.length, validNoMime.length);
  assert.equal(plan.rejected, 0);
  assert.equal(plan.limitReached, false);
});

test("giữ đúng trần 8 tệp khi đã có tệp trong composer", () => {
  const valid = (prefix, count) =>
    Array.from({ length: count }, (_, i) => file(`${prefix}${i}.pdf`, "application/pdf"));

  // Đã có 6, thêm 3 tệp hợp lệ: chỉ nhận 2, tệp thứ 3 bị chặn vì trần.
  const plan = planAttachmentAdd(6, valid("them", 3));
  assert.equal(plan.accepted.length, 2);
  assert.deepEqual(
    plan.accepted.map((f) => f.name),
    ["them0.pdf", "them1.pdf"],
  );
  assert.equal(plan.limitReached, true);

  // Đã đủ 8: không nhận gì và báo giới hạn (tệp-only không bao giờ thành lượt gửi).
  const full = planAttachmentAdd(8, valid("sau", 1));
  assert.equal(full.accepted.length, 0);
  assert.equal(full.limitReached, true);

  // Tệp sai loại không chiếm suất: 7 tệp + 1 sai loại + 1 hợp lệ -> nhận đúng 1.
  const mixed = planAttachmentAdd(7, [file("setup.exe", "application/x-msdownload"), file("ok.pdf", "application/pdf")]);
  assert.deepEqual(mixed.accepted.map((f) => f.name), ["ok.pdf"]);
  assert.equal(mixed.rejected, 1);
  assert.equal(mixed.limitReached, false);

  // Danh sách rỗng: không đổi trạng thái, không báo lỗi.
  const empty = planAttachmentAdd(0, []);
  assert.deepEqual(empty, { accepted: [], rejected: 0, limitReached: false });
});

test("chỉ chặn mặc định khi payload kéo là tệp, không phải chữ", () => {
  // Cùng hàm mà composer dùng trong onDragOver/onDrop.
  assert.equal(hasFilePayload({ types: ["Files"] }), true);
  assert.equal(hasFilePayload({ types: ["Files", "text/plain"] }), true);
  // Kéo chữ từ trang khác: không chặn, để trình duyệt chèn vào ô nhập.
  assert.equal(hasFilePayload({ types: ["text/plain"] }), false);
  assert.equal(hasFilePayload({ types: ["text/html", "text/plain"] }), false);
  assert.equal(hasFilePayload({ types: [] }), false);
  assert.equal(hasFilePayload(null), false);
  assert.equal(hasFilePayload(undefined), false);
});

test("nạp module đính kèm không gọi mạng", () => {
  assert.deepEqual(bootCalls, []);
  // Hàm mà component dùng thật sự (không phải bản sao logic trong test).
  assert.equal(typeof planAttachmentAdd, "function");
  assert.equal(typeof isAcceptedAttachment, "function");
});
