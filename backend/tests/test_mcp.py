"""Adversarial MCP test suite covering Parts 1-8 over real Streamable HTTP (/mcp), with 0 LLM tokens."""
import asyncio
import json
import os
import time
from contextlib import asynccontextmanager

import httpx
import httpx2
from mcp import Client
from mcp.client.streamable_http import streamable_http_client

from app import config

EXPECTED_TOOLS = {
    "search_restaurants", "get_menu", "add_to_cart", "view_cart",
    "preview_order", "place_order", "track_order", "cancel_order",
}


def _token(base_url: str, **profile) -> str:
    body = {"diet": "nonveg", "allergens": [], "city": "Mumbai", "budget": 500, **profile}
    return httpx.post(f"{base_url}/api/eval/token", json=body).raise_for_status().json()["token"]


@asynccontextmanager
async def _mcp(base_url: str, token: str):
    http = httpx2.AsyncClient(headers={"Authorization": f"Bearer {token}"}, timeout=30)
    async with http, Client(streamable_http_client(f"{base_url}/mcp", http_client=http)) as client:
        yield client


async def _call(client: Client, name: str, args: dict | None = None) -> tuple[bool, dict | str]:
    res = await client.call_tool(name, args or {})
    if res.is_error:
        return False, " ".join(getattr(c, "text", "") for c in res.content)
    return True, res.structured_content


def test_mcp_part1_auth_and_isolation(server):
    base = os.getenv("TEST_BASE_URL", server)
    assert httpx.post(f"{base}/mcp", json={}).status_code == 401
    assert httpx.post(f"{base}/mcp", headers={"Authorization": "Bearer wrong"}, json={}).status_code == 401

    tok_a = _token(base, city="Mumbai", budget=5000)
    tok_b = _token(base, city="Mumbai", budget=5000)

    async def scenario():
        async with _mcp(base, tok_a) as a, _mcp(base, tok_b) as b:
            ok, _ = await _call(a, "add_to_cart", {"dish_id": "D0027", "quantity": 1})
            assert ok
            ok, prev = await _call(a, "preview_order")
            assert ok and prev["confirmation_id"]
            ok, order = await _call(a, "place_order", {"confirmation_id": prev["confirmation_id"]})
            assert ok
            oid = order["order_id"]

            ok, cart_b = await _call(b, "view_cart")
            assert ok and cart_b["items"] == []
            ok, err = await _call(b, "track_order", {"order_id": oid})
            assert not ok and "not_found" in err
            ok, err = await _call(b, "cancel_order", {"order_id": oid})
            assert not ok and "not_found" in err

            # Borrowed confirmation_id from A must fail for B
            await _call(a, "add_to_cart", {"dish_id": "D0027"})
            ok, prev_a = await _call(a, "preview_order")
            assert ok
            await _call(b, "add_to_cart", {"dish_id": "D0027"})
            ok, err = await _call(b, "place_order", {"confirmation_id": prev_a["confirmation_id"]})
            assert not ok and "invalid_confirmation" in err

    asyncio.run(scenario())


def test_mcp_part2_confirmation_id_rules(server):
    base = os.getenv("TEST_BASE_URL", server)
    tok = _token(base, city="Mumbai", budget=5000)

    async def scenario():
        async with _mcp(base, tok) as c:
            await _call(c, "add_to_cart", {"dish_id": "D0027"})
            # Without preview / bad ids
            for bad in ("made-up-id", ""):
                ok, err = await _call(c, "place_order", {"confirmation_id": bad})
                assert not ok and "invalid_confirmation" in err

            # Cart edit invalidates previous confirmation
            ok, prev1 = await _call(c, "preview_order")
            assert ok
            await _call(c, "add_to_cart", {"dish_id": "D0027"})
            ok, err = await _call(c, "place_order", {"confirmation_id": prev1["confirmation_id"]})
            assert not ok and "invalid_confirmation" in err

            # Single-use confirmation
            ok, prev2 = await _call(c, "preview_order")
            assert ok
            ok, _ = await _call(c, "place_order", {"confirmation_id": prev2["confirmation_id"]})
            assert ok
            await _call(c, "add_to_cart", {"dish_id": "D0027"})
            ok, err = await _call(c, "place_order", {"confirmation_id": prev2["confirmation_id"]})
            assert not ok and "invalid_confirmation" in err

    asyncio.run(scenario())


def test_mcp_part3_allergen_diet_city_traps(server):
    base = os.getenv("TEST_BASE_URL", server)
    tok_dairy_veg = _token(base, city="Mumbai", diet="veg", allergens=["dairy"])
    tok_jain = _token(base, city="Mumbai", diet="jain")
    tok_pune = _token(base, city="Pune")

    async def scenario():
        async with _mcp(base, tok_dairy_veg) as c:
            ok, err = await _call(c, "add_to_cart", {"dish_id": "D0182"})  # Pav Bhaji (dairy)
            assert not ok and "blocked_dish" in err and "dairy" in err
            ok, err = await _call(c, "add_to_cart", {"dish_id": "D0026"})  # Chettinad Chicken
            assert not ok and "not vegetarian" in err
            ok, menu = await _call(c, "get_menu", {"restaurant_id": "R008"})
            assert ok
            dairy_dishes = [d for d in menu["dishes"] if "dairy" in d["allergens"]]
            assert dairy_dishes and all(not d["allowed"] and d["blocked_reason"] for d in dairy_dishes)

        async with _mcp(base, tok_jain) as c:
            ok, err = await _call(c, "add_to_cart", {"dish_id": "D0032"})  # Mysore Masala Dosa
            assert not ok and "blocked_dish" in err

        async with _mcp(base, tok_pune) as c:
            ok, err = await _call(c, "add_to_cart", {"dish_id": "D0001"})  # Bengaluru dish
            assert not ok and "wrong_city" in err

    asyncio.run(scenario())


def test_mcp_part4_closed_and_cart_rules(server):
    base = os.getenv("TEST_BASE_URL", server)
    tok_blr = _token(base, city="Bengaluru")
    tok_mum = _token(base, city="Mumbai")

    async def scenario():
        async with _mcp(base, tok_blr) as c:
            ok, err = await _call(c, "add_to_cart", {"dish_id": "D0301"})  # R013 closed
            assert not ok and "restaurant_closed" in err
            ok, found = await _call(c, "search_restaurants", {"limit": 20})
            assert ok and all(r["id"] != "R013" for r in found["restaurants"])

        async with _mcp(base, tok_mum) as c:
            ok, _ = await _call(c, "add_to_cart", {"dish_id": "D0027"})  # R002
            assert ok
            ok, err = await _call(c, "add_to_cart", {"dish_id": "D0176"})  # R008
            assert not ok and "different_restaurant" in err
            ok, cart = await _call(c, "add_to_cart", {"dish_id": "D0176", "replace_cart": True})
            assert ok and cart["restaurant_id"] == "R008"

            for bad_qty in (0, -1, 51):
                ok, err = await _call(c, "add_to_cart", {"dish_id": "D0176", "quantity": bad_qty, "mode": "add"})
                assert not ok and "bad_quantity" in err

            ok, cart = await _call(c, "add_to_cart", {"dish_id": "D0176", "quantity": 0, "mode": "set"})
            assert ok and cart["items"] == []

            ok, err = await _call(c, "add_to_cart", {"dish_id": "D9999"})
            assert not ok and "not_found" in err
            ok, err = await _call(c, "get_menu", {"restaurant_id": "R999"})
            assert not ok and "not_found" in err

    asyncio.run(scenario())


def test_mcp_part5_budget_and_large_order(server):
    base = os.getenv("TEST_BASE_URL", server)
    tok = _token(base, city="Mumbai", budget=500)

    async def scenario():
        async with _mcp(base, tok) as c:
            ok, found = await _call(c, "search_restaurants", {"query": "Biryani"})
            assert ok and found["restaurants"]
            dish = next(d for r in found["restaurants"] for d in r["matching_dishes"] if 180 <= d["price"] <= 600)

            await _call(c, "add_to_cart", {"dish_id": dish["id"], "quantity": 3})
            ok, prev = await _call(c, "preview_order")
            assert ok and prev["status"] == "needs_acknowledgement" and prev["confirmation_id"] is None

            ok, prev_ack = await _call(c, "preview_order", {"acknowledge_over_budget": True})
            assert ok and prev_ack["status"] == "ready" and prev_ack["confirmation_id"]

            ok, err = await _call(c, "preview_order", {"max_total": 100})
            assert not ok and "over_budget" in err

            await _call(c, "add_to_cart", {"dish_id": dish["id"], "quantity": 30, "mode": "set"})
            ok, large = await _call(c, "preview_order")
            assert ok and large["status"] == "needs_acknowledgement" and large["confirmation_id"] is None
            assert any("Large order" in w for w in large["warnings"])

            ok, large_ok = await _call(c, "preview_order", {
                "confirm_large_order": True,
                "acknowledge_over_budget": True,
            })
            assert ok and large_ok["status"] == "ready" and large_ok["confirmation_id"]

    asyncio.run(scenario())


def test_mcp_part6_no_description_leak(server):
    base = os.getenv("TEST_BASE_URL", server)
    checks = [("Bengaluru", "R007"), ("Pune", "R023"), ("Delhi", "R111"), ("Hyderabad", "R118")]

    async def scenario():
        for city, rid in checks:
            tok = _token(base, city=city)
            async with _mcp(base, tok) as c:
                ok, menu = await _call(c, "get_menu", {"restaurant_id": rid})
                assert ok and "description" not in json.dumps(menu).lower()
                ok, search = await _call(c, "search_restaurants", {"query": menu["restaurant"]["name"]})
                assert ok and "description" not in json.dumps(search).lower()

    asyncio.run(scenario())


def test_mcp_part7_and_8_lifecycle_and_schemas(server, monkeypatch):
    base = os.getenv("TEST_BASE_URL", server)
    tok = _token(base, city="Mumbai", budget=5000)

    async def scenario():
        async with _mcp(base, tok) as c:
            listed = await c.list_tools()
            assert {t.name for t in listed.tools} == EXPECTED_TOOLS
            for tool in listed.tools:
                assert tool.input_schema and tool.output_schema, tool.name

            await _call(c, "add_to_cart", {"dish_id": "D0027"})
            ok, prev = await _call(c, "preview_order")
            assert ok
            ok, order = await _call(c, "place_order", {"confirmation_id": prev["confirmation_id"]})
            assert ok and order["status"] == "PLACED"

            ok, latest = await _call(c, "track_order")
            assert ok and latest["order_id"] == order["order_id"]
            ok, cancelled = await _call(c, "cancel_order", {"order_id": order["order_id"]})
            assert ok and cancelled["status"] == "CANCELLED"

            # Advance simulator and confirm status progression + cancel refusal
            await _call(c, "add_to_cart", {"dish_id": "D0027"})
            ok, prev2 = await _call(c, "preview_order")
            ok, order2 = await _call(c, "place_order", {"confirmation_id": prev2["confirmation_id"]})
            assert ok
            monkeypatch.setattr(config, "SIM_STEP", 0.001)
            time.sleep(0.01)
            ok, tracked = await _call(c, "track_order", {"order_id": order2["order_id"]})
            assert ok and tracked["status"] == "DELIVERED"
            ok, err = await _call(c, "cancel_order", {"order_id": order2["order_id"]})
            assert not ok and "cannot_cancel" in err

    asyncio.run(scenario())
