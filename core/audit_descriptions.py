"""Plain-language descriptions for audit entries shown on the dashboard."""

from decimal import Decimal, InvalidOperation

from django.apps import apps


MODEL_LABELS = {
    "property.Building": "Building",
    "property.Floor": "Floor",
    "property.Unit": "Unit",
    "property.Tenant": "Tenant",
    "property.TenantContact": "Contact",
    "property.Lease": "Lease",
    "property.LeaseRentHistory": "Rent history",
    "property.Document": "Document",
    "property.UtilityType": "Utility type",
    "property.MeterReading": "Meter reading",
    "billing.Invoice": "Invoice",
    "billing.InvoiceLine": "Invoice line",
    "billing.ChargeType": "Charge type",
    "billing.LeaseCharge": "Lease charge",
    "billing.UtilityType": "Utility type",
    "billing.MeterReading": "Meter reading",
    "payments.Payment": "Payment",
    "payments.PaymentAllocation": "Payment allocation",
    "payments.CreditEntry": "Credit",
    "payments.StatementImport": "Statement import",
    "payments.StatementRow": "Statement row",
    "operations.Deposit": "Deposit",
    "operations.MoveOut": "Move-out",
    "operations.Prospect": "Prospect",
    "operations.MaintenanceRequest": "Maintenance request",
    "operations.Expense": "Expense",
    "operations.ExpenseCategory": "Expense category",
    "core.Settings": "Settings",
    "core.User": "Owner account",
    "core.NumberSequence": "Document numbering",
}

ACTION_VERBS = {
    "create": "added",
    "update": "updated",
    "delete": "removed",
    "void": "voided",
    "login": "signed in",
    "backup": "backup completed",
    "restore": "restore completed",
}

LEDGER_MODELS = {
    "billing.Invoice",
    "payments.Payment",
    "payments.PaymentAllocation",
    "payments.CreditEntry",
    "operations.Deposit",
    "operations.Expense",
}


def _money(value, currency):
    if value in (None, ""):
        return ""
    try:
        amount = Decimal(str(value))
    except (InvalidOperation, TypeError, ValueError):
        return ""
    if amount == amount.to_integral():
        formatted = f"{amount:,.0f}"
    else:
        formatted = f"{amount:,.2f}"
    return f"{currency} {formatted}".strip()


def _related_name(model_name, pk, field):
    if not pk:
        return ""
    try:
        model = apps.get_model(model_name)
    except LookupError:
        return ""
    return (
        model.objects.filter(pk=pk)
        .values_list(field, flat=True)
        .first()
        or ""
    )


def _instance(entry):
    try:
        model = apps.get_model(entry.model)
        return model.objects.filter(pk=entry.object_id).first()
    except (LookupError, ValueError, TypeError):
        return None


def _keys(entry):
    changes = entry.changes if isinstance(entry.changes, dict) else {}
    before = changes.get("before") or {}
    after = changes.get("after") or {}
    return before, after, set(before) | set(after)


def _friendly_name(entry, after, before):
    for field in (
        "business_name",
        "name",
        "title",
        "code",
        "description",
        "payee",
        "reference",
        "invoice_number",
        "receipt_number",
    ):
        value = after.get(field) or before.get(field)
        if value:
            return str(value)
    obj = str(entry.object_repr or "").strip()
    if obj and " object (" not in obj:
        return obj
    return ""



def _changed_to(keys, after, field, value):
    return field in keys and after.get(field) == value


def describe_entry(entry, currency="KES"):
    """Return a sentence with no internal model or field names."""
    model = entry.model or ""
    action = entry.action or ""
    before, after, keys = _keys(entry)
    obj = entry.object_repr or ""
    instance = _instance(entry)
    label = MODEL_LABELS.get(model, "Record")
    verb = ACTION_VERBS.get(action, action or "changed")

    if model == "core.User":
        if action == "login":
            return "Signed in"
        if action == "create":
            return "Owner account created"
        if action == "update":
            return "Owner profile updated"
        return f"Owner account {verb}"

    if model == "payments.Payment":
        amount = _money((after or before).get("amount"), currency)
        receipt = obj or "receipt"
        if action == "void":
            return f"Payment {receipt} voided"
        if action == "update":
            return f"Payment {receipt} updated"
        tenant = ""
        if instance is not None and getattr(instance, "tenant_id", None):
            tenant = instance.tenant.business_name
        elif after.get("tenant"):
            tenant = _related_name("property.Tenant", after.get("tenant"), "business_name")
        if amount and tenant:
            return f"Payment of {amount} recorded for {tenant}"
        if amount:
            return f"Payment of {amount} recorded"
        return f"Payment {receipt} recorded"

    if model == "billing.Invoice":
        number = obj or "invoice"
        if action == "void" or _changed_to(keys, after, "status", "void"):
            return f"Invoice {number} voided"
        if action == "update":
            return f"Invoice {number} updated"
        tenant = ""
        if instance is not None and getattr(instance, "tenant_id", None):
            tenant = instance.tenant.business_name
        elif after.get("tenant"):
            tenant = _related_name("property.Tenant", after.get("tenant"), "business_name")
        return f"Invoice {number} issued for {tenant}" if tenant else f"Invoice {number} issued"

    if model == "property.Lease":
        unit = ""
        if instance is not None and getattr(instance, "unit_id", None):
            unit = instance.unit.code
        elif after.get("unit"):
            unit = _related_name("property.Unit", after.get("unit"), "code")
        tenant = ""
        if instance is not None and getattr(instance, "tenant_id", None):
            tenant = instance.tenant.business_name
        elif after.get("tenant"):
            tenant = _related_name("property.Tenant", after.get("tenant"), "business_name")
        place = f" for {tenant}" if tenant else ""
        unit_part = f" on unit {unit}" if unit else ""
        if action == "create":
            return f"Lease{place}{unit_part} created"
        if _changed_to(keys, after, "status", "terminated"):
            return f"Lease{unit_part or place} terminated"
        if "monthly_rent" in keys:
            return f"Rent{unit_part or place} updated"
        if "status" in keys:
            status = str(after.get("status") or "").replace("_", " ")
            return f"Lease{unit_part or place} marked {status or 'updated'}"
        return f"Lease{unit_part or place} updated"

    if model == "payments.PaymentAllocation":
        invoice = ""
        if instance is not None and getattr(instance, "invoice_id", None):
            invoice = instance.invoice.invoice_number
        return f"Payment allocated to invoice {invoice}" if invoice else "Payment allocation updated"

    if model == "operations.MaintenanceRequest":
        title = obj or "request"
        if action == "create":
            return f"Maintenance request \"{title}\" opened"
        if _changed_to(keys, after, "status", "done"):
            return f"Maintenance request \"{title}\" completed"
        return f"Maintenance request \"{title}\" {verb}"

    if model == "operations.Expense":
        amount = _money((after or before).get("amount"), currency)
        payee = str((after or before).get("payee") or "").strip()
        if amount and payee:
            return f"Expense of {amount} recorded for {payee}"
        if amount:
            return f"Expense of {amount} recorded"
        return f"Expense {verb}"

    if model == "operations.Deposit":
        amount = _money((after or before).get("amount_received"), currency)
        unit = ""
        if instance is not None and getattr(instance, "lease_id", None):
            unit = instance.lease.unit.code
        if amount and unit:
            return f"Deposit of {amount} received for unit {unit}"
        return f"Deposit of {amount} received" if amount else f"Deposit {verb}"

    if model == "operations.MoveOut":
        unit = ""
        if instance is not None and getattr(instance, "lease_id", None):
            unit = instance.lease.unit.code
        if _changed_to(keys, after, "status", "settled"):
            return f"Move-out for unit {unit} settled" if unit else "Move-out settled"
        return f"Move-out for unit {unit} planned" if unit else f"Move-out {verb}"

    if model in {"property.Unit", "property.Tenant", "property.Building", "property.Floor",
                 "property.TenantContact", "property.Document", "property.Prospect",
                 "operations.Prospect", "billing.ChargeType", "billing.LeaseCharge",
                 "property.UtilityType", "billing.UtilityType", "operations.ExpenseCategory"}:
        name = _friendly_name(entry, after, before)
        if action == "delete":
            return f"{label} {name} removed" if name else f"{label} removed"
        return f"{label} {name} {verb}" if name else f"{label} {verb}"


    if model in {"property.MeterReading", "billing.MeterReading"}:
        unit = ""
        if instance is not None and getattr(instance, "unit_id", None):
            unit = instance.unit.code
        return f"Meter reading for unit {unit} recorded" if unit else "Meter reading recorded"

    if model == "core.Settings":
        return "Settings updated"

    if action == "login":
        return "Signed in"
    if action in {"backup", "restore"}:
        return ACTION_VERBS[action].capitalize()

    name = _friendly_name(entry, after, before)
    if name:
        return f"{label} {name} {verb}"
    return f"{label} {verb}"

