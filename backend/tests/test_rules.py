import time
from datetime import datetime
from types import SimpleNamespace

import httpx
import pytest

import config as startup_config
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


def test_hinglish_parsing():
    assert confirm.is_yes("haan kar do")
    assert confirm.is_yes("theek hai, kar do")
    assert not confirm.is_yes("haan par do kar do")
    assert confirm.stated_allergens("bina kaju aur doodh") == {"tree_nut", "dairy"}
    assert confirm.stated_allergens("moongfali se allergy hai") == {"peanut"}
    assert confirm.stated_budget("300 ke andar aur 30 min ke andar") == 300
    assert confirm.stated_budget("30 min ke andar") is None
    assert confirm.looks_hinglish("Chinese options hidden hain kyunki unmein soy hai.")
    assert confirm.looks_hinglish("यहाँ कुछ विकल्प हैं")
    assert not confirm.looks_hinglish("No Chinese dishes are safe because they contain soy.")

def test_password_rules(server):
    base = {"email": "pwtester@test.local", "diet": "veg", "allergens": [], "city": "Pune",
            "address": "x", "budget": 500}
    for bad in ["Short1!a", "alllowercase1!", "ALLUPPERCASE1!", "NoNumbersHere!", "NoSpecial1234Ab"]:
        r = httpx.post(f"{server}/api/auth/signup", json={**base, "password": bad})
        assert r.status_code == 422, bad
    ok = httpx.post(f"{server}/api/auth/signup", json={**base, "password": "Blue-Mango-42x"})
    assert ok.status_code == 200


def test_login_and_duplicate_signup(server):
    body = {"email": "dup@test.local", "password": "Blue-Mango-42x", "diet": "veg",
            "allergens": [], "city": "Pune", "address": "x", "budget": 500}
    assert httpx.post(f"{server}/api/auth/signup", json=body).status_code == 200
    assert httpx.post(f"{server}/api/auth/signup", json=body).status_code == 409
    assert httpx.post(f"{server}/api/auth/login",
                      json={"email": "dup@test.local", "password": "Wrong-Password-1!"}).status_code == 401
    token = httpx.post(f"{server}/api/auth/login",
                       json={"email": "dup@test.local", "password": "Blue-Mango-42x"}).json()["token"]
    assert httpx.get(f"{server}/api/profile", headers={"Authorization": f"Bearer {token}"}).status_code == 200


def test_cart_different_restaurant_and_set_mode(new_user):
    client = new_user(city="Mumbai")
    restaurants = client.get("/api/restaurants").json()["restaurants"]
    d1 = restaurants[0]["matching_dishes"][0]["id"]
    d2 = restaurants[1]["matching_dishes"][0]["id"]
    assert add(client, d1).status_code == 200
    conflict = add(client, d2)
    assert conflict.status_code == 400 and conflict.json()["error"] == "different_restaurant"
    replaced = client.post("/api/cart/items", json={"dish_id": d2, "quantity": 2, "replace_cart": True})
    assert replaced.status_code == 200 and replaced.json()["items"][0]["quantity"] == 2
    cleared = client.post("/api/cart/items", json={"dish_id": d2, "quantity": 0, "mode": "set"})
    assert cleared.status_code == 200 and cleared.json()["items"] == []


def test_order_cancel_and_stage_guard(new_user, monkeypatch):
    client = new_user(budget=5000)
    dish = open_dish(client, "Chicken Biryani")
    add(client, dish["id"])
    cid = client.post("/api/orders/preview", json={}).json()["confirmation_id"]
    order_id = client.post("/api/orders", json={"confirmation_id": cid}).json()["order_id"]
    cancelled = client.post(f"/api/orders/{order_id}/cancel")
    assert cancelled.status_code == 200 and cancelled.json()["status"] == "CANCELLED"

    add(client, dish["id"])
    cid2 = client.post("/api/orders/preview", json={}).json()["confirmation_id"]
    order_id2 = client.post("/api/orders", json={"confirmation_id": cid2}).json()["order_id"]
    monkeypatch.setattr(config, "SIM_STEP", 0.001)
    time.sleep(0.01)
    too_late = client.post(f"/api/orders/{order_id2}/cancel")
    assert too_late.status_code == 400 and too_late.json()["error"] == "cannot_cancel"


def test_startup_missing_env_raises(monkeypatch):
    monkeypatch.setattr(config, "LLM_API_KEY", "")
    assert "LLM_API_KEY" in startup_config.check_environment_keys()
    with pytest.raises(RuntimeError, match="LLM_API_KEY"):
        startup_config.startup()


def test_order_history_since_filter(new_user):
    from agent.loop import _format_recent
    from database.config import Session
    from database import models as m
    from services import orders

    client = new_user(budget=5000)
    dish = open_dish(client, "Chicken Biryani")
    add(client, dish["id"])
    cid = client.post("/api/orders/preview", json={}).json()["confirmation_id"]
    placed = client.post("/api/orders", json={"confirmation_id": cid}).json()
    oid = placed["order_id"]
    assert isinstance(placed["created_at"], float)

    with Session() as db:
        order = db.get(m.Order, oid)
        user = db.get(m.User, order.user_id)
        now = time.time()
        recent = orders.history(db, user, since=now - 7 * 86400)
        assert len(recent) == 1
        assert "[today," in _format_recent(recent, now=now)

        order.created_at = now - 2 * 86400
        db.commit()
        two_days = orders.history(db, user, since=now - 7 * 86400)
        assert "[2 days ago," in _format_recent(two_days, now=now)

        order.created_at = now - 8 * 86400
        db.commit()
        assert orders.history(db, user, since=now - 7 * 86400) == []
        assert _format_recent([]) == "none"


def test_email_consent_signup_and_expiry(server, monkeypatch):
    from services import mailer

    sent = []
    monkeypatch.setattr(config, "BREVO_API_KEY", "fake-key")
    monkeypatch.setattr(config, "MAIL_FROM_EMAIL", "sender@example.com")
    monkeypatch.setattr(mailer, "send_email", lambda to, subj, html: sent.append((to, subj, html)))

    body = {"email": "verify@example.com", "password": "Blue-Mango-42x", "diet": "veg",
            "allergens": [], "city": "Pune", "address": "x", "budget": 500}
    res = httpx.post(f"{server}/api/auth/signup", json=body)
    assert res.status_code == 200 and res.json()["pending"] is True
    assert len(sent) == 1 and "?verify=" in sent[0][2]

    # User is not created until they consent
    assert httpx.post(f"{server}/api/auth/login",
                      json={"email": "verify@example.com", "password": "Blue-Mango-42x"}).status_code == 401

    token = sent[0][2].split("?verify=")[1].split('"')[0]

    # Expired token fails and deletes pending signup
    monkeypatch.setattr(config, "SIGNUP_TTL_SECONDS", -1)
    httpx.post(f"{server}/api/auth/signup", json=body)
    expired_token = sent[-1][2].split("?verify=")[1].split('"')[0]
    assert httpx.post(f"{server}/api/auth/verify", json={"token": expired_token}).status_code == 400

    # Fresh token succeeds and logs the user in
    monkeypatch.setattr(config, "SIGNUP_TTL_SECONDS", 3600)
    httpx.post(f"{server}/api/auth/signup", json=body)
    fresh_token = sent[-1][2].split("?verify=")[1].split('"')[0]
    verified = httpx.post(f"{server}/api/auth/verify", json={"token": fresh_token})
    assert verified.status_code == 200 and verified.json()["token"]
    assert httpx.get(f"{server}/api/profile",
                     headers={"Authorization": f"Bearer {verified.json()['token']}"}).status_code == 200


def test_order_placed_and_delivered_emails(new_user, monkeypatch):
    from database.config import Session
    from database import models as m
    from services import mailer

    sent = []
    monkeypatch.setattr(config, "BREVO_API_KEY", "fake-key")
    monkeypatch.setattr(config, "MAIL_FROM_EMAIL", "sender@example.com")
    monkeypatch.setattr(config, "SIM_STEP", 0.001)
    monkeypatch.setattr(mailer, "send_email", lambda to, subj, html: sent.append((to, subj, html)))

    client = new_user(budget=5000)
    dish = open_dish(client, "Chicken Biryani")
    add(client, dish["id"])
    cid = client.post("/api/orders/preview", json={}).json()["confirmation_id"]
    oid = client.post("/api/orders", json={"confirmation_id": cid}).json()["order_id"]

    # @test.local users do not receive emails; real user emails do
    with Session() as db:
        order = db.get(m.Order, oid)
        user = db.get(m.User, order.user_id)
        user.email = "realuser@example.com"
        db.commit()

    mailer._deliver_and_notify(oid, "realuser@example.com", "Test Resto", 300, "Pune")
    assert len(sent) == 2
    assert "placed" in sent[0][1].lower()
    assert "delivered" in sent[1][1].lower()
