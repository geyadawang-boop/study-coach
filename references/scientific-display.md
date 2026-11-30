# 科学记号的分目标展示

公式显示取决于出口，不把同一段 TeX 直接塞进所有界面。`scripts/scientific_text.py` 提供离线适配，卡片、速查表和习题册正常导出入口已调用；它只处理明确的公式边界，不改 records 源文本，不推断裸字符串属于哪个学科。

| 出口 | 展示规则 | 不支持时 |
| --- | --- | --- |
| CommonMark 聊天 | 教学公式直接输出可见 Unicode 与保真的可读写法，不用反引号包整式；行列式/矩阵以纯符号对齐多行展示 | 复杂或未知宏保留完整源码，JSON warnings 提醒；先给可理解的文字，再给源码，不声称全部 TeX 可转换 |
| Obsidian Markdown | 已知原生 MathJax 语法统一美元边界；化学扩展不假定已安装 | 明确的简单 mhchem 转 H₂O、SO₄²⁻、Ca²⁺、⇌ 等；未知语法保留源码 |
| Anki HTML | 支持的公式用 Anki 原生 MathJax 排版，只显示一份；简单化学式用原生 MathML | 不附重复备份，不把 TeX 源码当渲染；未知式明确保留警告与源码 |
| 静态打印 HTML | 使用离线原生 MathML 排版分数、上下界、行列式/矩阵与 cases，不加载 CDN 或脚本 | 保留完整不支持的源码，不生成空白或隐藏符号 |

CLI 示例（PowerShell 用单引号保护美元符号）：

```powershell
python scripts/scientific_text.py --target chat --text '$\frac{a+b}{c}$ 与 $\ce{SO4^2-}$' --json
python scripts/scientific_text.py --target anki --input source.md --json
python scripts/scientific_text.py --target html --input source.md
# 明确索要源码时原样返回，包含用户的代码包装
python scripts/scientific_text.py --source --input source.md
```

适配范围：显式的行内/块级美元边界及 TeX 圆/方括号边界。普通程序、围栏和缩进代码保持字面值；只有整个行内代码内容恰是可识别的显式公式时才解除旧的错误教学包装；普通金额、转义美元、原有 Unicode、非公式文字不做全局替换。孤立或有歧义的边界保留原文。聊天中未使用此工具时也要按本契约给可读式，不期待 CommonMark 自动渲染 TeX。

## 保真要求

- `1/\frac{a}{b}` 写成 `1/((a)/(b))`，不能误成 `1/a/b`；整个分数升平方时先括起整个分数。
- `\|v\|` 是范数，显示 ‖v‖；不能改成绝对值。表格用转义竖线保护列结构，不把竖线换成斜线。
- 数学下标/上标有成套 Unicode 时才转换；没有字形时保留分组，如 `x_(α)`。不能为了美观删掉范围、条件、向量样式或分组。
- 化学只在明确的 `\ce{...}` 里识别简单下标、显式上标电荷/同位素和反应箭头；电荷建议写 `^2-` 或 `^{2-}`。缩写有歧义、嵌套宏或复杂排版保留原式并提示，不猜测配平、元素、反应条件。
- 生物保留 F₁/F₂、5′→3′、基因/蛋白大小写与序列方向。需要物种名斜体时明确写 `*Pisum sativum*`；HTML 出口识别这一明确形式，不自动猜裸物种名。
- Obsidian SR 默认以空行结束答案：导出把正文段落间空行换成连续换行标记，公式内部不插 HTML；旧卡基线仍用真正旧版 raw 渲染匹配，保留插件状态和手写冲突保护。

学科细节见 `subjects/calculus/render.md`、`subjects/chemistry/render.md`、`subjects/biology/render.md`。这只是显示层；内容对错仍按学科验证与原题复核，不能把渲染成功当学科结论正确。


## 正常教学显示（v5.7.4）

硫酸根直接写 SO₄²⁻，不能把原始命令或带公式边界的字符串放进反引号后称为“已经渲染”。聊天采用 ∫₀¹ x² dx = 1/3、lim(x→0⁻)、dy/dx、∂²f/∂x² 等可见写法；如果当前聊天环境本身有数学渲染器，也可使用已验证的原生数学排版。

二、三阶行列式保留行列顺序和两侧竖线，与矩阵的无括号/圆括号/方括号相区分；聊天需要精确对齐时只把已经可见的符号阵列放入等宽 text 块，不把原始 TeX 当教学内容。行列式不自动展开或计算，结果必须来自题目或另行验算。

支持代表性输入：vmatrix、单竖线围住 matrix、det A、pmatrix/bmatrix、cases（两列含中文或 if 条件）、左/右极限、普通/偏导及阶数、定/重积分的上下界与微分、求和/级数。MathML 与可读文字来自同一结构树；limits/nolimits 不改变脚标归属，underline 保持下划线。Windows 数学字体不能可靠拉伸竖线时，行列式使用随整个表格伸展的两侧边框。

原生 MathML 需要现代浏览器支持；浏览器抽检已覆盖实际正常出口的最终成品。适配器有界支持矩阵至 6×6，并验证矩阵列数与行列式为方阵；未知、畸形或超限输入保留原式和 warnings，不猜测或删行。旧版已导出 managed 卡片继续验证旧基线后更新显示，保留 SR 状态及手写冲突保护；普通源码场景用 --source。
