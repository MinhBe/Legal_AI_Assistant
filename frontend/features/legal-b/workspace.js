// @ts-check
(() => {
  const F = LegalBStories;
  /** @param {string} id */
  function byId(id) {
    const el = document.getElementById(id);
    if (!el) throw new Error(`Missing feature element: ${id}`);
    return el;
  }
  /** @typedef {keyof typeof F.roleInfo} Role */
  /** @type {Role} */
  let role = 'customer';
  const selector = /** @type {HTMLSelectElement} */ (byId('story-state'));
  const view = byId('workspace-view');
  const heading = byId('heading');
  const announcement = byId('announcement');
  const nav = document.querySelectorAll('button[data-role]');

  /** @param {keyof typeof F.actions} key */
  function disabledAction(key) {
    const item = F.actions[key];
    return `<p class="lb-note">${item.hint}</p><button type="button" disabled>${item.title}</button>`;
  }
  // HTML interpolation below is from immutable/source-owned fixture strings only.
  // Never pass future server values into these templates; mount them with textContent.
  const screens = {
    customer: () => `<div class="lb-grid">
      <section class="lb-card" aria-labelledby="intake-title"><p class="lb-kicker">S01 / TIẾP NHẬN</p><h2 id="intake-title">Chuẩn bị yêu cầu</h2>
      <p>Chỉ xem thông tin tổng hợp; không nhập dữ liệu cá nhân hoặc tải tệp.</p>
      <ol class="lb-list"><li>Mô tả sự kiện: chấm dứt hợp đồng (tình huống mẫu)</li><li>Mốc sự kiện: chưa xác định</li><li>Tài liệu: chưa có; cần đối chiếu mục đích sử dụng trước khi gửi</li></ol>
      <details><summary>Kiểm lại bản mẫu</summary><p>Đây không phải yêu cầu đã gửi. Không có biên nhận, tệp đính kèm hoặc hồ sơ được tạo.</p><label for="intake-date">Kiểm tra mốc sự kiện</label><select id="intake-date"><option value="unknown">Chưa rõ ngày</option><option value="check">Cần đối chiếu ngày trên tài liệu</option></select><p id="intake-help" aria-live="polite">Cần làm rõ ngày sự kiện trước khi đánh giá.</p></details>
      ${disabledAction('intake')}</section>
      <section class="lb-card" aria-labelledby="progress-title"><p class="lb-kicker">S02 / TIẾN ĐỘ</p><h2 id="progress-title">Theo dõi yêu cầu</h2>
      <p class="lb-tag">Chưa gửi · không có biên nhận</p><p>Chưa có bản phát hành. Workspace khách không hiển thị bản nháp hoặc trace.</p>${disabledAction('progress')}</section>
    </div>`,
    lawyer: () => `<div class="lb-grid">
      <section class="lb-card" aria-labelledby="case-title"><p class="lb-kicker">S02 / HỒ SƠ NỘI BỘ</p><h2 id="case-title">Tóm tắt hồ sơ</h2>
      <dl><dt>Mã hồ sơ</dt><dd>${F.matter.case_id}</dd><dt>Trạng thái hồ sơ · phiên bản</dt><dd>${F.matter.state} · v${F.matter.version}</dd></dl>
      <p class="lb-note">${F.actions.summary.hint}</p>${disabledAction('upload')}</section>
      <section class="lb-card" aria-labelledby="review-title"><p class="lb-kicker">S03–S05 / VIỆC VÀ CĂN CỨ</p><h2 id="review-title">Đối chiếu trước khi duyệt</h2>
      <h3>${F.cards[0].title}</h3><p>${F.cards[0].note}</p>
      <details><summary>Xem khoảng trống căn cứ</summary><dl><dt>Nhận định cần chứng minh</dt><dd>Thời điểm và căn cứ chấm dứt hợp đồng</dd><dt>Ngày pháp lý (as_of)</dt><dd>Chưa rõ</dd><dt>Nguồn / phiên bản / hiệu lực</dt><dd>Chưa có căn cứ phù hợp; không thay bằng trích dẫn minh họa.</dd></dl></details>
      <p>Trạng thái AgentRun không có nguồn đọc v1; không suy kết quả duyệt từ thực thi.</p>${disabledAction('review')}</section>
    </div>`,
    admin: () => `<section class="lb-card" aria-labelledby="board-title"><p class="lb-kicker">S04 / VẬN HÀNH</p><h2 id="board-title">Bảng việc, lịch và nhân sự</h2>
      <p>Kế hoạch mẫu; không truy cập nội dung hồ sơ.</p><label for="board-mode">Cách xem</label>
      <select id="board-mode"><option value="list">Danh sách</option><option value="board">Bảng cột</option><option value="calendar">Lịch · agenda</option><option value="workforce">Nhân sự</option></select>
      <div id="board-items" aria-live="polite"></div>${disabledAction('assign')}</section>
      <section class="lb-card" aria-labelledby="kpi-title"><p class="lb-kicker">S07 / CHỈ SỐ</p><h2 id="kpi-title">Chưa có nguồn đo</h2><p>UNKNOWN · chưa nhận tổng hợp có kỳ, mẫu số và độ phủ. Không dùng danh sách mẫu để tính KPI.</p></section>`,
    engineering: () => `<div class="lb-grid">
      <section class="lb-card" aria-labelledby="lab-title"><p class="lb-kicker">S06 / RAG LAB</p><h2 id="lab-title">Thiết lập thí nghiệm</h2>
      <dl><dt>Nguồn</dt><dd>Fixture tổng hợp ngoại tuyến</dd><dt>Contract</dt><dd>${F.contractVersion}</dd><dt>Corpus / index / bộ đánh giá / seed</dt><dd>Chưa chốt manifest</dd><dt>Độ phủ / độ trễ / chi phí</dt><dd>UNKNOWN · không đo</dd></dl>${disabledAction('run')}</section>
      <section class="lb-card" aria-labelledby="trace-title"><p class="lb-kicker">S05 / TRACE</p><h2 id="trace-title">Truy vết đã lọc</h2><p>Không có bản ghi trace để mở. Telemetry v1 định nghĩa sự kiện, không cấp API đọc.</p><details><summary>Các trường dự kiến được phép</summary><p>Trace ID, bước xử lý, thời gian và lỗi đã lọc; không có prompt, kết quả tool thô hay suy luận nội bộ.</p></details></section>
    </div>`,
  };

  function renderBoard() {
    const mode = /** @type {HTMLSelectElement} */ (byId('board-mode')).value;
    const items = byId('board-items');
    items.innerHTML = `<ul class="lb-list ${mode === 'board' ? 'lb-grid' : ''}">${F.cards.map(card => {
      const label = mode === 'calendar' ? card.agenda : mode === 'workforce' ? card.owner : card.group;
      return `<li><strong>${label}</strong><p>${card.title}</p><p class="lb-note">${card.note}</p></li>`;
    }).join('')}</ul>`;
  }
  /** @param {'heading'|'notice'|undefined} [focus] */
  function render(focus) {
    const state = /** @type {keyof typeof F.stateText|'ready'} */ (selector.value);
    nav.forEach(button => {
      if (button.getAttribute('data-role') === role) button.setAttribute('aria-current', 'page');
      else button.removeAttribute('aria-current');
    });
    byId('eyebrow').textContent = F.roleInfo[role][0];
    heading.textContent = F.roleInfo[role][1];
    view.replaceChildren();
    view.setAttribute('aria-busy', String(state === 'loading'));
    announcement.textContent = '';
    if (state !== 'ready') {
      const [title, detail] = F.stateText[state];
      view.innerHTML = `<section class="lb-card" aria-labelledby="notice"><p class="lb-kicker">TÌNH HUỐNG KIỂM THỬ</p><h2 id="notice" tabindex="-1">${title}</h2><p>${detail}</p>${state === 'loading' ? '<div class="lb-skeleton" aria-hidden="true"></div>' : ''}</section>`;
      if (focus === 'notice' && state === 'permission') byId('notice').focus();
      else if (focus !== 'heading') announcement.textContent = title;
    } else {
      view.innerHTML = screens[role]();
      if (role === 'admin') {
        byId('board-mode').addEventListener('change', renderBoard);
        renderBoard();
      } else if (role === 'customer') {
        const date = /** @type {HTMLSelectElement} */ (byId('intake-date'));
        date.addEventListener('change', () => {
          byId('intake-help').textContent = date.value === 'check'
            ? 'Khi có tài liệu, so ngày thông báo với ngày chấm dứt. Chưa gửi dữ liệu.'
            : 'Cần làm rõ ngày sự kiện trước khi đánh giá.';
        });
      }
    }
    if (focus === 'heading') heading.focus();
  }
  nav.forEach(button => button.addEventListener('click', () => {
    role = /** @type {Role} */ (button.getAttribute('data-role'));
    render('heading');
  }));
  selector.addEventListener('change', () => render('notice'));
  byId('story-theme').addEventListener('change', event => {
    document.documentElement.dataset.theme = /** @type {HTMLSelectElement} */ (event.target).value;
  });
  render();
})();
