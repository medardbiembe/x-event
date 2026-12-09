from decimal import Decimal

from django.contrib.auth.password_validation import validate_password
from django.db import transaction
from django.db.models import Count, Q, Sum
from django.shortcuts import get_object_or_404
from django.utils import timezone
from rest_framework import permissions, serializers, status, viewsets
from rest_framework.decorators import action
from rest_framework.generics import ListAPIView, RetrieveAPIView
from rest_framework.response import Response
from rest_framework.throttling import ScopedRateThrottle
from rest_framework.views import APIView

from .models import (AuditLog, ControllerAccess, Event, Order, Organizer, Ticket,
                     TicketType, User)
from .services import BusinessError, create_order, scan_ticket


# ───────────────────────── Permissions ─────────────────────────
def role_required(*roles):
    class HasRole(permissions.BasePermission):
        def has_permission(self, request, view):
            u = request.user
            return bool(u and u.is_authenticated and u.role in roles)
    return HasRole


IsOrganizer = role_required(User.Role.ORGANIZER)
IsController = role_required(User.Role.CONTROLLER)


# ───────────────────────── Serializers ─────────────────────────
class RegisterSerializer(serializers.Serializer):
    username = serializers.CharField(max_length=150)
    email = serializers.EmailField()
    password = serializers.CharField(write_only=True)
    # l'inscription libre ne permet JAMAIS de devenir admin ou contrôleur
    role = serializers.ChoiceField(choices=["client", "organizer"], default="client")
    organizer_name = serializers.CharField(max_length=120, required=False)

    def validate_username(self, v):
        if User.objects.filter(username__iexact=v).exists():
            raise serializers.ValidationError("Nom d'utilisateur déjà pris.")
        return v

    def validate(self, a):
        validate_password(a["password"])
        if a["role"] == "organizer" and not a.get("organizer_name"):
            raise serializers.ValidationError({"organizer_name": "Requis pour un organisateur."})
        return a

    @transaction.atomic
    def create(self, a):
        user = User.objects.create_user(a["username"], a["email"], a["password"], role=a["role"])
        if a["role"] == "organizer":
            Organizer.objects.create(owner=user, name=a["organizer_name"])  # verified=False
        return user


class TicketTypeSerializer(serializers.ModelSerializer):
    available = serializers.IntegerField(read_only=True)

    class Meta:
        model = TicketType
        fields = ["id", "name", "price", "quantity", "sold", "available", "sales_start", "sales_end"]
        read_only_fields = ["sold"]
        extra_kwargs = {"price": {"min_value": Decimal("0")}, "quantity": {"min_value": 1}}


class EventSerializer(serializers.ModelSerializer):
    ticket_types = TicketTypeSerializer(many=True, required=False)
    organizer_name = serializers.CharField(source="organizer.name", read_only=True)
    organizer_verified = serializers.BooleanField(source="organizer.verified", read_only=True)

    class Meta:
        model = Event
        fields = ["id", "title", "description", "category", "venue", "city", "online_url",
                  "starts_at", "ends_at", "capacity", "status",
                  "organizer_name", "organizer_verified", "ticket_types"]
        read_only_fields = ["status"]

    @transaction.atomic
    def create(self, data):
        types = data.pop("ticket_types", [])
        event = Event.objects.create(**data)
        TicketType.objects.bulk_create([TicketType(event=event, **t) for t in types])
        return event

    def update(self, instance, data):
        data.pop("ticket_types", None)  # les catégories se gèrent via /ticket-types/
        return super().update(instance, data)


class OrderSerializer(serializers.ModelSerializer):
    class Meta:
        model = Order
        fields = ["id", "ticket_type", "quantity", "total", "status", "expires_at", "created_at"]
        read_only_fields = ["total", "status", "expires_at", "created_at"]


class MyTicketSerializer(serializers.ModelSerializer):
    event = serializers.CharField(source="ticket_type.event.title")
    starts_at = serializers.DateTimeField(source="ticket_type.event.starts_at")
    category = serializers.CharField(source="ticket_type.name")

    class Meta:
        model = Ticket
        fields = ["id", "code", "event", "starts_at", "category", "holder_name", "status"]


# ───────────────────────── Compte ─────────────────────────
class RegisterView(APIView):
    permission_classes = [permissions.AllowAny]
    throttle_classes = [ScopedRateThrottle]
    throttle_scope = "auth"

    def post(self, request):
        s = RegisterSerializer(data=request.data)
        s.is_valid(raise_exception=True)
        user = s.save()
        return Response({"id": user.pk, "username": user.username, "role": user.role},
                        status=status.HTTP_201_CREATED)


class MeView(APIView):
    def get(self, request):
        u = request.user
        org = getattr(u, "organizer", None)
        return Response({"id": u.pk, "username": u.username, "email": u.email, "role": u.role,
                         "organizer": {"name": org.name, "verified": org.verified} if org else None})


# ───────────────────────── Événements publics ─────────────────────────
class PublicEventList(ListAPIView):
    permission_classes = [permissions.AllowAny]
    serializer_class = EventSerializer

    def get_queryset(self):
        p = self.request.query_params
        qs = (Event.objects.filter(status=Event.Status.PUBLISHED, starts_at__gte=timezone.now())
              .select_related("organizer").prefetch_related("ticket_types").order_by("starts_at"))
        if p.get("q"):
            qs = qs.filter(Q(title__icontains=p["q"]) | Q(description__icontains=p["q"])
                           | Q(city__icontains=p["q"]))
        if p.get("category"):
            qs = qs.filter(category__iexact=p["category"])
        if p.get("city"):
            qs = qs.filter(city__iexact=p["city"])
        return qs


class PublicEventDetail(RetrieveAPIView):
    permission_classes = [permissions.AllowAny]
    serializer_class = EventSerializer
    queryset = (Event.objects.filter(status=Event.Status.PUBLISHED)
                .select_related("organizer").prefetch_related("ticket_types"))


# ───────────────────────── Espace organisateur ─────────────────────────
class OrganizerEventViewSet(viewsets.ModelViewSet):
    """Un organisateur n'accède qu'à SES événements (get_queryset filtre sur lui)."""
    permission_classes = [IsOrganizer]
    serializer_class = EventSerializer
    http_method_names = ["get", "post", "patch", "head", "options"]  # pas de suppression

    def get_queryset(self):
        return (Event.objects.filter(organizer=self.request.user.organizer)
                .select_related("organizer").prefetch_related("ticket_types").order_by("-created_at"))

    def perform_create(self, s):
        e = s.save(organizer=self.request.user.organizer, status=Event.Status.DRAFT)
        AuditLog.objects.create(actor=self.request.user, action="event_created", target=f"event:{e.pk}")

    def perform_update(self, s):
        e = s.save()
        AuditLog.objects.create(actor=self.request.user, action="event_updated",
                                target=f"event:{e.pk}", data={"fields": list(self.request.data.keys())})

    def _move(self, request, pk, allowed, new, name):
        e = self.get_object()
        if e.status not in allowed:
            return Response({"error": f"Impossible depuis le statut « {e.status} »."}, status=400)
        e.status = new
        e.save(update_fields=["status"])
        AuditLog.objects.create(actor=request.user, action=name, target=f"event:{e.pk}")
        return Response({"status": e.status})

    @action(detail=True, methods=["post"])
    def submit(self, request, pk=None):  # brouillon -> validation par l'administrateur
        return self._move(request, pk, {Event.Status.DRAFT, Event.Status.REJECTED},
                          Event.Status.PENDING, "event_submitted")

    @action(detail=True, methods=["post"])
    def suspend(self, request, pk=None):
        return self._move(request, pk, {Event.Status.PUBLISHED}, Event.Status.SUSPENDED, "event_suspended")

    @action(detail=True, methods=["post"])
    def resume(self, request, pk=None):
        return self._move(request, pk, {Event.Status.SUSPENDED}, Event.Status.PUBLISHED, "event_resumed")

    @action(detail=True, methods=["post"], url_path="ticket-types")
    def add_ticket_type(self, request, pk=None):
        e = self.get_object()
        s = TicketTypeSerializer(data=request.data)
        s.is_valid(raise_exception=True)
        s.save(event=e)
        return Response(s.data, status=201)

    @action(detail=True, methods=["get"])
    def stats(self, request, pk=None):
        e = self.get_object()
        gross = (Order.objects.filter(ticket_type__event=e, status=Order.Status.PAID)
                 .aggregate(t=Sum("total"))["t"] or Decimal("0"))
        commission = (gross * e.organizer.commission_rate).quantize(Decimal("0.01"))
        by_status = (Ticket.objects.filter(ticket_type__event=e)
                     .values("status").annotate(n=Count("id")))
        return Response({"gross": gross, "commission": commission, "net": gross - commission,
                         "tickets": {r["status"]: r["n"] for r in by_status}})

    @action(detail=True, methods=["get"])
    def participants(self, request, pk=None):
        e = self.get_object()
        rows = (Ticket.objects.filter(ticket_type__event=e).select_related("ticket_type")
                .order_by("holder_name"))
        # le code (secret du QR) n'est volontairement pas exposé ici
        return Response([{"id": t.pk, "holder_name": t.holder_name, "category": t.ticket_type.name,
                          "status": t.status, "used_at": t.used_at} for t in rows])


class OrganizerControllers(APIView):
    """L'organisateur crée des accès limités au scan d'un seul de ses événements."""
    permission_classes = [IsOrganizer]

    def get(self, request):
        rows = ControllerAccess.objects.filter(created_by=request.user.organizer).select_related("user", "event")
        return Response([{"id": a.pk, "username": a.user.username, "event": a.event.title,
                          "active": a.active} for a in rows])

    @transaction.atomic
    def post(self, request):
        d = request.data
        event = get_object_or_404(Event, pk=d.get("event"), organizer=request.user.organizer)
        username, password = d.get("username", "").strip(), d.get("password", "")
        if not username or User.objects.filter(username__iexact=username).exists():
            return Response({"error": "Nom d'utilisateur invalide ou déjà pris."}, status=400)
        validate_password(password)
        user = User.objects.create_user(username, password=password, role=User.Role.CONTROLLER)
        a = ControllerAccess.objects.create(user=user, event=event, created_by=request.user.organizer)
        AuditLog.objects.create(actor=request.user, action="controller_created", target=f"access:{a.pk}")
        return Response({"id": a.pk, "username": user.username, "event": event.title}, status=201)


class OrganizerControllerDetail(APIView):
    permission_classes = [IsOrganizer]

    def delete(self, request, pk):  # désactive l'accès (on garde la trace)
        a = get_object_or_404(ControllerAccess, pk=pk, created_by=request.user.organizer)
        a.active = False
        a.save(update_fields=["active"])
        AuditLog.objects.create(actor=request.user, action="controller_disabled", target=f"access:{a.pk}")
        return Response(status=204)


# ───────────────────────── Client : commandes et billets ─────────────────────────
class OrderListCreate(APIView):
    def get(self, request):
        qs = Order.objects.filter(buyer=request.user).order_by("-created_at")
        return Response(OrderSerializer(qs, many=True).data)

    def post(self, request):
        s = OrderSerializer(data=request.data)
        s.is_valid(raise_exception=True)
        key = request.headers.get("Idempotency-Key", "")
        if not key or len(key) > 50:
            return Response({"error": "En-tête Idempotency-Key requis (50 caractères max)."}, status=400)
        try:
            order = create_order(
                request.user, s.validated_data["ticket_type"].pk,
                s.validated_data["quantity"],
                f"{request.user.pk}-{key}",  # la clé est liée à l'utilisateur
            )
        except BusinessError as exc:
            return Response({"error": str(exc)}, status=400)
        return Response(OrderSerializer(order).data, status=201)


class MyTickets(ListAPIView):
    serializer_class = MyTicketSerializer

    def get_queryset(self):  # uniquement les billets de commandes payées
        return (Ticket.objects.filter(order__buyer=self.request.user, order__status=Order.Status.PAID)
                .select_related("ticket_type__event").order_by("-ticket_type__event__starts_at"))


# ───────────────────────── Contrôle à l'entrée ─────────────────────────
class ScanView(APIView):
    permission_classes = [IsController]
    throttle_classes = [ScopedRateThrottle]
    throttle_scope = "scan"

    def post(self, request):
        code = str(request.data.get("code", "")).strip()
        if not code:
            return Response({"error": "Code manquant."}, status=400)
        return Response(scan_ticket(code, request.user))  # {"ok": true/false, "reason": ...}
