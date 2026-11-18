from rest_framework.views import exception_handler


def error_key_exception_handler(exc, context):
    """
    The existing frontend (carried over from the Node version) reads
    `data.error` for API error messages. DRF's built-in exceptions
    (permission denials, auth failures, etc.) return `detail` instead —
    this normalizes those responses to also include `error` so no
    frontend JS needs to change.
    """
    response = exception_handler(exc, context)
    if response is not None and isinstance(response.data, dict) and 'detail' in response.data:
        response.data['error'] = str(response.data['detail'])
    return response
