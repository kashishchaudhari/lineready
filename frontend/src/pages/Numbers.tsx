import { useCallback, useEffect, useState } from "react";
import { ApiError, api, type Numbers, type Site } from "../api";
import { Card, Icon, Oops, Waiting } from "../ui";
import { CAUSE, money, shiftIcon, shiftName } from "../words";

const mean = (n: number[]) => n.reduce((a, b) => a + b, 0) / Math.max(1, n.length);
const day = (shift: string) => new Date(`${shift.slice(0, 10)}T00:00:00Z`).toLocaleDateString("en-US", { weekday: "short", timeZone: "UTC" });

export function NumbersPage({ site }: { site: Site }) {
  const [n, setN] = useState<Numbers>();
  const [error, setError] = useState<ApiError>();
  const [at, setAt] = useState(-1);
  const load = useCallback(() => { setError(undefined); api.numbers(site.id).then(setN, (e: ApiError) => setError(e)); }, [site.id]);
  useEffect(load, [load]);
  if (error) return <Oops text={error.message} retry={load} />;
  if (!n) return <Waiting text="Counting…" />;
  if (!n.shifts.length) return <Oops text="No finished shifts yet." retry={load} />;

  const s = n.shifts, top = Math.max(...s.map((x) => x.stop_minutes), 1);
  const worst = s.reduce((a, x, i) => (x.stop_minutes > s[a]!.stop_minutes ? i : a), 0);
  const p = s[at < 0 ? worst : at]!;
  return (
    <div className="numbers">
      <h1>How did the last {s.length} shifts go?</h1>
      <ul className="tiles wide">
        <li><Icon name={site.product_icon} size={40} /><b>{Math.round(mean(s.map((x) => x.units)))} of {s[0]!.goal}</b><span>built each shift</span></li>
        <li><Icon name="clock" size={40} /><b>{mean(s.map((x) => x.running_pct)).toFixed(1)}%</b><span>of the time running</span></li>
        <li><Icon name="coins" size={40} /><b>{money(mean(s.map((x) => x.money_lost)))}</b><span>lost each shift</span></li>
      </ul>

      <Card className="wide">
        <h2><Icon name="stop" />Minutes stopped in each shift</h2>
        <div className="columns" role="group" aria-label="Tap a shift">
          {s.map((x, i) => (
            <button key={x.shift} aria-pressed={p === x} onClick={() => setAt(i)} title={`${day(x.shift)} ${shiftName(x.shift)}: ${Math.round(x.stop_minutes)} min`}
              aria-label={`${day(x.shift)} ${shiftName(x.shift)}: stopped ${Math.round(x.stop_minutes)} minutes`}>
              <small>{Math.round(x.stop_minutes)}</small><i style={{ height: `${Math.max(1.5, (x.stop_minutes / top) * 80)}%` }} />
            </button>
          ))}
        </div>
        <div className="under" aria-hidden="true">{s.map((x) => <span key={x.shift}><Icon name={shiftIcon(x.shift)} size={17} /></span>)}</div>
        <p className="picked" role="status">
          <span><Icon name={shiftIcon(p.shift)} size={20} /><b>{day(p.shift)} {shiftName(p.shift)}</b></span>
          <span><Icon name={site.product_icon} size={20} /><b>{p.units}</b> built</span>
          <span><Icon name="hand" size={20} /><b>{p.stops}</b> {p.stops === 1 ? "stop" : "stops"}</span>
          <span><Icon name="coins" size={20} /><b>{money(p.money_lost)}</b> lost</span>
        </p>
      </Card>

      <Ranks icon="map-pin" title="Where does it stop?" rows={n.stations.slice(0, 4).map((x) => {
        const st = site.stations.find((k) => k.id === x.name);
        return { icon: st?.icon ?? "factory", text: st?.name ?? x.name, minutes: x.minutes };
      })} />
      <Ranks icon="question" title="Why does it stop?" rows={n.causes.slice(0, 4).map((x) => ({ ...(CAUSE[x.name] ?? CAUSE.surprise!), minutes: x.minutes }))} />

      <Card>
        <h2><Icon name="factory" />Which plant runs better?</h2>
        <ul className="ranks">
          {n.plants.map((x) => <li key={x.site}><Icon name={x.icon} size={28} /><span>{x.name}</span>
            <span className="bar-row"><span className="bar-track"><span className={`bar ${x.site === site.id ? "blue" : "gray"}`} style={{ width: `${x.running_pct}%` }} /></span><b>{x.running_pct.toFixed(1)}%</b></span></li>)}
        </ul>
        <p className="quiet">Share of the time the line was running.</p>
      </Card>
      <Card className="get">
        <h2><Icon name="download" />Take the numbers with you</h2>
        <a className="btn" href="/api/numbers.csv" download>Get the file</a>
        <p className="quiet">Opens in Excel, Power BI or Tableau. Both plants, every shift.</p>
      </Card>
    </div>
  );
}

function Ranks({ icon, title, rows }: { icon: string; title: string; rows: { icon: string; text: string; minutes: number }[] }) {
  const top = Math.max(...rows.map((r) => r.minutes), 1);
  return (
    <Card>
      <h2><Icon name={icon} />{title}</h2>
      {rows.length === 0 ? <p className="quiet">It never stopped. Nice!</p> : (
        <ul className="ranks">
          {rows.map((r) => <li key={r.text}><Icon name={r.icon} size={28} /><span>{r.text}</span>
            <span className="bar-row"><span className="bar-track"><span className="bar blue" style={{ width: `${Math.max(1.5, (r.minutes / top) * 100)}%` }} /></span><b>{Math.round(r.minutes)} min</b></span></li>)}
        </ul>
      )}
    </Card>
  );
}
