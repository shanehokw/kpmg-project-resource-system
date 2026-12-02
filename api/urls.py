from django.urls import path

from api import views

app_name = "api"

urlpatterns = [
    path("me/projects/", views.MyProjectsView.as_view(), name="my_projects"),
    path("timesheets/", views.TimesheetCreateView.as_view(), name="timesheets"),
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
