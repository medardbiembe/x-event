import os
import secrets
from datetime import timedelta

from django.shortcuts import render, redirect, get_object_or_404
from django.contrib.auth import authenticate, login, logout, get_user_model
from django.contrib.auth.decorators import login_required
from django.contrib import messages
from django.db.models import Q
from django.utils import timezone
from django import forms as django_forms
from django.urls import reverse
from django.core.mail import send_mail
from django.conf import settings

from .models import (
    Event, TicketType, Order, Ticket, ControllerAccess, 
    ControllerInvitation, Organizer
)
from .forms import OrganizerRegisterForm, ControllerInviteForm
from . import services
from .services import BusinessError

User = get_user_model()


# ============================================================
# FORMULAIRES CLIENT & ORGANISATEUR
# ============================================================
class CheckoutForm(django_forms.Form):
    quantity = django_forms.IntegerField(
        min_value=1, max_value=10, initial=1,
        widget=django_forms.NumberInput(attrs={
            "class": "w-full rounded-xl border border-gray-300 px-4 py-3 text-sm focus:ring-2 focus:ring-brand focus:border-brand bg-white shadow-sm"
        }),
    )


class RegisterForm(django_forms.Form):
    username = django_forms.CharField(
        max_length=150,
        widget=django_forms.TextInput(attrs={
            "class": "w-full rounded-xl border border-gray-300 px-4 py-3 text-sm focus:ring-2 focus:ring-brand focus:border-brand bg-white shadow-sm",
            "placeholder": "Nom d'utilisateur",
        }),
    )
    email = django_forms.EmailField(
        widget=django_forms.EmailInput(attrs={
            "class": "w-full rounded-xl border border-gray-300 px-4 py-3 text-sm focus:ring-2 focus:ring-brand focus:border-brand bg-white shadow-sm",
            "placeholder": "email@example.com",
        }),
    )
    password = django_forms.CharField(
        min_length=8,
        widget=django_forms.PasswordInput(attrs={
            "class": "w-full rounded-xl border border-gray-300 px-4 py-3 text-sm focus:ring-2 focus:ring-brand focus:border-brand bg-white shadow-sm",
            "placeholder": "Mot de passe (8+ caracteres)",
        }),
    )


class EventCreateForm(django_forms.ModelForm):
    class Meta:
        model = Event
        fields = ["title", "description", "category", "venue", "city",
                  "online_url", "starts_at", "ends_at", "capacity", "image"]
        widgets = {
            "title": django_forms.TextInput(attrs={
                "class": "w-full rounded-xl border border-gray-300 px-4 py-3 text-sm focus:ring-2 focus:ring-brand focus:border-brand bg-white shadow-sm",
                "placeholder": "Ex: Grand Concert de Kinshasa"
            }),
            "description": django_forms.Textarea(attrs={
                "class": "w-full rounded-xl border border-gray-300 px-4 py-3 text-sm focus:ring-2 focus:ring-brand focus:border-brand bg-white shadow-sm",
                "rows": 4,
                "placeholder": "Décrivez votre événement..."
            }),
            "category": django_forms.TextInput(attrs={
                "class": "w-full rounded-xl border border-gray-300 px-4 py-3 text-sm focus:ring-2 focus:ring-brand focus:border-brand bg-white shadow-sm",
                "placeholder": "Ex: Musique, Conférence, Sport"
            }),
            "venue": django_forms.TextInput(attrs={
                "class": "w-full rounded-xl border border-gray-300 px-4 py-3 text-sm focus:ring-2 focus:ring-brand focus:border-brand bg-white shadow-sm",
                "placeholder": "Ex: Stade des Martyrs"
            }),
            "city": django_forms.TextInput(attrs={
                "class": "w-full rounded-xl border border-gray-300 px-4 py-3 text-sm focus:ring-2 focus:ring-brand focus:border-brand bg-white shadow-sm",
                "placeholder": "Ex: Kinshasa"
            }),
            "online_url": django_forms.URLInput(attrs={
                "class": "w-full rounded-xl border border-gray-300 px-4 py-3 text-sm focus:ring-2 focus:ring-brand focus:border-brand bg-white shadow-sm",
                "placeholder": "https://..."
            }),
            "starts_at": django_forms.DateTimeInput(attrs={
                "class": "w-full rounded-xl border border-gray-300 px-4 py-3 text-sm focus:ring-2 focus:ring-brand focus:border-brand bg-white shadow-sm",
                "type": "datetime-local"
            }),
            "ends_at": django_forms.DateTimeInput(attrs={
                "class": "w-full rounded-xl border border-gray-300 px-4 py-3 text-sm focus:ring-2 focus:ring-brand focus:border-brand bg-white shadow-sm",
                "type": "datetime-local"
            }),
            "capacity": django_forms.NumberInput(attrs={
                "class": "w-full rounded-xl border border-gray-300 px-4 py-3 text-sm focus:ring-2 focus:ring-brand focus:border-brand bg-white shadow-sm",
                "placeholder": "Ex: 500"
            }),
            "image": django_forms.FileInput(attrs={
                "class": "w-full rounded-xl border border-gray-300 px-4 py-3 text-sm focus:ring-2 focus:ring-brand focus:border-brand bg-white shadow-sm file:mr-4 file:py-2 file:px-4 file:rounded-full file:border-0 file:text-sm file:font-semibold file:bg-brand/10 file:text-brand hover:file:bg-brand/20",
                "accept": "image/*"
            }),
        }


# ============================================================
# PAGES PUBLIQUES (HOME, DETAIL, ACHAT)
# ============================================================
def home(request):
    query = request.GET.get("q", "").strip()
    events = Event.objects.filter(
        status=Event.Status.PUBLISHED,
        starts_at__gte=timezone.now(),
    ).select_related("organizer").order_by("starts_at")

    if query:
        events = events.filter(
            Q(title__icontains=query) |
            Q(city__icontains=query) |
            Q(venue__icontains=query) |
            Q(category__icontains=query)
        )

    return render(request, "core/home.html", {
        "events": events,
        "query": query,
    })


def event_detail(request, pk):
    event = get_object_or_404(
        Event.objects.select_related("organizer").prefetch_related("ticket_types"),
        pk=pk,
        status=Event.Status.PUBLISHED,
    )
    return render(request, "core/event_detail.html", {"event": event})


@login_required
def checkout(request, ticket_type_id):
    tt = get_object_or_404(
        TicketType.objects.select_related("event"),
        pk=ticket_type_id,
        event__status=Event.Status.PUBLISHED,
    )

    if request.method == "POST":
        form = CheckoutForm(request.POST)
        if form.is_valid():
            quantity = form.cleaned_data["quantity"]
            provider = request.POST.get("provider", "mpesa")
            phone = request.POST.get("phone", "")
            
            idempotency_key = f"web-{request.user.pk}-{timezone.now().timestamp()}"
            
            try:
                order = services.create_order(
                    buyer=request.user,
                    ticket_type_id=tt.id,
                    quantity=quantity,
                    idempotency_key=idempotency_key,
                )
                
                services.confirm_payment(
                    order_id=order.id,
                    provider=provider,
                    provider_ref=f"sim-{provider}-{order.id}",
                    amount=order.total,
                    provider_status="success",
                    raw={"phone": phone, "simulated": True}
                )
                
                messages.success(request, "Paiement confirmé ! Vos billets arrivent par email.")
                return redirect("core:order_confirmation", pk=order.pk)
                
            except BusinessError as e:
                messages.error(request, str(e))
    else:
        form = CheckoutForm()

    return render(request, "core/checkout.html", {"ticket_type": tt, "form": form})


@login_required
def order_confirmation(request, pk):
    current_order = get_object_or_404(
        Order.objects.select_related("ticket_type__event", "buyer"),
        pk=pk, 
        buyer=request.user
    )
    tickets = current_order.tickets.all()
    
    return render(request, "core/order_confirmation.html", {
        "current_order": current_order, 
        "tickets": tickets,
    })


@login_required
def my_tickets(request):
    now = timezone.now()
    
    tickets = Ticket.objects.filter(
        order__buyer=request.user
    ).filter(
        Q(ticket_type__event__ends_at__gte=now) | 
        Q(ticket_type__event__ends_at__isnull=True, ticket_type__event__starts_at__gte=now)
    ).select_related("ticket_type__event").order_by("ticket_type__event__starts_at")

    return render(request, "core/my_tickets.html", {"tickets": tickets})


# ============================================================
# AUTHENTIFICATION
# ============================================================
def login_view(request):
    if request.user.is_authenticated:
        return redirect("core:dashboard_router")
    if request.method == "POST":
        username = request.POST.get("username")
        password = request.POST.get("password")
        user = authenticate(request, username=username, password=password)
        if user:
            login(request, user)
            next_url = request.GET.get("next")
            if next_url:
                return redirect(next_url)
            return redirect("core:dashboard_router")
        messages.error(request, "Identifiants invalides.")
    return render(request, "core/login.html")


def logout_view(request):
    logout(request)
    messages.info(request, "Vous etes deconnecte.")
    return redirect("core:home")


def register_view(request):
    if request.user.is_authenticated:
        return redirect("core:home")
    if request.method == "POST":
        form = RegisterForm(request.POST)
        if form.is_valid():
            if User.objects.filter(username=form.cleaned_data["username"]).exists():
                messages.error(request, "Ce nom d'utilisateur existe deja.")
            else:
                User.objects.create_user(
                    username=form.cleaned_data["username"],
                    email=form.cleaned_data["email"],
                    password=form.cleaned_data["password"],
                    role=User.Role.CLIENT,
                )
                messages.success(request, "Compte cree ! Connectez-vous.")
                return redirect("core:login")
    else:
        form = RegisterForm()
    return render(request, "core/register.html", {"form": form})


def dashboard_router(request):
    if not request.user.is_authenticated:
        return redirect("core:login")

    role = request.user.role
    if role == "organizer":
        return redirect("core:organizer_dashboard")
    elif role == "controller":
        return redirect("core:controller_dashboard")
    elif role == "admin" or request.user.is_superuser:
        return redirect("core:admin_dashboard")
    else:
        return redirect("core:home")


# ============================================================
# DASHBOARD ADMINISTRATEUR (FINANCES + NOTIFICATIONS)
# ============================================================
@login_required
def admin_dashboard_view(request):
    if not request.user.is_superuser and request.user.role != 'admin':
        messages.error(request, "Accès réservé à l'administrateur.")
        return redirect("core:home")

    total_events = Event.objects.count()
    total_orders = Order.objects.filter(status=Order.Status.PAID).count()

    ticket_types = TicketType.objects.select_related('event__organizer').all()
    total_revenue = float(sum(tt.sold * tt.price for tt in ticket_types))
    total_commission = float(
        sum((tt.sold * tt.price) * tt.event.organizer.commission_rate for tt in ticket_types)
    )

    now = timezone.now()
    monthly_revenue = []

    for i in range(5, -1, -1):
        month_date = now.replace(day=1) - timedelta(days=30 * i)
        start_of_month = month_date.replace(day=1, hour=0, minute=0, second=0)

        if month_date.month == 12:
            end_of_month = start_of_month.replace(
                year=start_of_month.year + 1, month=1, day=1
            )
        else:
            end_of_month = start_of_month.replace(
                month=start_of_month.month + 1, day=1
            )

        revenue_month = Order.objects.filter(
            status=Order.Status.PAID,
            created_at__gte=start_of_month,
            created_at__lt=end_of_month,
        )
        total_month = float(sum(o.total for o in revenue_month))

        monthly_revenue.append({
            "month": month_date.strftime("%b"),
            "amount": total_month,
        })

    max_rev = max([m["amount"] for m in monthly_revenue]) or 1
    for m in monthly_revenue:
        m["percent"] = int((m["amount"] / max_rev) * 100) if max_rev > 0 else 0

    derniers_events = Event.objects.select_related("organizer").order_by("-created_at")[:5]

    # 👇 NOUVEAU : Organisateurs en attente de validation (pour la cloche)
    pending_organizers = Organizer.objects.filter(
        verified=False
    ).select_related("owner").order_by("-created_at")
    pending_count = pending_organizers.count()

    # 👇 NOUVEAU : Top 5 événements par revenus
    top_events = sorted(
        Event.objects.all(),
        key=lambda e: sum(tt.sold * tt.price for tt in e.ticket_types.all()),
        reverse=True
    )[:5]

    # 👇 NOUVEAU : Dernières commandes payées
    recent_orders = Order.objects.filter(
        status=Order.Status.PAID
    ).select_related("buyer", "ticket_type__event").order_by("-created_at")[:5]

    context = {
        "total_events": total_events,
        "total_orders": total_orders,
        "total_revenue": total_revenue,
        "total_commission": total_commission,
        "monthly_revenue": monthly_revenue,
        "derniers_events": derniers_events,
        # 👇 Nouvelles clés
        "pending_organizers": pending_organizers,
        "pending_count": pending_count,
        "top_events": top_events,
        "recent_orders": recent_orders,
    }
    return render(request, "core/admin_dashboard.html", context)


# ============================================================
# ESPACE ORGANISATEUR
# ============================================================
@login_required
def organizer_dashboard(request):
    if request.user.role != "organizer":
        messages.error(request, "Acces reserve aux organisateurs.")
        return redirect("core:home")

    try:
        organizer = request.user.organizer
    except Exception:
        messages.error(request, "Profil organisateur introuvable.")
        return redirect("core:home")

    now = timezone.now()
    
    events_a_venir = Event.objects.filter(
        organizer=organizer, 
        starts_at__gte=now
    ).order_by("starts_at")
    
    events_passes = Event.objects.filter(
        organizer=organizer, 
        starts_at__lt=now
    ).order_by("-starts_at")

    tous_les_events = Event.objects.filter(organizer=organizer)
    total_sold = sum(tt.sold for e in tous_les_events for tt in e.ticket_types.all())
    total_revenue = sum(
        tt.sold * tt.price for e in tous_les_events for tt in e.ticket_types.all()
    )

    context = {
        "organizer": organizer,
        "events_a_venir": events_a_venir,
        "events_passes": events_passes,
        "total_sold": total_sold,
        "total_revenue": total_revenue,
        "events_count": tous_les_events.count(),
    }
    return render(request, "core/organizer_dashboard.html", context)


@login_required
def organizer_event_create(request):
    if request.user.role != "organizer":
        messages.error(request, "Acces reserve aux organisateurs.")
        return redirect("core:home")

    try:
        organizer = request.user.organizer
    except Exception:
        messages.error(request, "Profil organisateur introuvable.")
        return redirect("core:home")

    if request.method == "POST":
        form = EventCreateForm(request.POST, request.FILES)
        if form.is_valid():
            event = form.save(commit=False)
            event.organizer = organizer
            event.status = Event.Status.PENDING
            event.save()
            messages.success(request, "Evenement cree. En attente de validation.")
            return redirect("core:organizer_dashboard")
    else:
        form = EventCreateForm()

    return render(request, "core/organizer_event_create.html", {"form": form})


@login_required
def organizer_event_edit(request, pk):
    if request.user.role != "organizer":
        return redirect("core:home")

    try:
        event = Event.objects.get(pk=pk, organizer=request.user.organizer)
    except Event.DoesNotExist:
        messages.error(request, "Evenement introuvable.")
        return redirect("core:organizer_dashboard")

    if request.method == "POST":
        form = EventCreateForm(request.POST, request.FILES, instance=event)
        if form.is_valid():
            form.save()
            messages.success(request, "Événement mis à jour avec succès.")
            return redirect("core:organizer_event_detail", pk=event.pk)
    else:
        form = EventCreateForm(instance=event)

    return render(request, "core/organizer_event_edit.html", {"form": form, "event": event})


@login_required
def organizer_event_detail(request, pk):
    if request.user.role != "organizer":
        return redirect("core:home")

    try:
        event = Event.objects.get(pk=pk, organizer=request.user.organizer)
    except Event.DoesNotExist:
        messages.error(request, "Evenement introuvable.")
        return redirect("core:organizer_dashboard")

    if request.method == "POST":
        name = request.POST.get("name")
        price = request.POST.get("price")
        quantity = request.POST.get("quantity")
        if name and price and quantity:
            TicketType.objects.create(
                event=event, name=name,
                price=float(price), quantity=int(quantity),
            )
            messages.success(request, f"Billet '{name}' ajoute.")
            return redirect("core:organizer_event_detail", pk=event.pk)

    ticket_types = event.ticket_types.all()
    orders = Order.objects.filter(
        ticket_type__event=event
    ).select_related("buyer", "ticket_type")

    billets_vendus = sum(tt.sold for tt in ticket_types)
    chiffre_affaires = sum(tt.sold * tt.price for tt in ticket_types)
    commission_rate = request.user.organizer.commission_rate
    commission = chiffre_affaires * commission_rate
    net_organisateur = chiffre_affaires - commission

    controllers = ControllerAccess.objects.filter(event=event, active=True).select_related("user")
    invitations = event.invitations.all().order_by("-created_at")

    context = {
        "event": event,
        "ticket_types": ticket_types,
        "orders": orders,
        "controllers": controllers,
        "invitations": invitations,
        "billets_vendus": billets_vendus,
        "chiffre_affaires": chiffre_affaires,
        "commission": commission,
        "net_organisateur": net_organisateur,
    }
    return render(request, "core/organizer_event_detail.html", context)


@login_required
def organizer_publish_event(request, pk):
    if request.user.role != "organizer":
        return redirect("core:home")

    try:
        event = Event.objects.get(pk=pk, organizer=request.user.organizer)
    except Event.DoesNotExist:
        messages.error(request, "Evenement introuvable.")
        return redirect("core:organizer_dashboard")

    if event.status == Event.Status.DRAFT:
        event.status = Event.Status.PENDING
        event.save()
        messages.success(request, "Evenement soumis a validation.")
    else:
        messages.error(request, "Cet evenement ne peut pas etre soumis.")

    return redirect("core:organizer_event_detail", pk=event.pk)


# ============================================================
# INSCRIPTION ORGANISATEUR (LIBRE)
# ============================================================
def register_organizer(request):
    if request.user.is_authenticated:
        return redirect("core:dashboard_router")

    if request.method == "POST":
        form = OrganizerRegisterForm(request.POST)
        if form.is_valid():
            user = User.objects.create_user(
                username=form.cleaned_data["username"],
                email=form.cleaned_data["email"],
                password=form.cleaned_data["password"],
                role=User.Role.ORGANIZER,
                phone=form.cleaned_data["phone"],
            )
            Organizer.objects.create(
                owner=user,
                name=form.cleaned_data["organization_name"],
                verified=False,
            )
            messages.success(
                request,
                "Compte organisateur cree ! En attente de validation par l'admin."
            )
            return redirect("core:login")
    else:
        form = OrganizerRegisterForm()

    return render(request, "core/register_organizer.html", {"form": form})


# ============================================================
# INVITATION CONTRÔLEUR (AVEC L'API BREVO)
# ============================================================
@login_required
def organizer_invite_controller(request, event_pk):
    if request.user.role != "organizer":
        return redirect("core:home")

    try:
        event = Event.objects.get(pk=event_pk, organizer=request.user.organizer)
    except Event.DoesNotExist:
        messages.error(request, "Evenement introuvable.")
        return redirect("core:organizer_dashboard")

    if request.method == "POST":
        form = ControllerInviteForm(request.POST)
        if form.is_valid():
            email = form.cleaned_data["email"]
            token = secrets.token_hex(32)
            inv = ControllerInvitation.objects.create(
                email=email,
                event=event,
                created_by=request.user.organizer,
                token=token,
                expires_at=timezone.now() + timedelta(days=7),
            )
            base_url = request.build_absolute_uri("/")[:-1]
            accept_url = f"{base_url}{reverse('core:accept_invitation', args=[token])}"

            try:
                # 👇 MÉTHODE API BREVO
                import sib_api_v3_sdk
                from sib_api_v3_sdk.rest import ApiException
                
                configuration = sib_api_v3_sdk.Configuration()
                configuration.api_key['api-key'] = os.getenv("BREVO_API_KEY", "")

                api_instance = sib_api_v3_sdk.TransactionalEmailsApi(sib_api_v3_sdk.ApiClient(configuration))
                
                send_smtp_email = sib_api_v3_sdk.SendSmtpEmail(
                    to=[{"email": email}],
                    sender={"name": "X_event", "email": "x_event243@outlook.com"},
                    subject=f"Invitation controleur - {event.title}",
                    text_content=(
                        f"Bonjour,\n\n"
                        f"{request.user.username} vous invite a controler les billets "
                        f"de l'evenement \"{event.title}\".\n\n"
                        f"Acceptez l'invitation ici : {accept_url}\n\n"
                        f"Ce lien expire dans 7 jours.\n\n"
                        f"L'equipe X_event"
                    )
                )
                
                api_instance.send_transac_email(send_smtp_email)
                messages.success(request, f"Invitation envoyee a {email}.")
                
            except Exception as e:
                import traceback
                print("=========================================")
                print("ERREUR API BREVO :", str(e))
                print(traceback.format_exc())
                print("=========================================")
                messages.warning(
                    request,
                    f"Erreur email. Lien à copier : {accept_url}"
                )

            return redirect("core:organizer_event_detail", pk=event.pk)
    else:
        form = ControllerInviteForm()

    invitations = event.invitations.all().order_by("-created_at")

    return render(request, "core/organizer_invite_controller.html", {
        "event": event,
        "form": form,
        "invitations": invitations,
    })


def accept_invitation(request, token):
    try:
        inv = ControllerInvitation.objects.select_related("event", "created_by").get(
            token=token
        )
    except ControllerInvitation.DoesNotExist:
        messages.error(request, "Invitation introuvable.")
        return redirect("core:home")

    if not inv.is_valid():
        messages.error(request, "Invitation expiree ou deja utilisee.")
        return redirect("core:home")

    existing_user = User.objects.filter(email=inv.email).first()

    if existing_user:
        if existing_user.role != User.Role.CONTROLLER:
            existing_user.role = User.Role.CONTROLLER
            existing_user.save()

        ControllerAccess.objects.get_or_create(
            user=existing_user,
            event=inv.event,
            defaults={"created_by": inv.created_by, "active": True},
        )

        inv.status = ControllerInvitation.Status.ACCEPTED
        inv.accepted_at = timezone.now()
        inv.save()

        messages.success(
            request,
            f"Vous etes maintenant controleur pour \"{inv.event.title}\"."
        )
        return redirect("core:login")

    if request.method == "POST":
        username = request.POST.get("username", "").strip()
        password = request.POST.get("password", "")

        if not username or len(password) < 8:
            messages.error(request, "Nom d'utilisateur et mot de passe (8+) requis.")
            return render(request, "core/accept_invitation.html", {"inv": inv})

        if User.objects.filter(username=username).exists():
            messages.error(request, "Ce nom d'utilisateur existe deja.")
            return render(request, "core/accept_invitation.html", {"inv": inv})

        user = User.objects.create_user(
            username=username,
            email=inv.email,
            password=password,
            role=User.Role.CONTROLLER,
        )
        ControllerAccess.objects.create(
            user=user,
            event=inv.event,
            created_by=inv.created_by,
            active=True,
        )

        inv.status = ControllerInvitation.Status.ACCEPTED
        inv.accepted_at = timezone.now()
        inv.save()

        messages.success(
            request,
            f"Compte cree ! Vous etes controleur pour \"{inv.event.title}\"."
        )
        return redirect("core:login")

    return render(request, "core/accept_invitation.html", {"inv": inv})


# ============================================================
# ESPACE CONTRÔLEUR & SCAN
# ============================================================
@login_required
def controller_dashboard(request):
    if request.user.role != "controller":
        messages.error(request, "Acces reserve aux controleurs.")
        return redirect("core:home")

    now = timezone.now()
    
    accesses = ControllerAccess.objects.filter(
        user=request.user, 
        active=True,
        event__starts_at__gte=now
    ).select_related("event").order_by("event__starts_at")

    context = {
        "accesses": accesses,
        "scanned_today": Ticket.objects.filter(
            used_by=request.user,
            used_at__date=timezone.now().date(),
        ).count(),
    }
    return render(request, "core/controller_dashboard.html", context)


@login_required
def scan_view(request):
    if request.user.role != "controller":
        return redirect("core:home")

    now = timezone.now()
    has_active_event = ControllerAccess.objects.filter(
        user=request.user, 
        active=True,
        event__starts_at__gte=now
    ).exists()

    if not has_active_event:
        messages.error(request, "Vous n'avez aucun événement actif à scanner pour le moment.")
        return redirect("core:controller_dashboard")

    result = None
    code = ""
    if request.method == "POST":
        code = request.POST.get("code", "").strip()
        if code:
            result = services.scan_ticket(code, controller=request.user)
            
            if result.get("ok"):
                ticket = Ticket.objects.get(code=code)
                if ticket.ticket_type.event.ends_at and ticket.ticket_type.event.ends_at < timezone.now():
                    result = {"ok": False, "reason": "Événement déjà terminé."}
                    
    return render(request, "core/scan.html", {"result": result, "code": code})


@login_required
def organizer_revoke_controller(request, event_pk, access_pk):
    if request.user.role != "organizer":
        return redirect("core:home")

    try:
        event = Event.objects.get(pk=event_pk, organizer=request.user.organizer)
        access = ControllerAccess.objects.get(pk=access_pk, event=event)
    except (Event.DoesNotExist, ControllerAccess.DoesNotExist):
        messages.error(request, "Action impossible ou accès introuvable.")
        return redirect("core:organizer_dashboard")

    access.active = False
    access.save()
    
    messages.success(
        request, 
        f"L'accès de {access.user.username} a été retiré pour cet événement."
    )
    return redirect("core:organizer_event_detail", pk=event.pk)


# ============================================================
# PAGES LÉGALES
# ============================================================
def cgu_view(request):
    return render(request, "core/legal/cgu.html")

def mentions_legales_view(request):
    return render(request, "core/legal/mentions.html")

def confidentialite_view(request):
    return render(request, "core/legal/confidentialite.html")


# ============================================================
# ACTIONS ADMINISTRATEUR (ORGANISATEURS)
# ============================================================
@login_required
def admin_validate_organizer(request, pk):
    """Valider un organisateur en un clic."""
    if not request.user.is_superuser and request.user.role != 'admin':
        return redirect("core:home")

    organizer = get_object_or_404(Organizer, pk=pk)
    organizer.verified = True
    organizer.save()

    messages.success(request, f"L'organisateur {organizer.name} a été validé.")
    return redirect("core:admin_dashboard")


@login_required
def admin_reject_organizer(request, pk):
    """Rejeter (désactiver) un organisateur."""
    if not request.user.is_superuser and request.user.role != 'admin':
        return redirect("core:home")

    organizer = get_object_or_404(Organizer, pk=pk)
    organizer.verified = False
    organizer.owner.is_active = False
    organizer.owner.save()
    organizer.save()

    messages.warning(request, f"L'organisateur {organizer.name} a été désactivé.")
    return redirect("core:admin_dashboard")

# ============================================================
# EMAILS ORGANISATEURS (BREVO API)
# ============================================================
def _send_brevo_email(to_email, subject, html_content):
    """Fonction utilitaire pour envoyer un email via Brevo."""
    import sib_api_v3_sdk

    configuration = sib_api_v3_sdk.Configuration()
    configuration.api_key['api-key'] = os.getenv("BREVO_API_KEY", "")

    api_instance = sib_api_v3_sdk.TransactionalEmailsApi(
        sib_api_v3_sdk.ApiClient(configuration)
    )

    send_email = sib_api_v3_sdk.SendSmtpEmail(
        to=[{"email": to_email}],
        sender={"name": "X_event", "email": "x_event243@outlook.com"},
        subject=subject,
        html_content=html_content,
    )

    api_instance.send_transac_email(send_email)


@login_required
def admin_contact_organizer(request, pk):
    """Email 1 : demande d'informations à un organisateur en attente."""
    if not request.user.is_superuser and request.user.role != 'admin':
        return redirect("core:home")

    organizer = get_object_or_404(Organizer, pk=pk)

    if organizer.verified:
        messages.info(request, "Cet organisateur est déjà validé.")
        return redirect("core:admin_dashboard")

    email = organizer.owner.email
    if not email:
        messages.error(request, "Cet organisateur n'a pas d'adresse email.")
        return redirect("core:admin_dashboard")

    html_content = f"""
    <p>Bonjour <strong>{organizer.name}</strong>,</p>

    <p>Nous avons bien reçu votre demande de création de compte organisateur sur X_event.</p>

    <p>Votre profil est en cours de validation par notre équipe afin de garantir la qualité des événements proposés sur la plateforme.</p>

    <p>Pour finaliser votre inscription et activer votre espace professionnel, merci de nous répondre avec les informations suivantes :</p>
    <ul>
        <li>Le nom de votre organisation (si ce n'est pas déjà précisé)</li>
        <li>Une brève description de vos événements à venir</li>
        <li>Votre numéro de téléphone / WhatsApp (pour vous contacter rapidement)</li>
    </ul>

    <p>Dès que tout est validé, vous recevrez un email de confirmation. Vous pourrez alors accéder à votre tableau de bord, créer vos événements et suivre vos ventes en temps réel.</p>

    <p>Si vous avez des questions, n'hésitez pas à répondre directement à cet email.</p>

    <p>À très bientôt sur X_event,</p>
    <p><strong>L'équipe X_event</strong></p>
    """

    try:
        _send_brevo_email(
            to_email=email,
            subject="Demande d'informations – Votre compte organisateur X_event",
            html_content=html_content,
        )
        messages.success(request, f"Email envoyé à {email}.")
    except Exception as e:
        import traceback
        print("ERREUR BREVO CONTACT :", str(e))
        print(traceback.format_exc())
        messages.error(request, "Erreur lors de l'envoi de l'email.")

    return redirect("core:admin_dashboard")


@login_required
def admin_validate_organizer(request, pk):
    """Valide un organisateur ET lui envoie l'email de confirmation."""
    if not request.user.is_superuser and request.user.role != 'admin':
        return redirect("core:home")

    organizer = get_object_or_404(Organizer, pk=pk)

    if organizer.verified:
        messages.info(request, "Cet organisateur est déjà validé.")
        return redirect("core:admin_dashboard")

    organizer.verified = True
    organizer.save()

    email = organizer.owner.email
    if email:
        html_content = f"""
        <p>Bonjour <strong>{organizer.name}</strong>,</p>

        <p><strong>Bonne nouvelle : votre compte organisateur sur X_event a été validé.</strong></p>

        <p>Vous pouvez dès maintenant vous connecter à votre espace professionnel pour créer vos événements, définir vos catégories de billets et suivre vos ventes.</p>

        <p>Pour finaliser votre configuration et préparer vos premiers paiements, merci de nous répondre avec :</p>
        <ul>
            <li>le nom exact de votre structure ;</li>
            <li>votre numéro Mobile Money ou vos coordonnées bancaires ;</li>
            <li>une pièce justificative si nécessaire.</li>
        </ul>

        <p>Nous vous enverrons ensuite les instructions pour recevoir les fonds de vos ventes.</p>

        <p>À très bientôt,<br>
        <strong>L’équipe X_event</strong></p>
        """

        try:
            _send_brevo_email(
                to_email=email,
                subject="Votre compte organisateur X_event est validé",
                html_content=html_content,
            )
            messages.success(request, f"{organizer.name} validé + email envoyé à {email}.")
        except Exception as e:
            import traceback
            print("ERREUR BREVO VALIDATION :", str(e))
            print(traceback.format_exc())
            messages.warning(
                request,
                f"{organizer.name} validé, mais l'email n'a pas pu être envoyé."
            )
    else:
        messages.success(request, f"{organizer.name} validé (pas d'email).")

    return redirect("core:admin_dashboard")