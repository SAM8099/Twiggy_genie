import { useEffect, useRef, useState } from "react";
import { api, chat } from "./api";
import Sidebar from "./Sidebar.jsx";

const PROMPTS = [
  "Something spicy under ₹300 that arrives in 30 minutes",
  "A light healthy lunch under ₹250",
  "Surprise me with a veg dinner",
  "Dessert under ₹150",
];

const short = (v) => JSON.stringify(v).slice(0, 140);

function CartPanel({ cart, order }) {
  return (
    <aside className="card cart">
      <h3>Your cart</h3>
      {!cart?.items?.length ? <p className="muted">Nothing yet</p> : (
        <>
          <p className="muted">{cart.restaurant_name}</p>
          {cart.items.map((i) => (
            <div className="row" key={i.dish_id}><span>{i.quantity} × {i.name}</span><span>₹{i.line_total}</span></div>
          ))}
          <div className="row total"><span>Total</span><span>₹{cart.total}</span></div>
          <p className="muted">About {cart.eta_minutes} min</p>
        </>
      )}
      {order && (
        <div className="order">
          <h3>Latest order</h3>
          <p>{order.restaurant_name} · ₹{order.total}</p>
          <p className={`status ${order.status}`}>{order.status.replaceAll("_", " ")}</p>
        </div>
      )}
    </aside>
  );
}

export default function Chat() {
  const [log, setLog] = useState([]);       
  const [cart, setCart] = useState(null);
  const [orders, setOrders] = useState([]);
  const order = orders[0] || null;
  const [waiting, setWaiting] = useState(false); 
  const [busy, setBusy] = useState(false);
  const [input, setInput] = useState("");
  const end = useRef(null);

  useEffect(() => { api("/api/cart").then(setCart).catch(() => {}); }, []);
  useEffect(() => { end.current?.scrollIntoView({ behavior: "smooth" }); }, [log]);

  useEffect(() => {
    const load = () => api("/api/orders").then(setOrders).catch(() => {});
    load();
    const timer = setInterval(load, 5000);
    return () => clearInterval(timer);
  }, []);

  const add = (entry) => setLog((l) => [...l, entry]);

  async function send(text) {
    if (!text.trim() || busy) return;
    setBusy(true);
    setWaiting(false);
    setInput("");
    add({ kind: "user", text });
    try {
      await chat(text, (e) => {
        if (e.type === "tool_call") add({ kind: "tool", text: `→ ${e.name} ${short(e.args)}` });
        if (e.type === "tool_result") add({ kind: "tool", text: `${e.ok ? "✓" : "✗"} ${e.name}: ${short(e.result)}` });
        if (e.type === "notice") add({ kind: "notice", text: e.text });
        if (e.type === "message") { add({ kind: "bot", text: e.text }); setWaiting(e.awaiting_confirmation); }
        if (e.type === "cart") setCart(e.cart);
        if (e.type === "error") add({ kind: "error", text: e.text });
      });
      api("/api/orders").then(setOrders).catch(() => {});
    } catch (err) {
      add({ kind: "error", text: err.message });
    } finally {
      setBusy(false);
    }
  }

  async function reset() {
    await api("/api/chat", "DELETE");
    setLog([]);
    setWaiting(false);
  }

  return (
    <div className="chat">
      <Sidebar orders={orders} onPick={send} busy={busy}/>
      <section className="card messages">
        {!log.length && (
          <div className="hero">
            <h2>What are you craving?</h2>
            <p className="muted">
              I’ll find dishes that fit your diet and allergies, show your cart, and only order after you say yes.
            </p>
            <div className="prompts">
              {PROMPTS.map((p) => (
                <button key={p} className="secondary" onClick={() => send(p)} disabled={busy}>{p}</button>
              ))}
            </div>
          </div>
        )}
        {log.map((m, i) => <div key={i} className={`msg ${m.kind}`}>{m.text}</div>)}
        <div ref={end} />
      </section>
      {waiting && (
        <div className="confirm">
          <button onClick={() => send("yes")} disabled={busy}>Yes, continue</button>
          <button className="secondary" onClick={() => send("no, let me change something")} disabled={busy}>Change it</button>
        </div>
      )}
      <form className="composer" onSubmit={(e) => { e.preventDefault(); send(input); }}>
        <input value={input} onChange={(e) => setInput(e.target.value)} placeholder="What would you like to eat?" />
        <button disabled={busy}>Send</button>
        <button type="button" className="secondary" onClick={reset}>New chat</button>
      </form>
      <CartPanel cart={cart} order={order} />
    </div>
  );
}
