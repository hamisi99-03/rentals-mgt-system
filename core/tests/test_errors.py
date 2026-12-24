import logging

import pytest
from django.test import RequestFactory

from core.middleware import FriendlyErrorMiddleware

pytestmark = pytest.mark.django_db


@pytest.fixture
def owner(django_user_model):
    return django_user_model.objects.create_user(
        username="owner",
        password="secret-pass-123",
        full_name="Owner One",
    )


def test_friendly_error_page_shows_header_retry_and_logs(owner, caplog):
    def explode(request):
        raise RuntimeError("reports exploded")

    middleware = FriendlyErrorMiddleware(explode)
    request = RequestFactory().get("/reports/")
    request.user = owner

    with caplog.at_level(logging.ERROR, logger="rentals.errors"):
        response = middleware(request)

    assert response.status_code == 500
    body = response.content.decode()
    assert '<h1 class="page-title">Something went wrong</h1>' in body
    assert "Retry" in body
    assert '<aside class="sidebar"' in body
    assert "reports exploded" in caplog.text


def test_missing_page_still_returns_404(client, owner):
    client.force_login(owner)
    response = client.get("/this-page-does-not-exist/")
    assert response.status_code == 404
    assert b"Page not found" in response.content
    assert b'<h1 class="page-title">Page not found</h1>' in response.content
