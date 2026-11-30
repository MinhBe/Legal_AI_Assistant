/* Test mic workspace Khách (UI-003b3) qua `LiveMic` thật.

Không micro, không mạng: mọi thứ dưới `navigator.mediaDevices` / `AudioContext` /
`AudioWorkletNode` / `WebSocket` / `MediaRecorder` là stub tổng hợp ghi lại lời gọi.
Module TS được nạp bằng typescript.transpileModule (alias "@/..." trỏ vào frontend/),
nên đường đi trong test đúng là mic.ts -> lib/api.ts -> (stub) WebSocket.

Bốn điều Oracle 2 đòi:
  1. URL preview không mang token kể cả khi có phiên giả; đường mặc định giữ nguyên ?token=.
  2. `stop` gửi lệnh chốt "stop" và final trước `done` vẫn được phát trước khi đóng.
  3. Đóng khi kết nối chậm / khi quyền micro trả về muộn: giải phóng track, không phát callback cũ.
  4. Lỗi mở phiên được thì mở được phiên mới.
*/

const test = require("node:test");
const assert = require("node:assert/strict");
const fs = require("node:fs");
const path = require("node:path");
const Module = require("node:module");
const ts = require("typescript");

const ROOT = path.resolve(__dirname, "..");
const TOKEN_FAKE = "token-dang-nhap-gia-lap";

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

// --- môi trường trình duyệt giả (tối thiểu cho mic.ts) ---
globalThis.localStorage = {
  store: new Map([
    ["lawvn_token", TOKEN_FAKE],
    ["lawvn_client_id", "ma-khach-gia-lap"],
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

Object.defineProperty(globalThis, "window", {
  value: { location: { origin: "https://lawvn.test", pathname: "/ui-preview" } },
  configurable: true,
  writable: true,
});

process.env.NEXT_PUBLIC_API_BASE_URL = "";
delete process.env.NEXT_PUBLIC_PREVIEW_STT_URL;

const tick = () => new Promise((ok) => setTimeout(ok, 0));

/* --- stub WebSocket: ghi lại URL, cho phép bơm sự kiện --- */
class FakeWebSocket {
  static CONNECTING = 0;
  static OPEN = 1;
  static CLOSING = 2;
  static CLOSED = 3;
  static instances = [];

  constructor(url) {
    this.url = String(url);
    this.readyState = FakeWebSocket.CONNECTING;
    this.sent = [];
    this.closeCount = 0;
    FakeWebSocket.instances.push(this);
  }

  send(data) {
    this.sent.push(data);
  }

  close() {
    this.closeCount += 1;
    this.readyState = FakeWebSocket.CLOSED;
    this.onclose?.({});
  }

  /* test helper */
  open() {
    this.readyState = FakeWebSocket.OPEN;
    this.onopen?.({});
  }

  /* test helper: lỗi mạng trước khi kịp open */
  fail() {
    this.readyState = FakeWebSocket.CLOSED;
    this.onerror?.({});
  }

  deliver(event) {
    this.onmessage?.({ data: JSON.stringify(event) });
  }

  static reset() {
    FakeWebSocket.instances = [];
  }

  static last() {
    return FakeWebSocket.instances[FakeWebSocket.instances.length - 1];
  }
}
globalThis.WebSocket = FakeWebSocket;

/* --- stub MediaRecorder: đếm số lần giữ bản ghi âm --- */
const recorderCalls = [];
class FakeMediaRecorder {
  constructor(stream) {
    this.stream = stream;
    this.state = "inactive";
    this.mimeType = "audio/webm";
    recorderCalls.push(stream);
  }
  start() {
    this.state = "recording";
  }
  stop() {
    this.state = "inactive";
    this.onstop?.();
  }
}
globalThis.MediaRecorder = FakeMediaRecorder;

/* --- stub MediaStream/track: track phải bị stop() khi dọn --- */
function makeStream() {
  const tracks = [
    {
      kind: "audio",
      stopped: false,
      stop() {
        this.stopped = true;
      },
    },
  ];
  return {
    tracks,
    getTracks() {
      return tracks;
    },
  };
}

let gumImpl = async () => makeStream();
const gumCalls = [];
Object.defineProperty(globalThis, "navigator", {
  value: {
    mediaDevices: {
      getUserMedia(constraints) {
        gumCalls.push(constraints);
        return gumImpl(constraints);
      },
    },
  },
  configurable: true,
  writable: true,
});

/* --- stub Web Audio: PCM worklet + nguồn micro --- */
class FakeAudioContext {
  constructor() {
    this.closed = false;
    this.audioWorklet = { addModule: async () => undefined };
  }
  createMediaStreamSource() {
    return { connect() {} };
  }
  async close() {
    this.closed = true;
  }
}
globalThis.AudioContext = FakeAudioContext;

class FakeAudioWorkletNode {
  constructor() {
    this.port = { onmessage: null };
    this.disconnected = false;
  }
  disconnect() {
    this.disconnected = true;
  }
}
globalThis.AudioWorkletNode = FakeAudioWorkletNode;

const { LiveMic } = require(path.join(ROOT, "lib/voice/mic.ts"));

function reset() {
  FakeWebSocket.reset();
  gumCalls.length = 0;
  recorderCalls.length = 0;
  gumImpl = async () => makeStream();
  delete process.env.NEXT_PUBLIC_PREVIEW_STT_URL;
}

/* Mở một phiên tới trạng thái đã kết nối, trả về mic + ws + sự kiện đã nhận. */
async function openMic(opts = {}) {
  const events = [];
  const mic = new LiveMic((e) => events.push(e), opts.preview);
  const starting = mic.start();
  await tick(); // getUserMedia (giả) resolve, WebSocket được tạo
  const ws = FakeWebSocket.last();
  ws.open();
  await starting;
  return { mic, ws, events };
}

test("preview: URL không mang token dù có phiên giả, và không giữ bản ghi audio", async () => {
  reset();
  // Có phiên giả trong localStorage: đường mặc định phải dùng token, preview thì không.
  const { mic, ws } = await openMic({ preview: true });
  try {
    assert.equal(ws.url, "wss://lawvn.test/api/stt/live");
    assert.ok(!ws.url.includes("token"), `URL preview còn token: ${ws.url}`);
    assert.ok(!ws.url.includes(TOKEN_FAKE));
    assert.equal(recorderCalls.length, 0, "preview không được giữ bản ghi audio");
  } finally {
    mic.close();
  }
});

test("preview: dùng NEXT_PUBLIC_PREVIEW_STT_URL và bỏ query/hash", async () => {
  reset();
  // Ghép cổng vào chuỗi để không tạo chuỗi `host:cổng` bị nhầm là dẫn chứng `file:dòng`.
  const previewUrl = `ws://127.0.0.1:${3102}/api/stt/live`;
  process.env.NEXT_PUBLIC_PREVIEW_STT_URL = `${previewUrl}?token=lo&x=1#hach`;
  const { mic, ws } = await openMic({ preview: true });
  try {
    assert.equal(ws.url, previewUrl);
    assert.ok(!ws.url.includes("lo"));
    assert.equal(recorderCalls.length, 0);
  } finally {
    mic.close();
  }
});

test("đường mặc định giữ nguyên: base hiện có + ?token= và vẫn giữ bản ghi", async () => {
  reset();
  const { mic, ws } = await openMic();
  try {
    assert.equal(ws.url, `wss://lawvn.test/api/stt/live?token=${TOKEN_FAKE}`);
    assert.equal(recorderCalls.length, 1, "đường VoiceIntake vẫn giữ bản ghi trong trình duyệt");
  } finally {
    mic.close();
  }
});

test("stop gửi lệnh chốt, final phát trước done rồi mới đóng ở nơi gọi", async () => {
  reset();
  const { mic, ws, events } = await openMic({ preview: true });
  try {
    ws.deliver({ type: "ready" });
    ws.deliver({ type: "partial", text: "chữ tạm một" });
    await mic.stop();
    assert.deepEqual(ws.sent, ["stop"], "phải gửi đúng lệnh chốt");

    const waited = mic.waitForDone(2000);
    ws.deliver({ type: "final", text: "câu thứ nhất" });
    ws.deliver({ type: "final", text: "câu thứ hai" });
    ws.deliver({ type: "done" });
    await waited;

    assert.deepEqual(
      events.map((e) => e.type),
      ["ready", "partial", "final", "final", "done"],
    );
    assert.equal(events.at(-1).type, "done", "done là sự kiện cuối");
  } finally {
    mic.close();
  }
});

test("waitForDone không treo khi socket đóng trước khi server chốt", async () => {
  reset();
  const { mic, ws } = await openMic({ preview: true });
  try {
    await mic.stop();
    const waited = mic.waitForDone(3000);
    ws.close();
    await waited; // resolve, không ném lỗi và không chờ hết 3s
  } finally {
    mic.close();
  }
});

test("đóng khi kết nối chậm: giải phóng track, không phát callback cũ", async () => {
  reset();
  const stream = makeStream();
  gumImpl = async () => stream;

  const events = [];
  const mic = new LiveMic((e) => events.push(e), true);
  const starting = mic.start();
  const settled = starting.then(
    () => "resolved",
    (e) => e,
  );
  await tick();
  const ws = FakeWebSocket.last();
  assert.equal(ws.readyState, FakeWebSocket.CONNECTING);

  mic.close(); // rời trang trong lúc chờ kết nối
  assert.equal(stream.tracks[0].stopped, true, "phải dừng mọi track của micro");

  ws.open(); // kết nối về muộn sau khi đã đóng
  ws.deliver({ type: "ready" });
  ws.deliver({ type: "final", text: "câu cũ" });
  const outcome = await settled;

  assert.ok(outcome instanceof Error, "start() phải kết thúc, không treo");
  assert.deepEqual(events, [], "phiên đã đóng không được phát callback cũ");
  assert.equal(mic.waitForDone(2000) instanceof Promise, true);
  await mic.waitForDone(2000);
});

test("getUserMedia resolve sau khi hủy: track được giải phóng, không mở WebSocket", async () => {
  reset();
  let release;
  const stream = makeStream();
  gumImpl = () =>
    new Promise((ok) => {
      release = () => ok(stream);
    });

  const events = [];
  const mic = new LiveMic((e) => events.push(e), true);
  const settled = mic.start().then(
    () => "resolved",
    (e) => e,
  );
  await tick();
  mic.close(); // người dùng hủy lúc hộp xin quyền còn mở
  release(); // quyền (giả) trả về muộn
  const outcome = await settled;

  assert.ok(outcome instanceof Error, "start() phải kết thúc bằng lỗi hủy");
  assert.equal(stream.tracks[0].stopped, true, "track đến muộn vẫn phải bị dừng");
  assert.equal(FakeWebSocket.instances.length, 0, "không được mở kết nối sau khi hủy");
  assert.deepEqual(events, []);
});

test("lỗi mở phiên vẫn mở được phiên mới", async () => {
  reset();
  gumImpl = async () => {
    throw new Error("Permission denied");
  };
  const failedEvents = [];
  const failed = new LiveMic((e) => failedEvents.push(e), true);
  await assert.rejects(failed.start(), /Permission denied/);
  assert.deepEqual(failedEvents, [], "lỗi thì chỉ component báo, không phát sự kiện ma");
  failed.close();

  gumImpl = async () => makeStream();
  const { mic, ws, events } = await openMic({ preview: true });
  try {
    ws.deliver({ type: "ready" });
    assert.equal(events.at(-1).type, "ready", "phiên mới nhận được sự kiện bình thường");
    assert.equal(gumCalls.length, 2, "mỗi phiên xin quyền một lần (phiên lỗi + phiên mới)");
  } finally {
    mic.close();
  }
});

test("close() gọi hai lần không ném lỗi và track chỉ dừng một lần", async () => {
  reset();
  const stream = makeStream();
  gumImpl = async () => stream;
  const { mic, ws } = await openMic({ preview: true });
  mic.close();
  mic.close();
  assert.equal(stream.tracks[0].stopped, true);
  assert.equal(ws.readyState, FakeWebSocket.CLOSED);
});

/* ---------------------------------------------------------------------------
   Hồi quy vòng cuối (review-UI-003b3-2):
     1. Socket lỗi/đóng trước `open` -> phiên cũ dọn socket + track, «Thử lại» một lần mở
        phiên mới ngay (không tua tới timeout 8 giây of phiên cũ).
     2. Chọn câu mẫu trong phiên mic không được đổi bản nháp (`draftAfterFill`).
--------------------------------------------------------------------------- */

test("socket lỗi trước open: dọn socket + track ngay, thử lại mở phiên mới không chờ 8 giây", async () => {
  reset();
  const firstStream = makeStream();
  gumImpl = async () => firstStream;

  const failedEvents = [];
  const failed = new LiveMic((e) => failedEvents.push(e), true);
  const startedAt = Date.now();
  const starting = failed.start();
  await tick();
  const oldWs = FakeWebSocket.last();
  assert.equal(oldWs.readyState, FakeWebSocket.CONNECTING);

  oldWs.fail(); // WebSocket báo lỗi trước khi mở được
  await assert.rejects(starting, /kết nối/i, "start() phải kết thúc ngay bằng lỗi kết nối");
  assert.ok(Date.now() - startedAt < 2000, "không được chờ hết timeout 8 giây của phiên cũ");
  assert.equal(firstStream.tracks[0].stopped, true, "phiên lỗi phải trả micro (dừng mọi track)");
  assert.ok(oldWs.closeCount >= 1, "phiên lỗi phải đóng socket");
  assert.deepEqual(failedEvents, [], "lỗi mở phiên báo qua start(), không phát sự kiện ma");
  failed.close();

  // Lần bấm «Thử lại» đầu tiên: phiên mới khởi tạo ngay.
  const { mic, ws, events } = await openMic({ preview: true });
  try {
    assert.equal(FakeWebSocket.instances.length, 2, "phiên mới dùng socket riêng");
    assert.notEqual(ws, oldWs);
    ws.deliver({ type: "ready" });
    assert.equal(events.at(-1).type, "ready", "phiên mới nhận sự kiện bình thường");
  } finally {
    mic.close();
  }
});

test("server đóng trước open: kết thúc ngay, track được dọn, mở lại được", async () => {
  reset();
  const stream = makeStream();
  gumImpl = async () => stream;

  const mic = new LiveMic(() => {}, true);
  const starting = mic.start();
  await tick();
  FakeWebSocket.last().close(); // server đóng khi chưa kịp open
  await assert.rejects(starting, /kết nối/i);
  assert.equal(stream.tracks[0].stopped, true, "đóng trước open vẫn phải dừng track");
  mic.close();

  gumImpl = async () => makeStream();
  const again = await openMic({ preview: true });
  try {
    again.ws.deliver({ type: "ready" });
    assert.equal(again.events.at(-1).type, "ready");
  } finally {
    again.mic.close();
  }
});

/* ---------------------------------------------------------------------------
   MicController: luật chép lời của workspace Khách (UI-003b3, lượt sửa review).
   Transport là stub tổng hợp, không micro/không mạng.

   Ba điều review đòi:
     a. Partial chỉ hiển thị tạm, không bao giờ vào bản nháp.
     b. Reset/rời màn trong lúc chốt không được ghi đè bản nháp bằng phiên đã huỷ.
     c. Final chỉ được nối một lần, giữ chữ có trước; lỗi vẫn mở được phiên mới.
--------------------------------------------------------------------------- */
const { MicController, draftAfterFill, draftWithFinals, joinTranscript } = require(
  path.join(ROOT, "lib/data/useCustomerMic.ts"),
);

/* Controller + transport giả; mỗi phiên là một transport mới trong `log.transports`.
   `decorate(transport, index)` cho phép một phiên có hành vi riêng (vd. start() treo). */
function makeController(finalizeTimeoutMs = 20, decorate = null) {
  const log = { status: [], error: [], partial: [], draft: [], transports: [] };
  const controller = new MicController(
    {
      create: (onEvent) => {
        const transport = {
          onEvent,
          started: false,
          stopped: false,
          closed: false,
          doneWaiters: [],
          async start() {
            transport.started = true;
          },
          async stop() {
            transport.stopped = true;
            return null;
          },
          waitForDone(timeoutMs) {
            // Như LiveMic: phiên đã đóng thì chờ xong ngay, còn lại chờ `done` hoặc hết hạn.
            if (transport.closed) return Promise.resolve();
            return new Promise((ok) => {
              const timer = setTimeout(ok, Math.max(1, timeoutMs || 1));
              transport.doneWaiters.push(() => {
                clearTimeout(timer);
                ok();
              });
            });
          },
          close() {
            transport.closed = true;
            transport.doneWaiters.splice(0).forEach((ok) => ok());
          },
        };
        log.transports.push(transport);
        if (decorate) decorate(transport, log.transports.length);
        return transport;
      },
      onStatus: (s) => log.status.push(s),
      onError: (m) => log.error.push(m),
      onPartial: (t) => log.partial.push(t),
      onDraftChange: (d) => log.draft.push(d),
    },
    finalizeTimeoutMs,
  );
  return { controller, log };
}

test("ghép bản nháp: giữ chữ có trước, không sinh khoảng trắng thừa", () => {
  assert.equal(draftWithFinals("Chữ cũ", "câu một"), "Chữ cũ câu một");
  assert.equal(draftWithFinals("Chữ cũ\n", " câu một "), "Chữ cũ câu một");
  assert.equal(draftWithFinals("", "câu một"), "câu một");
  assert.equal(draftWithFinals("Chữ cũ", ""), "Chữ cũ");
  assert.equal(joinTranscript(["", "  ", "câu"]), "câu");
});

test("partial chỉ hiển thị tạm (thay thế), không ghi vào bản nháp", async () => {
  const { controller, log } = makeController();
  assert.equal(await controller.start("Chữ cũ"), true);
  const transport = log.transports.at(-1);

  transport.onEvent({ type: "loading" });
  transport.onEvent({ type: "ready" });
  transport.onEvent({ type: "partial", text: " chữ tạm một " });
  transport.onEvent({ type: "partial", text: "chữ tạm hai" });

  assert.deepEqual(log.partial.slice(-2), ["chữ tạm một", "chữ tạm hai"], "partial thay thế");
  assert.deepEqual(log.draft, [], "partial không được chạm vào bản nháp");
  assert.equal(controller.blocksSend, true);

  transport.onEvent({ type: "final", text: "câu thứ nhất" });
  transport.onEvent({ type: "final", text: "câu thứ hai" });
  transport.onEvent({ type: "done" });

  const last = log.draft.at(-1);
  assert.equal(last, "Chữ cũ câu thứ nhất câu thứ hai");
  assert.equal(last.split("câu thứ nhất").length - 1, 1, "mỗi final chỉ nối một lần");
  assert.ok(!log.draft.some((d) => d.includes("tạm")), "không có chữ tạm nào lọt vào bản nháp");
  assert.equal(log.partial.at(-1), "", "chốt xong thì xoá chữ tạm");
  assert.equal(transport.closed, true, "chốt xong thì đóng kết nối");
  assert.equal(controller.status, "idle");
  assert.equal(controller.blocksSend, false, "chốt xong thì gửi được");
});

test("reset/rời màn trong lúc chốt: phiên đã huỷ không ghi đè bản nháp", async () => {
  const { controller, log } = makeController();
  await controller.start("Chữ cũ");
  const transport = log.transports.at(-1);
  transport.onEvent({ type: "ready" });
  transport.onEvent({ type: "final", text: "câu một" });

  const stopping = controller.stop(); // đang chờ server chốt câu cuối
  controller.close(); // người dùng rời Chat/Tra cứu (hoặc reset) giữa lúc chốt
  const draftsAfterClose = log.draft.length;

  transport.onEvent({ type: "final", text: "câu muộn" });
  transport.onEvent({ type: "done" });
  await stopping;

  assert.equal(transport.closed, true, "phải đóng kết nối");
  assert.equal(log.draft.length, draftsAfterClose, "phiên đã huỷ không được ghi bản nháp");
  assert.equal(log.draft.at(-1), "Chữ cũ câu một", "giữ đúng phần đã chốt trước khi rời");
  assert.equal(controller.status, "idle");
});

test("stop khi server không gửi done (timeout): vẫn chốt phần đã có rồi đóng", async () => {
  const { controller, log } = makeController(10);
  await controller.start("Chữ cũ");
  const transport = log.transports.at(-1);
  transport.onEvent({ type: "ready" });
  transport.onEvent({ type: "final", text: "câu một" });

  await controller.stop(); // waitForDone hết hạn 10ms
  assert.equal(transport.stopped, true, "stop phải gửi lệnh chốt");
  assert.equal(log.draft.at(-1), "Chữ cũ câu một");
  assert.equal(transport.closed, true);
  assert.equal(controller.status, "idle");
});

test("lỗi giữa phiên: giữ final đã chốt, đóng kết nối, mở được phiên mới", async () => {
  const { controller, log } = makeController();
  await controller.start("");
  const first = log.transports.at(-1);
  first.onEvent({ type: "ready" });
  first.onEvent({ type: "final", text: "câu một" });
  first.onEvent({ type: "error", text: "Mất kết nối chép lời" });

  assert.equal(controller.status, "error");
  assert.equal(log.draft.at(-1), "câu một", "lỗi không được nuốt phần đã chốt");
  assert.equal(first.closed, true, "lỗi phải tắt micro");
  assert.equal(log.error.at(-1), "Mất kết nối chép lời");
  assert.equal(controller.blocksSend, false, "lỗi thì mở lại được, không khoá gửi");

  assert.equal(await controller.retry("câu một"), true);
  assert.equal(log.transports.length, 2, "phải mở phiên mới");
  const second = log.transports.at(-1);
  second.onEvent({ type: "ready" });
  assert.equal(controller.status, "listening");
  assert.equal(log.transports[0].closed, true, "phiên cũ vẫn đóng");
});

test("callback của phiên đã hết bị bỏ (không rò trạng thái cũ sang phiên mới)", async () => {
  const { controller, log } = makeController();
  await controller.start("");
  const first = log.transports.at(-1);
  controller.close();
  const statusAfterClose = log.status.length;

  first.onEvent({ type: "ready" });
  first.onEvent({ type: "final", text: "câu cũ" });
  assert.equal(log.status.length, statusAfterClose, "phiên cũ không đổi trạng thái");
  assert.deepEqual(log.draft, [], "phiên cũ không ghi bản nháp");

  await controller.start("");
  const second = log.transports.at(-1);
  second.onEvent({ type: "ready" });
  assert.equal(controller.status, "listening");
});

test("thử lại ngay sau lỗi kết nối: phiên cũ còn treo không giữ nút Thử lại", async () => {
  // Phiên 1 mô phỏng LiveMic cũ: start() còn treo (trước đây tới hết timeout 8 giây),
  // trong khi socket đã báo lỗi nên giao diện đã mời bấm «Thử lại».
  let releaseOld;
  const { controller, log } = makeController(20, (transport, index) => {
    if (index !== 1) return;
    transport.start = () =>
      new Promise((_ok, fail) => {
        releaseOld = () => fail(new Error("Đã hủy ghi âm"));
      });
  });

  const pending = controller.start("Chữ cũ");
  const first = log.transports.at(-1);
  assert.equal(log.transports.length, 1);
  first.onEvent({ type: "error", text: "Mất kết nối chép lời" });
  assert.equal(controller.status, "error");
  assert.equal(first.closed, true, "lỗi phải đóng kết nối của phiên cũ");

  // Bấm «Thử lại» lần đầu: phải mở phiên mới ngay, không chờ phiên cũ kết thúc.
  assert.equal(await controller.retry("Chữ cũ"), true, "lần bấm đầu phải mở được phiên mới");
  assert.equal(log.transports.length, 2, "phiên mới dùng transport mới");
  const second = log.transports.at(-1);
  const statusBefore = log.status.length;

  // Phiên cũ kết thúc muộn không được đổi trạng thái của phiên mới.
  releaseOld();
  assert.equal(await pending, false, "start() của phiên cũ trả false");
  assert.equal(log.status.length, statusBefore, "phiên cũ không đổi trạng thái phiên mới");
  assert.equal(controller.status, "requesting", "phiên mới vẫn đang xin quyền/kết nối");

  second.onEvent({ type: "ready" });
  assert.equal(controller.status, "listening");
  second.onEvent({ type: "final", text: "câu thứ nhất" });
  second.onEvent({ type: "done" });
  assert.equal(log.draft.at(-1), "Chữ cũ câu thứ nhất", "final chỉ nối vào bản nháp đã có");
  assert.equal(controller.status, "idle");
});

test("câu mẫu không đổi bản nháp trong phiên mic; hết phiên hoặc lỗi thì chọn lại được", async () => {
  const { controller, log } = makeController();
  const base = "Chữ cũ";
  let current = base;
  // Giống fillDraft của composer: chỉ nhận câu mẫu khi mic không giữ bản nháp.
  const pick = (picked) => {
    current = draftAfterFill(controller.status, current, picked);
  };

  assert.equal(draftAfterFill("idle", base, "câu mẫu"), "câu mẫu");
  assert.equal(draftAfterFill("error", base, "câu mẫu"), "câu mẫu");

  assert.equal(await controller.start(base), true);
  const transport = log.transports.at(-1);
  pick("mẫu lúc xin quyền");
  assert.equal(current, base, "đang xin quyền: câu mẫu không đổi bản nháp");

  transport.onEvent({ type: "loading" });
  pick("mẫu lúc mở kết nối");
  assert.equal(current, base);

  transport.onEvent({ type: "ready" });
  pick("mẫu lúc nghe");
  assert.equal(current, base, "đang nghe: câu mẫu không đổi bản nháp");

  transport.onEvent({ type: "partial", text: "chữ tạm" });
  pick("mẫu khi có partial");
  assert.equal(current, base);

  const stopping = controller.stop();
  pick("mẫu lúc chốt");
  assert.equal(current, base, "đang chốt: câu mẫu không đổi bản nháp");
  transport.onEvent({ type: "final", text: "câu thứ nhất" });
  transport.onEvent({ type: "done" });
  await stopping;

  assert.equal(log.draft.at(-1), base + " câu thứ nhất", "final chỉ nối vào bản nháp lúc bật mic");
  pick("mẫu sau khi hết phiên");
  assert.equal(current, "mẫu sau khi hết phiên", "hết phiên: chọn câu mẫu được lại");

  // Nhánh lỗi: cũng phải mở lại thao tác chọn câu mẫu.
  await controller.start(current);
  const failed = log.transports.at(-1);
  failed.onEvent({ type: "error", text: "Mất kết nối chép lời" });
  pick("mẫu sau lỗi");
  assert.equal(current, "mẫu sau lỗi", "báo lỗi: chọn câu mẫu được lại");
  assert.equal(log.draft.at(-1), "mẫu sau khi hết phiên", "lỗi không nuốt bản nháp đang có");
});
