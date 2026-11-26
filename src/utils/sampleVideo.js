export const MAX_FRAMES = 24

export function samplingPlan(duration, options) {
  if (!Number.isFinite(duration) || duration <= 0 || duration > 86400) {
    throw new Error('视频时长须在 24 小时以内。')
  }
  const start = Number(options.start || 0)
  const end = options.end === '' || options.end == null ? duration : Number(options.end)
  const limit = Number(options.limit)
  if (!(0 <= start && start < end && end <= duration)) {
    throw new Error(`取样范围须在 0 至 ${duration.toFixed(3)} 秒内，结束须晚于开始。`)
  }
  if (!Number.isInteger(limit) || limit < 1 || limit > MAX_FRAMES) {
    throw new Error(`取样上限须为 1 至 ${MAX_FRAMES} 的整数。`)
  }
  const first = Math.ceil(start * 1000 - 1e-8)
  const stop = Math.ceil(end * 1000 - 1e-8)
  const span = stop - first
  if (span < 1) throw new Error('所选范围内没有可取样的毫秒时间点。')
  const sampling = { mode: options.mode, start, end, limit }
  let times, limited = false
  if (options.mode === 'interval') {
    const interval = Number(options.interval)
    if (!Number.isFinite(interval) || interval < 0.001 || interval > 86400) {
      throw new Error('取样间隔须在 0.001 至 86400 秒之间。')
    }
    const step = Math.round(interval * 1000)
    sampling.interval = step / 1000
    const count = Math.ceil(span / step)
    limited = count > limit
    times = Array.from({ length: Math.min(count, limit) }, (_, i) => (first + i * step) / 1000)
  } else if (options.mode === 'uniform') {
    const count = Math.min(limit, span)
    times = Array.from({ length: count }, (_, i) => (first + Math.floor((i + 0.5) * span / count)) / 1000)
  } else {
    throw new Error('请选择取样方式。')
  }
  return { sampling, times, limited }
}

function mediaEvent(video, name, start) {
  return new Promise((resolve, reject) => {
    const clear = () => {
      clearTimeout(timer)
      video.removeEventListener(name, ready)
      video.removeEventListener('error', failed)
    }
    const ready = () => { clear(); resolve() }
    const failed = () => { clear(); reject(new Error('视频解码失败或等待超时，请使用浏览器可播放的 MP4 或 WebM。')) }
    const timer = setTimeout(failed, 20000)
    video.addEventListener(name, ready)
    video.addEventListener('error', failed)
    try { start() } catch { failed() }
  })
}

export async function sampleVideo(file, options, progress) {
  const video = document.createElement('video')
  video.preload = 'auto'
  video.muted = true
  const url = URL.createObjectURL(file)
  try {
    await mediaEvent(video, 'loadeddata', () => { video.src = url })
    const duration = video.duration
    const { sampling, times, limited } = samplingPlan(duration, options)
    if (!video.videoWidth) throw new Error('所选文件没有可读取的视频画面。')
    const canvas = document.createElement('canvas')
    const scale = Math.min(1, 1440 / Math.max(video.videoWidth, video.videoHeight))
    canvas.width = Math.max(1, Math.round(video.videoWidth * scale))
    canvas.height = Math.max(1, Math.round(video.videoHeight * scale))
    const context = canvas.getContext('2d')
    const frames = []
    for (const at of times) {
      if (video.currentTime !== at) await mediaEvent(video, 'seeked', () => { video.currentTime = at })
      context.drawImage(video, 0, 0, canvas.width, canvas.height)
      const jpeg = canvas.toDataURL('image/jpeg', 0.76).split(',')[1]
      frames.push({ time: at, jpeg })
      progress(frames.length, times.length)
    }
    return { frames, duration, sampling, limited }
  } finally {
    video.removeAttribute('src')
    video.load()
    URL.revokeObjectURL(url)
  }
}
