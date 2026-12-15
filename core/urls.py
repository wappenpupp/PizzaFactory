from django.urls import path

from . import views

urlpatterns = [
    path("", views.home, name="home"),
    path("terv/<str:short_name>/", views.company_plan, name="company_plan"),
    path("sutes/<str:short_name>/<str:date>/", views.bake_list, name="bake_list"),
    path("elszamolas/<int:year>/<int:month>/", views.settlement, name="settlement"),
    path("szamla/<int:pk>/", views.shared_cost_invoice, name="shared_cost_invoice"),
    path("jogi/", views.legal_list, name="legal_list"),
    path("jogi/<int:pk>/", views.legal_file, name="legal_file"),
    path("jogi/helyisegbeosztas/", views.floor_plan, name="floor_plan"),
    path("jogi/helyisegbeosztas/legujabb/", views.floor_plan_latest, name="floor_plan_latest"),
]
