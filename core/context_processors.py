"""Template context shared by every screen."""

from datetime import timedelta

from django.utils import timezone

from core.models import Settings, User

NAV_SECTIONS = [
    {
        "label": "Workspace",
        "items": [
            {"key": "dashboard", "label": "Dashboard", "url_name": "dashboard", "icon": "dashboard"},
            {"key": "units", "label": "Units", "url_name": "units", "icon": "units"},
            {"key": "tenants", "label": "Tenants", "url_name": "tenants", "icon": "tenants"},
        ],
    },
    {
        "label": "Finance",
        "items": [
            {"key": "billing", "label": "Billing", "url_name": "billing", "icon": "billing"},
            {"key": "payments", "label": "Payments", "url_name": "payments", "icon": "payments"},
            {"key": "expenses", "label": "Expenses", "url_name": "expenses", "icon": "expenses"},
        ],
    },
    {
        "label": "Operations",
        "items": [
            {"key": "maintenance", "label": "Maintenance", "url_name": "maintenance", "icon": "maintenance"},
            {"key": "reports", "label": "Reports", "url_name": "reports", "icon": "reports"},
        ],
    },
]

NAV_ITEMS = [item for section in NAV_SECTIONS for item in section["items"]] + [
    {"key": "settings", "label": "Settings", "url_name": "settings", "icon": "settings"},
]

BREADCRUMBS = {
    "dashboard": ("Workspace", "Dashboard"),
    "units": ("Workspace", "Units"),
    "tenants": ("Workspace", "Tenants"),
    "billing": ("Finance", "Billing"),
    "invoices": ("Finance", "Invoices"),
    "payments": ("Finance", "Payments"),
    "expenses": ("Finance", "Expenses"),
    "maintenance": ("Operations", "Maintenance"),
    "reports": ("Operations", "Reports"),
    "settings": ("Settings", "Settings"),
    "appearance": ("Settings", "Appearance"),
    "activity_log": ("Settings", "Activity log"),
    "backup_restore": ("Settings", "Backup & restore"),
}

SETTINGS_SUBPAGES = {
    "appearance",
    "activity_log",
    "backup_restore",
    "settings",
    "settings_save",
    "appearance_save",
    "backup_now",
}


def _resolve_active_nav(url_name):
    if url_name in SETTINGS_SUBPAGES:
        return "settings"
    if url_name.startswith(
        (
            "billing",
            "invoice",
            "charge_type",
            "lease_charge",
            "utility_type",
            "meter_reading",
        )
    ):
        return "billing"
    if url_name.startswith(("payment", "allocation", "cheque", "statement")):
        return "payments"
    if url_name.startswith(("maintenance",)):
        return "maintenance"
    if url_name.startswith(("expense",)):
        return "expenses"
    if url_name.startswith(("report", "overdue")):
        return "reports"
    if url_name.startswith(("prospect", "vacanc")):
        return "units"
    if url_name.startswith(("move_out", "deposit")):
        return "tenants"
    if url_name.startswith(("unit", "building", "floor")):
        return "units"
    if url_name.startswith(("tenant", "contact", "lease")):
        return "tenants"
    return url_name


def _nav_badges():
    """Small counts for the sidebar and notification bell. Never raises."""
    badges = {"overdue": 0, "due_soon": 0, "maintenance": 0, "notifications": 0}
    try:
        from reports.services import overdue_invoices

        from billing.models import Invoice, with_balances
        from operations.models import MaintenanceRequest

        today = timezone.localdate()
        overdue = overdue_invoices(today)
        badges["overdue"] = len(overdue)
        badges["maintenance"] = MaintenanceRequest.objects.exclude(
            status=MaintenanceRequest.STATUS_DONE
        ).count()
        soon = today + timedelta(days=7)
        due_soon = with_balances(
            Invoice.objects.filter(
                status=Invoice.STATUS_ISSUED,
                due_date__gte=today,
                due_date__lte=soon,
            )
        )
        badges["due_soon"] = len([invoice for invoice in due_soon if invoice.balance > 0])
        badges["notifications"] = badges["overdue"] + badges["due_soon"]
    except Exception:  # noqa: BLE001 - navigation must never break rendering
        pass
    return badges


def app_context(request):
    user = getattr(request, "user", None)
    is_authenticated = bool(user and user.is_authenticated)

    url_name = ""
    match = getattr(request, "resolver_match", None)
    if match is not None:
        url_name = match.url_name or ""

    active_nav = getattr(request, "active_nav", None)
    if active_nav is None:
        active_nav = _resolve_active_nav(url_name)

    mode = user.theme_mode if is_authenticated else User.MODE_DARK
    palette = user.theme_palette if is_authenticated else "midnight"
    density = user.theme_density if is_authenticated else "comfortable"
    text_size = user.theme_text_size if is_authenticated else "medium"

    breadcrumb = BREADCRUMBS.get(active_nav) or BREADCRUMBS.get(url_name)
    if not breadcrumb:
        breadcrumb = ("Workspace", active_nav.replace("_", " ").title() or "Dashboard")

    try:
        from core.backup import backup_status

        backup = backup_status()
    except Exception:  # noqa: BLE001
        backup = {"last": None, "warnings": [], "exists": False}

    return {
        "app_settings": Settings.load(),
        "nav_sections": NAV_SECTIONS,
        "nav_items": NAV_ITEMS,
        "active_nav": active_nav,
        "nav_badges": _nav_badges() if is_authenticated else {},
        "breadcrumb": breadcrumb,
        "backup_status": backup,
        "theme_mode": mode,
        "theme_palette": palette,
        "theme_density": density,
        "theme_text_size": text_size,
    }
