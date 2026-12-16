from django.urls import path
from . import views_web

app_name = "core"

urlpatterns = [
    # ============================================================
    # PAGES PUBLIQUES
    # ============================================================
    path("", views_web.home, name="home"),
    path("events/<int:pk>/", views_web.event_detail, name="event_detail"),
    path("checkout/<int:ticket_type_id>/", views_web.checkout, name="checkout"),
    path("orders/<int:pk>/confirmation/", views_web.order_confirmation, name="order_confirmation"),
    path("my-tickets/", views_web.my_tickets, name="my_tickets"),

    # ============================================================
    # AUTHENTIFICATION
    # ============================================================
    path("login/", views_web.login_view, name="login"),
    path("logout/", views_web.logout_view, name="logout"),
    path("register/", views_web.register_view, name="register"),
    path("register/organizer/", views_web.register_organizer, name="register_organizer"),
    path("dashboard/", views_web.dashboard_router, name="dashboard_router"),

    # ============================================================
    # ESPACE ORGANISATEUR
    # ============================================================
    path("organizer/", views_web.organizer_dashboard, name="organizer_dashboard"),
    path("organizer/events/create/", views_web.organizer_event_create, name="organizer_event_create"),
    path("organizer/events/<int:pk>/", views_web.organizer_event_detail, name="organizer_event_detail"),
    path("organizer/events/<int:pk>/edit/", views_web.organizer_event_edit, name="organizer_event_edit"),
    path("organizer/events/<int:pk>/publish/", views_web.organizer_publish_event, name="organizer_publish_event"),
    path("organizer/events/<int:event_pk>/invite/", views_web.organizer_invite_controller, name="organizer_invite_controller"),
    path("organizer/events/<int:event_pk>/controllers/<int:access_pk>/revoke/",
         views_web.organizer_revoke_controller, name="organizer_revoke_controller"),

    # ============================================================
    # INVITATION CONTRÔLEUR
    # ============================================================
    path("invitation/<str:token>/", views_web.accept_invitation, name="accept_invitation"),

    # ============================================================
    # ESPACE CONTRÔLEUR & SCAN
    # ============================================================
    path("controller/", views_web.controller_dashboard, name="controller_dashboard"),
    path("scan/", views_web.scan_view, name="scan"),

    # ============================================================
    # ESPACE ADMIN (dashboard custom)
    # ============================================================
    path("admin-dashboard/", views_web.admin_dashboard_view, name="admin_dashboard"),

    # Actions sur les organisateurs
    path("admin-dashboard/organizers/<int:pk>/validate/", views_web.admin_validate_organizer, name="admin_validate_organizer"),
    path("admin-dashboard/organizers/<int:pk>/reject/", views_web.admin_reject_organizer, name="admin_reject_organizer"),
    path("admin-dashboard/organizers/<int:pk>/contact/", views_web.admin_contact_organizer, name="admin_contact_organizer"),

    # Actions sur les événements (à venir dans le dashboard)
    path("admin-dashboard/events/<int:pk>/approve/", views_web.admin_approve_event, name="admin_approve_event"),
    path("admin-dashboard/events/<int:pk>/reject/", views_web.admin_reject_event, name="admin_reject_event"),

    # Actions sur les utilisateurs
    path("admin-dashboard/users/<int:pk>/toggle/", views_web.admin_toggle_user, name="admin_toggle_user"),

    # ============================================================
    # PAGES LÉGALES
    # ============================================================
    path("cgu/", views_web.cgu_view, name="cgu"),
    path("mentions-legales/", views_web.mentions_legales_view, name="mentions_legales"),
    path("confidentialite/", views_web.confidentialite_view, name="confidentialite"),
]