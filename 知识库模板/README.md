# 本地知识库模板

这是 `study-coach` 附带的验收样例，包含虚构讲义、卡片和事件。它不代表新用户的真实进度；正常首次建库不复制这些示例。

## 用户首次使用

先按 `references/chat-isolation.md` 确定本对话真实宿主 ID 或仅留本聊天的随机键，再询问并确认持久绝对目录，可建议家目录 `Documents/StudyCoach/<学科>`；未选不保存，仍可讲题。禁止默认写入当前工作目录、系统或 TRAE CN 的 temp/缓存。

使用安装目录中的入口：`python <Skill绝对目录>/scripts/kb_location.py status --json` 只读查看；用户明确选择后用 `select "<已确认的绝对学习库路径>" --create --json` 创建空库，已有库接入时去掉 `--create`。后续用同一 `--chat-id` 的 `resolve` 取回绝对路径，并逐命令传给工具；配置按本对话摘要分别保存，不随 CWD、标题或学科混用。新对话不读旧全局选择；仅明确确认后接入旧库或共享同库。换库需明确选择，缺失不自动重建。

只有开发验收明确指定此目录为 fixture 时，才运行 `python scripts/run_checks.py --skill-root . --kb 知识库模板`；这不改变个人库选择。数据位置与无损迁移见 `references/knowledge-base.md`。

## 目录说明

| 位置 | 作用 | 谁写 |
| --- | --- | --- |
| `00-范围与规则.md` | 考试信息、范围、已确认/待确认 | 范围校准阶段 |
| `01-知识地图.md` | 知识点、前置、状态、证据 | 知识地图阶段 |
| `02-资料清单.md` | 由 `records/sources.jsonl` 渲染 | `kb_view.py` |
| `notes/` | 讲义、真题、复盘正文 | 模型写，用户改 |
| `records/` | 卡片、错题、困惑、复习、事件、纠错、资料 | 追加为主，状态字段可更新 |
| `views/` | 人读汇总 | 脚本生成，不手改 |
| `.index/` | FTS5 检索缓存 | `kb_index.py`，可删 |
| `fig/` | 题目图、函数图 | 导入/裁图脚本 |
| `progress.md` | 当前阶段与下一入口 | 每讲结束更新 |

## 模板里有哪些占位

- `DOC-0001`：示例教材，替换成你的主教材；四标必须齐全。
- `LEC-001`：示例讲义，替换成第一讲；`CARD-0001`、`ERR-0001`、`CONF-0001` 都指向它。
- `EVT-000001`：示例事件，`progress.md` 的「最近事件」指向它。
- `reviews.jsonl`、`corrections.jsonl`：空文件，等真实复习与纠错发生后再追加。

## 三条铁律

1. `views/` 不手改，改了下次生成会被覆盖。
2. `.index/` 丢了不影响任何数据，删除后重建即可。
3. `records/` 追加为主（`errors.count`、`confusions.ask_count`、`status` 可原地更新）；事实更正用新记录加 `supersedes`，ID 永不复用。

存储字段与掌握度规则见 `references/knowledge-base.md`。
