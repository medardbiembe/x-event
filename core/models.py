import secrets
import uuid

from django.conf import settings
from django.contrib.auth.models import AbstractUser
from django.db import models
from django.utils import timezone


class User(AbstractUser):
    class Role(models.TextChoices):
        CLIENT = "client"
        ORGANIZER = "organizer"
        CONTROLLER = "controller"
        ADMIN = "admin"

    role = models.CharField(max_length=12, choices=Role.choices, default=Role.CLIENT)
    phone = models.CharField(max_length=20, blank=True)


class Organizer(models.Model):
    owner = models.OneToOneField(User, on_delete=models.PROTECT, related_name="organizer")
    name = models.CharField(max_length=120)
    verified = models.BooleanField(default=False)
    commission_rate = models.DecimalField(max_digits=4, decimal_places=3, default="0.050")
    created_at = models.DateTimeField(auto_now_add=True)


class Event(models.Model):
    class Status(models.TextChoices):
        DRAFT = "draft"
        PENDING = "pending"
        PUBLISHED = "published"
        SUSPENDED = "suspended"
        CANCELLED = "cancelled"
        REJECTED = "rejected"

    organizer = models.ForeignKey(Organizer, on_delete=models.PROTECT, related_name="events")
    title = models.CharField(max_length=200)
    description = models.TextField(blank=True)
    image = models.ImageField(upload_to='event_posters/', blank=True, null=True)
    category = models.CharField(max_length=40)
    venue = models.CharField(max_length=200, blank=True)
    city = models.CharField(max_length=80, blank=True)
    online_url = models.URLField(blank=True)
    starts_at = models.DateTimeField()
    ends_at = models.DateTimeField(null=True, blank=True)
    capacity = models.PositiveIntegerField(null=True, blank=True)
    status = models.CharField(max_length=10, choices=Status.choices, default=Status.DRAFT)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        indexes = [models.Index(fields=["status", "starts_at"]), models.Index(fields=["city"])]

    # 👇 LA PROPRIÉTÉ MAGIQUE POUR ÉVITER LE CRASH SUR RENDER 👇
    @property
    def safe_image_url(self):
        try:
            if self.image and self.image.url:
                return self.image.url
        except Exception:
            pass
        return None


class TicketType(models.Model):
    event = models.ForeignKey(Event, on_delete=models.CASCADE, related_name="ticket_types")
    name = models.CharField(max_length=60)
    price = models.DecimalField(max_digits=10, decimal_places=2)
    quantity = models.PositiveIntegerField()
    sold = models.PositiveIntegerField(default=0)
    sales_start = models.DateTimeField(null=True, blank=True)
    sales_end = models.DateTimeField(null=True, blank=True)

    class Meta:
        constraints = [models.CheckConstraint(condition=models.Q(sold__lte=models.F("quantity")),
                                              name="sold_lte_quantity")]
    @property
    def available(self):
        return self.quantity - self.sold


class Order(models.Model):
    class Status(models.TextChoices):
        PENDING = "pending"
        PAID = "paid"
        EXPIRED = "expired"
        FAILED = "failed"
        REFUNDED = "refunded"

    buyer = models.ForeignKey(User, on_delete=models.PROTECT, related_name="orders")
    ticket_type = models.ForeignKey(TicketType, on_delete=models.PROTECT)
    quantity = models.PositiveSmallIntegerField()
    total = models.DecimalField(max_digits=10, decimal_places=2)
    status = models.CharField(max_length=10, choices=Status.choices, default=Status.PENDING)
    idempotency_key = models.CharField(max_length=64, unique=True)
    expires_at = models.DateTimeField()
    created_at = models.DateTimeField(auto_now_add=True)


class Payment(models.Model):
    class Status(models.TextChoices):
        PENDING = "pending"
        SUCCESS = "success"
        FAILED = "failed"

    order = models.ForeignKey(Order, on_delete=models.PROTECT, related_name="payments")
    provider = models.CharField(max_length=30)
    provider_ref = models.CharField(max_length=120, unique=True)
    amount = models.DecimalField(max_digits=10, decimal_places=2)
    status = models.CharField(max_length=10, choices=Status.choices, default=Status.PENDING)
    raw = models.JSONField(default=dict, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)


def new_ticket_code():
    return secrets.token_urlsafe(16)


class Ticket(models.Model):
    class Status(models.TextChoices):
        VALID = "valid", "Valide"
        USED = "used", "Utilisé"
        CANCELLED = "cancelled", "Annulé"
        REFUNDED = "refunded", "Remboursé"

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    code = models.CharField(max_length=32, unique=True, default=new_ticket_code)
    order = models.ForeignKey(Order, on_delete=models.PROTECT, related_name="tickets")
    ticket_type = models.ForeignKey(TicketType, on_delete=models.PROTECT)
    holder_name = models.CharField(max_length=120)
    status = models.CharField(max_length=10, choices=Status.choices, default=Status.VALID)
    used_at = models.DateTimeField(null=True, blank=True)
    used_by = models.ForeignKey(User, null=True, blank=True, on_delete=models.SET_NULL,
                                related_name="scanned_tickets")

    # 👇 Propriété pour vérifier si l'événement est terminé
    @property
    def is_expired(self):
        event = self.ticket_type.event
        now = timezone.now()
        if event.ends_at:
            return event.ends_at < now
        return event.starts_at < now


class ControllerAccess(models.Model):
    user = models.ForeignKey(User, on_delete=models.CASCADE, related_name="accesses")
    event = models.ForeignKey(Event, on_delete=models.CASCADE, related_name="controllers")
    created_by = models.ForeignKey(Organizer, on_delete=models.CASCADE)
    active = models.BooleanField(default=True)

    class Meta:
        unique_together = [("user", "event")]


class AuditLog(models.Model):
    actor = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, on_delete=models.SET_NULL)
    action = models.CharField(max_length=60)
    target = models.CharField(max_length=120, blank=True)
    data = models.JSONField(default=dict, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)


class ControllerInvitation(models.Model):
    class Status(models.TextChoices):
        PENDING = "pending", "En attente"
        ACCEPTED = "accepted", "Acceptée"
        EXPIRED = "expired", "Expirée"
        CANCELLED = "cancelled", "Annulée"

    email = models.EmailField()
    event = models.ForeignKey(Event, on_delete=models.CASCADE, related_name="invitations")
    created_by = models.ForeignKey(Organizer, on_delete=models.CASCADE)
    token = models.CharField(max_length=64, unique=True)
    status = models.CharField(max_length=10, choices=Status.choices, default=Status.PENDING)
    created_at = models.DateTimeField(auto_now_add=True)
    expires_at = models.DateTimeField()
    accepted_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        ordering = ["-created_at"]
        indexes = [models.Index(fields=["token", "status"])]

    def is_valid(self):
        return self.status == self.Status.PENDING and timezone.now() < self.expires_at