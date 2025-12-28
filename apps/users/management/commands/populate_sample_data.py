# apps/users/management/commands/populate_sample_data.py

import random
from datetime import datetime, timedelta, time
from decimal import Decimal

from django.core.management.base import BaseCommand
from django.utils import timezone

from apps.users.models import Account
from apps.instructors.models import (
    InstructorProfile, DiscountCoupon, Session, 
    Booking, Review, Availability, PayoutRequest
)
from apps.students.models import StudentProfile
from apps.analytics.models import UserStats


class Command(BaseCommand):
    help = 'Populate the database with sample data for testing'

    def handle(self, *args, **kwargs):
        self.stdout.write("=" * 60)
        self.stdout.write(self.style.SUCCESS("LEVCHARY - SAMPLE DATA POPULATION"))
        self.stdout.write("=" * 60)
        
        # Clear existing data (except admin)
        self.clear_existing_data()
        
        # Create users
        users = self.create_users()
        
        # Create profiles
        self.create_instructor_profiles(users)
        self.create_student_profiles(users)
        
        # Create availability slots
        self.create_availability_slots(users)
        
        # Create discount coupons
        coupons = self.create_discount_coupons(users)
        
        # Create sessions (templates)
        sessions = self.create_sessions(users)
        
        # Create bookings (actual scheduled sessions)
        bookings = self.create_bookings(users, sessions, coupons)
        
        # Create reviews
        self.create_reviews(bookings)
        
        # Create payout requests
        self.create_payout_requests(users)
        
        # Create user stats
        self.create_user_stats(users)
        
        self.stdout.write("\n" + "=" * 60)
        self.stdout.write(self.style.SUCCESS("SUMMARY"))
        self.stdout.write("=" * 60)
        self.stdout.write(f"✓ Admin: 1")
        self.stdout.write(f"✓ Instructors: {len(users['instructors'])}")
        self.stdout.write(f"✓ Students: {len(users['students'])}")
        self.stdout.write(f"✓ Session Templates: {len(sessions)}")
        self.stdout.write(f"✓ Bookings: {len(bookings)}")
        self.stdout.write(f"✓ Coupons: {len(coupons)}")
        self.stdout.write(f"✓ Reviews: {Review.objects.count()}")
        self.stdout.write(f"✓ Payout Requests: {PayoutRequest.objects.count()}")
        self.stdout.write("=" * 60)
        self.stdout.write("\n" + self.style.WARNING("LOGIN CREDENTIALS:"))
        self.stdout.write("-" * 60)
        self.stdout.write("Admin: admin@levchary.com / admin123")
        self.stdout.write("Instructor 1: instructor1@levchary.com / Instructor")
        self.stdout.write("Instructor 2: instructor2@levchary.com / Instructor")
        self.stdout.write("Student 1: student1@levchary.com / Student")
        self.stdout.write("Student 2: student2@levchary.com / Student")
        self.stdout.write("Student 3: student3@levchary.com / Student")
        self.stdout.write("=" * 60)
        self.stdout.write(self.style.SUCCESS("\n✓ Sample data population completed successfully!"))

    def clear_existing_data(self):
        """Clear all existing data except admin"""
        self.stdout.write("\nClearing existing data (preserving admin)...")
        
        # Clear in reverse order of dependencies
        UserStats.objects.exclude(user__role='admin').delete()
        
        PayoutRequest.objects.all().delete()
        Availability.objects.all().delete()
        Review.objects.all().delete()
        Booking.objects.all().delete()
        Session.objects.all().delete()
        DiscountCoupon.objects.all().delete()
        
        StudentProfile.objects.all().delete()
        InstructorProfile.objects.all().delete()
        
        # Delete all users except admin/superuser
        Account.objects.filter(role__in=['student', 'instructor', 'parent']).delete()
        
        self.stdout.write(self.style.SUCCESS("✓ Existing data cleared (admin preserved)"))

    def create_users(self):
        """Create admin, instructors, and students"""
        self.stdout.write("\nCreating users...")
        
        users = {}
        
        # Get existing admin
        try:
            admin = Account.objects.filter(role='admin').first()
            if not admin:
                admin = Account.objects.filter(is_superuser=True).first()
            
            if admin:
                self.stdout.write(self.style.WARNING(f"✓ Using existing admin: {admin.email}"))
                users['admin'] = admin
            else:
                # Create admin if none exists
                admin = Account.objects.create_user(
                    email='admin@levchary.com',
                    username='admin',
                    password='admin123',
                    first_name='Admin',
                    last_name='User',
                    role='admin',
                    phone='+1234567890',
                    is_staff=True,
                    is_superuser=True,
                    is_active=True,
                    is_admin=True,
                )
                self.stdout.write(self.style.SUCCESS(f"✓ Created admin: {admin.email}"))
                users['admin'] = admin
        except Exception as e:
            self.stdout.write(self.style.ERROR(f"Error with admin: {str(e)}"))
            return users
        
        # Create 2 instructors
        instructors_data = [
            {
                'email': 'instructor1@levchary.com',
                'username': 'instructor1',
                'first_name': 'Sarah',
                'last_name': 'Johnson',
                'phone': '+1234567891',
                'bio': 'Experienced mathematics teacher with 10+ years of teaching experience. Specialized in algebra, calculus, and statistics. Passionate about making complex concepts easy to understand.',
                'subjects': 'Mathematics, Algebra, Calculus, Statistics, Geometry',
                'hourly_rate': Decimal('45.00'),
                'experience_years': 10,
                'education': 'M.Sc. in Mathematics from Stanford University, B.Sc. in Mathematics from UC Berkeley',
                'certifications': 'Certified Math Teacher (CMT), Advanced Placement Calculus Certified',
                'languages': 'English, Spanish, French',
            },
            {
                'email': 'instructor2@levchary.com',
                'username': 'instructor2',
                'first_name': 'Michael',
                'last_name': 'Chen',
                'phone': '+1234567892',
                'bio': 'Professional software engineer turned educator. Expert in programming, web development, and computer science fundamentals. Love helping students build real-world projects.',
                'subjects': 'Python, JavaScript, Web Development, Computer Science, Data Structures',
                'hourly_rate': Decimal('60.00'),
                'experience_years': 8,
                'education': 'M.S. in Computer Science from MIT, B.S. in Software Engineering from Carnegie Mellon',
                'certifications': 'AWS Certified Developer, Google Cloud Professional, Certified Scrum Master',
                'languages': 'English, Mandarin, Cantonese',
            }
        ]
        
        instructors = []
        for data in instructors_data:
            instructor = Account.objects.create_user(
                email=data['email'],
                username=data['username'],
                password='Instructor',
                first_name=data['first_name'],
                last_name=data['last_name'],
                role='instructor',
                phone=data['phone'],
                is_active=True
            )
            instructors.append(instructor)
            self.stdout.write(self.style.SUCCESS(f"✓ Created instructor: {instructor.email}"))
        
        users['instructors'] = instructors
        
        # Create 3 students
        students_data = [
            {
                'email': 'student1@levchary.com',
                'username': 'student1',
                'first_name': 'Emma',
                'last_name': 'Wilson',
                'phone': '+1234567893',
                'grade_level': 'high_school',
            },
            {
                'email': 'student2@levchary.com',
                'username': 'student2',
                'first_name': 'James',
                'last_name': 'Brown',
                'phone': '+1234567894',
                'grade_level': 'graduate',
            },
            {
                'email': 'student3@levchary.com',
                'username': 'student3',
                'first_name': 'Olivia',
                'last_name': 'Davis',
                'phone': '+1234567895',
                'grade_level': 'middle_school',
            }
        ]
        
        students = []
        for data in students_data:
            student = Account.objects.create_user(
                email=data['email'],
                username=data['username'],
                password='Student',
                first_name=data['first_name'],
                last_name=data['last_name'],
                role='student',
                phone=data['phone'],
                is_active=True
            )
            students.append(student)
            self.stdout.write(self.style.SUCCESS(f"✓ Created student: {student.email}"))
        
        users['students'] = students
        users['students_data'] = students_data
        users['instructors_data'] = instructors_data
        
        return users

    def create_instructor_profiles(self, users):
        """Create instructor profiles"""
        self.stdout.write("\nCreating instructor profiles...")
        
        profiles = []
        for i, instructor in enumerate(users['instructors']):
            data = users['instructors_data'][i]
            profile = InstructorProfile.objects.create(
                user=instructor,
                bio=data['bio'],
                subjects=data['subjects'],
                hourly_rate=data['hourly_rate'],
                is_approved=True,
                experience_years=data['experience_years'],
                education=data['education'],
                certifications=data['certifications'],
                languages=data['languages'],
                availability='Monday-Friday: 9 AM - 8 PM, Saturday: 10 AM - 6 PM',
                rating=Decimal('4.85'),
                total_reviews=15,
                total_sessions=45,
                stripe_account_id=f'acct_test_{instructor.id}'
            )
            profiles.append(profile)
            self.stdout.write(self.style.SUCCESS(f"✓ Created profile for: {instructor.get_full_name}"))
        
        return profiles

    def create_student_profiles(self, users):
        """Create student profiles"""
        self.stdout.write("\nCreating student profiles...")
        
        profiles = []
        for i, student in enumerate(users['students']):
            data = users['students_data'][i]
            profile = StudentProfile.objects.create(
                user=student,
                grade_level=data['grade_level']
            )
            profiles.append(profile)
            self.stdout.write(self.style.SUCCESS(f"✓ Created profile for: {student.get_full_name}"))
        
        return profiles

    def create_availability_slots(self, users):
        """Create availability slots for instructors"""
        self.stdout.write("\nCreating availability slots...")
        
        slots = []
        for instructor in users['instructors']:
            # Create availability for weekdays
            for day in range(5):  # Monday to Friday
                # Morning slot
                slot1 = Availability.objects.create(
                    instructor=instructor,
                    day_of_week=day,
                    start_time=time(9, 0),
                    end_time=time(12, 0),
                    is_available=True
                )
                slots.append(slot1)
                
                # Afternoon slot
                slot2 = Availability.objects.create(
                    instructor=instructor,
                    day_of_week=day,
                    start_time=time(14, 0),
                    end_time=time(18, 0),
                    is_available=True
                )
                slots.append(slot2)
            
            # Saturday morning
            slot3 = Availability.objects.create(
                instructor=instructor,
                day_of_week=5,
                start_time=time(10, 0),
                end_time=time(14, 0),
                is_available=True
            )
            slots.append(slot3)
            
            self.stdout.write(self.style.SUCCESS(f"✓ Created availability slots for: {instructor.get_full_name}"))
        
        return slots

    def create_discount_coupons(self, users):
        """Create discount coupons"""
        self.stdout.write("\nCreating discount coupons...")
        
        coupons_data = [
            {
                'code': 'WELCOME20',
                'discount_type': 'percentage',
                'discount_value': Decimal('20.00'),
                'max_uses': 100,
                'used_count': 15,
                'valid_from': timezone.now() - timedelta(days=30),
                'valid_until': timezone.now() + timedelta(days=60),
                'min_amount': Decimal('30.00'),
                'is_active': True,
            },
            {
                'code': 'SAVE10',
                'discount_type': 'fixed',
                'discount_value': Decimal('10.00'),
                'max_uses': 50,
                'used_count': 8,
                'valid_from': timezone.now() - timedelta(days=15),
                'valid_until': timezone.now() + timedelta(days=45),
                'min_amount': Decimal('50.00'),
                'is_active': True,
            },
            {
                'code': 'FIRSTCLASS',
                'discount_type': 'percentage',
                'discount_value': Decimal('25.00'),
                'max_uses': None,
                'used_count': 32,
                'valid_from': timezone.now() - timedelta(days=60),
                'valid_until': timezone.now() + timedelta(days=30),
                'min_amount': Decimal('0.00'),
                'is_active': True,
            }
        ]
        
        coupons = []
        for data in coupons_data:
            coupon = DiscountCoupon.objects.create(
                code=data['code'],
                discount_type=data['discount_type'],
                discount_value=data['discount_value'],
                max_uses=data['max_uses'],
                used_count=data['used_count'],
                valid_from=data['valid_from'],
                valid_until=data['valid_until'],
                min_amount=data['min_amount'],
                is_active=data['is_active'],
                created_by=users['admin']
            )
            # Add instructors to some coupons
            if data['code'] == 'WELCOME20':
                coupon.instructors.add(*users['instructors'])
            coupons.append(coupon)
            self.stdout.write(self.style.SUCCESS(f"✓ Created coupon: {coupon.code}"))
        
        return coupons

    def create_sessions(self, users):
        """Create session templates (without specific dates/times)"""
        self.stdout.write("\nCreating session templates...")
        
        sessions_data = [
            # Sarah's sessions
            {
                'instructor': users['instructors'][0],
                'session_type': 'individual',
                'subject': 'Algebra 2 - Quadratic Equations',
                'description': 'Comprehensive lesson on solving quadratic equations using various methods including factoring, completing the square, and the quadratic formula. Perfect for high school students preparing for exams.',
                'duration': 60,
                'base_price': Decimal('45.00'),
                'max_students': 1,
                'group_discount_percentage': Decimal('0.00'),
                'status': 'active',
            },
            {
                'instructor': users['instructors'][0],
                'session_type': 'group',
                'subject': 'Calculus - Introduction to Derivatives',
                'description': 'Group session covering the fundamentals of derivatives, limits, and rates of change. Perfect for AP Calculus students. Interactive learning with real-world applications.',
                'duration': 90,
                'base_price': Decimal('45.00'),
                'max_students': 5,
                'group_discount_percentage': Decimal('15.00'),
                'status': 'active',
            },
            {
                'instructor': users['instructors'][0],
                'session_type': 'individual',
                'subject': 'Statistics - Probability and Distributions',
                'description': 'One-on-one tutoring on probability theory, normal distributions, and statistical inference. Includes practical examples and problem-solving techniques.',
                'duration': 60,
                'base_price': Decimal('45.00'),
                'max_students': 1,
                'group_discount_percentage': Decimal('0.00'),
                'status': 'active',
            },
            {
                'instructor': users['instructors'][0],
                'session_type': 'group',
                'subject': 'Geometry - Triangles and Proofs',
                'description': 'Master triangle properties, congruence, similarity, and geometric proofs. Small group setting for collaborative learning.',
                'duration': 75,
                'base_price': Decimal('45.00'),
                'max_students': 4,
                'group_discount_percentage': Decimal('10.00'),
                'status': 'active',
            },
            # Michael's sessions
            {
                'instructor': users['instructors'][1],
                'session_type': 'individual',
                'subject': 'Python Programming - Data Structures',
                'description': 'Deep dive into Python data structures including lists, dictionaries, sets, and tuples. Includes hands-on coding exercises and real-world applications.',
                'duration': 90,
                'base_price': Decimal('60.00'),
                'max_students': 1,
                'group_discount_percentage': Decimal('0.00'),
                'status': 'active',
            },
            {
                'instructor': users['instructors'][1],
                'session_type': 'group',
                'subject': 'Web Development - React Fundamentals',
                'description': 'Group workshop on React basics including components, props, state, and hooks. Build a real project together. Perfect for beginners.',
                'duration': 120,
                'base_price': Decimal('60.00'),
                'max_students': 4,
                'group_discount_percentage': Decimal('20.00'),
                'status': 'active',
            },
            {
                'instructor': users['instructors'][1],
                'session_type': 'individual',
                'subject': 'JavaScript - Async Programming',
                'description': 'Master asynchronous JavaScript including promises, async/await, and handling API calls. Learn to build responsive web applications.',
                'duration': 90,
                'base_price': Decimal('60.00'),
                'max_students': 1,
                'group_discount_percentage': Decimal('0.00'),
                'status': 'active',
            },
            {
                'instructor': users['instructors'][1],
                'session_type': 'group',
                'subject': 'Full Stack Development - MERN Stack',
                'description': 'Comprehensive group session on MongoDB, Express, React, and Node.js. Build a complete full-stack application from scratch.',
                'duration': 150,
                'base_price': Decimal('60.00'),
                'max_students': 6,
                'group_discount_percentage': Decimal('25.00'),
                'status': 'active',
            },
        ]
        
        sessions = []
        for data in sessions_data:
            session = Session.objects.create(**data)
            sessions.append(session)
            self.stdout.write(self.style.SUCCESS(f"✓ Created session template: {session.subject}"))
        
        return sessions

    def create_bookings(self, users, sessions, coupons):
        """Create bookings (actual scheduled sessions with dates/times)"""
        self.stdout.write("\nCreating bookings...")
        
        bookings_data = [
            # Completed bookings
            {
                'student': users['students'][0],  # Emma
                'session': sessions[2],  # Sarah's Statistics session
                'scheduled_date': timezone.now().date() - timedelta(days=5),
                'scheduled_time': time(16, 0),
                'coupon': coupons[2],  # FIRSTCLASS
                'payment_status': 'completed',
                'status': 'completed',
                'notes': 'Great session! Looking forward to the next one.',
                'meeting_link': 'https://zoom.us/j/111222333',
                'meeting_password': 'stats789',
            },
            {
                'student': users['students'][1],  # James
                'session': sessions[6],  # Michael's JavaScript session
                'scheduled_date': timezone.now().date() - timedelta(days=7),
                'scheduled_time': time(13, 0),
                'coupon': coupons[0],  # WELCOME20
                'payment_status': 'completed',
                'status': 'completed',
                'notes': 'Very helpful explanations on async/await.',
                'meeting_link': 'https://meet.google.com/klm-nopq-rst',
                'meeting_password': 'js2024',
            },
            {
                'student': users['students'][2],  # Olivia
                'session': sessions[3],  # Sarah's Geometry session
                'scheduled_date': timezone.now().date() - timedelta(days=3),
                'scheduled_time': time(15, 0),
                'coupon': None,
                'payment_status': 'completed',
                'status': 'completed',
                'notes': 'Geometry proofs are much clearer now!',
                'meeting_link': 'https://zoom.us/j/444555666',
                'meeting_password': 'geo123',
            },
            # Confirmed upcoming bookings
            {
                'student': users['students'][2],  # Olivia
                'session': sessions[0],  # Sarah's Algebra session
                'scheduled_date': timezone.now().date() + timedelta(days=2),
                'scheduled_time': time(10, 0),
                'coupon': None,
                'payment_status': 'completed',
                'status': 'confirmed',
                'notes': 'Need help with homework problems.',
                'meeting_link': 'https://zoom.us/j/123456789',
                'meeting_password': 'algebra123',
            },
            {
                'student': users['students'][0],  # Emma
                'session': sessions[4],  # Michael's Python session
                'scheduled_date': timezone.now().date() + timedelta(days=3),
                'scheduled_time': time(15, 0),
                'coupon': coupons[1],  # SAVE10
                'payment_status': 'completed',
                'status': 'confirmed',
                'notes': 'Excited to learn about data structures!',
                'meeting_link': 'https://meet.google.com/abc-defg-hij',
                'meeting_password': 'python2024',
            },
            {
                'student': users['students'][1],  # James
                'session': sessions[5],  # Michael's React session
                'scheduled_date': timezone.now().date() + timedelta(days=5),
                'scheduled_time': time(10, 0),
                'coupon': None,
                'payment_status': 'completed',
                'status': 'confirmed',
                'notes': 'Looking forward to learning React!',
                'meeting_link': 'https://meet.google.com/xyz-uvwx-rst',
                'meeting_password': 'react2024',
            },
            # Pending booking
            {
                'student': users['students'][1],  # James
                'session': sessions[1],  # Sarah's Calculus session
                'scheduled_date': timezone.now().date() + timedelta(days=7),
                'scheduled_time': time(14, 0),
                'coupon': None,
                'payment_status': 'pending',
                'status': 'pending',
                'notes': 'Preparing for AP exam.',
                'meeting_link': '',
                'meeting_password': '',
            },
        ]
        
        bookings = []
        for data in bookings_data:
            session = data['session']
            student = data['student']
            coupon = data['coupon']
            
            # Calculate pricing
            base_price = session.get_discounted_price()
            group_discount = session.base_price - base_price if session.is_group_session() else Decimal('0.00')
            
            coupon_discount = Decimal('0.00')
            if coupon:
                coupon_discount = coupon.calculate_discount(base_price)
            
            final_amount = base_price - coupon_discount
            
            booking = Booking.objects.create(
                student=student,
                session=session,
                scheduled_date=data['scheduled_date'],
                scheduled_time=data['scheduled_time'],
                base_price=session.base_price,
                group_discount=group_discount,
                coupon=coupon,
                coupon_discount=coupon_discount,
                final_amount=final_amount,
                payment_status=data['payment_status'],
                payment_method='stripe' if data['payment_status'] == 'completed' else '',
                stripe_payment_intent_id=f'pi_test_{random.randint(100000, 999999)}' if data['payment_status'] == 'completed' else '',
                stripe_charge_id=f'ch_test_{random.randint(100000, 999999)}' if data['payment_status'] == 'completed' else '',
                paid_at=timezone.now() - timedelta(days=random.randint(1, 10)) if data['payment_status'] == 'completed' else None,
                meeting_link=data['meeting_link'],
                meeting_password=data['meeting_password'],
                notes=data['notes'],
                status=data['status']
            )
            
            bookings.append(booking)
            self.stdout.write(self.style.SUCCESS(f"✓ Created booking: {booking.booking_id} for {booking.scheduled_date}"))
        
        return bookings

    def create_reviews(self, bookings):
        """Create reviews for completed bookings"""
        self.stdout.write("\nCreating reviews...")
        
        # Filter only completed bookings
        completed_bookings = [b for b in bookings if b.status == 'completed']
        
        reviews_data = [
            {
                'booking': completed_bookings[0],  # Emma's Statistics session
                'rating': 5,
                'comment': 'Sarah is an amazing teacher! She explained probability concepts in a way that finally made sense to me. Her examples were practical and easy to understand. Highly recommend!',
                'is_approved': True,
            },
            {
                'booking': completed_bookings[1],  # James's JavaScript session
                'rating': 5,
                'comment': 'Michael is incredibly knowledgeable and patient. The async programming session was exactly what I needed. He provided great code examples and answered all my questions thoroughly.',
                'is_approved': True,
            },
            {
                'booking': completed_bookings[2],  # Olivia's Geometry session
                'rating': 4,
                'comment': 'Very helpful session on geometric proofs. Sarah explained the concepts clearly and provided good practice problems. Would book again!',
                'is_approved': True,
            },
        ]
        
        reviews = []
        for data in reviews_data:
            review = Review.objects.create(
                booking=data['booking'],
                student=data['booking'].student,
                instructor=data['booking'].session.instructor,
                rating=data['rating'],
                comment=data['comment'],
                is_approved=data['is_approved']
            )
            reviews.append(review)
            self.stdout.write(self.style.SUCCESS(f"✓ Created review for: {review.instructor.get_full_name}"))
        
        return reviews

    def create_payout_requests(self, users):
        """Create payout requests"""
        self.stdout.write("\nCreating payout requests...")
        
        payouts_data = [
            {
                'instructor': users['instructors'][0],  # Sarah
                'amount': Decimal('450.00'),
                'status': 'completed',
                'stripe_transfer_id': f'tr_test_{random.randint(100000, 999999)}',
                'notes': 'Payout for sessions completed in the last 2 weeks.',
                'processed_at': timezone.now() - timedelta(days=2),
                'processed_by': users['admin'],
            },
            {
                'instructor': users['instructors'][1],  # Michael
                'amount': Decimal('540.00'),
                'status': 'pending',
                'notes': 'Requesting payout for recent sessions.',
            },
            {
                'instructor': users['instructors'][0],  # Sarah
                'amount': Decimal('315.00'),
                'status': 'processing',
                'notes': 'Weekly payout request.',
            },
        ]
        
        payouts = []
        for data in payouts_data:
            payout = PayoutRequest.objects.create(
                instructor=data['instructor'],
                amount=data['amount'],
                status=data['status'],
                stripe_transfer_id=data.get('stripe_transfer_id', ''),
                notes=data['notes'],
                processed_at=data.get('processed_at'),
                processed_by=data.get('processed_by')
            )
            payouts.append(payout)
            self.stdout.write(self.style.SUCCESS(f"✓ Created payout request for: {payout.instructor.get_full_name}"))
        
        return payouts

    def create_user_stats(self, users):
        """Create user statistics"""
        self.stdout.write("\nCreating user statistics...")
        
        stats = []
        
        # Stats for instructors
        for instructor in users['instructors']:
            stat = UserStats.objects.create(
                user=instructor,
                total_sessions_taught=random.randint(30, 50),
                total_hours_taught=Decimal(str(random.uniform(45.0, 75.0))),
                total_earned=Decimal(str(random.uniform(1500.0, 3000.0))),
                average_rating=Decimal(str(random.uniform(4.5, 5.0)))
            )
            stats.append(stat)
            self.stdout.write(self.style.SUCCESS(f"✓ Created stats for instructor: {instructor.get_full_name}"))
        
        # Stats for students
        for student in users['students']:
            stat = UserStats.objects.create(
                user=student,
                total_sessions_attended=random.randint(5, 15),
                total_hours_learned=Decimal(str(random.uniform(7.5, 22.5))),
                total_spent=Decimal(str(random.uniform(200.0, 800.0)))
            )
            stats.append(stat)
            self.stdout.write(self.style.SUCCESS(f"✓ Created stats for student: {student.get_full_name}"))
        
        return stats
