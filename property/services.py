"""Business rules for leases and unit occupancy."""

from decimal import Decimal

from django.core.exceptions import ValidationError
from django.db.models import Q
from django.utils import timezone

from property.models import Lease, LeaseRentHistory, Unit

SERVICE_CHARGE_NAME = "Service charge (water, electricity, security, toilet)"
DEFAULT_ESCALATION_INTERVAL_MONTHS = 24


def validate_lease_fields(
    escalation_type: str,
    escalation_value,
    escalation_interval_months,
    next_escalation_date,
):
    """Shared escalation validation used by the model, forms and importer."""
    if escalation_type in (None, "", Lease.ESCALATION_NONE):
        return

    value = Decimal(str(escalation_value or "0"))
    if escalation_type == Lease.ESCALATION_PERCENT:
        if not (Decimal("0") < value <= Decimal("100")):
            raise ValidationError(
                {"escalation_value": "Percentage escalation must be above 0 and at most 100."}
            )
    elif escalation_type == Lease.ESCALATION_FIXED:
        if value <= 0:
            raise ValidationError(
                {"escalation_value": "Fixed escalation must be greater than 0."}
            )
    else:
        raise ValidationError({"escalation_type": "Unknown escalation type."})

    if not escalation_interval_months or escalation_interval_months < 1:
        raise ValidationError(
            {"escalation_interval_months": "Set the escalation interval in months."}
        )
    if not next_escalation_date:
        raise ValidationError(
            {"next_escalation_date": "Set the next escalation date."}
        )


def has_active_lease(unit, on_date=None) -> bool:
    on_date = on_date or timezone.localdate()
    return Lease.objects.filter(
        unit=unit,
        status=Lease.STATUS_ACTIVE,
        start_date__lte=on_date,
    ).filter(Q(end_date__gte=on_date) | Q(end_date__isnull=True)).exists()


def current_lease(unit, on_date=None):
    on_date = on_date or timezone.localdate()
    return (
        Lease.objects.filter(
            unit=unit,
            status=Lease.STATUS_ACTIVE,
            start_date__lte=on_date,
        )
        .filter(Q(end_date__gte=on_date) | Q(end_date__isnull=True))
        .select_related("tenant")
        .first()
    )


def sync_unit_status(unit) -> str:
    """Derive occupancy from leases, preserving a manual reserved flag."""
    if has_active_lease(unit):
        desired = Unit.STATUS_OCCUPIED
    elif unit.status == Unit.STATUS_OCCUPIED:
        desired = Unit.STATUS_VACANT
    else:
        desired = unit.status

    if desired != unit.status:
        unit.status = desired
        unit.save(update_fields=["status", "updated_at"])
    return unit.status


def refresh_unit_statuses():
    today = timezone.localdate()
    active_unit_ids = set(
        Lease.objects.filter(
            status=Lease.STATUS_ACTIVE,
            start_date__lte=today,
        )
        .filter(Q(end_date__gte=today) | Q(end_date__isnull=True))
        .values_list("unit_id", flat=True)
    )
    for unit in Unit.objects.all():
        if unit.pk in active_unit_ids:
            desired = Unit.STATUS_OCCUPIED
        elif unit.status == Unit.STATUS_OCCUPIED:
            desired = Unit.STATUS_VACANT
        else:
            desired = unit.status
        if desired != unit.status:
            unit.status = desired
            unit.save(update_fields=["status", "updated_at"])


def refresh_lease_statuses():
    """Expire leases whose end date has passed, then refresh unit occupancy."""
    today = timezone.localdate()
    expired = Lease.objects.filter(status=Lease.STATUS_ACTIVE, end_date__lt=today)
    for lease in expired:
        lease.status = Lease.STATUS_EXPIRED
        lease.save(update_fields=["status", "updated_at"])
    refresh_unit_statuses()


def record_initial_rent(lease, changed_by=None):
    return LeaseRentHistory.objects.create(
        lease=lease,
        effective_date=lease.start_date,
        old_rent=Decimal("0.00"),
        new_rent=lease.monthly_rent,
        reason=LeaseRentHistory.REASON_INITIAL,
        changed_by=changed_by,
    )


def record_rent_change(lease, old_rent, changed_by=None):
    return LeaseRentHistory.objects.create(
        lease=lease,
        effective_date=timezone.localdate(),
        old_rent=old_rent,
        new_rent=lease.monthly_rent,
        reason=LeaseRentHistory.REASON_MANUAL,
        changed_by=changed_by,
    )


def ensure_service_charge(lease, amount=None):
    """Attach the flat monthly service charge to a lease once.

    The amount lives in Settings so it is never hardcoded in billing logic.
    Water, electricity, security and toilet are covered by this one charge
    regardless of usage, so no meter reading is created.
    """
    from billing.models import ChargeType, LeaseCharge
    from core.models import Settings

    if amount is None:
        amount = Settings.load().service_charge_amount
    amount = Decimal(str(amount or "0"))

    charge_type, _created = ChargeType.objects.get_or_create(
        name=SERVICE_CHARGE_NAME,
        defaults={
            "kind": ChargeType.KIND_SERVICE,
            "vat_applicable": False,
            "is_active": True,
        },
    )
    charge, _created = LeaseCharge.objects.get_or_create(
        lease=lease,
        charge_type=charge_type,
        defaults={
            "amount": amount,
            "frequency": LeaseCharge.FREQUENCY_MONTHLY,
            "start_date": lease.start_date,
            "is_active": True,
        },
    )
    return charge

def lease_term_months(lease):
    """Number of calendar months in a fixed lease; 1 for open-ended rentals."""
    if not lease.end_date:
        return 1
    months = (
        (lease.end_date.year - lease.start_date.year) * 12
        + (lease.end_date.month - lease.start_date.month)
        + 1
    )
    return max(1, months)


def service_charge_estimate(lease, amount=None):
    """Accumulated service charge over the lease term, for the optional add-on."""
    from core.models import Settings

    if amount is None:
        amount = Settings.load().service_charge_amount
    rate = Decimal(str(amount or "0"))
    months = lease_term_months(lease)
    total = (rate * months).quantize(Decimal("0.01"))
    return months, rate, total
