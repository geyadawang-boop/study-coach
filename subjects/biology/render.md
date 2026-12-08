# 生物记号展示

通用出口规则见 `references/scientific-display.md`。保留 F₁/F₂、5′→3′、5′-AUG-3′、DNA/RNA、基因与蛋白大小写、上下标及序列方向。不要把撇号当引号删掉，不从裸 Aa 猜显隐性或基因型意义。

需要物种名斜体时明确写 `*Pisum sativum*`；聊天/Obsidian支持Markdown斜体，Anki与打印HTML出口会转为安全的 em 标签。反引号/围栏里的星号仍保持代码字面值，不自动猜裸文本物种名。数学或化学公式放显式公式边界；未知符号保留原写法并附文字说明。

所有默认/自动出口均 LaTeX 优先，包括普通聊天、纯文本、未知或不支持排版的客户端和学习者 Markdown；不因能力标签自动回退。`--target chat` 与 `--target math-chat` 默认均保留数学定界符，默认美元族 `$…$` / `$$`；展示定界符独占行。只有用户明确选择 Unicode 时使用 `--format unicode` 或 `--target unicode`；`--source` 精确保留原始输入。普通代码、金额与 records 不改。
