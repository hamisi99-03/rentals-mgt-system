from decimal import Decimal

import pytest
from django.urls import reverse

from property.building_registration import (
    build_draft,
    code_prefix_for_index,
    extract_draft,
    validate_draft,
)
from property.models import Building, Floor, Unit

pytestmark = pytest.mark.django_db


def generator_fields(**overrides):
    data = {
        "default_size_sqm": "24.00",
        "default_base_rent": "25000.00",
        "floor_count": "1",
        "units_per_floor": "2",
        "start_number": "1",
        "number_padding": "2",
    }
    data.update(overrides)
    return data


def draft_payload(draft, **overrides):
    data = {
        "action": "save",
        "name": "Mwangaza Plaza",
        "address": "Ngong Road",
        "notes": "",
    }
    data.update(generator_fields())
    for floor_index, floor in enumerate(draft):
        data[f"floor-{floor_index}-name"] = floor["name"]
        data[f"floor-{floor_index}-sort_order"] = floor["sort_order"]
        data[f"floor-{floor_index}-prefix"] = floor["prefix"]
        for unit_index, unit in enumerate(floor["units"]):
            data[f"unit-{floor_index}-{unit_index}-code"] = unit["code"]
            data[f"unit-{floor_index}-{unit_index}-size_sqm"] = unit["size_sqm"]
            data[f"unit-{floor_index}-{unit_index}-base_rent"] = unit["base_rent"]
            data[f"unit-{floor_index}-{unit_index}-status"] = unit["status"]
            data[f"unit-{floor_index}-{unit_index}-notes"] = unit["notes"]
    data.update(overrides)
    return data


def test_code_prefix_continues_after_z():
    assert code_prefix_for_index(0) == "A"
    assert code_prefix_for_index(25) == "Z"
    assert code_prefix_for_index(26) == "AA"


def test_build_draft_computes_names_prefixes_and_numbers():
    draft = build_draft(
        floor_count=2,
        units_per_floor=3,
        size_sqm=Decimal("20.00"),
        base_rent=Decimal("15000.00"),
        start_number=1,
        number_padding=3,
    )

    assert [floor["name"] for floor in draft] == ["Ground floor", "First floor"]
    assert [floor["prefix"] for floor in draft] == ["A", "B"]
    assert [unit["code"] for unit in draft[0]["units"]] == ["A001", "A002", "A003"]
    assert [unit["code"] for unit in draft[1]["units"]] == ["B001", "B002", "B003"]
    assert draft[0]["units"][0]["size_sqm"] == Decimal("20.00")
    assert draft[0]["units"][0]["base_rent"] == Decimal("15000.00")


def test_build_draft_offsets_existing_building():
    draft = build_draft(1, 2, floor_offset=1)
    assert draft[0]["name"] == "First floor"
    assert draft[0]["sort_order"] == 1
    assert [unit["code"] for unit in draft[0]["units"]] == ["B01", "B02"]


def test_extract_draft_handles_gaps_after_removed_rows():
    post = {
        "floor-2-name": "Second floor",
        "floor-2-sort_order": "2",
        "floor-2-prefix": "C",
        "unit-2-5-code": "C06",
        "unit-2-5-size_sqm": "25",
        "unit-2-5-base_rent": "30000",
        "unit-2-5-status": "vacant",
        "unit-2-5-notes": "",
    }
    draft = extract_draft(post)
    assert len(draft) == 1
    assert draft[0]["name"] == "Second floor"
    assert draft[0]["units"][0]["code"] == "C06"


def test_validate_draft_normalises_values_and_reports_duplicates():
    raw = [
        {
            "name": " Ground floor ",
            "sort_order": "0",
            "prefix": "A",
            "units": [
                {
                    "code": " a01 ",
                    "size_sqm": "24",
                    "base_rent": "25,000",
                    "status": "VACANT",
                    "notes": " Corner ",
                },
                {
                    "code": "A01",
                    "size_sqm": "24",
                    "base_rent": "25000",
                    "status": "vacant",
                    "notes": "",
                },
            ],
        }
    ]

    display, cleaned, messages = validate_draft(raw)

    assert cleaned is None
    assert display[0]["name"] == "Ground floor"
    assert display[0]["units"][1]["errors"]["code"]
    assert any("Duplicate unit code 'A01'" in message for message in messages)

    raw[0]["units"][1]["code"] = "A02"
    display, cleaned, messages = validate_draft(raw)
    assert messages == []
    assert cleaned[0]["units"][0]["code"] == "A01"
    assert cleaned[0]["units"][0]["size_sqm"] == Decimal("24.00")
    assert cleaned[0]["units"][0]["base_rent"] == Decimal("25000.00")
    assert cleaned[0]["units"][0]["notes"] == "Corner"


def test_validate_draft_rejects_bad_numbers_and_status():
    raw = [
        {
            "name": "Ground floor",
            "sort_order": "0",
            "prefix": "A",
            "units": [
                {
                    "code": "A01",
                    "size_sqm": "abc",
                    "base_rent": "-5",
                    "status": "occupied",
                    "notes": "",
                }
            ],
        }
    ]
    display, cleaned, messages = validate_draft(raw)
    assert cleaned is None
    errors = display[0]["units"][0]["errors"]
    assert set(errors) == {"size_sqm", "base_rent", "status"}
    assert len(messages) == 3


def test_register_page_generate_shows_editable_draft_without_saving(logged_in):
    response = logged_in.get(reverse("building_register"))
    assert response.status_code == 200
    assert b"Generate draft" in response.content

    response = logged_in.post(
        reverse("building_register"),
        {
            "action": "generate",
            "name": "Mwangaza Plaza",
            "address": "Ngong Road",
            "notes": "",
            **generator_fields(floor_count="2", units_per_floor="2"),
        },
    )
    assert response.status_code == 200
    draft = response.context["draft"]
    assert len(draft) == 2
    assert [unit["code"] for unit in draft[0]["units"]] == ["A01", "A02"]
    assert [unit["code"] for unit in draft[1]["units"]] == ["B01", "B02"]
    assert response.context["show_draft"] is True
    assert response.context["just_generated"] is True
    assert b"1. Building" in response.content
    assert b"2. Layout" in response.content
    assert b"3. Review" in response.content
    assert b"B02" in response.content
    assert Building.objects.count() == 0
    assert Floor.objects.count() == 0
    assert Unit.objects.count() == 0


def test_register_save_creates_edited_building_draft(logged_in):
    draft = build_draft(2, 2)
    payload = draft_payload(draft)
    payload["name"] = "Riverside Court"
    payload["floor-0-name"] = "Ground floor - shops"
    payload["unit-0-0-code"] = "g01"
    payload["unit-0-0-size_sqm"] = "31.50"
    payload["unit-0-0-base_rent"] = "32000.00"
    payload["unit-0-1-status"] = "reserved"
    payload["unit-1-1-notes"] = "Corner unit"

    response = logged_in.post(reverse("building_register"), payload)

    building = Building.objects.get(name="Riverside Court")
    assert response.status_code == 302
    assert response["Location"] == reverse(
        "building_detail", kwargs={"pk": building.pk}
    )
    assert list(building.floors.values_list("name", flat=True)) == [
        "Ground floor - shops",
        "First floor",
    ]
    first_unit = Unit.objects.get(code="G01")
    assert first_unit.building_id == building.pk
    assert first_unit.size_sqm == Decimal("31.50")
    assert first_unit.base_rent == Decimal("32000.00")
    assert Unit.objects.get(code="A02").status == Unit.STATUS_RESERVED
    assert Unit.objects.get(code="B02").notes == "Corner unit"
    assert building.units.count() == 4

    detail = logged_in.get(response["Location"])
    assert detail.status_code == 200
    assert b"Ground floor - shops" in detail.content
    assert b"G01" in detail.content
    assert detail.context["counts"]["floors"] == 2
    assert detail.context["counts"]["units"] == 4


def test_register_duplicate_code_blocks_entire_save(logged_in):
    draft = build_draft(1, 2)
    payload = draft_payload(draft)
    payload["unit-0-1-code"] = "a01"

    response = logged_in.post(reverse("building_register"), payload)

    assert response.status_code == 200
    assert Building.objects.count() == 0
    assert Floor.objects.count() == 0
    assert Unit.objects.count() == 0
    assert any(
        "Duplicate unit code" in message
        for message in response.context["draft_messages"]
    )
    assert b"Duplicate unit code" in response.content
    assert response.context["draft"][0]["units"][1]["code"] == "a01"


def test_register_existing_unit_code_blocks_save(logged_in, building, floor, unit):
    draft = build_draft(1, 2)
    payload = draft_payload(draft)
    payload["name"] = "New Building"
    payload["unit-0-0-code"] = unit.code

    response = logged_in.post(reverse("building_register"), payload)

    assert response.status_code == 200
    assert not Building.objects.filter(name="New Building").exists()
    assert any(
        "already exists" in message
        for message in response.context["draft_messages"]
    )


def test_register_duplicate_floor_name_blocks_save(logged_in):
    draft = build_draft(2, 1)
    payload = draft_payload(draft)
    payload["floor-1-name"] = "Ground floor"

    response = logged_in.post(reverse("building_register"), payload)

    assert response.status_code == 200
    assert Building.objects.count() == 0
    assert any(
        "Duplicate floor name" in message
        for message in response.context["draft_messages"]
    )


def test_register_save_with_no_floors_is_blocked(logged_in):
    payload = {
        "action": "save",
        "name": "Empty Building",
        "address": "",
        "notes": "",
        **generator_fields(),
    }
    response = logged_in.post(reverse("building_register"), payload)
    assert response.status_code == 200
    assert Building.objects.count() == 0
    assert any(
        "Add at least one floor" in message
        for message in response.context["draft_messages"]
    )


def test_register_generate_respects_total_limit(logged_in):
    response = logged_in.post(
        reverse("building_register"),
        {
            "action": "generate",
            "name": "Too Big",
            "address": "",
            "notes": "",
            **generator_fields(floor_count="30", units_per_floor="100"),
        },
    )
    assert response.status_code == 200
    assert response.context["show_draft"] is False
    assert b"Generate at most 500 units" in response.content


def test_add_units_to_existing_building_offsets_floor_names_and_codes(
    logged_in, building, floor, unit
):
    response = logged_in.get(reverse("building_add_units", kwargs={"pk": building.pk}))
    assert response.status_code == 200

    response = logged_in.post(
        reverse("building_add_units", kwargs={"pk": building.pk}),
        {
            "action": "generate",
            **generator_fields(floor_count="1", units_per_floor="2"),
        },
    )
    assert response.status_code == 200
    draft = response.context["draft"]
    assert draft[0]["name"] == "First floor"
    assert [item["code"] for item in draft[0]["units"]] == ["B01", "B02"]

    payload = draft_payload(draft)
    response = logged_in.post(
        reverse("building_add_units", kwargs={"pk": building.pk}), payload
    )

    assert response.status_code == 302
    assert response["Location"] == reverse(
        "building_detail", kwargs={"pk": building.pk}
    )
    assert Building.objects.count() == 1
    building.refresh_from_db()
    assert building.floors.count() == 2
    assert building.units.count() == 3
    assert set(building.units.values_list("code", flat=True)) == {"A01", "B01", "B02"}
    assert building.floors.get(name="First floor").sort_order == 1
    detail = logged_in.get(response["Location"])
    assert detail.status_code == 200
    assert detail.context["counts"]["units"] == 3


def test_add_units_rejects_existing_floor_name(logged_in, building, floor):
    draft = build_draft(1, 2, floor_offset=1)
    payload = draft_payload(draft)
    payload["floor-0-name"] = floor.name

    response = logged_in.post(
        reverse("building_add_units", kwargs={"pk": building.pk}), payload
    )
    assert response.status_code == 200
    assert building.floors.count() == 1
    assert any(
        "already exists in this building" in message
        for message in response.context["draft_messages"]
    )


def test_buildings_page_is_building_first(logged_in):
    response = logged_in.get(reverse("buildings"))
    assert response.status_code == 200
    assert b"Register building" in response.content
    assert b"Add a building only" not in response.content


def test_unit_create_requires_building_then_floor_and_prefills(logged_in):
    response = logged_in.get(reverse("unit_create"))
    assert response.status_code == 302
    assert response["Location"] == reverse("building_register")

    building = Building.objects.create(name="Mwangaza Plaza")
    response = logged_in.get(reverse("unit_create"))
    assert response.status_code == 302
    assert response["Location"] == reverse("buildings")

    floor = Floor.objects.create(building=building, name="Ground floor")
    response = logged_in.get(
        reverse("unit_create")
        + f"?building={building.pk}&floor={floor.pk}"
    )
    assert response.status_code == 200
    assert response.context["form"].initial["building"] == building
    assert response.context["form"].initial["floor"] == floor


def test_register_pages_require_login(client, building):
    for url in (
        reverse("building_register"),
        reverse("building_add_units", kwargs={"pk": building.pk}),
    ):
        response = client.get(url)
        assert response.status_code == 302
        assert "/accounts/login/" in response["Location"]
