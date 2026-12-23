import { useEffect, useState } from "react";
import { api } from "./api";
import ProfileFields from "./ProfileFields.jsx";

export default function Profile() {
  const [form, setForm] = useState(null);
  const [message, setMessage] = useState("");

  useEffect(() => { api("/api/profile").then(setForm).catch((e) => setMessage(e.message)); }, []);

  async function save(e) {
    e.preventDefault();
    setMessage("");
    try {
      setForm(await api("/api/profile", "PUT", form));
      setMessage("Saved");
    } catch (err) {
      setMessage(err.message);
    }
  }

  if (!form) return <p className="muted">{message || "Loading…"}</p>;
  return (
    <form className="card auth" onSubmit={save}>
      <h2>Your profile</h2>
      <p className="muted">{form.email}</p>
      <ProfileFields value={form} onChange={setForm} />
      <button>Save</button>
      {message && <p className={message === "Saved" ? "ok" : "error"}>{message}</p>}
    </form>
  );
}
