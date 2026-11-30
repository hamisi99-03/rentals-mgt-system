/* Shared interaction polish: remembered Table/Cards toggle, bulk selection,
   row navigation, counters and reduced-motion-aware feedback. */
(function () {
  "use strict";

  var reducedMotion = window.matchMedia("(prefers-reduced-motion: reduce)").matches;

  /* ---- Table / Cards view toggle, remembered per page ---- */
  function initViewToggles() {
    document.querySelectorAll("[data-view-toggle-group]").forEach(function (group) {
      var key = group.dataset.viewKey || "default";
      var buttons = group.querySelectorAll("[data-view-target]");
      var container = group.closest("[data-view-scope]") || document;

      function apply(view, persist) {
        buttons.forEach(function (button) {
          var active = button.dataset.viewTarget === view;
          button.classList.toggle("is-active", active);
          button.setAttribute("aria-pressed", active ? "true" : "false");
        });
        container.querySelectorAll("[data-view-panel]").forEach(function (panel) {
          panel.hidden = panel.dataset.viewPanel !== view;
        });
        if (persist) {
          try {
            window.localStorage.setItem("rentals.view." + key, view);
          } catch (error) {
            /* storage may be unavailable */
          }
        }
      }

      var stored = null;
      try {
        stored = window.localStorage.getItem("rentals.view." + key);
      } catch (error) {
        stored = null;
      }
      var valid = stored && Array.prototype.some.call(buttons, function (button) {
        return button.dataset.viewTarget === stored;
      });
      apply(valid ? stored : (group.dataset.defaultView || "table"), false);

      buttons.forEach(function (button) {
        button.addEventListener("click", function () {
          apply(button.dataset.viewTarget, true);
        });
      });
    });
  }

  /* ---- Bulk selection ---- */
  function initBulkSelection() {
    document.querySelectorAll("[data-bulk-scope]").forEach(function (scope) {
      var checks = scope.querySelectorAll("[data-bulk-check]");
      var bar = scope.querySelector("[data-bulk-bar]") || document.querySelector("[data-bulk-bar]");
      var countNode = bar ? bar.querySelector("[data-bulk-count]") : null;
      var selectAll = scope.querySelector("[data-bulk-all]");

      function refresh() {
        var selected = 0;
        checks.forEach(function (check) {
          var selectedNow = check.checked;
          if (selectedNow) selected += 1;
          var row = check.closest("tr");
          if (row) row.classList.toggle("is-selected", selectedNow);
          var card = check.closest(".record-card");
          if (card) card.classList.toggle("is-selected", selectedNow);
        });
        if (countNode) countNode.textContent = String(selected);
        if (bar) bar.classList.toggle("is-visible", selected > 0);
        if (selectAll) {
          selectAll.checked = selected > 0 && selected === checks.length;
          selectAll.indeterminate = selected > 0 && selected < checks.length;
        }
      }

      checks.forEach(function (check) {
        check.addEventListener("change", refresh);
      });

      if (selectAll) {
        selectAll.addEventListener("change", function () {
          checks.forEach(function (check) {
            check.checked = selectAll.checked;
          });
          refresh();
        });
      }

      var clear = bar ? bar.querySelector("[data-bulk-clear]") : null;
      if (clear) {
        clear.addEventListener("click", function () {
          checks.forEach(function (check) {
            check.checked = false;
          });
          refresh();
        });
      }
      refresh();
    });
  }

  /* ---- Whole-row navigation (ignores interactive controls) ---- */
  document.addEventListener("click", function (event) {
    var row = event.target.closest("[data-row-href]");
    if (!row) return;
    if (event.target.closest("a, button, input, select, textarea, label, summary, details")) return;
    window.location.assign(row.dataset.rowHref);
  });

  /* ---- Hero counters (once on load) ---- */
  function initCounters() {
    if (reducedMotion) return;
    document.querySelectorAll("[data-count-up]").forEach(function (node) {
      var target = Number(node.dataset.countUp || "0");
      if (!isFinite(target) || target === 0) return;
      var prefix = node.dataset.countPrefix || "";
      var decimals = Number(node.dataset.countDecimals || "0");
      var duration = 700;
      var started = null;

      function frame(timestamp) {
        if (started === null) started = timestamp;
        var progress = Math.min((timestamp - started) / duration, 1);
        var eased = 1 - Math.pow(1 - progress, 3);
        var value = target * eased;
        node.textContent =
          prefix +
          value.toLocaleString(undefined, {
            minimumFractionDigits: decimals,
            maximumFractionDigits: decimals,
          });
        if (progress < 1) window.requestAnimationFrame(frame);
      }
      window.requestAnimationFrame(frame);
    });
  }

  if (document.readyState === "loading") {
    document.addEventListener("DOMContentLoaded", function () {
      initViewToggles();
      initBulkSelection();
      initCounters();
    });
  } else {
    initViewToggles();
    initBulkSelection();
    initCounters();
  }
})();
