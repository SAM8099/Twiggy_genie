const BASE = import.meta.env.VITE_API_URL || "http://127.0.0.1:8000";

export const getToken = () => localStorage.getItem("token");
export const setToken = (t) => (t ? localStorage.setItem("token", t) : localStorage.removeItem("token"));

function headers() {
  const h = { "Content-Type": "application/json" };
  if (getToken()) h.Authorization = `Bearer ${getToken()}`;
  return h;
}

// Every call returns the JSON body, or throws an Error with the backend's message.
export async function api(path, method = "GET", body) {
  const res = await fetch(BASE + path, {
    method,
    headers: headers(),
    body: body ? JSON.stringify(body) : undefined,
  });
  const data = await res.json().catch(() => ({}));
  if (res.status === 401 && getToken()) {
    setToken(null);
    window.location.reload();
  }
  if (!res.ok) {
    const msg = data.message || data.detail?.[0]?.msg || "Request failed";
    throw new Error(msg.replace(/^Value error, /, ""));
  }
  return data;
}

// Chat replies are server-sent events over POST, so we read the stream ourselves.
export async function chat(message, onEvent) {
  const res = await fetch(BASE + "/api/chat", {
    method: "POST",
    headers: headers(),
    body: JSON.stringify({ message }),
  });
  if (!res.ok) throw new Error("Chat request failed");
  const reader = res.body.getReader();
  const decoder = new TextDecoder();
  let buffer = "";
  for (;;) {
    const { done, value } = await reader.read();
    if (done) break;
    buffer += decoder.decode(value, { stream: true });
    const parts = buffer.split("\n\n");
    buffer = parts.pop();
    for (const part of parts) {
      if (part.startsWith("data: ")) onEvent(JSON.parse(part.slice(6)));
    }
  }
}
