# 限量主动回忆：先答，再反馈

当用户说「来一轮主动回忆」「今天别出新卡」「想刷一轮卡片」「只有几分钟复习」时，进入本流程。先按会话隔离流程确定本聊天已选库和同一个 `--chat-id`；未选库仍可按用户材料讲解，不读取其他对话或生成持久复习状态。

## 本轮只读题单

```powershell
$KB = python "$SkillRoot/scripts/kb_location.py" resolve --chat-id '<本聊天键>'
if ($LASTEXITCODE -ne 0) { throw '先选择或恢复本对话学习库' }
python "$SkillRoot/scripts/review_schedule.py" --chat-id '<本聊天键>' --kb "$KB" --queue --limit 10 --new-limit 2 --json
# 时间紧、用户不想学新卡：
python "$SkillRoot/scripts/review_schedule.py" --chat-id '<本聊天键>' --kb "$KB" --queue --limit 5 --new-limit 0 --json
```

`--limit` 是**本轮总题数**，默认 10；`--new-limit` 是其中的新卡上限，默认 2，0 禁新卡。这不是跨调用累计的每日配额。始终先最早到期卡（同刻按卡 ID 数字顺序），还有余量才纳入有限新卡；不提前抽稍后到期卡。报告本轮选中数、剩余到期/新卡、稍后到期及历史待核数量，不把截断题单说成「已经清空」。

新卡仅指尚无复习历史，不证明用户没学过或已经学过。确认材料在已学范围后才做回忆；陌生内容先学习，或按用户明确选择做入场诊断。只有无有效历史但又有坏记录/未来记录的卡，暂列历史待核，不猜成新卡。退役、被 `supersedes` 替代的旧卡、孤儿记录不出题。旧卡被更正后，不能再用旧答案复习；有待核内容时先核对来源。

题单只返回当前卡 ID、类别、正面提示和到期元数据，不返回 method/steps/boundary 或其他答案字段，不读取笔记正文；正面共用现有卡片模板并强制 LaTeX。题目作者仍须保证正面本身不含答案。命令不评分、不重新排期、不写文件；`--queue` 搭配 `--grade` 或 `--record` 会拒绝。重复调用在同一时刻和同一数据上保持确定性，不暗中推进进度。

## 聊天中每次只问一题

1. 将本轮题单留在本聊天上下文；只向用户展示当前一道正面，等待作答，不把整轮题目或答案一次贴出。
2. 核对本库当前卡和材料来源，先指出答对部分及具体缺口。需要时给渐进提示和再试机会，不立即补全答案。用户要跳过重试或直接看解答时尊重其选择。
3. 仍有困难再解释/给答案，并明确「独立答对 / 提示后答对 / 看解答后理解」不同；不能把刚复述答案当独立掌握。公式、单独数学和化学符号都用带边界 LaTeX。
4. 问用户确认本卡评分，再单独调用原有 `--grade CARD:1-4 --record`；不由题单自动评分，不把跳过记错、记对或写入复习记录。用户尚未明确评分时只在聊天上下文记录当前进展。
5. 多步卡按最弱一步评分，提示依赖与来源不确定性如实说明。跳过卡移到本轮已跳过列表，不重生成题单后立刻重问；未评分卡以后仍可能到期，脚本不会假装完成。结束报告已尝试、跳过和剩余数量。

```powershell
# 仅在作答、反馈且用户明确确认评分后：
python "$SkillRoot/scripts/review_schedule.py" --chat-id '<本聊天键>' --kb "$KB" --grade CARD-0007:3 --record --json
```

这个命令生成有限题单；逐题等待、提示与确认由 Skill 对话执行。现有 FSRS / 四档阶梯评分接口继续负责下一次排期，不新增第二套记忆算法或复制 Anki 的应用层。

## 时间口径与摘要

共享 `review_queue.py` 使用时间最新的有效历史，不按 JSONL 文件顺序；坏评分/坏时间不会覆盖有效记录，旧评分接口保留诊断。完整 `due_at` 优先，按真实时刻和时区比较，不提前；只有旧 `due` 日期时按对应本地日开始可复习。没有可靠到期信息的已复习卡暂列待核，不猜到期。

`session_digest.py` 默认以当前时刻计到期，支持 ISO `--at`；`--at YYYY-MM-DD` 保留整日本地历史视图。活动统计按有效复习的本地日期且不超过所查时刻；退休卡曾做过的真实复习仍计历史工作量，但不计当前待复习。零张也明确显示到期数。`kb_view` 快照共用即时资格；`kb_health --today` 保留日审计，只提示前一天及更早的积压，不等同于实时题数。

## 本轮对标与取舍

访问/静态读取：2026-12-20。只比较与当前任务相关的工作流，未安装或实跑下列产品，不以文档功能声称学习效果优于它们。

| 来源、版本与定位 | 借鉴 | 本轮实现与边界 |
| --- | --- | --- |
| [Anki Deck Options：Daily Limits / Display Order](https://docs.ankiweb.net/deck-options.html)，在线手册 | 新卡负担与复习负担分别控制，到期顺序清楚 | 本轮总量加新卡子上限、先到期；报告未选完数量。没有宣称实现每日跨调用额度、完整 Anki 排程或应用 UI |
| [Obsidian Spaced Repetition：Reviewing](https://stephenmwangi.com/obsidian-spaced-repetition/flashcards/reviewing/) 与 [Note Review Queue](https://stephenmwangi.com/obsidian-spaced-repetition/notes/)，在线文档（站点自述部分文档可能滞后） | 分清到期、新卡与跳过，先看正面 | 只读 front-only 题单，跳过不写评分；保留现有 Obsidian 导出，不新增插件依赖 |
| [DeepTutor README：Book quiz blocks](https://github.com/HKUDS/DeepTutor/blob/37d9d984683e014a17c01751baf391dbe2933eec/README.md)，静态 clone `37d9d984` | 学习材料中的交互自测、尝试记录与私有进度 | 本库卡片驱动逐题对话，继续复用会话隔离；不引入其平台、多服务和生成引擎 |
| [StudySuperpowers active-recall Skill](https://github.com/keem-sys/StudySuperpowers/blob/e284784f9c1c2b01d81eaf5fe3ca6ed19bd8ac2e/skills/active-recall/SKILL.md)，静态 clone `e284784f` | 已学范围、逐题等待、具体缺口、提示重试、独立与受助表现分开 | 对话规则接入本地有限队列；跳过不评分，单次正确不直接提升长期掌握度 |

来源只作工作流设计参考，未复制上游实现或整段 Skill。验证区分静态规则、合成库 CLI、可选 FSRS 回归与打包测试；不操作真实用户库、配置或安装状态。
