from django.urls import path

from . import views

urlpatterns = [
    path("", views.home, name="home"),
    path("terv/<str:short_name>/", views.company_plan, name="company_plan"),
    path("elszamolas/<int:year>/<int:month>/", views.settlement, name="settlement"),
]
