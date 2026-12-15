from django.contrib import admin
from django.urls import path, include
from django.conf import settings
from django.conf.urls.static import static
from django.views.generic import RedirectView

urlpatterns = [
    # 👇 URL secrète de l'admin (au lieu de "admin/")
    path("x-event-panel-8f3a/", admin.site.urls),

    # API DRF
    path("api/", include("core.urls")),

    # Web (templates)
    path("", include("core.urls_web")),

    # Redirections pour l'icône iOS
    path("apple-touch-icon.png", RedirectView.as_view(url="/static/apple-touch-icon.png")),
    path("apple-touch-icon-precomposed.png", RedirectView.as_view(url="/static/apple-touch-icon.png")),
]

# Fichiers média et statiques en développement
if settings.DEBUG:
    urlpatterns += static(settings.MEDIA_URL, document_root=settings.MEDIA_ROOT)
    urlpatterns += static(settings.STATIC_URL, document_root=settings.STATIC_ROOT)