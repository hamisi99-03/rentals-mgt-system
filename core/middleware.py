"""Attach the current request user to a thread-local for automatic audit stamps."""

import logging
import threading
from datetime import datetime, timedelta

from django.contrib import messages
from django.contrib.auth import logout
from django.core.exceptions import PermissionDenied
from django.http import Http404
from django.shortcuts import redirect, render
from django.urls import reverse
from django.utils import timezone

logger = logging.getLogger("rentals.errors")
_local = threading.local()


def get_current_user():
    user = getattr(_local, "user", None)
    if user is not None and getattr(user, "is_authenticated", False):
        return user
    return None


def set_current_user(user):
    _local.user = user


class CurrentUserMiddleware:
    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        set_current_user(getattr(request, "user", None))
        try:
            return self.get_response(request)
        finally:
            set_current_user(None)

class FriendlyErrorMiddleware:
    """Log unexpected view errors and render the shared friendly error page."""

    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        try:
            return self.get_response(request)
        except (Http404, PermissionDenied):
            raise
        except Exception:  # noqa: BLE001 - convert any unexpected error into a calm page
            logger.exception(
                "Unhandled error on %s %s", request.method, request.path
            )
            try:
                return render(request, "500.html", status=500)
            except Exception:  # noqa: BLE001 - error rendering must not raise again
                logger.exception("Could not render the friendly error page")
                return render(request, "components/error_state.html", status=500)


class IdleLockMiddleware:
    """Lock the single owner session after the configured inactivity period."""

    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        user = getattr(request, "user", None)
        if user is not None and user.is_authenticated:
            limit = getattr(user, "auto_lock_minutes", 15) or 15
            now = timezone.now()
            last_raw = request.session.get("last_activity")
            if last_raw:
                try:
                    last = datetime.fromisoformat(last_raw)
                except (TypeError, ValueError):
                    last = None
                if last is not None and now - last > timedelta(minutes=limit):
                    logout(request)
                    messages.info(
                        request,
                        "Screen locked after inactivity. Sign in again to continue.",
                    )
                    return redirect(reverse("login") + "?locked=1")
            request.session["last_activity"] = now.isoformat()
        return self.get_response(request)
