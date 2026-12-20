# 生物记号展示

通用出口规则见 `references/scientific-display.md`。保留 $F_1/F_2$、$5^{\prime}\rightarrow3^{\prime}$、$5^{\prime}\text{-AUG-}3^{\prime}$、DNA/RNA、基因与蛋白大小写、上下标及序列方向。不要把撇号当引号删掉，不从裸 Aa 猜显隐性或基因型意义。

需要物种名斜体时明确写 `*Pisum sativum*`；聊天/Obsidian支持Markdown斜体，Anki与打印HTML出口会转为安全的 em 标签。反引号/围栏里的星号仍保持代码字面值，不自动猜裸文本物种名。数学或化学公式放显式公式边界；未知符号保留原写法并附文字说明。

所有教学输出强制 LaTeX，包括聊天中的单独数学符号、化学符号、离子、公式和学习者 Markdown。必须使用数学定界符：行内 `$…$`，展示式 `$$` 独占行；例如 $\pi$、$\leq$、$\mathrm{Na}^{+}$。`--target chat` 与 `--target math-chat` 一律执行此契约，纯文本、未知或不支持排版的客户端也不得降为 Unicode。教学 API 和 CLI 禁用旧 Unicode 选项。`--source` 仅供明确的原始资料查看，原样保留教材、用户引文、普通代码、金额和 records，不能充当教学输出。发送前自检：公式和单独符号都有边界、化学正体与电荷上下标正确、没有 Unicode 教学替代或反引号包装。
