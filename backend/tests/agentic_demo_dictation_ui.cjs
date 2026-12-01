'use strict';
const assert = require('node:assert/strict');
const {readFileSync} = require('node:fs');
const vm = require('node:vm');
const {Blob} = require('node:buffer');

const dir = process.argv[2];
const html = readFileSync(`${dir}/voice.html`, 'utf8');
const worklet = readFileSync(`${dir}/voice-worklet.js`, 'utf8');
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
  const el = {};
  for (const id of ['question','chat','role','lang','file','drop','record','send','history','partial','status']) {
    el[id] = {setAttribute() {}, classList:{add() {}, remove() {}}};
  }
  Object.assign(el.question, {value:'Gốc', maxLength:6000});
  el.role.value = 'admin';
  el.lang.value = 'en';
  let socket, node, ended = 0;
  const fetches = [];
  const media = {getTracks: () => [{stop: () => ended++}]};
  class AudioContext {
    audioWorklet = {addModule: async url => assert.equal(url, '/voice-worklet.js')};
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
    constructor(url) { socket = this; this.url = url; }
    send(bytes) { this.sends.push(bytes); }
    close() { this.readyState = 3; }
    open() { this.readyState = 1; this.onopen(); }
    receive(msg) { this.onmessage({data:JSON.stringify(msg)}); }
  }
  class FormData { append(key, ...args) { this[key] = args; } }
  const fetch = async (...args) => {
    fetches.push(args);
    return {ok:false, status:503, json:async () => ({detail:'Stub'})};
  };
  const context = {document:{getElementById:id => el[id]}, navigator:{mediaDevices:{getUserMedia:async () => media}},
    window:{AudioWorkletNode}, location:{href:'http://localhost:9000/', protocol:'http:'},
    AudioContext, AudioWorkletNode, WebSocket, FormData, fetch, URL, URLSearchParams, Blob,
    setTimeout:() => 0, clearTimeout:() => {}};
  vm.createContext(context);
  vm.runInContext(html.match(/<script>([\s\S]*?)<\/script>/)[1], context);
  await el.record.onclick();
  socket.open();
  assert.equal(socket.url.href, 'ws://localhost:9000/api/demo/asr/stream?role=admin&lang=en');
  node.port.onmessage({data:new ArrayBuffer(640)});
  socket.receive({type:'partial', text:'tạm'});
  assert.equal(el.question.value, 'Gốc');
  assert.equal(el.partial.textContent, 'tạm');
  socket.receive({type:'final', text:'đã chốt'});
  assert.equal(el.question.value, 'Gốc đã chốt');
  await el.record.onclick();
  assert.equal(socket.sends.at(-1), '{"type":"stop"}');
  socket.onclose({code:1000});
  assert.equal(el.question.readOnly, false);
  assert.equal(fetches.length, 0);
  assert.equal(ended, 1);
  el.question.value = 'Đã sửa';
  el.chat.onsubmit({preventDefault() {}});
  await new Promise(setImmediate);
  assert.equal(fetches[0][0], '/api/demo/chat');
  assert.equal(JSON.parse(fetches[0][1].body).question, 'Đã sửa');

  context.fetch = async (...args) => {
    fetches.push(args);
    return {ok:true, json:async () => ({text:'fallback'})};
  };
  await el.record.onclick();
  socket.open();
  node.port.onmessage({data:new ArrayBuffer(640)});
  socket.receive({type:'final', text:'không nhân đôi'});
  socket.onerror();
  await el.record.onclick();
  await new Promise(setImmediate);
  assert.equal(el.question.value, 'Đã sửa fallback');
  const [url, options] = fetches[1];
  assert.equal(url, '/api/demo/asr?lang=en');
  assert.equal(options.headers['X-Demo-Role'], 'admin');
  const [wav, filename] = options.body.file;
  assert.equal(filename, 'ghi-am.wav');
  const raw = Buffer.from(await wav.arrayBuffer());
  assert.equal(raw.toString('ascii', 0, 4), 'RIFF');
  assert.equal(raw.readUInt32LE(24), 16000);
  assert.equal(raw.readUInt32LE(40), 640);

  el.file.files = [{type:'audio/wav', name:'file.wav', size:640}];
  el.file.onchange();
  assert.equal(fetches[2][0], '/api/demo/chat/audio');
}
main().catch(error => { console.error(error); process.exitCode = 1; });
