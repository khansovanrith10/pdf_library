"""Staff admin portal URL routes for uploading and managing PDF books."""

from django.urls import path

from . import portal_views

app_name = 'portal'

urlpatterns = [
    path('login/', portal_views.portal_login, name='login'),
    path('logout/', portal_views.portal_logout, name='logout'),
    path('', portal_views.dashboard, name='dashboard'),
    path('upload/', portal_views.book_upload, name='upload'),
    path('books/<int:pk>/edit/', portal_views.book_edit, name='edit'),
    path('books/<int:pk>/toggle-publish/', portal_views.book_toggle_publish, name='toggle_publish'),
    path('books/<int:pk>/delete/', portal_views.book_delete, name='delete'),
    path('categories/', portal_views.category_manage, name='categories'),
    path('categories/<int:pk>/delete/', portal_views.category_delete, name='category_delete'),
]
