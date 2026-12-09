import io
from reportlab.lib.pagesizes import A4
from reportlab.pdfgen import canvas
from reportlab.lib.utils import ImageReader
from reportlab.lib import colors
from reportlab.lib.units import cm

def generate_ticket_pdf(ticket, qr_image_bytes):
    """
    Génère un PDF contenant les infos du billet et le QR Code.
    Retourne les bytes du PDF.
    """
    buffer = io.BytesIO()
    p = canvas.Canvas(buffer, pagesize=A4)
    width, height = A4

    # Couleurs de la charte X_event
    brand_green = colors.HexColor('#0A4533')
    lime_green = colors.HexColor('#C8F366')
    offwhite = colors.HexColor('#F7F6F5')

    # --- EN-TÊTE (Bandeau vert) ---
    p.setFillColor(brand_green)
    p.rect(0, height - 6*cm, width, 6*cm, fill=True, stroke=False)
    
    # Texte de l'en-tête
    p.setFillColor(offwhite)
    p.setFont("Helvetica-Bold", 30)
    p.drawString(2*cm, height - 3*cm, "X_event")
    
    p.setFont("Helvetica", 16)
    p.drawString(2*cm, height - 4*cm, "Votre billet d'accès")

    # --- CORPS DU BILLET ---
    # Fond gris clair
    p.setFillColor(offwhite)
    p.rect(2*cm, height - 20*cm, width - 4*cm, 13*cm, fill=True, stroke=False)

    # Titre de l'événement
    p.setFillColor(brand_green)
    p.setFont("Helvetica-Bold", 24)
    event_title = ticket.ticket_type.event.title
    # Si le titre est trop long, on le coupe (simple)
    if len(event_title) > 40:
        event_title = event_title[:37] + "..."
    p.drawString(3*cm, height - 9*cm, event_title)

    # Infos
    p.setFont("Helvetica", 14)
    event = ticket.ticket_type.event
    
    # Date
    p.setFont("Helvetica-Bold", 12)
    p.drawString(3*cm, height - 11*cm, "DATE & HEURE")
    p.setFont("Helvetica", 12)
    p.drawString(3*cm, height - 12*cm, event.starts_at.strftime("%d/%m/%Y à %H:%M"))

    # Lieu
    p.setFont("Helvetica-Bold", 12)
    p.drawString(9*cm, height - 11*cm, "LIEU")
    p.setFont("Helvetica", 12)
    lieu = event.venue or event.city or "En ligne"
    p.drawString(9*cm, height - 12*cm, lieu)

    # Catégorie
    p.setFont("Helvetica-Bold", 12)
    p.drawString(3*cm, height - 14*cm, "CATÉGORIE")
    p.setFont("Helvetica", 12)
    p.drawString(3*cm, height - 15*cm, ticket.ticket_type.name)

    # Porteur
    p.setFont("Helvetica-Bold", 12)
    p.drawString(9*cm, height - 14*cm, "PORTEUR")
    p.setFont("Helvetica", 12)
    p.drawString(9*cm, height - 15*cm, ticket.holder_name)

    # Code du billet
    p.setFont("Helvetica-Bold", 12)
    p.drawString(3*cm, height - 17*cm, "CODE DU BILLET")
    p.setFont("Courier", 14)
    p.setFillColor(colors.grey)
    p.drawString(3*cm, height - 18*cm, ticket.code)

    # --- QR CODE (à droite) ---
    qr_img = ImageReader(io.BytesIO(qr_image_bytes))
    # On place le QR code à droite du billet
    p.drawImage(qr_img, width - 10*cm, height - 18*cm, width=6*cm, height=6*cm)

    # --- PIED DE PAGE ---
    p.setFillColor(colors.grey)
    p.setFont("Helvetica", 10)
    p.drawString(2*cm, 3*cm, "Présentez ce QR Code à l'entrée. Ce billet est personnel et ne peut être utilisé qu'une seule fois.")
    p.drawString(2*cm, 2*cm, "Merci de votre confiance. L'équipe X_event.")

    # Finaliser
    p.showPage()
    p.save()
    
    pdf_bytes = buffer.getvalue()
    buffer.close()
    return pdf_bytes