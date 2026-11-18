from rest_framework.permissions import BasePermission


class IsAdmin(BasePermission):
    """Allows access only to authenticated users with role == 'admin'."""

    message = 'Admin access required'

    def has_permission(self, request, view):
        return bool(
            request.user
            and request.user.is_authenticated
            and request.user.role == 'admin'
        )


class IsInstructor(BasePermission):
    """Allows only instructor accounts to manage teaching content."""

    message = 'Instructor access required'

    def has_permission(self, request, view):
        return bool(
            request.user
            and request.user.is_authenticated
            and request.user.role == 'instructor'
        )
