from datetime import timedelta
from decimal import Decimal
from io import BytesIO
from urllib.parse import parse_qs, urlsplit

import pytest
from django.urls import reverse
from django.utils import timezone
from openpyxl import load_workbook

from payments.services import record_payment
from property.models import TenantContact
from reports.services import dashboard_summary

pytestmark = pytest.mark.django_db


def report_url(tab, **params):
    query = {"tab": tab, **params}
    encoded = "&".join(f"{key}={value}" for key, value in query.items())
    return reverse("reports") + "?" + encoded


def test_report_pages_require_login(client):
    for name in (
        "reports",
        "report_arrears",
        "report_monthly",
        "report_occupancy",
        "report_statement",
        "report_tax",
        "overdue_reminders",
    ):
        response = client.get(reverse(name))
        assert response.status_code == 302
        assert "/accounts/login/" in response["Location"]


def test_dashboard_renders_ledger_numbers(logged_in, invoice, overdue_invoice):
    payment = record_payment(
        invoice.tenant, timezone.localdate(), "cash", Decimal("300.00")
    )
    response = logged_in.get(reverse("dashboard"))
    assert response.status_code == 200
    assert b"income-expense-data" in response.content
    assert b"arrears-data" in response.content
    summary = response.context["summary"]
    assert summary["rent_due"] == invoice.total
    assert summary["collected"] == payment.settlement_amount
    assert summary["arrears"] == overdue_invoice.balance
    assert summary["occupied_label"] == "1 / 1"


def test_report_pages_render(logged_in, invoice, expense):
    today = timezone.localdate()
    as_of = today.strftime("%d/%m/%Y")
    urls = [
        reverse("reports"),
        report_url("arrears", as_of=as_of),
        report_url("income"),
        report_url("occupancy"),
        report_url("statements"),
        report_url("statements", tenant=invoice.tenant.pk),
        report_url("tax"),
    ]
    for url in urls:
        response = logged_in.get(url)
        assert response.status_code == 200, url


def test_reports_page_is_not_blank_and_has_all_tabs(logged_in):
    response = logged_in.get(reverse("reports"))
    body = response.content.decode()
    assert response.status_code == 200
    assert response.context["tab"] == "arrears"
    assert "<h1 class=\"page-title\">Reports</h1>" in body
    for label in (
        "Arrears",
        "Income and expenses",
        "Occupancy",
        "Tenant statements",
        "Tax summary",
    ):
        assert label in body
    assert 'class="tabs report-tabs"' in body
    assert len(body.split("<main", 1)[1].strip()) > 500


def test_tab_is_stored_in_the_url(logged_in):
    response = logged_in.get(reverse("reports") + "?tab=occupancy")
    assert response.status_code == 200
    assert response.context["tab"] == "occupancy"
    assert b'href="/reports/?tab=occupancy"' in response.content
    assert b'aria-current="page"' in response.content


def test_every_report_tab_shows_an_empty_state_without_data(logged_in):
    for tab in ("arrears", "income", "occupancy", "statements", "tax"):
        response = logged_in.get(reverse("reports") + f"?tab={tab}")
        body = response.content.decode()
        assert response.status_code == 200, tab
        assert "empty-state" in body, tab
        assert "<table" not in body, tab


def test_arrears_tab_shows_dd_mm_yyyy_date_cards_and_row_link(
    logged_in, overdue_invoice
):
    today = timezone.localdate()
    response = logged_in.get(
        report_url("arrears", as_of=today.strftime("%d/%m/%Y"))
    )
    body = response.content.decode()
    assert response.status_code == 200
    assert f'value="{today:%d/%m/%Y}"' in body
    assert ">0-30 days<" in body
    assert ">31-60 days<" in body
    assert ">61-90 days<" in body
    assert ">90+ days<" in body
    assert ">Days overdue<" in body
    assert ">Amount<" in body
    assert ">Balance<" in body
    assert overdue_invoice.invoice_number in body
    assert (
        f'data-row-href="/billing/invoices/{overdue_invoice.pk}/"' in body
    )


def test_arrears_exports(logged_in, overdue_invoice):
    today = timezone.localdate()
    as_of = today.strftime("%d/%m/%Y")
    response = logged_in.get(report_url("arrears", as_of=as_of, export="xlsx"))
    assert response.status_code == 200
    assert response["Content-Type"].startswith(
        "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"
    )
    workbook = load_workbook(BytesIO(response.content))
    assert "Report" in workbook.sheetnames

    response = logged_in.get(report_url("arrears", as_of=as_of, export="pdf"))
    assert response.status_code == 200
    assert response.content.startswith(b"%PDF")


def test_monthly_tax_and_occupancy_exports(logged_in, invoice, expense):
    today = timezone.localdate()
    start = today.replace(day=1).strftime("%d/%m/%Y")
    end = today.strftime("%d/%m/%Y")
    for tab, params in (
        ("income", {"start_date": start, "end_date": end}),
        ("tax", {"start_date": start, "end_date": end}),
        ("occupancy", {}),
    ):
        response = logged_in.get(report_url(tab, export="xlsx", **params))
        assert response.status_code == 200, tab
        workbook = load_workbook(BytesIO(response.content))
        assert "Report" in workbook.sheetnames

        response = logged_in.get(report_url(tab, export="pdf", **params))
        assert response.status_code == 200, tab
        assert response.content.startswith(b"%PDF")


def test_statement_exports(logged_in, invoice):
    payment = record_payment(
        invoice.tenant, timezone.localdate(), "cash", Decimal("400.00")
    )
    today = timezone.localdate()
    start = (today - timedelta(days=180)).strftime("%d/%m/%Y")
    end = today.strftime("%d/%m/%Y")
    params = {
        "tenant": invoice.tenant.pk,
        "start_date": start,
        "end_date": end,
    }
    response = logged_in.get(report_url("statements", export="xlsx", **params))
    assert response.status_code == 200
    workbook = load_workbook(BytesIO(response.content))
    assert "Report" in workbook.sheetnames

    response = logged_in.get(report_url("statements", export="pdf", **params))
    assert response.status_code == 200
    assert response.content.startswith(b"%PDF")
    assert payment.settlement_amount == Decimal("400.00")


def test_reminder_buttons_render(logged_in, overdue_invoice, tenant):
    TenantContact.objects.create(
        tenant=tenant, name="Asha", phone="+254700000001", is_primary=True
    )
    response = logged_in.get(reverse("overdue_reminders"))
    assert response.status_code == 200
    assert b"https://wa.me/254700000001" in response.content
    assert b"tel:+254700000001" in response.content


def test_dashboard_summary_function_matches_view(
    logged_in, invoice, overdue_invoice, expense
):
    response = logged_in.get(reverse("dashboard"))
    summary = response.context["summary"]
    expected = dashboard_summary()
    assert summary["rent_due"] == expected["rent_due"]
    assert summary["collected"] == expected["collected"]
    assert summary["arrears"] == expected["arrears"]
    assert summary["occupied"] == expected["occupied"]


def test_legacy_report_urls_redirect_to_the_tab(logged_in, invoice, overdue_invoice):
    today = timezone.localdate()
    response = logged_in.get(
        reverse("report_arrears") + f"?as_of={today:%d/%m/%Y}"
    )
    assert response.status_code == 302
    location = urlsplit(response["Location"])
    assert location.path == reverse("reports")
    query = parse_qs(location.query)
    assert query["tab"] == ["arrears"]
    assert query["as_of"] == [f"{today:%d/%m/%Y}"]

    response = logged_in.get(
        reverse("report_statement") + f"?tenant={invoice.tenant.pk}"
    )
    assert response.status_code == 302
    location = urlsplit(response["Location"])
    assert location.path == reverse("reports")
    query = parse_qs(location.query)
    assert query["tab"] == ["statements"]
    assert query["tenant"] == [str(invoice.tenant.pk)]
