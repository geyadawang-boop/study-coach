"""Scientific display regressions through the normal export CLIs."""
import html
import json
import os
from pathlib import Path
import re
import subprocess
import sys
import tempfile
import unittest

from scientific_text import adapt, html_text, readable_math, sr_answer

ROOT = Path(__file__).resolve().parent
ENV = dict(os.environ, PYTHONUTF8='1')

class ScientificDisplayTests(unittest.TestCase):
    def test_math_scope_and_scripts(self):
        for source, expected in [
            (r'1/\frac{a}{b}', '1/((a)/(b))'),
            (r'\frac{a}{b}^2', '((a)/(b))²'),
            (r'\frac{a+b}{c+d}', '((a+b)/(c+d))'),
            (r'\sqrt{x+1}', '√(x+1)'),
            (r'\|v\|', '‖v‖'), (r'\alpha\leq\beta', 'α≤β'),
            ('x^ 2', 'x²'), (r'x_\alpha', 'x_(α)'),
            (r'\left. x\right|_{0}^{1}', ' x|₀¹'),
            (r'\text{DNA_A}', 'DNA_A')]:
            with self.subTest(source=source):
                self.assertEqual(readable_math(source), (expected, None))

    def test_explicit_chemistry_and_biology(self):
        for source, expected in [
            (r'\ce{H2O}', 'H₂O'), (r'\ce{SO4^2-}', 'SO₄²⁻'),
            (r'\ce{Ca^2+}', 'Ca²⁺'),
            (r'\ce{2 H2 + O2 <=> 2 H2O}', '2 H₂ + O₂ ⇌ 2 H₂O'),
            (r'\ce{^{14}_6C}', '¹⁴₆C')]:
            self.assertEqual(readable_math(source), (expected, None))
        source = 'H2O SO₄²⁻ F₁/F₂ 5′→3′ DNA_A Aa ATP $5 and $10'
        self.assertEqual(adapt(source)[0], source)
        self.assertIn('<em>Pisum sativum</em>', html_text('*Pisum sativum*'))

    def test_code_money_and_nonformula(self):
        source = r'cost $5 and $10; escaped \$x\$; `\(x^2\)`; ``$x$``' + '\n```tex\n$\\alpha$\n```\n    $x$\n'
        expected=source.replace(r'`\(x^2\)`','x²').replace('``$x$``','x')
        self.assertEqual(adapt(source)[0], expected)
        self.assertIn('<code>', html_text(r'`print(\"\(x^2\)\")`', mathjax=True))

    def test_targets_and_unknown_source(self):
        source = r'F $\frac{x}{2}$, \(\alpha\), $\ce{SO4^2-}$'
        chat, warnings = adapt(source, 'chat')
        self.assertFalse(warnings)
        self.assertNotIn(r'\frac', chat)
        self.assertIn('SO₄²⁻', chat)
        obsidian = adapt(source, 'obsidian')[0]
        self.assertIn(r'$\alpha$', obsidian)
        anki = html_text(source, mathjax=True)
        self.assertIn(r'\(\frac{x}{2}\)', anki)
        self.assertNotIn('可读：', anki)
        self.assertNotIn('science-fallback', anki)
        self.assertNotIn(r'$\frac', anki)
        unknown = r'$\unknown{a+b}$'
        result, warnings = adapt(unknown)
        self.assertIn(r'\unknown{a+b}', result)
        self.assertTrue(warnings)
        matrix = r'$\begin{pmatrix}a&b\\c&d\end{pmatrix}$'
        self.assertIn(r'\(\begin{pmatrix}', html_text(matrix, mathjax=True))
        self.assertIn('<mtable>', html_text(matrix))
        self.assertNotIn(r'\begin{pmatrix}', html_text(matrix))

    def test_sr_answer_is_contiguous(self):
        result = sr_answer('first\n\nsecond\n\n$$\n\\frac{x}{2}\n\n+1\n$$\n\nlast')
        self.assertNotIn('\n\n', result)
        math = re.search(r'\$\$(.*?)\$\$', result, re.S).group(1)
        self.assertNotIn('<br>', math)
        self.assertIn('second', result)
        self.assertIn('last', result)

    def test_real_export_clis(self):
        with tempfile.TemporaryDirectory() as tmp:
            kb = Path(tmp)
            (kb / 'records').mkdir()
            card = {'id':'CARD-0001', 'title':r'$\alpha$ 与 |x|', 'type':'定理',
                    'method':r'$\frac{x}{2}$ 与 $\ce{SO4^2-}$'+'\n\nsecond paragraph',
                    'boundary':'0 < x < 1', 'signal':'|x|', 'status':'verified',
                    'steps':['step one'], 'evidence':[]}
            (kb/'records/cards.jsonl').write_text(json.dumps(card), encoding='utf-8')
            error={'id':'ERR-0001','chapter':'f(x)','desc':'|x| 与 P(A|B)', 'fix':r'$\sqrt{x}$', 'status':'open'}
            (kb/'records/errors.jsonl').write_text(json.dumps(error), encoding='utf-8')
            for script in ['export_cards.py','export_anki.py','export_book.py','kb_view.py','cheatsheet.py']:
                args=[sys.executable,str(ROOT/script),'--kb',str(kb)]
                if script == 'export_book.py':
                    args += ['--format','html']
                proc=subprocess.run(args,capture_output=True,text=True,encoding='utf-8',env=ENV)
                # Cheatsheet quality requirements may return 1 for missing contrast.
                self.assertIn(proc.returncode, [0,1] if script=='cheatsheet.py' else [0], proc.stdout+proc.stderr)
            note=next((kb/'notes/cards').glob('*.md')).read_text(encoding='utf-8')
            self.assertIn('second paragraph',note)
            self.assertIn('<br>',note)
            self.assertIn('SO₄²⁻',note)
            tsv=(kb/'views/anki-cards.tsv').read_text(encoding='utf-8')
            self.assertIn(r'\(\frac{x}{2}\)',tsv)
            self.assertIn('SO₄²⁻',tsv)
            errors=(kb/'views/易错点汇总.md').read_text(encoding='utf-8')
            line=next(line for line in errors.splitlines() if line.startswith('| ERR-'))
            self.assertIn(r'\|x\|',line)
            self.assertEqual(len(re.split(r'(?<!\\)\|',line))-2,8)
            html_files=list((kb/'views').glob('*.html'))
            self.assertTrue(html_files)
            output=''.join(p.read_text(encoding='utf-8') for p in html_files)
            self.assertNotIn(r'\frac',output)
            self.assertIn('SO₄²⁻',output)

    def test_common_learning_math_and_mathml(self):
        import xml.etree.ElementTree as ET
        from math_display import mathml
        ns={'m':'http://www.w3.org/1998/Math/MathML'}
        examples=[
            (r'\begin{vmatrix}1&2\\3&4\end{vmatrix}=-2','│1  2│'),
            (r'\left|\begin{matrix}1&2\\3&4\end{matrix}\right|=-2','│3  4│'),
            (r'\begin{vmatrix}1&0&0\\0&2&0\\0&0&3\end{vmatrix}=6','│0  0  3│'),
            (r'\int\limits_0^1 x^2\,\mathrm{d}x=\frac13','∫₀¹ x² dx=1/3'),
            (r'\lim\limits_{x\to0^-} f(x)','lim(x→0⁻)'),
            (r'\lim_{x\to0^+} f(x)','lim(x→0⁺)'),
            (r'\frac{\mathrm{d}y}{\mathrm{d}x}','dy/dx'),
            (r'\frac{\partial^2 f}{\partial x^2}','∂²f/∂x²'),
            (r'\iint_D f(x,y)\,\mathrm{d}x\,\mathrm{d}y','∬'),
            (r'\sum_{n=1}^{\infty}\frac{1}{n^2}','∑'),
            (r'\begin{cases}x^2&\text{if }x<0\\x&x\ge0\end{cases}','x²'),
            (r'\det A','det A')]
        for source, visible in examples:
            with self.subTest(source=source):
                result,warnings=adapt('$'+source+'$','chat')
                self.assertFalse(warnings)
                self.assertIn(visible,result)
                self.assertNotIn('\\begin',result)
                tree=ET.fromstring(mathml(source))
                self.assertIn('Cambria Math',tree.get('style'))
                for tag in ('msub','msup','msubsup','munder','munderover'):
                    for node in tree.findall('.//m:'+tag,ns):
                        self.assertTrue(''.join(node[0].itertext()).strip())
        for env,fences in [('matrix',[]),('pmatrix',['(',')']),('bmatrix',['[',']']),('vmatrix',[])]:
            tree=ET.fromstring(mathml(r'\begin{'+env+r'}1&2\\3&4\end{'+env+'}'))
            self.assertEqual([node.text for node in tree.findall('.//m:mo[@fence]',ns)],fences)
            self.assertEqual(len(tree.findall('.//m:mtr',ns)),2)
            self.assertEqual(len(tree.findall('.//m:mtd',ns)),4)
            if env=='vmatrix':
                table=tree.find('.//m:mtable',ns)
                self.assertEqual(table.get('data-fenced'),'det')
                self.assertIn('border-left:',table.get('style'))
                self.assertIn('border-right:',table.get('style'))
        underline=ET.fromstring(mathml(r'\underline{x}'))
        self.assertIsNotNone(underline.find('.//m:munder',ns))
        bad=r'\begin{vmatrix}1&2\\3\end{vmatrix}'
        result,warnings=adapt('$'+bad+'$')
        self.assertTrue(warnings)
        self.assertIn('vmatrix',result)

    def test_visible_chat_and_explicit_source_mode(self):
        self.assertEqual(adapt(r'`$\ce{SO4^2-}$`')[0],'SO₄²⁻')
        self.assertEqual(adapt(r'$\mathrm{SO}_{4}^{2-}$')[0],'SO₄²⁻')
        program='`print("$x^2$")`'
        self.assertEqual(adapt(program)[0],program)
        proc=subprocess.run([sys.executable,str(ROOT/'scientific_text.py'),'--text',r'`$\ce{SO4^2-}$`','--source','--json'],capture_output=True,text=True,encoding='utf-8',env=ENV)
        self.assertEqual(proc.returncode,0,proc.stderr)
        self.assertEqual(json.loads(proc.stdout)['text'],r'`$\ce{SO4^2-}$`')
        self.assertNotIn('science-fallback',html_text(r'$\frac13$',mathjax=True))
        self.assertEqual(html_text(r'$\frac13$',mathjax=True).count(r'\('),1)

    def test_actual_old_fixture_migration(self):
        import export_cards
        card = {'id':'CARD-0009','title':'旧卡测试','type':'定理',
                'method':r'$\frac{x}{2}$ 与 $\ce{SO4^2-}$'+'\n\nsecond paragraph',
                'steps':['last step'],'status':'verified'}
        fresh = export_cards.build_note(card, '2026-12-01')
        for name in ['sr-v572-managed-science.md', 'sr-legacy-science.md']:
            old = (ROOT.parent / 'evals/fixtures' / name).read_text(encoding='utf-8')
            if 'managed' in name:
                old += '\n手写内容\n'
            merged = export_cards.merge_note(old, fresh,
                export_cards.build_note(card, '2026-12-01', legacy=True, raw=True),
                export_cards.build_note(card, '2026-12-01', raw=True))
            self.assertIn('SO₄²⁻', merged)
            self.assertIn('<!--SR:!2026-12-07,7,250-->', merged)
            self.assertIn('second paragraph', merged)
            self.assertIn('last step', merged)
            self.assertNotIn('\n\nsecond paragraph', merged)
            if 'managed' in name:
                self.assertIn('手写内容', merged)

    def test_structure_map_preserves_symbols(self):
        import structure_map
        with tempfile.TemporaryDirectory() as tmp:
            kb=Path(tmp)
            path=kb/'01-知识地图.md'
            path.write_text('| 知识点 | 要求 | 前置 | 状态 | 证据 |\n| --- | --- | --- | --- | --- |\n'
                            '| \\|x\\| | 掌握 | - | 已讲 | X |\n'
                            '| f(x) | 理解 | \\|x\\| | 已讲 | X |\n'
                            '| [Fe(CN)6]3- | 了解 | - | 已讲 | X |\n',encoding='utf-8')
            rows=structure_map.parse_map(path)
            self.assertEqual(rows[0]['name'],'|x|')
            self.assertEqual(rows[1]['prerequisites'],['|x|'])
            output,_=structure_map.build(kb)
            self.assertNotIn('f/x/',output)
            self.assertIn('f#40;x#41;',output)
            self.assertIn(r'\|x\|',output)

if __name__ == '__main__':
    unittest.main()
