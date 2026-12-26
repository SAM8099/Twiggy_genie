"""Genie: a small tool-calling loop. The tools come from our own MCP server.

The model never gets place_order. Code calls it, only when the user's message is a "yes"
and a preview from an earlier turn is waiting.
"""
import asyncio
import json
import time
from collections import defaultdict
from datetime import datetime
from zoneinfo import ZoneInfo
import httpx
import httpx2
from mcp import Client
from mcp.client.streamable_http import streamable_http_client

from app import config
from database import models as m
from database.config import Session
from services import orders
from agent import confirm
from agent.prompt import SYSTEM

MAX_STEPS = 8
KEEP_TURNS = 6
MODEL_MAY_NOT_SET = {"confirm_large_order", "acknowledge_over_budget", "max_total"}
_locks: dict[int, asyncio.Lock] = defaultdict(asyncio.Lock)  # one turn at a time per user


async def call_llm(messages: list, tools: list) -> dict:
    async with httpx.AsyncClient(timeout=60) as http:
        for attempt in range(3):
            response = await http.post(
                f"{config.LLM_BASE_URL}/chat/completions",
                headers={"Authorization": f"Bearer {config.LLM_API_KEY}"},
                json={"model": config.LLM_MODEL, "messages": messages, "tools": tools, "temperature": 0})
            if response.status_code not in (429, 500, 502, 503) or attempt == 2:
                break
            await asyncio.sleep(2 ** attempt)
    response.raise_for_status()
    body = response.json()
    return {"message": body["choices"][0]["message"], "usage": body.get("usage") or {}}


def tool_specs(tools) -> list:
    specs = []
    for tool in tools:
        if tool.name == "place_order":
            continue
        schema = json.loads(json.dumps(tool.input_schema))
        if tool.name == "preview_order":
            schema["properties"] = {}
        specs.append({"type": "function", "function": {
            "name": tool.name, "description": tool.description, "parameters": schema}})
    return specs


async def call_tool(client, name: str, args: dict) -> tuple[bool, dict]:
    result = await client.call_tool(name, args)
    if result.is_error:
        return False, {"error": " ".join(getattr(c, "text", "") for c in result.content)}
    return True, result.structured_content


def render(preview: dict) -> str:
    """Written by code, so the summary the user approves is always the real one."""
    cart = preview["cart"]
    lines = [f"Your order from {cart['restaurant_name']}:"]
    lines += [f"• {i['quantity']} × {i['name']}: ₹{i['line_total']}" for i in cart["items"]]
    lines.append(f"Total ₹{cart['total']}, about {cart['eta_minutes']} min, to {preview['address']}.")
    if preview["status"] == "ready":
        lines.append('Reply "yes" to place it, or tell me what to change.')
    else:
        lines += [w.split(" Ask ")[0] for w in preview["warnings"]]
        lines.append('Are you sure? Reply "yes" to continue.')
    return "\n".join(lines)


def pending_from(preview: dict, max_total: int | None) -> dict:
    if preview["status"] == "ready":
        return {"confirmation_id": preview["confirmation_id"]}
    args = {"max_total": max_total} if max_total else {}
    for warning in preview["warnings"]:
        flag = "confirm_large_order" if warning.startswith("Large") else "acknowledge_over_budget"
        args[flag] = True
    return {"preview_args": args}


async def run(user_id: int, token: str, message: str, llm=call_llm):
    """Handle one user message, yielding events for the UI."""
    async with _locks[user_id]:
        http = httpx2.AsyncClient(headers={"Authorization": f"Bearer {token}"}, timeout=30)
        async with http, Client(streamable_http_client(config.MCP_URL, http_client=http)) as client:
            async for event in _turn(client, user_id, message, llm):
                yield event


def _format_recent(past: list, now: float | None = None) -> str:
    if not past:
        return "none"
    ist = ZoneInfo("Asia/Kolkata")
    now_dt = datetime.fromtimestamp(now or time.time(), tz=ist)
    lines = []
    for o in past:
        dt = datetime.fromtimestamp(o.created_at, tz=ist)
        days = (now_dt.date() - dt.date()).days
        when = "today" if days == 0 else "yesterday" if days == 1 else f"{days} days ago"
        items = ", ".join(f"{i.quantity}x {i.name}" for i in o.items)
        lines.append(f"[{when}, {dt:%Y-%m-%d %H:%M} IST, {o.status}, ₹{o.total}] {o.restaurant_name}: {items}")
    return "; ".join(lines)


async def _to_english(reply: str, llm, usage: dict) -> str:
    answer = await llm(
        [{"role": "system", "content": "Translate this food-ordering reply into brief natural English. "
                                       "Keep all dish names, restaurant names, numbers, and prices exact."},
         {"role": "user", "content": reply}],
        [],
    )
    for key in usage:
        usage[key] += answer["usage"].get(key, 0)
    return answer["message"].get("content") or reply


async def _turn(client, user_id, message, llm):
    with Session() as db:
        user = db.get(m.User, user_id)
        chat = db.get(m.ChatSession, user_id)
        history = list(chat.history) if chat else []
        state = dict(chat.pending or {}) if chat else {}

        # A stated allergy can only make the profile stricter.
        new = sorted(confirm.stated_allergens(message) - set(user.allergens))
        if new:
            user.allergens = sorted(set(user.allergens) | set(new))
            db.commit()
            yield {"type": "notice", "text": f"Added to your allergens: {', '.join(new)}"}
        recent = _format_recent(orders.history(db, user, limit=20, since=time.time() - 7 * 86400))
        system = SYSTEM.format(diet=user.diet, allergens=user.allergens or "none",
                               city=user.city, budget=user.budget, recent=recent)

    budget = confirm.stated_budget(message) or state.get("max_total")
    pending = state.get("pending")
    next_pending, reply = None, None  # any new message cancels the old preview unless it is a yes
    usage = {"prompt_tokens": 0, "completion_tokens": 0}
    history.append({"role": "user", "content": message})

    if pending and confirm.is_yes(message):
        place = "confirmation_id" in pending
        name = "place_order" if place else "preview_order"
        args = ({"confirmation_id": pending["confirmation_id"]} if place
                else pending["preview_args"])
        yield {"type": "tool_call", "name": name, "args": {} if place else args}
        ok, data = await call_tool(client, name, args)
        yield {"type": "tool_result", "name": name, "ok": ok, "result": data}
        if not ok:
            reply = f"I couldn't do that: {data['error']}"
        elif place:
            budget = None
            reply = f"Order {data['order_id']} placed with {data['restaurant_name']}: ₹{data['total']}."
        else:
            next_pending, reply = pending_from(data, budget), render(data)
    else:
        tools = tool_specs((await client.list_tools()).tools)
        for _ in range(MAX_STEPS):
            answer = await llm([{"role": "system", "content": system}, *history], tools)
            for key in usage:
                usage[key] += answer["usage"].get(key, 0)
            msg = answer["message"]
            history.append(msg)  # unchanged: some providers need their extra fields back
            if not msg.get("tool_calls"):
                reply = msg.get("content") or "Sorry, could you rephrase that?"
                break
            for call in msg["tool_calls"]:
                name = call["function"]["name"]
                try:
                    args = json.loads(call["function"]["arguments"] or "{}")
                    args = {k: v for k, v in args.items() if k not in MODEL_MAY_NOT_SET}
                except (ValueError, AttributeError):
                    args = {}
                if name == "preview_order" and budget:
                    args["max_total"] = budget
                yield {"type": "tool_call", "name": name, "args": args}
                if name == "place_order":
                    ok, data = False, {"error": "Only the user can confirm an order."}
                else:
                    ok, data = await call_tool(client, name, args)
                yield {"type": "tool_result", "name": name, "ok": ok, "result": data}
                history.append({"role": "tool", "tool_call_id": call["id"],
                                "content": json.dumps(data, ensure_ascii=False)})
                if ok and name == "add_to_cart":
                    next_pending, reply = None, None
                if ok and name == "preview_order":
                    next_pending, reply = pending_from(data, budget), render(data)
            if reply:
                break
        reply = reply or "I couldn't finish that. Could you narrow it down?"
        if not next_pending and not confirm.looks_hinglish(message) and confirm.looks_hinglish(reply):
            reply = await _to_english(reply, llm, usage)

    if not (history[-1]["role"] == "assistant" and history[-1].get("content") == reply):
        history.append({"role": "assistant", "content": reply})
    turns = [i for i, h in enumerate(history) if h["role"] == "user"]
    history = history[turns[-KEEP_TURNS:][0]:]  # cut only at a user message

    ok, cart = await call_tool(client, "view_cart", {})
    with Session() as db:
        db.merge(m.ChatSession(user_id=user_id, history=history,
                               pending={"pending": next_pending, "max_total": budget}))
        db.commit()
    yield {"type": "message", "text": reply, "awaiting_confirmation": bool(next_pending)}
    if ok:
        yield {"type": "cart", "cart": cart}
    yield {"type": "done", "usage": usage}
