(() => {
  'use strict';
  function wavBlob(chunks) {
    const size = chunks.reduce((sum, chunk) => sum + chunk.byteLength, 0);
    const header = new DataView(new ArrayBuffer(44));
    for (const [offset, tag] of [[0, 'RIFF'], [8, 'WAVE'], [12, 'fmt '], [36, 'data']]) {
      for (let i = 0; i < 4; i++) header.setUint8(offset + i, tag.charCodeAt(i));
    }
    for (const [offset, value] of [[4, 36 + size], [16, 16], [24, 16000], [28, 32000], [40, size]]) {
      header.setUint32(offset, value, true);
    }
    for (const [offset, value] of [[20, 1], [22, 1], [32, 2], [34, 16]]) header.setUint16(offset, value, true);
    return new Blob([header.buffer, ...chunks], {type:'audio/wav'});
  }

  function attachVoice(textarea, {baseUrl, headers, protocols, button: existingButton, onText, renderButton} = {}) {
    const base = new URL((baseUrl || '/api/voice').replace(/\/$/, '') + '/', location.href);
    const endpoint = name => new URL(name, base);
    const button = existingButton || document.createElement('button');
    button.classList.add('lawvn-voice-button');
    button.type = 'button';
    const preview = document.createElement('span');
    preview.className = 'lawvn-voice-partial';
    preview.style.opacity = '0.7';
    preview.style.whiteSpace = 'pre-wrap';
    preview.setAttribute('aria-label', 'Bản chép tạm');
    const status = document.createElement('span');
    status.className = 'lawvn-voice-status';
    status.setAttribute('role', 'status');
    if (existingButton) textarea.after(preview, status);
    else textarea.after(preview, button, status);
    const message = text => { status.textContent = text; };
    const partial = (text = '') => { preview.textContent = text; preview.hidden = !text; };
    let active;
    const micState = recording => {
      const label = recording ? 'Dừng đọc' : 'Bắt đầu đọc';
      if (renderButton) renderButton(button, recording);
      else button.textContent = recording ? label : `🎙 ${label}`;
      button.setAttribute('aria-label', label);
      button.setAttribute('aria-pressed', String(recording));
    };
    const idle = () => {
      micState(false);
      button.disabled = false;
      partial();
    };
    idle();

    function begin() {
      if (active || button.disabled || textarea.disabled || textarea.readOnly) return;
      button.disabled = true;
      textarea.readOnly = true;
      return active = {base: textarea.value, start: textarea.selectionStart, end: textarea.selectionEnd,
        text: '', frames: [], abort: new AbortController()};
    }

    function insert(session, text) {
      if (!text) return;
      session.text = [session.text, text].filter(Boolean).join(' ');
      const left = session.base.slice(0, session.start);
      const right = session.base.slice(session.end);
      const prefix = left && !/\s$/.test(left) ? ' ' : '';
      const suffix = right && !/^\s/.test(right) ? ' ' : '';
      const room = textarea.maxLength < 0 ? Infinity : Math.max(0, textarea.maxLength - left.length - right.length);
      const inserted = (prefix + session.text + suffix).slice(0, room);
      if (!inserted) return;
      const setValue = Object.getOwnPropertyDescriptor(HTMLTextAreaElement.prototype, 'value').set;
      setValue.call(textarea, left + inserted + right);
      textarea.setSelectionRange(left.length + inserted.length, left.length + inserted.length);
      textarea.dispatchEvent(new Event('input', {bubbles:true}));
      onText?.();
    }

    function release(session) {
      clearTimeout(session.timer);
      if (session.node) session.node.port.onmessage = null;
      session.media?.getTracks().forEach(track => track.stop());
      session.media = null;
      if (session.context && session.context.state !== 'closed') session.context.close().catch(() => {});
      session.context = null;
    }

    function finish(session, text) {
      if (active !== session) return;
      active = undefined;
      release(session);
      clearTimeout(session.closeTimer);
      session.socket?.close();
      session.abort.abort();
      textarea.readOnly = false;
      idle();
      message(text);
    }

    async function upload(session, file, name) {
      message('Đang chép lời…');
      try {
        const body = new FormData();
        body.append('file', file, name);
        const response = await fetch(endpoint('asr'), {method:'POST', headers, body, signal:session.abort.signal});
        const data = await response.json();
        if (!response.ok) throw Error(typeof data.detail === 'string' ? data.detail : `HTTP ${response.status}`);
        if (active !== session) return;
        session.text = ''; // Thay cả phần WS đã chốt, không nhân đôi.
        insert(session, data.text);
        finish(session, data.text ? 'Đã chép lời. Có thể sửa trước khi gửi.' : 'Không tìm thấy lời nói.');
      } catch (error) { finish(session, error.message || 'Không chép được bản ghi.'); }
    }

    function fallback(session) {
      if (active !== session || session.fallback) return;
      session.fallback = true;
      clearTimeout(session.closeTimer);
      session.socket?.close();
      partial();
      if (!session.frames.length) { finish(session, 'Chưa ghi được âm thanh.'); return; }
      upload(session, wavBlob(session.frames), 'ghi-am.wav');
    }

    function fail(session) {
      if (active !== session || session.failed || session.fallback) return;
      session.failed = true;
      session.socket?.close();
      partial();
      if (session.stopped) fallback(session);
      else message('Mất kết nối trực tiếp; sẽ chép lời sau khi dừng.');
    }

    function send(session, payload) {
      try { session.socket.send(payload); }
      catch { fail(session); }
    }

    function stop(session) {
      if (session.stopped || active !== session) return;
      session.stopped = true;
      release(session);
      button.disabled = true;
      micState(false);
      message('Đang chốt bản chép…');
      if (session.failed || !session.socket || session.socket.readyState !== WebSocket.OPEN) {
        fallback(session);
        return;
      }
      session.closeTimer = setTimeout(() => fallback(session), 25000);
      send(session, JSON.stringify({type:'stop'}));
    }

    function connect(session) {
      try {
        const url = endpoint('asr/stream');
        url.protocol = url.protocol === 'https:' ? 'wss:' : 'ws:';
        const socket = session.socket = new WebSocket(url, protocols);
        socket.onopen = () => {
          for (const bytes of session.frames) {
            if (active !== session || session.failed || session.fallback) break;
            send(session, bytes);
          }
        };
        socket.onmessage = event => {
          if (active !== session || session.fallback || session.failed) return;
          let data;
          try { data = JSON.parse(event.data); } catch { fail(session); return; }
          if (data.type === 'partial') partial(data.text);
          if (data.type === 'final') { partial(); insert(session, data.text); }
          if (data.type === 'error') fail(session);
        };
        socket.onerror = () => fail(session);
        socket.onclose = event => {
          if (event.code === 1000 && !session.failed && !session.fallback) {
            finish(session, 'Đã dừng. Có thể sửa bản chép trước khi gửi.');
          } else fail(session);
        };
      } catch { fail(session); }
    }

    button.onclick = async () => {
      if (active) { if (!button.disabled) stop(active); return; }
      if (!navigator.mediaDevices?.getUserMedia || !window.AudioWorkletNode) {
        message('Không mở được micro: cần trình duyệt có AudioWorklet và trang HTTPS hoặc localhost.');
        return;
      }
      const session = begin();
      if (!session) return;
      message('Đang mở micro…');
      try {
        const context = session.context = new AudioContext();
        await context.resume();
        if (active !== session) return;
        const media = await navigator.mediaDevices.getUserMedia({audio:{channelCount:1}});
        if (active !== session) { media.getTracks().forEach(track => track.stop()); return; }
        session.media = media;
        await context.audioWorklet.addModule(endpoint('lawvn-voice-worklet.js').href);
        if (active !== session) return;
        const node = session.node = new AudioWorkletNode(context, 'lawvn-dictation', {
          channelCount:1, channelCountMode:'explicit',
        });
        node.port.onmessage = event => {
          if (session.stopped || active !== session) return;
          session.frames.push(event.data);
          if (!session.failed && session.socket?.readyState === WebSocket.OPEN) send(session, event.data);
          if (session.frames.length >= 5900) stop(session);
        };
        connect(session);
        context.createMediaStreamSource(media).connect(node).connect(context.destination);
        session.timer = setTimeout(() => stop(session), 118000);
        button.disabled = false;
        micState(true);
        message(session.failed ? 'Đang ghi âm; sẽ chép lời sau khi dừng.' : 'Đang nghe…');
      } catch (err) {
        const reason = {NotAllowedError:'trình duyệt hoặc hệ điều hành đang chặn quyền micro',
          NotFoundError:'không thấy thiết bị micro', NotReadableError:'thiết bị micro bận hoặc không đọc được'};
        finish(session, `Không mở được micro${err?.name ? ` (${err.name}${reason[err.name] ? ': ' + reason[err.name] : ''})` : ''}.`);
      }
    };

    const drag = event => {
      if (Array.from(event.dataTransfer?.types || []).includes('Files')) event.preventDefault();
    };
    const drop = event => {
      const files = event.dataTransfer?.files;
      if (!files?.length) return;
      // Chỉ nhận tệp ghi âm; PDF/ảnh để nguyên cho luồng đính kèm của app chủ.
      const audio = f => (f.type || '').startsWith('audio/') || /\.(m4a|mp3|wav|webm|ogg|oga|opus|flac|aac|mp4)$/i.test(f.name);
      if (!Array.from(files).every(audio)) return;
      event.preventDefault();
      event.stopPropagation();
      if (files.length !== 1) { message('Mỗi lượt chỉ chép một tệp ghi âm.'); return; }
      const [file] = files;
      if (file.size > 15 * 1024 * 1024) { message('Tệp vượt 15 MiB.'); return; }
      const session = begin();
      if (session) upload(session, file, file.name);
    };
    textarea.addEventListener('dragover', drag);
    textarea.addEventListener('drop', drop);
    return {
      get busy() { return Boolean(active); },
      destroy() {
        if (active) finish(active, '');
        button.onclick = null;
        textarea.removeEventListener('dragover', drag);
        textarea.removeEventListener('drop', drop);
        for (const element of [preview, status]) element.remove();
        if (!existingButton) button.remove();
      },
    };
  }

  window.attachVoice = attachVoice;
})();
