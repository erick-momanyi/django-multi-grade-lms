"""Month-grid builder shared by the admin, instructor and student dashboards.

Keeps the calendar widget dumb: the view decides which dates matter and hands
over a mapping, this turns it into rows a template can loop over.
"""
from calendar import Calendar
from datetime import date

WEEKDAY_LABELS = ['Mo', 'Tu', 'We', 'Th', 'Fr', 'Sa', 'Su']

MONTH_NAMES = [
    'January', 'February', 'March', 'April', 'May', 'June',
    'July', 'August', 'September', 'October', 'November', 'December',
]

# Cycled through so consecutive marked days are visually distinct, the way the
# reference design alternates its highlighted dates.
TONES = ['violet', 'rose', 'amber', 'mint', 'sky']


def _shift(year, month, delta):
    index = (year * 12 + (month - 1)) + delta
    return index // 12, index % 12 + 1


def _coerce(value):
    """Accept a date, a datetime, or anything with .date()."""
    return value.date() if hasattr(value, 'date') else value


def build_month(year=None, month=None, events=None, today=None):
    """Build one month of calendar cells.

    events: {date: int}  -> number of things happening that day, or
            {date: dict} -> {'count': int, 'tone': str, 'label': str}, or
            an iterable of dates.
    """
    today = today or date.today()
    year = int(year or today.year)
    month = int(month or today.month)
    month = min(max(month, 1), 12)

    # Normalise whatever the caller passed into {date: {...}}
    marks = {}
    if events:
        if isinstance(events, dict):
            for key, value in events.items():
                key = _coerce(key)
                if isinstance(value, dict):
                    marks[key] = value
                else:
                    marks[key] = {'count': int(value or 0)}
        else:
            for item in events:
                key = _coerce(item)
                marks.setdefault(key, {'count': 0})
                marks[key]['count'] += 1

    # Give every marked day a tone, in date order, so the colours are stable
    for position, key in enumerate(sorted(marks)):
        marks[key].setdefault('tone', TONES[position % len(TONES)])

    weeks = []
    for week in Calendar(firstweekday=0).monthdatescalendar(year, month):
        row = []
        for cell in week:
            mark = marks.get(cell)
            row.append({
                'date': cell,
                'day': cell.day,
                'in_month': cell.month == month,
                'is_today': cell == today,
                'is_past': cell < today,
                'count': (mark or {}).get('count', 0),
                'tone': (mark or {}).get('tone', ''),
                'label': (mark or {}).get('label', ''),
            })
        weeks.append(row)

    prev_year, prev_month = _shift(year, month, -1)
    next_year, next_month = _shift(year, month, 1)

    return {
        'year': year,
        'month': month,
        'label': f'{MONTH_NAMES[month - 1]} {year}',
        'month_name': MONTH_NAMES[month - 1],
        'weekday_labels': WEEKDAY_LABELS,
        'weeks': weeks,
        'marked_count': len(marks),
        'prev': {'year': prev_year, 'month': prev_month},
        'next': {'year': next_year, 'month': next_month},
        'is_current_month': (year, month) == (today.year, today.month),
    }


def month_bounds(year, month):
    """First and last date of the given month, for querying."""
    first = date(year, month, 1)
    next_year, next_month = _shift(year, month, 1)
    last = date(next_year, next_month, 1)
    return first, last


def requested_month(request, today=None):
    """Read ?cal_year / ?cal_month off the request, falling back to this month."""
    today = today or date.today()
    try:
        year = int(request.GET.get('cal_year') or today.year)
        month = int(request.GET.get('cal_month') or today.month)
    except (TypeError, ValueError):
        return today.year, today.month
    if not 1 <= month <= 12 or not 1970 <= year <= 2999:
        return today.year, today.month
    return year, month
