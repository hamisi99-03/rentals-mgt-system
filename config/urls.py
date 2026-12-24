from django.conf import settings
from django.contrib import admin
from django.urls import include, path, re_path
from django.views.static import serve

handler500 = "core.views.server_error"

urlpatterns = [
    path("admin/", admin.site.urls),
    path("", include("property.urls")),
    path("", include("billing.urls")),
    path("", include("payments.urls")),
    path("", include("operations.urls")),
    path("", include("reports.urls")),
    path("", include("core.urls")),
    # Uploaded logos and documents are served locally; the app is offline-only.
    re_path(r"^media/(?P<path>.*)$", serve, {"document_root": settings.MEDIA_ROOT}),
]
