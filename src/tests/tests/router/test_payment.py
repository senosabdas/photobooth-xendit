from concurrent.futures import ThreadPoolExecutor
from unittest.mock import Mock
from uuid import uuid4

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from photobooth.routers import payment
from photobooth.services import session_service


@pytest.mark.parametrize("status", ["COMPLETED", "SUCCEEDED"])
def test_extension_webhook_and_status_retries(monkeypatch, status):
    service = session_service.SessionService()
    monkeypatch.setattr(session_service, "session_service", service)
    monkeypatch.setattr(service, "_cleanup_inactive_session_media", Mock())
    monkeypatch.setattr(payment.appconfig.xendit, "webhook_token", "test-token")
    poll = Mock(side_effect=AssertionError("unexpected remote poll"))
    monkeypatch.setattr(payment.http_client, "get", poll)
    app = FastAPI()
    app.include_router(payment.payment_router)
    payment_id = service.create_session_payment("base", "", 5)
    service.mark_xendit_id_paid("base")
    with TestClient(app) as client:
        url = f"/payment/session/status/{payment_id}"
        token = client.get(url).json()["token"]
        assert client.get(url).json()["token"] == token
        extension = service.create_extend_payment("extra", token, 2)
        payload = {"event": "qr.payment", "data": {"qr_id": "extra", "status": status}}
        assert client.post("/payment/webhook", json=payload).status_code == 400
        assert not service.get_extend_payment(extension)["paid"]
        for _ in range(2):
            response = client.post("/payment/webhook", headers={"x-callback-token": "test-token"}, json=payload)
            assert response.status_code == 200
            result = client.get(f"/payment/session/extend-status/{extension}").json()
            assert result["status"] == "paid"
            assert 410 <= result["remaining_seconds"] <= 420
        poll.assert_not_called()
        service.invalidate(token)
        assert client.get(url).status_code == 410


@pytest.fixture
def checkout(monkeypatch):
    service = session_service.SessionService()
    monkeypatch.setattr(session_service, "session_service", service)
    monkeypatch.setattr(service, "_cleanup_inactive_session_media", Mock())
    monkeypatch.setattr(payment, "_print_payments", {})
    for key, value in dict(enabled=True, print_payment_enabled=True, session_payment_enabled=True, secret_key="test", webhook_token="token").items():
        monkeypatch.setattr(payment.appconfig.xendit, key, value)
    response = Mock()
    response.json.return_value = {"id": "qr-test", "qr_string": "test"}
    monkeypatch.setattr(payment.http_client, "post", Mock(return_value=response))
    poll = Mock()
    poll.status_code = 200
    poll.json.return_value = {"data": [{"status": "COMPLETED"}]}
    monkeypatch.setattr(payment.http_client, "get", Mock(return_value=poll))
    monkeypatch.setattr(payment.container.mediacollection_service, "get_item", Mock(return_value="photo"))
    monkeypatch.setattr(payment.container.share_service, "share", Mock())
    app = FastAPI()
    app.include_router(payment.payment_router)
    with TestClient(app) as client:
        yield client


def notify_paid(client):
    payload = {"event": "qr.payment", "data": {"qr_id": "qr-test", "status": "COMPLETED"}}
    assert client.post("/payment/webhook", headers={"x-callback-token": "token"}, json=payload).status_code == 200


@pytest.mark.parametrize("webhook_first", [True, False])
def test_voucher_only_after_payment(checkout, webhook_first):
    from photobooth.services.voucher_service import voucher_service

    code = str(uuid4())
    voucher_service.create(code, 100)
    try:
        response = checkout.post("/payment/session/create", params={"voucher_code": code})
        assert response.status_code == 200
        assert voucher_service.validate(code, 1000)["valid"]
        if webhook_first:
            notify_paid(checkout)
            assert not voucher_service.validate(code, 1000)["valid"]
        assert checkout.get("/payment/session/status/" + response.json()["session_payment_id"]).json()["status"] == "paid"
        notify_paid(checkout)
        assert next(v.used_count for v in voucher_service.list_all() if v.code == code.upper()) == 1
    finally:
        voucher_service.delete(code)


def test_paid_print_retries(checkout):
    mid = str(uuid4())
    response = checkout.post("/payment/print/create", params={"mediaitem_id": mid, "quantity": 3})
    assert response.status_code == 200
    data = response.json()
    assert data["total_amount"] == 3 * data["price_per_copy"]
    submit = "/payment/print/submit/" + data["payment_id"]
    status = "/payment/print/status/" + data["payment_id"]
    share = payment.container.share_service.share
    assert checkout.post(submit).status_code == 402
    share.assert_not_called()
    notify_paid(checkout)
    assert checkout.get(status).json() == checkout.get(status).json()
    share.side_effect = BlockingIOError("printer offline")
    assert checkout.post(submit).status_code == 503
    assert checkout.get(status).json()["print_status"] == "failed"
    assert checkout.post(submit).json()["print_status"] == "failed"
    share.assert_called_once_with("photo", 1, {"copies": "3"})
    share.side_effect = None
    assert checkout.post(submit + "?attempt=1").json()["print_status"] == "submitted"
    assert checkout.post(submit + "?attempt=1").json()["print_status"] == "submitted"
    assert checkout.get(status).json()["status"] == "paid"
    assert share.call_count == 2


def test_parallel_print_submission(checkout):
    response = checkout.post("/payment/print/create", params={"mediaitem_id": str(uuid4()), "quantity": 5})
    pid = response.json()["payment_id"]
    assert checkout.get("/payment/print/status/" + pid).json()["status"] == "paid"
    with ThreadPoolExecutor(max_workers=8) as pool:
        results = list(pool.map(payment.submit_paid_print, [pid] * 32))
    assert all(result["print_status"] in ("printing", "submitted") for result in results)
    payment.container.share_service.share.assert_called_once_with("photo", 1, {"copies": "5"})
