# study-coach · 通用学习教练

> 一个可以直接加载进 Agent 的备考 Skill：把教材、考纲、真题变成一条可恢复的「诊断—讲—例—练—测—复习」流水线。

![checks](https://img.shields.io/badge/checks-43%20declared-brightgreen)
![python](https://img.shields.io/badge/python-3.11%2B-blue)
![deps](https://img.shields.io/badge/core%20deps-stdlib--only-lightgrey)

A general-purpose exam-prep coach skill for AI agents. It turns textbooks, syllabi, and past papers into a recoverable study pipeline, with structure checks and routing evals built in.

---

## 它解决什么问题

大多数「AI 学习助手」停在两个极端：要么只会聊天式讲解，讲完就散；要么只会刷题，错了也不归因。这个 Skill 把备考拆成可执行、可回指、可验收的流程：

- 资料不是一锅粥：教材、考纲、真题分层裁决，冲突有固定规则。
- 讲题不是散文：讲题稿固定七段，追问固定三层，缺段由脚本判失败。
- 错误不是一句「粗心」：按概念 / 运算 / 表述 / 方法选择 / 审题五类归因。
- 复习不是拍脑袋：按 `reviews.jsonl` 回放 FSRS，算下次到期。
- 结论不靠文风：验证方式由 `subjects/<学科>/verification.md` 决定——计算题验符号/数值，实验题查变量与对照，论述题查证据与评分点；未验的标 `[未验]`。

## 适合谁

| 适合 | 说明 |
| --- | --- |
| 有明确考试的学生 | 期末、考研、资格证、语言考试，手上有教材 / 考纲 / 真题 |
| 自学者 | 需要把零散资料整理成范围、知识地图和复习队列 |
| 一对一辅导场景 | 需要稳定产出讲题稿、批改结论、变式题与复习计划 |
| 想审计 AI 讲解的人 | 每个结论要求来源页码或验证记录，不接受「显然」 |

**不适合**：多学生隔离 / 租户、共享题库、K12 课标图谱。这些在需求阶段就明确不做，代码里也没有预留半成品。

## 核心流程

```mermaid
flowchart LR
    A[收资料<br/>教材/考纲/真题] --> B[三层四标<br/>范围·权威·应试]
    B --> C[缺口检测<br/>知识地图]
    C --> D[讲义循环<br/>诊断→讲→例→练→测]
    D --> E[真题带练<br/>七段讲题稿]
    E --> F[追问升级<br/>三层追问稿]
    F --> G[批改归因<br/>五类错因]
    G --> H[卡片与复习<br/>FSRS 排期]
    H --> D
    G --> I[报告与收口<br/>周报/模拟卷/习题册]
```

主循环七步：资料标定 → 范围校准 → 知识地图 → 讲义循环 → 批改归因 → 真题带练 → 沉淀收口。每一步都有对应文档或脚本，不靠模型自由发挥。

## 功能地图

### 1. 资料与范围

- 三层模型：范围层（考纲 > 教材）、权威层（经典 > 教材 > 教辅）、应试层（真题 > 考纲 > 模拟题）。
- 四标入库：`layer / kind / trust / coverage` 缺一项只能进临时区。
- 注意别和存储布局混淆：三层四标管的是「资料谁说了算」，三平面（`notes/` `records/` `views/`）管的是「东西存哪儿」。
- 冲突裁决固定四条，每次冲突落一条 `CONF` 记录。
- 缺口检测输出三类：考纲有教材无、真题有教材无、教材有考纲无。
- 教材换版：章节 diff、页码偏移、已退役题清单。

### 2. 试卷与教材导入

| 能力 | 入口 |
| --- | --- |
| 判断 PDF 走文本层还是 OCR（A/B/mixed） | `scripts/pdf_probe.py` |
| 扫描页 / 拍照单页 OCR，低置信标「待核」 | `scripts/ocr_page.py` |
| 从文本或 OCR 结果切出题目草稿，小数不误切 | `scripts/slice_questions.py` |
| 多栏 / 跨页：自动提案题号区域，模型复核 bbox 后裁图 | `scripts/page_regions.py --suggest` |
| 题目 schema、题数、分值、总分、题型分布质检 | `scripts/intake_check.py` |
| 印刷目录抽取，供模型校对成章节树 | `scripts/toc_extract.py` |
| 两本教材讲同一内容：按语义配对成对位置，未匹配块列候选待核对 | `scripts/book_align.py` |

质量门不通过就不入库，不把「大概齐」当数据。

### 3. 讲解与追问

讲题稿固定七段：

```text
题目复述 → 定性 → 完整步骤 → 考场精简写法 → 验算与边界 → 易错点（含同类题对比）→ 一句话总结
```

追问固定三层：

```text
一句话结论 → 至少两种视角 + 按学科包验证 → 记号/定义拆解
```

写完跑 `scripts/explain_lint.py`：缺段、易错点少于 3 条、追问少于两个视角、没有验证表，都会退出 1。验证表按学科策略判定：`--subject calculus` 读学科包的 `verify: numeric`，要求数值/特殊值；`--subject history` 读 `verify: evidence`，要求史料或评分点证据；也可用 `--verify evidence` 直接指定。结构不合格不算成稿。

用户要「更优解 / 一题多解 / 搜一下 B 站」时，先做一轮解法检索（本地库 → 教材 → StackExchange / arXiv → B 站 → 社区），再输出：

```text
常规解法（必须排第一） → 多解对比表（解法/关键步骤/适用/耗时/风险/验算）→ 验算 → 来源 → 一句话选择建议
```

替代解法最多两种，每种都要能复现、能验算、有失效条件；来源给 URL + 访问日期，没联网就写「未外部检索」。多解稿跑 `explain_lint.py --level multi`（同样支持 `--subject/--verify`），缺常规解法、对比表、验算或来源都会退出 1。协议见 [references/solution-research.md](references/solution-research.md)。

外部检索用自带的零 key 脚本，不依赖宿主是否开放搜索工具：

```bash
python scripts/web_search.py "tanx-sinx/x^3 一题多解" \
  --include-domains bilibili.com,math.stackexchange.com,arxiv.org \
  --preferred-domains math.stackexchange.com,bilibili.com \
  --fallback-query "limit (tan x - sin x)/x^3 without lhopital" \
  --max-results 5 --min-results 2 --timeout 60 --max-chars 2800
```

Brave → Yahoo → Bing 顺序回退，`status=ok` 即停；结果带标题与正文摘要，字符预算、域名白名单、反爬识别（`challenge-detected`）与失败原因都写进 JSON。Bing 是服务端渲染页，解析 `li.b_algo` 并把 `/ck/a?...&u=a1...` 跳转解回真实地址，用来补 Brave 前端懒加载拿不到摘要的情况。中文查询常拿不到 StackExchange 结果，`--fallback-query` 会在首个查询无结果、结果弱（少于 `--min-results`、摘要全空、白名单被全部滤空）时补一次英文查询。相关性门按查询词与标题/摘要的重合度过滤，反爬降级页那种「带摘要但整页跑题」的结果会被丢掉，不会误报 `ok`。只有 `ok` 才允许把结果当外部来源；`degraded`（结果偏少、摘要全空、`filterRelaxed=true`）可引用但必须标注「未按域名过滤 / 结果偏少」，`error` 一律降级为「未外部检索」。

### 4. 批改、记忆与复习

- 五类错因：概念 / 运算 / 表述 / 方法选择 / 审题。
- 每个高频误解配 1 道探测题；错题沉淀进 `records/errors.jsonl`。
- 多步卡按最弱一步评分，不是二值回忆。
- FSRS 排期：回放历史算 `due / interval_days`；未装 `fsrs` 时显式降级四档阶梯，字段不变。
- Obsidian 复习：`export_cards.py` 每卡一个文件，写 `问题` / `?` / 答案 / `#review`；文件名带稳定 ID，改标题不丢复习进度，配 Spaced Repetition 插件直接复习。
- 掌握度用证据计数四级（L0–L3），样本 < 5 只报「证据不足」，不估概率。
- 新会话先确定本聊天 ID 并 resolve 已选库，再以同一作用域跑 `session_digest.py`：只读 `progress.md` 与 `records/`，≤ 2000 字，按指针取单篇，不整库读入。

### 5. 知识库、检索与报告

- 三平面存储：`notes/` 叙述层、`records/` 记录层、`views/` 可重建派生层。`records/*.jsonl` 以追加为主；卡片 `status`、错题 `count/status`、复习 `due` 这类状态字段允许原地更新，历史仍以 `reviews.jsonl` 回放为准。
- 混合检索：SQLite FTS5（BM25）+ 字符 bigram 余弦 + RRF，可降级到 `bm25` 或 `vector`。默认两条字面分支，不依赖任何模型；`kb_index.py embed` 会按 `STUDY_COACH_EMBED_CMD` 或已安装的 `sentence-transformers` 生成 `embeddings.jsonl`，之后 `--mode semantic` 和 hybrid 的第三路语义分支才启用。缓存绑定切块 ID/标题/正文的 SHA-256 和模型身份（外部命令用 `STUDY_COACH_EMBED_NAME` 声明），等长改写、只改标题或同维换模型都会失效重建；读取时还会校验向量 ID 集合、条数、维度与数值有效性，写盘先落临时文件再原子替换。显式 `--mode semantic` 缺后端、缓存、身份或完整性不符时退出 3；hybrid 只在缓存可用时加第三路，否则保持两路并提示重建。
- 题型卡片、易错点汇总、学情快照、双链反查、高频困惑点统计。
- 结构地图：`structure_map.py` 把知识地图按必掌握/高频/了解重排，只画前置依赖，单列未知区域；成环与 `--strict` 门槛可判失败。
- 一页速查表：`cheatsheet.py` 只收公式+条件、易混对照、识别信号、陷阱清单，输出 A4 黑白打印 HTML；缺易混与陷阱直接判不合格。
- 整卷报告：题型分布、分值、考点分布、难度曲线、陷阱清单、高频母题。
- 模拟卷：按原卷结构生成组卷蓝图与逐步 rubric。
- 习题册导出：Markdown / 可打印 HTML，题目区与答案区分开。
- 周报：事件、退出票、复习、错题、困惑一次汇总。

## 想刷一轮卡片

说「来一轮主动回忆」「今天别出新卡」即可进入逐题练习。先确认本聊天已选持久库与已学范围，再只读生成题单：

```powershell
python "$SkillRoot/scripts/review_schedule.py" --chat-id '<本聊天键>' --kb "$KB" --queue --limit 10 --new-limit 2 --json
# 时间紧，只复习到期卡：--limit 5 --new-limit 0
```

本轮总量默认 10，新卡最多 2，0 可禁新卡；先到期，展示剩余数，只输出正面、强制 LaTeX。聊天每次只问一题，先具体反馈与提示重试，需要时再解答；明确确认评分后才单独写复习记录，跳过不记分。预览和跳过不消费记录；可显式加 `--daily-limit 10 --daily-new-limit 2` 按本库本地日有效评分跨轮累计，未设不加日限制，0生效。日新卡额度满仍可复习旧卡；只读建议不阻断原评分接口。Skill在本聊天沿用设定，单次「今天」跨日过期，「每天」才持续，不写全局配置或配额文件。见 [主动回忆与 Anki / Obsidian SR / DeepTutor / 同类 Skill 的取舍](references/active-recall.md)。

## 快速开始

### 1. 安装

```bash
git clone https://github.com/geyadawang-boop/study-coach.git
```

把 `study-coach/` 放进你的 Agent 技能目录（例如 `~/.trae-cn/skills/study-coach`，具体以你所用的客户端为准），入口文件是 `SKILL.md`。

每个对话先确定自己的标识和持久目录，不能沿用上个聊天、同一工作目录或同学科的库。无标识或未选择时仍可讲题，不读写学习记录。真实 `CODEX_THREAD_ID` 可自动识别；不要假设 TRAE CN 有宿主 ID。无宿主标识时，安装后的 Python 入口先生成本聊天键：

```powershell
$SkillRoot = Join-Path $HOME '.trae-cn/skills/study-coach'
python "$SkillRoot/scripts/kb_location.py" new-chat --json
```

Agent 仅在本聊天上下文保留返回键，后续每条命令传同一个 `--chat-id '<本聊天键>'`，不写全局 profile，也不在新聊天复用。键丢失不自动找其他库。每次独立终端调用需重新提供 `$SkillRoot` 或直接使用脚本绝对路径。

```powershell
python "$SkillRoot/scripts/kb_location.py" status --chat-id '<本聊天键>' --json
# 向用户展示本聊天独立建议位置并询问；确认绝对持久目录后才执行：
python "$SkillRoot/scripts/kb_location.py" select '<已确认的绝对学习库路径>' --create --chat-id '<本聊天键>' --json
# 接入已有库去掉 --create，不覆盖原数据
$KB = python "$SkillRoot/scripts/kb_location.py" resolve --chat-id '<本聊天键>'
if ($LASTEXITCODE -ne 0) { throw '请先确认或恢复本对话学习库' }
python "$SkillRoot/scripts/session_digest.py" --chat-id '<本聊天键>' --kb "$KB" --json
python "$SkillRoot/scripts/kb_view.py" --chat-id '<本聊天键>' --kb "$KB"
```

Bash 取路径用 `KB="$(python "$SkillRoot/scripts/kb_location.py" resolve --chat-id '<本聊天键>')" || exit 1`，随后每条普通工具命令也加同一个标识。真实宿主环境有 ID 时可省略标识参数。完整的 TRAE 逐命令流程见 [对话隔离说明](references/chat-isolation.md)。

选择按标识摘要分别保存在家目录 `.config/study-coach/chats/`，原始 ID 不落盘，建议库目录也各自不同。切换一个对话不改变其他对话；误选其他聊天库或父子重叠目录会阻止，明确共享同库才用 `--share`。旧 v5.7.8 全局 `location.json` 保留，只有用户确认 `adopt-legacy --confirm` 才接入。TEMP/TMP、TRAE 缓存、外部链接及冲突 `--kb` / `--out` / 数据库都拒绝；缺库不重建、不回退 CWD。新建只建空骨架，旧临时库只给无损迁移指引。未选择仍可讲题。

运行环境：Python **3.11+**（推荐 3.12 / 3.13）。3.9 与 3.10 已停止维护，本仓库不再承诺兼容；CI 矩阵覆盖 3.11 / 3.12 / 3.13。

核心脚本只用 Python 标准库；以下依赖按需安装：

```bash
pip install fsrs            # FSRS 复习排期，缺失时自动降级四档阶梯
pip install pymupdf         # PDF 文本层/渲染；未装时 PDF 相关脚本提示并跳过
pip install sympy           # 步骤等价与特殊值验算
```

### 2. npm 打包分发（可选，不替代 Python）

仓库带 `package.json` 与零依赖安装器，只做本地 / Release 分发，不发布 npm registry：

```bash
npm pack                                    # 产出 study-coach-5.8.1.tgz
npx ./study-coach-5.8.1.tgz install --dest ~/.trae-cn/skills/study-coach
npx ./study-coach-5.8.1.tgz doctor --dest ~/.trae-cn/skills/study-coach
```

`install` 只覆盖同名文件，不删除目标目录里的任何内容；目标已有 `SKILL.md` 时要加 `--force`。`doctor` 会调用 Python 跑 43 项验收，所以 Python 3.11+（推荐 3.12 / 3.13）是硬要求，低于 3.11 会直接给出提示并以 2 退出，npm 只负责搬文件。

### 3. 第一次对话

直接说你要准备什么考试、手上有什么资料：

```text
我两周后期末考试，教材和老师划的范围在附件里，帮我建个复习计划。
```

Skill 会先收「主教材 / 考纲 / 考试信息」三件套，再按三层四标入库、检测缺口、建知识地图，然后才开始讲。

### 4. 常用说法

| 你说 | 它会做 |
| --- | --- |
| 我下周考试，手上只有教材和老师划的范围，资料该怎么分级 | 资料分层与缺口检测 |
| 把这份期中卷子导进来，整理成能统计的题目数据 | PDF 判定 → 切题 → 质量门 |
| 这题我没有思路，先别告诉我完整解法 | 五级提示，从最低级开始 |
| 这题讲完帮我检查讲题稿七段有没有缺 | `explain_lint.py` 结构检查 |
| 追问稿只有一种推导，够不够深 | 追问三层检查 |
| 这题有没有更优解，去 B 站搜一下 | 检索并并列常规解法与替代解法 |
| 同时给我常规解法和两种巧解 | 多解对比表 + 验算 + 来源 |
| 我这张卡什么时候再复习 | 回放复习历史算 FSRS 到期 |
| 分析一下这份真题卷都考了什么，分值怎么分布 | 整卷报告 |
| 把错题导出成能打印的册子 | 习题册导出 |

## 本地知识库管理

`知识库模板/` 是验收用的最小样例库，不能充当新用户的真实进度。新用户先确认位置并创建空库；以下 `$KB` 均来自本聊天同一 `--chat-id` 成功的 `kb_location.py resolve`；普通命令也要带该标识（或由真实宿主环境提供），，是已选绝对路径：

| 动作 | 命令 | 产出 |
| --- | --- | --- |
| 体检 | `python scripts/kb_health.py "$KB"` | 孤儿记录、断链、过期卡、坏 JSONL |
| 生成视图 | `python scripts/kb_view.py --kb "$KB"` | 资料清单、题型卡片、易错点汇总、学情快照、双链反查 |
| 困惑统计 | `python scripts/kb_stats.py "$KB/records/confusions.jsonl" --output "$KB/views/高频困惑点统计.md"` | 高频困惑点 |
| 建索引 | `python scripts/kb_index.py build "$KB" --db "$KB/.index/index.db"` | FTS5 索引，可删可重建 |
| 检索 | `python scripts/kb_index.py search "$KB/.index/index.db" "有理化" --top 5` | 命中笔记与切块；`--mode bm25/vector/semantic` |
| 语义检索（可选） | `python scripts/kb_index.py embed "$KB/.index/index.db"` 后加 `--mode semantic` | 需 `STUDY_COACH_EMBED_CMD` 或 `sentence-transformers`；缺后端退出 3 |
| 双教材语义对照 | `python scripts/book_align.py "$KB/.index/index.db" --main 甲书 --other 乙书` | 按切块余弦一对一配对；未匹配块列候选待核对，不等于另一本没讲 |
| 复习排期 | `python scripts/review_schedule.py --kb "$KB"` | 到期卡与间隔 |
| 导出 Obsidian 卡 | `python scripts/export_cards.py --kb "$KB"` | `notes/cards/CARD-xxxx-*.md`，一卡一文件 |
| 结构地图 | `python scripts/structure_map.py --kb "$KB"` | `views/结构地图.md`，三档优先级 + 依赖 + 未知区域 |
| 一页速查表 | `python scripts/cheatsheet.py --kb "$KB"` | `views/速查表.md` / `.html`，A4 黑白打印 |
| 导出 Anki TSV | `python scripts/export_anki.py --kb "$KB"` | `views/anki-cards.tsv`，GUID 去重，无需 AnkiConnect |
| 开场摘要 | `python scripts/session_digest.py --kb "$KB"` | ≤ 2000 字续接摘要，不读整篇笔记 |

模板自带一条完整链路：`DOC-0001` 资料、`LEC-001` 讲义、`CARD-0001` 卡片、`ERR-0001` 错题、`CONF-0001` 困惑、`EVT-000001` 事件。该链路用于合成验收，体检提示和索引切块数量以当前脚本实际输出为准。

## 目录结构

```text
study-coach/
├── SKILL.md                 # 技能入口：触发语、主循环、硬规则、完成标准
├── package.json             # npm pack 清单，version 与 git tag 对齐
├── checks.json              # 43 项验收清单
├── references/              # 协议、会话隔离与主动回忆说明 + capabilities.json
│   ├── source-layers.md     # 资料分层、冲突裁决、缺口检测
│   ├── lecture-and-drill.md # 九步讲义循环、七段讲题、三层追问
│   ├── solution-research.md # 解法检索、多解对比、来源与降级
│   ├── paper-intake.md      # 试卷导入、切题、质量门
│   ├── error-taxonomy.md    # 五类错因、变式协议、对比式评分
│   ├── knowledge-base.md    # 三平面存储、卡片、掌握度、复习
│   ├── output-contract.md   # 输出模板、公式渲染、引用规则
│   ├── research.md          # 检索、引用回指、失败降级
│   └── tech-stack.md        # 选型、依赖、升级触发条件
├── scripts/                 # 标准库 CLI、共享模块与合成回归
├── subjects/calculus/       # 学科插件：考纲、渲染、题型、误解库、术语、验证策略
├── subjects/history/        # 文科插件：史料对应、时空定位、因果链、评分点（verify: evidence）
├── 知识库模板/              # 仅供验收的样例库，含示例讲义与记录；真实库由位置入口建空骨架
├── evals/                   # 行为、检索、跨学科改写、路由回归与合成 fixtures
├── npm/bin/study-coach.js   # 零依赖安装器：install / doctor
└── agents/openai.yaml       # Agent 接口描述
```

新增学科只写 `subjects/<学科>/`（含 `verification.md` 验证策略），不改主循环。

## 质量门与实测

```bash
python scripts/run_checks.py --skill-root .
# passed=42 failed=0 skipped=1     ← skipped 是 kb_health，未指定 --kb 不体检

python scripts/run_checks.py --skill-root . --kb "<已确认的绝对学习库路径>"
# passed=43 failed=0 skipped=0（合成模板验收；真实库以输出为准）

python scripts/route.py --eval evals/routing.jsonl
# top1=68/68 (100%)  top3=68/68 (100%)
```

未装 PyMuPDF / fsrs 时，相关检查会显式 SKIP，不会假装 PASS。CI 跑两个 job：`checks` 只用标准库覆盖 3.11–3.13，`full-deps` 装齐 fsrs / sympy / pymupdf 后跑同一批检查，避免这三类分支长期只走 SKIP；OCR 检查仍需本机或 CI 另装 RapidOCR。

当前基线：

| 项目 | 数量 / 结果 |
| --- | --- |
| 验收检查 | 43 项；带 `--kb` 时 43 PASS，不带时 42 PASS + 1 SKIP |
| 脚本与共享模块 | 以 `scripts/` 为准 |
| 能力契约 | 以 `references/capabilities.json` 为准；entry/reference 均有存在性验收 |
| 行为评测 | 27 条 |
| 检索评测 | 29 条真实问法，hybrid hit@5 全中 |
| 跨学科改写 | 16 条（calculus + history），字面 hybrid hit@3 12/16，MRR 0.677 |
| 真实语义检索 | `BAAI/bge-small-zh-v1.5`（512 维）hit@3 14/16，MRR 0.812 |
| 路由回归 | top1 / top3 均为 68/68；含主动回忆与缺大纲的考试范围校准 |
| 模板学习库体检 | 无 error；老化等提示随检查日期变化，以实际输出为准 |

下面的语义检索数字是既有固定语料的历史测量，本轮未重新下载模型或复跑语义分支；不能当作本次新增队列的效果证明。

跨学科改写用 `subjects/calculus` + `subjects/history` 共 11 篇文档、63 个切块，问法全部是口语化改写而不是原文关键词。四组对比：

| 模式 | hit@3 | MRR |
| --- | --- | --- |
| `bm25` | 7/16 | 0.438 |
| `vector`（字符 bigram） | 12/16 | 0.677 |
| `hybrid`（两路字面） | 12/16 | 0.677 |
| `semantic`（真实嵌入） | 14/16 | 0.812 |
| `hybrid` + 语义第三路 | 14/16 | 0.781 |

两条未中：「考试只写答案不写过程会不会丢分」（目标 `calculus/render.md`，相关块排第 5）、「二重积分换坐标时多出来的那个因子是什么」（目标 `calculus/glossary.md`，相关块未进前 3）。用同一模型复测既有 29 条微积分问法：`semantic` 28/29、MRR 0.806，`hybrid` + 语义第三路 29/29、MRR 0.908，语义分支没有拖累原基线。

这组数字的边界要说清：语料是学科包文档，不是整本教材；16 条改写集只能证明「语义路可用且优于纯字面」，不能替代教材级端到端评测。`run_checks.py` 只锁 12/16 的字面基线，真实模型评测需要本机下载模型，不进 CI。

这些数字由脚本产出，不靠 README 自证；`run_checks.py` 会检查 `checks.json` 与实现是否一致。

需要说清口径：43 项验收是**格式与工程约束**（schema、退出码、字段、降级路径、样例可跑），`explain_lint.py` 只检查段落、结构与可识别的 LaTeX 展示问题，两者都不判断讲课内容在学科上是否正确。教学质量仍要靠真题对错、退出票与人工复核来验收，不能把「全 PASS」当成学科正确率证明。

## 设计原则

- **证据优先**：按学科包验证（计算验符号/数值，实验查变量与对照，论述查证据与评分点），未验的标 `[未验]`；不靠文风判对错。
- **不替用户思考**：作业模式先给思路链，用户写出解法再批改。
- **不编题**：题面、选项、条件缺失先索取；年份、卷别不确定标「待核」。
- **引用可回指**：`DOC-0001#p58` 或 URL；指不到就删。
- **本地优先**：教材、真题、作业不外传；外部检索只发必要片段。
- **三态声明**：每次改动明确说「已应用 / 部分应用 / 需手工」。
- **强制 LaTeX**：所有教学输出强制 LaTeX，包括聊天中的单独数学符号、化学符号、离子、公式和学习者 Markdown。必须使用数学定界符：行内 `$…$`，展示式 `$$` 独占行；例如 $\pi$、$\leq$、$\mathrm{Na}^{+}$。`--target chat` 与 `--target math-chat` 一律执行此契约，纯文本、未知或不支持排版的客户端也不得降为 Unicode。教学 API 和 CLI 禁用旧 Unicode 选项。`--source` 仅供明确的原始资料查看，原样保留教材、用户引文、普通代码、金额和 records，不能充当教学输出。发送前自检：公式和单独符号都有边界、化学正体与电荷上下标正确、没有 Unicode 教学替代或反引号包装。
- **单用户、可解释**：不做掌握度概率预测，不做多 Agent 互评，不引入黑箱记忆。

## 已知边界

- `explain_lint.py` 只查结构下限，不评讲解质量；文风与类比是否贴切仍靠模型自评与用户反馈。
- 第二个学科包 `subjects/history` 只是中国古代史与近代史的默认范围模板，用来证明验证策略能跨学科下沉，不是完整历史教材。误解库证据未补齐时标 `[待补证据]`，补齐后要求教材版本+页码或史料版本+卷次；考点分布默认不给百分比，给出时必须附考试体系、样本量、来源与统计依据。
- 跨学科改写评测只有 16 条、语料 11 篇文档，不能当成教材级检索质量证明；真实嵌入模型需本机下载，CI 只跑字面基线。
- OCR 与多栏切题的 bbox 需要模型复核，低置信内容标「待核」，不自动猜。
- 路由是有界词义与示例匹配；当前 68 条回归全中，已覆盖缺大纲的范围校准与主动回忆。新说法仍可能误匹配，不能把回归全中当任意自然语言准确率。
- 外部检索依赖网络，超时后显式降级，不会静默卡住。
- 上下文只能浓缩、不能回收：长会话最终仍会被压缩，所以状态必须落到 `progress.md` 与 `records/`，不靠上下文记忆。
- StackExchange 只作验算与反例来源，中文题干需先译成英文关键词；它不是考纲依据，也不做首选检索源。
- PDF / OCR / SymPy 相关检查在依赖缺失时会 SKIP，不会假装通过；CI 的 `full-deps` job 覆盖 PDF 与 SymPy 分支，OCR 分支仍需 RapidOCR。
- PyMuPDF 1.28 起 `import fitz` 会向 stdout 打弃用横幅；所有脚本统一走 `fitz_compat.py`，JSON 输出不会被污染。
- Windows 控制台/管道中文乱码时先设 `$env:PYTHONUTF8="1"`；脚本读写文件已固定 UTF-8。

## 数据与隐私

- 仓库只包含 Skill 本体（规则、脚本、样例），不包含任何个人学习库。
- 运行前必须询问用户并记住其确认的持久学习库绝对路径；不在当前目录、系统或 TRAE CN temp 默认建库。未选择仍可讲题，不保存学习记录。
- `.gitignore` 已排除 `学习库/`、`.index/`、`__pycache__/`，避免误提交个人数据。

## 反馈

发现问题时，最有用的反馈不是「讲得不好」，而是一个可复现的输入：

1. 原始说法；
2. 期望入口或输出；
3. 实际结果；
4. 如果涉及讲题，附上哪一段缺失。

新增规则时按「改协议 → 加 fixture → 加检查」走，避免只改文档不落测试。

补丁 v5.8.1：[跨轮次每日学习预算](references/release-v5.8.1.md)。

版本 v5.8.0：[限量主动回忆与精确到期](references/release-v5.8.0.md)。

补丁 v5.7.9：[每个对话独立选择与防串库](references/release-v5.7.9.md)。

补丁 v5.7.8：[持久学习库位置与显式选择](references/release-v5.7.8.md)。

补丁 v5.7.7：[科学记号与学习导出保真修复](references/release-v5.7.7.md)。

补丁 v5.7.6：[正常教学公式与离线排版说明](references/release-v5.7.6.md)。

科学公式与符号显示：[分目标展示说明](references/scientific-display.md)，覆盖聊天、Obsidian、Anki 和离线打印；化学/生物细节可从 SKILL 资源表进入。

数学聊天正常入口：`python scripts/scientific_text.py --target math-chat --input source.md`。美元数学客户端可加 `--delimiters dollar`；其余能力选项与旧出口兼容见科学展示说明。
