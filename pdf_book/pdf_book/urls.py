"""URL configuration for pdf_book project."""

from pathlib import Path

from django.conf import settings
from django.contrib import admin
from django.urls import include, path, re_path
from django.views.static import serve

urlpatterns = [
    path('i18n/', include('django.conf.urls.i18n')),
    path('admin/', admin.site.urls),
    path('portal/', include('books.portal_urls', namespace='portal')),
    path('', include('books.urls', namespace='library')),
]

# Only covers are public by URL. PDFs go through the preview and download views,
# which hide unpublished books.
def serve_cover(request, path):
    return serve(request, path, document_root=Path(settings.MEDIA_ROOT) / 'covers')


urlpatterns += [re_path(r'^media/covers/(?P<path>.*)$', serve_cover)]
