"""Auto-generate, edit and save a building's floors and units as one draft.

The register-building screen lets the owner describe the building shape once,
then edits the generated floors and units before anything is written. All
validation and persistence lives here so the view and tests share one path.
"""

import re
from decimal import Decimal, InvalidOperation

from django.core.exceptions import ValidationError
from django.db import transaction

from property.models import Building, Floor, Unit

MAX_FLOORS = 30
MAX_UNITS_PER_FLOOR = 100
MAX_GENERATED_UNITS = 500
MAX_DRAFT_UNITS = 1000
DEFAULT_FLOOR_COUNT = 1
DEFAULT_UNITS_PER_FLOOR = 10
DEFAULT_START_NUMBER = 1
DEFAULT_NUMBER_PADDING = 2

ALLOWED_UNIT_STATUSES = (Unit.STATUS_VACANT, Unit.STATUS_RESERVED)

FLOOR_FIELD_RE = re.compile(r"^floor-(\d+)-(name|sort_order|prefix)$")
UNIT_FIELD_RE = re.compile(
    r"^unit-(\d+)-(\d+)-(code|size_sqm|base_rent|status|notes)$"
)

_FLOOR_NAMES = [
    "Ground floor",
    "First floor",
    "Second floor",
    "Third floor",
    "Fourth floor",
    "Fifth floor",
    "Sixth floor",
    "Seventh floor",
    "Eighth floor",
    "Ninth floor",
    "Tenth floor",
    "Eleventh floor",
    "Twelfth floor",
    "Thirteenth floor",
    "Fourteenth floor",
    "Fifteenth floor",
    "Sixteenth floor",
    "Seventeenth floor",
    "Eighteenth floor",
    "Nineteenth floor",
    "Twentieth floor",
]


def floor_name_for_index(index: int) -> str:
    if 0 <= index < len(_FLOOR_NAMES):
        return _FLOOR_NAMES[index]
    return f"Floor {index + 1}"


def code_prefix_for_index(index: int) -> str:
    """A, B, ... Z, AA, AB ... for floor zero-based index."""
    prefix = ""
    number = index + 1
    while number > 0:
        number, remainder = divmod(number - 1, 26)
        prefix = chr(ord("A") + remainder) + prefix
    return prefix


def build_draft(
    floor_count,
    units_per_floor,
    size_sqm=Decimal("0.00"),
    base_rent=Decimal("0.00"),
    start_number=DEFAULT_START_NUMBER,
    number_padding=DEFAULT_NUMBER_PADDING,
    floor_offset=0,
):
    """Compute an editable draft for ``floor_count`` new floors."""
    try:
        floor_count = int(floor_count)
        units_per_floor = int(units_per_floor)
        start_number = int(start_number)
        number_padding = int(number_padding)
        floor_offset = int(floor_offset)
    except (TypeError, ValueError) as exc:
        raise ValidationError("Floor and unit counts must be whole numbers.") from exc

    if not 1 <= floor_count <= MAX_FLOORS:
        raise ValidationError(
            f"Generate between 1 and {MAX_FLOORS} floors at a time."
        )
    if not 1 <= units_per_floor <= MAX_UNITS_PER_FLOOR:
        raise ValidationError(
            f"Generate between 1 and {MAX_UNITS_PER_FLOOR} units per floor."
        )
    if floor_count * units_per_floor > MAX_GENERATED_UNITS:
        raise ValidationError(
            f"Generate at most {MAX_GENERATED_UNITS} units at a time."
        )
    if start_number < 1:
        raise ValidationError("The first unit number must be at least 1.")
    if not 1 <= number_padding <= 6:
        raise ValidationError("Code padding must be between 1 and 6 digits.")

    try:
        size = Decimal(str(size_sqm or "0")).quantize(Decimal("0.01"))
        rent = Decimal(str(base_rent or "0")).quantize(Decimal("0.01"))
    except (InvalidOperation, ValueError) as exc:
        raise ValidationError("Default size and rent must be numbers.") from exc

    floors = []
    for offset in range(floor_count):
        index = floor_offset + offset
        prefix = code_prefix_for_index(index)
        units = [
            {
                "code": f"{prefix}{number:0{number_padding}d}",
                "size_sqm": size,
                "base_rent": rent,
                "status": Unit.STATUS_VACANT,
                "notes": "",
                "errors": {},
            }
            for number in range(start_number, start_number + units_per_floor)
        ]
        floors.append(
            {
                "name": floor_name_for_index(index),
                "sort_order": index,
                "prefix": prefix,
                "units": units,
                "errors": {},
            }
        )
    return floors


def extract_draft(post):
    """Rebuild the nested floor/unit draft from flat POST field names."""
    floors = {}

    def floor_entry(index):
        return floors.setdefault(
            index,
            {"name": "", "sort_order": "", "prefix": "", "units": {}},
        )

    for key in post.keys():
        floor_match = FLOOR_FIELD_RE.match(key)
        if floor_match:
            floor_index = int(floor_match.group(1))
            floor_entry(floor_index)[floor_match.group(2)] = post.get(key, "")
            continue
        unit_match = UNIT_FIELD_RE.match(key)
        if unit_match:
            floor_index = int(unit_match.group(1))
            unit_index = int(unit_match.group(2))
            units = floor_entry(floor_index)["units"]
            unit = units.setdefault(
                unit_index,
                {
                    "code": "",
                    "size_sqm": "",
                    "base_rent": "",
                    "status": Unit.STATUS_VACANT,
                    "notes": "",
                },
            )
            unit[unit_match.group(3)] = post.get(key, "")

    draft = []
    for floor_index in sorted(floors):
        floor = floors[floor_index]
        draft.append(
            {
                "name": floor.get("name", ""),
                "sort_order": floor.get("sort_order", ""),
                "prefix": floor.get("prefix", ""),
                "units": [floor["units"][i] for i in sorted(floor["units"])],
            }
        )
    return draft


def _text(value) -> str:
    return "" if value is None else str(value).strip()


def _parse_decimal(value, label, errors, field, maximum=None) -> Decimal:
    text = _text(value)
    if not text:
        errors[field] = f"{label} is required."
        return Decimal("0.00")
    try:
        amount = Decimal(text.replace(",", ""))
        if not amount.is_finite():
            raise InvalidOperation
        amount = amount.quantize(Decimal("0.01"))
    except (InvalidOperation, ValueError):
        errors[field] = f"{label} must be a number."
        return Decimal("0.00")
    if amount < 0:
        errors[field] = f"{label} cannot be negative."
        return Decimal("0.00")
    if maximum is not None and amount >= maximum:
        errors[field] = f"{label} is too large."
        return Decimal("0.00")
    return amount


def _parse_sort_order(value, default):
    text = _text(value)
    if not text:
        return default, None
    try:
        number = int(text)
    except ValueError:
        return default, "Sort order must be a whole number."
    if number < 0:
        return default, "Sort order cannot be negative."
    return number, None


def _field_messages(display_floors):
    messages = []
    for floor_index, floor in enumerate(display_floors):
        floor_label = floor["name"] or f"Floor {floor_index + 1}"
        for message in floor["errors"].values():
            messages.append(f"{floor_label}: {message}")
        for unit in floor["units"]:
            unit_label = unit["code"] or "unit row"
            for message in unit["errors"].values():
                messages.append(f"{floor_label}, {unit_label}: {message}")
    return messages


def validate_draft(raw_floors, existing_floor_names=None, existing_codes=None):
    """Validate an edited draft.

    Returns ``(display_floors, cleaned_floors, messages)``. ``display_floors``
    always contains the submitted values plus nested per-field errors so the
    page can be re-rendered without losing edits. ``cleaned_floors`` is
    ``None`` whenever any error exists.
    """
    existing_floor_names = {
        _text(name).casefold() for name in (existing_floor_names or [])
    }
    existing_codes = {_text(code).casefold() for code in (existing_codes or [])}
    seen_floor_names = {}
    seen_codes = {}
    display_floors = []
    cleaned_floors = []
    has_errors = False
    total_units = 0

    for floor_index, raw_floor in enumerate(raw_floors):
        floor_errors = {}
        name = _text(raw_floor.get("name"))
        if not name:
            floor_errors["name"] = "Floor name is required."
        elif len(name) > 100:
            floor_errors["name"] = "Floor name must be at most 100 characters."
        elif name.casefold() in existing_floor_names:
            floor_errors["name"] = (
                f"A floor named '{name}' already exists in this building."
            )
        elif name.casefold() in seen_floor_names:
            floor_errors["name"] = f"Duplicate floor name '{name}'."
        else:
            seen_floor_names[name.casefold()] = floor_index

        sort_order, sort_error = _parse_sort_order(
            raw_floor.get("sort_order"), floor_index
        )
        if sort_error:
            floor_errors["sort_order"] = sort_error
        prefix = _text(raw_floor.get("prefix"))

        display_units = []
        cleaned_units = []
        for raw_unit in raw_floor.get("units", []):
            total_units += 1
            unit_errors = {}
            code = _text(raw_unit.get("code")).upper()
            if not code:
                unit_errors["code"] = "Unit code is required."
            elif len(code) > 20:
                unit_errors["code"] = "Unit code must be at most 20 characters."
            elif code.casefold() in existing_codes:
                unit_errors["code"] = f"Unit code '{code}' already exists."
            elif code.casefold() in seen_codes:
                unit_errors["code"] = f"Duplicate unit code '{code}' in this draft."
            else:
                seen_codes[code.casefold()] = (floor_index, len(display_units))

            size_sqm = _parse_decimal(
                raw_unit.get("size_sqm"),
                "Size",
                unit_errors,
                "size_sqm",
                maximum=Decimal("100000000"),
            )
            base_rent = _parse_decimal(
                raw_unit.get("base_rent"),
                "Rent",
                unit_errors,
                "base_rent",
                maximum=Decimal("10000000000"),
            )
            status = _text(raw_unit.get("status")).lower() or Unit.STATUS_VACANT
            if status not in ALLOWED_UNIT_STATUSES:
                unit_errors["status"] = "Choose vacant or reserved."
            notes = _text(raw_unit.get("notes"))

            display_units.append(
                {
                    "code": _text(raw_unit.get("code")),
                    "size_sqm": _text(raw_unit.get("size_sqm")),
                    "base_rent": _text(raw_unit.get("base_rent")),
                    "status": status,
                    "notes": notes,
                    "errors": unit_errors,
                }
            )
            cleaned_units.append(
                {
                    "code": code,
                    "size_sqm": size_sqm,
                    "base_rent": base_rent,
                    "status": status,
                    "notes": notes,
                }
            )
            if unit_errors:
                has_errors = True

        display_floors.append(
            {
                "name": name,
                "sort_order": _text(raw_floor.get("sort_order")),
                "prefix": prefix,
                "units": display_units,
                "errors": floor_errors,
            }
        )
        cleaned_floors.append(
            {
                "name": name,
                "sort_order": sort_order,
                "units": cleaned_units,
            }
        )
        if floor_errors:
            has_errors = True

    messages = []
    if not display_floors:
        messages.append("Add at least one floor before saving.")
        has_errors = True
    if total_units > MAX_DRAFT_UNITS:
        messages.append(
            f"A single save can create at most {MAX_DRAFT_UNITS} units."
        )
        has_errors = True

    if has_errors:
        messages = _field_messages(display_floors) + messages
        return display_floors, None, messages
    return display_floors, cleaned_floors, []


def save_draft(building, cleaned_floors):
    """Create the validated floors and units under an existing building."""
    created_floors = 0
    created_units = 0
    with transaction.atomic():
        for floor_data in cleaned_floors:
            floor = Floor(
                building=building,
                name=floor_data["name"],
                sort_order=floor_data["sort_order"],
            )
            floor.full_clean()
            floor.save()
            created_floors += 1
            for unit_data in floor_data["units"]:
                unit = Unit(
                    building=building,
                    floor=floor,
                    code=unit_data["code"],
                    size_sqm=unit_data["size_sqm"],
                    base_rent=unit_data["base_rent"],
                    status=unit_data["status"],
                    notes=unit_data["notes"],
                )
                unit.full_clean()
                unit.save()
                created_units += 1
    return created_floors, created_units


def create_building_with_draft(building_data, cleaned_floors):
    """Create a building and its draft floors/units atomically."""
    with transaction.atomic():
        building = Building(
            name=building_data["name"],
            address=building_data.get("address", ""),
            notes=building_data.get("notes", ""),
        )
        building.full_clean()
        building.save()
        save_draft(building, cleaned_floors)
        return building
