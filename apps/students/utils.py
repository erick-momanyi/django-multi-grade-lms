from django.core.mail import EmailMultiAlternatives
from django.template.loader import render_to_string
from django.urls import reverse
from django.conf import settings
from django.utils import timezone
import logging

logger = logging.getLogger(__name__)


def send_booking_confirmation_email(booking, request=None):
    try:
        pricing = booking.get_pricing_breakdown()
        
        context = {
            'booking': booking,
            'pricing': pricing,
            'booking_url': request.build_absolute_uri(
                reverse('students:booking_detail', args=[booking.booking_id])
            ) if request else '',
            'dashboard_url': request.build_absolute_uri(reverse('students:dashboard')) if request else '',
            'support_url': request.build_absolute_uri(reverse('students:tickets')) if request else '',
            'current_year': timezone.now().year,
        }
        
        html_content = render_to_string('emails/booking_confirmation.html', context)
        text_content = render_to_string('emails/booking_confirmation.txt', context)
        
        recipients = [booking.student_email]
        
        if booking.additional_students_info and 'students' in booking.additional_students_info:
            for student in booking.additional_students_info['students']:
                if student.get('email'):
                    recipients.append(student['email'])
        
        recipients = list(set(recipients))
        
        subject = f'Booking Confirmed - {booking.booking_id} | Levchary'
        from_email = settings.EMAIL_HOST_USER
        
        email = EmailMultiAlternatives(
            subject=subject,
            body=text_content,
            from_email=from_email,
            to=recipients,
            reply_to=[from_email]
        )
        
        email.attach_alternative(html_content, "text/html")
        email.send(fail_silently=False)
        
        logger.info(f"Booking confirmation email sent successfully for booking {booking.booking_id} to {len(recipients)} recipient(s)")
        return True, f"Confirmation email sent to {len(recipients)} recipient(s)"
        
    except Exception as e:
        logger.error(f"Failed to send booking confirmation email for booking {booking.booking_id}: {str(e)}")
        return False, f"Failed to send email: {str(e)}"


def send_instructor_notification_email(booking, request=None):
    try:
        instructor = booking.session.instructor
        pricing = booking.get_pricing_breakdown()
        
        context = {
            'booking': booking,
            'pricing': pricing,
            'instructor': instructor,
            'booking_url': request.build_absolute_uri(
                f'/instructors/bookings/{booking.booking_id}/'
            ) if request else '',
            'dashboard_url': request.build_absolute_uri(reverse('instructors:dashboard')) if request else '',
            'current_year': timezone.now().year,
        }
        
        html_content = render_to_string('emails/instructor_booking_notification.html', context)
        text_content = render_to_string('emails/instructor_booking_notification.txt', context)
        
        subject = f'New Booking - {booking.booking_id} | Levchary'
        from_email = settings.EMAIL_HOST_USER
        
        email = EmailMultiAlternatives(
            subject=subject,
            body=text_content,
            from_email=from_email,
            to=[instructor.email],
            reply_to=[from_email]
        )
        
        email.attach_alternative(html_content, "text/html")
        email.send(fail_silently=False)
        
        logger.info(f"Instructor notification email sent for booking {booking.booking_id}")
        return True, "Instructor notified"
        
    except Exception as e:
        logger.error(f"Failed to send instructor notification for booking {booking.booking_id}: {str(e)}")
        return False, f"Failed to notify instructor: {str(e)}"
