<script setup>
import { computed, onBeforeUnmount, ref, shallowRef, watch } from 'vue'
import { transcribeMedia } from '../utils/speech'

const props = defineProps({ media: Object, start: [String, Number], end: [String, Number], originalName: String })
const emit = defineEmits(['ready', 'reset', 'busy'])
const localFile = shallowRef(null)
const file = computed(() => props.media || localFile.value)
const language = ref('zh')
const running = ref(false)
const status = ref('')
const error = ref('')
let current
function reset() {
  current?.abort()
  current = null
  running.value = false
  status.value = error.value = ''
  emit('busy', false)
  emit('reset')
}
watch([file, language, () => props.start, () => props.end], reset, { flush: 'sync' })
onBeforeUnmount(() => { current?.abort(); current = null; emit('busy', false) })
async function transcribe() {
  if (!file.value || running.value) return
  const controller = new AbortController()
  current = controller
  running.value = true
  emit('busy', true)
  error.value = ''
  try {
    const result = await transcribeMedia(file.value, { start: props.start, end: props.end,
      language: language.value, signal: controller.signal, progress: value => { if (current === controller) status.value = value } })
    if (current !== controller) return
    emit('ready', result)
    status.value = `已生成 ${result.count} 段字幕，请核对文字和时间后保存。`
  } catch (e) {
    if (current === controller) { error.value = e.message; status.value = '' }
  } finally {
    if (current === controller) { running.value = false; current = null; emit('busy', false) }
  }
}
</script>

<template>
  <div class="speech-input">
    <p class="meta" v-if="originalName">请选择原视频《{{ originalName }}》。已保存的采样图不含声音。</p>
    <p v-if="media" class="meta">使用已选文件《{{ media.name }}》的音轨。</p>
    <label v-else>选择含声音的视频或音频<input type="file" accept="video/*,audio/*,.mp4,.webm,.wav" @change="localFile = $event.target.files?.[0] || null" /></label>
    <label>语音语言<select v-model="language"><option value="zh">中文</option><option value="auto">自动识别</option><option value="en">英语</option><option value="ja">日语</option><option value="ko">韩语</option></select></label>
    <div class="actions">
      <button type="button" class="ghost" :disabled="!file || running" @click="transcribe">从视频声音生成字幕</button>
      <button v-if="running" type="button" class="ghost" @click="reset">取消转写</button>
    </div>
    <p v-if="status" role="status" class="meta">{{ status }}</p>
    <p v-if="error" role="alert" class="note block">{{ error }}</p>
  </div>
</template>

<style scoped>
.speech-input { display: grid; gap: 8px; margin: 9px 0; }
.speech-input label { display: grid; gap: 4px; justify-items: start; }
</style>
