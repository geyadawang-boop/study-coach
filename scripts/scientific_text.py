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
from pathlib import Path

SYMBOLS = dict(zip(
    'alpha beta gamma delta epsilon theta lambda mu nu xi pi rho sigma tau phi chi psi omega Gamma Delta Theta Lambda Xi Pi Sigma Phi Psi Omega'.split(),
    'α β γ δ ε θ λ μ ν ξ π ρ σ τ φ χ ψ ω Γ Δ Θ Λ Ξ Π Σ Φ Ψ Ω'.split()))
SYMBOLS.update(dict(zip(
    'le leq ge geq ne neq approx equiv infty times cdot pm mp to rightarrow leftarrow leftrightarrow rightleftharpoons in notin subset subseteq cup cap partial nabla forall exists'.split(),
    '≤ ≤ ≥ ≥ ≠ ≠ ≈ ≡ ∞ × · ± ∓ → → ← ↔ ⇌ ∈ ∉ ⊂ ⊆ ∪ ∩ ∂ ∇ ∀ ∃'.split())))
SYMBOLS.update({'prime': '′', 'circ': '°', 'sum': 'Σ', 'prod': 'Π', 'int': '∫',
                'sin': 'sin', 'cos': 'cos', 'tan': 'tan', 'log': 'log', 'ln': 'ln',
                'exp': 'exp', 'lim': 'lim', 'min': 'min', 'max': 'max',
                'langle': '⟨', 'rangle': '⟩', 'lvert': '|', 'rvert': '|',
                'vert': '|', 'Vert': '‖', 'mid': '|', 'ldots': '…', 'cdots': '⋯'})

SUPERSCRIPT = str.maketrans('0123456789+-=()in', '⁰¹²³⁴⁵⁶⁷⁸⁹⁺⁻⁼⁽⁾ⁱⁿ')
SUBSCRIPT = str.maketrans('0123456789+-=()aehijklmnoprstuvx', '₀₁₂₃₄₅₆₇₈₉₊₋₌₍₎ₐₑₕᵢⱼₖₗₘₙₒₚᵣₛₜᵤᵥₓ')

def chemistry_text(raw):
    # Only explicit mhchem context is interpreted; no global digit rewriting.
    if re.search(r'[A-Za-z]\d+[+-](?:$|\s)', raw):
        raise Unsupported('ambiguous chemistry charge; use explicit ^ charge')
    text = re.sub(r'\^(?:\{([0-9+-]+)\}|([0-9]*[+-]+|[0-9]+))',
                  lambda m: (m.group(1) or m.group(2)).translate(SUPERSCRIPT), raw)
    text = re.sub(r'_(?:\{([0-9]+)\}|([0-9]+))',
                  lambda m: (m.group(1) or m.group(2)).translate(SUBSCRIPT), text)
    text = re.sub(r'(?<=[A-Za-z)])\d+', lambda m: m.group().translate(SUBSCRIPT), text)
    text = re.sub(r'(?<=[A-Za-z])[+-](?=$|\s)', lambda m: m.group().translate(SUPERSCRIPT), text)
    return text.replace('<=>', '⇌').replace('<->', '↔').replace('->', '→').replace('<-', '←')

class Unsupported(ValueError):
    pass

class Reader:
    def __init__(self, text):
        self.text, self.pos = text, 0

    def group(self):
        while self.pos < len(self.text) and self.text[self.pos].isspace():
            self.pos += 1
        if self.pos >= len(self.text) or self.text[self.pos] != '{':
            raise Unsupported('expected braced argument')
        self.pos += 1
        value = self.read('}')
        if self.pos >= len(self.text):
            raise Unsupported('unclosed group')
        self.pos += 1
        return value

    def read(self, end=None):
        out = []
        while self.pos < len(self.text):
            ch = self.text[self.pos]
            if ch == end:
                break
            self.pos += 1
            if ch == '}':
                raise Unsupported('unmatched group')
            if ch == '{':
                self.pos -= 1
                out.append('(' + self.group() + ')')
            elif ch in '^_':
                while self.pos < len(self.text) and self.text[self.pos].isspace():
                    self.pos += 1
                if self.pos < len(self.text) and self.text[self.pos] == '{':
                    arg = self.group()
                elif self.pos < len(self.text) and self.text[self.pos] == '\\':
                    match = re.match(r'\\([A-Za-z]+)', self.text[self.pos:])
                    if match is None or match.group(1) not in SYMBOLS:
                        raise Unsupported('unsupported script macro')
                    arg = SYMBOLS[match.group(1)]
                    self.pos += len(match.group())
                elif self.pos < len(self.text):
                    arg = self.text[self.pos]
                    self.pos += 1
                else:
                    raise Unsupported('missing script argument')
                translation = SUPERSCRIPT if ch == '^' else SUBSCRIPT
                converted = arg.translate(translation)
                out.append(converted if all(ord(c) in translation for c in arg) else ch + '(' + arg + ')')
            elif ch == '\\':
                match = re.match(r'[A-Za-z]+|.', self.text[self.pos:])
                if match is None:
                    raise Unsupported('trailing backslash')
                cmd = match.group()
                self.pos += len(cmd)
                if cmd in SYMBOLS:
                    out.append(SYMBOLS[cmd])
                elif cmd in ('frac', 'dfrac', 'tfrac'):
                    a, b = self.group(), self.group()
                    out.append('((' + a + ')/(' + b + '))')
                elif cmd == 'sqrt':
                    index = ''
                    if self.pos < len(self.text) and self.text[self.pos] == '[':
                        stop = self.text.find(']', self.pos)
                        if stop < 0:
                            raise Unsupported('unclosed root index')
                        index = self.text[self.pos:stop + 1]
                        self.pos = stop + 1
                    out.append(('root' + index if index else 'sqrt') + '(' + self.group() + ')')
                elif cmd in ('mathrm', 'operatorname'):
                    out.append(self.group())
                elif cmd in ('mathbf', 'boldsymbol', 'vec', 'hat', 'bar', 'overline', 'underline', 'mathbb', 'mathcal'):
                    out.append(cmd + '(' + self.group() + ')')
                elif cmd in ('ce', 'text'):
                    # Preserve chemistry's own syntax, including charges/isotopes,
                    # instead of pretending that every ^ is a math exponent.
                    start = self.pos
                    depth = 0
                    if start >= len(self.text) or self.text[start] != '{':
                        raise Unsupported('expected chemistry argument')
                    for index in range(start, len(self.text)):
                        depth += (self.text[index] == '{') - (self.text[index] == '}')
                        if depth == 0:
                            raw = self.text[start + 1:index]
                            self.pos = index + 1
                            break
                    else:
                        raise Unsupported('unclosed chemistry argument')
                    if '\\' in raw:
                        raise Unsupported('complex chemistry macro')
                    out.append(chemistry_text(raw) if cmd == 'ce' else raw)
                elif cmd in ('left', 'right'):
                    if self.pos < len(self.text) and self.text[self.pos] == '.':
                        self.pos += 1
                    pass  # sizing only; following delimiter is preserved
                elif cmd in (',', ';', '!', ' ', 'quad', 'qquad'):
                    out.append(' ')
                elif cmd == '|':
                    out.append('‖')
                elif cmd in ('{', '}', '%', '$', '#', '&', '_'):
                    out.append(cmd)
                elif cmd == '\\':
                    out.append('; ')
                else:
                    raise Unsupported('unsupported macro \\' + cmd)
            else:
                out.append(ch)
        return ''.join(out)


def readable_math(source):
    try:
        reader = Reader(source)
        text = reader.read()
        return text, None
    except Unsupported as exc:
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


def code_literal(text):
    longest = max((len(m.group()) for m in re.finditer(r'`+', text)), default=0)
    ticks = '`' * max(1, longest + 1)
    return ticks + ' ' + text.replace('\n', ' ') + ' ' + ticks


NATIVE_EXTRA = {'begin', 'end', 'cr', 'hline'}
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
    return warning is None or warning.startswith('unsupported macro')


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


def adapt(text, target='chat'):
    """Return display text plus warnings; unknown formula source stays visible."""
    out, warnings = [], []
    for kind, value, block in segments(str(text)):
        if kind != 'math':
            out.append(value)
            continue
        plain, warning = readable_math(value)
        if warning:
            warnings.append(warning)
        # mhchem is optional in MathJax hosts. Its readable fallback is portable.
        native = native_math(value)
        value = value.replace('\\|', r'\Vert ')
        if target == 'obsidian' and native:
            out.append(('$$\n' + value + '\n$$') if block else '$' + value + '$')
        elif target == 'anki' and native:
            out.append(('\\[' + value.replace('\n', ' ') + '\\]') if block else '\\(' + value + '\\)')
        else:
            out.append(code_literal(plain) if target in ('chat', 'obsidian') else plain)
    return ''.join(out), warnings


def html_text(text, mathjax=False):
    """Safe offline HTML; Anki MathJax gets an always-visible readable fallback."""
    out = []
    for kind, value, block in segments(str(text)):
        if kind != 'math':
            safe = html.escape(value, quote=False).replace('\n', '<br>')
            if kind == 'text':
                safe = re.sub(r'(?<![\w*])\*([^*\n]+)\*(?![\w*])', r'<em>\1</em>', safe)
            out.append('<code>' + safe + '</code>' if kind == 'code' else safe)
            continue
        plain, warning = readable_math(value)
        safe = html.escape(plain, quote=False).replace('\n', '<br>')
        if mathjax and native_math(value):
            tex = ('\\[' if block else '\\(') + value.replace('\\|', r'\Vert ').replace('\n', ' ') + ('\\]' if block else '\\)')
            out.append(html.escape(tex, quote=False) + '<span class="science-fallback"> [可读：' + safe + ']</span>')
        else:
            out.append('<code class="science-fallback">' + safe + '</code>')
    return ''.join(out)


def table_cell(value):
    return str(value).replace('\\|', '|').replace('|', '\\|').replace('\r', ' ').replace('\n', ' ')


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    group = parser.add_mutually_exclusive_group(required=True)
    group.add_argument('--text')
    group.add_argument('--input', type=Path)
    parser.add_argument('--target', choices=['chat', 'obsidian', 'anki', 'html'], default='chat')
    parser.add_argument('--json', action='store_true')
    args = parser.parse_args()
    source = args.text if args.text is not None else args.input.read_text(encoding='utf-8')
    rendered, warnings = adapt(source, args.target)
    if args.target in ('anki', 'html'):
        rendered = html_text(source, mathjax=args.target == 'anki')
    print(json.dumps({'text': rendered, 'warnings': warnings}, ensure_ascii=False) if args.json else rendered)
    return 0

if __name__ == '__main__':
    raise SystemExit(main())
