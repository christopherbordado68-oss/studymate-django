from rest_framework.exceptions import AuthenticationFailed
from rest_framework_simplejwt.authentication import JWTAuthentication


class ActiveStudentJWTAuthentication(JWTAuthentication):
    """Reject existing JWTs after a student or instructor is deactivated."""

    def get_user(self, validated_token):
        user = super().get_user(validated_token)
        if user.role in ('student', 'instructor') and user.status != 'active':
            raise AuthenticationFailed('This account is inactive.')
        return user
