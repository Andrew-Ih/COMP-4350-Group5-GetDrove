"""Card endpoints: authentication, ownership, defaults and provider failures."""

from typing import cast
from uuid import uuid4

import pytest
from httpx import ASGITransport, AsyncClient

from common_security.testing import TestAuth
from payments.adapters.api.cards import get_card_operations
from payments.application.cards import Cards
from payments.application.ports import PaymentGatewayPort
from payments.domain.cards import HoldsNeedingCards, SavedCard
from payments.infrastructure.main import create_app
from payments.testing import FakeGateway, FakeOperations, MemoryCardUsage, MemoryCustomers

# What active holds need; set by tests (#464).
USAGE = MemoryCardUsage()


@pytest.fixture
def harness():
    customers = MemoryCustomers()
    gateway = FakeGateway()
    USAGE.holds = HoldsNeedingCards()
    operations = FakeOperations(Cards(customers, cast(PaymentGatewayPort, gateway)), USAGE)
    app = create_app()
    app.dependency_overrides[get_card_operations] = lambda: operations
    auth = TestAuth()
    auth.install(app)
    return app, auth, customers, gateway


async def test_setup_reuses_customer_and_returns_only_client_secret(harness) -> None:
    app, auth, customers, gateway = harness
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
        for _ in range(2):
            response = await client.post("/setup-intent", headers=auth.headers())
            assert response.status_code == 201
            assert response.json() == {"clientSecret": "seti_test_secret_example"}
    assert gateway.created == 1
    assert customers.values[auth.user_id].stripe_customer_id == f"cus_{auth.user_id}"
    assert len(set(gateway.setup_keys)) == 2


async def test_methods_refresh_after_setup_and_do_not_leak_between_users(harness) -> None:
    app, auth, customers, gateway = harness
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
        assert (await client.get("/methods", headers=auth.headers())).json() == []
        assert customers.values == {}
        await client.post("/setup-intent", headers=auth.headers())
        assert (await client.get(f"/internal/customers/{auth.user_id}/card")).json()[
            "hasCard"
        ] is False
        gateway.cards[f"cus_{auth.user_id}"] = [
            SavedCard("pm_old", "visa", "4242", 12, 2030, 1),
            SavedCard("pm_new", "mastercard", "4444", 1, 2031, 2),
        ]
        response = await client.get("/methods", headers=auth.headers())
        assert response.status_code == 200
        assert response.json() == [
            {
                "id": "pm_new",
                "brand": "mastercard",
                "last4": "4444",
                "expMonth": 1,
                "expYear": 2031,
                "isDefault": True,
            },
            {
                "id": "pm_old",
                "brand": "visa",
                "last4": "4242",
                "expMonth": 12,
                "expYear": 2030,
                "isDefault": False,
            },
        ]
        assert customers.values[auth.user_id].default_payment_method_id == "pm_new"
        assert (await client.get(f"/internal/customers/{auth.user_id}/card")).json() == {
            "userId": str(auth.user_id),
            "hasCard": True,
        }
        other = uuid4()
        assert (await client.get("/methods", headers=auth.headers(user_id=other))).json() == []
        assert (await client.get(f"/internal/customers/{other}/card")).json()["hasCard"] is False
        assert gateway.created == 1
        gateway.cards[f"cus_{auth.user_id}"] = []
        assert (await client.get("/methods", headers=auth.headers())).json() == []
        assert customers.values[auth.user_id].default_payment_method_id is None


@pytest.mark.parametrize(("method", "path"), [("POST", "/setup-intent"), ("GET", "/methods")])
async def test_authentication_required_before_card_operations(harness, method, path) -> None:
    app, _, customers, gateway = harness
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
        response = await client.request(method, path)
    assert response.status_code == 401
    assert gateway.created == 0
    assert customers.values == {}


@pytest.mark.parametrize("operation", ["setup", "methods", "internal"])
async def test_provider_failure_returns_contract_error(harness, operation) -> None:
    app, auth, _, gateway = harness
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
        await client.post("/setup-intent", headers=auth.headers())
        gateway.fail = True
        if operation == "setup":
            response = await client.post("/setup-intent", headers=auth.headers())
        else:
            path = (
                "/methods" if operation == "methods" else f"/internal/customers/{auth.user_id}/card"
            )
            response = await client.get(path, headers=auth.headers())
    assert response.status_code == 503
    assert response.json()["code"] == "payments_unavailable"
    assert "Provider failure" not in response.text


async def test_missing_key_keeps_health_auth_and_uuid_validation_working(monkeypatch) -> None:
    import payments.infrastructure.main as main
    from payments.infrastructure.settings import Settings

    monkeypatch.setattr(
        main, "get_settings", lambda: Settings(_env_file=None, stripe_secret_key=None)
    )
    app = main.create_app()
    auth = TestAuth()
    auth.install(app)
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
        assert (await client.get("/health")).status_code == 200
        assert (await client.get("/methods")).status_code == 401
        assert (await client.get("/internal/customers/not-a-uuid/card")).status_code == 422
        response = await client.get("/methods", headers=auth.headers())
        assert response.status_code == 503
        assert response.json()["code"] == "payments_unavailable"


def test_an_empty_key_means_no_stripe_instead_of_a_crash(monkeypatch) -> None:
    """docker-compose.yml passes an unset key as "" (#193): Payments must still start."""
    from pydantic import ValidationError

    from payments.infrastructure.settings import Settings

    monkeypatch.setenv("PAYMENTS_STRIPE_SECRET_KEY", "")
    assert Settings(_env_file=None).stripe_secret_key is None
    monkeypatch.setenv("PAYMENTS_STRIPE_SECRET_KEY", "sk_live_nope")
    with pytest.raises(ValidationError, match="sk_test_"):
        Settings(_env_file=None)


# ---------------------------------------------------------------- removing a card (#464)

OLD = SavedCard("pm_old", "visa", "4242", 12, 2030, 1)
NEW = SavedCard("pm_new", "mastercard", "4444", 1, 2031, 2)


async def with_cards(client, auth, gateway, *cards: SavedCard) -> None:
    await client.post("/setup-intent", headers=auth.headers())
    gateway.cards[f"cus_{auth.user_id}"] = list(cards)


async def test_removing_the_only_card_detaches_it_and_a_seat_needs_a_card_again(harness) -> None:
    app, auth, customers, gateway = harness
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
        await with_cards(client, auth, gateway, NEW)
        await client.get("/methods", headers=auth.headers())

        response = await client.delete("/methods/pm_new", headers=auth.headers())

        assert response.status_code == 204
        assert gateway.detached == ["pm_new"]  # removed in Stripe, not just hidden
        assert (await client.get("/methods", headers=auth.headers())).json() == []
        card = await client.get(f"/internal/customers/{auth.user_id}/card")
        assert card.json()["hasCard"] is False  # Trips asks for a card again
    assert customers.values[auth.user_id].default_payment_method_id is None


async def test_replacing_a_card_adds_the_new_one_then_removes_the_old_one(harness) -> None:
    app, auth, customers, gateway = harness
    # A ride next week still has to be held: it will use the new card.
    USAGE.holds = HoldsNeedingCards(unplaced=True)
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
        await with_cards(client, auth, gateway, OLD, NEW)

        response = await client.delete("/methods/pm_old", headers=auth.headers())

        assert response.status_code == 204
        [only] = (await client.get("/methods", headers=auth.headers())).json()
        assert (only["id"], only["isDefault"]) == ("pm_new", True)
    assert customers.values[auth.user_id].default_payment_method_id == "pm_new"


async def test_removing_the_newest_card_makes_the_older_one_the_default(harness) -> None:
    app, auth, customers, gateway = harness
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
        await with_cards(client, auth, gateway, OLD, NEW)

        response = await client.delete("/methods/pm_new", headers=auth.headers())

        assert response.status_code == 204
        [only] = (await client.get("/methods", headers=auth.headers())).json()
        assert (only["id"], only["isDefault"]) == ("pm_old", True)
    assert customers.values[auth.user_id].default_payment_method_id == "pm_old"


@pytest.mark.parametrize("whose", ["unknown", "someone_else", "no_customer"])
async def test_a_card_that_isnt_yours_is_not_found(harness, whose: str) -> None:
    app, auth, _, gateway = harness
    other = uuid4()
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
        await with_cards(client, auth, gateway, NEW)
        card_id, headers = "pm_new", auth.headers(user_id=other)
        if whose == "someone_else":
            # The other student has their own card; they try to remove this student's.
            await client.post("/setup-intent", headers=headers)
            gateway.cards[f"cus_{other}"] = [OLD]
        elif whose == "unknown":
            card_id, headers = "pm_missing", auth.headers()

        response = await client.delete(f"/methods/{card_id}", headers=headers)

    assert response.status_code == 404
    assert response.json()["code"] == "card_not_found"
    assert gateway.detached == []


@pytest.mark.parametrize(
    ("holds", "card_id", "cards"),
    [
        # A payment is held (or being held) on it.
        (HoldsNeedingCards(held=frozenset({"pm_old"})), "pm_old", (OLD, NEW)),
        # A ride still has to be held, and it's the last card.
        (HoldsNeedingCards(unplaced=True), "pm_new", (NEW,)),
        # A hold is about to be placed: it may be taking a card right now.
        (HoldsNeedingCards(unplaced=True, placing_soon=True), "pm_old", (OLD, NEW)),
    ],
)
async def test_a_card_a_hold_needs_cant_be_removed(harness, holds, card_id, cards) -> None:
    app, auth, _, gateway = harness
    USAGE.holds = holds
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
        await with_cards(client, auth, gateway, *cards)

        response = await client.delete(f"/methods/{card_id}", headers=auth.headers())

    assert response.status_code == 409
    assert response.json()["code"] == "card_in_use"
    assert gateway.detached == []


async def test_removing_a_card_when_stripe_is_down_is_unavailable(harness) -> None:
    app, auth, _, gateway = harness
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
        await with_cards(client, auth, gateway, NEW)
        gateway.fail_detach.add("pm_new")

        response = await client.delete("/methods/pm_new", headers=auth.headers())

    assert response.status_code == 503
    assert response.json()["code"] == "payments_unavailable"


async def test_removing_a_card_needs_a_login(harness) -> None:
    app, _, _, gateway = harness
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
        response = await client.delete("/methods/pm_new")
    assert response.status_code == 401
    assert gateway.detached == []


async def test_listing_cards_never_removes_any(harness) -> None:
    """A GET can be refetched or retried at any time, so it only reads."""
    app, auth, _, gateway = harness
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
        await with_cards(client, auth, gateway, OLD, NEW)

        listed = await client.get("/methods", headers=auth.headers())
        card = await client.get(f"/internal/customers/{auth.user_id}/card")

    assert [item["id"] for item in listed.json()] == ["pm_new", "pm_old"]
    assert card.json()["hasCard"] is True
    assert gateway.detached == []
