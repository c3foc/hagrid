from django.urls import path

from . import views

urlpatterns = [
    path("", views.engelsystem_shifts, name="engelsystem_shifts"),
    path("pdf/", views.engelsystem_shift_pdf, name="engelsystem_shift_pdf"),
]
