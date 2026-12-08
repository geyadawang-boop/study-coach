# 科学记号的分目标展示

## 数学聊天入口：LaTeX 优先

用户明确要求 LaTeX，或客户端已知支持数学排版时，直接运行：

```powershell
python scripts/scientific_text.py --target math-chat --text '$\frac{1}{x}$；$$\begin{vmatrix}1&2\\3&4\end{vmatrix}=-2$$' --json
```

`--target math-chat` 单独使用即表示选择数学渲染，默认给真正的圆括号/方括号数学定界符，不是反引号。输入的行内/展示语义保持；展示定界符与相邻正文各自独占行。矩阵、行列式、微积分、嵌套分式以及 aligned/underbrace 等合法原生数学体，不因可读转换器未实现而被剥掉定界符。

| 客户端情况 | 选项 |
| --- | --- |
| 支持数学排版或用户指定 LaTeX | `--target math-chat`，默认 `--math-support latex` |
| 数学客户端约定美元定界符 | 额外 `--delimiters dollar` |
| 已知纯文本 | 旧 `--target chat`，或 `--target math-chat --math-support plain` |
| 能力未知且用户没有指定 LaTeX | 可直接用旧 chat；显式 unknown 会给可读文本与能力说明，不阻塞追问 |
| 明确索要原始源码 | `--source` 原样返回输入；不做适配，也不解除代码包装 |
| 客户端已确认具备 mhchem | `--mhchem` 保留化学命令；否则默认无需该扩展 |

无 mhchem 时，简单明确的化学式在数学体内换成标准文本命令，显示 H₂O、SO₄²⁻、NH₄⁺ 等；并不把宏放入反引号或删掉数学定界符。复杂或含糊化学式保留原式并说明需核对，不能声称已经原生渲染。

## 兼容出口

- `chat`：保持已有纯文本行为，使用 Unicode、保真的分数分组及可见矩阵布局。
- `obsidian`：保留笔记数学边界、旧 raw/managed 迁移与 SR 状态/手写冲突保护。
- `anki`：单份原生 MathJax 或 MathML，不附重复源码备份。
- `html`：离线原生 MathML；不引入 CDN、网络或新增产品运行时依赖。

普通程序、围栏、缩进代码、金额、转义美元、裸 Unicode 与非公式文字不做全局替换。只有完整行内代码恰为显式教学公式时才解除旧的错误包装；明确 source 请求则连包装也不改。原始 records 不重写。

## 保真范围与验证

数学聊天可保留超出本地 AST 支持范围的有效原生 LaTeX。纯文本与 MathML 适配器有界支持至 6×6 矩阵、cases、左右极限、导数/偏导、积分、级数等；未知或畸形结构保留完整源码及 warnings，不猜测、计算或删行。

复合基底只在原位置补可见括号，例如 `{a+b}^2` → `{(a+b)}^2`，不整树反写，不改变同公式的撇号、limits 或 operatorname。作者已有完整括号不重复。纯文本中 1/(xy) 与 ∂²f/(∂x ∂y) 保留分母范围；表达式内部与嵌套分式保留整体括号。求值竖线的上下界属于整个表达式。

明确的化学环境中保留相态离子 Na⁺(aq)/Cl⁻(aq)、NH₄⁺、显式方括号离子电荷与整数水合物分隔号。`CuSO4.5H2O` 在严格水合物上下文显示 CuSO₄·5H₂O；真正的 0.5H2O/1.5CuSO4 系数不改。无 caret 的单元素/方括号尾随数字与正负号容易被课堂电荷惯例和 mhchem 协议分别理解，应明确写 `^2+`；本地可读路径对此提示而不擅自决定。

生物保留 F₁/F₂、5′→3′、基因/蛋白大小写与序列方向；物种名斜体用明确的 Markdown 标记，不猜裸文本含义。学科细节见 calculus/chemistry/biology 的 render.md。

验收区分纯文本 Markdown、原生 MathJax 和离线浏览器成品；不能把成功显示当作学科正确性证明。常数验算与 expected 符号推断由 step_check.py 处理。
