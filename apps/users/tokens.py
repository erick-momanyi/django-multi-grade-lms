# apps/users/tokens.py
from django.contrib.auth.tokens import PasswordResetTokenGenerator
import six

class EmailVerificationTokenGenerator(PasswordResetTokenGenerator):
    def _make_hash_value(self, user, timestamp):
        """
        Hash the user's primary key, email, and timestamp.
        This doesn't include last_login, so logging in won't invalidate the token.
        """
        return (
            six.text_type(user.pk) + 
            six.text_type(timestamp) +
            six.text_type(user.is_verified) +
            six.text_type(user.email)
        )

email_verification_token = EmailVerificationTokenGenerator()
