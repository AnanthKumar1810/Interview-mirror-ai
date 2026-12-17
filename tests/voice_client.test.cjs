const { test } = require("node:test");
const assert = require("node:assert/strict");
const fs = require("node:fs");
const vm = require("node:vm");
for (const dir of ["static", "frontend/public"]) {
  function setup() {
    const window = {};
    vm.runInNewContext(fs.readFileSync(dir + "/realtime-client.js", "utf8"), {
      window,
      EventTarget,
      Event,
      CustomEvent,
      ArrayBuffer,
      Uint8Array,
      DataView,
    });
    const c = new window.RealtimeInterviewClient();
    const sent = [];
    c._send = (msg) => sent.push(msg.type);
    c.sendAudio = (frame) => sent.push(frame[0]);
    const input = (msg) =>
      c._handleIncomingMessage({ data: JSON.stringify(msg) });
    input({ type: "tts_audio_meta", generation_id: 1 });
    c._isSpeaking = true;
    return { c, sent, input };
  }
  test(dir + " rejects clicks and preserves onset after barge-in", () => {
    const { c, sent } = setup();
    for (const a of [5000, 0, 3000, 3100, 3200, 3300])
      c._captureFrame(new Int16Array(512).fill(a));
    assert.deepEqual(sent, [
      "playback_stop",
      "barge_in",
      3000,
      3100,
      3200,
      3300,
    ]);
  });
  test(dir + " ignores delayed playback and low noise", () => {
    const { c, sent } = setup();
    const pcm = Int16Array.from(
      { length: 512 },
      (_, i) => 6000 * Math.sin(i * 0.17),
    );
    c._ttsCtx = { currentTime: 0.072 };
    c._reference = [
      {
        startAt: 0,
        audioBuffer: {
          sampleRate: 16000,
          duration: 0.032,
          getChannelData: () => pcm,
        },
      },
    ];
    for (let i = 0; i < 6; i++) c._captureFrame(pcm);
    for (let i = 0; i < 20; i++) c._captureFrame(new Int16Array(512).fill(700));
    assert.deepEqual(sent, []);
  });
  test(
    dir + " drops late binary, stale metadata and asynchronous WAV decode",
    async () => {
      const { c, input } = setup();
      let played = 0;
      c._queueAudioBuffer = () => played++;
      c._ttsCtx = { currentTime: 0, decodeAudioData: async () => ({}) };
      const wav = Uint8Array.from(Buffer.from("RIFF0000WAVE")).buffer;
      c._handleIncomingMessage({ data: wav });
      c.bargeIn();
      input({ type: "tts_audio_meta", generation_id: 1 });
      c._handleIncomingMessage({ data: wav });
      await Promise.resolve();
      assert.equal(played, 0);
      input({ type: "tts_audio_meta", generation_id: 3 });
      c._handleIncomingMessage({ data: wav });
      await Promise.resolve();
      assert.equal(played, 1);
    },
  );
}
