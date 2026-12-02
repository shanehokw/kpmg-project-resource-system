"""User-management pages for Administrators and every user's API token page.

Each view parses input, calls a service or selector and renders a page.
"""

from django.contrib import messages
from django.http import HttpRequest, HttpResponse
from django.shortcuts import redirect, render
from django.views.decorators.cache import never_cache
from django.views.decorators.http import require_http_methods, require_POST

from accounts import services
from accounts.forms import EditUserForm, NewUserForm, PasswordForm
from accounts.models import User, UserRole
from accounts.selectors import get_api_token_created_at, get_user, list_users
from audit.models import AuditChannel
from core.exceptions import DomainError
from core.views import add_error_to_form, paginate, role_required, show_error

CHANNEL = AuditChannel.UI
EDIT_URL = "accounts:edit"

MESSAGE_CREATED = "User {username} created."
MESSAGE_UPDATED = "User {username} updated."
MESSAGE_PASSWORD_SET = "Password changed for {username}."
MESSAGE_DEACTIVATED = "{username} is deactivated and can no longer sign in."
MESSAGE_REACTIVATED = "{username} can sign in again."


def _render_edit(
    request: HttpRequest,
    user: User,
    *,
    form: EditUserForm | None = None,
    password_form: PasswordForm | None = None,
) -> HttpResponse:
    return render(
        request,
        "accounts/user_edit.html",
        {
            "managed_user": user,
            "form": form
            or EditUserForm(
                user=user,
                actor=request.user,
                initial={
                    "first_name": user.first_name,
                    "last_name": user.last_name,
                    "email": user.email,
                    "role": user.role,
                },
            ),
            "password_form": password_form or PasswordForm(),
            "is_self": user.pk == request.user.pk,
        },
    )


@role_required(UserRole.ADMIN)
def list_all_users(request: HttpRequest) -> HttpResponse:
    return render(
        request, "accounts/user_list.html", {"page": paginate(request, list_users())}
    )


@role_required(UserRole.ADMIN)
def create_user(request: HttpRequest) -> HttpResponse:
    form = NewUserForm(request.POST or None)
    if request.method == "POST" and form.is_valid():
        try:
            user = services.create_user(
                actor=request.user,
                username=form.cleaned_data["username"],
                password=form.cleaned_data["password1"],
                role=UserRole(form.cleaned_data["role"]),
                first_name=form.cleaned_data["first_name"],
                last_name=form.cleaned_data["last_name"],
                email=form.cleaned_data["email"],
                channel=CHANNEL,
            )
        except DomainError as error:
            add_error_to_form(form, error)
        else:
            messages.success(request, MESSAGE_CREATED.format(username=user.username))
            return redirect("accounts:list")
    return render(request, "accounts/user_new.html", {"form": form})


@role_required(UserRole.ADMIN)
def edit_user(request: HttpRequest, user_id: int) -> HttpResponse:
    """Change a user's name, email and role; the page also sets passwords."""
    user = get_user(user_id=user_id)
    if request.method != "POST":
        return _render_edit(request, user)

    form = EditUserForm(
        request.POST,
        user=user,
        actor=request.user,
        initial={"role": user.role},
    )
    if form.is_valid():
        try:
            user = services.update_user(
                actor=request.user,
                user=user,
                changes=form.cleaned_data,
                channel=CHANNEL,
            )
        except DomainError as error:
            add_error_to_form(form, error)
        else:
            messages.success(request, MESSAGE_UPDATED.format(username=user.username))
            return redirect(EDIT_URL, user_id=user.pk)
    return _render_edit(request, user, form=form)


@require_POST
@role_required(UserRole.ADMIN)
def set_password(request: HttpRequest, user_id: int) -> HttpResponse:
    user = get_user(user_id=user_id)
    password_form = PasswordForm(request.POST)
    if password_form.is_valid():
        try:
            services.set_user_password(
                actor=request.user,
                user=user,
                password=password_form.cleaned_data["password1"],
                channel=CHANNEL,
            )
        except DomainError as error:
            add_error_to_form(password_form, error)
        else:
            messages.success(
                request, MESSAGE_PASSWORD_SET.format(username=user.username)
            )
            return redirect(EDIT_URL, user_id=user.pk)
    return _render_edit(request, user, password_form=password_form)


@require_POST
@role_required(UserRole.ADMIN)
def deactivate_user(request: HttpRequest, user_id: int) -> HttpResponse:
    user = get_user(user_id=user_id)
    try:
        services.deactivate_user(actor=request.user, user=user, channel=CHANNEL)
    except DomainError as error:
        show_error(request, error)
    else:
        messages.success(request, MESSAGE_DEACTIVATED.format(username=user.username))
    return redirect(EDIT_URL, user_id=user.pk)


@require_POST
@role_required(UserRole.ADMIN)
def reactivate_user(request: HttpRequest, user_id: int) -> HttpResponse:
    user = get_user(user_id=user_id)
    try:
        services.reactivate_user(actor=request.user, user=user, channel=CHANNEL)
    except DomainError as error:
        show_error(request, error)
    else:
        messages.success(request, MESSAGE_REACTIVATED.format(username=user.username))
    return redirect(EDIT_URL, user_id=user.pk)


@never_cache
@require_http_methods(["GET", "POST"])
def show_api_token(request: HttpRequest) -> HttpResponse:
    """Any signed-in user generates or regenerates their own API token.

    The new key is rendered in the POST response only, never stored in the
    session or shown again; `never_cache` keeps it out of browser caches.
    """
    new_key = None
    if request.method == "POST":
        try:
            new_key = services.regenerate_api_token(actor=request.user, channel=CHANNEL)
        except DomainError as error:
            show_error(request, error)
    return render(
        request,
        "accounts/api_token.html",
        {
            "new_key": new_key,
            "created_at": get_api_token_created_at(user=request.user),
        },
    )
