import { useState } from "react";
import { api, setToken } from "./api";
import { RULES, passwordOk } from "./passwordRules.js";
import ProfileFields from "./ProfileFields.jsx";

const blank = { email: "", password: "", diet: "veg", allergens: [], city: "Bengaluru", address: "", budget: 500 };

export default function Auth({ onDone }) {
  const [signup, setSignup] = useState(false);
  const [form, setForm] = useState(blank);
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);

  async function submit(e) {
    e.preventDefault();
    setBusy(true);
    setError("");
    try {
      const body = signup ? form : { email: form.email, password: form.password };
      const { token } = await api(signup ? "/api/auth/signup" : "/api/auth/login", "POST", body);
      setToken(token);
      onDone();
    } catch (err) {
      setError(err.message);
    } finally {
      setBusy(false);
    }
  }

  return (
    <form className="card auth" onSubmit={submit}>
      <h1>Twiggy Genie</h1>
      <p className="muted">{signup ? "Create your account" : "Log in to order"}</p>
      <label>Email
        <input type="email" required value={form.email} onChange={(e) => setForm({ ...form, email: e.target.value })} />
      </label>
      <label>Password
        <input type="password" required autoComplete={signup ? "new-password" : "current-password"} value={form.password}
          onChange={(e) => setForm({ ...form, password: e.target.value })} />
      </label>
      {signup && (
        <ul className="rules">
          {RULES.map(([text, test]) => (
            <li key={text} className={test(form.password) ? "ok" : "muted"}>
              {test(form.password) ? "✓" : "○"} {text}
            </li>
          ))}
        </ul>
      )}
      {signup && <ProfileFields value={form} onChange={setForm} />}
      {error && <p className="error">{error}</p>}
      <button disabled={busy || (signup && !passwordOk(form.password))}>  
        {signup ? "Sign up" : "Log in"}</button>
      <button type="button" className="link" onClick={() => setSignup(!signup)}>
        {signup ? "I already have an account" : "Create an account"}
      </button>
    </form>
  );
}
