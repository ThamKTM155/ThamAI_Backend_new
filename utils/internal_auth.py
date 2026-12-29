"""Server-side authentication helpers for the private MemoryAI -> /ai hop.

The helper validates a Bearer token using constant-time comparison. It does
not log, return, or include credential values in exceptions.
"""

import hmac
import os


TOKEN_ENV_VAR = "THAMAI_INTERNAL_API_TOKEN"
MIN_TOKEN_LENGTH = 32


class InternalAuthConfigurationError(RuntimeError):
    """Raised when the expected internal token is missing or unsafe."""


def _validate_token(token):
    if not isinstance(token, str):
        raise InternalAuthConfigurationError("Internal authentication token is invalid")
    if len(token) < MIN_TOKEN_LENGTH:
        raise InternalAuthConfigurationError("Internal authentication token is invalid")
    if not token.isascii() or any(ord(char) < 33 or ord(char) > 126 for char in token):
        raise InternalAuthConfigurationError("Internal authentication token is invalid")
    return token


def get_configured_internal_token(environ=None):
    """Load and validate the expected token without exposing its value."""
    source = os.environ if environ is None else environ
    token = source.get(TOKEN_ENV_VAR)

    if token is None or token == "":
        raise InternalAuthConfigurationError("Internal authentication token is not configured")

    return _validate_token(token)


def verify_internal_authorization(authorization_header, expected_token=None, environ=None):
    """Return True only for an exact, valid `Bearer <token>` header.

    If `expected_token` is omitted, the token is loaded from the environment.
    Malformed or absent request headers return False. Missing/invalid server
    configuration raises InternalAuthConfigurationError (fail closed).
    """
    expected = (
        _validate_token(expected_token)
        if expected_token is not None
        else get_configured_internal_token(environ=environ)
    )

    if not isinstance(authorization_header, str):
        return False

    prefix = "Bearer "
    if not authorization_header.startswith(prefix):
        return False

    supplied = authorization_header[len(prefix):]
    if not supplied or not supplied.isascii():
        return False
    if any(ord(char) < 33 or ord(char) > 126 for char in supplied):
        return False

    return hmac.compare_digest(supplied, expected)
