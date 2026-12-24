"""Single tabbed reports page, exports and overdue reminders."""

from decimal import Decimal
from urllib.parse import urlencode

from django.contrib import messages
from django.http import HttpResponse
from django.shortcuts import redirect, render
from django.urls import reverse
from django.utils import timezone

from billing.services import add_months
from core.permissions import role_required
from reports.export import build_table_pdf, build_table_xlsx
from reports.forms import (
    DATE_FORMAT,
    ArrearsForm,
    DateRangeForm,
    OccupancyForm,
    TenantStatementForm,
)
from reports.services import (
    AGE_BUCKETS,
    arrears_report,
    monthly_income_expense,
    occupancy_report,
    overdue_reminders,
    tax_summary,
    tenant_statement,
)
from property.services import refresh_lease_statuses

MONEY = Decimal("0.01")

REPORT_TABS = [
    ("arrears", "Arrears"),
    ("income", "Income and expenses"),
    ("occupancy", "Occupancy"),
    ("statements", "Tenant statements"),
    ("tax", "Tax summary"),
]
TAB_KEYS = {key for key, _label in REPORT_TABS}


def _range_defaults():
    today = timezone.localdate()
    return {
        "start_date": today.replace(month=1, day=1),
        "end_date": today,
    }


def _monthly_defaults():
    today = timezone.localdate()
    return {
        "start_date": add_months(today.replace(day=1), -5),
        "end_date": today,
    }


def _date_string(value):
    return value.strftime(DATE_FORMAT)


def _range_data(request, defaults):
    return {
        "start_date": request.GET.get("start_date")
        or _date_string(defaults["start_date"]),
        "end_date": request.GET.get("end_date") or _date_string(defaults["end_date"]),
    }


def _export_response(kind, title, headers, rows, totals=None, filename="report"):
    if kind == "xlsx":
        stream = build_table_xlsx(title, headers, rows, totals=totals)
        response = HttpResponse(
            stream.getvalue(),
            content_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        )
        response["Content-Disposition"] = f'attachment; filename="{filename}.xlsx"'
        return response
    stream = build_table_pdf(title, headers, rows, totals=totals)
    response = HttpResponse(stream.getvalue(), content_type="application/pdf")
    response["Content-Disposition"] = f'inline; filename="{filename}.pdf"'
    return response


def _tab_url(request, tab):
    params = [("tab", tab)]
    for key in request.GET:
        if key == "tab":
            continue
        for value in request.GET.getlist(key):
            params.append((key, value))
    return f"{reverse('reports')}?{urlencode(params)}"


def _redirect_legacy(tab):
    @role_required
    def view(request):
        return redirect(_tab_url(request, tab))

    return view


arrears = _redirect_legacy("arrears")
monthly = _redirect_legacy("income")
occupancy = _redirect_legacy("occupancy")
statement = _redirect_legacy("statements")
tax = _redirect_legacy("tax")


def _arrears_section(request):
    today = timezone.localdate()
    data = {"as_of": request.GET.get("as_of") or _date_string(today)}
    form = ArrearsForm(data)
    rows = []
    buckets = {label: Decimal("0.00") for label in AGE_BUCKETS}
    as_of = today

    if form.is_valid():
        as_of = form.cleaned_data["as_of"]
        rows, buckets = arrears_report(as_of)
    else:
        messages.error(request, "Enter a valid date as dd/mm/yyyy.")
        form = ArrearsForm({"as_of": _date_string(today)})
        rows, buckets = arrears_report(today)

    context = {
        "form": form,
        "rows": rows,
        "buckets": buckets,
        "as_of": as_of,
        "has_data": bool(rows),
        "empty_title": "Nothing overdue",
        "empty_text": (
            f"Nothing overdue as of {as_of:%d %b %Y}. All tenants are paid up."
        ),
    }

    export = request.GET.get("export")
    if export in ("xlsx", "pdf"):
        headers = [
            "Invoice",
            "Tenant",
            "Unit",
            "Due date",
            "Days overdue",
            "Amount",
            "Balance",
        ]
        data_rows = [
            [
                row["invoice"].invoice_number,
                row["tenant"].business_name,
                row["unit"].code,
                row["due_date"],
                row["days"],
                row["total"],
                row["balance"],
            ]
            for row in rows
        ]
        totals = [
            "",
            "",
            "",
            "",
            "Total",
            sum((row["total"] for row in rows), Decimal("0.00")),
            sum((row["balance"] for row in rows), Decimal("0.00")),
        ]
        context["export_response"] = _export_response(
            export, "Arrears report", headers, data_rows, totals, "arrears"
        )
    return context


def _income_section(request):
    defaults = _monthly_defaults()
    form = DateRangeForm(_range_data(request, defaults))
    rows = []
    totals = {
        "billed": Decimal("0.00"),
        "collected": Decimal("0.00"),
        "expenses": Decimal("0.00"),
        "net": Decimal("0.00"),
    }
    if form.is_valid():
        rows = monthly_income_expense(
            form.cleaned_data["start_date"], form.cleaned_data["end_date"]
        )
    else:
        messages.error(request, "Choose a valid date range as dd/mm/yyyy.")

    has_data = any(
        row["billed"] or row["collected"] or row["expenses"] for row in rows
    )
    totals = {
        "billed": sum((row["billed"] for row in rows), Decimal("0.00")),
        "collected": sum((row["collected"] for row in rows), Decimal("0.00")),
        "expenses": sum((row["expenses"] for row in rows), Decimal("0.00")),
        "net": sum((row["net"] for row in rows), Decimal("0.00")),
    }
    if form.is_valid():
        empty_text = (
            "No income or expenses recorded between "
            f"{form.cleaned_data['start_date']:%d %b %Y} and "
            f"{form.cleaned_data['end_date']:%d %b %Y}."
        )
    else:
        empty_text = "Choose a valid date range to see income and expenses."
    context = {
        "form": form,
        "rows": rows,
        "totals": totals,
        "has_data": has_data,
        "empty_title": "No income or expenses",
        "empty_text": empty_text,
    }

    export = request.GET.get("export")
    if export in ("xlsx", "pdf") and form.is_valid():
        headers = ["Month", "Billed", "Collected", "Expenses", "Net"]
        data_rows = [
            [
                row["month"],
                row["billed"],
                row["collected"],
                row["expenses"],
                row["net"],
            ]
            for row in rows
        ]
        export_totals = [
            "Total",
            totals["billed"],
            totals["collected"],
            totals["expenses"],
            totals["net"],
        ]
        context["export_response"] = _export_response(
            export,
            "Monthly income and expenses",
            headers,
            data_rows,
            export_totals,
            "monthly-income-expense",
        )
    return context


def _occupancy_section(request):
    refresh_lease_statuses()
    form = OccupancyForm({"building": request.GET.get("building") or ""})
    rows = []
    counts = {}
    rate = Decimal("0.00")
    if form.is_valid():
        rows, counts, rate = occupancy_report(form.cleaned_data.get("building"))
    else:
        messages.error(request, "Choose a valid building.")
    context = {
        "form": form,
        "rows": rows,
        "counts": counts,
        "rate": rate,
        "has_data": bool(rows),
        "empty_title": "No active units",
        "empty_text": "No active units to report for this building.",
    }

    export = request.GET.get("export")
    if export in ("xlsx", "pdf") and form.is_valid():
        headers = [
            "Unit",
            "Building",
            "Floor",
            "Status",
            "Tenant",
            "Lease end",
            "Base rent",
        ]
        data_rows = [
            [
                row["unit"].code,
                row["unit"].building.name,
                row["unit"].floor.name,
                row["status"],
                row["tenant"],
                row["lease_end"],
                row["rent"],
            ]
            for row in rows
        ]
        context["export_response"] = _export_response(
            export, "Occupancy and vacancy", headers, data_rows, None, "occupancy"
        )
    return context


def _statements_section(request):
    defaults = _range_defaults()
    tenant_raw = request.GET.get("tenant") or ""
    statement_data = None

    if tenant_raw:
        form = TenantStatementForm(
            {
                "tenant": tenant_raw,
                **_range_data(request, defaults),
            }
        )
        if form.is_valid():
            tenant = form.cleaned_data["tenant"]
            statement_data = tenant_statement(
                tenant,
                form.cleaned_data["start_date"],
                form.cleaned_data["end_date"],
            )
            statement_data["tenant"] = tenant
            statement_data["start_date"] = form.cleaned_data["start_date"]
            statement_data["end_date"] = form.cleaned_data["end_date"]
        else:
            messages.error(request, "Choose a valid tenant and date range as dd/mm/yyyy.")
    else:
        form = TenantStatementForm(
            initial={
                "start_date": defaults["start_date"],
                "end_date": defaults["end_date"],
            }
        )

    has_data = bool(
        statement_data
        and (
            statement_data["rows"]
            or statement_data["opening"]
            or statement_data["closing"]
        )
    )
    if not tenant_raw:
        empty_title = "Choose a tenant"
        empty_text = "Select a tenant and date range to build the statement."
    elif statement_data is not None:
        empty_title = "No statement entries"
        empty_text = (
            f"No statement entries for {statement_data['tenant'].business_name} "
            f"between {statement_data['start_date']:%d %b %Y} and "
            f"{statement_data['end_date']:%d %b %Y}."
        )
    else:
        empty_title = "Choose a tenant"
        empty_text = "Choose a valid tenant and date range to build the statement."
    context = {
        "form": form,
        "statement": statement_data if has_data else None,
        "statement_requested": bool(tenant_raw),
        "has_data": has_data,
        "empty_title": empty_title,
        "empty_text": empty_text,
    }

    export = request.GET.get("export")
    if export in ("xlsx", "pdf"):
        if statement_data is None:
            messages.error(request, "Choose a tenant and date range before exporting.")
        else:
            headers = ["Date", "Description", "Charged", "Paid", "Balance"]
            data_rows = [["", "Opening balance", "", "", statement_data["opening"]]]
            for row in statement_data["rows"]:
                data_rows.append(
                    [
                        row["date"],
                        row["description"],
                        row["charged"],
                        row["paid"],
                        row["balance"],
                    ]
                )
            data_rows.append(
                ["", "Closing balance", "", "", statement_data["closing"]]
            )
            context["export_response"] = _export_response(
                export,
                "Tenant statement",
                headers,
                data_rows,
                None,
                "tenant-statement",
            )
    return context


def _tax_section(request):
    defaults = _range_defaults()
    form = DateRangeForm(_range_data(request, defaults))
    rows = []
    totals = {
        "invoices": 0,
        "rent_billed": Decimal("0.00"),
        "vat_charged": Decimal("0.00"),
        "withholding": Decimal("0.00"),
    }
    if form.is_valid():
        rows = tax_summary(
            form.cleaned_data["start_date"], form.cleaned_data["end_date"]
        )
    else:
        messages.error(request, "Choose a valid date range as dd/mm/yyyy.")

    has_data = any(
        row["invoices"]
        or row["rent_billed"]
        or row["vat_charged"]
        or row["withholding"]
        for row in rows
    )
    totals = {
        "invoices": sum((row["invoices"] for row in rows), 0),
        "rent_billed": sum((row["rent_billed"] for row in rows), Decimal("0.00")),
        "vat_charged": sum((row["vat_charged"] for row in rows), Decimal("0.00")),
        "withholding": sum((row["withholding"] for row in rows), Decimal("0.00")),
    }
    if form.is_valid():
        empty_text = (
            "No tax activity recorded between "
            f"{form.cleaned_data['start_date']:%d %b %Y} and "
            f"{form.cleaned_data['end_date']:%d %b %Y}."
        )
    else:
        empty_text = "Choose a valid date range to see the tax summary."
    context = {
        "form": form,
        "rows": rows,
        "totals": totals,
        "has_data": has_data,
        "empty_title": "No tax activity",
        "empty_text": empty_text,
    }

    export = request.GET.get("export")
    if export in ("xlsx", "pdf") and form.is_valid():
        headers = [
            "Month",
            "Invoices",
            "Rent billed",
            "VAT charged",
            "Withholding deducted",
        ]
        data_rows = [
            [
                row["month"],
                row["invoices"],
                row["rent_billed"],
                row["vat_charged"],
                row["withholding"],
            ]
            for row in rows
        ]
        totals_row = [
            "Total",
            totals["invoices"],
            totals["rent_billed"],
            totals["vat_charged"],
            totals["withholding"],
        ]
        context["export_response"] = _export_response(
            export, "Tax summary", headers, data_rows, totals_row, "tax-summary"
        )
    return context


SECTIONS = {
    "arrears": _arrears_section,
    "income": _income_section,
    "occupancy": _occupancy_section,
    "statements": _statements_section,
    "tax": _tax_section,
}


@role_required
def reports(request):
    tab = request.GET.get("tab") or "arrears"
    if tab not in TAB_KEYS:
        tab = "arrears"
    section = SECTIONS[tab](request)
    export_response = section.pop("export_response", None)
    if export_response is not None:
        return export_response
    context = {
        "tab": tab,
        "tab_label": dict(REPORT_TABS)[tab],
        "tabs": REPORT_TABS,
        **section,
    }
    return render(request, "reports/index.html", context)


@role_required
def reminders(request):
    rows = overdue_reminders()
    export = request.GET.get("export")
    if export in ("xlsx", "pdf"):
        headers = ["Tenant", "Unit", "Invoice", "Days overdue", "Balance", "Phone"]
        data_rows = [
            [
                row["tenant"].business_name,
                row["unit"].code,
                row["invoice"].invoice_number,
                row["days"],
                row["balance"],
                row["phone"],
            ]
            for row in rows
        ]
        totals = [
            "",
            "",
            "",
            "",
            sum((row["balance"] for row in rows), Decimal("0.00")),
            "",
        ]
        return _export_response(
            export, "Overdue reminders", headers, data_rows, totals, "overdue-reminders"
        )

    return render(
        request,
        "reports/reminders.html",
        {"rows": rows, "today": timezone.localdate()},
    )
