#!/usr/bin/env python3
"""Conservative scientific display adapters; source records are never rewritten.

Teaching always uses delimited LaTeX, including isolated scientific glyphs.
Code and money remain literal; source mode preserves input. No TeX is executed.
"""
from __future__ import annotations

import argparse
import html
import json
import re
import sys
from pathlib import Path

SYMBOLS = dict(zip(
    'alpha beta gamma delta epsilon theta lambda mu nu xi pi rho sigma tau phi chi psi omega Gamma Delta Theta Lambda Xi Pi Sigma Phi Psi Omega'.split(),
    'α β γ δ ε θ λ μ ν ξ π ρ σ τ φ χ ψ ω Γ Δ Θ Λ Ξ Π Σ Φ Ψ Ω'.split()))
SYMBOLS.update(dict(zip(
    'le leq ge geq ne neq approx equiv infty times cdot pm mp to rightarrow leftarrow leftrightarrow rightleftharpoons in notin subset subseteq cup cap partial nabla forall exists'.split(),
    '≤ ≤ ≥ ≥ ≠ ≠ ≈ ≡ ∞ × · ± ∓ → → ← ↔ ⇌ ∈ ∉ ⊂ ⊆ ∪ ∩ ∂ ∇ ∀ ∃'.split())))
SYMBOLS.update({'prime': '′', 'circ': '°', 'sum': '∑', 'prod': '∏', 'int': '∫',
                'sin': 'sin', 'cos': 'cos', 'tan': 'tan', 'log': 'log', 'ln': 'ln',
                'exp': 'exp', 'lim': 'lim', 'min': 'min', 'max': 'max',
                'langle': '⟨', 'rangle': '⟩', 'lvert': '|', 'rvert': '|',
                'vert': '|', 'Vert': '‖', 'mid': '|', 'ldots': '…', 'cdots': '⋯'})

SUPERSCRIPT = str.maketrans('0123456789+-=()in', '⁰¹²³⁴⁵⁶⁷⁸⁹⁺⁻⁼⁽⁾ⁱⁿ')
SUBSCRIPT = str.maketrans('0123456789+-=()aehijklmnoprstuvx', '₀₁₂₃₄₅₆₇₈₉₊₋₌₍₎ₐₑₕᵢⱼₖₗₘₙₒₚᵣₛₜᵤᵥₓ')

def chemistry_text(raw):
    # Only explicit mhchem context is interpreted; no global digit rewriting.
    if re.search(r'(?<![A-Za-z])[A-Z][a-z]?\d+[+-](?=(?:\((?:aq|s|l|g)\))?(?:$|\s))', raw):
        raise Unsupported('ambiguous single-element charge; use explicit ^ charge')
    if re.search(r'\]\d+[+-](?=(?:\((?:aq|s|l|g)\))?(?:$|\s))',raw):
        raise Unsupported('complex ion charge needs explicit ^ charge after ]')
    if re.search(r'(?:<=>|<->|->|<-)\s*\[', raw):
        raise Unsupported('annotated chemistry arrow needs mhchem; original source retained')
    # Markers must be standalone suffixes, never charge/script operators.
    raw = re.sub(r'(?<=\S)[ \t]+([v^])(?=\s*(?:$|\+\s))',
                 lambda m: ' ' + ('↓' if m.group(1)=='v' else '↑'), raw)
    # Restrict hydrate recognition to the current species. Earlier reactants
    # must not turn a decimal coefficient such as 1.5H2O into an adduct.
    raw = re.sub(r'([A-Z][A-Za-z0-9()\[\]]*)\.(?=[1-9][0-9]*H2O(?=\s|$|[+]))',
                 lambda m: m.group(1)+'·', raw)
    text = re.sub(r'\^(?:\{([0-9+-]+)\}|([0-9]*[+-]+|[0-9]+))',
                  lambda m: (m.group(1) or m.group(2)).translate(SUPERSCRIPT), raw)
    text = re.sub(r'_(?:\{([0-9]+)\}|([0-9]+))',
                  lambda m: (m.group(1) or m.group(2)).translate(SUBSCRIPT), text)
    text = re.sub(r'(?<=[A-Za-z)])\d+', lambda m: m.group().translate(SUBSCRIPT), text)
    text = re.sub(r'(?<=[A-Za-z₀-₉)])[+-](?=(?:\((?:aq|s|l|g)\))?(?:$|\s))', lambda m: m.group().translate(SUPERSCRIPT), text)
    return text.replace('<=>', '⇌').replace('<->', '↔').replace('->', '→').replace('<-', '←')

class Unsupported(ValueError):
    pass


def readable_math(source):
    from math_display import parse, MathSyntax
    try:
        return parse(source).plain(), None
    except MathSyntax as exc:
        return source, str(exc)


def escaped(text, index):
    n = 0
    while index > 0 and text[index - 1] == '\\':
        index -= 1
        n += 1
    return n % 2 == 1


def segments(text):
    """Yield literal/code/math spans. Dollar inline math never crosses lines."""
    index = 0
    literal = 0
    while index < len(text):
        # Fences (including tildes) and indented code are protected whole lines.
        line_start = index == 0 or text[index - 1] == '\n'
        if line_start:
            fence = re.match(r' {0,3}(`{3,}|~{3,})[^\n]*(?:\n|$)', text[index:])
            indent = re.match(r'(?: {4}|\t)[^\n]*(?:\n|$)', text[index:])
            if fence:
                run = fence.group(1)
                close = re.search(r'(?m)^ {0,3}' + re.escape(run[0]) + '{' + str(len(run)) + r',}[ \t]*(?:\n|$)', text[index + fence.end():])
                stop = index + fence.end() + close.end() if close else len(text)
            elif indent:
                stop = index + indent.end()
            else:
                stop = None
            if stop is not None:
                if literal < index:
                    yield 'text', text[literal:index], False
                yield 'code', text[index:stop], False
                index = literal = stop
                continue
        if text[index] == '`' and not escaped(text, index):
            run = re.match(r'`+', text[index:]).group()
            end = text.find(run, index + len(run))
            if end >= 0:
                if literal < index:
                    yield 'text', text[literal:index], False
                stop = end + len(run)
                yield 'code', text[index:stop], False
                index = literal = stop
                continue
        opening = None
        if not escaped(text, index):
            for left, right, block in [('$$', '$$', True), ('\\[', '\\]', True), ('\\(', '\\)', False), ('$', '$', False)]:
                if text.startswith(left, index):
                    opening = (left, right, block)
                    break
        if opening:
            left, right, block = opening
            start = index + len(left)
            end = text.find(right, start)
            while end >= 0 and escaped(text, end):
                end = text.find(right, end + len(right))
            body = text[start:end] if end >= 0 else ''
            valid = end >= 0 and bool(body.strip())
            if left == '$':
                valid = valid and '\n' not in body and body == body.strip() and not (end + 1 < len(text) and text[end + 1].isdigit())
                valid = valid and '`' not in body and not re.match(r'^\d+(?:\.\d+)?(?:[;,]|\s+[A-Za-z]{2,}\b)', body)
            if valid:
                if literal < index:
                    yield 'text', text[literal:index], False
                yield 'math', body, block
                index = literal = end + len(right)
                continue
        index += 1
    if literal < len(text):
        yield 'text', text[literal:], False



NATIVE_EXTRA = {'begin', 'end', 'cr', 'hline', 'det', 'iint', 'iiint', 'oint', 'limits', 'nolimits', 'displaystyle', 'textstyle', 'arcsin', 'arccos', 'arctan', 'textit'}
NATIVE_ENVS = {'matrix', 'pmatrix', 'bmatrix', 'vmatrix', 'Vmatrix', 'cases', 'aligned', 'array', 'gathered', 'split'}

def native_math(source):
    commands = set(re.findall(r"\\([A-Za-z]+)", source.replace('\\\\', '')))
    allowed = set(SYMBOLS) | {'frac', 'dfrac', 'tfrac', 'sqrt', 'mathrm', 'text', 'operatorname', 'mathbf', 'boldsymbol', 'vec', 'hat', 'bar', 'overline', 'underline', 'mathbb', 'mathcal', 'left', 'right', 'quad', 'qquad'} | NATIVE_EXTRA
    envs = re.findall(r"\\(?:begin|end)\{([^}]+)\}", source)
    if not (commands <= allowed and set(envs) <= NATIVE_ENVS):
        return False
    depth = 0
    for index, ch in enumerate(source):
        if ch in '{}' and not escaped(source, index):
            depth += 1 if ch == '{' else -1
            if depth < 0:
                return False
    if depth:
        return False
    stack = []
    for match in re.finditer(r"\\(begin|end)\{([^}]+)\}", source):
        if match.group(1) == 'begin':
            stack.append(match.group(2))
        elif not stack or stack.pop() != match.group(2):
            return False
    if stack or len(re.findall(r"\\left\b", source)) != len(re.findall(r"\\right\b", source)):
        return False
    _, warning = readable_math(source)
    return warning is None or warning.startswith('unsupported macro') or warning.startswith('unsupported environment')


def sr_answer(text):
    rendered = adapt(text, 'obsidian')[0]
    out = []
    for kind, value, block in segments(rendered):
        if kind == 'math':
            value = re.sub(r"\n[ \t]*\n", "\n", value)
            out.append('$$\n' + value.strip() + '\n$$' if block else '$' + value + '$')
        elif kind == 'code' and '\n' in value:
            out.append('<pre><code>' + html.escape(value).replace('\n', '&#10;') + '</code></pre>')
        else:
            out.append(re.sub(r"\n[ \t]*\n", "\n<br>\n", value))
    return ''.join(out)


def chat_formula(source):
    from math_display import parse, teaching, MathSyntax
    try:
        visible=teaching(parse(source))
    except MathSyntax:
        visible=source
    if '\n' in visible:
        # A readable, aligned symbol layout, never raw TeX in a teaching block.
        return '\n```text\n'+visible+'\n```\n'
    return re.sub(r'([\\`*_])', r'\\\1', visible)


def normalized_math_source(source):
    from math_display import parse, MathSyntax
    edits=[]
    try:
        parse(source,edits)
    except MathSyntax:
        return source
    for index,text in sorted(set(edits),reverse=True):
        source=source[:index]+text+source[index:]
    return source


def adapt(text, target='chat'):
    """Teaching source is always LaTeX; native export protocols render that source."""
    if target in ('chat','math-chat','obsidian'):
        return render_chat(text)
    if target in ('anki','html'):
        return html_text(text,mathjax=target=='anki'), display_warnings(text)
    raise ValueError('teaching targets require LaTeX; use the standalone convert_scientific_unicode.py utility for source conversion')





def chemistry_latex(raw):
    """Portable standard TeX: no mhchem or Unicode script-font dependency."""
    visible=chemistry_text(raw)
    if any(ch in visible for ch in '^_{}\\'):
        raise Unsupported('chemical form needs mhchem; original LaTeX retained')
    sub={chr(value):chr(key) for key,value in SUBSCRIPT.items()}
    sup={chr(value):chr(key) for key,value in SUPERSCRIPT.items()}
    commands={'→':r'\rightarrow ', '←':r'\leftarrow ', '↔':r'\leftrightarrow ',
              '⇌':r'\rightleftharpoons ', '·':r'\cdot ', '↑':r'\uparrow ', '↓':r'\downarrow '}
    out=[]
    index=0
    has_base=False
    while index<len(visible):
        ch=visible[index]
        if ch in sub or ch in sup:
            alphabet=sub if ch in sub else sup
            end=index
            while end<len(visible) and visible[end] in alphabet:
                end+=1
            if not has_base:
                out.append('{}')
            out.append(('_' if alphabet is sub else '^')+'{'+''.join(alphabet[c] for c in visible[index:end])+'}')
            has_base=True
            index=end
            continue
        match=re.match(r'[A-Za-z]+',visible[index:])
        if match:
            out.append(r'\mathrm{'+match.group()+'}')
            index+=len(match.group())
            has_base=True
            continue
        match=re.match(r'[0-9]+(?:\.[0-9]+)?',visible[index:])
        if match:
            out.append(match.group())
            index+=len(match.group())
            has_base=True
            continue
        if ch.isspace():
            out.append(r'\,')
        elif ch in commands:
            out.append(commands[ch])
            has_base=False
        elif ch in '()[]+-=.,':
            out.append(ch)
            has_base=ch in ')]'
        else:
            raise Unsupported('chemical symbol needs mhchem; original LaTeX retained')
        index+=1
    return ''.join(out)

def portable_chemistry(source, mhchem=False):
    """Replace only balanced ce commands; unrelated native TeX stays literal."""
    if mhchem:
        return source, []
    out=[]
    warnings=[]
    index=0
    while index<len(source):
        if source.startswith(r'\ce',index) and not escaped(source,index):
            command=re.match(r'\\ce(?![A-Za-z])\s*\{',source[index:])
            if command:
                start=index+command.end()
                end=start
                depth=1
                while end<len(source) and depth:
                    if not escaped(source,end):
                        depth+=(source[end]=='{')-(source[end]=='}')
                    end+=1
                if depth:
                    return None, ['unclosed chemistry command; original source retained']
                raw=source[start:end-1]
                try:
                    if '\\' in raw:
                        raise Unsupported('complex chemistry macro needs mhchem')
                    visible=chemistry_latex(raw)
                except Unsupported as exc:
                    return None, [str(exc)]
                out.append(visible)
                index=end
                continue
        out.append(source[index])
        index+=1
    return ''.join(out),warnings


def unicode_math_source(source):
    """Transcribe recognized Unicode scientific glyphs without evaluating them."""
    pieces=re.split(r'(\\(?:text|operatorname)\{[^{}]*\})',source)
    return ''.join(piece if i%2 else _unicode_math_run(piece) for i,piece in enumerate(pieces))


def _unicode_math_run(source):
    source=re.sub(r'√\s*([0-9]+(?:\.[0-9]+)?|[A-Za-z])',lambda m:r'\sqrt{'+m.group(1)+'}',source)
    reverse={value:chr(92)+key+' ' for key,value in SYMBOLS.items() if len(value)==1 and not value.isascii()}
    reverse.update({'≤':r'\leq ','≥':r'\geq ','≠':r'\neq ','→':r'\rightarrow ',
                    '←':r'\leftarrow ','√':r'\surd ', '÷':r'\div ','′':r'^{\prime}','°':r'^{\circ}', 'ℤ':r'\mathbb{Z}',
                    'ℝ':r'\mathbb{R}','ℕ':r'\mathbb{N}','ℚ':r'\mathbb{Q}','ℂ':r'\mathbb{C}'})
    sub={chr(v):chr(k) for k,v in SUBSCRIPT.items()}
    sup={chr(v):chr(k) for k,v in SUPERSCRIPT.items()}
    out=[]
    index=0
    while index<len(source):
        ch=source[index]
        if ch in sub or ch in sup:
            alphabet=sub if ch in sub else sup
            end=index+1
            while end<len(source) and source[end] in alphabet: end+=1
            if not out: out.append('{}')
            out.append(('_' if ch in sub else '^')+'{'+''.join(alphabet[c] for c in source[index:end])+'}')
            index=end
        else:
            out.append(reverse.get(ch,ch))
            index+=1
    return trim_math_end(''.join(out))


def wrap_scientific_symbols(text,delimiters='dollar'):
    """Recognize clear scientific glyphs; links, paths and ASCII prose stay literal."""
    left,right=('$','$') if delimiters=='dollar' else (r'\(',r'\)')
    protected=r'(!?\[[^\]\n]*\]\([^\n)]*\)|<?https?://[^\s>]+>?|(?<!\w)(?:[A-Za-z]:[\\/]|\.{1,2}/)[^\s]+)'
    pieces=re.split(protected,text)
    return ''.join(piece if i%2 else _wrap_scientific_run(piece,left,right) for i,piece in enumerate(pieces))


def _wrap_scientific_run(text,left,right):
    unicode_species=r'(?:[0-9]+(?:\.[0-9]+)?)?(?:[A-Z][a-z]?[₀-₉]*)+[⁰¹²³⁴⁵⁶⁷⁸⁹⁺⁻]*'
    ascii_species=r'(?:[0-9]+(?:\.[0-9]+)?)?(?:H2O|CO2|Na\+|SO4\^2-)'
    species=r'(?:'+ascii_species+'|'+unicode_species+')'
    chemistry=r'(?<![A-Za-z0-9])'+species+r'(?:[ \t]*(?:\+|→|←|⇌|->|<=>)[ \t]*'+species+r')*(?![A-Za-z0-9])'
    out=[]
    start=0
    for match in re.finditer(chemistry,text):
        raw=match.group()
        if not re.search('[₀-₉⁰¹²³⁴⁵⁶⁷⁸⁹⁺⁻]',raw) and not re.search(r'H2O|CO2|Na\+|SO4\^2-',raw): continue
        out.append(_wrap_math_glyphs(text[start:match.start()],left,right))
        out.append(left+trim_math_end(chemistry_latex(raw))+right)
        start=match.end()
    out.append(_wrap_math_glyphs(text[start:],left,right))
    return ''.join(out)


def _wrap_math_glyphs(text,left,right):
    greek='αβγδεθλμνξπρστφχψωΓΔΘΛΞΠΣΦΨΩ'
    glyphs=greek+'≤≥≠≈≡∞×÷±∓→←↔⇌∈∉⊂⊆∪∩∂∇∀∃∑∏∫ℤℝℕℚℂ√'
    atom=r'(?:[0-9]+(?:\.[0-9]+)?|[A-Za-z]|['+greek+r'∞ℤℝℕℚℂ])(?:[₀-₉⁰¹²³⁴⁵⁶⁷⁸⁹⁺⁻′]*)'
    pattern=r'(?<![A-Za-z0-9])(?:'+atom+r'(?:\s*[≤≥≠≈≡×÷±∓→←↔∈∉+*/=−-]\s*'+atom+r')*|√\s*'+atom+r'|['+glyphs+r'][₀-₉⁰¹²³⁴⁵⁶⁷⁸⁹⁺⁻]*(?:[A-Za-z])?)(?![A-Za-z0-9])'
    def convert(match):
        value=match.group()
        if not any(c in glyphs+'₀₁₂₃₄₅₆₇₈₉⁰¹²³⁴⁵⁶⁷⁸⁹⁺⁻′' for c in value): return value
        return left+unicode_math_source(value)+right
    text=re.sub(pattern,convert,text)
    # Degrees are explicit scientific notation; prose numbers are untouched.
    return re.sub(r'(?<![A-Za-z0-9$])(\d+(?:\.\d+)?)°([CF])(?![A-Za-z0-9])',
                  lambda m:left+m.group(1)+r'^{\circ}\mathrm{'+m.group(2)+'}'+right,text)


def teaching_latex_issues(text):
    """Bounded self-check for clear glyphs; ordinary source/code is not inferred."""
    issues=[]
    for kind,value,block in segments(str(text)):
        if kind=='text' and wrap_scientific_symbols(value)!=value:
            issues.append('单独科学符号或公式必须使用带边界 LaTeX')
        elif kind=='math' and re.search('[α-ωΑ-Ω≤≥≠∞₀-₉⁰¹²³⁴⁵⁶⁷⁸⁹⁺⁻]',value):
            issues.append('数学体内科学符号必须转写 LaTeX，禁止 Unicode 教学替代')
    return list(dict.fromkeys(issues))


def render_chat(text, math_support='latex', delimiters='dollar', mhchem=False, output_format='latex'):
    """Mandatory LaTeX teaching output, including isolated scientific symbols."""
    if math_support not in ('latex','plain','unknown','unsupported'):
        raise ValueError('math_support must be latex, plain, unknown or unsupported')
    if delimiters not in ('bracket','dollar'):
        raise ValueError('delimiters must be bracket or dollar')
    if output_format!='latex':
        raise ValueError('teaching output requires latex; Unicode conversion is a separate utility')
    out=[]
    warnings=[]
    pending_break=False

    def put(value):
        nonlocal pending_break
        if pending_break:
            leading=len(value)-len(value.lstrip('\n'))
            out.append('\n'*max(0,2-leading))
            pending_break=False
        out.append(value)

    def put_display(value):
        nonlocal pending_break
        current=''.join(out)
        if current:
            trailing=len(current)-len(current.rstrip('\n'))
            out.append('\n'*max(0,2-trailing))
        out.append(value)
        pending_break=True

    for kind,value,block in segments(str(text)):
        if kind!='math':
            # Correct a complete old teaching wrapper, not arbitrary programs.
            if kind=='code' and '\n' not in value and value.startswith('`'):
                inner=value.strip('`').strip()
                pieces=list(segments(inner))
                if len(pieces)==1 and pieces[0][0]=='math':
                    result,notices=render_chat(inner,math_support,delimiters,mhchem,output_format)
                    (put_display if pieces[0][2] else put)(result)
                    warnings.extend(notices)
                    continue
            put(wrap_scientific_symbols(value,delimiters) if kind=='text' else value)
            continue
        original=value
        value=normalized_math_source(value)
        value,notices=portable_chemistry(value,mhchem)
        warnings.extend(notices)
        if value is None:
            value=original
        else:
            value=unicode_math_source(value)
        if delimiters=='dollar':
            value=trim_math_end(normalize_norms(value))
            (put_display if block else put)('$$\n'+value.strip()+'\n$$' if block else '$'+value+'$')
        else:
            value=trim_math_end(value)
            (put_display if block else put)('\\[\n'+value.strip()+'\n\\]' if block else '\\('+value+'\\)')
    return ''.join(out),warnings

def html_text(text, mathjax=False):
    """One visible result: browser-native MathML offline, MathJax on Anki."""
    out = []
    for kind, value, block in segments(str(text)):
        if kind != 'math':
            if kind=='text':
                wrapped=wrap_scientific_symbols(value)
                if wrapped!=value:
                    out.append(html_text(wrapped,mathjax))
                    continue
            if kind=='code' and '\n' not in value and value.startswith('`'):
                inner=value.strip('`').strip()
                parts=list(segments(inner))
                if len(parts)==1 and parts[0][0]=='math':
                    out.append(html_text(inner,mathjax))
                    continue
            safe = html.escape(value, quote=False).replace('\n', '<br>')
            if kind == 'text':
                safe = re.sub(r'(?<![\w*])\*([^*\n]+)\*(?![\w*])', r'<em>\1</em>', safe)
            out.append('<code>' + safe + '</code>' if kind == 'code' else safe)
            continue
        plain, warning = readable_math(value)
        safe = html.escape(plain, quote=False).replace('\n', '<br>')
        if mathjax:
            body,notices=portable_chemistry(normalized_math_source(value))
            body=value if body is None else unicode_math_source(body)
            tex = ('\\[' if block else '\\(') + normalize_norms(body) + ('\\]' if block else '\\)')
            out.append(html.escape(tex, quote=False).replace('\n', '&#10;').replace('\r', '&#13;').replace('\t', '&#9;'))
        else:
            from math_display import mathml, MathSyntax
            try:
                out.append(mathml(value, block))
            except MathSyntax:
                source=('$$\n'+value+'\n$$') if block else '$'+value+'$'
                out.append('<span class="science-fallback" title="未转换为MathML；保留LaTeX">' + html.escape(source,quote=False).replace('\n','<br>') + '</span>')
    return ''.join(out)


def display_warnings(value):
    warnings=[]
    if isinstance(value,str):
        warnings.extend(render_chat(value)[1])
    elif isinstance(value,dict):
        for item in value.values(): warnings.extend(display_warnings(item))
    elif isinstance(value,(list,tuple)):
        for item in value: warnings.extend(display_warnings(item))
    return list(dict.fromkeys(warnings))


def trim_math_end(source):
    # Closing dollars require no unescaped trailing space. A TeX escaped
    # space remains meaningful, so stop before consuming that space.
    while source and source[-1].isspace() and not escaped(source,len(source)-1):
        source=source[:-1]
    return source


def normalize_norms(source):
    """A norm command has an odd backslash run; a row break has an even one."""
    return re.sub(r'(\\+)\|', lambda m: m.group(1)[:-1]+r'\Vert ' if len(m.group(1))%2 else m.group(), source)


def tex_single_line(source):
    # TeX discards an unescaped percent and the rest of its physical line.
    out=[]
    index=0
    while index<len(source):
        if source[index]=='%' and not escaped(source,index):
            end=source.find('\n',index)
            if end>=0 and re.search(r'(?<!\\)(?:\\\\)*\\[A-Za-z]+$',''.join(out)) and re.match(r'[A-Za-z]',source[end+1:]):
                out.append(' ')
            index=len(source) if end<0 else end+1
        else:
            out.append(' ' if source[index] in '\r\n' else source[index])
            index+=1
    return ''.join(out)



def inline_text(value):
    """Adapt science for headings/tables, where physical display rows cannot fit."""
    out=[]
    for kind,body,block in segments(render_chat(str(value))[0]):
        if kind=='math':
            out.append('$'+(r'\displaystyle ' if block else '')+tex_single_line(body).strip()+'$')
        else:
            out.append(body.replace('\r',' ').replace('\n',' '))
    return ''.join(out)


def table_cell(value):
    out=[]
    for kind,body,block in segments(inline_text(value)):
        if kind=='math':
            # Use TeX commands for literal bars so Markdown's table escape
            # cannot be reinterpreted as a norm on a subsequent adaptation.
            body=re.sub(r'(\\*)\|', lambda m: m.group(1)+r'\vert ', body)
            out.append('$'+trim_math_end(body)+'$')
        else:
            out.append(re.sub(r'(\\*)\|', lambda m: m.group(1)+('\\' if len(m.group(1))%2==0 else '')+'|', body))
    return ''.join(out)


def main():
    try:
        sys.stdout.reconfigure(encoding="utf-8")
    except (AttributeError, ValueError):
        pass
    parser = argparse.ArgumentParser(description=__doc__)
    group = parser.add_mutually_exclusive_group(required=True)
    group.add_argument('--text')
    group.add_argument('--input', type=Path)
    parser.add_argument('--target', choices=['chat', 'math-chat', 'obsidian', 'anki', 'html'], default='chat')
    parser.add_argument('--math-support', choices=['latex','plain','unknown','unsupported'], default='latex', help='客户端能力元信息；教学强制 LaTeX，不允许 Unicode 回退')
    parser.add_argument('--delimiters', choices=['bracket','dollar'], default='dollar', help='latex聊天约定的数学定界符族')
    parser.add_argument('--format', choices=['latex'], default='latex', help='教学强制 LaTeX，包含聊天中的单独数学符号和化学符号')
    parser.add_argument('--mhchem', action='store_true', help='仅在已知客户端具备mhchem时保留ce命令')
    parser.add_argument('--json', action='store_true')
    parser.add_argument('--source', action='store_true', help='明确请求原始源码；不适配、不解除代码包装')
    args = parser.parse_args()
    source = args.text if args.text is not None else args.input.read_text(encoding='utf-8')
    if args.source:
        rendered,warnings=source,[]
    elif args.target in ('chat','math-chat'):
        rendered,warnings=render_chat(source,args.math_support,args.delimiters,args.mhchem,args.format)
    else:
        rendered,warnings=adapt(source,args.target)
    if not args.source and args.target in ('anki', 'html'):
        rendered = html_text(source, mathjax=args.target == 'anki')
    print(json.dumps({'text': rendered, 'warnings': warnings}, ensure_ascii=False) if args.json else rendered)
    if not args.json:
        for warning in warnings:
            print('warning: '+warning,file=sys.stderr)
    return 0

if __name__ == '__main__':
    raise SystemExit(main())
