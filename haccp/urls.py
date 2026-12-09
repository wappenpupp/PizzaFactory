from django.urls import path

from . import views

app_name = "haccp"
urlpatterns = [
    path("", views.dashboard, name="dashboard"),
    path("homerseklet/", views.temp_sheet, name="temp_sheet"),
    path("takaritas/", views.cleaning_sheet, name="cleaning_sheet"),
    path("allergenek/<str:short_name>/", views.allergens, name="allergens"),
    path("naplo/<slug:slug>/", views.log_list, name="log_list"),
    path("naplo/<slug:slug>/uj/", views.log_new, name="log_new"),
    path("sajat/<int:pk>/", views.custom_list, name="custom_list"),
    path("sajat/<int:pk>/uj/", views.custom_new, name="custom_new"),
]
