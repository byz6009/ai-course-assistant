export function framePath(replayId, cue) {
  return `/api/replays/${cue.sourceReplayId || replayId}/frames/${cue.sourceCueId || cue.id}`
}

export function evidenceTime(value) {
  const ms = Math.round(value * 1000)
  const sec = Math.floor(ms / 1000)
  const clock = [Math.floor(sec / 3600), Math.floor(sec / 60) % 60, sec % 60]
    .map(n => String(n).padStart(2, '0')).join(':')
  return ms % 1000 ? clock + '.' + String(ms % 1000).padStart(3, '0').replace(/0+$/, '') : clock
}

export function originLabel(cue, records = []) {
  const record = records.find(r => r.id === cue.sourceReplayId)
  return record ? record.title + ' · ' : ''
}

export async function exportEvidence(replay, result) {
  const images = {}
  const chapters = result.chapters.map(chapter => ({ ...chapter, citations: chapter.citations.map(cue => {
    if (cue.kind !== 'frame') return cue
    const imageRef = framePath(replay.id, cue)
    images[imageRef] = null
    return { ...cue, imageRef }
  }) }))
  for (const path of Object.keys(images)) {
    const response = await fetch(path, { signal: AbortSignal.timeout(30000) })
    if (!response.ok || response.headers.get('Content-Type') !== 'image/jpeg') throw new Error('引用画面读取失败，请重试导出。')
    const blob = await response.blob()
    images[path] = await new Promise((resolve, reject) => {
      const reader = new FileReader()
      reader.onload = () => resolve(reader.result)
      reader.onerror = () => reject(new Error('画面读取失败，请重试导出。'))
      reader.readAsDataURL(blob)
    })
  }
  return { replayId: replay.id, title: replay.title, filename: replay.filename, sourceUrl: replay.sourceUrl,
    courseId: replay.courseId, sourceRecords: replay.sourceRecords, ...result, chapters,
    ...(Object.keys(images).length ? { images } : {}) }
}
