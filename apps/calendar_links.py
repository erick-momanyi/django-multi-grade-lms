"""Turning a booking into something a calendar app will accept.

Two mechanisms, both credential-free and both standards based:

  * an .ics file (RFC 5545), which every calendar client imports - Apple
    Calendar, Outlook desktop, Thunderbird, Google via import - and which can
    be attached to the confirmation email so the invite arrives with it;
  * "add to calendar" web links for the providers whose web apps accept a
    pre-filled event in the query string.

Deliberately no OAuth here. Writing directly into someone's Google or Outlook
calendar needs an authorised app plus a stored per-user token, which is a
different feature with a consent flow attached; see CALENDAR_* in settings.py.
"""
from datetime import datetime, timedelta, timezone as dt_timezone
from urllib.parse import quote, urlencode

from django.utils import timezone

# Folded per RFC 5545: lines must not exceed 75 octets.
_FOLD_AT = 73


def _escape(text):
    """Escape a value for an iCalendar TEXT field."""
    if text is None:
        return ''
    return (
        str(text)
        .replace('\\', '\\\\')
        .replace(';', r'\;')
        .replace(',', r'\,')
        .replace('\r\n', r'\n')
        .replace('\n', r'\n')
    )


def _fold(line):
    """Split an over-long line, continuing it with a leading space."""
    if len(line) <= _FOLD_AT:
        return [line]
    out = [line[:_FOLD_AT]]
    rest = line[_FOLD_AT:]
    while rest:
        out.append(' ' + rest[:_FOLD_AT - 1])
        rest = rest[_FOLD_AT - 1:]
    return out


def _utc(value):
    """Render an aware or naive datetime as a UTC iCalendar stamp."""
    if timezone.is_naive(value):
        value = timezone.make_aware(value, timezone.get_current_timezone())
    return value.astimezone(dt_timezone.utc).strftime('%Y%m%dT%H%M%SZ')


def booking_window(booking):
    """Start and end of a booking as aware datetimes."""
    start = datetime.combine(booking.scheduled_date, booking.scheduled_time)
    if booking.end_time and booking.end_time > booking.scheduled_time:
        end = datetime.combine(booking.scheduled_date, booking.end_time)
    else:
        # A booking that runs past midnight, or one missing an end time
        hours = float(booking.duration_hours or 1)
        end = start + timedelta(hours=hours)

    tz = timezone.get_current_timezone()
    if timezone.is_naive(start):
        start = timezone.make_aware(start, tz)
    if timezone.is_naive(end):
        end = timezone.make_aware(end, tz)
    return start, end


def event_title(booking):
    return '%s with %s' % (
        booking.session.title,
        booking.session.instructor.get_full_name,
    )


def event_location(booking):
    """Where the session happens: a joining link, or the wording we have."""
    if booking.meeting_link:
        return booking.meeting_link
    if booking.session_type == 'virtual':
        return 'Online - joining link to follow'
    return booking.get_session_type_display()


def event_description(booking, booking_url=''):
    """Plain-text body for the calendar entry."""
    lines = [
        '%s with %s.' % (booking.session.title, booking.session.instructor.get_full_name),
        '',
        'Reference: %s' % booking.booking_id,
        'Format: %s' % booking.get_session_type_display(),
        'Students: %s' % booking.num_students,
    ]
    if booking.session.subject:
        lines.insert(1, 'Subject: %s' % booking.session.subject.name)
    if booking.meeting_link:
        lines += ['', 'Join: %s' % booking.meeting_link]
        if booking.meeting_password:
            lines.append('Passcode: %s' % booking.meeting_password)
    if booking_url:
        lines += ['', 'Manage this booking: %s' % booking_url]
    return '\n'.join(lines)


def build_ics(booking, booking_url='', organiser_email=None, method='PUBLISH'):
    """Return an .ics document for one booking, as text.

    method='CANCEL' lets a later mail withdraw an event the attendee already
    imported, provided the UID and sequence match the original.
    """
    start, end = booking_window(booking)
    uid = '%s@levchary' % booking.booking_id
    stamp = _utc(timezone.now())

    lines = [
        'BEGIN:VCALENDAR',
        'VERSION:2.0',
        'PRODID:-//Levchary//Booking//EN',
        'CALSCALE:GREGORIAN',
        'METHOD:%s' % method,
        'BEGIN:VEVENT',
        'UID:%s' % uid,
        'DTSTAMP:%s' % stamp,
        'DTSTART:%s' % _utc(start),
        'DTEND:%s' % _utc(end),
        'SUMMARY:%s' % _escape(event_title(booking)),
        'DESCRIPTION:%s' % _escape(event_description(booking, booking_url)),
        'LOCATION:%s' % _escape(event_location(booking)),
        'STATUS:%s' % ('CANCELLED' if method == 'CANCEL' else 'CONFIRMED'),
        'SEQUENCE:%d' % (1 if method == 'CANCEL' else 0),
        'TRANSP:OPAQUE',
    ]

    if booking_url:
        lines.append('URL:%s' % booking_url)
    if organiser_email:
        lines.append('ORGANIZER;CN=Levchary:mailto:%s' % organiser_email)

    # A nudge 30 minutes out, which is what most people want from a tutoring slot
    lines += [
        'BEGIN:VALARM',
        'ACTION:DISPLAY',
        'DESCRIPTION:%s' % _escape(event_title(booking)),
        'TRIGGER:-PT30M',
        'END:VALARM',
        'END:VEVENT',
        'END:VCALENDAR',
    ]

    folded = []
    for line in lines:
        folded.extend(_fold(line))
    return '\r\n'.join(folded) + '\r\n'


def ics_filename(booking):
    return 'levchary-%s.ics' % booking.booking_id


def provider_links(booking, booking_url='', ics_url=''):
    """Pre-filled "add to calendar" URLs for the web calendars that take them."""
    start, end = booking_window(booking)
    title = event_title(booking)
    details = event_description(booking, booking_url)
    location = event_location(booking)

    compact = '%s/%s' % (_utc(start), _utc(end))          # Google wants 20260914T090000Z/...
    iso_start = start.astimezone(dt_timezone.utc).isoformat().replace('+00:00', 'Z')
    iso_end = end.astimezone(dt_timezone.utc).isoformat().replace('+00:00', 'Z')

    google = 'https://calendar.google.com/calendar/render?' + urlencode({
        'action': 'TEMPLATE',
        'text': title,
        'dates': compact,
        'details': details,
        'location': location,
        'trp': 'false',
    })

    outlook_params = {
        'path': '/calendar/action/compose',
        'rru': 'addevent',
        'subject': title,
        'startdt': iso_start,
        'enddt': iso_end,
        'body': details,
        'location': location,
    }
    outlook = 'https://outlook.live.com/calendar/0/deeplink/compose?' + urlencode(outlook_params)
    office365 = 'https://outlook.office.com/calendar/0/deeplink/compose?' + urlencode(outlook_params)

    yahoo = 'https://calendar.yahoo.com/?' + urlencode({
        'v': 60,
        'title': title,
        'st': _utc(start),
        'et': _utc(end),
        'desc': details,
        'in_loc': location,
    })

    return {
        'google': google,
        'outlook': outlook,
        'office365': office365,
        'yahoo': yahoo,
        # Apple Calendar and Outlook desktop both just open an .ics
        'ics': ics_url,
        'apple': ics_url,
    }
