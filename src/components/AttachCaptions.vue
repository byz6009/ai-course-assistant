<script setup>
import { ref } from 'vue'
import SpeechInput from './SpeechInput.vue'
import { readCaptionFile } from '../utils/speech'
import { request, useCourseStore } from '../composables/useCourseStore'

const props = defineProps({ replay: Object })
const emit = defineEmits(['open'])
const { data, load } = useCourseStore()
const method = ref('speech')
const filename = ref('字幕.srt')
const content = ref('')
const saving = ref(false)
const processing = ref(false)
const error = ref('')
function changeMethod() { content.value = error.value = ''; filename.value = '字幕.srt' }
async function readFile(event) {
  const file = event.target.files?.[0]
  if (!file) return
  content.value = error.value = ''
  processing.value = true
  try { content.value = await readCaptionFile(file); filename.value = file.name }
  catch (e) { error.value = e.message }
  finally { processing.value = false }
}
async function save() {
  if (!content.value.trim() || processing.value || saving.value) return
  error.value = ''
  saving.value = true
  try {
    const result = await request(`/api/replays/${props.replay.id}/captions`, {
      method: 'POST', body: JSON.stringify({ filename: filename.value, content: content.value }),
    })
    await load()
    if (data.error) throw new Error(data.error)
    emit('open', result.id)
  } catch (e) { error.value = e.message }
  finally { saving.value = false }
}
</script>

<template>
  <details class="attach-captions">
    <summary>为这条回放添加字幕</summary>
    <fieldset :disabled="saving">
      <label>补充字幕的方式<select v-model="method" :disabled="processing" @change="changeMethod"><option value="speech">从视频声音生成字幕</option><option value="file">导入 SRT / VTT</option></select></label>
      <SpeechInput v-if="method === 'speech'" :original-name="replay.filename" :start="replay.sampling?.start || 0"
        :end="replay.sampling?.end || replay.duration" @ready="value => { filename = value.filename; content = value.content }"
        @reset="content = ''" @busy="processing = $event" />
      <label v-else>选择要补充的字幕文件<input type="file" accept=".srt,.vtt" :disabled="processing" @change="readFile" /></label>
      <label>核对补充字幕<textarea v-model="content" rows="4" placeholder="带时间的字幕将显示在这里，也可粘贴 SRT 内容" /></label>
      <button type="button" class="primary" :disabled="processing || !content.trim() || saving" @click="save">保存字幕并打开联合回放</button>
      <p class="meta">字幕与原画面将组成一条联合回放，原记录和历史摘要会保留。</p>
      <p v-if="error" class="note block" role="alert">{{ error }}</p>
    </fieldset>
  </details>
</template>

<style scoped>
.attach-captions { margin: 10px 0; }
.attach-captions summary { cursor: pointer; font-weight: 600; }
.attach-captions fieldset, .attach-captions label { display: grid; gap: 8px; min-width: 0; }
.attach-captions fieldset { margin-top: 8px; border: 0; padding: 0; }
.attach-captions button { justify-self: start; }
</style>
