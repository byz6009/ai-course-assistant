<script setup>
import { computed } from 'vue'
import { evidenceTime, framePath, originLabel } from '../utils/replayEvidence'

const props = defineProps({ citations: Array, replayId: String, sources: Array })
const frames = computed(() => props.citations.filter(cue => cue.kind === 'frame'))
</script>

<template>
  <div v-if="frames.length" class="evidence-images" aria-label="知识点配图">
    <figure v-for="cue in frames" :key="cue.id">
      <a :href="framePath(replayId, cue)" target="_blank" rel="noopener">
        <img :src="framePath(replayId, cue)" loading="lazy" :alt="originLabel(cue, sources) + evidenceTime(cue.start) + ' 的引用画面'" />
      </a>
      <figcaption>{{ originLabel(cue, sources) }}{{ evidenceTime(cue.start) }}</figcaption>
    </figure>
  </div>
</template>

<style scoped>
.evidence-images { display: grid; grid-template-columns: repeat(auto-fit, minmax(min(195px, 100%), 1fr)); gap: 12px; margin: 12px 0; }
.evidence-images figure { margin: 0; min-width: 0; }
.evidence-images img { display: block; width: 100%; max-height: 230px; object-fit: contain; background: #f2f3ee; border-radius: 6px; }
.evidence-images figcaption { margin-top: 4px; font-size: .8rem; overflow-wrap: anywhere; }
</style>
