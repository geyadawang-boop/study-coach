> 历史版本记录；旧格式和选项不代表当前教学契约。当前全部教学内容强制使用带边界 LaTeX，见 [现行契约](output-contract.md)。

# v5.7.6 — 默认始终 LaTeX 优先

普通聊天、纯文本、未知或不支持排版的客户端及学习者 Markdown 默认均保留 LaTeX，不再按客户端能力自动转为 Unicode。`chat` 与 `math-chat` 默认美元定界符；展示式独占行。Unicode 仅通过明确的 `--format unicode` / `--target unicode` 选择，`--source` 原样保留。

无 mhchem 的简单化学生成标准 TeX；含糊化学保留原式、定界符与诊断。速查表 Markdown 保留数学，表格展示块转为单行 displaystyle。Anki、Obsidian、离线 HTML 继续采用各自协议，旧笔记迁移、SR 状态、代码和金额保护保留。

验证：科学展示回归、工程检查、真实 Markdown/MathJax 成品检查及 CI；未操作真实学习库。
