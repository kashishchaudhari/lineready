import { type DragEvent, useRef, useState } from "react";
import { api, type CheckResult } from "../api";
import { Card, Icon, Oops, Robot, Stepper, TwoBars, Waiting } from "../ui";
import { PROBLEM } from "../words";

const FIELD: Record<string, string> = {
  part: "name", station: "station", per_unit: "used each", pieces_per_box: "in a box", boxes_at_line: "boxes by line", refill_at: "ask at",
  boxes_in_store: "in storeroom", truck_boxes: "on truck", truck_every_min: "truck every",
};
function save(name: string, text: string) {
  const a = document.createElement("a");
  a.href = URL.createObjectURL(new Blob([text], { type: "text/csv" }));
  a.download = name;
  a.click();
  setTimeout(() => URL.revokeObjectURL(a.href), 5000);
}

export function CheckPage() {
  const [carts, setCarts] = useState(2);
  const [takt, setTakt] = useState(4);
  const [out, setOut] = useState<CheckResult>();
  const [state, setState] = useState<"" | "busy" | "bad">("");
  const [error, setError] = useState("");
  const [over, setOver] = useState(false);
  const file = useRef<HTMLInputElement>(null);

  const run = async (get: () => Promise<string>) => {
    setState("busy"); setOut(undefined);
    try { setOut(await api.check(await get(), takt, carts)); setState(""); } catch (e) { setError((e as Error).message); setState("bad"); }
  };
  const read = (f?: File) => {
    if (!f) return;
    if (f.size > 100_000) { setError("That file is too big."); setState("bad"); return; }
    void run(() => f.text());
  };
  const drop = (e: DragEvent) => { e.preventDefault(); setOver(false); read(e.dataTransfer.files[0]); };

  if (state === "busy") return <Waiting text="Checking every part…" />;
  if (state === "bad") return <Oops text={error} retry={() => setState("")} />;
  if (out) return <Report out={out} again={() => setOut(undefined)} />;

  return (
    <div className="check">
      <h1>Check a parts list</h1>
      <div className="setup">
        <Stepper icon="forklift" label="Carts" value={carts} set={setCarts} min={1} max={12} />
        <Stepper icon="clock" label="Minutes to build one" value={takt} set={setTakt} min={1} max={60} />
      </div>
      <button className={`drop ${over ? "over" : ""}`} onClick={() => file.current?.click()} onDragOver={(e) => { e.preventDefault(); setOver(true); }} onDragLeave={() => setOver(false)} onDrop={drop}>
        <Icon name="upload" size={54} /><b>Drop your list here</b><small>CSV file. We don't keep it.</small>
      </button>
      <input ref={file} type="file" accept=".csv,text/csv" hidden aria-label="Parts list file" onChange={(e) => { read(e.target.files?.[0]); e.target.value = ""; }} />
      <div className="row">
        <button className="btn" onClick={() => void run(() => api.template(true))}><Icon name="play" />Try a practice list</button>
        <button className="btn soft" onClick={() => void api.template(false).then((t) => save("parts-list.csv", t))}><Icon name="download" />Get an example list</button>
      </div>
    </div>
  );
}

function Report({ out, again }: { out: CheckResult; again: () => void }) {
  const n = out.problems.length;
  return (
    <div className="check">
      <div className={`banner ${n ? "unsure" : "happy"}`} role="status">
        <Robot mood={n ? "unsure" : "happy"} size={78} />
        <h1>{n ? `Found ${n} ${n === 1 ? "mistake" : "mistakes"}` : "Your list is great!"}</h1>
        <div className="row">
          {n > 0 && <button className="btn" onClick={() => save("parts-list-fixed.csv", out.fixed_csv)}><Icon name="download" />Get the fixed list</button>}
          <button className="btn soft" onClick={again}>Check another</button>
        </div>
      </div>
      {n > 0 && (
        <ul className="problems">
          {out.problems.map((p, i) => {
            const w = PROBLEM[p.kind] ?? { icon: "question", text: p.kind };
            return (
              <li key={i} className={p.serious ? "serious" : ""}>
                <span className="pic"><Icon name={w.icon} size={32} /></span>
                <span className="what"><b>{p.part || "Whole factory"}</b><small>{w.text}</small></span>
                <span className="fix">
                  <span className="was"><Icon name="x" size={18} />{p.was === "" ? "blank" : p.was}</span><Icon name="arrow" size={18} />
                  <span className={p.serious ? "now guess" : "now"}><Icon name={p.serious ? "question" : "check"} size={18} />{p.now}</span>
                  <small>{p.kind === "too_few_carts" ? "carts" : FIELD[p.field]}{p.serious && " · Bo's guess, please check"}</small>
                </span>
              </li>
            );
          })}
        </ul>
      )}
      <Card>
        {out.before && n > 0 ? <TwoBars icon="stop" title="Line stopped in a shift" a={out.before.stop_min} b={out.after.stop_min} show={(x) => `${Math.round(x)} min`} names={["Your list", "Fixed list"]} />
          : <p className="big-line"><Icon name="stop" size={30} />{n ? "Fixed list" : "Your list"}: line stops <b>{Math.round(out.after.stop_min)} min</b> in a shift</p>}
        <p className="quiet">A guess from 20 pretend shifts.</p>
      </Card>
    </div>
  );
}
