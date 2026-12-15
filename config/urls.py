from django.contrib import admin
from django.urls import path, include
from django.conf import settings
from django.conf.urls.static import static
from django.views.generic import RedirectView

urlpatterns = [
    path("x-event-panel-8f3a/", admin.site.urls),
    path("api/", include("core.urls")),
    path("", include("core.urls_web")),
    path("apple-touch-icon.png", RedirectView.as_view(url="/static/apple-touch-icon.png")),
    path("apple-touch-icon-precomposed.png", RedirectView.as_view(url="/static/apple-touch-icon.png")),
]

# En dev uniquement : servir les médias (les statiques sont gérés par staticfiles)
if settings.DEBUG:
    urlpatterns += static(settings.MEDIA_URL, document_root=settings.MEDIA_ROOT)