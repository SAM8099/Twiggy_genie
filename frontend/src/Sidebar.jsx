import { useEffect, useState } from "react";
import { api } from "./api";

export default function Sidebar({ orders, onPick, busy }) {
  const [profile, setProfile] = useState(null);
  useEffect(() => { api("/api/profile").then(setProfile).catch(() => {}); }, []);

  return (
    <aside className="card side">
      <h3>Your taste</h3>
      {profile && (
        <>
          <p className="tags">
            <span className="tag">{profile.diet}</span>
            <span className="tag">{profile.city}</span>
            <span className="tag">₹{profile.budget}</span>
          </p>
          <p className="muted">
            {profile.allergens.length ? `Avoids: ${profile.allergens.join(", ")}` : "No allergens set"}
          </p>
        </>
      )}
      <h3 className="gap">Recent orders</h3>
      {!orders.length ? <p className="muted">No orders yet</p> : orders.slice(0, 5).map((o) => {
        const items = o.items.map((i) => `${i.quantity} × ${i.name}`).join(", ");
        return (
          <div className="past" key={o.order_id}>
            <div className="row"><strong>{o.restaurant_name}</strong><span>₹{o.total}</span></div>
            <p className="muted">{items}</p>
            <div className="row">
              <span className={`status ${o.status}`}>{o.status.replaceAll("_", " ")}</span>
              <button className="secondary small" disabled={busy}
                onClick={() => onPick(`Order again: ${items} from ${o.restaurant_name}`)}>Order again</button>
            </div>
          </div>
        );
      })}
    </aside>
  );
}