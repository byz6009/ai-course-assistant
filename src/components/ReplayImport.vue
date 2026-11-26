<script setup>
import { computed, reactive, ref, shallowRef, watch } from 'vue'
import { request, useCourseStore } from '../composables/useCourseStore'
import { usePlatform } from '../composables/usePlatform'
import sample from '../../examples/replay-demo.srt?raw'
import { MAX_FRAMES, sampleVideo } from '../utils/sampleVideo'
import { readCaptionFile } from '../utils/speech'
import SpeechInput from './SpeechInput.vue'

const emit = defineEmits(['imported'])
const { data, load } = useCourseStore()
const { state } = usePlatform()
const form = reactive({ courseId: '', newId: '', newName: '', title: '', filename: '课程字幕.srt', content: '', sourceUrl: '', duration: '' })
const useVideo = ref(false)
const useCaptions = ref(true)
const captionMethod = ref('file')
const spoken = reactive({ filename: '语音字幕.srt', content: '' })
const transcribing = ref(false)
const captionDraft = computed(() => captionMethod.value === 'speech' ? spoken : form)
const videoFile = shallowRef(null)
const sampled = shallowRef(null)
const options = reactive({ start: 0, end: '', mode: 'uniform', limit: 12, interval: 5 })
const busy = ref(false)
const error = ref('')
const note = ref('')
const preview = ref(null)
const isNew = computed(() => form.courseId === '__new__' || !data.courses.length)
const canPreview = computed(() => !transcribing.value && (useVideo.value || useCaptions.value) &&
  (!useVideo.value || sampled.value) && (!useCaptions.value || captionDraft.value.content.trim()))
const payload = computed(() => ({
  courseId: isNew.value ? form.newId : form.courseId, title: form.title, sourceUrl: form.sourceUrl,
  filename: useVideo.value ? videoFile.value?.name : captionDraft.value.filename,
  content: useCaptions.value ? captionDraft.value.content : '',
  durationSeconds: useVideo.value ? sampled.value?.duration : form.duration === '' ? null : Number(form.duration),
  ...(useVideo.value && sampled.value ? { sourceKind: 'video', frames: sampled.value.frames,
    sampling: sampled.value.sampling, captionFilename: useCaptions.value ? captionDraft.value.filename : '' } : {}),
}))
watch([payload, () => form.newName], () => { preview.value = null }, { flush: 'sync' })
watch(options, () => { sampled.value = null; note.value = ''; error.value = '' }, { flush: 'sync' })
watch([videoFile, useVideo, useCaptions, captionMethod, () => options.start, () => options.end], () => { spoken.content = '' }, { flush: 'sync' })
watch(() => [state.courseId, data.courses.length], () => {
  if (state.courseId !== 'all') form.courseId = state.courseId
  else if (!form.courseId) form.courseId = data.courses[0]?.id || '__new__'
}, { immediate: true })

async function extract() {
  if (!videoFile.value) return
  busy.value = true
  sampled.value = null
  error.value = note.value = ''
  try {
    sampled.value = await sampleVideo(videoFile.value, options, (i, n) => { note.value = `正在提取画面 ${i}/${n}` })
    const { frames, limited } = sampled.value
    note.value = `已提取 ${frames.length} 张画面。` + (limited ? '已达到数量上限，后续间隔点未取样。' : '')
  } catch (e) { error.value = e.message; note.value = '' }
  finally { busy.value = false }
}
function chooseVideo(event) {
  const file = event.target.files?.[0]
  if (!file) return
  if (!form.title || form.title === videoFile.value?.name.replace(/\.[^.]+$/, '')) form.title = file.name.replace(/\.[^.]+$/, '')
  videoFile.value = file
  extract()
}
async function readFile(event) {
  const file = event.target.files?.[0]
  if (!file) return
  busy.value = true
  error.value = note.value = ''
  try {
    form.content = await readCaptionFile(file)
    form.filename = file.name
    if (!form.title) form.title = file.name.replace(/\.[^.]+$/, '')
  } catch (e) { error.value = e.message; form.content = ''; event.target.value = '' }
  finally { busy.value = false }
}
function useTranscription(value) {
  Object.assign(spoken, { filename: value.filename, content: value.content })
  if (!form.title) form.title = value.filename.replace(/\.srt$/, '')
}
function example() {
  captionMethod.value = 'file'
  Object.assign(form, { courseId: '__new__', newId: 'stage3-demo', newName: '软件工程 · 合成演示课程',
    title: '需求、设计与测试的可追溯关系（合成示例）', filename: 'replay-demo.srt', content: sample, sourceUrl: '', duration: '' })
  note.value = '已填入合成字幕，预览并确认后保存。'
}
async function check() {
  if (!canPreview.value || busy.value) return
  busy.value = true
  error.value = note.value = ''
  try {
    if (isNew.value && !form.newName.trim()) throw new Error('请填写课程名称。')
    preview.value = await request('/api/replays/preview', { method: 'POST', body: JSON.stringify(payload.value) })
  } catch (e) { error.value = e.message }
  finally { busy.value = false }
}
async function save() {
  if (!preview.value || busy.value) return
  busy.value = true
  error.value = ''
  const body = payload.value
  try {
    if (isNew.value) await request('/api/courses', { method: 'POST', body: JSON.stringify({ id: form.newId, name: form.newName }) })
    const result = await request('/api/replays', { method: 'POST', body: JSON.stringify(body) })
    state.courseId = body.courseId
    await load()
    if (data.error) throw new Error(`来源已保存，但刷新失败：${data.error}`)
    note.value = result.duplicate ? '相同来源已经保存，已打开原记录。' : '来源已保存，可以生成摘要。'
    preview.value = null
    emit('imported', result.id)
  } catch (e) { error.value = e.message }
  finally { busy.value = false }
}
</script>

<template>
  <details class="detail replay-import" :open="!data.replays.length">
    <summary>导入一讲字幕或视频</summary>
    <form @submit.prevent="check">
      <fieldset :disabled="busy">
        <fieldset class="source-choices"><legend>导入来源（可多选）</legend>
          <label><input v-model="useVideo" type="checkbox" />视频画面</label>
          <label><input v-model="useCaptions" type="checkbox" />字幕</label>
        </fieldset>
        <p v-if="!useVideo && !useCaptions" class="meta">请选择至少一种来源。</p>
        <template v-if="useVideo">
          <div class="form-grid">
            <label>开始时间（秒）<input v-model.number="options.start" type="number" min="0" step="0.001" /></label>
            <label>结束时间（秒）<input v-model.number="options.end" type="number" min="0.001" step="0.001" placeholder="留空取到片尾" /></label>
            <label>取样方式<select v-model="options.mode"><option value="uniform">按数量均匀取样</option><option value="interval">按固定间隔取样</option></select></label>
            <label v-if="options.mode === 'interval'">取样间隔（秒）<input v-model.number="options.interval" type="number" min="0.001" step="0.001" required /></label>
            <label>取样上限（张）<input v-model.number="options.limit" type="number" min="1" :max="MAX_FRAMES" step="1" required /></label>
            <label>选择视频文件<input type="file" accept="video/*,.mp4,.webm" @change="chooseVideo" /></label>
          </div>
          <p class="meta">{{ options.mode === 'interval' ? '从开始时间起按间隔取样，到结束时间或张数上限即停止。' : '将所选时段均分，在各段中点取一张图。' }} 每段视频最多 {{ MAX_FRAMES }} 张。画面在本机提取。</p>
          <button v-if="videoFile && !sampled" type="button" class="ghost" @click="extract">按当前设置提取画面</button>
          <div v-if="sampled" class="video-samples" aria-label="采样预览">
            <figure v-for="frame in sampled.frames" :key="frame.time"><img :src="'data:image/jpeg;base64,' + frame.jpeg" alt="采样画面" /><figcaption>{{ frame.time }} 秒</figcaption></figure>
          </div>
        </template>
        <div class="form-grid">
          <label>所属课程<select v-model="form.courseId" required><option v-for="course in data.courses" :key="course.id" :value="course.id">{{ course.name }}</option><option value="__new__">新建课程</option></select></label>
          <label>回放标题<input v-model="form.title" required maxlength="200" /></label>
          <label v-if="isNew">课程编号<input v-model="form.newId" required maxlength="80" pattern="[A-Za-z0-9_\-]+" placeholder="例如 software-engineering" /></label>
          <label v-if="isNew">课程名称<input v-model="form.newName" required maxlength="200" /></label>
          <label>原始回放链接（可选）<input v-model="form.sourceUrl" type="url" maxlength="2000" placeholder="https://…" /></label>
          <label v-if="!useVideo && useCaptions">回放总时长（秒，可选）<input v-model="form.duration" type="number" min="0.001" max="86400" step="0.001" /></label>
          <template v-if="useCaptions">
            <label>字幕来源<select v-model="captionMethod"><option value="file">导入 SRT / VTT 或粘贴字幕</option><option value="speech">从视频声音生成字幕</option></select></label>
            <label v-if="captionMethod === 'file'">选择字幕文件<input type="file" accept=".srt,.vtt" @change="readFile" /></label>
            <label>字幕文件名<input v-model="captionDraft.filename" required maxlength="200" /></label>
          </template>
        </div>
        <SpeechInput v-if="useCaptions && captionMethod === 'speech'" :media="useVideo ? videoFile : null"
          :start="useVideo ? options.start : 0" :end="useVideo ? options.end : null"
          @ready="useTranscription"
          @reset="spoken.content = ''" @busy="transcribing = $event" />
        <label v-if="useCaptions" class="full-field">字幕内容（也可粘贴）<textarea v-model="captionDraft.content" rows="4" required /></label>
        <p v-if="useVideo && useCaptions" class="meta">联合导入会纳入与取样时段重叠的字幕，保留原始时间。</p>
        <div class="actions">
          <button type="submit" class="primary" :disabled="!canPreview">{{ useVideo ? '校验并预览视频来源' : '校验并预览字幕' }}</button>
          <button v-if="useCaptions && !useVideo" type="button" class="ghost" @click="example">填入合成示例</button>
        </div>
      </fieldset>
    </form>
    <div v-if="preview" class="preview-box">
      <h3>已识别 {{ preview.cueCount }} {{ useVideo ? '个来源片段' : '段字幕' }} · {{ preview.duration }} 秒</h3>
      <p v-for="cue in preview.sample" :key="cue.id" class="meta">{{ cue.start }}–{{ cue.end }} 秒 · {{ cue.text }}</p>
      <button class="primary" :disabled="busy || transcribing" @click="save">{{ useVideo && useCaptions ? '确认导入画面与字幕' : useVideo ? '确认导入视频画面' : '确认导入字幕' }}</button>
    </div>
    <p v-if="error" class="note block" role="alert">{{ error }}</p>
    <p v-if="note" class="note ok" role="status">{{ note }}</p>
  </details>
</template>

<style scoped>
.video-samples { display: flex; gap: .6rem; overflow-x: auto; }
.video-samples figure { flex: 0 0 150px; margin: 0; }
.video-samples img { width: 100%; }
.source-choices { margin-block: 1rem; }
.source-choices label { display: inline-flex; flex-direction: row; align-items: center; margin-right: 1.5rem; }
.source-choices input { width: auto; }
</style>
