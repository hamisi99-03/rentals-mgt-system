/* Register-building draft editor: add/remove rows, renumber and live checks. */
(function () {
  "use strict";

  var form = document.getElementById("building-register-form");
  if (!form) return;

  var scope = form.querySelector("[data-draft-scope]");
  var saveButton = form.querySelector("[data-save-draft]");
  var floorTemplate = document.getElementById("draft-floor-template");
  var unitTemplate = document.getElementById("draft-unit-template");
  if (!scope || !floorTemplate || !unitTemplate) return;

  var FLOOR_NAMES = [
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
  ];

  function inputValue(name) {
    var input = form.querySelector('[name="' + name + '"]');
    return input ? input.value.trim() : "";
  }

  function floorName(index) {
    return FLOOR_NAMES[index] || "Floor " + (index + 1);
  }

  function codePrefix(index) {
    var prefix = "";
    var number = index + 1;
    while (number > 0) {
      var remainder = (number - 1) % 26;
      prefix = String.fromCharCode(65 + remainder) + prefix;
      number = Math.floor((number - 1) / 26);
    }
    return prefix;
  }

  function integerFrom(name, fallback) {
    var value = parseInt(inputValue(name), 10);
    return isFinite(value) ? value : fallback;
  }

  function defaults() {
    return {
      size: inputValue("default_size_sqm"),
      rent: inputValue("default_base_rent"),
      start: integerFrom("start_number", 1),
      padding: integerFrom("number_padding", 2),
    };
  }

  function instantiate(template, replacements) {
    var fragment = template.content.cloneNode(true);
    fragment.querySelectorAll("[name]").forEach(function (node) {
      var name = node.getAttribute("name");
      Object.keys(replacements).forEach(function (token) {
        name = name.split(token).join(String(replacements[token]));
      });
      node.setAttribute("name", name);
    });
    return fragment.firstElementChild;
  }

  function floorIndex(floor) {
    var input = floor.querySelector('[name^="floor-"][name$="-name"]');
    var match = input ? input.name.match(/^floor-(\d+)-name$/) : null;
    return match ? parseInt(match[1], 10) : 0;
  }

  function maxFloorIndex() {
    var highest = -1;
    scope.querySelectorAll('[name^="floor-"][name$="-name"]').forEach(function (input) {
      var match = input.name.match(/^floor-(\d+)-name$/);
      if (match) highest = Math.max(highest, parseInt(match[1], 10));
    });
    return highest;
  }

  function maxUnitIndex(floor) {
    var highest = -1;
    floor.querySelectorAll('[name^="unit-"]').forEach(function (input) {
      var match = input.name.match(/^unit-\d+-(\d+)-/);
      if (match) highest = Math.max(highest, parseInt(match[1], 10));
    });
    return highest;
  }

  function formatCode(prefix, number, padding) {
    var digits = String(number);
    while (digits.length < padding) digits = "0" + digits;
    return prefix + digits;
  }

  function nextCode(floor) {
    var settings = defaults();
    var prefixInput = floor.querySelector("[data-floor-prefix]");
    var prefix = prefixInput ? prefixInput.value.trim() : "";
    var highest = settings.start - 1;
    floor.querySelectorAll('input[name$="-code"]').forEach(function (input) {
      var code = input.value.trim().toUpperCase();
      var suffix = code;
      if (prefix && code.indexOf(prefix.toUpperCase()) === 0) {
        suffix = code.slice(prefix.length);
      } else if (prefix) {
        return;
      }
      if (/^\d+$/.test(suffix)) {
        highest = Math.max(highest, parseInt(suffix, 10));
      }
    });
    return formatCode(prefix, highest + 1, settings.padding);
  }

  function syncEmptyRow(floor) {
    var body = floor.querySelector("[data-unit-rows]");
    if (!body) return;
    var rows = body.querySelectorAll("[data-unit-row]");
    var empty = body.querySelector("[data-empty-row]");
    if (rows.length === 0) {
      if (!empty) {
        var row = document.createElement("tr");
        row.setAttribute("data-empty-row", "");
        var cell = document.createElement("td");
        cell.className = "table-empty";
        cell.colSpan = 6;
        cell.textContent = "No units on this floor yet. Add one below.";
        row.appendChild(cell);
        body.appendChild(row);
      }
    } else if (empty) {
      empty.remove();
    }
  }

  function addUnit(floor) {
    var settings = defaults();
    var code = nextCode(floor);
    var floorId = floorIndex(floor);
    var unitId = maxUnitIndex(floor) + 1;
    var row = instantiate(unitTemplate, { __F__: floorId, __U__: unitId });
    var sizeInput = row.querySelector('[name$="-size_sqm"]');
    var rentInput = row.querySelector('[name$="-base_rent"]');
    var codeInput = row.querySelector('[name$="-code"]');
    if (codeInput) codeInput.value = code;
    if (sizeInput) sizeInput.value = settings.size;
    if (rentInput) rentInput.value = settings.rent;
    var body = floor.querySelector("[data-unit-rows]");
    body.appendChild(row);
    syncEmptyRow(floor);
    refresh();
  }

  function addFloor() {
    var settings = defaults();
    var offset = parseInt(scope.dataset.floorOffset || "0", 10) || 0;
    var position = offset + scope.querySelectorAll("[data-floor]").length;
    var index = maxFloorIndex() + 1;
    var prefix = codePrefix(position);
    var floor = instantiate(floorTemplate, { __F__: index });
    var nameInput = floor.querySelector('[name$="-name"]');
    var sortInput = floor.querySelector('[name$="-sort_order"]');
    var prefixInput = floor.querySelector("[data-floor-prefix]");
    if (nameInput) nameInput.value = floorName(position);
    if (sortInput) sortInput.value = position;
    if (prefixInput) prefixInput.value = prefix;
    scope.appendChild(floor);
    addUnit(floor);
  }

  function renumberFloor(floor) {
    var settings = defaults();
    var prefixInput = floor.querySelector("[data-floor-prefix]");
    var prefix = prefixInput ? prefixInput.value.trim() : "";
    var number = settings.start;
    floor.querySelectorAll("[data-unit-row]").forEach(function (row) {
      var codeInput = row.querySelector('[name$="-code"]');
      if (codeInput) codeInput.value = formatCode(prefix, number, settings.padding);
      number += 1;
    });
    refresh();
  }

  function refresh() {
    var floors = scope.querySelectorAll("[data-floor]");
    var units = scope.querySelectorAll("[data-unit-row]");
    var floorCount = form.querySelector("[data-draft-floor-count]");
    var unitCount = form.querySelector("[data-draft-unit-count]");
    if (floorCount) floorCount.textContent = String(floors.length);
    if (unitCount) unitCount.textContent = String(units.length);

    var byCode = {};
    scope.querySelectorAll('input[name$="-code"]').forEach(function (input) {
      var code = input.value.trim().toUpperCase();
      if (!code) return;
      if (!byCode[code]) byCode[code] = [];
      byCode[code].push(input);
    });

    var duplicates = [];
    Object.keys(byCode).forEach(function (code) {
      var inputs = byCode[code];
      var isDuplicate = inputs.length > 1;
      if (isDuplicate) duplicates.push(code);
      inputs.forEach(function (input) {
        input.classList.toggle("is-duplicate", isDuplicate);
      });
    });

    scope.querySelectorAll('input[name$="-code"]').forEach(function (input) {
      var code = input.value.trim().toUpperCase();
      if (!byCode[code] || byCode[code].length <= 1) {
        input.classList.remove("is-duplicate");
      }
    });

    var warning = form.querySelector("[data-draft-warning]");
    if (warning) {
      duplicates.sort();
      warning.hidden = duplicates.length === 0;
      warning.textContent = duplicates.length
        ? "Duplicate unit codes in this draft: " + duplicates.join(", ") + ". Fix them before saving."
        : "";
    }
  }

  form.addEventListener("click", function (event) {
    var removeFloor = event.target.closest("[data-remove-floor]");
    if (removeFloor) {
      var floor = removeFloor.closest("[data-floor]");
      if (floor) floor.remove();
      refresh();
      return;
    }

    var removeUnit = event.target.closest("[data-remove-unit]");
    if (removeUnit) {
      var row = removeUnit.closest("[data-unit-row]");
      var parentFloor = removeUnit.closest("[data-floor]");
      if (row) row.remove();
      if (parentFloor) syncEmptyRow(parentFloor);
      refresh();
      return;
    }

    var addUnitButton = event.target.closest("[data-add-unit]");
    if (addUnitButton) {
      var targetFloor = addUnitButton.closest("[data-floor]");
      if (targetFloor) addUnit(targetFloor);
      return;
    }

    if (event.target.closest("[data-add-floor]")) {
      addFloor();
      return;
    }

    if (event.target.closest("[data-renumber-floor]")) {
      var renumberButton = event.target.closest("[data-renumber-floor]");
      var renumberTarget = renumberButton.closest("[data-floor]");
      if (renumberTarget) renumberFloor(renumberTarget);
      return;
    }

    if (event.target.closest("[data-apply-size]")) {
      var sizeValue = (form.querySelector("[data-bulk-size]") || {}).value || "";
      scope.querySelectorAll('input[name$="-size_sqm"]').forEach(function (input) {
        input.value = sizeValue;
      });
      return;
    }

    if (event.target.closest("[data-apply-rent]")) {
      var rentValue = (form.querySelector("[data-bulk-rent]") || {}).value || "";
      scope.querySelectorAll('input[name$="-base_rent"]').forEach(function (input) {
        input.value = rentValue;
      });
      return;
    }
  });

  scope.addEventListener("input", function (event) {
    if (event.target.matches('input[name$="-code"]')) refresh();
  });

  scope.addEventListener("keydown", function (event) {
    if (event.key !== "Enter") return;
    if (!event.target.matches("input, select")) return;
    if (!saveButton) return;
    event.preventDefault();
    saveButton.click();
  });

  form.addEventListener("submit", function (event) {
    var submitter = event.submitter;
    if (!submitter || submitter.value !== "generate") return;
    if (!scope.querySelector("[data-floor]")) return;
    if (!window.confirm("Regenerating replaces your current edits. Continue?")) {
      event.preventDefault();
    }
  });

  refresh();

  var reviewPanel = scope.closest("[data-autoscroll]");
  if (reviewPanel) {
    var reducedMotion = window.matchMedia("(prefers-reduced-motion: reduce)").matches;
    window.requestAnimationFrame(function () {
      reviewPanel.scrollIntoView({
        behavior: reducedMotion ? "auto" : "smooth",
        block: "start",
      });
    });
  }
})();
