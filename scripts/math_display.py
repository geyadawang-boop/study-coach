"""Bounded TeX presentation tree shared by visible text and offline MathML.

No evaluation or simplification: row order, bounds and derivative orders stay
as supplied. Unsupported syntax raises rather than partially rewriting it.
"""
from dataclasses import dataclass
import html
import re

class MathSyntax(ValueError):
    pass

def parts(node):
    return [child for child in node.children if not (child.kind=='literal' and not child.value.strip())] if node.kind=='row' else [node]


def grouped_base(node):
    """A script on a product/sum/already-scripted group needs visible fences."""
    if node.kind=='row':
        values=parts(node)
        if len(values)==1:
            return grouped_base(values[0])
        if len(values)<2:
            return False
        # Respect an author-written pair enclosing the whole base.
        if values[0]==Node('literal','(') and values[-1]==Node('literal',')'):
            level=0
            for index,value in enumerate(values):
                if value==Node('literal','('): level+=1
                elif value==Node('literal',')'): level-=1
                if level==0 and index<len(values)-1:
                    return True
            return False
        return True
    return node.kind=='scripts'


def fraction_text(node):
    """Only compress genuinely atomic factors or explicit differential notation."""
    a,b=(child.plain().strip() for child in node.children)
    a,b=a.replace(' ',''),b.replace(' ','')
    atom=lambda value: bool(re.fullmatch(r'(?:[0-9]+|[A-Za-zα-ωΑ-Ω])(?:[²³⁴⁵⁶⁷⁸⁹])?',value))
    ordinary=bool(re.fullmatch(r'd[²³⁴⁵⁶⁷⁸⁹]?[A-Za-z]',a)) and bool(re.fullmatch(r'd[A-Za-z][²³⁴⁵⁶⁷⁸⁹]?',b))
    partial=bool(re.fullmatch(r'∂[²³⁴⁵⁶⁷⁸⁹]?[A-Za-z]?',a)) and bool(re.fullmatch(r'∂[A-Za-z][²³⁴⁵⁶⁷⁸⁹]?',b))
    if (atom(a) and atom(b)) or ordinary or partial:
        return a+'/'+b
    if re.fullmatch(r'∂[²³⁴⁵⁶⁷⁸⁹]?[A-Za-z]?',a) and re.fullmatch(r'(?:∂[A-Za-z][²³⁴⁵⁶⁷⁸⁹]?)+',b):
        denominator=' '.join(re.findall(r'∂[A-Za-z][²³⁴⁵⁶⁷⁸⁹]?',b))
        return a+'/('+denominator+')'
    numerator=a if atom(a) else '('+a+')'
    denominator=b if atom(b) else '('+b+')'
    return numerator+'/'+denominator


@dataclass
class Node:
    kind: str
    value: str = ''
    children: tuple = ()

    def plain(self):
        from scientific_text import SUPERSCRIPT, SUBSCRIPT
        if self.kind == 'row':
            return ''.join(child.plain() for child in self.children)
        if self.kind=='fenced':
            left,body,right=self.children
            return left.plain()+body.plain()+right.plain()
        if self.kind in ('literal', 'text'):
            return self.value
        if self.kind == 'frac':
            return '((' + self.children[0].plain() + ')/(' + self.children[1].plain() + '))'
        if self.kind == 'sqrt':
            return ('root[' + self.value + ']' if self.value else '√') + '(' + self.children[0].plain() + ')'
        if self.kind == 'style':
            if self.value in ('mathrm','textit'):
                return self.children[0].plain()
            if self.value=='mathbb' and self.children[0].plain() in 'RNZQC':
                return dict(zip('RNZQC','ℝℕℤℚℂ'))[self.children[0].plain()]
            return self.value + '(' + self.children[0].plain() + ')'
        if self.kind == 'scripts':
            base, lower, upper = self.children
            text = base.plain()
            if grouped_base(base):
                text='('+text+')'
            if base.kind == 'literal' and base.value in {'∫','∬','∭','∮','∑','∏','lim'}:
                bounds = lower.plain() if lower else ''
                if upper:
                    bounds += ' → ' + upper.plain() if base.value in {'∫','∬','∭','∮'} else ' … ' + upper.plain()
                if base.value=='lim':
                    return 'lim(' + bounds + ')'
                if base.value in {'∫','∬','∭','∮'}:
                    for arg, table, marker in [(lower,SUBSCRIPT,'_'),(upper,SUPERSCRIPT,'^')]:
                        if arg:
                            value=arg.plain()
                            text += value.translate(table) if value and all(ord(ch) in table for ch in value) else marker+'('+value+')'
                    return text
                return text + '_(' + (lower.plain() if lower else '') + ')' + ('^(' + upper.plain() + ')' if upper else '')
            for arg, table, marker in [(lower,SUBSCRIPT,'_'),(upper,SUPERSCRIPT,'^')]:
                if arg:
                    value = arg.plain()
                    text += value.translate(table) if value and all(ord(ch) in table for ch in value) else marker + '(' + value + ')'
            return text
        if self.kind in ('matrix', 'det', 'normmatrix', 'cases'):
            rows = [[cell.plain() for cell in row] for row in self.children]
            if self.kind == 'cases':
                return 'cases{ ' + '; '.join(value + '，条件：' + condition for value,condition in rows) + ' }'
            name = {'matrix':'matrix','det':'det','normmatrix':'norm'}[self.kind]
            return name + '([' + '; '.join('[' + ', '.join(row) + ']' for row in rows) + '])'
        raise MathSyntax('unknown tree node')

    def mathml(self):
        esc = lambda value: html.escape(value, quote=True)
        if self.kind == 'row':
            return '<mrow>' + ''.join(child.mathml() for child in self.children) + '</mrow>'
        if self.kind=='fenced':
            left,body,right=self.children
            fence=lambda value,form: '<mo fence="true" stretchy="true" symmetric="true" form="'+form+'">'+esc(value)+'</mo>' if value else ''
            return '<mrow>'+fence(left.value,'prefix')+body.mathml()+fence(right.value,'postfix')+'</mrow>'
        if self.kind in ('literal','text'):
            value = self.value
            if not value:
                return '<mrow></mrow>'
            tag = 'mtext' if self.kind == 'text' or value.isspace() else ('mn' if value.isdigit() else ('mi' if value.isalpha() else 'mo'))
            return '<' + tag + '>' + esc('−' if value=='-' else value) + '</' + tag + '>'
        if self.kind == 'frac':
            return '<mfrac>' + ''.join(child.mathml() for child in self.children) + '</mfrac>'
        if self.kind == 'sqrt':
            inner = self.children[0].mathml()
            return '<mroot>' + inner + '<mn>' + esc(self.value) + '</mn></mroot>' if self.value else '<msqrt>' + inner + '</msqrt>'
        if self.kind == 'style':
            variant = {'mathbf':'bold','boldsymbol':'bold-italic','mathbb':'double-struck','mathcal':'script','mathrm':'normal','textit':'italic'}.get(self.value)
            if variant:
                inner=self.children[0].mathml().replace('<mi>', '<mi mathvariant="'+variant+'">')
                return '<mstyle mathvariant="' + variant + '">' + inner + '</mstyle>'
            mark = {'vec':'→','hat':'^','bar':'¯','overline':'¯','underline':'_'}.get(self.value)
            if mark:
                tag='munder' if self.value=='underline' else 'mover'
                return '<'+tag+'>' + self.children[0].mathml() + '<mo>' + mark + '</mo></'+tag+'>'
            raise MathSyntax('unsupported style')
        if self.kind == 'scripts':
            base, lower, upper = self.children
            limit = base.kind == 'literal' and base.value in {'∑','∏','lim'}
            tag = ('munderover' if limit else 'msubsup') if lower and upper else (('munder' if limit else 'msub') if lower else ('mover' if limit else 'msup'))
            base_html=base.mathml()
            if grouped_base(base):
                base_html='<mrow><mo>(</mo>'+base_html+'<mo>)</mo></mrow>'
            return '<' + tag + '>' + base_html + (lower.mathml() if lower else '') + (upper.mathml() if upper else '') + '</' + tag + '>'
        if self.kind in ('matrix','det','normmatrix','cases'):
            table = '<mtable>' + ''.join('<mtr>' + ''.join('<mtd>' + cell.mathml() + '</mtd>' for cell in row) + '</mtr>' for row in self.children) + '</mtable>'
            if self.kind in ('det','normmatrix'):
                # MathML stretchy bars depend on the platform math font. CSS
                # borders on the actual table cover every row even in fallback
                # Windows fonts, while aria-label retains det/norm semantics.
                rule='1.5px solid currentColor' if self.kind=='det' else '3px double currentColor'
                table=table.replace('<mtable>', '<mtable data-fenced="'+self.kind+'" style="border-left:'+rule+';border-right:'+rule+';padding:0 .15em">',1)
                return '<mrow>'+table+'</mrow>'
            if self.kind=='det':
                left,right='|','|'
            elif self.kind=='normmatrix':
                left,right='‖','‖'
            elif self.kind=='cases':
                left,right='{',''
            else:
                left,right={'pmatrix':('(',')'),'bmatrix':('[',']'),'matrix':('','')}.get(self.value,('[',']'))
            return '<mrow>' + ('<mo fence="true" stretchy="true" symmetric="true">'+esc(left)+'</mo>' if left else '') + table + ('<mo fence="true" stretchy="true" symmetric="true">'+esc(right)+'</mo>' if right else '') + '</mrow>'
        raise MathSyntax('unknown tree node')


def teaching(node):
    if node.kind=='row':
        parts=[child for child in node.children if not (child.kind=='literal' and not child.value.strip())]
        if len(parts)==1 and parts[0].kind=='frac':
            return fraction_text(parts[0])
        out=[]
        for index,child in enumerate(node.children):
            previous=[value for value in node.children[:index] if not (value.kind=='literal' and not value.value.strip())]
            if child.kind=='frac' and previous and previous[-1]==Node('literal','='):
                out.append(teaching(Node('row',children=(child,))))
            else:
                out.append(teaching(child))
        return ''.join(out)
    if node.kind in ('matrix','det','normmatrix','cases'):
        rows=[[cell.plain() for cell in row] for row in node.children]
        widths=[max(len(row[col]) for row in rows) for col in range(len(rows[0]))]
        content=['  '.join(value.ljust(widths[col]) for col,value in enumerate(row)) for row in rows]
        if node.kind=='cases':
            return '\n'.join(('⎧' if i==0 else ('⎩' if i==len(rows)-1 else '⎨'))+' '+line for i,line in enumerate(content))
        if node.kind=='det':
            return '\n'.join('│'+line+'│' for line in content)
        if node.kind=='normmatrix':
            return '\n'.join('‖'+line+'‖' for line in content)
        if node.value=='matrix':
            return '\n'.join(content)
        if len(rows)==1:
            left,right=('(',')') if node.value=='pmatrix' else ('[',']')
            return left+content[0]+right
        symbols=('⎛','⎜','⎝','⎞','⎟','⎠') if node.value=='pmatrix' else ('⎡','⎢','⎣','⎤','⎥','⎦')
        return '\n'.join(symbols[0 if i==0 else (2 if i==len(rows)-1 else 1)]+line+symbols[3 if i==0 else (5 if i==len(rows)-1 else 4)] for i,line in enumerate(content))
    return '−' if node==Node('literal','-') else node.plain()


class Parser:
    def __init__(self, source, offset=0, edits=None):
        self.source, self.pos = source, 0
        self.offset=offset
        self.edits=[] if edits is None else edits
        self.depth = 0

    def whitespace(self):
        while self.pos < len(self.source) and self.source[self.pos].isspace():
            self.pos += 1

    def raw_group(self):
        self.whitespace()
        if self.pos >= len(self.source) or self.source[self.pos] != '{':
            raise MathSyntax('expected braced argument')
        start = self.pos = self.pos + 1
        depth = 1
        while self.pos < len(self.source):
            ch = self.source[self.pos]
            if ch == '\\':
                self.pos += 2
                continue
            depth += (ch == '{') - (ch == '}')
            if depth == 0:
                text = self.source[start:self.pos]
                self.pos += 1
                return text
            self.pos += 1
        raise MathSyntax('unclosed argument')

    def group(self):
        self.whitespace()
        start=self.pos
        source = self.raw_group()
        return Parser(source,self.offset+start+1,self.edits).sequence()

    def argument(self):
        self.whitespace()
        if self.pos >= len(self.source):
            raise MathSyntax('missing argument')
        return self.group() if self.source[self.pos] == '{' else self.atom()

    def environment(self, name):
        allowed = {'matrix','pmatrix','bmatrix','vmatrix','Vmatrix','cases'}
        if name not in allowed:
            raise MathSyntax('unsupported environment ' + name)
        ending = r'\end{' + name + '}'
        rows, row = [], []
        while True:
            value = self.sequence(('&', r'\\', ending))
            row.append(value)
            if self.source.startswith(ending, self.pos):
                self.pos += len(ending)
                if not (len(row)==1 and not row[0].plain().strip()) or not rows:
                    rows.append(tuple(row))
                break
            if self.source.startswith('&',self.pos):
                self.pos += 1
            elif self.source.startswith(r'\\',self.pos):
                self.pos += 2
                rows.append(tuple(row))
                row = []
            else:
                raise MathSyntax('unclosed environment ' + name)
            if len(rows) > 6 or len(row) > 6:
                raise MathSyntax('matrix exceeds supported 6 by 6 display size')
        widths = {len(row) for row in rows}
        if len(widths) != 1 or not rows or len(rows) > 6 or max(widths) > 6:
            raise MathSyntax('matrix rows have different column counts')
        kind = {'vmatrix':'det','Vmatrix':'normmatrix','cases':'cases'}.get(name,'matrix')
        if kind=='det' and len(rows) != len(rows[0]):
            raise MathSyntax('determinant must be square')
        if kind=='cases' and widths != {2}:
            raise MathSyntax('cases needs value and condition columns')
        return Node(kind, value=name, children=tuple(rows))

    def atom(self):
        from scientific_text import SYMBOLS, chemistry_text, Unsupported
        if self.pos >= len(self.source):
            raise MathSyntax('missing atom')
        ch = self.source[self.pos]
        self.pos += 1
        if ch == '{':
            self.pos -= 1
            return self.group()
        if ch == '}':
            raise MathSyntax('unmatched group')
        if ch in '^_':
            raise MathSyntax('script without a base')
        if ch != '\\':
            return Node('literal', '′' if ch=="'" else ch)
        match = re.match(r'[A-Za-z]+|.', self.source[self.pos:])
        if not match:
            raise MathSyntax('trailing backslash')
        command = match.group()
        self.pos += len(command)
        if command in ('frac','dfrac','tfrac'):
            return Node('frac',children=(self.argument(),self.argument()))
        if command == 'sqrt':
            self.whitespace()
            index = ''
            if self.pos < len(self.source) and self.source[self.pos]=='[':
                end = self.source.find(']',self.pos)
                if end<0:
                    raise MathSyntax('unclosed root index')
                index = self.source[self.pos+1:end]
                if not index.isdigit():
                    raise MathSyntax('unsupported root index')
                self.pos=end+1
            return Node('sqrt',index,(self.argument(),))
        if command=='begin':
            return self.environment(self.raw_group())
        if command=='end':
            raise MathSyntax('unmatched environment end')
        if command in ('left','right'):
            self.whitespace()
            if self.pos < len(self.source) and self.source[self.pos]=='.':
                self.pos+=1
                return Node(command,'')
            delimiter=self.atom()
            if delimiter.kind!='literal' or delimiter.value not in '()[]{}|‖⟨⟩':
                raise MathSyntax('unsupported delimiter')
            return Node(command,delimiter.value)
        if command in ('text','operatorname'):
            raw = self.raw_group()
            if '\\' in raw:
                raise MathSyntax('unsupported text macro')
            return Node('text',raw)
        if command=='ce':
            raw = self.raw_group()
            if '\\' in raw:
                raise MathSyntax('unsupported chemistry macro')
            try:
                return Node('text',chemistry_text(raw))
            except Unsupported as exc:
                raise MathSyntax(str(exc)) from exc
        if command in ('mathbf','boldsymbol','mathrm','mathbb','mathcal','vec','bar','hat','overline','underline','textit'):
            return Node('style',command,(self.argument(),))
        extra={'det':'det', 'iint':'∬','iiint':'∭','oint':'∮','arcsin':'arcsin','arccos':'arccos','arctan':'arctan','sinh':'sinh','cosh':'cosh','tanh':'tanh'}
        if command in extra or command in SYMBOLS:
            return Node('literal',extra.get(command,SYMBOLS.get(command)))
        if command in (',',';','!',' ','quad','qquad','limits','nolimits','displaystyle','textstyle'):
            return Node('literal',' ' if command not in ('limits','nolimits','displaystyle','textstyle') else '')
        if command=='|':
            return Node('literal','‖')
        if command in ('{','}','%','$','#','&','_'):
            return Node('literal',command)
        raise MathSyntax('unsupported macro \\' + command)

    def sequence(self, stops=()):
        values=[]
        while self.pos<len(self.source) and not any(self.source.startswith(stop,self.pos) for stop in stops):
            if self.source[self.pos]=='%':
                end=self.source.find('\n',self.pos)
                self.pos=len(self.source) if end<0 else end+1
                continue
            base_start=self.pos
            base=self.atom()
            base_end=self.pos
            lower=upper=None
            # TeX ignores spaces before scripts. Do not consume prose spaces
            # unless a script follows, to retain readable differential spacing.
            while True:
                saved=self.pos
                self.whitespace()
                modifier=re.match(r'\\(?:limits|nolimits)(?![A-Za-z])',self.source[self.pos:])
                if modifier:
                    self.pos+=len(modifier.group())
                    continue
                if self.pos<len(self.source) and self.source[self.pos] in '^_':
                    kind=self.source[self.pos]
                    self.pos+=1
                    arg=self.argument()
                    if (kind=='_' and lower is not None) or (kind=='^' and upper is not None):
                        raise MathSyntax('duplicate script')
                    if kind=='_': lower=arg
                    else: upper=arg
                else:
                    self.pos=saved
                    break
            if (lower is not None or upper is not None) and grouped_base(base) and self.source[base_start:base_end].startswith('{') and self.source[base_end-1:base_end]=='}':
                # Insert visible fences only inside this exact original group.
                # Never reserialize neighboring derivatives/operators/bounds.
                self.edits.extend([(self.offset+base_start+1,'('),(self.offset+base_end-1,')')])
            values.append(Node('scripts',children=(base,lower,upper)) if lower is not None or upper is not None else base)
        # Keep an evaluation fence and its bounds attached to the entire body,
        # not to a bare vertical-bar glyph. Explicit parentheses are preserved.
        stack=[]
        index=0
        while index<len(values):
            value=values[index]
            closing=value.children[0] if value.kind=='scripts' else value
            if value.kind=='left':
                stack.append(index)
            elif closing.kind=='right':
                if not stack:
                    raise MathSyntax('unmatched right delimiter')
                start=stack.pop()
                opening=values[start]
                body=Node('row',children=tuple(values[start+1:index]))
                body_parts=parts(body)
                if opening.value=='|' and closing.value=='|' and len(body_parts)==1 and body_parts[0].kind=='matrix' and body_parts[0].value=='matrix':
                    matrix=body_parts[0]
                    if len(matrix.children)!=len(matrix.children[0]):
                        raise MathSyntax('determinant must be square')
                    fenced=Node('det','vmatrix',matrix.children)
                else:
                    fenced=Node('fenced',children=(Node('literal',opening.value),body,Node('literal',closing.value)))
                if value.kind=='scripts':
                    fenced=Node('scripts',children=(fenced,value.children[1],value.children[2]))
                values[start:index+1]=[fenced]
                index=start
            index+=1
        if stack:
            raise MathSyntax('unmatched left delimiter')
        # Recognize fenced matrix determinants anywhere in a longer equation.
        index=0
        while index<len(values):
            if values[index] != Node('literal','|'):
                index+=1
                continue
            following=[i for i in range(index+1,len(values)) if not (values[i].kind=='literal' and not values[i].value.strip())]
            if len(following)>=2:
                middle,last=following[:2]
                matrix=values[middle]
                if matrix.kind=='matrix' and values[last]==Node('literal','|'):
                    if len(matrix.children)!=len(matrix.children[0]):
                        raise MathSyntax('determinant must be square')
                    values[index:last+1]=[Node('det','vmatrix',matrix.children)]
            index+=1
        return Node('row',children=tuple(values))


def parse(source, edits=None):
    if len(source)>20000:
        raise MathSyntax('formula exceeds display size limit')
    parser=Parser(source,edits=edits)
    try:
        return parser.sequence()
    except RecursionError:
        raise MathSyntax('formula nesting exceeds display limit') from None


def mathml(source, display=False):
    node=parse(source)
    return '<math xmlns="http://www.w3.org/1998/Math/MathML" style="font-family: &quot;Cambria Math&quot;, &quot;STIX Two Math&quot;, math" display="' + ('block' if display else 'inline') + '" aria-label="' + html.escape(node.plain(),quote=True) + '">' + node.mathml() + '</math>'
