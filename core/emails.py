import io
import os
import base64
import logging

import qrcode
from django.conf import settings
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

    # 3. Préparer l'email (HTML)
    context = {"ticket": ticket, "event": event, "buyer": buyer}
    subject = f"Votre billet pour {event.title}"
    
    try:
        html_body = render_to_string("emails/ticket.html", context)
    except Exception:
        html_body = None

    # 4. Envoi via l'API Brevo (Port 443, jamais bloqué par Render)
    try:
        import sib_api_v3_sdk
        
        configuration = sib_api_v3_sdk.Configuration()
        configuration.api_key['api-key'] = os.getenv("BREVO_API_KEY", "")

        api_instance = sib_api_v3_sdk.TransactionalEmailsApi(sib_api_v3_sdk.ApiClient(configuration))

        # Encodage du PDF en Base64
        pdf_base64 = base64.b64encode(pdf_bytes).decode('utf-8')

        send_smtp_email = sib_api_v3_sdk.SendSmtpEmail(
            to=[{"email": buyer.email}],
            sender={"name": "X_event", "email": "x_event243@outlook.com"},
            subject=subject,
            html_content=html_body,
            attachment=[{
                "content": pdf_base64,
                "name": f"billet-{ticket.code[:8]}.pdf"
            }]
        )

        api_instance.send_transac_email(send_smtp_email)
        logger.info("Email avec PDF envoye pour ticket %s a %s", ticket.code, buyer.email)
        return True

    except Exception as e:
        import traceback
        print("=========================================")
        print("ERREUR ENVOI BILLET BREVO :", str(e))
        print(traceback.format_exc())
        print("=========================================")
        logger.exception("Echec envoi email pour ticket %s", ticket.code)
        return False


def send_order_tickets_email(order) -> int:
    sent = 0
    for ticket in order.tickets.all():
        if send_ticket_email(ticket):
            sent += 1
    return sent