from django.urls import path

from timesheets import views

app_name = "timesheets"

urlpatterns = [
    path("", views.show_dashboard, name="dashboard"),
    path("new/", views.record_timesheet, name="new"),
    path("pending/", views.list_pending, name="pending"),
    path("<int:timesheet_id>/", views.show_timesheet, name="detail"),
    path("<int:timesheet_id>/edit/", views.edit_timesheet, name="edit"),
    path("<int:timesheet_id>/submit/", views.submit_timesheet, name="submit"),
    path("<int:timesheet_id>/delete/", views.delete_timesheet, name="delete"),
    path("<int:timesheet_id>/approve/", views.approve_timesheet, name="approve"),
    path("<int:timesheet_id>/reject/", views.reject_timesheet, name="reject"),
]
