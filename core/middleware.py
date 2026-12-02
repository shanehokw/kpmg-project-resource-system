from django.core.exceptions import PermissionDenied
from django.http import Http404

from core.exceptions import NotAllowed, NotFound


class DomainErrorMiddleware:
    """Map NotFound to 404 and NotAllowed to 403 for template views (ADR 0006).

    Other domain errors (rule violations and conflicts) need the page's context
    to show a useful message, so each view handles those itself. The API has
    its own exception handler and never reaches this middleware.
    """

    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        return self.get_response(request)

    def process_exception(self, request, exception):
        if isinstance(exception, NotFound):
            raise Http404(exception.message) from exception
        if isinstance(exception, NotAllowed):
            raise PermissionDenied(exception.message) from exception
        return None
