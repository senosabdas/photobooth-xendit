from concurrent.futures import ThreadPoolExecutor
from types import SimpleNamespace
from unittest.mock import Mock

import pytest

from photobooth.services.session_service import SessionService


@pytest.fixture
def booth(monkeypatch):
    service = SessionService()
    clock = Mock(return_value=1000)
    monkeypatch.setattr("photobooth.services.session_service.time", SimpleNamespace(time=clock))
    monkeypatch.setattr(service, "_cleanup_inactive_session_media", Mock())
    return service, clock


def test_session_payment_retries(booth):
    service, clock = booth
    payment = service.create_session_payment("qr", "", 5)
    assert service.create_session_from_payment(payment) is None
    assert service.mark_xendit_id_paid("qr")
    with ThreadPoolExecutor(max_workers=8) as pool:
        results = list(pool.map(service.create_session_from_payment, [payment] * 32))
    token, seconds = results[0]
    assert seconds == 300
    assert len(set(results)) == service.active_session_count() == 1
    service._cleanup_inactive_session_media.assert_called_once()
    clock.return_value += 15
    assert service.mark_xendit_id_paid("qr")
    assert service.create_session_from_payment(payment) == (token, 285)
    assert service.invalidate(token)
    assert service.create_session_from_payment(payment) is None


def test_extension_retries(booth):
    service, clock = booth
    payment = service.create_session_payment("qr", "", 5)
    service.mark_xendit_id_paid("qr")
    token, _ = service.create_session_from_payment(payment)
    extension = service.create_extend_payment("extra", token, 2)
    assert service.apply_extend_payment(extension) is None
    assert service.mark_extend_paid("extra")
    with ThreadPoolExecutor(max_workers=8) as pool:
        assert set(pool.map(service.apply_extend_payment, [extension] * 32)) == {420}
    clock.return_value += 15
    assert service.mark_extend_paid("extra")
    assert service.apply_extend_payment(extension) == 405
    clock.return_value += 405
    assert service.apply_extend_payment(extension) is None
    assert service.create_session_from_payment(payment) is None
    assert not service.is_busy()
