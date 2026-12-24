from datetime import timedelta

import pytest
from django.urls import reverse
from django.utils import timezone

from billing.services import add_months, generate_invoice

pytestmark = pytest.mark.django_db

SIDEBAR_ROUTES = [
    "dashboard",
    "units",
    "tenants",
    "billing",
    "payments",
    "expenses",
    "maintenance",
    "reports",
    "settings",
]


@pytest.fixture
def invoice(lease):
    today = timezone.localdate()
    start = today.replace(day=1)
    end = add_months(start, 1) - timedelta(days=1)
    invoice, _ = generate_invoice(lease, start, end, today)
    return invoice


@pytest.mark.parametrize("route_name", SIDEBAR_ROUTES)
def test_every_sidebar_route_uses_one_shell(logged_in, route_name):
    response = logged_in.get(reverse(route_name))
    assert response.status_code == 200
    html = response.content.decode()

    assert html.count('<aside class="sidebar"') == 1
    assert html.count('<nav class="sidebar__nav"') == 1
    assert "data-sidebar-collapse" not in html
    assert "data-sidebar-toggle" not in html
    assert "data-nav-back" not in html
    assert 'class="breadcrumb"' not in html
    assert "topbar__menu" not in html
    assert "topbar__back" not in html

    sidebar = html.split('<aside class="sidebar"', 1)[1].split("</aside>", 1)[0]
    labels = [
        "Dashboard",
        "Units",
        "Tenants",
        "Billing",
        "Payments",
        "Expenses",
        "Maintenance",
        "Reports",
    ]
    positions = [
        sidebar.index(f'<span class="nav-link__label">{label}</span>')
        for label in labels
    ]
    assert positions == sorted(positions)
    assert "Buildings" not in sidebar
    for group_label in ("Workspace", "Finance", "Operations"):
        assert group_label not in sidebar
    assert sidebar.index(f'href="{reverse("settings")}"') < sidebar.index(
        'class="sidebar__backup"'
    )
    assert html.count("&larr;") == 0
    assert "data-loading-overlay" in html


def test_reports_tabs_are_top_level_and_have_no_back_link(logged_in):
    for tab in ("arrears", "income", "occupancy", "statements", "tax"):
        response = logged_in.get(reverse("reports") + f"?tab={tab}")
        assert response.status_code == 200
        html = response.content.decode()
        assert html.count("&larr;") == 0
        assert '<aside class="sidebar"' in html
        assert 'class="tabs report-tabs"' in html


def test_child_pages_have_exactly_one_parent_back_link(
    logged_in, unit, tenant, lease, invoice
):
    cases = [
        (reverse("unit_detail", kwargs={"pk": unit.pk}), "Units"),
        (reverse("unit_edit", kwargs={"pk": unit.pk}), "Units"),
        (reverse("unit_create"), "Units"),
        (reverse("tenant_detail", kwargs={"pk": tenant.pk}), "Tenants"),
        (reverse("tenant_edit", kwargs={"pk": tenant.pk}), "Tenants"),
        (reverse("tenant_create"), "Tenants"),
        (reverse("invoice_detail", kwargs={"pk": invoice.pk}), "Invoices"),
        (reverse("lease_detail", kwargs={"pk": lease.pk}), "Leases"),
        (reverse("lease_create"), "Leases"),
        (reverse("appearance"), "Settings"),
        (reverse("activity_log"), "Settings"),
        (reverse("backup_restore"), "Settings"),
        (reverse("import_data"), "Tenants"),
    ]
    for url, parent in cases:
        response = logged_in.get(url)
        assert response.status_code == 200, url
        html = response.content.decode()
        assert html.count("&larr;") == 1, url
        assert f"&larr; {parent}" in html, url


def test_topbar_tools_owner_menu_and_blank_business_header(logged_in):
    response = logged_in.get(reverse("dashboard"))
    html = response.content.decode()
    assert 'class="topbar__search"' in html
    assert "data-keyshortcuts" not in html
    assert 'aria-keyshortcuts="/ Control+K Meta+K"' in html
    assert "topbar__bell" in html
    assert "Record payment" in html
    assert "Appearance" in html
    assert "Help and Support" in html
    assert "Lock app" in html
    assert "data-lock-app" in html
    assert "sidebar__backup" in html
