// The default fixture is an 8-second VP9 test pattern. Pass a local video to repeat with real footage.
import assert from 'node:assert/strict'
import { spawn } from 'node:child_process'
import { createServer } from 'node:http'
import { once } from 'node:events'
import { mkdir, mkdtemp, readFile } from 'node:fs/promises'
import path from 'node:path'
import { chromium } from 'playwright'
import { expect } from 'playwright/test'
import { testSpeechFlow } from './speech-flow.mjs'

const root = path.resolve(import.meta.dirname, '..')
const file = path.resolve(process.argv[2] || path.join(import.meta.dirname, 'sampling-demo.webm'))
await mkdir(path.join(root, '.runtime'), { recursive: true })
const work = await mkdtemp(path.join(root, '.runtime', 'video-test-'))
const calls = []
let rejectPictures = false
const model = createServer(async (req, res) => {
  const chunks = []
  for await (const part of req) chunks.push(part)
  const content = JSON.parse(Buffer.concat(chunks)).messages[1].content
  const list = Array.isArray(content) ? content : []
  const entries = JSON.parse(list.length ? list[0].text : content)
  const images = list.filter(part => part.type === 'image_url').map(part => part.image_url.url)
  calls.push({ entries, images })
  if (rejectPictures && images.length) { res.writeHead(400).end('{}'); return }
  const frame = entries.find(c => c.id.startsWith('f'))
  const subtitle = entries.find(c => c.id.startsWith('c'))
  const chapters = []
  if (frame) chapters.push({ title: '画面预览', pointKey: '预览', summary: '可以预览画面。', cueIds: [], frameIds: [frame.id] })
  if (subtitle) {
    chapters.push({ title: '核对预览', pointKey: '预览', summary: '可以逐张核对取样预览。', cueIds: [subtitle.id] })
    chapters.push({ title: '字幕独立细节', summary: '字幕给出独立细节。', cueIds: [subtitle.id] })
  }
  res.setHeader('Content-Type', 'application/json')
  res.end(JSON.stringify({ choices: [{ message: { content: JSON.stringify({ chapters }) } }] }))
})
model.listen(0, '127.0.0.1')
await once(model, 'listening')
const port = Number(process.env.KEJI_VIDEO_TEST_PORT || 8787)
const base = 'http://127.0.0.1:' + port
const child = spawn(process.env.KEJI_PYTHON || (process.platform === 'win32' ? 'python' : 'python3'),
  ['server/app.py', '--port', String(port), '--db', path.join(work, 'test.sqlite')], {
    cwd: root, windowsHide: true, stdio: 'pipe', env: { ...process.env, KEJI_AI_API_KEY: 'test-only',
      KEJI_AI_MODEL: 'local-vision-fixture', KEJI_AI_BASE_URL: 'http://127.0.0.1:' + model.address().port + '/v1' },
  })
let log = '', browser
child.on('error', error => { log += error.message })
child.stdout.on('data', chunk => { log += chunk })
child.stderr.on('data', chunk => { log += chunk })
const check = async (name, run) => { await run(); console.log('PASS ' + name) }
try {
  await expect.poll(async () => {
    if (child.exitCode !== null) throw Error(log)
    try { return (await fetch(base + '/api/health')).ok } catch { return false }
  }, { timeout: 12000 }).toBe(true)
  browser = await chromium.launch({ headless: true, channel: process.env.KEJI_BROWSER_CHANNEL || undefined })
  const page = await browser.newPage({ viewport: { width: 1150, height: 900 } })
  const errors = []
  page.on('pageerror', error => errors.push(error.message))
  const form = page.locator('.replay-import')
  const detail = page.locator('.replay-detail')
  const list = page.getByRole('region', { name: '回放列表' })
  const choice = (scope, name) => scope.getByRole('checkbox', { name, exact: true })
  const btn = (scope, name) => scope.getByRole('button', { name, exact: true })
  const sources = detail.getByRole('group', { name: '本次整理使用的来源' })
  const api = async endpoint => (await (await page.request.get(base + endpoint)).json())
  const selectedId = () => new URL(page.url()).searchParams.get('id')
  const openForm = async () => { if (!(await form.evaluate(el => el.open))) await form.locator('summary').click() }
  const saveImport = async (title, visual) => {
    await form.getByLabel('回放标题').fill(title)
    await btn(form, visual ? '校验并预览视频来源' : '校验并预览字幕').click()
    const includeCaptions = await choice(form, '字幕').isChecked()
    const confirm = visual && includeCaptions ? '确认导入画面与字幕' : visual ? '确认导入视频画面' : '确认导入字幕'
    await btn(form, confirm).click()
    await expect(detail.getByRole('heading', { name: title, exact: true })).toBeVisible()
    return selectedId()
  }
  const expectVersion = async version => {
    await expect(detail.getByLabel('摘要版本').locator('option', { hasText: `v${version} ·` })).toHaveCount(1, { timeout: 20000 })
  }
  const captions = '1\n00:00:00,000 --> 00:00:00,500\n选段外\n\n2\n00:00:01,125 --> 00:00:02,375\n联合预览\n\n3\n00:00:04,000 --> 00:00:05,500\n独立细节'
  let videoId, combinedId, textId, groupId, previewImages
  await page.goto(base + '/replay')

  await check('range, interval, cap and stale-sample invalidation', async () => {
    await choice(form, '字幕').uncheck()
    await expect(btn(form, '校验并预览字幕')).toBeDisabled()
    await choice(form, '视频画面').check()
    await form.getByLabel('开始时间（秒）').fill('1')
    await form.getByLabel('结束时间（秒）').fill('7')
    await form.getByLabel('取样方式').selectOption('interval')
    await form.getByLabel('取样间隔（秒）').fill('2')
    await form.getByLabel('取样上限（张）').fill('2')
    await form.getByLabel('选择视频文件').setInputFiles(file)
    await expect(form.locator('figcaption')).toHaveText(['1 秒', '3 秒'], { timeout: 30000 })
    await expect(form.getByRole('status')).toContainText('已达到数量上限')
    await form.getByLabel('结束时间（秒）').fill('0.5')
    await expect(form.locator('.video-samples img')).toHaveCount(0)
    await btn(form, '按当前设置提取画面').click()
    await expect(form.getByRole('alert')).toContainText('取样范围')
    await expect(btn(form, '校验并预览视频来源')).toBeDisabled()
    await form.getByLabel('结束时间（秒）').fill('7')
    await btn(form, '按当前设置提取画面').click()
    await expect(form.locator('figcaption')).toHaveText(['1 秒', '3 秒'])
    previewImages = await form.locator('.video-samples img').evaluateAll(nodes => nodes.map(n => n.src))
  })
  await check('video-only summary attaches the exact source image', async () => {
    await form.getByLabel('课程编号').fill('demo')
    await form.getByLabel('课程名称').fill('示例')
    videoId = await saveImport('单独的画面', true)
    await btn(detail, '生成摘要').click()
    await expectVersion(1)
    assert.deepEqual(calls.at(-1).images, [...new Set(previewImages)])
    const img = detail.locator('.summary-chapter .evidence-images img')
    await expect(img).toHaveCount(1)
    await expect.poll(() => img.evaluate(el => el.complete && el.naturalWidth > 0)).toBe(true)
    const response = await page.request.get(base + await img.getAttribute('src'))
    assert.deepEqual(await response.body(), Buffer.from(previewImages[0].split(',')[1], 'base64'))
    await detail.getByRole('button', { name: /查看画面/ }).click()
    await expect(detail.locator('.line.active img')).toBeVisible()
  })
  await check('joint import clips subtitles, fuses equivalent points and illustrates only visual evidence', async () => {
    await openForm()
    await choice(form, '字幕').check()
    await form.getByLabel('选择字幕文件').setInputFiles({ name: 'joint.srt', mimeType: 'text/plain', buffer: Buffer.from(captions) })
    await form.getByLabel('取样方式').selectOption('uniform')
    await btn(form, '按当前设置提取画面').click()
    await expect(form.locator('figcaption')).toHaveText(['2.5 秒', '5.5 秒'])
    combinedId = await saveImport('两种来源', true)
    await btn(detail, '生成摘要').click()
    await expectVersion(1)
    await expect(detail.locator('.summary-chapter')).toHaveCount(2)
    const fused = detail.locator('.summary-chapter').filter({ hasText: '可以逐张核对取样预览' })
    await expect(fused.locator('.evidence-images img')).toHaveCount(1)
    await expect(fused.locator('.citation-buttons button')).toHaveCount(2)
    await expect(detail.locator('.summary-chapter').filter({ hasText: '字幕独立细节' }).locator('img')).toHaveCount(0)
    assert.ok(calls.at(-1).entries.some(c => c.text === '联合预览'))
    assert.ok(!calls.at(-1).entries.some(c => c.text === '选段外'))
  })
  await check('fractional timestamps stay clear of the transcript on desktop and mobile', async () => {
    const chapter = detail.locator('.summary-chapter').filter({ hasText: '可以逐张核对取样预览' })
    await btn(chapter, '00:00:01.125–00:00:02.375 · 查看原文').click()
    const row = detail.locator('.transcript .line.active')
    await expect(row.locator('time')).toHaveText(['00:00:01.125', '00:00:02.375'])
    await expect(detail.locator('.line').filter({ has: page.locator('img') }).first().locator('time')).toHaveCount(1)
    const initial = page.viewportSize()
    for (const width of [1280, 768, 390]) {
      await page.setViewportSize({ width, height: initial.height })
      const gap = await row.evaluate(el => {
        const textBounds = node => {
          const range = document.createRange()
          range.selectNodeContents(node)
          return range.getBoundingClientRect()
        }
        const lastDigit = Math.max(...Array.from(el.querySelectorAll('time'), node => textBounds(node).right))
        return textBounds(el.querySelector('.cue-text')).left - lastDigit
      })
      assert.ok(gap >= 8, `At ${width}px the gap between time and caption was ${gap}px`)
    }
    await page.setViewportSize(initial)
  })
  await check('generation sends only checked modalities and retains history on rejection', async () => {
    await choice(sources, '视频画面').uncheck()
    await choice(sources, '字幕').uncheck()
    await expect(btn(detail, '重新生成新版本')).toBeDisabled()
    await choice(sources, '字幕').check()
    await detail.getByLabel('整理方式').selectOption('ai')
    await btn(detail, '重新生成新版本').click()
    await expectVersion(2)
    assert.equal(calls.at(-1).images.length, 0)
    assert.ok(calls.at(-1).entries.every(c => c.id.startsWith('c')))
    await expect(detail.locator('.summary-chapter img')).toHaveCount(0)
    await choice(sources, '视频画面').check()
    await choice(sources, '字幕').uncheck()
    rejectPictures = true
    await btn(detail, '重新生成新版本').click()
    await expect(detail.getByRole('status').filter({ hasText: '需要支持多图' })).toBeVisible({ timeout: 20000 })
    assert.ok(calls.at(-1).entries.every(c => c.kind === 'frame'))
    assert.equal((await api('/api/replays/' + combinedId)).versions.length, 2)
    rejectPictures = false
    await detail.getByLabel('摘要版本').selectOption('1')
    await expect(detail.locator('.summary-chapter img')).toHaveCount(1)
  })
  await check('merge separately saved video and subtitles and link every citation to the right recording', async () => {
    await openForm()
    await choice(form, '视频画面').uncheck()
    textId = await saveImport('单独的字幕', false)
    await choice(list, '勾选回放：单独的画面').check()
    await choice(list, '勾选回放：单独的字幕').check()
    await list.getByLabel('合并标题（可选）').fill('联合核对')
    await list.getByRole('button', { name: '合并所选回放（2）' }).click()
    await expect(detail.getByRole('heading', { name: '联合核对', exact: true })).toBeVisible()
    groupId = selectedId()
    await btn(detail, '生成摘要').click()
    await expectVersion(1)
    assert.deepEqual(new Set(calls.at(-1).entries.map(c => c.record)), new Set([videoId, textId]))
    const fused = detail.locator('.summary-chapter').filter({ hasText: '可以逐张核对取样预览' })
    await expect(fused.locator('img')).toHaveAttribute('src', `/api/replays/${videoId}/frames/f00001`)
    await expect(fused.getByRole('button', { name: /单独的字幕.*查看原文/ })).toBeVisible()
    await fused.getByRole('button', { name: /单独的画面.*查看画面/ }).click()
    await expect(detail.locator('.line.active')).toContainText('单独的画面')
    const [download] = await Promise.all([
      page.waitForEvent('download'), btn(detail, '导出摘要与引用').click(),
    ])
    const artifact = path.join(work, 'summary.json')
    await download.saveAs(artifact)
    const exported = JSON.parse(await readFile(artifact, 'utf8'))
    const citation = exported.chapters.flatMap(c => c.citations).find(c => c.kind === 'frame')
    assert.equal(exported.images[citation.imageRef], previewImages[0])
    assert.equal(citation.sourceReplayId, videoId)
    assert.equal((await api('/api/replays/' + videoId)).versions.length, 1)
    assert.equal((await api('/api/replays/' + textId)).versions.length, 0)
    await page.reload()
    await expect(detail.getByRole('heading', { name: '联合核对', exact: true })).toBeVisible()
    await expect(fused.locator('img')).toBeVisible()
  })
  await check('confirmed task keeps its original image and works on a narrow screen', async () => {
    await detail.getByRole('button', { name: /^确认加入学习任务/ }).click()
    await expect(btn(detail, '已加入学习任务')).toBeVisible()
    await btn(detail, '回到看板').click()
    await page.getByText('查看已确认知识点和引用', { exact: true }).click()
    await expect(page.locator('.task .evidence-images img')).toHaveAttribute('src', `/api/replays/${videoId}/frames/f00001`)
    await page.getByRole('button', { name: /返回确认时的回放摘要/ }).click()
    await expect(detail.locator('.evidence-images img')).toBeVisible()
    assert.equal(selectedId(), groupId)
    await page.setViewportSize({ width: 768, height: 1024 })
    assert.ok(await page.evaluate(() => document.documentElement.scrollWidth <= innerWidth + 1))
    assert.deepEqual(errors, [])
  })
  await testSpeechFlow(page, base, check)
  assert.deepEqual(errors, [])
} finally {
  await browser?.close()
  child.kill()
  await new Promise(resolve => model.close(resolve))
}
