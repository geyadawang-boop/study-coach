#!/usr/bin/env python3
"""Suggest one prerequisite to check and a route back to the learning goal."""

import argparse
import json
import re
import sys
from collections import defaultdict
from datetime import datetime, timezone

from kb_location import LocationError, add_chat_argument, guard_boundary, resolve_library
from record_time import review_time
from review_queue import review_state
from review_schedule import load
from scientific_text import render_chat
from structure_map import TIERS, clean_name, find_cycles, merge_rows, parse_map


def signals(kb, rows, now):
    """Use explicit error concepts and card references, never a fuzzy title match."""
    warnings = []

    def read(name):
        records, skipped = load(guard_boundary(kb / 'records' / (name + '.jsonl'), kb))
        if skipped:
            warnings.append(f'{name} 有 {skipped} 条记录无法读取')
        return records

    errors = defaultdict(list)
    for row in read('errors'):
        if str(row.get('status', 'open')).lower() != 'open':
            continue
        key = str(row.get('id', ''))
        if not re.fullmatch(r'ERR-\d+', key):
            continue
        when = review_time(row.get('ts'))
        if when is None or when.astimezone(timezone.utc) > now:
            continue
        concept = str(row.get('concept') or '').strip()
        if concept in rows:
            errors[concept].append(key)

    state = review_state(read('cards'), read('reviews'), now)
    if state['excluded']['invalid_reviews']:
        warnings.append('已跳过时间或评分无效的复习记录')
    result = {}
    for name, row in rows.items():
        refs = row['evidence'] + ' ' + row['status']
        cards = dict.fromkeys(re.findall(r'(?<![A-Za-z0-9_-])CARD-\d+(?![A-Za-z0-9_-])', refs))
        weak = []
        for card in cards:
            review = state['latest'].get(card)
            if review and int(review['rating']) <= 2:
                item = {'card': card, 'rating': int(review['rating'])}
                scores = review.get('step_scores')
                if (isinstance(scores, list) and scores
                        and all(type(x) is int and 1 <= x <= 4 for x in scores)
                        and min(scores) == item['rating']):
                    item['step'] = scores.index(min(scores)) + 1
                weak.append(item)
        level = re.match(r'^L([0-3])(?!\d)', row['status'])
        has_reference = (any(key in state['active'] for key in cards) or
                         bool(re.search(r'(?:ERR|EVT|REV|LEC|DOC)-\d+', refs)))
        result[name] = {
            'level': int(level[1]) if level else None,
            'has_reference': has_reference,
            'errors': sorted(set(errors[name])),
            'low_reviews': weak,
        }
    return result, warnings


def action(info):
    if info['errors'] or info['low_reviews']:
        return 'locate'
    if info['level'] in (0, 1):
        return 'rebuild'
    if info['level'] is None or not info['has_reference']:
        return 'probe'
    return 'transfer'


def recommend(kb, target):
    path = guard_boundary(kb / '01-知识地图.md', kb)
    if not path.is_file():
        raise ValueError('缺少 01-知识地图.md，请先登记目标与直接前置')
    entries, duplicates = merge_rows(parse_map(path))
    rows = {row['name']: row for row in entries}
    if not rows:
        raise ValueError('知识地图为空，请先登记目标与直接前置')
    if target is not None and target not in rows:
        raise ValueError('知识地图中没有该目标，请核对知识点全名')
    info, warnings = signals(kb, rows, datetime.now(timezone.utc))

    def priority(name):
        item = info[name]
        # Prefer a recorded difficulty over a missing or self-reported level.
        return (not bool(item['errors'] or item['low_reviews']),
                TIERS.index(rows[name]['tier']), -len(item['errors']))

    if target is None:
        candidates = [name for name in rows if action(info[name]) != 'transfer']
        if not candidates:
            return {'state': 'no_gap', 'warnings': warnings,
                    'message': '现有记录没有指向明确缺口。请选择一个目标做无提示变式。'}
        target = min(candidates, key=priority)

    # Only validate the selected branch. A broken, unrelated chapter must not
    # prevent the learner from working on this one.
    graph = {}
    pending = [target]
    missing = set()
    while pending:
        name = pending.pop()
        if name in graph:
            continue
        if name not in rows:
            missing.add(name)
            continue
        graph[name] = rows[name]['prerequisites']
        pending.extend(graph[name])
    cycles = find_cycles(graph)
    ambiguous = sorted(set(duplicates).intersection(graph))
    if cycles or missing or ambiguous:
        return {'state': 'check_map', 'goal': target, 'missing': sorted(missing),
                'cycles': cycles, 'duplicates': ambiguous, 'warnings': warnings,
                'message': '先核对前置关系，暂不推断薄弱点。'}

    # Follow the first unresolved direct prerequisite at each level. The
    # roadmap is provisional: after each independent response reassess it.
    chain = [target]
    while True:
        options = [p for p in graph[chain[-1]] if action(info[p]) != 'transfer']
        if not options:
            break
        chain.append(min(options, key=priority))
    focus = chain[-1]
    evidence = info[focus]
    mode = action(evidence)
    prompts = {
        'locate': '请回想最近一次做「{}」的题。你最后能独立完成哪一步，接下来卡在哪里？',
        'rebuild': '先不看答案，用自己的话说说「{}」的第一步为什么这样做。',
        'probe': '先不翻笔记，举一个能用「{}」的例子，说说需要满足什么条件。',
        'transfer': '换一个没见过的情境，怎样判断还能不能用「{}」？',
    }
    question, notices = render_chat(prompts[mode].format(focus))
    return {'state': 'ready', 'goal': target, 'focus': focus,
            'path': list(reversed(chain)), 'action': mode, 'question': question,
            'evidence': evidence, 'goal_evidence': info[target],
            'warnings': warnings + notices}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    add_chat_argument(parser)
    parser.add_argument('--target', type=clean_name, help='知识地图中的目标全名，省略时按学习记录选取')
    parser.add_argument('--json', action='store_true')
    args = parser.parse_args()
    try:
        result = recommend(resolve_library(chat_id=args.chat_id), args.target)
    except (LocationError, ValueError, OSError, RuntimeError) as exc:
        print(str(exc), file=sys.stderr)
        return 2
    if args.json:
        print(json.dumps(result, ensure_ascii=False, indent=2))
    elif result['state'] == 'ready':
        print('建议顺序：' + ' → '.join(render_chat(n)[0] for n in result['path']))
        print(result['question'])
    else:
        print(result['message'])
        for key, label in [('missing', '未登记'), ('duplicates', '重复'), ('cycles', '循环')]:
            for item in result.get(key, []):
                print(label, render_chat(' → '.join(item) if isinstance(item, list) else item)[0])
    if not args.json:
        for warning in result['warnings']:
            print(warning, file=sys.stderr)
    return 1 if result['state'] == 'check_map' else 0


if __name__ == '__main__':
    raise SystemExit(main())
