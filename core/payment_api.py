"""
API de paiement - Simulation Mobile Money.
Prêt à être branché sur FlexPay, CinetPay ou Stripe.
"""
from rest_framework import status
from rest_framework.decorators import api_view, permission_classes
from rest_framework.permissions import AllowAny, IsAuthenticated
from rest_framework.response import Response
from rest_framework.views import APIView

from . import services
from .models import Order


class StartPayment(APIView):
    """
    Démarre un paiement pour une commande.
    En simulation, on confirme immédiatement le paiement pour tester le flux.
    """
    permission_classes = [IsAuthenticated]

    def post(self, request, pk):
        try:
            order = Order.objects.get(pk=pk, buyer=request.user)
        except Order.DoesNotExist:
            return Response(
                {"detail": "Commande introuvable."},
                status=status.HTTP_404_NOT_FOUND,
            )

        provider = request.data.get("provider", "mpesa")
        phone = request.data.get("phone", "")

        if not phone:
            return Response(
                {"detail": "Numéro de téléphone requis."},
                status=status.HTTP_400_BAD_REQUEST,
            )

        # ⚠️ SIMULATION : On confirme le paiement immédiatement.
        # En production, on appellerait l'API de FlexPay/CinetPay ici.
        order = services.confirm_payment(
            order_id=order.pk,
            provider=provider,
            provider_ref=f"sim-{provider}-{order.pk}",
            amount=order.total,
            provider_status="success",
            raw={"phone": phone, "simulated": True},
        )

        return Response({
            "order_id": order.pk,
            "status": order.status,
            "detail": "Paiement simulé confirmé avec succès.",
        })


@api_view(["POST"])
@permission_classes([AllowAny])
def payment_webhook(request, provider_name):
    """
    Webhook appelé par le provider (FlexPay, Stripe, etc.).
    En production, il faut vérifier la signature du provider ici.
    """
    return Response(
        {"detail": f"Webhook {provider_name} reçu. (Simulation)"},
        status=status.HTTP_200_OK,
    )