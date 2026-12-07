"""URL проекта."""

from django.conf import settings
from django.conf.urls.static import static
from django.contrib import admin
from django.contrib.admin.views.decorators import staff_member_required
from django.urls import path
from django.views.static import serve

from bot.views import health

urlpatterns = [
    path("admin/", admin.site.urls),
    path("health/", health),
]

if settings.DEBUG:
    # Локально: фото отдаём как обычно.
    urlpatterns += static(settings.MEDIA_URL, document_root=settings.MEDIA_ROOT)
else:
    # На сервере: фото только после входа в админку, публично не доступны.
    urlpatterns += [
        path(
            "media/<path:path>",
            staff_member_required(serve),
            {"document_root": settings.MEDIA_ROOT},
        ),
    ]
