#!/usr/bin/env python3
"""Conservative scientific display adapters; source records are never rewritten.

Only explicit $, $$, \\( \\), \\[ \\] math spans are adapted. Code, money,
ordinary Unicode and unknown notation remain literal. No TeX is executed.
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
    # A dot before an integer water-of-crystallization term is an adduct
    # separator only after a chemical formula, never in 0.5H2O coefficients.
    hydrate=re.search(r'\.(?=[1-9][0-9]*H2O(?=\s|$|[+]))',raw)
    if hydrate and re.search(r'[A-Z]',raw[:hydrate.start()]):
        raw=raw[:hydrate.start()]+'·'+raw[hydrate.end():]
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
    """Return display text plus warnings; unknown formula source stays visible."""
    if target=='math-chat':
        return render_chat(text)
    out, warnings = [], []
    for kind, value, block in segments(str(text)):
        if kind != 'math':
            if kind=='code' and '\n' not in value and value.startswith('`'):
                inner=value.strip('`').strip()
                parts=list(segments(inner))
                if len(parts)==1 and parts[0][0]=='math':
                    visible, problem=readable_math(parts[0][1])
                    if problem is None:
                        out.append(chat_formula(parts[0][1]) if target=='chat' else adapt(inner,target)[0])
                        continue
            out.append(value)
            continue
        plain, warning = readable_math(value)
        if warning:
            warnings.append(warning)
        # mhchem is optional in MathJax hosts. Its readable fallback is portable.
        native = native_math(value)
        value = normalized_math_source(value)
        value = value.replace('\\|', r'\Vert ')
        if target == 'obsidian' and native:
            out.append(('$$\n' + value + '\n$$') if block else '$' + value + '$')
        elif target == 'anki' and native:
            out.append(('\\[' + value.replace('\n', ' ') + '\\]') if block else '\\(' + value + '\\)')
        else:
            out.append(chat_formula(value) if target=='chat' and warning is None else (re.sub(r'([\\`*_])', r'\\\1', plain) if target in ('chat','obsidian') else plain))
    return ''.join(out), warnings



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
                    visible=chemistry_text(raw)
                except Unsupported as exc:
                    return None, [str(exc)]
                visible=re.sub(r'([{}%$#&_])',r'\\\1',visible)
                out.append(r'\text{'+visible+'}')
                index=end
                continue
        out.append(source[index])
        index+=1
    return ''.join(out),warnings


def render_chat(text, math_support='latex', delimiters='bracket', mhchem=False):
    """Capability-driven teaching output; old target=chat remains plain text.

    latex means the client is known to render the selected delimiter family,
    or the user explicitly requested it. Unknown never silently asserts support.
    """
    if math_support not in ('latex','plain','unknown'):
        raise ValueError('math_support must be latex, plain or unknown')
    if delimiters not in ('bracket','dollar'):
        raise ValueError('delimiters must be bracket or dollar')
    if math_support!='latex':
        result,warnings=adapt(text,'chat')
        if math_support=='unknown':
            warnings.insert(0,'客户端数学能力未知，本次使用可读文本；支持原生数学或用户要求 LaTeX 时设置 --math-support latex，已知纯文本时设置 plain。')
        return result,warnings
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
                    result,notices=render_chat(inner,'latex',delimiters,mhchem)
                    (put_display if pieces[0][2] else put)(result)
                    warnings.extend(notices)
                    continue
            put(value)
            continue
        original=value
        value=normalized_math_source(value)
        value,notices=portable_chemistry(value,mhchem)
        warnings.extend(notices)
        if value is None:
            put('公式需核对：'+re.sub(r'([\\`*_])',r'\\\1',original))
            continue
        if delimiters=='dollar':
            (put_display if block else put)('$$\n'+value.strip()+'\n$$' if block else '$'+value+'$')
        else:
            (put_display if block else put)('\\[\n'+value.strip()+'\n\\]' if block else '\\('+value+'\\)')
    return ''.join(out),warnings

def html_text(text, mathjax=False):
    """One visible result: browser-native MathML offline, MathJax on Anki."""
    out = []
    for kind, value, block in segments(str(text)):
        if kind != 'math':
            if kind=='code' and '\n' not in value and value.startswith('`'):
                inner=value.strip('`').strip()
                parts=list(segments(inner))
                if len(parts)==1 and parts[0][0]=='math' and readable_math(parts[0][1])[1] is None:
                    out.append(html_text(inner,mathjax))
                    continue
            safe = html.escape(value, quote=False).replace('\n', '<br>')
            if kind == 'text':
                safe = re.sub(r'(?<![\w*])\*([^*\n]+)\*(?![\w*])', r'<em>\1</em>', safe)
            out.append('<code>' + safe + '</code>' if kind == 'code' else safe)
            continue
        plain, warning = readable_math(value)
        safe = html.escape(plain, quote=False).replace('\n', '<br>')
        if mathjax and native_math(value):
            tex = ('\\[' if block else '\\(') + normalized_math_source(value).replace('\\|', r'\Vert ').replace('\n', ' ') + ('\\]' if block else '\\)')
            out.append(html.escape(tex, quote=False))
        else:
            from math_display import mathml, MathSyntax
            try:
                out.append(mathml(value, block))
            except MathSyntax:
                out.append('<span class="science-fallback">' + safe + '</span>')
    return ''.join(out)


def table_cell(value):
    return str(value).replace('\\|', '|').replace('|', '\\|').replace('\r', ' ').replace('\n', ' ')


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
    parser.add_argument('--math-support', choices=['latex','plain','unknown'], default='latex', help='math-chat客户端能力；latex也表示用户明确要求LaTeX')
    parser.add_argument('--delimiters', choices=['bracket','dollar'], default='bracket', help='latex聊天约定的数学定界符族')
    parser.add_argument('--mhchem', action='store_true', help='仅在已知客户端具备mhchem时保留ce命令')
    parser.add_argument('--json', action='store_true')
    parser.add_argument('--source', action='store_true', help='明确请求原始源码；不适配、不解除代码包装')
    args = parser.parse_args()
    source = args.text if args.text is not None else args.input.read_text(encoding='utf-8')
    if args.source:
        rendered,warnings=source,[]
    elif args.target=='math-chat':
        rendered,warnings=render_chat(source,args.math_support,args.delimiters,args.mhchem)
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
