"""Shared read-only eligibility for recall queues, digests and day snapshots.

Persisted due_at is authoritative. Legacy due dates become eligible on that
local calendar day. No FSRS replay, rescheduling or answer retrieval happens here.
"""
from datetime import date, datetime, time, timezone
import json
import re
from record_time import zone, review_time, review_order


def card_key(card_id):
    match = re.fullmatch('CARD-(\\d+)', card_id)
    return (int(match.group(1)), card_id) if match else (0, card_id)


def active_cards(cards):
    canonical = {
        str(card.get('id')): card
        for card in cards
        if isinstance(card, dict)
        and re.fullmatch(r'CARD-\d+', str(card.get('id', '')))
    }
    superseded = set()
    for card in canonical.values():
        replaces = card.get('supersedes', [])
        if isinstance(replaces, str):
            replaces = [replaces]
        if isinstance(replaces, list):
            superseded.update((value for value in replaces if isinstance(value, str)))
    retired = {key for key, card in canonical.items() if str(card.get('status', '')).strip().lower() == 'retired'}
    excluded = retired | superseded
    active = {key: card for key, card in canonical.items() if key not in excluded}
    return (active, {'retired': len(retired), 'superseded': len(superseded & canonical.keys())})


def valid_rating(row):
    value = row.get('rating')
    return type(value) is int and value in (1, 2, 3, 4) or (isinstance(value, str) and value in ('1', '2', '3', '4'))


def valid_history(rows, at, warnings=None):
    valid = []
    for row in rows:
        if not valid_rating(row):
            if warnings is not None:
                warnings.append(f"{row.get('id')} rating 不在整数 1–4，已跳过")
            continue
        when = review_time(row.get('ts'))
        if when is None:
            if warnings is not None:
                warnings.append(f"{row.get('id')} ts 无法解析，已跳过")
            continue
        if when <= at:
            valid.append(row)
    return sorted(valid, key=review_order)


def due_time(row):
    raw = row.get('due_at') if row.get('due_at') not in (None, '') else row.get('due')
    if raw in (None, ''):
        return None
    text = str(raw)
    if len(text) == 10:
        try:
            return datetime.combine(date.fromisoformat(text), time.min, tzinfo=zone())
        except ValueError:
            return None
    return review_time(raw)


def cutoff(value):
    if isinstance(value, datetime):
        return value.replace(tzinfo=zone()) if value.tzinfo is None else value
    return datetime.combine(value, time.max, tzinfo=zone())


def review_state(cards, reviews, at):
    """Classify active cards using latest valid past reviews, never file order."""
    at = cutoff(at)
    active, excluded = active_cards(cards)
    latest = {}
    future_history = set()
    invalid_history = set()
    invalid = orphan = 0
    for row in reviews:
        key = str(row.get('card_id', ''))
        if key not in active:
            orphan += 1
            continue
        when = review_time(row.get('ts'))
        if not valid_rating(row) or when is None:
            invalid += 1
            invalid_history.add(key)
            continue
        if when > at:
            future_history.add(key)
            continue
        order = (review_order(row), json.dumps(row, sort_keys=True, ensure_ascii=False))
        if key not in latest or order > latest[key][0]:
            latest[key] = (order, row)
    due = []
    future = []
    new = []
    undated = []
    for key in sorted(active, key=card_key):
        if key not in latest:
            if key in future_history or key in invalid_history:
                undated.append(key)
            else:
                new.append(key)
            continue
        when = due_time(latest[key][1])
        if when is None:
            undated.append(key)
        elif when <= at:
            due.append((when, key))
        else:
            future.append((when, key))
    due.sort(key=lambda item: (item[0].astimezone(timezone.utc), card_key(item[1])))
    future.sort(key=lambda item: (item[0].astimezone(timezone.utc), card_key(item[1])))
    return {
        'at': at,
        'active': active,
        'latest': {key: value[1] for key, value in latest.items()},
        'due': due, 'future': future, 'new': new, 'undated': undated,
        'excluded': {
            **excluded,
            'invalid_reviews': invalid,
            'inactive_or_orphan_reviews': orphan,
        },
    }


def build_queue(cards, reviews, at, limit=10, new_limit=2, only=None):
    """Return only selected front prompts and counts; never copy answer fields."""
    if limit < 0 or new_limit < 0:
        raise ValueError('limit 与 new_limit 不能小于 0')
    state = review_state(cards, reviews, at)
    allowed = set(only) if only is not None else set(state['active'])
    due = [item for item in state['due'] if item[1] in allowed]
    new = [key for key in state['new'] if key in allowed]
    selected_due = due[:limit]
    selected_new = new[:min(new_limit, max(0, limit - len(selected_due)))]
    from export_cards import prompt_for
    from scientific_text import render_chat
    items = []
    selected = [('due', key, when) for when, key in selected_due]
    selected += [('new', key, None) for key in selected_new]
    for kind, key, when in selected:
        card = state['active'][key]
        front = {
            field: card[field]
            for field in ('id', 'title', 'type')
            if isinstance(card.get(field), str)
        }
        signal = card.get('signal')
        if isinstance(signal, str):
            front['signal'] = signal
        elif isinstance(signal, list):
            front['signal'] = [value for value in signal if isinstance(value, str)]
        prompt = render_chat(prompt_for(front))[0]
        items.append({'card_id': key, 'kind': kind, 'prompt': prompt, 'due_at': when.isoformat() if when else None})
    counts = {
        'due': len(due),
        'new': len(new),
        'future': sum(key in allowed for _, key in state['future']),
        'undated': sum(key in allowed for key in state['undated']),
        'selected_due': len(selected_due),
        'selected_new': len(selected_new),
        'remaining_due': len(due) - len(selected_due),
        'remaining_new': len(new) - len(selected_new),
        **state['excluded'],
    }
    return {
        'mode': 'recall_queue', 'at': state['at'].isoformat(),
        'limit': limit, 'new_limit': new_limit,
        'items': items, 'counts': counts,
    }
