"""Public URL routes for the PDF Book library."""

from django.urls import path

from . import views

app_name = 'library'

urlpatterns = [
    path('', views.home, name='home'),
    path('favorites/', views.favorites, name='favorites'),
    path('books/<slug:slug>/', views.book_detail, name='book_detail'),
    path('books/<slug:slug>/download/', views.book_download, name='book_download'),
    path('books/<slug:slug>/preview/', views.book_preview, name='book_preview'),
]
