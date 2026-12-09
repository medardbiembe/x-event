from django.contrib import admin
from django.urls import path, include
from django.conf import settings
from django.conf.urls.static import static
from django.views.generic import RedirectView

urlpatterns = [
    path("admin/", admin.site.urls),
    path("api/", include("core.urls")),        # API DRF
    path("", include("core.urls_web")),         # Web (templates)
    
    # 👇 Redirections pour l'icône iOS (iPhone)
    path("apple-touch-icon.png", RedirectView.as_view(url="/static/apple-touch-icon.png")),
    path("apple-touch-icon-precomposed.png", RedirectView.as_view(url="/static/apple-touch-icon.png")),
]

# Configuration pour servir les fichiers média et statiques en mode développement
if settings.DEBUG:
    urlpatterns += static(settings.MEDIA_URL, document_root=settings.MEDIA_ROOT)
    urlpatterns += static(settings.STATIC_URL, document_root=settings.STATIC_ROOT)