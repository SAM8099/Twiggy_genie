import { useState } from "react";
import { getToken, setToken } from "./api";
import Auth from "./Auth.jsx";
import Chat from "./Chat.jsx";
import Profile from "./Profile.jsx";

export default function App() {
  const [loggedIn, setLoggedIn] = useState(Boolean(getToken()));
  const [page, setPage] = useState("chat");

  if (!loggedIn) return <main><Auth onDone={() => setLoggedIn(true)} /></main>;
  return (
    <main>
      <header>
        <strong>Twiggy Genie</strong>
        <nav>
          <button className={page === "chat" ? "active" : ""} onClick={() => setPage("chat")}>Chat</button>
          <button className={page === "profile" ? "active" : ""} onClick={() => setPage("profile")}>Profile</button>
          <button onClick={() => { setToken(null); setLoggedIn(false); }}>Log out</button>
        </nav>
      </header>
      {page === "chat" ? <Chat /> : <Profile />}
    </main>
  );
}
