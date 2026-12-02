from django.urls import path

from accounts import views

app_name = "accounts"

urlpatterns = [
    path("", views.list_all_users, name="list"),
    path("new/", views.create_user, name="new"),
    path("<int:user_id>/", views.edit_user, name="edit"),
    path("<int:user_id>/password/", views.set_password, name="set_password"),
    path("<int:user_id>/deactivate/", views.deactivate_user, name="deactivate"),
    path("<int:user_id>/reactivate/", views.reactivate_user, name="reactivate"),
]
