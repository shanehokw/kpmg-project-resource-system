"""Shared helpers for template views, and the home page.

Views stay thin (ADR 0001): they gate by role, parse input, call a service or
selector and render. NotFound and NotAllowed become 404 and 403 in
`core.middleware`; the helpers here show the other domain errors to the user.
"""

from collections.abc import Callable
from functools import wraps

from django import forms
from django.contrib import messages
from django.core.exceptions import PermissionDenied
from django.core.paginator import Page, Paginator
from django.http import HttpRequest, HttpResponse
from django.shortcuts import redirect

from accounts.models import UserRole
from core.exceptions import DomainError

PAGE_SIZE = 20
PAGE_PARAMETER = "page"

HOME_URL_BY_ROLE = {
    UserRole.ADMIN: "projects:list",
    UserRole.PM: "timesheets:pending",
    UserRole.CONSULTANT: "timesheets:dashboard",
}


def role_required(*roles: UserRole) -> Callable:
    """Allow only active users with one of `roles`; everyone else gets 403.

    A coarse gate for a clean early failure. Services still check the actor's
    rights on every call.
    """

    def decorator(view: Callable) -> Callable:
        @wraps(view)
        def wrapper(request: HttpRequest, *args, **kwargs) -> HttpResponse:
            if not (request.user.is_active and request.user.role in roles):
                raise PermissionDenied
            return view(request, *args, **kwargs)

        return wrapper

    return decorator


def add_error_to_form(form: forms.Form, error: DomainError) -> None:
    """Show a domain error next to its field, or at the top of the form.

    A form whose field names differ from the service's sets
    `service_field_names`, such as {"password": "password2"}.
    """
    field_names = getattr(form, "service_field_names", {})
    field = field_names.get(error.field, error.field)
    form.add_error(field if field in form.fields else None, error.message)


def show_error(request: HttpRequest, error: DomainError) -> None:
    """Show a domain error as a message on the next page."""
    messages.error(request, error.message)


def paginate(request: HttpRequest, items) -> Page:
    """Return the page of `items` named by the `page` query parameter."""
    return Paginator(items, PAGE_SIZE).get_page(request.GET.get(PAGE_PARAMETER))


def show_home(request: HttpRequest) -> HttpResponse:
    """Send each person to the page they use most."""
    return redirect(HOME_URL_BY_ROLE[UserRole(request.user.role)])
