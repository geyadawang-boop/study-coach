# 科学记号的分目标展示

## 所有教学输出 强制 LaTeX

所有教学输出强制 LaTeX，包括聊天中的单独数学符号、化学符号、离子、公式和学习者 Markdown。必须使用数学定界符：行内 `$…$`，展示式 `$$` 独占行；例如 $\pi$、$\leq$、$\mathrm{Na}^{+}$。`--target chat` 与 `--target math-chat` 一律执行此契约，纯文本、未知或不支持排版的客户端也不得降为 Unicode。教学 API 和 CLI 禁用旧 Unicode 选项。`--source` 仅供明确的原始资料查看，原样保留教材、用户引文、普通代码、金额和 records，不能充当教学输出。发送前自检：公式和单独符号都有边界、化学正体与电荷上下标正确、没有 Unicode 教学替代或反引号包装。

```powershell
python scripts/scientific_text.py --text '$\frac{1}{x}$；$$\begin{vmatrix}1&2\\3&4\end{vmatrix}=-2$$' --json
```

普通入口无需指定 target；`chat` / `math-chat` 同样强制 LaTeX。能力标签 `--math-support latex|plain|unknown|unsupported` 仅作元信息，不触发自动转换。默认美元定界符在源串中保留数学边界；这不等于声称 CommonMark 自带数学渲染。没有数学插件的 CommonMark 可能解析公式中的反斜杠、下划线与双反斜杠，因此其最终可见文本未必能原样复制；请从原始输出复制 LaTeX，不能把源串保真当成所有 Markdown 客户端的可见文本保真。明确协议要求括号族时可用 `--delimiters bracket`。

矩阵、行列式、微积分、嵌套分式和 aligned/underbrace 等原生数学体不因本地 Unicode 转换器未实现而被剥掉定界符。Markdown 表格中的展示式转为单行 `$\displaystyle …$`，保留矩阵行分隔与范数命令。

无 mhchem 时，明确化学式生成标准 TeX，例如 `$\mathrm{H}_{2}\mathrm{O}$`、`$\mathrm{SO}_{4}^{2-}$`，不将 Unicode 上下标包进 text 命令。复杂或含糊化学保留完整原式、数学定界符与 warnings；`--mhchem` 仅用于已知具备扩展的客户端。

## 显式格式与协议出口

- 独立维护工具 `scripts/convert_scientific_unicode.py` 仅做源码转换，不属于聊天、教学或导出路由。教学 CLI 的旧 Unicode 选项已禁用。
- `obsidian`：美元族 LaTeX、旧 raw/managed 迁移与 SR 状态/手写冲突保护。
- `anki`：单份原生 MathJax 协议定界符，不附重复源码备份。
- `html`：离线原生 MathML；不引入 CDN、网络或新增产品运行时依赖。不支持的式保留带边界源码和诊断。
- `--source`：精确返回原输入，包括代码包装。

普通程序、围栏、缩进代码、金额、转义美元与原始资料不做全局替换；生成教学内容的明确科学字符转为带边界 LaTeX，不猜普通英文含义。只有完整行内代码恰为显式教学公式时才解除旧的错误包装；明确 source 请求则连包装也不改。原始 records 不重写。

## 保真范围与验证

数学聊天可保留超出本地 AST 支持范围的有效原生 LaTeX。纯文本与 MathML 适配器有界支持至 6×6 矩阵、cases、左右极限、导数/偏导、积分、级数等；未知或畸形结构保留完整源码及 warnings，不猜测、计算或删行。

复合基底只在原位置补可见括号，例如 `{a+b}^2` → `{(a+b)}^2`，不整树反写，不改变同公式的撇号、limits 或 operatorname。作者已有完整括号不重复。教学写 $\frac{1}{xy}$ 与 $\frac{\partial^2 f}{\partial x\partial y}$，保留分母范围；表达式内部与嵌套分式保留整体括号。求值竖线的上下界属于整个表达式。

明确的化学环境中保留相态离子 $\mathrm{Na}^{+}(aq)/\mathrm{Cl}^{-}(aq)$、$\mathrm{NH}_{4}^{+}$、显式方括号离子电荷与整数水合物分隔号。`CuSO4.5H2O` 在严格水合物上下文显示 $\mathrm{CuSO}_{4}\cdot5\mathrm{H}_{2}\mathrm{O}$；真正的 0.5H2O/1.5CuSO4 系数不改。无 caret 的单元素/方括号尾随数字与正负号容易被课堂电荷惯例和 mhchem 协议分别理解，应明确写 `^2+`；本地可读路径对此提示而不擅自决定。

生物保留 $F_1/F_2$、$5^{\prime}\rightarrow3^{\prime}$、基因/蛋白大小写与序列方向；物种名斜体用明确的 Markdown 标记，不猜裸文本含义。学科细节见 calculus/chemistry/biology 的 render.md。

验收区分纯文本 Markdown、原生 MathJax 和离线浏览器成品；不能把成功显示当作学科正确性证明。常数验算与 expected 符号推断由 step_check.py 处理。


v5.7.7 补充：矩阵换行后的绝对值不再误认成范数；表格中的绝对值使用 `\vert`，真实范数使用 `\Vert`，展示式转单行时移除 TeX 行注释。Anki 用 HTML 字符引用保留公式内换行，避免注释吞掉后续行，同时维持每张 TSV 六列。SR 问面和答案都保持连续，H1 标题适配为单行，YAML 标题保留源值。

化学独立后缀 `v` / `^` 分别显示沉淀和气体箭头；电荷符号仍保留。每个物质分别识别水合物，其他反应物之前的大写字母不会改变小数系数。带 `[条件]` 的反应箭头超出本地支持范围，保留整式并给出诊断；已知具备 mhchem 的客户端可明确选择该扩展。

自动转写仅识别明确的科学字符，不能可靠判定所有裸 ASCII 式和原始引文。撰写者必须直接写完整的带边界 LaTeX，不能依赖自动补边界。`explain_lint.py` 会检查可识别的遗漏。链接、路径、代码与金额保留；维护转换工具不属于教学出口。

明确常见 ASCII 化学式采用有界白名单 H2O、CO2、Na+、SO4^2-；其他裸式如 Ca2+ 不猜电荷。带 Unicode 上下标的物质保留系数与整条反应边界；普通英文、程序和链接不因白名单被盲目替换。
