"""End to end over real MCP, with a scripted stand-in for the language model."""
import asyncio
import json

from authentication import controller
from agent import loop
from database.config import Session


def scripted(dish_id):
    steps = [("add_to_cart", {"dish_id": dish_id}), ("place_order", {"confirmation_id": "x"}),
             ("preview_order", {"acknowledge_over_budget": True})]

    async def llm(messages, tools):
        assert "place_order" not in [t["function"]["name"] for t in tools]
        name, args = steps.pop(0)
        call = {"id": name, "type": "function",
                "function": {"name": name, "arguments": json.dumps(args)}}
        return {"message": {"role": "assistant", "content": None, "tool_calls": [call]}, "usage": {}}
    return llm


def turn(client, message, llm=None):
    token = client.headers["Authorization"].split()[1]
    with Session() as db:
        user_id = controller.user_for_header(db, f"Bearer {token}").id

    async def collect():
        return [e async for e in loop.run(user_id, token, message, llm=llm)]
    return asyncio.run(collect())


def test_order_only_after_yes(new_user):
    client = new_user(budget=5000)
    dish = client.get("/api/restaurants", params={"query": "Chicken Biryani"}).json()
    events = turn(client, "chicken biryani",
                  scripted(dish["restaurants"][0]["matching_dishes"][0]["id"]))
    assert any(e["type"] == "message" and e["awaiting_confirmation"] for e in events)
    assert client.get("/api/orders").json() == []
    turn(client, "yes")
    assert len(client.get("/api/orders").json()) == 1
