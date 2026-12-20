# 知识库维护与存储

存储分三层，各管一件事：

| 层 | 位置 | 角色 | 谁写 |
| --- | --- | --- | --- |
| 叙述层 | `notes/*.md` | 讲义、真题、复盘正文，人类可读 | 模型写，用户改 |
| 记录层 | `records/*.jsonl` | 卡片、错题、困惑、复习、事件，机器可读 | 追加为主，状态字段可更新 |
| 视图层 | `views/*.md` | 由记录层生成的人读汇总 | 脚本生成，不手改 |
| 缓存层 | `.index/index.db` | FTS5 检索索引，可删可重建 | `kb_index.py` |

**两条铁律**：`views/` 不手改；`.index/` 丢了不影响任何数据。

## 持久位置与换库

先按 [不同对话隔离流程](chat-isolation.md) 确定真实宿主 ID 或仅留本聊天的随机键。每个对话独立选择，以下位置命令和普通工具命令都须带同一个 `--chat-id`（真实宿主环境存在时可省略）。未确定本对话并 resolve 成功前不读摘要或记录，不能沿用全局选择。

首次保存前必须先询问用户位置，可建议家目录 `Documents/StudyCoach/<学科>`，也可选择持久数据盘。建议路径不自动创建；不选择则不写笔记、记录或用户配置，仍可讲题。安装后的 Python 入口是 `<Skill绝对目录>/scripts/kb_location.py`。

- `status --json`：只读查看当前库或待选择状态；不会探测写入临时文件，不创建配置/目录。
- `select "<已确认的绝对学习库路径>" --create --json`：用户明确选择后创建空骨架，也允许已有空目录，保留该目录身份和权限。
- `select "<已有学习库的绝对路径>" --json`：接入已有学习库，保持其记录原样；不补写或覆盖内容。
- `resolve` / `resolve --json`：取回已选择绝对路径；失败退出 2，禁止以 CWD 顶替。

选择按会话摘要分别保存在家目录 `.config/study-coach/chats/`，不跟随当前目录或学科/标题；旧全局 `location.json` 保留，只有明确 `adopt-legacy --confirm` 才接入；配置本身也不能在 temp。系统 TEMP/TMP、完整名称 temp/tmp、TRAE CN 临时/缓存目录以及链接/目录联接到临时区都拒绝；相对路径拒绝。`templates`、`temperature` 不是临时目录。

开场只显示本对话当前库，确认标识与 resolve 成功后才读摘要。新学科可新选独立库；问清「沿用当前库还是换库」，用户明确决定后才 `select`。旧库保留，不混合也不删除。已选目录缺失、被替换、无权限或配置损坏时停止写入，修复或明确换库后继续，不在空目录偷偷重建。状态只读；明确的测试 fixture、只读检查和导出仍可显式传 `--kb`，不会更改全局选择。

### 旧临时库的无损迁移

1. 先告知旧库在临时目录、当前选择与风险，询问要长期保存到哪里；未经选择不自动移动、覆盖或清空。
2. 用户选定一个新的空持久目录后，先备份旧库，再**复制**整个库（含 records、notes、fig、progress 与隐藏状态）；不要只复制 views 或模板。保留旧库和备份，目标存在数据时停下，另选目录。
3. 对比文件数量、大小或哈希，运行 `kb_health.py "<新库绝对路径>"` 验证。脚本未提供自动迁移，不会搬运用户数据。
4. 用户确认副本完整后运行 `kb_location.py select "<新库绝对路径>"` 接入，再 `resolve` 核对当前选择。不要未经用户要求清理旧库；已选库失踪应恢复或重新明确选择。

后文命令的 `$KB` 均指成功执行 `resolve` 得到的绝对路径，含空格时必须加引号；从未选库时不得执行写入工具。Bash 可用 `KB="$(python "$SkillRoot/scripts/kb_location.py" resolve)" || exit 1`，PowerShell 必须检查 `$LASTEXITCODE` 后再继续。

## 目录

```text
学习库/
├── 00-范围与规则.md
├── 01-知识地图.md
├── 02-资料清单.md          ← 由 records/sources.jsonl 渲染
├── notes/
│   ├── LEC-001-函数与极限.md
│   ├── TP-2024A-Q3.md
│   └── PAPER-2024A.md        ← 整卷解剖报告
├── fig/                      ← 题目图、函数图，按卷别-页-题命名
├── records/
│   ├── cards.jsonl
│   ├── errors.jsonl
│   ├── confusions.jsonl
│   ├── reviews.jsonl
│   ├── events.jsonl
│   ├── corrections.jsonl    ← 用户纠错与 AI 易错点日志
│   └── sources.jsonl       ← 资料四标：layer/kind/trust/coverage
├── views/
│   ├── 题型卡片.md
│   ├── 易错点汇总.md
│   ├── 学情快照.md
│   ├── 双链反查.md
│   ├── 高频困惑点统计.md
│   └── 习题册.md / 习题册.html   ← 按需导出，可打印
├── .index/index.db
└── progress.md
```

`sources.jsonl` 的字段与判定规则见 `references/source-layers.md`。`02-资料清单.md` 是视图，不手改。

`progress.md` 只存指针，不存统计：

```markdown
- 当前阶段：第3章讲义
- 最近一讲：LEC-003（退出票：通过）
- 下一入口：LEC-004 入场诊断
- 未闭环缺口：2
- 最近事件：EVT-000123
```

## ID 规则

`CARD-0007` / `ERR-0012` / `CONF-0031` / `REV-0004` / `CORR-0002` / `EVT-000123`：四位零填充（事件六位），只增不改，永不复用。更正用新记录 + `"supersedes": "CARD-0007"`，不原地改历史。

## cards.jsonl

```json
{"schema":1,"id":"CARD-0007","ts":"2026-11-07","type":"步骤","title":"0/0 型极限含根式","signal":["分子分母含根号","$x\\rightarrow0$"],"method":"有理化 + 等价无穷小","steps":["有理化","整理为乘积","等价替换"],"boundary":"根号内为负或 $x\\rightarrow\\infty$ 时改用倒代换","evidence":["TP-2024A-Q3"],"errors":["ERR-0012"],"parent":null,"status":"hypothesis"}
```

规则：

- **卡片分四类，粒度不同**：`定义` 装概念与记号，一张一个概念；`定理` 装条件与结论，必须带适用条件；`步骤` 装一个可执行流程，按步拆；`陷阱` 装一个反例或易错模式，只写“什么信号下会错、怎么避开”。`type` 字段取这四类之一。
- 一张卡只装一个题型；`signal` 必须是题面可见特征，不写“感觉像”。
- `boundary` 必须写反例条件；没有反例说明还没想清楚。
- 新卡先 `hypothesis`；至少 2 道不同来源的题验证后才改 `verified`。
- 一张卡含多个独立步骤时拆成多张，用 `parent` 指向母卡，不把"第几步"塞进一张卡。
- 多步卡的复习评分以最弱一步为准；只评价"整体会了"不算通过。

## 前置依赖与断层检测

知识点不是平铺的。`01-知识地图.md` 每个节点除状态外，还要写 `prerequisites`：

```markdown
| 知识点 | 考纲要求 | 前置 | 状态 | 证据 |
| --- | --- | --- | --- | --- |
| 洛必达法则 | 掌握 | 极限四则运算；$0/0$ 与 $\infty/\infty$ 判型 | L2 | EVT-000031 |
| 泰勒公式 | 掌握 | 高阶导数；等价无穷小 | 未讲 | - |
```

- 前置只写直接依赖，不写整条链；形成的是有向无环图，不允许成环。
- 讲一个新节点前先检查前置状态：前置为 L0/L1 时先补前置，不硬推新内容。
- 做题暴露错误时向上游查一层：错在洛必达，先看判型与四则运算是否 L2。
- 断层写进 `progress.md` 的“未闭环缺口”，并在知识地图标“待补前置”。

## 掌握度：四级 + 证据计数

对外只报四级，内部只数证据，不估概率：

| 级 | 定义 | 需要证据 |
| --- | --- | --- |
| L0 未掌握 | 不能独立开始 | 无 |
| L1 依赖提示 | 在提示 2–3 级下完成 | 1 次带提示正确 |
| L2 独立正确 | 无提示、限时内做对同型题 | 退出票通过 + 1 道变式 |
| L3 稳定迁移 | 换问法、跨章综合仍对，且隔 7 天仍对 | 2 个不同来源的题 + 到期复习 rating ≥ 3 |

规则：

- 升级必须有上表证据，不凭"讲过了"或"听懂了"。
- 连续 2 次错，或到期复习 rating ≤ 2，降一级。
- 单个知识点证据少于 5 次时只报"证据不足"，不报百分比。
- 掌握度写在 `01-知识地图.md` 的状态列，证据 ID 跟在后面，例如 `L2 (EVT-000031, CARD-0007)`。

## corrections.jsonl

```json
{"schema":1,"id":"CORR-0002","ts":"2026-11-07","ref":"LEC-003","claim":"把 o(x) 写成 O(x)","correction":"应为 o(x)，并补一句定义","scope":["note","card"],"ai_pattern":"无穷小阶的记号混用","status":"fixed"}
```

- `ref` 指向被纠正的 note 或 card；`scope` 写受影响的层面。
- `ai_pattern` 用一句话写"我错在哪类模式"，下次讲同知识点先自检。
- 纠错不改历史：note 里标"已更正（CORR-0002）"，卡片新建一条并 `supersedes`。
- 处理完改 `fixed`，未处理保持 `open`。

## errors.jsonl

```json
{"schema":1,"id":"ERR-0012","ts":"2026-11-07","chapter":"第2章","concept":"无穷小比较","desc":"把 o(x) 当成 O(x)","consequence":"结论错","fix":"先写定义再比较阶","count":2,"first_seen":"2026-11-06","source":"LEC-003","status":"open"}
```

- 只收真实发生过的错误；同一错误再次出现时 `count += 1`，不新建。
- `consequence` 只写“丢分 / 结论错 / 表述不规范”三类。
- 已通过变式与回测的改 `closed`，不删除。

## confusions.jsonl

```json
{"schema":1,"id":"CONF-0031","date":"2026-11-07","tag":"无穷小的阶","chapter":"第2章","kind":"概念","note":"分不清 o(x) 与 O(x)","ask_count":1}
```

- `tag` 是复用键，同一概念必须同一写法。
- `kind` 限定：概念 / 运算 / 表述 / 方法选择 / 审题。

## reviews.jsonl

```json
{"schema":1,"id":"REV-0004","card_id":"CARD-0007","ts":"2026-11-07T14:20:00+08:00","rating":3,"step_scores":[3,2,3],"interval_days":7,"due":"2026-11-14"}
```

多步卡先逐步问，把最弱一步记进 `rating`；`step_scores` 可选，记录每步评分，`rating` 必须等于其中的最小值。

主动回忆使用 [只读有限队列](active-recall.md)：`review_schedule.py --queue --limit 10 --new-limit 2`，每轮总题数与新卡分别限制，先到期再新卡；时间紧设新卡 0。队列不改记录、不重新排期，只给正面，不能夹带 --grade/--record。聊天逐题等待、给具体提示和再试机会；用户明确评分才写记录，跳过不记分。所有命令继续带本聊天标识和已选绝对 --kb。

每日预算可选 `--daily-limit` / `--daily-new-limit`，只用于只读队列：从本库全部有效评分按本地日实时累计，重复评分占总次数、首次评分的新卡每天每卡只计一次；0生效、缺省不限日量。--card不能重置用量，退役/更正不返还已发生工作量，孤儿/坏/未来记录不计。预览/跳过不消费，不另写配额状态；它不阻断用户明确评分的原接口，也不是并发写锁。只在本聊天沿用用户预算，单次「今天」跨日到期，「每天」才持续。详见主动回忆文档的计数与余量口径。

摘要/快照与队列共享资格判定：有效历史按时间、due_at 按真实时刻，旧 due 日期按本地日；退役/被替代卡与孤儿不计待复习。摘要默认当前时刻，显式日期仍可查看整日历史；历史复习工作量与当前活动卡待答数分开。库健康检查保持前日及更早积压的日审计口径。

默认用 FSRS 回放历史算下一次间隔，`interval_days` 是距上次复习的天数（当天学习步小于 1 天，如 0.01）：

```text
# 看所有卡的到期与逾期
python scripts/review_schedule.py --kb "$KB"

# 问“下次评 3 分会排到哪天”；--record 追加一条 REV 并写回 due
python scripts/review_schedule.py --kb "$KB" --grade CARD-0007:3 --record

# 显式时间（可省略，省略时用真实当前时间）
python scripts/review_schedule.py --kb "$KB" --grade CARD-0007:3 --at 2026-11-08T18:30:00+08:00 --record
```

调度器每次从 `records/reviews.jsonl` 按 UTC 真实时刻、REV 编号顺序重建截至 `--at` 的状态，不另存黑箱；`--engine ladder` 或未装 `fsrs` 时退回下表，字段完全一致。`--record` 不传 `--at` 时写当前真实时间；显式传时间则原样保留偏移，同一天多次复习不会合并。`--at` 只给日期时按 `STUDY_COACH_TZ`（IANA 名称，未设则本机时区）的 09:00 解释；旧记录只有日期时也按同样规则兼容回放。`interval_days` 取整天、`due` 保留日期供视图兼容，新记录另存完整偏移的 `due_at`。FSRS 禁用随机扰动，重放优先恢复已存到期时间；旧 `due` 仅锚定本地日期，时分沿用确定性回放，避免把晚间分钟学习步改到当天 09:00。阶梯回放同样尊重已存到期日期。旧记录缺 `engine` 按 FSRS 正常回放。

四档阶梯（仅作降级与对照）：

| rating | 含义 | 下次间隔 |
| --- | --- | --- |
| 1 | 不会 | 1 天 |
| 2 | 想起来一半 | 3 天 |
| 3 | 基本会 | 7 天 |
| 4 | 秒答 | 16 天 |

连续两次 rating ≥3 升到 35 天。判分语义保持不变：`rating` 仍是 1–4，多步卡取最弱一步。

## events.jsonl

```json
{"schema":1,"id":"EVT-000123","ts":"2026-11-07T10:20:00+08:00","stage":"lecture","action":"exit_ticket","ref":"LEC-003","result":"pass","payload":{}}
```

`action` 只用固定值：`intake` / `diagnose` / `lecture` / `drill` / `grade` / `exit_ticket` / `mock` / `override`。`intake` 记录资料入库，`override` 记录用户跳步或坚持推进。

## 生成与检索

```text
# 渲染卡片与错题视图，同时生成 views/双链反查.md
python scripts/kb_view.py --kb "$KB"

# 复习排期（FSRS 回放；--engine ladder 可对照四档阶梯）
python scripts/review_schedule.py --kb "$KB" --json

# 困惑点排行
python scripts/kb_stats.py "$KB/records/confusions.jsonl" \
  --output "$KB/views/高频困惑点统计.md" --top 15

# 建索引（Markdown 是内容真相，索引只是缓存）
python scripts/kb_index.py build "$KB" --db "$KB/.index/index.db"
python scripts/kb_index.py search "$KB/.index/index.db" "洛必达 适用条件" --top 5
python scripts/kb_index.py search "$KB/.index/index.db" "洛必达" --mode vector
python scripts/kb_index.py eval "$KB/.index/index.db" "$KB/evals/retrieval.jsonl" --top 5

# 可选语义检索：先建嵌入缓存，再用 semantic / hybrid 第三路
python scripts/kb_index.py embed "$KB/.index/index.db"
python scripts/kb_index.py search "$KB/.index/index.db" "未定式怎么处理" --mode semantic

# 两本教材讲同一内容：语义对齐，不按章节标题对齐
# 前提：两本书各占知识库下一个第一级目录（如 学习库/甲书/、学习库/乙书/）
python scripts/book_align.py "$KB/.index/index.db" --main 甲书 --other 乙书 \
  --out "$KB/views/双教材对照.md"

# 按考点导出可打印习题册（题目区 + 答案区）
python scripts/export_book.py --kb "$KB" --concept 极限 --format html
```

检索结果按路径回读原文，不把片段当引用。

语义检索不是默认能力：`embed` 优先读 `STUDY_COACH_EMBED_CMD`（stdin 收 JSON 字符串数组、stdout 回 JSON 向量数组），其次用已安装的 `sentence-transformers`，两者都没有就退出 3。缓存 `embeddings.jsonl` 与 `index.db` 同目录，绑定切块 ID/标题/正文的 SHA-256 与嵌入模型身份：内容等长改写、只改标题或换模型都会让旧缓存失效，普通 `embed` 自动重算，`--mode semantic` 则明确要求重建；读取时校验向量 ID 集合、条数、维度与数值有效性，不完整的缓存按损坏处理，写盘先写临时文件再原子替换。外部命令用 `STUDY_COACH_EMBED_NAME` 声明模型名（不声明则取命令哈希，换命令即换代），`sentence-transformers` 用 `STUDY_COACH_EMBED_MODEL`。没有缓存时默认 hybrid 仍是 BM25 + 字符 bigram 两路，行为不变。

双教材对照使用达阈值候选作贪心一对一代表配对，不保证全局最优或最大配对数。未匹配不代表另一书没讲，尤其要复核一对多/多对一关系；切块配对率不等于知识覆盖率。位置含块号与短摘要，重建索引后 chunk id 可能变化，引用前按路径与摘要回读原文。

`--json` 中每条 `pairs` 带 `main`/`other` 位置字符串与 `mainChunkId`/`mainOrd`/`mainPreview`、`otherChunkId`/`otherOrd`/`otherPreview`；`unmatchedMain`/`unmatchedOther` 带 `location`、`chunkId`、`ord`、`preview` 和对方书里的 `candidates`（`location`、`sim`）；`pairRate` 是双向切块配对率。不再输出 `coverage`、`onlyMain`、`onlyOther` 这类容易被读成知识缺口的字段。

## 双链反查

`kb_view.py` 扫描 `notes/` 与根目录 Markdown 中的 `[[目标]]`，生成 `views/双链反查.md`：

- 目标可以是笔记文件名、笔记 ID 前缀（`LEC-003` → `LEC-003-无穷小比较.md`）、`CARD-*`、`ERR-*`、`CONF-*`；
- 解析不到的目标标「断链」，列出来源 `文件:行`，不静默丢弃；
- 断链处理只有两条：改链接名，或新建对应笔记；不改视图层掩盖。

## 学情快照与周报

`views/学情快照.md` 由 `kb_view.py` 生成，只报有记录支撑的数字：

- 卡片：已验证 / 待验证 / 已退役；
- 到期未复习数量与最早到期日；
- 未闭环错题数与重复次数 Top；
- 最近 7 天事件分布与退出票通过率；
- 资料三层数量。

周报在快照基础上只讲三件事：本周新增薄弱点、已闭环项、下周优先做哪 3 件。没有前后测或没有复习记录的节点，不写"已掌握"。

## 结构地图（导航视图）

`01-知识地图.md` 是表，`structure_map.py` 把它渲染成能导航的结构地图：

```bash
python scripts/structure_map.py --kb "$KB"
python scripts/structure_map.py --kb "$KB" --strict --json
```

- 产物是 `views/结构地图.md`：mermaid mindmap + 重难点清单 + 依赖关系表 + 未知区域，手改无效。
- 分组按考纲要求落三档：掌握 → 必掌握，理解/熟悉 → 高频，其余 → 了解；不按教材章节顺序。
- 依赖边只画「前置 → 后继」，不画满；前置写了但地图里没有的条目进「未知区域」，不静默丢弃。
- 自检三条：必掌握不超过四成、一级分支 3–7 个、依赖边不超过叶子 1.5 倍；`--strict` 时未过门槛退出 1。
- 前置成环是硬错误，直接退出 1 并给出环路径；回 `01-知识地图.md` 拆环。
- 同一知识点写成多行时合并前置并在 `violations` 标重复，不让后一行覆盖前一行；环检测用迭代遍历，深依赖链不会递归溢出。

## 一页速查表

`cheatsheet.py` 把卡片的公式、易混点、识别信号与未闭环错题压成一页：

```bash
python scripts/cheatsheet.py --kb "$KB"
python scripts/cheatsheet.py --kb "$KB" --format html --max-formulas 6
```

- 输出 `views/速查表.md` 与 `views/速查表.html`；HTML 内置 A4 黑白打印样式，浏览器「打印 → 另存为 PDF」即可。
- 只收四区：核心公式与条件、易混对照、识别信号、陷阱清单。公式必须和适用条件同格；`定义` 卡不进速查表。
- 易混对照来自 `陷阱` 卡与 `confusions.jsonl`；陷阱清单来自未闭环错题，按重复次数排序。
- 四区里「易混对照」与「陷阱清单」都为空时退出 1，并说明按速查表 SOP 不能交付；不要用低频内容凑数。
- 超过一页时按「用到的概率 × 忘掉的概率」从低到高删，不缩字号硬塞。

## 检索评估

改切块、换关键词或重建索引后，用固定 query 集对比，不凭"感觉能搜到"。

- 默认 query 集在 skill 的 `evals/retrieval.jsonl`，覆盖 `subjects/calculus/` 的真实中文问法；有自己的笔记后复制到学习库并只增不删；
- 每行 `{"query": "...", "expect": ["LEC-002", "misconceptions.md"]}`，`expect` 命中路径或标题即算命中；
- 跑 `python scripts/kb_index.py eval "$KB/.index/index.db" "$KB/evals/retrieval.jsonl" --chat-id '<本聊天键>' --top 5 --mode hybrid`，看 hit@5 与 MRR；
- 三种模式都可跑：`hybrid`（默认，RRF 融合）、`bm25`、`vector`（字符 bigram 余弦）；建过嵌入缓存后另有 `semantic`，hybrid 也会自动加第三路。hybrid 低于全中基线时先查切块粒度与别名，不调 BM25 权重；
- 改过切块规则或公式归一后，先删 `.index/` 再 `build`，否则未变文件会沿用旧切块（构建输出里的 skipped 即未变文件数）；
- query 集只增不删，旧题命不中说明切块退化，不是"题目过时"。

跨学科改写集 `evals/retrieval-paraphrase.jsonl` 另存 16 条口语化问法，覆盖 `subjects/calculus` 与 `subjects/history` 两个学科包（11 篇文档、63 个切块）。用真实 `BAAI/bge-small-zh-v1.5`（512 维）复测 top 3：字面 `hybrid` 12/16、MRR 0.677，`semantic` 14/16、MRR 0.812，hybrid 加语义第三路 14/16、MRR 0.781。两条未中分别是「只写答案不写过程」与「二重积分换坐标的因子」。这组数字只说明语义路可用且优于纯字面，语料是学科包文档而非整本教材，不能当教材级检索质量证明。

真实模型评测不进 CI（需下载模型），`run_checks.py` 只锁 12/16 的字面基线。本机独立 fixture 复测命令（仅学科包样例，不是聊天库；在独立开发终端或 doctor 子进程执行，不沿用宿主会话环境）：

```bash
export STUDY_COACH_EMBED_MODEL=/path/to/bge-small-zh-v1.5
python scripts/kb_index.py build subjects --db /tmp/mixed.db
python scripts/kb_index.py embed /tmp/mixed.db
python scripts/kb_index.py eval /tmp/mixed.db evals/retrieval-paraphrase.jsonl \
  --top 3 --mode semantic
python scripts/kb_index.py eval /tmp/mixed.db evals/retrieval-paraphrase.jsonl \
  --top 3 --mode hybrid
```

`STUDY_COACH_EMBED_MODEL` 可指向本地目录（推荐，离线可复现），也可写 HuggingFace 仓库名；缓存身份取这个字符串，换路径即视为换模型，旧缓存自动失效并需重建。

## 导出习题册

`export_book.py` 把卡片与未闭环错题排成「题目区 + 答案区」，默认写 `views/习题册.md`：

- `--concept 关键词` 按考点筛卡片；`--errors-only` 只出错题；`--max N` 限制条数；
- `--format html` 输出可打印页面，浏览器「打印 → 另存为 PDF」即可，不引第三方 PDF 库；
- 题目区只给题面特征与要求，答案区给方法、步骤、边界，不把答案混在题干里；
- 卡片为空或关键词无命中时输出空册并提示，不自动放宽筛选凑数。

## schema 迁移

- 新字段只增不删；旧记录缺字段一律按 `null` 处理，不批量重写历史。
- 结构性变更（改字段语义、拆记录类型）先复制 `records/` 到 `records.bak-<日期>/`，再迁移。
- 每条记录保留 `schema` 版本号；迁移脚本必须可重复执行，且跑完 `kb_health.py` 无 error。
- `.index/` 与 `views/` 不参与迁移，删掉重建。

## 维护节奏

- 每讲结束：补 0–1 张卡，追加 1 条 `exit_ticket` 事件，更新 `progress.md`。
- 每次批改：最多 2 条 `errors`，当场重做原题。
- 每次追问：`confusions` 加 1 条或累加 `ask_count`。
- 每完成一卷：重跑 `kb_view.py`，检查卡片是否重复或可合并。
- 每周：`review_schedule.py` 列到期项并做一轮（`--grade ... --record` 写回）；`kb_index.py build` 增量更新；`kb_view.py` 重出学情快照；`kb_health.py` 无 error。
- 每月：清理已闭环错题到 `closed`，不删除；检查 ID 是否有断号；复盘 `corrections.jsonl` 的 `ai_pattern` 是否重复出现。

## 初始化（从零开始）

用户确认持久绝对路径后，使用 `kb_location.py select "<已确认的绝对学习库路径>" --create` 建目录与空文件，不复制模板、不预填卡片或示例内容：

```text
学习库/
├── 00-范围与规则.md      # 由范围校准写入
├── 01-知识地图.md        # 由知识地图写入
├── notes/                 # 空目录
├── fig/                   # 空目录，存题目图与函数图
├── records/
│   ├── cards.jsonl        # 空文件
│   ├── errors.jsonl
│   ├── confusions.jsonl
│   ├── reviews.jsonl
│   ├── events.jsonl
│   ├── corrections.jsonl
│   └── sources.jsonl      # 第一份资料标定时写入第一条
├── views/                 # 空目录，等 kb_view.py 生成
├── .index/                # 空目录，等 kb_index.py 生成
└── progress.md            # 五行指针
```

先写 `00-范围与规则.md`，再写 `progress.md`，然后才开第一讲。没有旧数据就不做迁移，也不预建卡片。

## 外部工具边界

外部工具只做入口或镜像，**本地 `records/` 才是真相**。

| 工具 | 允许做什么 | 不允许做什么 |
| --- | --- | --- |
| `office-plugin`（pdf） | 把真题 PDF 提取成 `notes/TP-*.md`，保留题号、年份、页图 | 不把提取文本直接当题库，题面缺失先标“待核” |
| `office-plugin`（xlsx） | 生成成绩/失分分布到 `views/` | 不用 Excel 维护卡片或错题；表格是派生视图 |
| Obsidian | 把 `notes/` 作为 vault 或 vault 子目录，用双链跳转 | 不在 Obsidian 里手改 `views/`；改了也不算生效 |
| 飞书 lark | 推送 `views/`、`progress.md` 的只读副本，做共享与提醒 | 飞书上的修改必须回写 `records/` 才算生效 |

同步顺序固定：先写本地 `records/` → 跑脚本生成 `views/` → 再推送副本。反过来会分叉。

Obsidian 的双链约定：文件名带 ID（如 `LEC-003-无穷小比较.md`），链卡片用 `[[CARD-0007]]` 这类 ID，不链标题文字，避免改名断链。

### Obsidian 复习卡（每卡一文件）

`records/cards.jsonl` 用 `export_cards.py` 导出：

```bash
python scripts/export_cards.py --kb "$KB"
python scripts/export_cards.py --kb "$KB" --all --json
```

- 每张卡一个文件：`notes/cards/CARD-0007-<标题>.md`，文件名带稳定 ID；标题改了也不改名，否则 Obsidian 会把同一张卡当成新卡，复习进度清零。
- 卡片用多行语法：`问题\n?\n答案`，问答之间没有空行；SR 插件注释紧贴答案，托管标记与卡片之间用空行隔开。
- 新导出标记并校验托管正文与 YAML 基线；更新保留区外手写内容及区内 `<!--SR:...-->`，未手改的 YAML 随源更新。手改 YAML、托管正文或标记损坏时保留文件、报告 `conflicts` 并退出 1，不覆盖、不另建重复卡。
- legacy 文件只有与当前源的旧/新渲染一致（忽略日期和 SR 注释）才自动迁移；源已变化或有用户编辑时无法推断基线，须先人工协调。`--dry-run` 不写入。
- 不写 `views/`：视图每次重建会改变行号，而插件按路径与卡片位置记进度，放那里等于每次清零。
- 在 Obsidian 或 Anki 里复习后，结果必须回写 `records/reviews.jsonl`，否则 `review_schedule.py` 与外部调度会各算一套，掌握度不一致。
- 源记录删除后旧卡片文件保留并报 `orphans`；脚本不自动删，人工确认后再清。

### Anki 导出（TSV + GUID，无需 AnkiConnect）

不想装 Obsidian 插件时，用 `export_anki.py` 导出 Anki 可导入的 TSV：

```bash
python scripts/export_anki.py --kb "$KB"
python scripts/export_anki.py --kb "$KB" --deck "考研::数学" --all --json
```

- 输出 `views/anki-cards.tsv`，在 Anki 里 `File > Import` 选这个文件，按文件头自动识别分隔符、牌组、笔记类型与标签。
- 文件头固定六行：`#separator:tab`、`#html:true`、`#notetype column:5`、`#deck column:4`、`#tags column:3`、`#guid column:6`（Anki 2.1.54+ 语法）。
- 新库第六列使用持久 `.study-coach/anki-identity.json` 中的 UUID 与卡片 ID 派生 GUID；不同库同编号不冲突，整个库移动或改 deck 不改变身份。保留并备份该身份文件；复制它代表同一库的副本，独立新库不要复制身份。损坏文件会拒绝导出，不自动重生 UUID。
- 默认 `--guid-mode auto` 同时检测默认旧 TSV 与 `--out`：旧 `CARD-*` GUID 保留为 `legacy` 并明确警告跨库碰撞。旧 TSV 已移走时首次升级要显式 `--guid-mode legacy`。`--guid-mode scoped` 是显式迁移，会产生新笔记，不保证继承旧排期；先备份并在 Anki 人工协调旧笔记，脚本不修改真实 Anki 库。
- 正面是问题与触发信号，背面是方法/步骤/边界/证据，正文转成 HTML（`<br>` 换行、`<b>` 小标题）；标题里的尖括号会被转义，不会被 Anki 当标签解析。
- `status=retired` 的卡默认跳过；`--all` 才导出。字段内容为空时背面写「（卡片内容待补）」并在输出里列出 ID。
- 在 Anki 里评分后同样要回写 `records/reviews.jsonl`；Anki 自己的调度与 `review_schedule.py` 不共享状态。

## 会话续接与上下文

上下文不能回收，只能浓缩：

- 开场先确定本对话作用域并 `kb_location.py resolve --chat-id '<本聊天键>'`；成功后跑 `python scripts/session_digest.py --chat-id '<本聊天键>' --kb "$KB"`，默认 ≤ 2000 字，只读 `progress.md` 与 `records/*.jsonl`，不读 `notes/`。
- 按摘要里的指针取单篇笔记；不整库读入，也不把上一轮对话当状态存储。
- 每讲、每卷结束更新 `progress.md` 的五项指针；长会话被压缩后靠它恢复。
- 单次检索用 `kb_index.py search --top 5`，不要把命中文件整篇读入。
