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
from convert_scientific_unicode import convert_unicode

ROOT = Path(__file__).resolve().parent
ENV = dict(os.environ, PYTHONUTF8='1')
for _scope_key in ('CODEX_THREAD_ID','STUDY_COACH_CHAT_ID'): ENV.pop(_scope_key,None)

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
        self.assertIn(r'$\mathrm{SO}_{4}^{2-}$',adapt(source)[0])
        self.assertIn(r'$\mathrm{H}_{2}\mathrm{O}$',adapt(source)[0])
        self.assertIn('<em>Pisum sativum</em>', html_text('*Pisum sativum*'))

    def test_code_money_and_nonformula(self):
        source = r'cost $5 and $10; escaped \$x\$; `\(x^2\)`; ``$x$``' + '\n```tex\n$\\alpha$\n```\n    $x$\n'
        expected=source.replace(r'`\(x^2\)`','x²').replace('``$x$``','x')
        self.assertEqual(convert_unicode(source)[0], expected)
        self.assertIn('<code>', html_text(r'`print(\"\(x^2\)\")`', mathjax=True))

    def test_targets_and_unknown_source(self):
        source = r'F $\frac{x}{2}$, \(\alpha\), $\ce{SO4^2-}$'
        chat, warnings = convert_unicode(source)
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
        result, warnings = convert_unicode(unknown)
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
            self.assertIn(r'\mathrm{SO}_{4}^{2-}',note)
            tsv=(kb/'views/anki-cards.tsv').read_text(encoding='utf-8')
            self.assertIn(r'\(\frac{x}{2}\)',tsv)
            self.assertIn(r'\mathrm{SO}_{4}^{2-}',tsv)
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
                result,warnings=convert_unicode('$'+source+'$')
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
        result,warnings=convert_unicode('$'+bad+'$')
        self.assertTrue(warnings)
        self.assertIn('vmatrix',result)

    def test_visible_chat_and_explicit_source_mode(self):
        self.assertEqual(convert_unicode(r'`$\ce{SO4^2-}$`')[0],'SO₄²⁻')
        self.assertEqual(convert_unicode(r'$\mathrm{SO}_{4}^{2-}$')[0],'SO₄²⁻')
        program='`print("$x^2$")`'
        self.assertEqual(adapt(program)[0],program)
        proc=subprocess.run([sys.executable,str(ROOT/'scientific_text.py'),'--text',r'`$\ce{SO4^2-}$`','--source','--json'],capture_output=True,text=True,encoding='utf-8',env=ENV)
        self.assertEqual(proc.returncode,0,proc.stderr)
        self.assertEqual(json.loads(proc.stdout)['text'],r'`$\ce{SO4^2-}$`')
        self.assertNotIn('science-fallback',html_text(r'$\frac13$',mathjax=True))
        self.assertEqual(html_text(r'$\frac13$',mathjax=True).count(r'\('),1)
        self.assertEqual(html_text(r'`$\underbrace{x}_{n}$`',mathjax=True),r'\(\underbrace{x}_{n}\)')

    def test_latex_priority_math_chat_cli(self):
        from scientific_text import render_chat
        source=r'内联 $\frac{1}{x}$；展示 $$\begin{aligned}a&=b\\c&=d\end{aligned}$$；$\underbrace{a+b}_{n\text{ terms}}$'
        proc=subprocess.run([sys.executable,str(ROOT/'scientific_text.py'),'--target','math-chat','--text',source,'--json'],capture_output=True,text=True,encoding='utf-8',env=ENV)
        self.assertEqual(proc.returncode,0,proc.stderr)
        result=json.loads(proc.stdout)
        self.assertFalse(result['warnings'])
        self.assertIn(r'$\frac{1}{x}$',result['text'])
        self.assertIn('$$\n'+r'\begin{aligned}',result['text'])
        self.assertIn(r'\underbrace{a+b}_{n\text{ terms}}',result['text'])
        self.assertNotIn('`',result['text'])
        self.assertEqual(render_chat(result['text'])[0],result['text'])
        dollars,_=render_chat(source,delimiters='dollar')
        self.assertIn(r'$\frac{1}{x}$',dollars)
        self.assertIn('$$\n'+r'\begin{aligned}',dollars)
        adjacent=render_chat('Given $$x^2$$ done.',delimiters='dollar')[0]
        self.assertEqual(adjacent,'Given \n\n$$\nx^2\n$$\n\n done.')
        self.assertEqual(render_chat(adjacent,delimiters='dollar')[0],adjacent)
        with self.assertRaises(ValueError):
            render_chat(r'$\frac13$','plain',output_format='unicode')
        unknown,warnings=render_chat(r'$\frac13$','unknown')
        self.assertEqual(unknown,r'$\frac13$')
        self.assertFalse(warnings)
        protected='cost $5 and $10; `print("$x^2$")`\n```python\nprint("$x$")\n```'
        self.assertEqual(render_chat(protected)[0],protected)
        self.assertIn(r'$\underbrace',render_chat(r'`$\underbrace{x}_{n}$`')[0])
        original=r'`$\frac{1}{x}$`'
        proc=subprocess.run([sys.executable,str(ROOT/'scientific_text.py'),'--target','math-chat','--source','--text',original,'--json'],capture_output=True,text=True,encoding='utf-8',env=ENV)
        self.assertEqual(json.loads(proc.stdout)['text'],original)

    def test_latex_chat_without_chemistry_extension(self):
        from scientific_text import render_chat
        for source,expected in [(r'\ce{H2O}','H₂O'),(r'\ce{SO4^2-}','SO₄²⁻'),(r'\ce{NH4+}','NH₄⁺'),(r'\ce{CuSO4.5H2O}','CuSO₄·5H₂O')]:
            result,warnings=render_chat('$'+source+'$')
            self.assertFalse(warnings)
            self.assertNotIn(r'\ce{',result)
            self.assertIn('\\mathrm{',result)
            self.assertNotRegex(result,'[₀-₉⁰¹²³⁴⁵⁶⁷⁸⁹⁺⁻]')
        raw=r'$\ce{[Cu(NH3)4]^2+}$'
        self.assertIn(r'\ce{[Cu(NH3)4]^2+}',render_chat(raw,mhchem=True)[0])
        self.assertNotIn(r'\ce{',render_chat(raw)[0])

    def test_scope_preserved_across_native_and_offline_outputs(self):
        import xml.etree.ElementTree as ET
        from scientific_text import normalized_math_source,render_chat
        from math_display import mathml
        ns={'m':'http://www.w3.org/1998/Math/MathML'}
        cases=[(r'{a+b}^2','(a+b)²'),(r'{x^2}^3','(x²)³'),(r'{a+b}_n','(a+b)ₙ'),
               (r'x^{2^3}','x^(2³)'),(r'1/\frac{x}{y}','1/((x)/(y))'),
               (r'a\frac{x}{y}','a((x)/(y))'),(r'\frac{1}{xy}','1/(xy)'),
               (r'\frac{a}{bc}','a/(bc)'),(r'\frac{\partial^2f}{\partial x\partial y}','∂²f/(∂x ∂y)')]
        for source,expected in cases:
            result,warnings=convert_unicode('$'+source+'$')
            self.assertFalse(warnings)
            self.assertEqual(result.replace('\\_','_'),expected)
        source=r"{a+b}^2+f'(x)+\int\limits_0^1 x\,dx+\operatorname{Var}(X)"
        expected=source.replace('{a+b}','{(a+b)}')
        self.assertEqual(normalized_math_source(source),expected)
        self.assertIn(expected,render_chat('$'+source+'$')[0])
        self.assertIn(expected,adapt('$'+source+'$','obsidian')[0])
        self.assertIn(expected,html_text('$'+source+'$',mathjax=True))
        self.assertEqual(normalized_math_source(expected),expected)
        authored=r'{(a+b)}^2'
        self.assertEqual(normalized_math_source(authored),authored)
        tree=ET.fromstring(mathml(r'{a+b}^2'))
        base=tree.find('.//m:msup',ns)[0]
        self.assertEqual(''.join(base.itertext()),'(a+b)')
        nested=ET.fromstring(mathml(r'\frac{1}{\frac{x}{y}}'))
        self.assertEqual(len(nested.findall('.//m:mfrac',ns)),2)
        evaluated=ET.fromstring(mathml(r'\left.\frac{x^3}{3}\right|_0^1'))
        base=evaluated.find('.//m:msubsup',ns)[0]
        self.assertIsNotNone(base.find('.//m:mfrac',ns))
        self.assertIn('|',''.join(base.itertext()))

    def test_phase_ions_hydrate_and_norm_table_exports(self):
        from scientific_text import render_chat
        for source,expected in [(r'\ce{Na+(aq) + Cl-(aq) -> NaCl(aq)}','Na⁺(aq) + Cl⁻(aq) → NaCl(aq)'),
                                (r'\ce{NH4+}','NH₄⁺'),(r'\ce{[Cu(NH3)4]^2+}','[Cu(NH₃)₄]²⁺'),
                                (r'\ce{CuSO4.5H2O}','CuSO₄·5H₂O'),(r'\ce{0.5H2O}','0.5H₂O'),(r'\ce{1.5CuSO4}','1.5CuSO₄')]:
            self.assertEqual(readable_math(source),(expected,None))
        raw=r'\ce{[Cu(NH3)4]2+}'
        visible,warning=readable_math(raw)
        self.assertEqual(visible,raw)
        self.assertTrue(warning)
        with tempfile.TemporaryDirectory() as tmp:
            path=Path(tmp)/'questions.jsonl'
            row={'paper':'P','no':'1','type':'计算','points':10,'conf':1,'concepts':[r'$\|x\|$'],
                 'textbook_ref':r'$\Vert x\Vert$','difficulty':'易','solution_skeleton':['计算']}
            path.write_text(json.dumps(row),encoding='utf-8')
            for script in ('paper_report.py','mock_paper.py'):
                proc=subprocess.run([sys.executable,str(ROOT/script),str(path)],capture_output=True,text=True,encoding='utf-8',env=ENV)
                self.assertEqual(proc.returncode,0,proc.stdout+proc.stderr)
                self.assertIn(r'\Vert',proc.stdout)
                self.assertNotIn(r'$\|x\|$',proc.stdout)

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
            self.assertIn(r'\mathrm{SO}_{4}^{2-}', merged)
            self.assertIn('<!--SR:!2026-12-07,7,250-->', merged)
            self.assertIn('second paragraph', merged)
            self.assertIn('last step', merged)
            self.assertNotIn('\n\nsecond paragraph', merged)
            if 'managed' in name:
                self.assertIn('手写内容', merged)

    def test_universal_defaults_and_table_math(self):
        from scientific_text import render_chat
        from cheatsheet import table_md
        source=r'$\frac13$ $\ce{SO4^2-}$'
        expected=r'$\frac13$ $\mathrm{SO}_{4}^{2-}$'
        self.assertEqual(adapt(source)[0],expected)
        for capability in ('latex','plain','unknown','unsupported'):
            self.assertEqual(render_chat(source,capability),(expected,[]))
            proc=subprocess.run([sys.executable,str(ROOT/'scientific_text.py'),'--text',source,'--math-support',capability,'--json'],capture_output=True,text=True,encoding='utf-8',env=ENV)
            self.assertEqual(json.loads(proc.stdout)['text'],expected)
        self.assertEqual(render_chat(r'$\frac13$',delimiters='bracket')[0],r'\(\frac13\)')
        for option in (['--format','unicode'],['--target','unicode']):
            proc=subprocess.run([sys.executable,str(ROOT/'scientific_text.py'),'--text',r'$\frac13$','--json']+option,capture_output=True,text=True,encoding='utf-8',env=ENV)
            self.assertEqual(proc.returncode,2)
            self.assertIn('invalid choice',proc.stderr)
        raw=r'$\ce{[Cu(NH3)4]2+}$'
        preserved,warnings=render_chat(raw)
        self.assertEqual(preserved,raw)
        self.assertTrue(warnings)
        line=table_md(['A','B'],[[r'$$\begin{vmatrix}1&2\\3&4\end{vmatrix}$$',r'$\|x\|$']])[-1]
        from paper_report import cell as report_cell
        from mock_paper import cell as paper_cell
        for cell in (report_cell,paper_cell):
            self.assertIn(r'$\displaystyle \begin{vmatrix}',cell(r'$$\begin{vmatrix}1&2\\3&4\end{vmatrix}$$'))
        self.assertNotIn('$$',line)
        self.assertIn(r'$\displaystyle \begin{vmatrix}1&2\\3&4\end{vmatrix}$',line)
        self.assertIn(r'$\Vert x\Vert$',line)
        self.assertEqual(len(re.split(r'(?<!\\)\|',line))-2,2)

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


    def test_row_separator_before_absolute_value_is_not_a_norm(self):
        from scientific_text import render_chat, table_cell
        source = r'\begin{vmatrix}a&b\\|x|&d\end{vmatrix}'
        self.assertIn(source, render_chat('$$'+source+'$$')[0])
        self.assertIn(source, html.unescape(html_text('$$'+source+'$$', mathjax=True)))
        self.assertIn(source, html.unescape(adapt('$$'+source+'$$', 'anki')[0]))
        self.assertIn(r'\Vert x\Vert', render_chat(r'$\|x\|$')[0])
        cell=table_cell(render_chat('$$'+source+'$$')[0])
        self.assertIn(r'\\\vert x\vert', cell)

    def test_chemistry_markers_and_unsupported_arrow_annotations(self):
        from scientific_text import render_chat
        for source, marker in [(r'\ce{Ba^2+ + SO4^2- -> BaSO4 v}', r'\downarrow'),
                               (r'\ce{2 H2O -> 2 H2 ^ + O2 ^}', r'\uparrow')]:
            rendered,warnings=render_chat('$'+source+'$')
            self.assertFalse(warnings)
            self.assertIn(marker,rendered)
            self.assertNotIn(r'\mathrm{v}',rendered)
        for source in [r'\ce{A ->[heat] B}', r'\ce{A <=>[k] B}']:
            rendered,warnings=render_chat('$'+source+'$')
            self.assertEqual(rendered,'$'+source+'$')
            self.assertTrue(warnings)
            self.assertIsNotNone(readable_math(source)[1])

    def test_anki_multiline_comments_do_not_consume_later_rows(self):
        source='x=1 % first row\n+y'
        self.assertIn('% first row\n+y', html.unescape(html_text('$$'+source+'$$',mathjax=True)))
        self.assertIn('% first row\n+y', html.unescape(adapt('$$'+source+'$$','anki')[0]))

    def test_each_hydrate_in_a_reaction_is_preserved(self):
        source=r'\ce{CuSO4.5H2O + CoCl2.6H2O}'
        visible,warning=readable_math(source)
        self.assertIsNone(warning)
        self.assertEqual(visible.count('·'),2)


    def test_sr_front_and_heading_keep_scientific_content(self):
        import export_cards
        card={'id':'CARD-0111','type':'步骤','title':r'$\ce{SO4^2-}$',
              'signal':r'求 $$\begin{vmatrix}a&b\\c&d\end{vmatrix}$$ 的值',
              'method':'answer','status':'verified'}
        note=export_cards.build_note(card,'2026-12-20')
        heading=next(line for line in note.splitlines() if line.startswith('# '))
        self.assertIn(r'\mathrm{SO}_{4}^{2-}',heading)
        front=note.split('\n?\n')[0].rsplit('\n\n',1)[-1]
        self.assertIn(r'\begin{vmatrix}',front)


    def test_decimal_coefficients_after_other_species_are_not_hydrates(self):
        from scientific_text import render_chat
        for coefficient in ('0.5','1.5','12.5'):
            for prefix in ('H2 + ', 'H2 -> ', ''):
                source=r'\ce{'+prefix+coefficient+'H2O}'
                visible,warning=readable_math(source)
                self.assertIsNone(warning)
                self.assertIn(coefficient+'H₂O',visible)
                self.assertIn(coefficient+ r'\mathrm{H}_{2}',render_chat('$'+source+'$')[0])

    def test_multiline_anki_row_and_offline_comment_semantics(self):
        from export_anki import row_for
        from scientific_text import table_cell, inline_text
        source='$$\\begin{aligned}x&=1 % comment\n\\\\y&=2\\end{aligned}$$'
        fields,_=row_for({'id':'CARD-0999','type':'定义','title':'test','method':source},'test','Basic')
        self.assertEqual(len(fields),6)
        self.assertTrue(all('\n' not in field and '\t' not in field for field in fields))
        self.assertIn('% comment\n',html.unescape(fields[1]))
        self.assertNotIn('% comment',table_cell(source))
        self.assertEqual(readable_math('x% comment\n+y'),('x+y',None))
        self.assertIn(r'\% ratio',inline_text('$x'+r'\% ratio'+'% comment\n+y$'))

    def test_table_adaptation_is_stable_and_keeps_absolute_values(self):
        from scientific_text import table_cell
        values=[r'$|x|$',r'$\|x\|$',r'\[x+y\]',
                r'$$\begin{vmatrix}a&b\\|x|&d\end{vmatrix}$$']
        for source in values:
            cell=table_cell(source)
            self.assertNotIn('\n',cell)
            self.assertEqual(adapt(cell,'obsidian')[0],cell)
            self.assertEqual(table_cell(cell),cell)
        self.assertIn(r'\vert x\vert',table_cell(values[0]))
        self.assertIn(r'\Vert x\Vert',table_cell(values[1]))


    def test_generated_math_closers_are_recognized_again(self):
        from scientific_text import render_chat, segments, table_cell
        for source in (r'$\ce{H2 ^}$',r'$\ce{BaSO4 v}$',r'$\|v\|$',r'$|x|$'):
            for result in (render_chat(source)[0],table_cell(source)):
                self.assertEqual(list(segments(result))[0][0],'math')
                self.assertEqual(render_chat(result)[0],result)
        self.assertIn(r'\ $',render_chat(r'\(x\ \)')[0])


    def test_scientific_export_clis_preserve_source_and_table_boundaries(self):
        with tempfile.TemporaryDirectory() as tmp:
            kb=Path(tmp)
            (kb/'records').mkdir()
            card={'id':'CARD-0888','type':'步骤','title':r'$\ce{SO4^2-}$',
                  'signal':r'求 $$\begin{vmatrix}a&b\\|x|&d\end{vmatrix}$$ 的值',
                  'method':'$$x=1 % comment\n+y$$','status':'verified'}
            error={'id':'ERR-0888','desc':r'\[x+y\] 与 $|x|$ 及 $\|v\|$',
                   'fix':r'$$\begin{vmatrix}a&b\\|x|&d\end{vmatrix}$$','status':'open'}
            originals={}
            for name,row in [('cards',card),('errors',error)]:
                path=kb/'records'/f'{name}.jsonl'
                path.write_text(json.dumps(row),encoding='utf-8')
                originals[path]=path.read_bytes()
            for script in ('export_cards.py','export_anki.py','kb_view.py'):
                proc=subprocess.run([sys.executable,str(ROOT/script),'--kb',str(kb)],
                                    capture_output=True,text=True,encoding='utf-8',env=ENV)
                self.assertEqual(proc.returncode,0,proc.stdout+proc.stderr)
            for path,data in originals.items():
                self.assertEqual(path.read_bytes(),data)
            tsv=(kb/'views/anki-cards.tsv').read_text(encoding='utf-8')
            rows=[line for line in tsv.splitlines() if not line.startswith('#')]
            self.assertEqual(len(rows),1)
            self.assertEqual(len(rows[0].split('\t')),6)
            self.assertIn('% comment\n+y',html.unescape(rows[0]))
            errors=(kb/'views/易错点汇总.md').read_text(encoding='utf-8')
            line=next(line for line in errors.splitlines() if line.startswith('| ERR-'))
            self.assertEqual(len(re.split(r'(?<!\\)\|',line))-2,8)
            self.assertIn(r'$\vert x\vert$',line)
            self.assertIn(r'$\Vert v\Vert$',line)
            self.assertNotIn('$$',line)


    def test_teaching_requires_latex_for_isolated_scientific_symbols(self):
        from scientific_text import render_chat
        text='圆周率 π；比较 ≤；离子 Na⁺；水 H₂O；普通 Aa ATP DNA 5 and 10'
        result,warnings=render_chat(text)
        self.assertFalse(warnings)
        for expected in (r'$\pi$',r'$\leq$',r'$\mathrm{Na}^{+}$',r'$\mathrm{H}_{2}\mathrm{O}$'):
            self.assertIn(expected,result)
        self.assertIn('普通 Aa ATP DNA 5 and 10',result)
        self.assertEqual(render_chat(result)[0],result)
        code='`π Na⁺`\n```python\nprint("≤")\n```\n    Na⁺\n'
        self.assertEqual(render_chat(code)[0],code)
        with self.assertRaises(ValueError): adapt('$x$','unicode')
        source='$π ≤ x²$'
        self.assertNotRegex(render_chat(source)[0],'[π≤²]')
        self.assertIn(r'\sin x',__import__('scientific_text').table_cell('$$\\sin%proof\nx$$'))


    def test_symbol_runs_links_and_chemistry_order(self):
        from scientific_text import render_chat, teaching_latex_issues, segments
        for source in ('π≤3.14','x≤y','5′→3′','√16','√','25°C','∫₀¹','∇²f','×','÷'):
            result,warnings=render_chat(source)
            self.assertFalse(warnings)
            self.assertEqual(len(list(segments(result))),1)
            self.assertEqual(list(segments(result))[0][0],'math')
            self.assertFalse(teaching_latex_issues(result))
            self.assertEqual(render_chat(result)[0],result)
        self.assertIn(r'$\sqrt{16}$',render_chat('√16')[0])
        self.assertIn(r'$\surd$',render_chat('√')[0])
        self.assertIn(r'$25^{\circ}\mathrm{C}$',render_chat('温度为25°C')[0])
        self.assertIn(r'\text{中文…}',render_chat(r'$x+\text{中文…}$')[0])
        protected='[π](https://x/α) https://x/β 错题 · 概念 '+r'C:\notes\π.md'
        self.assertEqual(render_chat(protected)[0],protected)
        result,warnings=render_chat(r'$\ce{H2 → H2}$')
        self.assertFalse(warnings)
        self.assertNotIn(r'\ce',result)
        self.assertIn(r'\rightarrow',result)
        self.assertTrue(teaching_latex_issues('π ≤ Na⁺'))
        self.assertFalse(teaching_latex_issues(r'$\pi$ $\leq$ $\mathrm{Na}^{+}$'))


    def test_common_ascii_chemistry_and_coefficients(self):
        from scientific_text import render_chat,teaching_latex_issues
        for source in ('求 3×4 的值','6÷2','2H₂ + O₂ → 2H₂O','水 H2O 与 CO2、Na+、SO4^2-'):
            result,warnings=render_chat(source)
            self.assertFalse(warnings)
            self.assertNotEqual(result,source)
            self.assertFalse(teaching_latex_issues(result))
            self.assertEqual(render_chat(result)[0],result)
        result=render_chat('2H₂ + O₂ → 2H₂O')[0]
        self.assertTrue(result.startswith('$2'))
        self.assertIn(r'2\mathrm{H}_{2}\mathrm{O}',result)
        self.assertEqual(render_chat('Ca2+ DNA ATP Aa cost $5 and $10')[0],'Ca2+ DNA ATP Aa cost $5 and $10')
        self.assertEqual(render_chat('`H2O Na+` https://x/CO2')[0],'`H2O Na+` https://x/CO2')
        self.assertTrue(teaching_latex_issues('H2O Na+'))

if __name__ == '__main__':
    unittest.main()
