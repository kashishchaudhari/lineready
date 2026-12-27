import { useEffect, useState } from "react";
import { ApiError, api, type Fix, type Idea, type Site, type Verdict, type WhatIf } from "../api";
import { Card, Icon, Robot, TwoBars, Waiting } from "../ui";
import { money, type Mood } from "../words";

const FACE: Record<Verdict, Mood> = { better: "happy", same: "unsure", worse: "alarm" };

export function TryPage({ site }: { site: Site }) {
  const today: Idea = { carts: site.carts, boxes: 0, store: 0, speed: 100, part: "" };
  const [idea, setIdea] = useState(today);
  const [out, setOut] = useState<WhatIf>();
  const [busy, setBusy] = useState(true);
  const [error, setError] = useState("");
  const [fixes, setFixes] = useState<Fix[]>();
  const key = JSON.stringify(idea);

  useEffect(() => {
    const stop = new AbortController();
    setBusy(true);
    const t = setTimeout(() => {
      api.whatif(site.id, JSON.parse(key) as Idea, stop.signal).then((r) => { setOut(r); setError(""); setBusy(false); },
        (e: Error) => { if (!stop.signal.aborted) { setError(e.message); setBusy(false); } });
    }, 350);
    return () => { clearTimeout(t); stop.abort(); };
  }, [key, site.id]);

  useEffect(() => {
    let on = true, t = 0;
    const get = () => api.bestfix(site.id).then((f) => { if (on) setFixes(f); }, (e: ApiError) => { if (on && e.status === 503) t = window.setTimeout(get, 2000); });
    void get();
    return () => { on = false; clearTimeout(t); };
  }, [site.id]);

  const set = (patch: Partial<Idea>) => setIdea({ ...idea, ...patch });
  const changed = key !== JSON.stringify(today);
  const partName = site.parts.find((p) => p.id === idea.part)?.name;
  const verdict = !changed ? undefined : out?.verdict;

  return (
    <div className="try">
      <Card className="levers">
        <h1>Change something</h1>
        <Slider icon="forklift" label="Carts" min={1} max={6} value={idea.carts} set={(carts) => set({ carts })} show={String(idea.carts)} mark={site.carts} />
        <Slider icon="package" label={partName ? `${partName} by the line` : "Boxes by the line"} min={0} max={3} value={idea.boxes} set={(boxes) => set({ boxes })} show={idea.boxes ? `+${idea.boxes}` : "same"} mark={0} />
        <Slider icon="warehouse" label="Boxes in the storeroom" min={0} max={8} value={idea.store} set={(store) => set({ store })} show={idea.store ? `+${idea.store}` : "same"} mark={0} />
        <Slider icon="turtle" end="rabbit" label="Line speed" min={80} max={130} step={5} value={idea.speed} set={(speed) => set({ speed })} show={idea.speed === 100 ? "same" : idea.speed > 100 ? "faster" : "slower"} mark={100} />
        <button className="btn soft" disabled={!changed} onClick={() => setIdea(today)}>Start over</button>
      </Card>

      <Card className={`result ${busy ? "busy" : ""}`}>
        {!out && !error && <Waiting text="Trying it 40 times…" />}
        {error && <p role="alert">{error}</p>}
        {out && !error && (
          <>
            <div className={`verdict ${verdict ?? "none"}`} role="status">
              <Robot mood={busy ? "thinking" : verdict ? FACE[verdict] : "happy"} size={84} />
              <div>
                {!verdict ? <h2>This is today</h2> : busy ? <h2>Trying it…</h2>
                  : verdict === "same" ? <><h2>About the same</h2><p>It could just be luck.</p></>
                  : <><h2>{verdict === "better" ? "Saves" : "Costs"} {money(out.saves)}</h2><p>{verdict === "better" ? "every shift" : "more every shift"}</p></>}
              </div>
            </div>
            <TwoBars icon="stop" title="Line stopped" a={out.now.stop_min} b={out.idea.stop_min} show={(n) => `${Math.round(n)} min`} />
            <TwoBars icon="coins" title="Money spent" a={out.now.cost} b={out.idea.cost} show={money} />
            <TwoBars icon={site.product_icon} title={`${site.product} built`} a={out.now.units} b={out.idea.units} show={(n) => String(Math.round(n))} />
          </>
        )}
      </Card>

      <Card className="best">
        <h2><Icon name="sparkles" />Best ideas</h2>
        {!fixes ? <p className="quiet">Bo is trying lots of ideas…</p> : fixes.length === 0 ? <p>Today is already the best.</p> : (
          <div className="recipes">
            {fixes.map((x, i) => (
              <button key={i} aria-pressed={key === JSON.stringify(pickIdea(x))} onClick={() => { setIdea(pickIdea(x)); }}>
                <span className="medal">{i + 1}</span>
                <span className="mix">
                  {x.carts !== site.carts && <span><Icon name="forklift" size={30} />{x.carts > site.carts ? "+" : "−"}{Math.abs(x.carts - site.carts)}</span>}
                  {x.boxes > 0 && <span><Icon name="package" size={30} />+{x.boxes}</span>}
                  {x.store > 0 && <span><Icon name="warehouse" size={30} />+{x.store}</span>}
                </span>
                {x.part && <small>{site.parts.find((p) => p.id === x.part)?.name} only</small>}
                <b>{money(x.saves)}</b><small>saved a shift</small>
              </button>
            ))}
          </div>
        )}
      </Card>
    </div>
  );
}

const pickIdea = (x: Fix): Idea => ({ carts: x.carts, boxes: x.boxes, store: x.store, speed: x.speed, part: x.part });

function Slider({ icon, end, label, min, max, step = 1, value, set, show, mark }:
  { icon: string; end?: string; label: string; min: number; max: number; step?: number; value: number; set: (n: number) => void; show: string; mark: number }) {
  return (
    <label className="slider">
      <span className="slider-head"><span>{label}</span><b>{show}</b></span>
      <span className="slider-row"><Icon name={icon} size={32} />
        <span className="track"><i className="today" style={{ left: `calc(14px + (100% - 28px) * ${(mark - min) / (max - min)})` }} title="Today" />
          <input type="range" min={min} max={max} step={step} value={value} onChange={(e) => set(Number(e.target.value))} aria-valuetext={show} /></span>
        {end && <Icon name={end} size={32} />}</span>
    </label>
  );
}
