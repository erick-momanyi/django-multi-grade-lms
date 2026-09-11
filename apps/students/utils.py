from django.core.mail import EmailMultiAlternatives
from django.template.loader import render_to_string
from django.urls import reverse
from django.conf import settings
from django.utils import timezone
import logging

from apps.calendar_links import (
    booking_window,
    build_ics,
    ics_filename,
    provider_links,
)

logger = logging.getLogger(__name__)


def _money(amount):
    """Format a decimal for an email, where no template filters are inlined."""
    try:
        return '${:,.2f}'.format(float(amount or 0))
    except (TypeError, ValueError):
        return '$0.00'


def booking_email_context(booking, request=None):
    """Context every booking email shares: the same facts, formatted once."""
    pricing = booking.get_pricing_breakdown()
    start, end = booking_window(booking)

    def absolute(path):
        return request.build_absolute_uri(path) if request else ''

    booking_url = absolute(reverse('students:booking_detail', args=[booking.booking_id]))
    ics_url = absolute(reverse('students:booking_ics', args=[booking.booking_id]))

    coupon_label = 'Coupon'
    if booking.coupon:
        coupon_label = 'Coupon %s' % booking.coupon.code

    return {
        'booking': booking,
        'pricing': pricing,
        'booking_url': booking_url,
        'ics_url': ics_url,
        'dashboard_url': absolute(reverse('students:dashboard')),
        'support_url': absolute(reverse('students:tickets')),
        'current_year': timezone.now().year,

        # Pre-formatted so the templates stay free of arithmetic
        'when_label': '%s, %s - %s' % (
            start.strftime('%a %d %b %Y'),
            start.strftime('%I:%M %p').lstrip('0'),
            end.strftime('%I:%M %p').lstrip('0'),
        ),
        'amount_base': _money(pricing['base_total']),
        'amount_group_discount': '-%s' % _money(pricing['group_discount_amount']),
        'amount_coupon': '-%s' % _money(pricing['coupon_discount']),
        'coupon_label': coupon_label,
        'amount_total': _money(pricing['final_amount']),
        'amount_earnings': _money(pricing['instructor_earnings']),
        'calendar_links': provider_links(booking, booking_url, ics_url),
    }


def attach_invite(email, booking, booking_url='', method='PUBLISH'):
    """Attach the booking as a calendar invite.

    Sent as text/calendar so mail clients that understand invitations offer to
    add it directly, rather than treating it as an unknown download.
    """
    try:
        ics = build_ics(
            booking,
            booking_url=booking_url,
            organiser_email=settings.EMAIL_HOST_USER,
            method=method,
        )
        email.attach(ics_filename(booking), ics, 'text/calendar; method=%s' % method)
        return True
    except Exception as exc:
        # A missing invite should never stop the confirmation going out
        logger.warning('Could not build calendar invite for %s: %s', booking.booking_id, exc)
        return False


def send_booking_confirmation_email(booking, request=None):
    try:
        context = booking_email_context(booking, request)

        html_content = render_to_string('emails/booking_confirmation.html', context)
        text_content = render_to_string('emails/booking_confirmation.txt', context)

        recipients = [booking.student_email]

        if booking.additional_students_info and 'students' in booking.additional_students_info:
            for student in booking.additional_students_info['students']:
                if student.get('email'):
                    recipients.append(student['email'])

        recipients = [r for r in set(recipients) if r]

        subject = f'Booking confirmed - {booking.booking_id} | Levchary'
        from_email = settings.EMAIL_HOST_USER

        email = EmailMultiAlternatives(
            subject=subject,
            body=text_content,
            from_email=from_email,
            to=recipients,
            reply_to=[from_email]
        )

        email.attach_alternative(html_content, "text/html")

        # Only when the student asked for it during booking
        if getattr(booking, 'add_to_calendar', False):
            attach_invite(email, booking, context['booking_url'])

        email.send(fail_silently=False)

        logger.info(
            "Booking confirmation email sent successfully for booking %s to %d recipient(s)",
            booking.booking_id, len(recipients),
        )
        return True, f"Confirmation email sent to {len(recipients)} recipient(s)"

    except Exception as e:
        logger.error(
            "Failed to send booking confirmation email for booking %s: %s",
            booking.booking_id, e,
        )
        return False, f"Failed to send email: {str(e)}"


def send_instructor_notification_email(booking, request=None):
    try:
        instructor = booking.session.instructor

        context = booking_email_context(booking, request)
        context['instructor'] = instructor
        context['booking_url'] = (
            request.build_absolute_uri(f'/instructors/bookings/{booking.booking_id}/')
            if request else ''
        )
        context['dashboard_url'] = (
            request.build_absolute_uri(reverse('instructors:dashboard')) if request else ''
        )

        html_content = render_to_string('emails/instructor_booking_notification.html', context)
        text_content = render_to_string('emails/instructor_booking_notification.txt', context)

        subject = f'New booking - {booking.booking_id} | Levchary'
        from_email = settings.EMAIL_HOST_USER

        email = EmailMultiAlternatives(
            subject=subject,
            body=text_content,
            from_email=from_email,
            to=[instructor.email],
            reply_to=[from_email]
        )

        email.attach_alternative(html_content, "text/html")
        # The instructor has to be there too, so they always get the invite
        attach_invite(email, booking, context['booking_url'])
        email.send(fail_silently=False)

        logger.info("Instructor notification email sent for booking %s", booking.booking_id)
        return True, "Instructor notified"

    except Exception as e:
        logger.error(
            "Failed to send instructor notification for booking %s: %s",
            booking.booking_id, e,
        )
        return False, f"Failed to notify instructor: {str(e)}"
