from datetime import timedelta
from django.test import TestCase
from django.utils import timezone
from django.contrib.auth import get_user_model

from . import services
from .models import Event, TicketType, Order, Ticket, Organizer, ControllerAccess

User = get_user_model()


class StockTests(TestCase):
    def setUp(self):
        self.user = User.objects.create_user("buyer", password="x")
        owner = User.objects.create_user("orga", password="x", role=User.Role.ORGANIZER)
        self.organizer = Organizer.objects.create(owner=owner, name="Orga", verified=True)
        self.event = Event.objects.create(
            organizer=self.organizer, title="Concert",
            category="music", starts_at=timezone.now() + timedelta(days=7),
            status=Event.Status.PUBLISHED,
        )
        self.tt = TicketType.objects.create(
            event=self.event, name="Standard", price=10, quantity=2,
        )

    def test_reservation_consomme_le_stock(self):
        services.create_order(self.user, self.tt.id, 2, "key-1")
        self.tt.refresh_from_db()
        self.assertEqual(self.tt.sold, 2)

    def test_pas_de_survente(self):
        services.create_order(self.user, self.tt.id, 2, "key-1")
        with self.assertRaises(services.BusinessError):
            services.create_order(self.user, self.tt.id, 1, "key-2")

    def test_idempotence_commande(self):
        o1 = services.create_order(self.user, self.tt.id, 1, "same-key")
        o2 = services.create_order(self.user, self.tt.id, 1, "same-key")
        self.assertEqual(o1.id, o2.id)
        self.tt.refresh_from_db()
        self.assertEqual(self.tt.sold, 1)  # pas doublé


class PaymentTests(TestCase):
    def setUp(self):
        self.user = User.objects.create_user("buyer", password="x")
        owner = User.objects.create_user("orga", password="x")
        self.organizer = Organizer.objects.create(owner=owner, name="O", verified=True)
        self.event = Event.objects.create(
            organizer=self.organizer, title="E", category="c",
            starts_at=timezone.now() + timedelta(days=7),
            status=Event.Status.PUBLISHED,
        )
        self.tt = TicketType.objects.create(event=self.event, name="Std", price=10, quantity=5)
        self.order = services.create_order(self.user, self.tt.id, 2, "k1")

    def test_webhook_rejoue_ne_double_pas_les_billets(self):
        services.confirm_payment(self.order.id, "mpesa", "ref1", 20, "success")
        services.confirm_payment(self.order.id, "mpesa", "ref1", 20, "success")  # rejeu
        self.assertEqual(Ticket.objects.filter(order=self.order).count(), 2)

    def test_paiement_montant_incorrect_echoue(self):
        services.confirm_payment(self.order.id, "mpesa", "ref1", 5, "success")
        self.order.refresh_from_db()
        self.assertEqual(self.order.status, Order.Status.FAILED)


class ScanTests(TestCase):
    def setUp(self):
        self.user = User.objects.create_user("buyer", password="x")
        self.controller = User.objects.create_user("ctrl", password="x", role=User.Role.CONTROLLER)
        owner = User.objects.create_user("orga", password="x")
        self.organizer = Organizer.objects.create(owner=owner, name="O", verified=True)
        self.event = Event.objects.create(
            organizer=self.organizer, title="E", category="c",
            starts_at=timezone.now() + timedelta(days=7),
            status=Event.Status.PUBLISHED,
        )
        self.tt = TicketType.objects.create(event=self.event, name="Std", price=10, quantity=5)
        order = services.create_order(self.user, self.tt.id, 1, "k1")
        services.confirm_payment(order.id, "mpesa", "ref1", 10, "success")
        self.ticket = Ticket.objects.get(order=order)
        ControllerAccess.objects.create(
            user=self.controller, event=self.event, created_by=self.organizer
        )

    def test_scan_valide_puis_refuse(self):
        r1 = services.scan_ticket(self.ticket.code, self.controller)
        self.assertTrue(r1["ok"])
        r2 = services.scan_ticket(self.ticket.code, self.controller)
        self.assertFalse(r2["ok"])
        self.assertEqual(r2["reason"], Ticket.Status.USED)

    def test_scan_refuse_si_pas_autorise(self):
        other = User.objects.create_user("intrus", password="x")
        r = services.scan_ticket(self.ticket.code, other)
        self.assertFalse(r["ok"])
        self.assertEqual(r["reason"], "not_your_event")