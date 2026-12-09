from datetime import timedelta
import logging

from django.db import transaction
from django.db.models import F
from django.utils import timezone

from .models import (AuditLog, ControllerAccess, Event, Order, Payment, Ticket,
                     TicketType)
from .emails import send_order_tickets_email

ORDER_TTL = timedelta(minutes=15)

logger = logging.getLogger(__name__)


class BusinessError(Exception):
    pass


@transaction.atomic
def create_order(buyer, ticket_type_id, quantity, idempotency_key):
    """Réserve le stock sous verrou : deux clients ne peuvent pas prendre le dernier billet."""
    existing = Order.objects.filter(idempotency_key=idempotency_key).first()
    if existing:
        return existing  # même requête rejouée : même commande

    if not 1 <= quantity <= 10:
        raise BusinessError("Quantité invalide.")
    tt = (TicketType.objects.select_for_update()
          .select_related("event").get(pk=ticket_type_id))
    now = timezone.now()
    if tt.event.status != Event.Status.PUBLISHED:
        raise BusinessError("Événement non disponible.")
    if (tt.sales_start and now < tt.sales_start) or (tt.sales_end and now > tt.sales_end):
        raise BusinessError("Vente fermée pour cette catégorie.")
    if tt.available < quantity:
        raise BusinessError("Plus assez de billets disponibles.")

    TicketType.objects.filter(pk=tt.pk).update(sold=F("sold") + quantity)
    return Order.objects.create(
        buyer=buyer, ticket_type=tt, quantity=quantity,
        total=tt.price * quantity, idempotency_key=idempotency_key,
        expires_at=now + ORDER_TTL,
    )


@transaction.atomic
def expire_orders():
    """À lancer toutes les minutes (cron / Celery) : libère le stock des commandes impayées."""
    late = (Order.objects.select_for_update()
            .filter(status=Order.Status.PENDING, expires_at__lt=timezone.now()))
    for order in late:
        TicketType.objects.filter(pk=order.ticket_type_id).update(sold=F("sold") - order.quantity)
        order.status = Order.Status.EXPIRED
        order.save(update_fields=["status"])


@transaction.atomic
def confirm_payment(order_id, provider, provider_ref, amount, provider_status, raw=None):
    """
    Appelé par le webhook du prestataire APRÈS vérification de sa signature,
    et idéalement après un appel de contrôle à son API (statut réel du paiement).
    Aucun billet n'existe avant cette confirmation.
    """
    order = Order.objects.select_for_update().get(pk=order_id)
    if order.status == Order.Status.PAID:
        return order  # webhook rejoué : aucun double billet

    payment, created = Payment.objects.get_or_create(
        provider_ref=provider_ref,
        defaults=dict(order=order, provider=provider, amount=amount, raw=raw or {}),
    )
    if not created:
        return order

    if provider_status != "success" or amount != order.total:
        payment.status = Payment.Status.FAILED
        payment.save(update_fields=["status"])
        order.status = Order.Status.FAILED
        order.save(update_fields=["status"])
        AuditLog.objects.create(action="payment_failed", target=f"order:{order.pk}")
        return order

    payment.status = Payment.Status.SUCCESS
    payment.save(update_fields=["status"])

    if order.status == Order.Status.EXPIRED:
        # Payé après expiration : à traiter à la main (remboursement ou réattribution).
        AuditLog.objects.create(action="paid_after_expiry", target=f"order:{order.pk}")
        return order

    order.status = Order.Status.PAID
    order.save(update_fields=["status"])
    name = order.buyer.get_full_name() or order.buyer.username
    Ticket.objects.bulk_create([
        Ticket(order=order, ticket_type=order.ticket_type, holder_name=name)
        for _ in range(order.quantity)
    ])
    AuditLog.objects.create(action="order_paid", target=f"order:{order.pk}")

    # Envoi des billets par email (non bloquant : le paiement ne doit jamais
    # echouer a cause de l'email). Les erreurs sont loggees, pas propagees.
    try:
        sent = send_order_tickets_email(order)
        logger.info(
            "Emails billets envoyes pour order %s : %s/%s",
            order.pk, sent, order.quantity,
        )
    except Exception:
        logger.exception(
            "Echec envoi emails billets pour order %s", order.pk
        )

    return order


@transaction.atomic
def scan_ticket(code, controller):
    """Vérification côté serveur : un QR Code ne passe qu'une seule fois."""
    try:
        ticket = (Ticket.objects.select_for_update()
                  .select_related("ticket_type__event").get(code=code))
    except Ticket.DoesNotExist:
        return {"ok": False, "reason": "unknown"}

    event = ticket.ticket_type.event
    allowed = ControllerAccess.objects.filter(user=controller, event=event, active=True).exists()
    if not allowed:
        return {"ok": False, "reason": "not_your_event"}
    if ticket.status != Ticket.Status.VALID:
        return {"ok": False, "reason": ticket.status}  # used, cancelled, refunded

    ticket.status = Ticket.Status.USED
    ticket.used_at = timezone.now()
    ticket.used_by = controller
    ticket.save(update_fields=["status", "used_at", "used_by"])
    return {"ok": True, "holder": ticket.holder_name, "category": ticket.ticket_type.name}