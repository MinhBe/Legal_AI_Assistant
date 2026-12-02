/* Cloud adapter for the static V5.5 shell. The local renderer never loads this file. */
const cloudNotice = 'Bản online không có workforce/Ollama, PhoWhisper, VietOCR hay Langfuse local. Chỉ dùng dữ liệu demo; không nhập hồ sơ hoặc dữ liệu cá nhân.';
const page = (id, vi, i) => ({id, vi, en: vi, zh: vi, i});
const chatPage = page('chat', 'Trợ lý pháp luật', 'chat');
const formsPage = page('cloud_forms', 'Biểu mẫu', 'file');
const graphPage = page('cloud_graph', 'Đồ thị tri thức', 'globe');
Object.assign(rolePages, {customer: [chatPage, graphPage], lawyer: [chatPage, formsPage, graphPage],
  admin: [chatPage, formsPage, graphPage], dev: [chatPage, graphPage]});
for (const role of Object.keys(roleDefault)) roleDefault[role] = 'chat';
let session = null;
let publicDemo = false;
const demoNotice = 'Bản demo công khai — dữ liệu tự xoá sau 24 giờ, không nhập thông tin thật';
let modelPicker;
let sending = false;

const el = (tag, text = '') => Object.assign(document.createElement(tag), {textContent: text});
const button = (text, handler) => {
  const b = el('button', text); b.type = 'button'; b.className = 'primary'; b.onclick = handler;
  return b;
};
async function call(path, options) {
  const res = await fetch(path, {cache: 'no-store', ...options});
  if (!res.ok) {
    if (res.status === 401 && session) (session.public_demo ? enterDemo(session.role) : loginScreen('Phiên đã hết hạn; vui lòng đăng nhập lại.'));
    const payload = await res.json().catch(() => null);
    throw new Error(typeof payload?.detail === 'string' ? payload.detail : 'Dịch vụ tạm thời không khả dụng.');
  }
  return res;
}
const post = (path, data) => call(path, {method: 'POST', headers: {'Content-Type': 'application/json'}, body: JSON.stringify(data)});

const banner = el('p', demoNotice);
banner.className = 'cloud-demo-notice hide';
document.querySelector('#app .topbar').after(banner);
function showPublicDemo() {
  banner.classList.toggle('hide', !publicDemo);
  const area = $('cloudDemoEntry');
  if (!area || !publicDemo || area.hasChildNodes()) return;
  const status = el('p'); status.setAttribute('role', 'status');
  const roles = [['Người dùng', 'customer'], ['Luật sư', 'lawyer'], ['Admin', 'admin'], ['Developer', 'dev']];
  const buttons = roles.map(([label, role]) => button(label, async () => {
    const submit = area.parentElement.querySelector('[type=submit]');
    if (submit.disabled) return;
    for (const control of [...buttons, submit]) control.disabled = true;
    status.textContent = 'Đang vào demo…';
    try { launch(await (await post('/api/auth/demo', {role})).json()); }
    catch (error) { status.textContent = error.message; }
    finally { for (const control of [...buttons, submit]) control.disabled = false; }
  }));
  const notice = el('p', demoNotice); notice.className = 'cloud-demo-notice';
  area.append(notice, ...buttons, status);
}

function loginScreen(message = '') {
  session = null; sessionMessages = []; recentChats = []; attachments = []; chatThreadId = null;
  if (recording) recording.stop();
  $('messageInput').value = '';
  $('workspacePage').replaceChildren();
  $('app').classList.add('hide'); $('onboarding').classList.remove('hide');
  $('onboardFooter').replaceChildren();
  const form = el('form');
  form.className = 'cloud-login';
  const status = el('p', message); status.setAttribute('role', 'status');
  const user = el('input'); user.name = 'username'; user.autocomplete = 'username'; user.required = true;
  const password = el('input'); password.name = 'password'; password.type = 'password';
  password.autocomplete = 'current-password'; password.required = true;
  user.maxLength = 40; password.maxLength = 256;
  const labeled = (text, input) => { const label = el('label', text); label.append(input); return label; };
  const submit = button('Đăng nhập'); submit.type = 'submit';
  form.append(labeled('Tài khoản demo', user), labeled('Mật khẩu', password), submit, status);
  form.onsubmit = async (event) => {
    event.preventDefault(); submit.disabled = true; status.textContent = 'Đang đăng nhập…';
    try {
      const res = await post('/api/auth/login', {username: user.value.trim(), password: password.value});
      launch(await res.json());
    } catch (error) { status.textContent = error.message; }
    finally { password.value = ''; submit.disabled = false; }
  };
  const entry = el('section'); entry.id = 'cloudDemoEntry'; entry.setAttribute('aria-label', 'Chọn vai demo công khai');
  $('onboardBody').replaceChildren(el('h1', 'Đăng nhập LawVN V5.5'), el('p', cloudNotice), entry, form);
  showPublicDemo();
}

renderAccount = function () {
  $('accountToggle').textContent = `${session.username} · ${session.role}`;
  const menu = $('accountMenu');
  menu.replaceChildren(button('Đăng xuất', async () => {
    try { await post('/api/auth/logout', {}); closeMenus(); loginScreen(); }
    catch (error) { showToast(error.message); }
  }));
  if (session.public_demo) menu.append(button('Xoá dữ liệu phiên và thoát', async () => {
    try { await call('/api/auth/demo', {method: 'DELETE'}); closeMenus(); loginScreen(); }
    catch (error) { showToast(error.message); }
  }));
};
renderRecents = function () {
  $('recents').replaceChildren(); $('newChatBtn').classList.remove('hide');
};
const launch = (account) => {
  session = account;
  if (account.public_demo) publicDemo = true;
  showPublicDemo();
  prefs.role = session.role; prefs.locale = 'vi'; prefs.features = []; currentPage = 'chat';
  openApp();
  $('attachBtn').classList.add('hide'); $('fileInput').disabled = true; $('toolBtn').classList.add('hide');
  $('composerHelp').textContent = 'Mic tiếng Việt qua nhận dạng của trình duyệt. Không hỗ trợ tệp/ảnh trong chat.';
  $('micBtn').title = 'Nhận dạng tiếng Việt (vi-VN) qua Web Speech API';
  $('micBtn').setAttribute('aria-label', $('micBtn').title);
  modelPicker?.parentElement?.remove();
  const label = el('label', 'Mô hình: '); modelPicker = el('select');
  modelPicker.add(new Option('Unicorn → GLM → MiniMax', 'unicorn'));
  label.append(modelPicker); $('composerHelp').after(label);
  call('/api/models').then(r => r.json()).then(models => {
    for (const model of models) if (model.id !== 'unicorn' && model.status !== 'offline') {
      modelPicker.add(new Option(model.label, model.id));
    }
  }).catch(() => {});
};

const originalPaint = renderChatMessages;
renderChatMessages = function () {
  originalPaint();
  Array.from($('chatFeed').children).forEach((node, i) => {
    const message = sessionMessages[i];
    if (!message?.answerId) return;
    for (const c of message.citations) {
      const details = el('details');
      details.append(el('summary', `${c.doc_title} — ${c.provision_ref}`), el('p', c.text),
        el('small', `Tra cứu: ${c.explain.as_of} · ${c.explain.effective_status}`));
      node.append(details);
    }
    node.append(el('small', message.notice + (message.model ? ` · Mô hình: ${message.model}` : '')));
    const controls = el('div'); controls.className = 'chat-acts';
    const rate = (label, rating) => button(label, async () => {
      try {
        await post('/api/feedback', {answer_id: message.answerId, rating});
        message.rated = true; renderChatMessages();
      } catch (error) { showToast(error.message); }
    });
    if (message.rated) controls.textContent = 'Đã gửi phản hồi.';
    else controls.append(rate('Hữu ích', 'helpful'), rate('Chưa hữu ích', 'not_helpful'));
    node.append(controls);
  });
};
streamAnswer = async function (question, message) {
  if (!session) return;
  sending = true; $('sendBtn').disabled = true;
  const requestedBy = session;
  try {
    const res = await post('/api/chat', {message: question, model: modelPicker.value});
    const data = await res.json();
    message.text = data.answer;
    for (const c of data.citations) message.text = message.text.replaceAll(`[${c.chunk_id}]`, `(${c.provision_ref})`);
    Object.assign(message, {answerId: data.id, notice: data.notice, citations: data.citations, model: data.model});
  } catch (error) { message.text = error.message; }
  finally { sending = false; $('sendBtn').disabled = false; if (session === requestedBy) renderChatMessages(); }
};
const originalSend = sendMessage;
sendMessage = function () { if (session && !sending) originalSend(); };
$('sendBtn').onclick = sendMessage;
addFiles = function () { showToast('Chat online không nhận tệp/ảnh. Hãy nhập câu hỏi bằng chữ.'); };

async function loadForms(host) {
  const list = el('section');
  const status = el('p'); status.setAttribute('role', 'status');
  host.append(el('h2', 'Biểu mẫu Word'), el('p', 'Chỉ dùng mẫu demo. PDF cần lớp chữ; không OCR ảnh/scan.'), status);
  const isAdmin = session.role === 'admin';
  const isPublicSession = Boolean(session.public_demo);
  if (isAdmin && (!publicDemo || isPublicSession)) {
    const limit = isPublicSession ? 10 : 2;
    const picker = el('input'); picker.type = 'file'; picker.accept = '.docx,.pdf';
    picker.setAttribute('aria-label', 'Tệp mẫu DOCX hoặc PDF');
    const upload = button('Tải lên để duyệt', async () => {
      const file = picker.files[0];
      if (!file || file.size > limit * 1024 ** 2) { status.textContent = `Chọn tệp không quá ${limit} MiB.`; return; }
      upload.disabled = true;
      try {
        await call('/api/forms?filename=' + encodeURIComponent(file.name), {method: 'POST', body: file});
        status.textContent = 'Đã tải lên. Mở mẫu và đối chiếu trước khi duyệt.'; await refresh();
      } catch (error) { status.textContent = error.message; }
      finally { upload.disabled = false; }
    });
    host.append(picker, upload);
  }
  host.append(list);
  const refresh = async () => {
    const items = await (await call('/api/forms')).json();
    list.replaceChildren();
    if (!items.length) list.append(el('p', 'Chưa có mẫu.'));
    const detail = el('section');
    for (const item of items) list.append(button(`${item.title} · ${item.approved ? 'Đã duyệt' : 'Chờ duyệt'}`, async () => {
      try {
        const data = await (await call(`/api/forms/${item.id}`)).json();
        const frame = el('iframe'); frame.title = 'Nội dung mẫu'; frame.setAttribute('sandbox', '');
        frame.srcdoc = data.preview;
        detail.replaceChildren(el('h3', data.title), ...data.warnings.map(w => el('p', w)), frame);
        if (data.can_hide) detail.append(button('Ẩn mẫu của phiên', async () => {
          try { await call(`/api/forms/${item.id}`, {method: 'DELETE'}); await refresh(); }
          catch (error) { status.textContent = error.message; }
        }));
        if (isAdmin && !data.approved) detail.append(button(isPublicSession ? 'Duyệt trong phiên này' : 'Duyệt và công bố mẫu', async () => {
          try { await post(`/api/forms/${item.id}/approve`, {}); await refresh(); }
          catch (error) { status.textContent = error.message; }
        }));
        if (!isAdmin || (data.can_hide && data.approved)) {
          const fields = el('form'); fields.className = 'cloud-login';
          const controls = data.fields.map(f => {
            const label = el('label', f.label), input = el('input');
            input.type = f.type === 'checkbox' ? 'checkbox' : 'text'; input.maxLength = 4000;
            label.append(input); fields.append(label); return [f.name, input];
          });
          const download = button('Tải Word đã điền'); download.type = 'submit'; fields.append(download);
          fields.onsubmit = async (event) => {
            event.preventDefault(); download.disabled = true;
            try {
              const values = Object.fromEntries(controls.map(([name, input]) => [name,
                input.type === 'checkbox' ? input.checked : input.value]));
              const res = await post(`/api/forms/${item.id}/fill`, {values});
              const url = URL.createObjectURL(await res.blob());
              const link = el('a'); link.href = url; link.download = 'mau-da-dien.docx'; link.click();
              setTimeout(() => URL.revokeObjectURL(url), 1000);
            } catch (error) { status.textContent = error.message; }
            finally { download.disabled = false; }
          };
          detail.append(fields);
        }
      } catch (error) { status.textContent = error.message; }
    }));
    list.append(detail);
  };
  try { await refresh(); } catch (error) { status.textContent = error.message; }
}

renderWorkspace = function () {
  const host = el('section'); host.className = 'cloud-workspace';
  $('workspacePage').replaceChildren(host);
  if (currentPage === 'cloud_forms') loadForms(host);
  else {
    const graph = el('a', 'Mở đồ thị tri thức'); graph.href = '/graph'; graph.target = '_blank'; graph.rel = 'noopener';
    host.append(el('p', cloudNotice), graph);
  }
};

const style = el('style', '.cloud-login{display:grid;gap:.8rem;max-width:28rem;margin:auto;text-align:left}' +
  '.cloud-login input:not([type=checkbox]){display:block;width:100%;padding:.5rem}' +
  '.cloud-demo-notice{padding:.5rem 1rem;background:var(--soft2);color:var(--text);font-weight:600}' +
  '#cloudDemoEntry button{margin:.25rem}' +
  '.cloud-workspace{padding:1rem}.cloud-workspace button{margin:.3rem}.cloud-workspace iframe{width:100%;min-height:16rem}');
document.head.append(style);
// Minh: demo công khai không có màn đăng nhập. Có phiên thì dùng; chưa có thì vào thẳng vai đã chọn
// (mặc định Người dùng). Chỉ hiện form mật khẩu khi máy chủ tắt LAWVN_PUBLIC_DEMO.
const DEMO_ROLES = [['customer', 'Người dùng'], ['lawyer', 'Luật sư'], ['admin', 'Admin'], ['dev', 'Developer']];
async function enterDemo(role) {
  try { localStorage.setItem('lawvnDemoRole', role); } catch (e) { /* trình duyệt chặn lưu cục bộ */ }
  const res = await fetch('/api/auth/demo', {method: 'POST', cache: 'no-store',
    headers: {'Content-Type': 'application/json'}, body: JSON.stringify({role})});
  if (!res.ok) { loginScreen(); return; }
  publicDemo = true; banner.classList.remove('hide');
  launch(await res.json());
}
const savedRole = () => { try { return localStorage.getItem('lawvnDemoRole') || 'customer'; } catch (e) { return 'customer'; } };
const baseRenderAccount = renderAccount;
renderAccount = function () {
  baseRenderAccount();
  if (!session.public_demo) return;
  const label = (DEMO_ROLES.find(r => r[0] === session.role) || [0, session.role])[1];
  $('accountToggle').textContent = `Vai: ${label}`;
  $('accountMenu').replaceChildren(...DEMO_ROLES.map(([role, name]) =>
    button(name, () => { closeMenus(); enterDemo(role); })));
};
fetch('/api/auth/me', {cache: 'no-store'}).then(r => r.ok ? r.json() : Promise.reject())
  .then(launch).catch(() => enterDemo(savedRole()));
call('/api/auth/me').then(r => r.json()).then(launch).catch(() => {});
