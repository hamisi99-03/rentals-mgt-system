"""Report filter forms."""

from django import forms
from django.utils import timezone

from core.forms import apply_widget_classes
from property.models import Building, Tenant

DATE_FORMAT = "%d/%m/%Y"
DATE_INPUT_FORMATS = ["%d/%m/%Y", "%Y-%m-%d"]


def _date_field(label=None):
    return forms.DateField(
        label=label,
        input_formats=DATE_INPUT_FORMATS,
        widget=forms.TextInput(
            attrs={
                "placeholder": "dd/mm/yyyy",
                "autocomplete": "off",
                "inputmode": "numeric",
            }
        ),
    )


def _apply_date_format(form):
    for name in ("as_of", "start_date", "end_date"):
        if name in form.fields:
            form.fields[name].widget.format = DATE_FORMAT


class DateRangeForm(forms.Form):
    start_date = _date_field("Start date")
    end_date = _date_field("End date")

    def __init__(self, *args, **kwargs):
        initial = dict(kwargs.get("initial") or {})
        today = timezone.localdate()
        initial.setdefault("start_date", today.replace(month=1, day=1))
        initial.setdefault("end_date", today)
        kwargs["initial"] = initial
        super().__init__(*args, **kwargs)
        apply_widget_classes(self)
        _apply_date_format(self)

    def clean(self):
        cleaned = super().clean()
        start = cleaned.get("start_date")
        end = cleaned.get("end_date")
        if start and end and end < start:
            raise forms.ValidationError("End date cannot be before the start date.")
        return cleaned


class ArrearsForm(forms.Form):
    as_of = _date_field("As of")

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        apply_widget_classes(self)
        _apply_date_format(self)


class OccupancyForm(forms.Form):
    building = forms.ModelChoiceField(
        queryset=Building.objects.all(), required=False, empty_label="All buildings"
    )

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        apply_widget_classes(self)


class TenantStatementForm(DateRangeForm):
    tenant = forms.ModelChoiceField(
        queryset=Tenant.objects.order_by("business_name"),
        label="Tenant",
    )
