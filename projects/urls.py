from django.urls import path

from projects import views

app_name = "projects"

urlpatterns = [
    path("", views.list_projects, name="list"),
    path("new/", views.create_project, name="new"),
    path("<int:project_id>/", views.show_project, name="detail"),
    path("<int:project_id>/edit/", views.edit_project, name="edit"),
    path(
        "<int:project_id>/assignments/",
        views.add_assignment,
        name="add_assignment",
    ),
    path(
        "assignments/<int:assignment_id>/end/",
        views.end_assignment,
        name="end_assignment",
    ),
]
