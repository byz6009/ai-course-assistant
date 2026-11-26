# 第三阶段接口与架构

前端沿用 Vue 3；Python 标准库 HTTP 服务负责本机边界与 JSON 校验；SQLite 保存课程、不可变字幕、摘要版本、生成任务和学习任务。调用层通过统一 `summarize(replay)` 接口使用本地摘录或后端模型服务。原架构中的通用 CLI 智能体没有启动，本次采用受控适配器；确认仍在网页端完成。

```mermaid
sequenceDiagram
  participant U as 学生
  participant V as Vue 回放页
  participant A as API 调用层
  participant Q as 有界后台执行器
  participant S as 摘录或模型适配器
  participant D as SQLite
  U->>V: 选择字幕并核对预览
  V->>A: POST /api/replays
  A->>D: 保存不可变字幕和来源
  U->>V: 点击生成摘要
  V->>A: POST /api/replays/:id/jobs
  A->>D: 创建 queued 任务
  A-->>V: 202 + jobId
  A->>Q: 提交处理
  Q->>S: summarize(replay)
  S-->>Q: chapters + cueIds
  Q->>D: 校验来源并保存新版本
  V->>A: GET 回放或任务状态
  A-->>V: 状态、版本、可定位引用
  U->>V: 核对并确认知识点
  V->>A: POST /api/replays/:id/tasks
  A->>D: 幂等保存任务及版本快照
```

## 接口

所有写接口要求 JSON、合法本机 Host 与 Origin（命令行客户端无 Origin 时仍允许本机操作）；教学网扩展原接口额外需要临时连接码。AI 配置从本机设置页面提交到后端，前端不直接请求模型服务，也不持久化密钥。

|方法|路径|请求与结果|
|---|---|---|
|GET|`/api/capabilities`|可用摘要方式、字幕格式、大小限制；不返回密钥|
|GET|`/api/settings/ai`|启用状态、来源、地址、模型、超时、JSON 模式、`hasApiKey`、`revision`；不返回密钥|
|POST|`/api/settings/ai`|保存配置或 `action: "disable" / "environment"`；必须带最新 `revision`，过期返回 409|
|POST|`/api/settings/ai/test`|测试表单配置，用合成字幕验证模型生成与引用；不保存；最多 20 秒|
|POST|`/api/settings/ai/models`|请求配置地址下的 `/models`；可不填模型；不保存|
|POST|`/api/courses`|`{id,name}`；同名同 ID 幂等；已有 ID 不允许在此改名|
|POST|`/api/replays/preview`|校验字幕或采样画面，返回来源条数、时长和前五条预览|
|POST|`/api/replays`|同一对象；返回 `{id,duplicate,cueCount}`；新建 201，重复 200|
|GET|`/api/replays`|简要回放清单，不包含字幕正文|
|GET|`/api/replays/:id`|字幕、最新摘要、版本元数据、最后任务与已确认任务 ID|
|POST|`/api/replays/merge`|`{replayIds,courseId,title?}` 将至少两条记录联合保存。相同课程和同一组原始记录返回同一个 ID|
|GET|`/api/replays/:id/frames/:frameId`|返回引用的原始 JPEG。合并记录也支持使用合并后分配的画面 ID|
|POST|`/api/replays/:id/jobs`|`{provider,modalities?}`。来源为 `frame`、`subtitle` 的非空子集，省略时使用全部。相同请求复用运行中的任务，改变来源或方式返回 409|
|GET|`/api/jobs/:id`|`queued/running/succeeded/failed`、错误码、结果版本|
|GET|`/api/replays/:id/versions/:version`|历史摘要及当时的引用|
|PATCH|`/api/replays/:id/summary`|`{baseVersion,chapters}`；新建人工编辑版本，旧版本冲突返回 409|
|POST|`/api/replays/:id/tasks`|`{confirmed:true,version,chapterIds:["p1"]}`；每讲最多一条，重复返回同一任务|
|PATCH|`/api/tasks/:id`|`{done:true或false}`；保存独立完成状态|
|GET|`/api/catalog`|原课程资料、课表、截止，加 `replays` 与 `tasks`|

导入对象：`courseId`、`title`、`filename`、`content` 必填；`sourceUrl`、`durationSeconds` 可选。必须先有课程。字幕限 UTF-8、5 MiB、10000 段、单段 10000 字、时间递增且在 24 小时内；给出媒体总时长时，所有字幕必须位于该时长内。不填总时长时显示“字幕覆盖到”，不冒称真实视频时长。

视频导入使用 `sourceKind: "video"`、实际时长 `durationSeconds` 以及 `frames: [{time,jpeg}]`。每条视频允许 1 至 24 张 JPEG。可带 `sampling: {mode,start,end,limit,interval?}`，时间单位为秒，范围左闭右开。`uniform` 为均匀取样，`interval` 为固定间隔。附带字幕时填写 `captionFilename` 与 `content`，只收入与所选时段重叠的原始字幕。

模型返回 `chapters:[{title,summary,cueIds,pointKey?}]`，1 至 12 个知识点，每点可引用 1 至 20 条实际输入。`pointKey` 表示语义相同的具体结论。服务端合并等价点的互补描述与引用，并从本次所选来源解析原文、图片和时间。联合回放的每条引用另含 `sourceReplayId` 与 `sourceCueId`，实际图片由原记录保存。新版本记录 `modalities`，人工编辑沿用原版本选材。模型返回未知或未选来源时，本次任务失败。

### 语音转字幕与补充来源

- `GET /api/speech` 返回 `ready`、引擎名与每段上限秒数。`GET /api/capabilities` 中 `audioTranscription` 随本地语音组件的可用性变化。
- `POST /api/speech/transcribe?language=zh` 接收 `Content-Type: audio/wav` 的单声道 16 kHz、16 位 PCM，单次最多 60 秒。可选语言为 `zh/en/ja/ko/auto`，省略时自动检测。返回 `{"cues":[{"start":0.0,"end":1.2,"text":"…"}]}`，时间相对本次片段，静音返回空数组。浏览器按选段加回原时间偏移。音频临时文件在请求结束后清理，结果经用户确认后才写入回放。引擎不可用或正在处理另一条语音请求时返回 503。
- `POST /api/replays/{id}/captions` 接收 `{filename,content}`，为原始画面回放补充带时间的 SRT/VTT。按原选段筛选字幕，在同一事务中保存字幕记录并建立联合回放。首次返回 201，同内容重试返回已有联合回放和 200。

### AI 配置对象与生效规则

保存/测试请求：`{revision, baseUrl, model, apiKey, timeout:90, jsonMode:true}`。`revision` 来自设置 GET；保存操作默认 `action:"save"`。同一规范化 Base URL 的空密钥保留旧值，更换地址时必须重新输入，免认证的本机地址可为空。URL 不能含凭证、查询参数或片段；远程必须 HTTPS，本机允许 HTTP。模型 ID 不得含空白；超时必须为 5–90 秒整数。

本机配置以原子替换方式写入数据库同目录的 `ai-config.json`；写入失败保留旧配置。页面优先于 `KEJI_AI_*` 环境变量；停用写入不含密钥的停用标记，以免环境变量意外重新启用。`action:"environment"` 删除本机覆盖，读取当前后端进程中的环境变量。无效配置不会阻止本地摘要服务启动。

运行时切换受锁保护，每个生成任务在提交时捕获摘要适配器；排队中任务继续使用原配置，新任务使用新配置。测试与模型查询共用最多两个并行名额，不自动重试；模型 HTTP/网络错误返回脱敏 502，结构错误返回 400，测试名额用尽返回 429。测试使用真实适配器与来源校验器，但输入仅为内置合成字幕。

## 事务与状态

字幕 ID 根据课程 ID 和规范化字幕内容计算；同一内容换文件名仍是同一回放，跨课程不会合并。原始字幕记录不被重新生成覆盖。

`replay_versions` 使用 `(replay_id, version)` 主键。每次生成和编辑都追加版本；人工编辑使用 `baseVersion` 乐观锁。`learning_tasks` 对回放 ID 建唯一约束，并保存确认时的章节及引用快照。重新生成、失败重试、重复导入不会改动任务或完成状态。

`replay_jobs` 持久化状态，数据库部分唯一索引防止同一回放出现两个活动任务。默认五个工作线程、总容量二十五；超限返回 429。启动恢复将未结束的旧任务标记为 `INTERRUPTED`，不自动调用付费模型，用户可手动重试。模型请求总超时 90 秒，输出最多 512 KiB，无自动网络重试或重定向；失败不会切换成本地结果。

所有 SQLite 连接显式关闭。旧版本数据库通过 `CREATE TABLE IF NOT EXISTS` 增加表，不删除或改写阶段二资料。备份使用 SQLite Backup API，恢复测试验证课程、摘要版本、任务与完成状态一致。

## 参考依据

- [OpenAI Chat API 官方参考](https://developers.openai.com/api/reference/resources/chat)：兼容消息及 JSON 输出接口。
- [MDN WebVTT 格式](https://developer.mozilla.org/en-US/docs/Web/API/WebVTT_API/Web_Video_Text_Tracks_Format)：时间行、标识、NOTE 与样式块。

语音转写通过本机 [whisper.cpp](https://github.com/ggml-org/whisper.cpp) 运行 [多语言 Whisper base 模型](https://huggingface.co/ggerganov/whisper.cpp/blob/main/ggml-base-q5_1.bin)。运行包包含对应许可证。
