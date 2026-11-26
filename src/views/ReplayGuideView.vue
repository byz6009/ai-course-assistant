<script setup>
import voiceDemo from '../../examples/voice-demo.mp4?url'
import { useRouter } from '../router'

const { push } = useRouter()
</script>

<template>
  <main class="page replay-guide">
    <h1>多模态使用教程</h1>
    <p class="lead">用一段有声视频试一次。先从声音得到带时间的字幕，再决定用字幕、画面或两者生成知识点。</p>
    <section class="card">
      <h2>用 8 秒中文示例试转写</h2>
      <video :src="voiceDemo" controls preload="metadata" aria-label="有中文旁白的演示视频"></video>
      <p>旁白为“打开课程回放。选择视频和字幕。点击生成摘要。”识别结果可以在保存前改字，例如把识别错的“摘药”改为“摘要”。</p>
      <div class="actions"><a class="cite" :href="voiceDemo" download="课迹-中文有声示例.mp4">下载中文有声示例（MP4）</a>
        <a class="cite" href="/replay" @click.prevent="push('/replay')">打开回放整理 →</a></div>
    </section>
    <section class="card">
      <h2>只有视频，怎样生成字幕？</h2>
      <ol>
        <li>在「回放整理」展开「导入一讲字幕或视频」。只需要口述内容时勾「字幕」。想让幻灯片、板书或软件操作也参与整理时，同时勾「视频画面」。</li>
        <li>把「字幕来源」切换为「从视频声音生成字幕」。只选字幕时，在「选择含声音的视频或音频」中选择文件。两项都选时，在「选择视频文件」中选择一次，同一文件的音轨会自动用于转写。</li>
        <li>选择语音语言，点击「从视频声音生成字幕」。本机会逐段识别，在「字幕内容（也可粘贴）」中显示带时间的文字。听一遍原声，校正人名、术语和同音字。静音或没有人声时可改用已有的 SRT/VTT。</li>
        <li>填写课程和回放标题，点击「校验并预览字幕」或「校验并预览视频来源」。核对预览后确认导入。回放详情会显示已保存的来源。</li>
      </ol>
      <p>已有字幕时，把「字幕来源」选为「导入 SRT / VTT 或粘贴字幕」，上传 UTF-8 文件或粘贴带时间的正文，可直接预览。</p>
    </section>
    <section class="card">
      <h2>旧回放只显示画面，怎样补上字幕？</h2>
      <p>打开那条回放，展开「为这条回放添加字幕」。旧记录保存的是采样图。重新选择这条回放对应的原始有声文件，点击「从视频声音生成字幕」，核对后点击「保存字幕并打开联合回放」。如果已经有字幕文件，在「补充字幕的方式」选「导入 SRT / VTT」。原回放和历史摘要仍可查看。</p>
    </section>
    <section class="card">
      <h2>怎样选择画面和语音的时间范围？</h2>
      <p>勾「视频画面」后，填开始和结束秒数，结束留空会取到片尾。「按数量均匀取样」在各等分时段的中点取图。「按固定间隔取样」从起点开始，到片段结束或达到张数上限时停止。每个视频可选 1–24 张，默认 12 张。</p>
      <p>例如从第 10 到第 40 秒，每 5 秒取一张，上限填 4，会取第 10、15、20、25 秒。语音会转写第 10 到第 40 秒整个选段。两者使用原视频的时间轴。改动选段后重新提取画面、生成字幕再预览。</p>
    </section>
    <section class="card">
      <h2>怎样选择整理方式？</h2>
      <ul>
        <li><strong>只用字幕。</strong>选择「本地原文摘录」可以离线试完整流程。配置文本模型后可选「AI 字幕整理」生成归纳，发送给模型的是字幕文字。</li>
        <li><strong>只用画面。</strong>选择「AI 视频画面整理」。模型读取所选时段的采样图片，适合演示操作、图表或没有旁白的录屏。</li>
        <li><strong>画面加字幕。</strong>选择「AI 画面与字幕联合整理」，确认「本次整理使用的来源」两项均已勾选，再点「生成摘要」。模型结合两种来源归并重复知识点。点击知识点下的时间核对字幕，点击配图查看支撑结论的原画面。</li>
      </ul>
      <p>语音转字幕在本机完成，无需 API Key。AI 字幕整理需要文本模型，涉及画面则需要支持多张图片输入的模型。在「AI 服务设置」填写兼容地址、模型 ID 和密钥，测试并保存。文字连接测试只验证文本能力，可用上方短片试验画面能力。</p>
      <a class="cite" href="/settings/ai" @click.prevent="push('/settings/ai')">打开 AI 服务设置 →</a>
    </section>
    <section class="card">
      <h2>怎样一起整理多条已保存的回放？</h2>
      <p>在「已保存回放」勾选至少两条。跨课程时先把顶部筛选切到「全部课程」。选择结果所属课程，点「合并所选回放」，在新记录选择本次来源并生成摘要。每条引用都保留原回放和时间。可编辑摘要、导出摘要与引用，或将选中的知识点确认为学习任务。</p>
    </section>
  </main>
</template>

<style scoped>
.replay-guide { max-width: 980px; }
.replay-guide .card { margin: 16px 0; padding: clamp(16px, 3vw, 28px); }
.replay-guide h2 { margin-top: 0; }
.replay-guide li { margin-bottom: 8px; }
.replay-guide li, .replay-guide p { line-height: 1.75; }
.replay-guide ul, .replay-guide ol { padding-inline-start: 1.5rem; }
.replay-guide video { width: min(100%, 360px); border-radius: 6px; background: #20242b; }
</style>
