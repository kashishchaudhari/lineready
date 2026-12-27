import { lazy, Suspense, useCallback, useEffect, useMemo, useState } from "react";
import { ApiError, api, type Floor, type Frame, type Risk, type Site } from "../api";
import { HowTo } from "../HowTo";
import { Sheet } from "../Sheet";
import { Dots, Icon, Oops, Robot, Waiting } from "../ui";
import { ACTION, CAUSE, clock, floorMood, LEVEL, minutes, outOfTen, shiftIcon, shiftName } from "../words";

const Scene3D = lazy(() => import("../Scene3D"));
const LIVE_EVERY = 20_000, STEP_MS = 420;

export function FloorPage({ site }: { site: Site }) {
  const [live, setLive] = useState<Floor>();
  const [error, setError] = useState<ApiError>();
  const [picked, setPicked] = useState("");
  const [solid, setSolid] = useState(false);
  const [past, setPast] = useState<{ shift: string; frames: Frame[]; at: number; playing: boolean }>();
  const [loadingPast, setLoadingPast] = useState(false);

  const refresh = useCallback(() => api.floor(site.id).then((f) => { setLive(f); setError(undefined); }, (e: ApiError) => setError(e)), [site.id]);
  useEffect(() => {
    void refresh();
    const t = setInterval(() => { if (!document.hidden) void refresh(); }, error ? 3000 : LIVE_EVERY);
    return () => clearInterval(t);
  }, [refresh, !!error]);

  useEffect(() => {
    if (!past?.playing) return;
    const t = setInterval(() => setPast((p) => p && (p.at >= p.frames.length - 1 ? { ...p, playing: false } : { ...p, at: p.at + 1 })), STEP_MS);
    return () => clearInterval(t);
  }, [past?.playing]);

  const watch = async (shift: string) => {
    setLoadingPast(true);
    try {
      const r = await api.replay(site.id, shift);
      if (r.frames.length) setPast({ shift, frames: r.frames, at: 0, playing: true });
    } catch (e) { setError(e as ApiError); } finally { setLoadingPast(false); }
  };
  const older = async () => {
    const { past: list } = await api.shifts(site.id);
    const i = list.indexOf(past?.shift ?? live!.shift);
    if (list[i + 1]) await watch(list[i + 1]!);
  };

  if (!live) return error && error.status !== 503 ? <Oops text={error.message} retry={() => void refresh()} /> : <Waiting text="Waking up the factory…" />;
  const f: Frame = past ? past.frames[past.at]! : live;
  const shift = past?.shift ?? live.shift;
  const mood = floorMood(f.risks.map((r) => r.level), !!f.stopped_by);
  const urgent = f.risks.filter((r) => r.level === "out" || r.level === "red").slice(0, 3);
  const chosen = f.risks.find((r) => r.part === picked);
  const old = !past && (!!error || live.age_min > 15); // never pass old news off as live

  return (
    <>
      <div className={`banner ${old ? "asleep" : mood.mood}`} role="status">
        <Robot mood={old ? "asleep" : mood.mood} size={78} />
        <h1>{old ? "Waiting for news…" : mood.text}</h1>
        <ul className="facts">
          <li title="Built this shift"><Icon name={site.product_icon} size={28} /><b>{f.units}</b><span>built</span></li>
          <li title="Minutes the line stood still"><Icon name="stop" size={28} /><b>{Math.round(f.stop_minutes)}</b><span>min stopped</span></li>
          <li title={`${shiftName(shift)} shift`}><Icon name={shiftIcon(shift)} size={28} /><b>{clock(shift, f.minute)}</b><span>{shiftName(shift).toLowerCase()}</span></li>
        </ul>
      </div>

      {urgent.length > 0 && (
        <ol className="todo" aria-label="Do these first">
          {urgent.map((r, i) => <li key={r.part}><Todo n={i + 1} r={r} site={site} open={() => setPicked(r.part)} /></li>)}
        </ol>
      )}

      <section className={`scene ${old ? "old" : ""}`} aria-label="The factory floor">
        <div className="scene-top">
          <ul className="legend" aria-label="What the colors mean">
            {(["green", "yellow", "red", "out"] as const).map((l) => <li key={l} className={l}><i><Icon name={LEVEL[l]!.icon} size={15} /></i>{LEVEL[l]!.text}</li>)}
          </ul>
          <button className="btn soft small" aria-pressed={solid} onClick={() => setSolid(!solid)}><Icon name={solid ? "map" : "cube"} size={20} />{solid ? "Flat" : "3D"}</button>
        </div>
        {solid ? (
          <Suspense fallback={<Waiting text="Building it…" />}><Scene3D site={site} frame={f} pick={setPicked} /></Suspense>
        ) : <FlatFloor site={site} f={f} pick={setPicked} />}
      </section>

      <div className="time" role="group" aria-label="Look back in time">
        <button className="btn round soft" onClick={() => void older()} disabled={loadingPast} aria-label="Earlier shift"><Icon name="left" /></button>
        <button className="btn round" disabled={loadingPast} aria-label={past?.playing ? "Pause" : "Play this shift"}
          onClick={() => past ? setPast({ ...past, playing: !past.playing, at: past.at >= past.frames.length - 1 && !past.playing ? 0 : past.at }) : void watch(live.shift)}>
          <Icon name={loadingPast ? "hourglass" : past?.playing ? "pause" : "play"} />
        </button>
        {past ? (
          <input type="range" min={0} max={past.frames.length - 1} value={past.at} aria-label="Time in the shift" aria-valuetext={clock(shift, f.minute)}
            onChange={(e) => setPast({ ...past, at: Number(e.target.value), playing: false })} />
        ) : <span className="hint">Play the shift like a movie</span>}
        <button className={`btn soft live ${past ? "" : "on"}`} onClick={() => { setPast(undefined); void refresh(); }} aria-pressed={!past}><Icon name="live" size={20} />Now</button>
      </div>

      {chosen && <PartSheet r={chosen} site={site} close={() => setPicked("")} />}
    </>
  );
}

function Todo({ n, r, site, open }: { n: number; r: Risk; site: Site; open: () => void }) {
  const p = site.parts.find((x) => x.id === r.part)!, a = ACTION[r.action]!;
  return (
    <button className={`todo-card ${r.level}`} onClick={open} aria-label={`${n}. ${p.name}: ${r.level === "out" ? "empty" : minutes(r.minutes_left) + " left"}. ${a.text}`}>
      <span className="num">{n}</span>
      <span className="pic"><Icon name={p.icon} size={34} /></span>
      <span className="what"><b>{p.name}</b><small><Icon name="clock" size={16} />{r.level === "out" ? "Empty" : minutes(r.minutes_left)}</small></span>
      <Icon name="arrow" size={22} />
      <span className="do"><Icon name={a.icon} size={30} /><b>{a.text}</b></span>
    </button>
  );
}

function FlatFloor({ site, f, pick }: { site: Site; f: Frame; pick: (part: string) => void }) {
  const by = useMemo(() => new Map(f.risks.map((r) => [r.part, r])), [f]);
  const stoppedAt = f.stopped_by ? site.parts.find((p) => p.id === f.stopped_by)?.station : "";
  const n = site.stations.length;
  const spot = (station: string) => station ? ((site.stations.findIndex((s) => s.id === station) + 1.5) / (n + 1)) * 100 : (0.5 / (n + 1)) * 100;
  const atStore = f.carts.filter((c) => !c.station).length;
  let parked = 0;
  return (
    <div className="flat" style={{ "--n": n } as React.CSSProperties}>
      <div className={`belt ${f.stopped_by ? "stopped" : ""}`} aria-hidden="true">
        {Array.from({ length: 6 }, (_, i) => <span key={i} style={{ animationDelay: `${-i * 3}s` }}><Icon name={site.product_icon} size={22} /></span>)}
      </div>
      <ul className="stations">
        {site.stations.map((s) => (
          <li key={s.id} className={stoppedAt === s.id ? "halt" : ""}>
            <h3><Icon name={s.icon} size={20} />{s.name}</h3>
            <div className="bins">
              {site.parts.filter((p) => p.station === s.id).map((p) => <Bin key={p.id} r={by.get(p.id)!} name={p.name} icon={p.icon} open={() => pick(p.id)} />)}
            </div>
            {stoppedAt === s.id && <span className="stop-sign"><Icon name="hand" size={26} label="Stopped here" /></span>}
          </li>
        ))}
      </ul>
      <div className="road" role="img" aria-label={`${f.carts.length} carts. ${f.carts.filter((c) => c.down).length} broken. ${atStore} at the storeroom.`}>
        <span className="stop-dot store" style={{ left: `${spot("")}%` }}><Icon name="warehouse" size={22} /></span>
        {site.stations.map((s) => <span key={s.id} className="stop-dot" style={{ left: `${spot(s.id)}%` }}><Icon name={s.icon} size={16} /></span>)}
        {f.carts.map((c) => {
          const shift = c.station ? 0 : parked++;
          return (
            <span key={c.id} className={`cart ${c.down ? "down" : ""} ${c.parts.length ? "full" : ""}`} style={{ left: `calc(${spot(c.station)}% + ${shift} * var(--park))` }}>
              <Icon name="forklift" size={34} />{c.down ? <i className="badge"><Icon name="wrench" size={14} /></i> : c.parts.length > 0 && <i className="badge">{c.parts.length}</i>}
            </span>
          );
        })}
      </div>
    </div>
  );
}

function Bin({ r, name, icon, open }: { r: Risk; name: string; icon: string; open: () => void }) {
  const l = LEVEL[r.level]!;
  return (
    <button className={`bin ${r.level}`} onClick={open} aria-label={`${name}: ${l.text}, ${minutes(r.minutes_left)} left`}>
      <span className="jar"><span className="fill" style={{ height: `${Math.max(r.level === "out" ? 0 : 5, r.fill * 100)}%` }} /><Icon name={icon} size={24} /></span>
      <i className="tag"><Icon name={l.icon} size={13} /></i>
      <span className="bin-name">{name}</span>
      {r.level !== "green" && <b>{r.level === "out" ? "Empty" : minutes(r.minutes_left)}</b>}
    </button>
  );
}

function PartSheet({ r, site, close }: { r: Risk; site: Site; close: () => void }) {
  const p = site.parts.find((x) => x.id === r.part)!, cause = CAUSE[r.cause]!, act = ACTION[r.action]!;
  const [how, setHow] = useState(false);
  const chance = outOfTen(r.risk);
  return (
    <Sheet title={p.name} close={close}>
      <div className="part">
        <h2><Icon name={p.icon} size={34} />{p.name}</h2>
        <div className="boxes" role="img" aria-label={`${r.boxes.toFixed(1)} of ${p.max_boxes} boxes left`}>
          {Array.from({ length: Math.min(8, p.max_boxes) }, (_, i) => <span key={i} className={r.level}><i style={{ height: `${Math.min(1, Math.max(0, r.boxes - i)) * 100}%` }} /><Icon name="package" size={30} /></span>)}
        </div>
        <div className="story">
          <div className={r.level}><Icon name="clock" size={36} /><b>{r.level === "out" ? "Empty" : minutes(r.minutes_left)}</b><span>{r.level === "out" ? "now" : "left"}</span></div>
          <Icon name="arrow" />
          <div><Icon name={cause.icon} size={36} /><b>{cause.text}</b><span>why</span></div>
          <Icon name="arrow" />
          <div className="act"><Icon name={act.icon} size={36} /><b>{act.text}</b><span>do this</span></div>
        </div>
        {r.level !== "out" && <p className="chance">Chance to run out <Dots n={chance} tone={r.level} label={`${chance} out of 10`} /></p>}
        {act.howto && (how ? <HowTo id={act.howto} /> : <button className="btn" onClick={() => setHow(true)}><Icon name="book-open" />Show me how</button>)}
      </div>
    </Sheet>
  );
}
