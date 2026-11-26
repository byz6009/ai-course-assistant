<script setup>
import { computed, ref, watch } from 'vue'
import { request, useCourseStore } from '../composables/useCourseStore'
import { usePlatform } from '../composables/usePlatform'
import { evidenceTime } from '../utils/replayEvidence'

const props = defineProps({ records: Array, selectedId: String, disabled: Boolean })
const emit = defineEmits(['select'])
const { data, load } = useCourseStore()
const { state } = usePlatform()
const picked = ref([])
const destination = ref('')
const title = ref('')
const saving = ref(false)
const error = ref('')
const courseName = id => data.courses.find(c => c.id === id)?.name || id
const firstCourse = computed(() => props.records.find(r => r.id === picked.value[0])?.courseId || '')
watch(() => props.records, records => {
  picked.value = picked.value.filter(id => records.some(r => r.id === id))
})
watch(firstCourse, course => { destination.value = course })
async function openPicked() {
  if (!picked.value.length || saving.value) return
  if (picked.value.length === 1) { emit('select', picked.value[0]); return }
  saving.value = true
  error.value = ''
  try {
    const courseId = destination.value
    const merged = await request('/api/replays/merge', { method: 'POST', body: JSON.stringify({
      replayIds: picked.value, courseId, title: title.value,
    }) })
    if (state.courseId !== 'all') state.courseId = courseId
    await load()
    if (data.error) throw new Error(data.error)
    picked.value = []
    title.value = ''
    emit('select', merged.id)
  } catch (e) { error.value = e.message }
  finally { saving.value = false }
}
</script>

<template>
  <section class="replay-list" aria-label="回放列表">
    <div class="section-title"><h2>已保存回放</h2><span>{{ records.length }} 条</span></div>
    <p v-if="records.length" class="meta">打开一条查看详情，或勾选多条合并整理。</p>
    <div v-for="item in records" :key="item.id" class="replay-row">
      <input v-model="picked" type="checkbox" :value="item.id" :aria-label="'勾选回放：' + item.title" :disabled="disabled || saving" />
      <button class="lecture" :aria-pressed="selectedId === item.id" :disabled="disabled || saving" @click="emit('select', item.id)">
        <span class="badge pine">{{ courseName(item.courseId) }}</span><h3>{{ item.title }}</h3>
        <p class="meta">{{ item.cueCount }} 个来源片段 · {{ item.sourceRecords ? item.sourceRecords.length + ' 条原始回放' : evidenceTime(item.duration) }}</p>
        <p class="meta">{{ item.latestVersion ? '已保存 ' + item.latestVersion + ' 个摘要版本' : '等待首次整理' }}</p>
      </button>
    </div>
    <form v-if="picked.length" class="merge-form" @submit.prevent="openPicked">
      <template v-if="picked.length > 1">
        <label>合并标题（可选）<input v-model="title" maxlength="200" /></label>
        <label>合并结果所属课程<select v-model="destination" required><option v-for="c in data.courses" :key="c.id" :value="c.id">{{ c.name }}</option></select></label>
      </template>
      <button class="primary" :disabled="disabled || saving">{{ picked.length === 1 ? '打开所选回放' : '合并所选回放（' + picked.length + '）' }}</button>
    </form>
    <p v-if="error" class="note block" role="alert">{{ error }}</p>
    <p v-if="!records.length" class="empty">还没有回放。可导入视频、字幕或使用合成示例。</p>
  </section>
</template>

<style scoped>
.replay-row { display: grid; grid-template-columns: auto minmax(0, 1fr); align-items: start; gap: 9px; }
.replay-row > input { margin-top: 18px; accent-color: var(--color-pine); }
.merge-form, .merge-form label { display: grid; gap: 7px; }
.merge-form { margin-top: 12px; }
.merge-form input, .merge-form select { width: 100%; min-width: 0; border: 1px solid #c8cfc7; border-radius: 6px; padding: 6px; }
</style>
