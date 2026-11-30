"""Shared review timestamps, UTC ordering and inclusive local-day cutoffs."""
from datetime import date, datetime, time, timedelta, timezone
import os
import sys
import re
_ZONE = None

def zone():
    global _ZONE
    if _ZONE is None:
        name = os.environ.get("STUDY_COACH_TZ", "").strip()
        if name:
            from zoneinfo import ZoneInfo
            try:
                _ZONE = ZoneInfo(name)
            except Exception:
                print(f"STUDY_COACH_TZ 不是合法时区：{name}", file=sys.stderr)
                raise SystemExit(2)
        else:
            _ZONE = datetime.now().astimezone().tzinfo or timezone.utc
    return _ZONE

def review_time(value):
    try:
        text = str(value)
        parsed = datetime.combine(date.fromisoformat(text), time(9), tzinfo=zone()) if len(text) == 10 else datetime.fromisoformat(text)
        return parsed.replace(tzinfo=zone()) if parsed.tzinfo is None else parsed
    except (ValueError, TypeError):
        return None

def review_order(row):
    when = review_time(row.get("ts"))
    match = re.match(r"^REV-(\d{4,})$", str(row.get("id") or ""))
    return (when.astimezone(timezone.utc) if when else datetime.max.replace(tzinfo=timezone.utc),
            int(match.group(1)) if match else 0, str(row.get("id") or ""))

def on_or_before(row, day):
    when = review_time(row.get("ts"))
    end = datetime.combine(day + timedelta(days=1), time.min, tzinfo=zone())
    return when is not None and when < end

def persisted_due(row, fallback):
    """Keep legacy calendar dates without inventing 09:00 for minute intervals."""
    raw = row.get("due_at") or row.get("due")
    if not raw:
        return fallback
    if len(str(raw)) == 10:
        try:
            day = date.fromisoformat(str(raw))
        except ValueError:
            return fallback
        local = fallback.astimezone(zone())
        return local.replace(year=day.year, month=day.month, day=day.day)
    return review_time(raw) or fallback
