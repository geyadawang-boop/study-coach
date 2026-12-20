# 每个对话独立学习库

开场先确定本对话作用域，再运行本对话 `status` / `resolve`；已选且可用后才读取摘要、笔记、索引与复习记录。新对话不得沿用上个对话的绝对路径、全局选择或摘要。相同工作目录、学科、标题都不是同一对话的证明。

## 标识从哪里来

顺序为显式 `--chat-id`、`STUDY_COACH_CHAT_ID`、真实宿主 `CODEX_THREAD_ID`。只使用实际存在的宿主标识；不假定 TRAE CN 提供任何特定会话 ID。宿主标识缺失时，Agent 调用 `new-chat --json` 生成带 `chat_` 前缀的随机键，仅保留在**本聊天上下文**，以后每条命令重复传入同一个键。不要把键放在全局 shell profile、共享环境配置、CWD 文件或学习库中；也不要每次调用重新生成。键丢失时停止自动读取，重新建立本聊天作用域并询问持久库位置，不猜测旧键或扫描其他对话内容。

`new-chat` 不写磁盘；`status` / `resolve` 也不创建配置、库或临时探测文件。尚无标识为 `chat_required`，已有标识但未选库为 `selection_required`；两者仍可讲题，不读写个人学习记录。

## TRAE CN 无宿主 ID：逐命令传键

`$SkillRoot` 为已安装 Skill 的绝对目录。先调用：

```powershell
$SkillRoot = Join-Path $HOME '.trae-cn/skills/study-coach'
python "$SkillRoot/scripts/kb_location.py" new-chat --json
```

把返回键保留在本聊天上下文。下列 `<本聊天键>` 在每次独立工具调用时，都替换成同一个已返回的键；不是标题或学科名，不依赖上一次 shell 变量仍然存在：

```powershell
python "$SkillRoot/scripts/kb_location.py" status --chat-id '<本聊天键>' --json
# 展示本聊天建议位置并询问用户。仅在用户确认持久目录后：
python "$SkillRoot/scripts/kb_location.py" select '<已确认的绝对学习库路径>' --create --chat-id '<本聊天键>' --json
# 既有库接入去掉 --create；选择失败就停止，不用 CWD 顶替
$KB = python "$SkillRoot/scripts/kb_location.py" resolve --chat-id '<本聊天键>'
if ($LASTEXITCODE -ne 0) { throw '先确认或恢复本对话学习库' }
python "$SkillRoot/scripts/session_digest.py" --chat-id '<本聊天键>' --kb "$KB" --json
python "$SkillRoot/scripts/review_schedule.py" --chat-id '<本聊天键>' --kb "$KB" --json
python "$SkillRoot/scripts/kb_view.py" --chat-id '<本聊天键>' --kb "$KB"
python "$SkillRoot/scripts/export_cards.py" --chat-id '<本聊天键>' --kb "$KB"
python "$SkillRoot/scripts/kb_index.py" build "$KB" --chat-id '<本聊天键>'
python "$SkillRoot/scripts/kb_index.py" search "$KB/.index/index.db" '有理化' --chat-id '<本聊天键>'
```

每个新的终端工具调用都需重新提供 `$SkillRoot` 的值或使用脚本绝对路径；`$KB` 也必须由同一键的 `resolve` 重新取回，不能复用别的对话变量。Bash 同样逐命令加 `--chat-id '<本聊天键>'`；取路径时用 `KB="$(python "$SkillRoot/scripts/kb_location.py" resolve --chat-id '<本聊天键>')" || exit 1`。有真实宿主 ID 时，可省略标识参数，由进程环境自动隔离；不要人为把宿主 ID 固定成同一个常量。

## 选择、共享与升级

配置按完整会话 ID 摘要分别保存到家目录 `.config/study-coach/chats/chat-<摘要>.json`，不保存原始 ID。默认建议目录也带各自摘要，不会因标题或学科相同合并；建议不自动创建，用户仍须确认持久绝对位置。切换一个对话的库不改变其他对话，历史已绑定路径仍受防串库检查。

选到另一对话已绑定目录时拒绝静默接入；用户明确要共享**完全同一个库**后，才运行 `select '<同库绝对路径>' --chat-id '<本聊天键>' --share`。共享意味着双方会读写同一份笔记和评分，不能承诺数据仍隔离。父子目录重叠始终拒绝，不能以 `--share` 绕过。并发首次选同一目录时，OS 文件锁只允许一个普通选择成功；进程异常退出后锁由系统释放。

v5.7.8 的全局 `location.json` 保留，不自动读取或迁入新对话。用户明确确认接入旧库后，才运行 `adopt-legacy --chat-id '<本聊天键>' --confirm`；旧目录身份变化或不可用时拒绝自动接入。也可用户明确给出旧库绝对路径，运行普通 `select` 接入。`--create` 指向已有非空库会拒绝并提示这是接入，不伪装成新建。其他对话已绑定时还需明确 `--share`；旧全局文件不改、不删。

## 所有常规工具都传作用域

摘要、复习、卡片、视图、习题册、Anki、周报、结构图、速查表、库体检、统计、索引与双教材对照都支持 `--chat-id`，也识别上述环境。存在作用域时，显式 `--kb` 必须等于本聊天已选库；`--out` / `--outdir` / 数据库、输入记录和实际文件链接不得指向库外，冲突在读内容或写入前拒绝。索引会话模式默认库内 `.index/index.db`，检索不得读取另一个对话数据库；评估查询文件也放本库内。

无作用域的独立显式工具/测试 fixture 保持原语义，不改任何会话选择；这不是聊天任务的绕过方式。doctor/验收子进程隔离外层聊天环境，只使用合成库。工具的路径检查用于防止误串库，不是不同操作系统用户之间的权限沙箱。

原有持久位置规则仍生效：TEMP/TMP、TRAE 缓存与指向临时区的链接拒绝；缺库不重建、不回退 CWD。旧临时库未经用户选择不搬动、覆盖或清空；先备份复制验证再明确接入，见 [知识库维护](knowledge-base.md)。
