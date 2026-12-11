from django.contrib import admin, messages
from django.contrib.auth.admin import UserAdmin as DjangoUserAdmin

from .models import (AuditLog, ControllerAccess, Event, Order, Organizer,
                     Payment, Ticket, TicketType, User, ControllerInvitation)

admin.site.site_header = "XVente — Administration"
admin.site.site_title = "XVente"
admin.site.index_title = "Supervision de la plateforme"


def log(request, action, objs, **data):
    """Chaque action d'administration laisse une trace (règle métier : tout est traçable)."""
    AuditLog.objects.bulk_create([
        AuditLog(actor=request.user, action=action,
                 target=f"{o._meta.model_name}:{o.pk}", data=data)
        for o in objs
    ])


class ReadOnlyMixin:
    """Données financières et journaux : consultation seulement, jamais modifiables à la main."""
    def has_add_permission(self, request):
        return False

    def has_change_permission(self, request, obj=None):
        return False

    def has_delete_permission(self, request, obj=None):
        return False


@admin.register(User)
class UserAdmin(DjangoUserAdmin):
    list_display = ("username", "email", "role", "phone", "is_active", "date_joined")
    list_filter = ("role", "is_active")
    search_fields = ("username", "email", "phone")
    fieldsets = DjangoUserAdmin.fieldsets + (("XVente", {"fields": ("role", "phone")}),)
    add_fieldsets = DjangoUserAdmin.add_fieldsets + (("XVente", {"fields": ("role", "phone")}),)
    actions = ["suspend_accounts", "reactivate_accounts"]

    @admin.action(description="Suspendre les comptes sélectionnés")
    def suspend_accounts(self, request, queryset):
        users = list(queryset.exclude(pk=request.user.pk))  # on ne se suspend pas soi-même
        queryset.exclude(pk=request.user.pk).update(is_active=False)
        log(request, "account_suspended", users)
        self.message_user(request, f"{len(users)} compte(s) suspendu(s).")

    @admin.action(description="Réactiver les comptes sélectionnés")
    def reactivate_accounts(self, request, queryset):
        users = list(queryset)
        queryset.update(is_active=True)
        log(request, "account_reactivated", users)
        self.message_user(request, f"{len(users)} compte(s) réactivé(s).")


@admin.register(Organizer)
class OrganizerAdmin(admin.ModelAdmin):
    list_display = ("name", "owner", "verified", "commission_rate", "created_at")
    list_filter = ("verified",)
    search_fields = ("name", "owner__username", "owner__email")
    actions = ["verify", "unverify"]

    @admin.action(description="Vérifier les organisateurs sélectionnés")
    def verify(self, request, queryset):
        objs = list(queryset)
        queryset.update(verified=True)
        log(request, "organizer_verified", objs)
        self.message_user(request, f"{len(objs)} organisateur(s) vérifié(s).")

    @admin.action(description="Retirer la vérification")
    def unverify(self, request, queryset):
        objs = list(queryset)
        queryset.update(verified=False)
        log(request, "organizer_unverified", objs)
        self.message_user(request, f"{len(objs)} organisateur(s) non vérifié(s).")


class TicketTypeInline(admin.TabularInline):
    model = TicketType
    extra = 0
    readonly_fields = ("sold",)


@admin.register(Event)
class EventAdmin(admin.ModelAdmin):
    list_display = ("title", "organizer", "category", "city", "starts_at", "status")
    list_filter = ("status", "category", "city", "organizer__verified")
    search_fields = ("title", "organizer__name", "city")
    date_hierarchy = "starts_at"
    inlines = [TicketTypeInline]
    actions = ["approve", "reject", "suspend"]

    @admin.action(description="Approuver et publier (organisateur vérifié requis)")
    def approve(self, request, queryset):
        ok = list(queryset.filter(status=Event.Status.PENDING, organizer__verified=True))
        Event.objects.filter(pk__in=[e.pk for e in ok]).update(status=Event.Status.PUBLISHED)
        log(request, "event_approved", ok)
        skipped = queryset.count() - len(ok)
        self.message_user(request, f"{len(ok)} événement(s) publié(s).")
        if skipped:
            self.message_user(
                request,
                f"{skipped} ignoré(s) : pas en attente, ou organisateur non vérifié.",
                level=messages.WARNING)

    @admin.action(description="Rejeter les événements en attente")
    def reject(self, request, queryset):
        objs = list(queryset.filter(status=Event.Status.PENDING))
        Event.objects.filter(pk__in=[e.pk for e in objs]).update(status=Event.Status.REJECTED)
        log(request, "event_rejected", objs)
        self.message_user(request, f"{len(objs)} événement(s) rejeté(s).")

    @admin.action(description="Suspendre les événements publiés")
    def suspend(self, request, queryset):
        objs = list(queryset.filter(status=Event.Status.PUBLISHED))
        Event.objects.filter(pk__in=[e.pk for e in objs]).update(status=Event.Status.SUSPENDED)
        log(request, "event_suspended", objs)
        self.message_user(request, f"{len(objs)} événement(s) suspendu(s).")


@admin.register(Order)
class OrderAdmin(ReadOnlyMixin, admin.ModelAdmin):
    list_display = ("id", "buyer", "ticket_type", "quantity", "total", "status", "created_at")
    list_filter = ("status", "ticket_type__event")
    search_fields = ("buyer__username", "buyer__email", "idempotency_key")
    date_hierarchy = "created_at"


@admin.register(Payment)
class PaymentAdmin(ReadOnlyMixin, admin.ModelAdmin):
    list_display = ("provider_ref", "provider", "order", "amount", "status", "created_at")
    list_filter = ("provider", "status")
    search_fields = ("provider_ref", "order__buyer__username")
    date_hierarchy = "created_at"


@admin.register(Ticket)
class TicketAdmin(ReadOnlyMixin, admin.ModelAdmin):
    list_display = ("code", "holder_name", "ticket_type", "status", "used_at")
    list_filter = ("status", "ticket_type__event")
    search_fields = ("code", "holder_name", "order__buyer__username")
    actions = ["cancel_tickets"]

    @admin.action(description="Annuler les billets valides sélectionnés")
    def cancel_tickets(self, request, queryset):
        objs = list(queryset.filter(status=Ticket.Status.VALID))
        Ticket.objects.filter(pk__in=[t.pk for t in objs]).update(status=Ticket.Status.CANCELLED)
        log(request, "ticket_cancelled", objs)
        self.message_user(request, f"{len(objs)} billet(s) annulé(s).")


@admin.register(ControllerAccess)
class ControllerAccessAdmin(admin.ModelAdmin):
    list_display = ("user", "event", "created_by", "active")
    list_filter = ("active", "event")
    search_fields = ("user__username", "event__title")


# 👇 AJOUT IMPORTANT : Permet de voir et gérer les invitations dans l'admin
@admin.register(ControllerInvitation)
class ControllerInvitationAdmin(admin.ModelAdmin):
    list_display = ("email", "event", "created_by", "status", "created_at", "expires_at")
    list_filter = ("status", "event")
    search_fields = ("email", "token", "event__title")
    readonly_fields = ("token", "created_at", "expires_at", "accepted_at")


@admin.register(AuditLog)
class AuditLogAdmin(ReadOnlyMixin, admin.ModelAdmin):
    list_display = ("created_at", "actor", "action", "target")
    list_filter = ("action",)
    search_fields = ("target", "actor__username")
    date_hierarchy = "created_at"
    
from django.contrib import admin, messages
from django.contrib.auth.admin import UserAdmin as DjangoUserAdmin
from django.utils.html import format_html
from .models import (AuditLog, ControllerAccess, Event, Order, Organizer,
                     Payment, Ticket, TicketType, User, ControllerInvitation)

# ... (garde ta fonction log() et ReadOnlyMixin) ...

@admin.register(Order)
class OrderAdmin(ReadOnlyMixin, admin.ModelAdmin):
    list_display = ("id", "buyer", "ticket_type", "quantity", "total", "status_badge", "created_at")
    list_filter = ("status", "ticket_type__event")
    search_fields = ("buyer__username", "buyer__email", "idempotency_key")
    date_hierarchy = "created_at"

    # 👇 AJOUTE CETTE FONCTION POUR LES BADGES DE COULEUR
    @admin.display(description="Statut")
    def status_badge(self, obj):
        colors = {
            'paid': '#eef8e6', # Vert clair
            'pending': '#fef3c7', # Jaune clair
            'failed': '#fee2e2', # Rouge clair
            'expired': '#f3f4f6', # Gris clair
        }
        text_colors = {
            'paid': '#065f46',
            'pending': '#92400e',
            'failed': '#991b1b',
            'expired': '#374151',
        }
        return format_html(
            '<span style="background-color: {}; color: {}; padding: 3px 10px; border-radius: 12px; font-weight: 600; font-size: 11px;">{}</span>',
            colors.get(obj.status, '#f3f4f6'),
            text_colors.get(obj.status, '#374151'),
            obj.get_status_display().upper()
        )


@admin.register(Event)
class EventAdmin(admin.ModelAdmin):
    list_display = ("title", "organizer", "category", "city", "starts_at", "status_badge")
    # ...

    @admin.display(description="Statut")
    def status_badge(self, obj):
        if obj.status == 'published':
            return format_html('<span style="color: #065f46; font-weight: bold;">✅ Publié</span>')
        elif obj.status == 'pending':
            return format_html('<span style="color: #92400e; font-weight: bold;">⏳ En attente</span>')
        return format_html('<span style="color: #991b1b; font-weight: bold;">❌ Rejeté</span>')