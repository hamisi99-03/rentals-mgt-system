/* Small UI helpers: dialogs, confirmations, flash messages, lock app. */
(function () {
  "use strict";

  function openDialog(id) {
    var dialog = document.getElementById(id);
    if (dialog && typeof dialog.showModal === "function") {
      dialog.showModal();
    }
  }

  function closeDialog(dialog) {
    if (dialog && typeof dialog.close === "function") {
      dialog.close();
    }
  }

  function lockApp() {
    var root = document.documentElement;
    var token = document.querySelector('meta[name="csrf-token"]');
    var headers = {};
    if (token) headers["X-CSRFToken"] = token.content;
    fetch(root.dataset.lockUrl, { method: "POST", headers: headers, credentials: "same-origin" })
      .catch(function () {})
      .finally(function () {
        window.location.href = root.dataset.loginUrl + "?locked=1";
      });
  }

  document.addEventListener("click", function (event) {
    var opener = event.target.closest("[data-dialog-open]");
    if (opener) {
      event.preventDefault();
      openDialog(opener.dataset.dialogOpen);
      return;
    }

    var closer = event.target.closest("[data-dialog-close]");
    if (closer) {
      event.preventDefault();
      closeDialog(closer.closest("dialog"));
      return;
    }

    var lockButton = event.target.closest("[data-lock-app]");
    if (lockButton) {
      event.preventDefault();
      lockApp();
      return;
    }

    var menu = document.querySelector(".user-menu[open]");
    if (menu && !menu.contains(event.target)) {
      menu.removeAttribute("open");
    }

    var dismiss = event.target.closest("[data-flash-close]");
    if (dismiss) {
      var flash = dismiss.closest(".flash");
      if (flash) flash.remove();
    }
  });

  document.addEventListener("submit", function (event) {
    var form = event.target;
    if (!(form instanceof HTMLFormElement)) return;
    var message = form.dataset.confirm;
    if (message && !window.confirm(message)) {
      event.preventDefault();
    }
  });

  document.querySelectorAll("dialog").forEach(function (dialog) {
    if (dialog.dataset.openOnLoad === "true") {
      openDialog(dialog.id);
    }
  });

  document.querySelectorAll(".flash").forEach(function (flash) {
    window.setTimeout(function () {
      flash.remove();
    }, 6500);
  });
})();

/* Idle lock: the server also enforces this on the next request. */
(function () {
  "use strict";

  var root = document.documentElement;
  var minutes = parseInt(root.dataset.idleMinutes || "0", 10);
  var lockUrl = root.dataset.lockUrl;
  var loginUrl = root.dataset.loginUrl;
  if (!minutes || !lockUrl || !loginUrl) return;

  var timer = null;
  var last = 0;

  function lock() {
    var token = document.querySelector('meta[name="csrf-token"]');
    var headers = {};
    if (token) headers["X-CSRFToken"] = token.content;
    fetch(lockUrl, { method: "POST", headers: headers, credentials: "same-origin" })
      .catch(function () {})
      .finally(function () {
        window.location.href = loginUrl + "?locked=1";
      });
  }

  function reset() {
    if (timer) window.clearTimeout(timer);
    timer = window.setTimeout(lock, minutes * 60000);
  }

  ["mousemove", "mousedown", "keydown", "scroll", "touchstart", "visibilitychange"].forEach(
    function (name) {
      window.addEventListener(
        name,
        function () {
          var now = Date.now();
          if (now - last > 1000) {
            last = now;
            reset();
          }
        },
        { passive: true }
      );
    }
  );

  reset();
})();

/* Dashboard polish: slide-over details and quick actions. */
(function () {
  "use strict";

  var drawer = document.getElementById("tenant-drawer");
  var lastFocused = null;

  function setText(selector, value) {
    if (!drawer) return;
    var node = drawer.querySelector(selector);
    if (node) node.textContent = value || "-";
  }

  function openDrawer(trigger) {
    if (!drawer) return;
    lastFocused = trigger;

    var data = trigger.dataset;
    setText("[data-drawer-title]", data.name);
    setText("[data-drawer-name]", data.name);
    setText("[data-drawer-meta]", data.trade && data.trade !== "-" ? data.trade : "Tenant");
    setText("[data-drawer-trade]", data.trade);
    setText("[data-drawer-contact]", data.contact);
    setText("[data-drawer-phone]", data.phone);

    var unitNode = drawer.querySelector("[data-drawer-unit]");
    if (unitNode) {
      unitNode.textContent = "";
      if (data.unit && data.unit !== "-") {
        var unitBadge = document.createElement("span");
        unitBadge.className = "unit-badge";
        unitBadge.textContent = data.unit;
        unitNode.appendChild(unitBadge);
      } else {
        unitNode.textContent = "-";
      }
    }

    var statusNode = drawer.querySelector("[data-drawer-status]");
    if (statusNode) {
      statusNode.textContent = "";
      var badge = document.createElement("span");
      badge.className = "badge" + (data.statusTone ? " badge--" + data.statusTone : "");
      badge.textContent = data.status || "-";
      statusNode.appendChild(badge);
    }

    var avatar = drawer.querySelector("[data-drawer-avatar]");
    if (avatar) {
      avatar.className =
        "entity-avatar entity-avatar--lg" + (data.tone ? " entity-avatar--" + data.tone : "");
      avatar.textContent = data.initials || "-";
    }

    var editLink = drawer.querySelector("[data-drawer-edit]");
    if (editLink && data.editUrl) editLink.setAttribute("href", data.editUrl);
    var openLink = drawer.querySelector("[data-drawer-open]");
    if (openLink && data.detailUrl) openLink.setAttribute("href", data.detailUrl);

    drawer.classList.add("is-open");
    drawer.setAttribute("aria-hidden", "false");
    document.documentElement.classList.add("drawer-open");

    document.querySelectorAll("details.row-menu[open]").forEach(function (menu) {
      menu.removeAttribute("open");
    });

    var closeButton = drawer.querySelector(".drawer__header [data-drawer-close]");
    if (closeButton) {
      window.setTimeout(function () {
        closeButton.focus();
      }, 40);
    }
  }

  function closeDrawer() {
    if (!drawer || !drawer.classList.contains("is-open")) return;
    drawer.classList.remove("is-open");
    drawer.setAttribute("aria-hidden", "true");
    document.documentElement.classList.remove("drawer-open");
    if (lastFocused && typeof lastFocused.focus === "function") lastFocused.focus();
  }

  document.addEventListener("click", function (event) {
    var trigger = event.target.closest("[data-drawer-trigger]");
    if (trigger) {
      event.preventDefault();
      openDrawer(trigger);
      return;
    }

    var closer = event.target.closest("[data-drawer-close]");
    if (closer) {
      event.preventDefault();
      closeDrawer();
      return;
    }

    var copyButton = event.target.closest("[data-copy]");
    if (copyButton) {
      event.preventDefault();
      var value = copyButton.getAttribute("data-copy") || "";
      var markCopied = function () {
        copyButton.classList.add("is-copied");
        window.setTimeout(function () {
          copyButton.classList.remove("is-copied");
        }, 1400);
      };

      if (navigator.clipboard && window.isSecureContext) {
        navigator.clipboard.writeText(value).then(markCopied).catch(function () {});
      } else {
        var helper = document.createElement("textarea");
        helper.value = value;
        helper.setAttribute("readonly", "");
        helper.style.position = "fixed";
        helper.style.opacity = "0";
        document.body.appendChild(helper);
        helper.select();
        try {
          document.execCommand("copy");
          markCopied();
        } catch (error) {
          /* ignore */
        }
        document.body.removeChild(helper);
      }
      return;
    }

    var openMenu = document.querySelector("details.row-menu[open]");
    if (openMenu && !openMenu.contains(event.target)) {
      openMenu.removeAttribute("open");
    }
  });

  document.addEventListener("keydown", function (event) {
    var target = event.target;
    var typing =
      target &&
      (target.tagName === "INPUT" ||
        target.tagName === "TEXTAREA" ||
        target.tagName === "SELECT" ||
        target.isContentEditable);

    if (event.key === "Escape") {
      closeDrawer();
      document.querySelectorAll("dialog[open]").forEach(function (dialog) {
        if (typeof dialog.close === "function") dialog.close();
      });
      document.querySelectorAll("details.row-menu[open]").forEach(function (menu) {
        menu.removeAttribute("open");
      });
      return;
    }

    var searchShortcut =
      event.key === "/" || ((event.metaKey || event.ctrlKey) && event.key.toLowerCase() === "k");
    if (searchShortcut && !typing) {
      var searchInput = document.getElementById("global-search");
      if (searchInput && document.body.contains(searchInput)) {
        event.preventDefault();
        searchInput.focus();
        searchInput.select();
      }
    }
  });
})();

/* Shared loading state: show on submit, hide when returning via back/forward cache. */
(function () {
  "use strict";

  var overlay = document.querySelector("[data-loading-overlay]");
  if (!overlay) return;

  function hide() {
    overlay.hidden = true;
  }

  window.addEventListener("pageshow", hide);

  document.addEventListener("submit", function (event) {
    var form = event.target;
    if (!(form instanceof HTMLFormElement)) return;
    if (event.defaultPrevented) return;
    if ((form.method || "get").toLowerCase() === "get") return;
    overlay.hidden = false;
  });
})();
