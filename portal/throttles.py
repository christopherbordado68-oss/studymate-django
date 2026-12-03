"""Rate limits for the public (no-login) endpoints.

Rates live in settings.REST_FRAMEWORK['DEFAULT_THROTTLE_RATES']. A blocked
request gets HTTP 429 with an `error` message saying how long to wait.
"""
import hashlib

from rest_framework.throttling import SimpleRateThrottle


class _IdentifierThrottle(SimpleRateThrottle):
    """Counts attempts per network address AND per email/ID typed in the form.

    Many students share one school network address, so counting by address
    alone would lock out a whole class. Counting per account still stops
    someone from guessing one account's password over and over.
    """

    field = 'email'

    def get_cache_key(self, request, view):
        identifier = str(request.data.get(self.field) or '').strip().lower()
        # Hash it so raw email addresses are never used as cache keys.
        digest = hashlib.sha256(identifier.encode()).hexdigest()[:32]
        return self.cache_format % {'scope': self.scope, 'ident': f'{self.get_ident(request)}:{digest}'}


class LoginThrottle(_IdentifierThrottle):
    scope = 'login'


class PasswordResetThrottle(_IdentifierThrottle):
    scope = 'password_reset'


class SignupThrottle(SimpleRateThrottle):
    """Limits how many accounts one network address can create per hour."""

    scope = 'signup'

    def get_cache_key(self, request, view):
        return self.cache_format % {'scope': self.scope, 'ident': self.get_ident(request)}
