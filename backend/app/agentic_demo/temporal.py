"""Xếp hạng theo mốc hiệu lực, không coi ngày kết thúc thiếu là vô hạn."""
import os
import re
import unicodedata
from datetime import date, datetime
from zoneinfo import ZoneInfo

YEAR = re.compile(r"\bnăm\s+((?:19|20)\d{2})\b", re.IGNORECASE)
ISO = re.compile(r"\d{4}-\d{2}-\d{2}\Z")


def iso(value):
    if isinstance(value, str) and ISO.fullmatch(value):
        try:
            return date.fromisoformat(value)
        except ValueError:
            pass
    return None


def today():
    return datetime.now(ZoneInfo('Asia/Ho_Chi_Minh')).date()


def mode_for(question, override=None):
    mode = override if override is not None else os.getenv('TEMPORAL_MODE', 'current')
    if mode == 'all':
        return mode, today()
    if mode.startswith('as_of:') and (point := iso(mode[6:])):
        return 'as_of', point
    if mode == 'current':
        years = set(YEAR.findall(unicodedata.normalize('NFC', question)))
        if len(years) == 1:
            # Quy ước truy xuất: cuối năm khi người hỏi không cho ngày/tháng.
            return 'as_of', date(int(years.pop()), 12, 31)
        return mode, today()
    raise ValueError('TEMPORAL_MODE phải là current, all hoặc as_of:YYYY-MM-DD.')


def status_at(source, point):
    start = iso(source.get('effective_from'))
    end = iso(source.get('effective_until'))
    observed = iso(source.get('observed_current_on'))
    if start and end and start >= end:
        return 'unknown'
    if end and end <= point:
        return 'superseded'
    if start and start <= point and (end or observed and point <= observed):
        return 'current'
    return 'unknown'


def source_priority(source, point):
    if (start := iso(source.get('effective_from'))) and point < start:
        return 3, 'not_yet_effective'
    status = status_at(source, point)
    return {'current': (0, None), 'unknown': (1, None),
            'superseded': (2, 'superseded_at_query_date')}[status]


def temporal_hit(chunk, policy, point):
    sources = chunk['sources']
    original = sources[0] if sources else chunk
    primary = original
    reason = source_priority(original, point)[1]
    if policy != 'all':
        eligible = [s for s in (sources or [chunk]) if source_priority(s, point)[0] < 2]
        if not eligible:
            return None
        primary = min(eligible, key=lambda s: source_priority(s, point)[0])
        if sources:
            sources = eligible
    status = status_at(primary, point)
    if policy != 'all':
        reason = (reason or 'prefer_confirmed_source') if primary is not original else None
    return {**chunk, **primary, 'sources': sources, 'effective_status': status}, {
        'effective_status': status, 'temporal_mode': policy, 'as_of': point.isoformat(), 'temporal_reason': reason,
    }
