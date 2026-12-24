from datetime import timedelta
from decimal import Decimal

import pytest
from django.db.models import Sum
from django.urls import reverse
from django.utils import timezone

from billing.models import Invoice, InvoiceLine
from billing.services import add_months
from operations.models import Expense
from payments.models import Payment
from payments.services import record_payment
from property.models import Lease, Unit

from .conftest import make_invoice

pytestmark = pytest.mark.django_db


def report_url(tab, **params):
    query = {"tab": tab, **params}
    encoded = "&".join(f"{key}={value}" for key, value in query.items())
    return reverse("reports") + "?" + encoded


def test_arrears_totals_reconcile_with_invoice_balances(
    logged_in, invoice, overdue_invoice
):
    today = timezone.localdate()
    response = logged_in.get(
        report_url("arrears", as_of=today.strftime("%d/%m/%Y"))
    )
    rows = response.context["rows"]
    buckets = response.context["buckets"]

    overdue = [
        item
        for item in Invoice.objects.filter(
            status=Invoice.STATUS_ISSUED, due_date__lt=today
        )
        if item.balance > 0
    ]
    expected_balance = sum((item.balance for item in overdue), Decimal("0.00"))
    expected_amount = sum((item.total for item in overdue), Decimal("0.00"))

    assert sum(row["balance"] for row in rows) == expected_balance
    assert sum(buckets.values()) == expected_balance
    assert sum(row["total"] for row in rows) == expected_amount


def test_income_and_expense_totals_reconcile_with_invoices_and_payments(
    logged_in, invoice, expense, tenant
):
    today = timezone.localdate()
    start = today.replace(day=1)
    end = add_months(start, 1) - timedelta(days=1)
    payment = record_payment(tenant, today, "cash", Decimal("400.00"))

    response = logged_in.get(
        report_url(
            "income",
            start_date=start.strftime("%d/%m/%Y"),
            end_date=end.strftime("%d/%m/%Y"),
        )
    )
    totals = response.context["totals"]

    expected_billed = (
        Invoice.objects.filter(
            status=Invoice.STATUS_ISSUED,
            period_start__gte=start,
            period_start__lte=end,
        ).aggregate(total=Sum("total"))["total"]
        or Decimal("0.00")
    )
    expected_collected = sum(
        (
            item.settlement_amount
            for item in Payment.objects.filter(
                status=Payment.STATUS_POSTED,
                date_received__gte=start,
                date_received__lte=end,
            )
        ),
        Decimal("0.00"),
    )
    expected_expenses = (
        Expense.objects.filter(
            expense_date__gte=start, expense_date__lte=end
        ).aggregate(total=Sum("amount"))["total"]
        or Decimal("0.00")
    )

    assert totals["billed"] == expected_billed
    assert totals["collected"] == expected_collected
    assert totals["expenses"] == expected_expenses
    assert totals["net"] == expected_collected - expected_expenses
    assert payment.settlement_amount == Decimal("400.00")


def test_occupancy_counts_reconcile_with_units_and_active_leases(
    logged_in, lease, unit
):
    response = logged_in.get(report_url("occupancy"))
    counts = response.context["counts"]
    rows = response.context["rows"]

    active_units = Unit.objects.filter(is_active=True).count()
    occupied_units = Unit.objects.filter(
        is_active=True, status=Unit.STATUS_OCCUPIED
    ).count()
    active_leases = Lease.objects.filter(
        status=Lease.STATUS_ACTIVE,
        start_date__lte=timezone.localdate(),
    ).count()

    assert len(rows) == active_units
    assert sum(counts.values()) == active_units
    assert counts[Unit.STATUS_OCCUPIED] == occupied_units
    assert occupied_units == active_leases


def test_tenant_statement_closing_reconciles_with_invoices_and_payments(
    logged_in, invoice, tenant
):
    today = timezone.localdate()
    payment = record_payment(tenant, today, "cash", Decimal("600.00"))
    start = today - timedelta(days=30)
    end = today + timedelta(days=1)

    response = logged_in.get(
        report_url(
            "statements",
            tenant=tenant.pk,
            start_date=start.strftime("%d/%m/%Y"),
            end_date=end.strftime("%d/%m/%Y"),
        )
    )
    statement = response.context["statement"]

    issued_total = (
        Invoice.objects.filter(
            tenant=tenant,
            status=Invoice.STATUS_ISSUED,
            issue_date__lte=end,
        ).aggregate(total=Sum("total"))["total"]
        or Decimal("0.00")
    )
    paid_total = sum(
        (
            item.settlement_amount
            for item in Payment.objects.filter(
                tenant=tenant,
                status=Payment.STATUS_POSTED,
                date_received__lte=end,
            )
        ),
        Decimal("0.00"),
    )

    assert statement["closing"] == issued_total - paid_total
    assert sum(row["charged"] for row in statement["rows"]) == issued_total
    assert sum(row["paid"] for row in statement["rows"]) == paid_total
    assert payment.settlement_amount == Decimal("600.00")


def test_tax_totals_reconcile_with_invoices_payments_and_lines(
    logged_in, settings_obj, tenant, lease
):
    settings_obj.vat_enabled = True
    settings_obj.save()
    tenant.vat_applicable = True
    tenant.save()
    invoice = make_invoice(lease)
    today = timezone.localdate()
    start = today.replace(day=1)
    end = add_months(start, 1) - timedelta(days=1)
    record_payment(
        tenant,
        today,
        "mpesa",
        Decimal("900.00"),
        withholding_amount=Decimal("100.00"),
    )

    response = logged_in.get(
        report_url(
            "tax",
            start_date=start.strftime("%d/%m/%Y"),
            end_date=end.strftime("%d/%m/%Y"),
        )
    )
    totals = response.context["totals"]

    invoice_ids = list(
        Invoice.objects.filter(
            status=Invoice.STATUS_ISSUED,
            issue_date__gte=start,
            issue_date__lte=end,
        ).values_list("pk", flat=True)
    )
    expected_rent = (
        InvoiceLine.objects.filter(
            invoice_id__in=invoice_ids, kind=InvoiceLine.KIND_RENT
        ).aggregate(total=Sum("amount"))["total"]
        or Decimal("0.00")
    )
    expected_vat = (
        Invoice.objects.filter(pk__in=invoice_ids).aggregate(
            total=Sum("vat_amount")
        )["total"]
        or Decimal("0.00")
    )
    expected_withholding = (
        Payment.objects.filter(
            status=Payment.STATUS_POSTED,
            date_received__gte=start,
            date_received__lte=end,
        ).aggregate(total=Sum("withholding_amount"))["total"]
        or Decimal("0.00")
    )

    assert invoice.vat_amount == Decimal("160.00")
    assert totals["invoices"] == len(invoice_ids)
    assert totals["rent_billed"] == expected_rent
    assert totals["vat_charged"] == expected_vat
    assert totals["withholding"] == expected_withholding
