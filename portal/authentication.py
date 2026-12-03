import secrets

from rest_framework.exceptions import AuthenticationFailed
from rest_framework_simplejwt.authentication import JWTAuthentication


def password_fingerprint(user):
    """A short keyed hash of the user's current password hash.

    It changes whenever the password changes and can't be turned back into
    the password, so it is safe to put inside a login token.
    """
    return user.get_session_auth_hash()[:16]


class ActiveStudentJWTAuthentication(JWTAuthentication):
    """JWT login that also checks the account is still allowed in.

    - Deactivated students and instructors are rejected even if they still
      hold a token.
    - Tokens issued before the password was last changed (by the user, a
      password reset, or an admin) are rejected, so changing a password logs
      out every other session.
    """

    def get_user(self, validated_token):
        user = super().get_user(validated_token)
        if user.role in ('student', 'instructor') and user.status != 'active':
            raise AuthenticationFailed('This account is inactive.')

        token_fingerprint = str(validated_token.get('pwd', ''))
        if not secrets.compare_digest(token_fingerprint, password_fingerprint(user)):
            raise AuthenticationFailed('Your session has ended. Please log in again.')
        return user
