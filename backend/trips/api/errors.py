"""Gives every API error the same shape: a code, a message and any field errors."""

from rest_framework.exceptions import Throttled, ValidationError
from rest_framework.response import Response
from rest_framework.views import exception_handler

from ..errors import TripError


def handle_error(error, context):
    if isinstance(error, TripError):
        return Response({"code": error.code, "message": error.message}, status=error.status)
    response = exception_handler(error, context)
    if response is None:
        return None
    if isinstance(error, ValidationError):
        response.data = {
            "code": "invalid_input",
            "message": "Please check the highlighted fields.",
            "fields": {name: _first_message(detail) for name, detail in response.data.items()},
        }
    elif isinstance(error, Throttled):
        response.data = {
            "code": "too_many_requests",
            "message": "Too many requests. Please wait a minute and try again.",
        }
    else:
        response.data = {"code": "error", "message": str(error)}
    return response


def _first_message(detail) -> str:
    while isinstance(detail, (dict, list)):
        detail = next(iter(detail.values() if isinstance(detail, dict) else detail))
    return str(detail)
