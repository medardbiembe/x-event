
from django.contrib import admin
from django.urls import path, include
from django.conf import settings
from django.conf.urls.static import static
from django.views.generic import RedirectView

urlpatterns = [
    # Administration Jazzmin avec URL personnalisée
    path("x-event-panel-8f3a/", admin.site.urls),

    # API REST
    path("api/", include("core.urls")),

    # Site public X_event
    path("", include("core.urls_web")),

    # Icônes iOS
    path(
        "apple-touch-icon.png",
        RedirectView.as_view(
            url="/static/apple-touch-icon.png",
            permanent=True
        )
    ),
    path(
        "apple-touch-icon-precomposed.png",
        RedirectView.as_view(
            url="/static/apple-touch-icon.png",
            permanent=True
        )
    ),
]

# Fichiers statiques et médias en développement
if settings.DEBUG:
    urlpatterns += static(
        settings.MEDIA_URL,
        document_root=settings.MEDIA_ROOT
    )
    urlpatterns += static(
        settings.STATIC_URL,
        document_root=settings.STATIC_ROOT
    )
