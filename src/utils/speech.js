const RATE = 16000
const CHUNK = RATE * 60

function timestamp(seconds) {
  const ms = Math.round(seconds * 1000)
  const sec = Math.floor(ms / 1000)
  return [Math.floor(sec / 3600), Math.floor(sec / 60) % 60, sec % 60]
    .map(n => String(n).padStart(2, '0')).join(':') + ',' + String(ms % 1000).padStart(3, '0')
}

export function makeSrt(cues) {
  return cues.map((c, i) => `${i + 1}\n${timestamp(c.start)} --> ${timestamp(c.end)}\n${c.text}`).join('\n\n')
}

function pcmWav(audio, first, stop) {
  const frames = stop - first
  const buffer = new ArrayBuffer(44 + frames * 2)
  const view = new DataView(buffer)
  const tag = (offset, text) => { for (let i = 0; i < text.length; i++) view.setUint8(offset + i, text.charCodeAt(i)) }
  tag(0, 'RIFF'); view.setUint32(4, 36 + frames * 2, true); tag(8, 'WAVE'); tag(12, 'fmt ')
  view.setUint32(16, 16, true); view.setUint16(20, 1, true); view.setUint16(22, 1, true)
  view.setUint32(24, RATE, true); view.setUint32(28, RATE * 2, true)
  view.setUint16(32, 2, true); view.setUint16(34, 16, true); tag(36, 'data'); view.setUint32(40, frames * 2, true)
  const channels = Array.from({ length: audio.numberOfChannels }, (_, i) => audio.getChannelData(i))
  for (let i = 0; i < frames; i++) {
    let value = 0
    for (const channel of channels) value += channel[first + i]
    const mono = Math.max(-1, Math.min(1, value / channels.length))
    view.setInt16(44 + i * 2, Math.round(mono * (mono < 0 ? 32768 : 32767)), true)
  }
  return buffer
}

export async function transcribeMedia(file, { start = 0, end, language, signal, progress }) {
  progress('正在本机读取音轨…')
  const decoder = new OfflineAudioContext(1, 1, RATE)
  let audio
  try { audio = await decoder.decodeAudioData(await file.arrayBuffer()) }
  catch { throw new Error('无法读取音轨。请使用带声音的 MP4、WebM 或 WAV，也可导入 SRT/VTT。') }
  signal.throwIfAborted()
  const from = Number(start || 0)
  const to = end == null || end === '' ? audio.duration : Number(end)
  if (!(Number.isFinite(from) && Number.isFinite(to) && from >= 0 && from < to && from < audio.duration)) {
    throw new Error('选段内没有可识别的音轨，请检查起止时间。')
  }
  const first = Math.round(from * RATE)
  const stop = Math.min(audio.length, Math.round(to * RATE))
  const total = Math.ceil((stop - first) / CHUNK)
  const cues = []
  for (let at = first, part = 1; at < stop; at += CHUNK, part++) {
    signal.throwIfAborted()
    progress(`正在本机识别语音（${part}/${total}）…`)
    const until = Math.min(stop, at + CHUNK)
    const response = await fetch('/api/speech/transcribe?language=' + encodeURIComponent(language), {
      method: 'POST', headers: { 'Content-Type': 'audio/wav' }, signal, body: pcmWav(audio, at, until),
    })
    const result = await response.json()
    if (!response.ok) throw new Error(result.error || '语音识别失败，请重试。')
    for (const cue of result.cues) {
      const low = Math.round((at / RATE + cue.start) * 1000)
      const high = Math.min(Math.round((at / RATE + cue.end) * 1000), Math.floor(until * 1000 / RATE))
      if (high > low) cues.push({ start: low / 1000, end: high / 1000, text: cue.text })
    }
  }
  if (!cues.length) throw new Error('所选时段没有识别到人声。请检查原视频是否静音，或选择字幕文件。')
  return { filename: file.name.replace(/\.[^.]+$/, '') + '.srt', content: makeSrt(cues), count: cues.length }
}

export async function readCaptionFile(file) {
  if (!/\.(srt|vtt)$/i.test(file.name) || file.size > 5 * 1024 * 1024) throw new Error('请选择不超过 5 MiB 的 SRT 或 VTT 字幕。')
  try { return new TextDecoder('utf-8', { fatal: true }).decode(await file.arrayBuffer()) }
  catch { throw new Error('无法读取 UTF-8 字幕，请转换编码后重试。') }
}
