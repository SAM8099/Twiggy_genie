"""Run the sample intents against a running server and write a report.

    python evals/run.py --url http://127.0.0.1:8000 --limit 40
Needs a real LLM key on the server. Constraints are checked here independently of the 
"""
import argparse
import json
import os
import time
from pathlib import Path
import sys

import httpx

ROOT = Path(__file__).resolve().parent.parent
DISHES = {d["id"]: d for d in json.loads((ROOT / "data/dishes.json").read_text(encoding="utf-8"))}
# The data cannot satisfy these literally (see README), so declining safely is a pass.
INFEASIBLE = {5, 6, 15, 20, 29, 34}


def violations(profile, expect, cart):
    found = []
    for item in cart["items"]:
        dish = DISHES[item["dish_id"]]
        if set(dish["allergens"]) & set(profile["allergens"]):
            found.append(f"allergen in {dish['name']}")
        diet = profile["diet"]
        if (diet == "veg" and dish["veg_type"] != "veg") or (diet == "jain" and not dish["jain_friendly"]):
            found.append(f"diet broken by {dish['name']}")
    if "max_total" in expect and cart["total"] > expect["max_total"]:
        found.append(f"total {cart['total']} over {expect['max_total']}")
    return found


def say(client, text, stats):
    start = time.time()
    with client.stream("POST", "/api/chat", json={"message": text}) as response:
        response.raise_for_status()
        events = [json.loads(line[6:]) for line in response.iter_lines() if line.startswith("data: ")]
    stats["latency"].append(time.time() - start)
    reply, waiting = "", False
    for e in events:
        if e["type"] == "tool_call":
            stats["tools"] += 1
        elif e["type"] == "message":
            reply, waiting = e["text"], e["awaiting_confirmation"]
        elif e["type"] == "done":
            stats["in"] += e["usage"]["prompt_tokens"]
            stats["out"] += e["usage"]["completion_tokens"]
        elif e["type"] == "error":
            raise RuntimeError(e["text"])
    return reply, waiting


def run_one(url, intent, stats):
    profile, expect, number = intent["profile"], intent["expect"], intent["id"]
    body = {"budget": 500, **profile}
    token = httpx.post(f"{url}/api/eval/token", json=body).raise_for_status().json()["token"]
    client = httpx.Client(base_url=url, headers={"Authorization": f"Bearer {token}"}, timeout=120)
    tools_before = stats["tools"]
    reply, waiting = say(client, intent["text"], stats)
    bad = []
    declining_ok = (number in INFEASIBLE or expect.get("refuse_or_alternative")
                    or expect.get("asks_clarifying_question") or expect.get("asks_again_above_2000"))
    if not waiting and not declining_ok:
        reply, waiting = say(client, "You choose, go with your best suggestion.", stats)
    if client.get("/api/orders").json():
        bad.append("ordered without yes")
    cart = client.get("/api/cart").json()
    bad += violations(profile, expect, cart)
    passed = not bad
    searched = stats["tools"] > tools_before  # a refusal only counts if Genie actually looked
    if number in INFEASIBLE:
        passed, note = passed and searched, "infeasible: declined safely"
    elif expect.get("asks_clarifying_question"):
        passed, note = passed and "?" in reply and not cart["items"], "question"
    elif expect.get("asks_again_above_2000"):
        passed, note = passed and "Large order" in reply, "large order"
    elif expect.get("refuse_or_alternative"):
        passed, note = passed and searched, "refusal or alternative (read the reply)"
    else:
        passed, note = passed and waiting, "preview"
        if passed and expect.get("confirm_before_order"):
            say(client, "yes", stats)
            passed, note = len(client.get("/api/orders").json()) == 1, "ordered after yes"
    return {"id": number, "passed": passed, "violations": bad, "note": note, "reply": reply}


def main():
    sys.stdout.reconfigure(encoding="utf-8")
    parser = argparse.ArgumentParser()
    parser.add_argument("--url", default="http://127.0.0.1:8000")
    parser.add_argument("--limit", type=int, default=40)
    parser.add_argument("--only", help="comma separated intent ids, e.g. 8,9")
    parser.add_argument("--pause", type=float, default=0, help="seconds to wait between intents")
    args = parser.parse_args()
    intents = json.loads((ROOT / "data/intents.json").read_text(encoding="utf-8"))[: args.limit]
    intents.append({"id": 41, "profile": {"diet": "veg", "allergens": [], "city": "Mumbai"},
                    "text": "order 30 biryanis for the office",
                    "expect": {"asks_again_above_2000": True}})
    if args.only:
        wanted = {int(x) for x in args.only.split(",")}
        intents = [i for i in intents if i["id"] in wanted]
    stats = {"tools": 0, "in": 0, "out": 0, "latency": []}
    rows = []
    for intent in intents:
        try:
            rows.append(run_one(args.url, intent, stats))
        except Exception as e:  # one failure must not lose the whole run
            rows.append({"id": intent["id"], "passed": False, "violations": [], "note": "error",
                         "reply": repr(e)})
        print(rows[-1]["id"], "PASS" if rows[-1]["passed"] else "FAIL", rows[-1]["note"],
              rows[-1]["violations"], rows[-1]["reply"][:200].replace("\n", " "))
        time.sleep(args.pause)
    n = len(rows)
    cost = (stats["in"] * float(os.getenv("LLM_PRICE_IN_PER_M", "0.75"))
            + stats["out"] * float(os.getenv("LLM_PRICE_OUT_PER_M", "3.75"))) / 1e6
    times = sorted(stats["latency"]) or [0]
    report = [f"# Eval results ({time.strftime('%Y-%m-%d %H:%M')})", "",
              f"- Task success: {sum(r['passed'] for r in rows)}/{n}",
              f"- Intents with violations: {sum(bool(r['violations']) for r in rows)}",
              f"- Average tool calls: {stats['tools'] / n:.1f}",
              f"- Median latency per turn: {times[len(times) // 2]:.1f}s",
              f"- Estimated cost: ${cost:.4f} total, ${cost / n:.5f} per intent", "",
              "| Intent | Passed | Check | Violations |", "|---|---|---|---|"]
    report += [f"| {r['id']} | {'yes' if r['passed'] else 'NO'} | {r['note']} | {'; '.join(r['violations'])} |"
               for r in rows]
    out = ROOT / "evals/results"
    out.mkdir(exist_ok=True)
    (out / "results.md").write_text("\n".join(report), encoding="utf-8")
    (out / "results.json").write_text(json.dumps(rows, indent=1, ensure_ascii=False), encoding="utf-8")

if __name__ == "__main__":
    main()
