'use strict';
const assert = require('node:assert/strict');
const {readFileSync} = require('node:fs');
const vm = require('node:vm');
const {Blob} = require('node:buffer');

const dir = require('node:path').join(__dirname, '../lawvn_voice/static');
const worklet = readFileSync(dir + '/lawvn-voice-worklet.js', 'utf8');
for (const rate of [44100, 48000]) {
  let Processor;
  const frames = [];
  class Worklet {
    constructor() { this.port = {postMessage: bytes => frames.push(bytes)}; }
  }
  vm.runInNewContext(worklet, {sampleRate:rate, AudioWorkletProcessor:Worklet,
    registerProcessor:(_, cls) => { Processor = cls; }});
  const processor = new Processor();
  const samples = new Float32Array(rate / 10).fill(0.5);
  for (let start = 0; start < samples.length; start += 128) processor.process([[samples.slice(start, start + 128)]]);
  assert.equal(frames.length, 5);
  for (const bytes of frames) {
    assert.equal(bytes.byteLength, 640);
    const pcm = new DataView(bytes);
    for (let i = 0; i < 640; i += 2) assert.ok(Math.abs(pcm.getInt16(i, true) - 16384) <= 1);
  }
}

async function main() {
  class Textarea {
    handlers = {};
    value_ = 'Đầu MỤC Cuối';
    maxLength = 6000;
    selectionStart = 4;
    selectionEnd = 7;
    inputs = 0;
    get value() { return this.value_; }
    set value(text) { this.value_ = text; }
    setSelectionRange(start, end) { this.selectionStart = start; this.selectionEnd = end; }
    addEventListener(event, handler) { this.handlers[event] = handler; }
    removeEventListener(event) { delete this.handlers[event]; }
    dispatchEvent(event) { assert.equal(event.type, 'input'); this.inputs++; }
    after(...children) { this.children = children; }
  }
  const field = new Textarea();
  let socket, node, ended = 0;
  const fetches = [];
  const media = {getTracks: () => [{stop: () => ended++}]};
  class AudioContext {
    audioWorklet = {addModule: async url => assert.equal(url, 'https://localhost/demo/lawvn-voice-worklet.js')};
    resume = async () => {};
    close = async () => { this.state = 'closed'; };
    createMediaStreamSource = () => ({connect: target => target});
  }
  class AudioWorkletNode {
    port = {};
    constructor() { node = this; }
    connect() {}
  }
  class WebSocket {
    static OPEN = 1;
    readyState = 0;
    sends = [];
    constructor(url, protocols) { socket = this; this.url = url; this.protocols = protocols; }
    send(bytes) { this.sends.push(bytes); }
    close() { this.readyState = 3; }
    open() { this.readyState = 1; this.onopen(); }
    receive(msg) { this.onmessage({data:JSON.stringify(msg)}); }
  }
  class FormData { append(key, ...args) { this[key] = args; } }
  const navigator = {mediaDevices:{getUserMedia:async () => media}};
  const window = {AudioWorkletNode};
  const context = {document:{createElement: () => ({setAttribute() {}, classList:{add() {}}, style:{}, remove() {}})}, navigator, window,
    location:{href:'https://localhost/'}, HTMLTextAreaElement:Textarea, Event, AbortController,
    AudioContext, AudioWorkletNode, WebSocket, FormData, URL, Blob,
    fetch:async (url, opts) => {
      fetches.push([url.href, opts]);
      return {ok:true, json:async () => ({text:opts.body.file[1] === 'ghi-am.wav' ? 'fallback' : 'từ tệp'})};
    }, setTimeout:() => 0, clearTimeout:() => {}};
  vm.runInNewContext(readFileSync(dir + '/lawvn-voice.js', 'utf8'), context);
  const headers = {'X-LawVN-Demo-Account':'lawyer-a'};
  const protocols = ['lawvn-demo.lawyer-a'];
  const voice = window.attachVoice(field, {baseUrl:'/demo', headers, protocols});
  const [partial, button, status] = field.children;
  await button.onclick();
  socket.open();
  assert.equal(socket.url.href, 'wss://localhost/demo/asr/stream');
  node.port.onmessage({data:new ArrayBuffer(640)});
  socket.receive({type:'partial', text:'tạm'});
  assert.equal(field.value, 'Đầu MỤC Cuối');
  assert.equal(partial.textContent, 'tạm');
  assert.equal(voice.busy, true);
  socket.receive({type:'final', text:'đã chốt'});
  assert.equal(field.value, 'Đầu đã chốt Cuối');
  assert.equal(field.inputs, 1);
  await button.onclick();
  assert.equal(socket.sends.at(-1), '{"type":"stop"}');
  socket.onclose({code:1000});
  assert.equal(field.readOnly, false);
  assert.equal(fetches.length, 0);
  assert.equal(ended, 1);

  field.setSelectionRange(4, 11);
  await button.onclick();
  socket.open();
  node.port.onmessage({data:new ArrayBuffer(640)});
  socket.receive({type:'final', text:'không nhân đôi'});
  socket.onerror();
  await button.onclick();
  await new Promise(setImmediate);
  assert.equal(field.value, 'Đầu fallback Cuối');
  const [url, options] = fetches[0];
  assert.equal(options.headers, headers);
  assert.equal(socket.protocols, protocols);
  assert.equal(url, 'https://localhost/demo/asr');
  const [wav, filename] = options.body.file;
  assert.equal(filename, 'ghi-am.wav');
  const raw = Buffer.from(await wav.arrayBuffer());
  assert.equal(raw.toString('ascii', 0, 4), 'RIFF');
  assert.equal(raw.readUInt32LE(24), 16000);
  assert.equal(raw.readUInt32LE(40), 640);

  field.setSelectionRange(4, 12);
  const file = Object.assign(new Blob(['audio'], {type:'audio/wav'}), {name:'file.wav'});
  let prevented = false, stopped = false;
  field.handlers.drop({preventDefault() { prevented = true; }, stopPropagation() { stopped = true; },
    dataTransfer:{files:[file]}});
  await new Promise(setImmediate);
  assert.ok(prevented && stopped);
  assert.equal(fetches[1][0], 'https://localhost/demo/asr');
  assert.equal(field.value, 'Đầu từ tệp Cuối');

  navigator.mediaDevices.getUserMedia = async () => { throw new DOMException('', 'NotAllowedError'); };
  await button.onclick();
  assert.match(status.textContent, /NotAllowedError:.*quyền micro/);
  assert.equal(voice.busy, false);
  voice.destroy();
  assert.deepEqual(field.handlers, {});
}
main().catch(error => { console.error(error); process.exitCode = 1; });
