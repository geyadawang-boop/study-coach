# 科学记号的分目标展示

公式显示取决于出口，不把同一段 TeX 直接塞进所有界面。`scripts/scientific_text.py` 提供离线适配，卡片、速查表和习题册正常导出入口已调用；它只处理明确的公式边界，不改 records 源文本，不推断裸字符串属于哪个学科。

| 出口 | 展示规则 | 不支持时 |
| --- | --- | --- |
| CommonMark 聊天 | 简单公式转 Unicode/括号明确的可读写法，放入行内代码避免 Markdown 吃掉下划线或反斜杠 | 复杂或未知宏保留完整源码，JSON warnings 提醒；先给可理解的文字，再给源码，不声称全部 TeX 可转换 |
| Obsidian Markdown | 已知原生 MathJax 语法统一美元边界；化学扩展不假定已安装 | 明确的简单 mhchem 转 H₂O、SO₄²⁻、Ca²⁺、⇌ 等；未知语法保留源码 |
| Anki HTML | 支持的公式用 Anki 的 MathJax 圆括号/方括号边界，旁边保留可读备份 | 不依赖外部 CDN、字体或化学插件；纯离线可读备份始终可见 |
| 静态打印 HTML | 不加载数学引擎，直接显示 Unicode 和括号明确的可读式 | 保留完整不支持的源码，不生成空白或隐藏符号 |

CLI 示例（PowerShell 用单引号保护美元符号）：

```powershell
python scripts/scientific_text.py --target chat --text '$\frac{a+b}{c}$ 与 $\ce{SO4^2-}$' --json
python scripts/scientific_text.py --target anki --input source.md --json
python scripts/scientific_text.py --target html --input source.md
```

适配范围：显式的行内/块级美元边界及 TeX 圆/方括号边界。围栏、行内代码和缩进代码保持字面值；普通金额、转义美元、原有 Unicode、非公式文字不做全局替换。孤立或有歧义的边界保留原文。聊天中未使用此工具时也要按本契约给可读式，不期待 CommonMark 自动渲染 TeX。

## 保真要求

- `1/\frac{a}{b}` 写成 `1/((a)/(b))`，不能误成 `1/a/b`；整个分数升平方时先括起整个分数。
- `\|v\|` 是范数，显示 ‖v‖；不能改成绝对值。表格用转义竖线保护列结构，不把竖线换成斜线。
- 数学下标/上标有成套 Unicode 时才转换；没有字形时保留分组，如 `x_(α)`。不能为了美观删掉范围、条件、向量样式或分组。
- 化学只在明确的 `\ce{...}` 里识别简单下标、显式上标电荷/同位素和反应箭头；电荷建议写 `^2-` 或 `^{2-}`。缩写有歧义、嵌套宏或复杂排版保留原式并提示，不猜测配平、元素、反应条件。
- 生物保留 F₁/F₂、5′→3′、基因/蛋白大小写与序列方向。需要物种名斜体时明确写 `*Pisum sativum*`；HTML 出口识别这一明确形式，不自动猜裸物种名。
- Obsidian SR 默认以空行结束答案：导出把正文段落间空行换成连续换行标记，公式内部不插 HTML；旧卡基线仍用真正旧版 raw 渲染匹配，保留插件状态和手写冲突保护。

学科细节见 `subjects/calculus/render.md`、`subjects/chemistry/render.md`、`subjects/biology/render.md`。这只是显示层；内容对错仍按学科验证与原题复核，不能把渲染成功当学科结论正确。
