import assert from 'node:assert/strict'
import { test } from 'node:test'
import { makeSrt, readCaptionFile, transcribeMedia } from '../src/utils/speech.js'

test('long speech is sent as bounded PCM chunks and subtitles keep their original timeline', async t => {
  const rate = 16000
  const total = rate * 125
  const samples = new Float32Array(total).fill(.5)
  const previous = Object.getOwnPropertyDescriptor(globalThis, 'OfflineAudioContext')
  globalThis.OfflineAudioContext = class {
    constructor(channels, length, sampleRate) { assert.equal(sampleRate, rate) }
    async decodeAudioData() {
      return { numberOfChannels: 1, getChannelData: () => samples, length: total, duration: 125 }
    }
  }
  t.after(() => {
    if (previous) Object.defineProperty(globalThis, 'OfflineAudioContext', previous)
    else delete globalThis.OfflineAudioContext
  })
  const chunks = []
  t.mock.method(globalThis, 'fetch', async (url, init) => {
    assert.equal(url, '/api/speech/transcribe?language=zh')
    assert.equal(init.headers['Content-Type'], 'audio/wav')
    const wav = new DataView(init.body)
    assert.equal(wav.getUint32(24, true), rate)
    assert.equal(wav.getUint16(22, true), 1)
    assert.equal(wav.getInt16(44, true), 16384)
    chunks.push((wav.byteLength - 44) / 2 / rate)
    return Response.json({ cues: [{ start: 0, end: 1.1, text: '口述' }] })
  })
  const video = new File(['audio'], '试验.mp4')
  const opts = { start: 3.125, end: 124, progress() {}, language: 'zh', signal: new AbortController().signal }
  const result = await transcribeMedia(video, opts)
  assert.deepEqual(chunks, [60, 60, .875])
  assert.equal(result.filename, '试验.srt')
  assert.equal(result.count, 3)
  assert.match(result.content, /00:00:03,125 --> 00:00:04,225/)
  assert.match(result.content, /00:01:03,125 --> 00:01:04,225/)
  assert.match(result.content, /00:02:03,125 --> 00:02:04,000/)
  await assert.rejects(transcribeMedia(video, { ...opts, start: 126 }), /选段/)
  assert.equal(chunks.length, 3)
})

test('subtitle text round trips with SRT timestamps and invalid files are rejected', async () => {
  const cue = makeSrt([{ start: .001, end: 3601.025, text: '复习' }])
  assert.equal(cue, '1\n00:00:00,001 --> 01:00:01,025\n复习')
  assert.equal(await readCaptionFile(new File([cue], '示例.srt')), cue)
  await assert.rejects(readCaptionFile(new File([''], 'bad.mp4')), /SRT/)
  await assert.rejects(readCaptionFile(new File([Uint8Array.of(0xff)], 'bad.vtt')), /UTF-8/)
})
