import io
import logging

import qrcode
from django.conf import settings
from django.core.mail import EmailMultiAlternatives
from django.template.loader import render_to_string

from .models import Ticket
from .pdf_generator import generate_ticket_pdf  # 👈 Import du générateur

logger = logging.getLogger(__name__)


def generate_qr_png(ticket: Ticket) -> bytes:
    img = qrcode.make(ticket.code)
    buf = io.BytesIO()
    img.save(buf, format="PNG")
    return buf.getvalue()


def send_ticket_email(ticket: Ticket) -> bool:
    event = ticket.ticket_type.event
    buyer = ticket.order.buyer

    if not buyer.email:
        logger.warning("Pas d'email pour le buyer %s", buyer.pk)
        return False

    # 1. Générer le QR Code
    qr_bytes = generate_qr_png(ticket)

    # 2. Générer le PDF complet
    try:
        pdf_bytes = generate_ticket_pdf(ticket, qr_bytes)
    except Exception:
        logger.exception("Erreur generation PDF pour ticket %s", ticket.code)
        return False

    # 3. Préparer l'email
    context = {"ticket": ticket, "event": event, "buyer": buyer}
    subject = f"Votre billet pour {event.title}"
    text_body = (
        f"Bonjour {buyer.first_name or buyer.username},\n\n"
        f"Merci pour votre achat.\n\n"
        f"Votre billet est en pièce jointe (format PDF). Il contient votre QR Code d'accès.\n\n"
        f"Evenement : {event.title}\n"
        f"Date : {event.starts_at:%d/%m/%Y a %H:%M}\n"
        f"Lieu : {event.venue or event.city or 'A confirmer'}\n"
        f"Porteur : {ticket.holder_name}\n\n"
        f"A bientot,\nL'equipe X_event"
    )

    try:
        html_body = render_to_string("emails/ticket.html", context)
    except Exception:
        html_body = None

    msg = EmailMultiAlternatives(
        subject=subject,
        body=text_body,
        from_email=settings.DEFAULT_FROM_EMAIL,
        to=[buyer.email],
    )
    if html_body:
        msg.attach_alternative(html_body, "text/html")

    # 4. Joindre le PDF
    msg.attach(f"billet-{ticket.code[:8]}.pdf", pdf_bytes, "application/pdf")

    try:
        msg.send(fail_silently=False)
        logger.info("Email avec PDF envoye pour ticket %s a %s", ticket.code, buyer.email)
        return True
    except Exception:
        logger.exception("Echec envoi email pour ticket %s", ticket.code)
        return False


def send_order_tickets_email(order) -> int:
    sent = 0
    for ticket in order.tickets.all():
        if send_ticket_email(ticket):
            sent += 1
    return sent