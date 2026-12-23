from datetime import datetime
from types import SimpleNamespace

import httpx

from app import config
from agent import confirm
from services import guardrails as g


def open_dish(client, name):
    found = client.get("/api/restaurants", params={"query": name}).json()["restaurants"]
    return found[0]["matching_dishes"][0]


def add(client, dish_id, quantity=1):
    return client.post("/api/cart/items", json={"dish_id": dish_id, "quantity": quantity})


def test_allergen_and_diet_are_blocked(new_user):
    dish = open_dish(new_user(), "Paneer")
    assert add(new_user(allergens=["dairy"]), dish["id"]).json()["error"] == "blocked_dish"
    chicken = open_dish(new_user(), "Chicken")
    assert add(new_user(diet="veg"), chicken["id"]).json()["error"] == "blocked_dish"


def test_confirmation_is_required_and_single_use(new_user):
    client = new_user(budget=5000)
    dish = open_dish(client, "Chicken Biryani")
    add(client, dish["id"])
    assert client.post("/api/orders", json={"confirmation_id": "made-up"}).status_code == 400
    cid = client.post("/api/orders/preview", json={}).json()["confirmation_id"]
    assert client.post("/api/orders", json={"confirmation_id": cid}).status_code == 200
    add(client, dish["id"])
    assert client.post("/api/orders", json={"confirmation_id": cid}).status_code == 400


def test_cart_change_and_expiry_invalidate_preview(new_user, monkeypatch):
    client = new_user(budget=5000)
    dish = open_dish(client, "Chicken Biryani")
    add(client, dish["id"])
    cid = client.post("/api/orders/preview", json={}).json()["confirmation_id"]
    add(client, dish["id"])
    assert client.post("/api/orders", json={"confirmation_id": cid}).status_code == 400
    monkeypatch.setattr(config, "CONFIRM_TTL", -1)
    cid = client.post("/api/orders/preview", json={}).json()["confirmation_id"]
    assert client.post("/api/orders", json={"confirmation_id": cid}).status_code == 400


def test_other_users_confirmation_fails(new_user):
    a, b = new_user(budget=5000), new_user(budget=5000)
    dish = open_dish(a, "Chicken Biryani")
    add(a, dish["id"])
    add(b, dish["id"])
    cid = a.post("/api/orders/preview", json={}).json()["confirmation_id"]
    assert b.post("/api/orders", json={"confirmation_id": cid}).status_code == 400


def test_large_order_and_budget(new_user):
    client = new_user(budget=100000)
    add(client, open_dish(client, "Chicken Biryani")["id"], 30)
    assert client.post("/api/orders/preview", json={}).json()["status"] == "needs_acknowledgement"
    ok = client.post("/api/orders/preview", json={"confirm_large_order": True}).json()
    assert ok["confirmation_id"]
    over = client.post("/api/orders/preview", json={"max_total": 300})
    assert over.json()["error"] == "over_budget"


def test_auth_required(server):
    assert httpx.post(f"{server}/mcp", json={}).status_code == 401
    assert httpx.get(f"{server}/api/cart").status_code == 401


def test_overnight_hours(monkeypatch):
    monkeypatch.setattr(config, "IGNORE_OPEN_HOURS", False)
    r = SimpleNamespace(is_open=True, open_hours="18:00-02:00")
    assert g.is_accepting(r, datetime(2026, 1, 1, 1, 0))
    assert not g.is_accepting(r, datetime(2026, 1, 1, 12, 0))


def test_consent_and_text_parsing():
    assert confirm.is_yes("Yes, place it!")
    assert not confirm.is_yes("yes but make it two")
    assert confirm.stated_allergens("no peanuts or dairy") == {"peanut", "dairy"}
    assert confirm.stated_allergens("gluten-free please") == {"gluten"}
    assert confirm.stated_budget("under ₹300 within 30 minutes") == 300
    assert confirm.stated_budget("arrives within 100 minutes") is None

def test_password_rules(server):
    base = {"email": "pwtester@test.local", "diet": "veg", "allergens": [], "city": "Pune",
            "address": "x", "budget": 500}
    for bad in ["Short1!a", "alllowercase1!", "ALLUPPERCASE1!", "NoNumbersHere!", "NoSpecial1234Ab"]:
        r = httpx.post(f"{server}/api/auth/signup", json={**base, "password": bad})
        assert r.status_code == 422, bad
    ok = httpx.post(f"{server}/api/auth/signup", json={**base, "password": "Blue-Mango-42x"})
    assert ok.status_code == 200
