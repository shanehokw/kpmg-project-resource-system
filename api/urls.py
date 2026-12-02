from django.contrib.auth.decorators import login_not_required
from django.urls import path
from drf_spectacular.views import SpectacularAPIView, SpectacularSwaggerView

from api import views

app_name = "api"

urlpatterns = [
    # Public: the schema lists endpoints and shapes, never data. The site's
    # sign-in redirect would otherwise send API clients to the login page.
    path(
        "schema/",
        login_not_required(SpectacularAPIView.as_view()),
        name="schema",
    ),
    path(
        "docs/",
        login_not_required(SpectacularSwaggerView.as_view(url_name="api:schema")),
        name="docs",
    ),
    path("me/projects/", views.MyProjectsView.as_view(), name="my_projects"),
    path("me/timesheets/", views.MyTimesheetsView.as_view(), name="my_timesheets"),
    path(
        "me/pending-timesheets/",
        views.PendingTimesheetsView.as_view(),
        name="pending_timesheets",
    ),
    path("timesheets/", views.TimesheetCreateView.as_view(), name="timesheets"),
    path(
        "timesheets/<int:timesheet_id>/",
        views.TimesheetUpdateView.as_view(),
        name="timesheet",
    ),
    path("projects/", views.ProjectListView.as_view(), name="projects"),
    path(
        "projects/<int:project_id>/timesheets/",
        views.ProjectTimesheetsView.as_view(),
        name="project_timesheets",
    ),
    path(
        "timesheets/<int:timesheet_id>/approve/",
        views.TimesheetApproveView.as_view(),
        name="approve_timesheet",
    ),
    path(
        "timesheets/<int:timesheet_id>/reject/",
        views.TimesheetRejectView.as_view(),
        name="reject_timesheet",
    ),
]
