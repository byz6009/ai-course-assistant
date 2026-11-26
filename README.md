# 课迹

课迹把一门课的资料、截止日期和回放放在一起。可以导入已有字幕，也可以从视频声音生成字幕，选择画面、字幕或两者一起整理。笔记可打开原文或配图，确认后加入课程看板。软件首次启动时课程、回放和学习任务均为空。

本次开发基于尚未合并的第二阶段 PR #2（`71e1e6d`）。本地分支 `feature/stage3-replay`；Git 历史及评审修复见 [阶段交接](docs/stage3/README.md)。作业辅导、备考仍是第一阶段原型，不计作真实生成能力。

## 运行可运行版

在 [PR #6](https://github.com/chaomianpkp/ai-course-assistant/pull/6) 对应的 **Course assistant checks** 工作流页面，可从 **Artifacts** 下载 Windows x64 运行包 `keji-windows-x64`。解开下载文件和其中的 `keji-windows-x64.zip`，进入 `keji-stage3` 双击 `start-keji.cmd`。包内含离线语音引擎、模型和演示素材，需安装 Python 3.10 或以上版本。

用 [CS50P《Unit Tests》公开课节选](examples/cs50p-unit-tests/README.md) 可试用从声音生成字幕、字幕与画面联合整理，以及带图引用。MP4 和官方英文参考字幕位于同一目录，须由使用者手动选择导入。

Windows x64 完整版使用 `课迹_语音字幕与多模态整理版.zip`。解压后，在含有 `speech` 的 `keji-stage3` 目录双击 `start-keji.cmd`，需 Python 3.10+。升级时停止旧服务，把包内的程序文件更新到原启动目录，保留原目录的 `.local-data`，再重新启动。

打开侧栏 **多模态使用教程**，可播放、下载约 8 秒的中文有声视频，并按步骤生成字幕。[本机教程](http://127.0.0.1:8765/guide/replay) · [离线使用教程](docs/stage3/AI使用教程.md) · [示例视频](examples/voice-demo.mp4)

**从视频的声音生成字幕**：在「导入一讲字幕或视频」勾「字幕」，将「字幕来源」切为「从视频声音生成字幕」。同时勾「视频画面」可以在同一次导入中处理画面和语音。校正字幕后预览、确认导入。已有纯画面回放可在详情的「为这条回放添加字幕」中选择原视频或 SRT/VTT，保存并打开联合回放。语音识别与本地原文摘录无需 API Key。

源码运行可先执行 `python tools/prepare_speech.py` 获取校验过的 Windows x64 引擎与多语言模型。其他平台可设置 `KEJI_WHISPER_CLI`、`KEJI_WHISPER_MODEL` 指向对应的 whisper.cpp CLI 和模型。构建网页后用 `python tools/package_release.py --with-speech` 生成带离线识别组件的 Windows 包。

也可在解压目录执行：

```sh
python server/app.py
```

打开 <http://127.0.0.1:8765>。服务只监听本机，数据保存到 `.local-data/courses.sqlite3`。这不是公网多人版本。Windows 启动日志在 `.runtime/`；前台命令用 Ctrl+C 退出。后台启动器记录 `.runtime/server.pid`，可在任务管理器中核对该进程后结束。

可选导入明确标注的合成示例（不会代替用户确认学习任务）：

```sh
python tools/seed_demo.py
```

## 从源码构建

Node 22.12+、Python 3.10+。后端没有第三方 Python 依赖。

```sh
npm ci
npm test
npm run build
npm start
```

`npm` 脚本会探测 `py -3`、`python`、`python3`；解释器不在 PATH 时，设置 `KEJI_PYTHON` 为绝对路径。开发时分别运行 `npm run api` 与 `npm run dev`，打开 <http://127.0.0.1:5173>；API 默认端口 8765，变更时同时修改 Vite 代理。

## 使用

1. 资料收集：通过现有教学网 Chrome 导入助手、手动表单或 JSON 导入课程资料、课表和截止。来源与版本保留；附件仍只保存目录和链接。
2. 回放整理：选择课程，导入 UTF-8 SRT/VTT，或从有声视频生成字幕。需要联合整理时同时勾选视频画面，校验并预览后确认保存。
3. 点击“生成摘要”。本地摘录按章节前中后段选取代表性原文，不调用模型；不等同于语义总结。处理过程中可离开页面。
4. 点击时间引用定位字幕；可编辑摘要并保存新版本，查看旧版本或导出包含原文引用的 JSON。
5. 选择知识点，点击“确认加入学习任务”。每讲最多一条任务，保留确认版本的来源快照；在看板勾选后刷新仍保留。

「导入一讲字幕或视频」可勾选视频画面、字幕或两项。画面按指定起止时间均匀取样，或按固定秒数取样，张数上限可设为 1 至 24（默认 12）。双选会纳入与选段重叠的字幕。预览并确认后，仍可在详情单独选择本次生成使用的来源。

在「已保存回放」勾选多条记录，选择结果所属课程并点击「合并所选回放」。打开合并记录后点击「生成摘要」。AI 综合所选来源去重，画面知识点就地展示可放大的原图，各条引用保留原回放和时间。确认任务后可在看板复核配图。涉及画面时需配置支持多图输入的模型。`npm run test:e2e` 自带 8 秒合成视频，可离线验证模拟模型流程。

## 模型服务配置

打开侧栏 **AI 服务设置**（`/settings/ai`），输入服务商的 API 地址、模型 ID 和 API Key。可选读取模型列表，再点击「测试连接与摘要」和「保存并启用」。返回回放页选择「AI 字幕整理」「AI 视频画面整理」或「AI 画面与字幕联合整理」。涉及画面时需要模型支持多图输入。

支持 OpenAI 兼容 `POST /chat/completions`，接受 Base URL 或完整接口地址；支持 JSON 模式开关和 5–90 秒生成超时。测试仅发送合成字幕，最多等待 20 秒，不保存配置、不创建课程或学习任务。密钥由后端保存在被忽略的 `.local-data/ai-config.json`（未加密），不会回显或放入浏览器存储；不要分享该文件。更换地址需重新输入密钥，停用会清除本机保存的密钥。

**完整步骤、地址示例、字幕工作流、故障排查、数据备份见 [AI 使用教程](docs/stage3/AI使用教程.md)。与上一阶段汇报和推进规划的对照见 [阶段衔接核查](docs/stage3/stage2-alignment.md)。**

已有环境配置仍可沿用：在**后端进程环境**设置下面三个变量后启动；页面配置优先，可在设置页切回环境变量。`.env.example` 仅作为说明，不会被自动读取。不要将密钥写进 `VITE_` 变量或源码。

```powershell
$env:KEJI_AI_BASE_URL = 'https://your-provider.example/v1'
$env:KEJI_AI_MODEL = 'your-model-name'
# KEJI_AI_API_KEY 由本机环境或密钥管理工具注入，不写入项目文件。
npm start
```

启用模型后，含字幕的回放可选「AI 字幕整理」。超时上限 90 秒，失败时可以手动重试。模型输入中的文字 JSON 最多 60000 字符。模型选择来源 ID，后端据此取得原文、配图和时间供核对。

## 验证与备份

```sh
npm test
npm run build
npx playwright install chromium
npm run test:e2e
python tools/backup.py
```

已安装 Edge 时可设置 `KEJI_BROWSER_CHANNEL=msedge` 后直接执行端到端测试，不需下载 Chromium。测试使用 8766 端口及 `.runtime/` 内独立数据库，报告与截图写入 `test-results/`。备份通过 SQLite Backup API 完成，可在服务运行时执行；恢复时停止服务，保留原库，将备份复制为数据库路径后重启。

## 代码位置

|路径|作用|
|---|---|
|`server/subtitles.py`|SRT/VTT 校验、时间解析、内容稳定 ID|
|`server/summarizers.py`|本地摘录及模型适配器、引用校验|
|`server/ai_settings.py`、`src/views/AISettingsView.vue`|模型配置、密钥保留/清除、连接测试与使用教程|
|`server/replays.py`|持久化任务队列、版本、确认学习任务|
|`server/app.py`|本机 API、来源校验和静态页面|
|`src/views/ReplayView.vue`、`src/components/ReplayImport.vue`|回放正式页面、字幕导入|
|`src/views/DashboardView.vue`、`MaterialsView.vue`|课表、截止、学习任务、课程资料|
|`browser-extension/`|第二阶段教学网采集助手|
|`tests/`|Python、DOM 回归与浏览器测试|
|`docs/stage3/`|接口、进度、AI 开发过程、验收与演示步骤|

原型保留在 `/demo/dashboard`、`/demo/materials`、`/demo/replay`；`/test/hello` 可直接访问或刷新。原型重置仅清理原型浏览器状态，不删除正式数据库。
