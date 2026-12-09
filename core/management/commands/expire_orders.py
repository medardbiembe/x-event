"""
Commande de management pour libérer le stock des commandes expirées.

Usage :
    python manage.py expire_orders

À lancer toutes les minutes via :
    - Planificateur de tâches Windows (dev local)
    - Cron (Linux)
    - Celery beat (production)

Cette commande est idempotente : la relancer plusieurs fois ne change rien
si aucune commande n'est expirée.
"""
from django.core.management.base import BaseCommand
from django.utils import timezone

from core.models import Order
from core.services import expire_orders


class Command(BaseCommand):
    help = "Libere le stock des commandes impayees dont le TTL est depasse."

    def add_arguments(self, parser):
        parser.add_argument(
            "--dry-run",
            action="store_true",
            help="Affiche les commandes a expirer sans les modifier.",
        )

    def handle(self, *args, **options):
        dry_run = options["dry_run"]
        now = timezone.now()

        late = Order.objects.filter(
            status=Order.Status.PENDING,
            expires_at__lt=now,
        )
        count = late.count()

        if count == 0:
            self.stdout.write(self.style.SUCCESS("Aucune commande a expirer."))
            return

        if dry_run:
            self.stdout.write(self.style.WARNING(
                f"[DRY-RUN] {count} commande(s) seraient expirees :"
            ))
            for order in late[:20]:
                self.stdout.write(
                    f"  - Order #{order.pk} (buyer={order.buyer_id}, "
                    f"ticket_type={order.ticket_type_id}, "
                    f"qty={order.quantity}, expires_at={order.expires_at:%H:%M:%S})"
                )
            if count > 20:
                self.stdout.write(f"  ... et {count - 20} autre(s)")
            return

        expire_orders()
        self.stdout.write(self.style.SUCCESS(
            f"{count} commande(s) expiree(s), stock libere."
        ))