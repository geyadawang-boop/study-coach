#!/usr/bin/env python3
"""Standalone source conversion utility; never a teaching or chat output target."""
import argparse
import json
import re
from scientific_text import segments, readable_math, chat_formula


def convert_unicode(text):
    out, warnings = [], []
    for kind, value, block in segments(str(text)):
        if kind != 'math':
            if kind=='code' and '\n' not in value and value.startswith('`'):
                inner=value.strip('`').strip()
                parts=list(segments(inner))
                if len(parts)==1 and parts[0][0]=='math':
                    visible, problem=readable_math(parts[0][1])
                    if problem is None:
                        out.append(chat_formula(parts[0][1]))
                        continue
            out.append(value)
            continue
        plain, warning = readable_math(value)
        if warning:
            warnings.append(warning)
        out.append(chat_formula(value) if warning is None else re.sub(r'([\\`*_])', r'\\\1', plain))
    return ''.join(out), warnings

def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--text',required=True)
    args=parser.parse_args()
    text,warnings=convert_unicode(args.text)
    print(json.dumps({'text':text,'warnings':warnings},ensure_ascii=False))

if __name__=='__main__':
    main()
