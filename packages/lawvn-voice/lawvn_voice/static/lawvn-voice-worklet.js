'use strict';
// Box-filter resampling: integrate the fractional input samples in each 16 kHz output interval.
class DictationProcessor extends AudioWorkletProcessor {
  constructor() {
    super();
    this.capacity = sampleRate;
    this.used = 0;
    this.sum = 0;
    this.frame = new DataView(new ArrayBuffer(640));
    this.offset = 0;
  }
  process(inputs) {
    const mono = inputs[0]?.[0];
    if (!mono) return true;
    for (const sample of mono) {
      let left = 16000;
      while (left > 0) {
        const available = this.capacity - this.used;
        const take = Math.min(available, left);
        this.sum += sample * take;
        left -= take;
        if (take < available) { this.used += take; continue; }
        const value = Math.max(-1, Math.min(1, this.sum / this.capacity));
        this.frame.setInt16(this.offset, value * (value < 0 ? 32768 : 32767), true);
        this.offset += 2;
        this.sum = this.used = 0;
        if (this.offset === this.frame.byteLength) {
          const bytes = this.frame.buffer;
          this.port.postMessage(bytes, [bytes]);
          this.frame = new DataView(new ArrayBuffer(640));
          this.offset = 0;
        }
      }
    }
    return true;
  }
}
registerProcessor('lawvn-dictation', DictationProcessor);
