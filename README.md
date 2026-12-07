# readpaper

**LLM × Agent 安全论文阅读器 + 每日推送。** 工作日从两周库存推荐 5 篇，本地 PDF、结构化中文导读、摘要/引言双语、单位信息、阅读笔记，以及随时可调用的 AI 翻译与问答。

## 快速开始

```bash
git clone https://github.com/laoyu711-collab/readpaper.git
cd readpaper
python -m venv .venv
# Windows: .venv\Scripts\activate    macOS/Linux: source .venv/bin/activate
pip install -r requirements.txt
cp config.example.json config.json   # Windows: copy config.example.json config.json
python server.py                     # 或 python -m readpaper
# 打开 http://127.0.0.1:8765
```

- `config.json` 只存本机，已被 `.gitignore` 排除；也可不复制，直接设置环境变量 `DEEPSEEK_API_KEY`。
- 首次运行数据为空：先到设置中配置模型接口，再在首页点「推送今日论文」，或在论文库点「抓取顶会论文集」。
- API Key 也可以直接在页面的「设置 → 模型接口」中填写，不会被提交到仓库。
- `data/`、`papers/`、`summaries/`、`chats/`、`backups/`、`logs/`、`backgrounds/` 都是运行时/个人数据，仓库只保留空目录占位。

## 界面

> 视觉：参考知乎的清爽信息流——`#f6f6f6` 浅灰底、白色卡片、`#0066ff` 蓝色主色、蓝色下划线 Tab、圆角 4px；默认浅色，`◐` 可切深色。

主界面是一个工作台，不是一上来就进 PDF：

- **首页**：今日论文列表、阅读/笔记/方向统计，以及四个模块入口。
- **论文库**：两层结构——**每日推荐论文集** + **2024–2026 会议论文集**；会议按年份、会议、方向模块（Agent 安全 / LLM 安全 / 可解释性与表征 / 幻觉 / AIGC 检测）浏览，支持搜索、摘要中文按需翻译、加入候选。
- **设置**：独立页面，顶部蓝色下划线 Tab（模型接口 / 推送类型 / 文献偏好 / 外观背景），不是弹窗。文献偏好可维护重点机构、优先会议、arXiv 窗口、无 PDF 推荐、库存与自动 LLM 预算。
- **外观背景**：内置 4 张横幅图，可上传自己的图片；分别设为首页横幅或全局页面背景。还可上传网站 Logo（替换左上角图标与 favicon），图片只存本机。
- **阅读器**：原文、摘要、引言、笔记四种模式；PDF 默认占满阅读区，`F` 进入无顶栏沉浸模式。
- **AI 工具**：阅读器内按 `A` 打开右侧抽屉；**PDF 自动缩窄，与 AI 并排共占一屏**。会话按论文独立保存（`chats/<id>.json`），切换论文不串话，同一篇保留历史。选中文字可 **翻译 / 解释 / 追问**；PDF 里选中文字可复制后点「剪贴板翻译」。
- **笔记**：Markdown 编辑器 + 实时渲染，支持「编辑 / 分栏」两种视图；自动保存到 `summaries/<id>.md`，可套模板、导出；首页的「阅读笔记」模块可回看。
- **字体**：正文 17.5px，界面 16px，最小标签 14px；系统无衬线字体（PingFang / 微软雅黑）。

快捷键：`H` 首页、`L` 论文库、`S` 设置、`N` 笔记、`A` AI、`F` 全屏、`/` 搜索、`Alt+←/→` 翻页、`Esc` 关闭。

## 自定义推送类型

右上角 **⚙ 设置 → 推送类型**，可以：

- 启用 / 停用某个方向；
- 修改类型名称、检索词（arXiv 查询）、相关性正则；
- 新增自己的方向（例如 “MCP 安全”“模型窃取”“越狱防御”）；
- 保存后，后续补货按新配置执行；正常查询遵守冷却，必要时手动 `pipeline fetch --force`。

配置落在 `config/topics.json`，结构：

```json
{
  "directions": [
    {
      "key": "jailbreak",
      "label": "越狱与红队",
      "queries": ["jailbreak large language model", "red teaming safety alignment llm"],
      "keywords": "jailbreak|red team|refusal|harmful",
      "enabled": true
    }
  ],
  "candidates_per_query": 50,
  "abs_fetch_limit": 45
}
```

## LLM 接口

设置里可选两种协议：

| 协议 | 路径 | 示例 Base URL |
|---|---|---|
| OpenAI 兼容 | `/chat/completions` | `https://ark.cn-beijing.volces.com/api/plan/v3` |
| Anthropic Messages | `/v1/messages` | `https://ark.cn-beijing.volces.com/api/plan`（带 `/v3` 会自动兼容） |

本地 Ollama：`http://127.0.0.1:11434/v1`，Key 留空。密钥只存本机 `config.json`，页面不回显。

## 推送（周日–周四 20:30 准备次工作日，库存驱动）

新增规则：**每日推荐不再每日重搜**。库存低于 20 篇才补货，批量下载到约 50 篇（两周工作日量），成功查询 7 天内复用。PDF 与文本入库不调用 LLM；只为当日 5 篇准备中文材料。翻译/导读分别保存，相同请求缓存，自动每日最多 15 次请求尝试。

详情见 [检索方案](检索方案.md) 和 [实现方案（含 LLM 调用矩阵）](实现方案.md)。当前抓取仅覆盖 arXiv；会议与机构官方核验适配器尚未实现。自动导读基于摘要/引言，不是全文精读。

```powershell
python scripts/pipeline.py inventory   # 只读库存，无网络/LLM
python scripts/pipeline.py replenish   # 低库存时批量下载，不预翻译
```

定时任务在 **周日到周四晚上 20:30** 为“明天”的论文做推送；周五、周六晚上不运行，因此周六、周日没有新论文。每次最多尝试 3 次，失败会记录在 `data/push_state.json`，第二天可在首页点「推送今日论文」手动补推。

```powershell
python scripts/push_once.py --date 2026-12-07 --attempts 3   # 自动/手动统一入口
```

首页横幅「继续阅读」旁有「推送今日论文」：

- 当天五篇已完成 → 提示“五篇已准备完毕”，不会重复推送；
- 尚未完成且是工作日 → 后台启动推送，前端轮询进度；
- 周末 → 提示“周末不推送论文”。

如果只想手动分步执行：

```powershell
python scripts/pipeline.py fetch --days 21     # 按 config/topics.json 检索候选
python scripts/pipeline.py finalize --ids <id1,id2,...> --date <YYYY-MM-DD>
python scripts/pipeline.py build
python scripts/make_digest.py --date <YYYY-MM-DD>
```

翻译与结构化导读写在 `data/translations.json`，按论文 id 维护，重新 `finalize` 不会丢。

## 会议论文集（2024–2026）

论文库的第二层是会议论文集：默认**留空**，不自动联网；需要时在论文库点击「抓取顶会论文集」，后台一次性抓取 2024–2026。

- 覆盖：IEEE S&P、USENIX Security、ACM CCS、NDSS；ICML、ICLR、NeurIPS、ACL、EMNLP、NAACL、AAAI、IJCAI、CVPR、ICCV、ECCV。
- 每条记录含标题、作者、单位、英文摘要、官方链接、引用数；中文摘要按需翻译并缓存在 `data/conference_translations.json`。
- 数据源：OpenAlex 会议源（Affiliations/摘要齐全）+ ECVA 官方页补充 ECCV 2024；索引在 `data/conferences.json`。
- 抓取按钮使用 OpenAlex 免费额度；额度耗尽会显示失败原因，可稍后重试或配置 API key。
- 命令行等价入口：

```powershell
$env:OPENALEX_API_KEY='可选，你的 key'
python scripts/build_conferences.py                 # 全部会议
python scripts/build_conferences.py --merge --venues iclr,neurips,acl
```

## 全文待补充

顶会元数据推荐允许没有本地 PDF：

- 阅读页显示「全文待补充」，保留英文/中文摘要、官方链接与推荐记录；
- 可直接上传 PDF（`papers/<date>/<id>.pdf`），上传后自动抽取引言，笔记、会话、推荐日期不变；
- 也可把 PDF 手动放进上述路径，刷新后识别。

## 数据保护

- 每次自动/手动推送前，会把 `summaries/`、`chats/`、`data/` 中的 JSON、`digest/`、推送类型配置快照到 `backups/<时间>-pre-push/`，默认保留最近 12 份。
- PDF 不默认复制，而是记录 SHA256 清单；已有 PDF 永远不会被重新下载覆盖（`download_pdf` 检测到有效 PDF 直接跳过）。
- 手动快照：`python scripts/backup.py --tag pre-update`；需要连 PDF 一起备份时加 `--with-pdfs`。
- **注意**：在浏览器内置 PDF 阅读器里画的高亮/批注，不属于应用数据，也不会自动写回 PDF；请在阅读器里下载/另存带批注的 PDF，或使用外部 PDF 工具。应用更新、刷新页面重建 iframe 时，未保存的浏览器批注会丢失。

## 开机自启（Windows，可选）

通过当前用户的 `HKCU\Software\Microsoft\Windows\CurrentVersion\Run` 注册 **readpaper**，登录后静默启动，无需管理员权限。命令在项目根目录执行：

```powershell
$pyw = (Get-Command pythonw).Source
$root = (Get-Location).Path
$val = '"' + $pyw + '" "' + $root + '\scripts\autostart.py"'
New-ItemProperty -Path 'HKCU:\Software\Microsoft\Windows\CurrentVersion\Run' -Name readpaper -Value $val -PropertyType String -Force
```

- `autostart.py` 会先检查 `http://127.0.0.1:8765`，已在运行则直接退出，不会重复启动。
- 日志：`logs/server.log`。
- 查看/关闭：

```powershell
Get-ItemPropertyValue 'HKCU:\Software\Microsoft\Windows\CurrentVersion\Run' -Name readpaper
Remove-ItemProperty 'HKCU:\Software\Microsoft\Windows\CurrentVersion\Run' -Name readpaper
```

立即启动一次：

```powershell
$pyw = (Get-Command pythonw).Source
Start-Process $pyw -ArgumentList ('"' + (Get-Location).Path + '\scripts\autostart.py"') -WindowStyle Hidden
```

说明：这是“登录后自启”；如果要求开机后、登录前就运行，需要管理员权限注册 Windows 服务或计划任务。

## 目录结构

```
readpaper/                 # 服务端包（模块化）
├── config.py              # 应用配置
├── topics.py              # 推送类型：默认值、校验、保存
├── llm.py                 # OpenAI / Anthropic 调用
├── chats.py               # 每篇论文独立 AI 会话
├── push.py                # 自动/手动推送：精选、翻译、重试、幂等、文件锁
├── backup.py              # 数据快照（推送前自动执行）
├── library.py             # 论文库与笔记存取
├── httpd.py               # HTTP 路由、静态资源、PDF Range
├── server.py / __main__.py
├── paths.py
web/
├── index.html
├── css/base.css           # 设计变量与基础组件
├── css/app.css            # 阅读器、AI 抽屉
├── css/pages.css          # 首页 / 论文库 / 设置 / 笔记
├── css/zhihu.css          # 知乎风格皮肤（最后加载）
├── banners/               # 内置横幅图（aurora/dawn/jade/paper）
└── js/
    ├── main.js            # 路由与启动
    ├── core/              # api / store / utils
    └── ui/                # home / library-page / settings-page / notes-page
                           # reader / assistant / notes
scripts/                   # 抓取、抽取、合并、推送稿
data/ chats/ papers/ summaries/ digest/ config/ backgrounds/ backups/ logs/
```

页面路由：`#/home`、`#/library`、`#/settings/llm|topics`、`#/notes`、`#/read/<id>`。

## 说明

- PDF 仅本地下载用于个人阅读，不对外分发。
- `fetch` 走 arXiv HTML 检索页（而非 Atom API），避免 429；带限速、重试、缓存；HTTP 429 仍可能出现，不保证穷尽。
- 单位信息来自论文首页/HTML；未逐人标注时明确注明，不猜测。
- 旧的 `web/style.css`、`web/app.js` 已由模块化版本替代。
