// Chạy kịch bản dữ liệu giả qua giao diện thật và lưu ảnh bằng Chrome CDP.
import assert from 'node:assert/strict';
import { mkdir, readFile, writeFile } from 'node:fs/promises';
import { resolve } from 'node:path';

const cdp = process.env.FORMS_CDP_URL || 'http://127.0.0.1:9333';
const server = 'http://127.0.0.1:9100';
const output = resolve('data/demo/screens');
const downloads = resolve('data/demo/forms-download');
const get = async (path, options) => {
  const res = await fetch(cdp + path, options);
  assert.ok(res.ok, `CDP HTTP ${res.status}`);
  return res.json();
};
const { Browser } = await get('/json/version');
assert.match(Browser, /^(Headless)?Chrome\//, 'Cần Chrome CDP, không phải Edge');
const tab = await get('/json/new?about:blank', { method: 'PUT' });
const socket = new WebSocket(tab.webSocketDebuggerUrl);
await new Promise((ok, fail) => {
  socket.addEventListener('open', ok, { once: true });
  socket.addEventListener('error', fail, { once: true });
});
let sequence = 0;
const callbacks = new Map();
const evidence = {};
socket.addEventListener('message', ({ data }) => {
  const reply = JSON.parse(data);
  if (reply.method === 'Network.responseReceived') {
    const { url, status } = reply.params.response;
    if (url.startsWith(`${server}/api/demo/forms`) && status >= 400) console.error(`API HTTP ${status}: ${url}`);
  }
  if (!callbacks.has(reply.id)) return;
  const [ok, fail] = callbacks.get(reply.id);
  callbacks.delete(reply.id);
  if (reply.error) fail(Error(reply.error.message)); else ok(reply.result);
});
const call = (method, params = {}) => new Promise((ok, fail) => {
  const id = ++sequence;
  callbacks.set(id, [ok, fail]);
  socket.send(JSON.stringify({ id, method, params }));
});
async function evaluate(expression) {
  const reply = await call('Runtime.evaluate', { expression, returnByValue: true });
  assert.ok(!reply.exceptionDetails, `JavaScript: ${reply.exceptionDetails?.text}`);
  return reply.result.value;
}
async function wait(expression, ms = 15000) {
  const end = Date.now() + ms;
  while (Date.now() < end) {
    const result = await evaluate(expression);
    if (result) return result;
    if (await evaluate('document.querySelector("#notice.error")?.textContent || ""')) {
      throw Error(await evaluate('document.querySelector("#notice.error").textContent'));
    }
    await new Promise(done => setTimeout(done, 180));
  }
  throw Error(`Hết thời gian: ${expression}`);
}
async function capture(name) {
  const { data } = await call('Page.captureScreenshot', { format: 'png', captureBeyondViewport: false });
  const png = Buffer.from(data, 'base64');
  assert.equal(png.readUInt32BE(16), 2240);
  assert.equal(png.readUInt32BE(20), 2640);
  await writeFile(resolve(output, name), png);
  console.log(`Ảnh ${name}: 2240×2640, DPR 2`);
}

try {
  await mkdir(output, { recursive: true });
  await mkdir(downloads, { recursive: true });
  await call('Browser.setDownloadBehavior', { behavior: 'allow', downloadPath: downloads });
  await call('Page.enable');
  await call('Network.enable');
  await call('Emulation.setDeviceMetricsOverride', { width: 1120, height: 1320, deviceScaleFactor: 2, mobile: false });
  await call('Page.navigate', { url: `${server}/forms` });
  await wait('document.querySelector("#upload button:not(:disabled)") !== null');
  const { root } = await call('DOM.getDocument');
  const { nodeId } = await call('DOM.querySelector', { nodeId: root.nodeId, selector: '#file' });
  await call('DOM.setFileInputFiles', { nodeId, files: [resolve('data/form-samples/Don xin viec.docx')] });
  await evaluate('document.querySelector("#upload button").click()');
  await wait('!document.querySelector("#schema-form").hidden && !document.querySelector("#upload button").disabled', 100000);
  await evaluate(`(() => {
    const schema = document.querySelector('#schema');
    const fields = JSON.parse(schema.value);
    if (fields.length !== 5) throw Error('Sai số trường của mẫu demo');
    fields[1].required = true;
    schema.value = JSON.stringify(fields, null, 2);
    document.querySelector('#title').value = 'Đơn xin việc · Mẫu demo';
    document.querySelector('#schema-form [value=approve]').click();
  })()`);
  await wait('document.querySelector("#admin-state").textContent.includes("Đã duyệt") && !document.querySelector("#tab-lawyer").disabled');
  evidence.template_id = await evaluate('document.querySelector("#admin-list").value');
  assert.match(evidence.template_id, /^[0-9a-f]{32}$/);
  await capture('forms-admin.png');

  await evaluate('document.querySelector("#tab-lawyer").click()');
  await wait('!document.querySelector("#fill button").disabled && document.querySelector("#lawyer-list").options.length > 1');
  await evaluate(`(() => {
    document.querySelector('#lawyer-list').value = ${JSON.stringify(evidence.template_id)};
    document.querySelector('#description').value = 'Nguyễn Văn A xin vị trí kế toán. Ngày làm đơn: 01/12/2026. Tôi có hai năm kinh nghiệm đối soát hóa đơn và mong muốn làm việc toàn thời gian.';
    document.querySelector('#fill button').click();
  })()`);
  await wait('!document.querySelector("#review-form").hidden && !document.querySelector("#fill button").disabled', 100000);
  const proposals = await evaluate('[...document.querySelectorAll("#fields input,#fields textarea,#fields select")].map(e => e.value)');
  assert.match(proposals[0], /kế toán/i, 'DAHL phải trích được vị trí');
  assert.equal(proposals[3], 'Nguyễn Văn A', 'DAHL phải trích được tên');
  assert.equal(proposals[1], '', 'Không tự bịa địa chỉ');
  assert.match(await evaluate('document.querySelector("#fill-state").textContent'), /Cần bổ sung/);
  await capture('forms-lawyer-review.png');
  const defaults = ['Kế toán', 'Địa chỉ demo tại Hà Nội', '2026-12-01', 'Nguyễn Văn A', 'Hai năm đối soát hóa đơn.'];
  await evaluate(`(() => {
    const entries = [...document.querySelectorAll('#fields input,#fields textarea,#fields select')];
    entries.forEach((control, i) => { if (!control.value) control.value = ${JSON.stringify(defaults)}[i]; });
    document.querySelector('#preview').addEventListener('load', () => { window.formsPreviewLoaded = true; }, { once: true });
    document.querySelector('#review-form [value=approve]').click();
  })()`);
  await wait('!document.querySelector("#output").hidden && !document.querySelector("#download").disabled');
  await wait('window.formsPreviewLoaded === true');
  const preview = await evaluate('document.querySelector("#preview").srcdoc');
  assert.ok(preview.includes('Hà Nội') && preview.includes('<table>'));
  assert.ok(await evaluate(`(() => {
    const frame = document.querySelector('#preview');
    return frame.hasAttribute('sandbox') && frame.sandbox.length === 0 && frame.contentDocument === null;
  })()`), 'Preview phải được mở trong iframe sandbox, origin cách ly');
  await capture('forms-lawyer.png');
  evidence.document_id = await evaluate('documentId');
  await evaluate('document.querySelector("#download").click()');
  await wait('document.querySelector("#notice").textContent.includes("Đã gửi tệp Word")');
  const word = await fetch(`${server}/api/demo/forms/documents/${evidence.document_id}.docx`, {
    headers: {'X-Demo-Role': 'lawyer'},
  });
  assert.equal(word.status, 200);
  const expectedWord = Buffer.from(await word.arrayBuffer());
  assert.equal(expectedWord.subarray(0, 2).toString(), 'PK');
  let browserWord;
  for (let i = 0; i < 30 && !browserWord?.equals(expectedWord); i++) {
    browserWord = await readFile(resolve(downloads, 'bieu-mau.docx')).catch(() => null);
    if (!browserWord?.equals(expectedWord)) await new Promise(done => setTimeout(done, 200));
  }
  assert.ok(browserWord?.equals(expectedWord), 'Tải tệp qua giao diện phải khớp nội dung API');
  console.log(`${Browser}: upload → duyệt → đề xuất DAHL → interrupt → xuất/tải Word: OK`);
  console.log(JSON.stringify(evidence));
} finally {
  socket.close();
  await fetch(`${cdp}/json/close/${tab.id}`);
}
