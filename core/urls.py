from django.urls import include, path
from rest_framework.routers import SimpleRouter
from rest_framework_simplejwt.views import TokenObtainPairView, TokenRefreshView

from . import views
from .payment_api import StartPayment, payment_webhook

router = SimpleRouter()
router.register("organizer/events", views.OrganizerEventViewSet, basename="organizer-event")

urlpatterns = [
    # Compte
    path("auth/register/", views.RegisterView.as_view()),
    path("auth/token/", TokenObtainPairView.as_view()),
    path("auth/token/refresh/", TokenRefreshView.as_view()),
    path("me/", views.MeView.as_view()),

    # Public
    path("events/", views.PublicEventList.as_view()),
    path("events/<int:pk>/", views.PublicEventDetail.as_view()),

    # Client
    path("orders/", views.OrderListCreate.as_view()),
    path("orders/<int:pk>/pay/", StartPayment.as_view()),
    path("tickets/", views.MyTickets.as_view()),

    # Organisateur
    path("organizer/controllers/", views.OrganizerControllers.as_view()),
    path("organizer/controllers/<int:pk>/", views.OrganizerControllerDetail.as_view()),
    path("", include(router.urls)),

    # Contrôleur
    path("checkin/scan/", views.ScanView.as_view()),

    # Prestataires de paiement (appelé par eux, pas par le navigateur)
    path("webhooks/<str:provider_name>/", payment_webhook),
]
