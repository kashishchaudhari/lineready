import { useCallback, useEffect, useState } from "react";
import { api, type Site } from "./api";
import { Ask, type Turn } from "./Ask";
import { CheckPage } from "./pages/Check";
import { FloorPage } from "./pages/Floor";
import { NumbersPage } from "./pages/Numbers";
import { ScorePage } from "./pages/Score";
import { TryPage } from "./pages/Try";
import { Icon, Oops, Robot, Waiting } from "./ui";

const TABS = [
  { id: "floor", icon: "factory", text: "Floor" },
  { id: "numbers", icon: "chart", text: "Numbers" },
  { id: "try", icon: "sliders", text: "Try it" },
  { id: "check", icon: "clipboard", text: "Check" },
  { id: "score", icon: "trophy", text: "Score" },
] as const;
type Tab = (typeof TABS)[number]["id"];
const readTab = (): Tab => TABS.find((t) => `#${t.id}` === location.hash)?.id ?? "floor";
const remembered = () => { try { return localStorage.getItem("site") ?? ""; } catch { return ""; } };

export function App() {
  const [sites, setSites] = useState<Site[]>();
  const [error, setError] = useState("");
  const [siteId, setSiteId] = useState(remembered);
  const [tab, setTab] = useState<Tab>(readTab);
  const [asking, setAsking] = useState(false);
  const [chats, setChats] = useState<Record<string, Turn[]>>({});

  const load = useCallback(() => { setError(""); api.sites().then(setSites, (e: Error) => setError(e.message)); }, []);
  useEffect(load, [load]);
  useEffect(() => {
    const on = () => { setTab(readTab()); window.scrollTo(0, 0); };
    addEventListener("hashchange", on);
    return () => removeEventListener("hashchange", on);
  }, []);

  if (error) return <Oops text={error} retry={load} />;
  if (!sites) return <Waiting text="Opening the factory…" />;
  const site = sites.find((s) => s.id === siteId) ?? sites[0]!;
  const pick = (id: string) => { setSiteId(id); try { localStorage.setItem("site", id); } catch { /* private window */ } };

  return (
    <div className="app">
      <header>
        <a className="brand" href="#floor" aria-label="LineReady home"><Robot mood="happy" size={40} /><span>LineReady</span></a>
        <nav aria-label="Pages">
          {TABS.map((t) => <a key={t.id} href={`#${t.id}`} aria-current={tab === t.id ? "page" : undefined}><Icon name={t.icon} size={28} /><span>{t.text}</span></a>)}
        </nav>
        {tab !== "check" && tab !== "score" ? (
          <div className="sites" role="group" aria-label="Pick a factory">
            {sites.map((s) => <button key={s.id} aria-pressed={s.id === site.id} onClick={() => pick(s.id)} title={s.name}><Icon name={s.icon} size={22} /><span>{s.name.split(" ")[0]}</span></button>)}
          </div>
        ) : <span className="sites" />}
      </header>
      <main key={`${tab}-${site.id}`}>
        {tab === "floor" && <FloorPage site={site} />}
        {tab === "numbers" && <NumbersPage site={site} />}
        {tab === "try" && <TryPage site={site} />}
        {tab === "check" && <CheckPage />}
        {tab === "score" && <ScorePage sites={sites} />}
      </main>
      <button className="ask-button" onClick={() => setAsking(true)} aria-label="Ask Bo the robot" hidden={asking}><Robot mood="happy" size={46} /><Icon name="question" size={24} /></button>
      {asking && <Ask key={site.id} site={site} turns={chats[site.id] ?? []} setTurns={(change) => setChats((all) => ({ ...all, [site.id]: change(all[site.id] ?? []) }))} close={() => setAsking(false)} />}
      <footer>This is a pretend factory. It is not connected to any real company.</footer>
    </div>
  );
}
