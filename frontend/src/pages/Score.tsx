import { useCallback, useEffect, useState } from "react";
import { api, type Score, type Site } from "../api";
import { Card, Dots, Icon, Oops, Robot, TwoBars, Waiting } from "../ui";
import { outOfTen, shiftIcon, shiftName } from "../words";

export function ScorePage({ sites }: { sites: Site[] }) {
  const [s, setS] = useState<Score>();
  const [error, setError] = useState("");
  const [need, setNeed] = useState(10);
  const load = useCallback(() => { setError(""); api.score().then(setS, (e: Error) => setError(e.message)); }, []);
  useEffect(load, [load]);
  if (error) return <Oops text={error} retry={load} />;
  if (!s) return <Waiting text="Counting…" />;
  const row = s.test.by_notice.find((r) => r.need === need) ?? s.test.by_notice[0]!;
  const loaded = s.health.sites.reduce((a, x) => a + Number(x.loaded), 0), thrown = s.health.sites.reduce((a, x) => a + Number(x.rejected), 0);
  const age = s.health.sites.length ? Math.max(...s.health.sites.map((x) => x.age_min)) : 999;
  const sick = age > 15;

  return (
    <div className="score">
      <h1>How good are Bo's warnings?</h1>
      <Card>
        <div className="need" role="group" aria-label="Warning time you need">
          <Icon name="alarm" size={28} /><span>I need</span>
          {s.test.by_notice.map((r) => <button key={r.need} aria-pressed={r.need === need} onClick={() => setNeed(r.need)}>{r.need}</button>)}
          <span>minutes to fix it</span>
        </div>
        <div className="versus">
          <h3><Icon name="hand" size={22} />Out of 10 stops, how many got a warning?</h3>
          <p><span>Old way</span><Dots n={outOfTen(row.old_way.caught_share)} tone="gray" label={`Old way: ${outOfTen(row.old_way.caught_share)} of 10`} /><b>{outOfTen(row.old_way.caught_share)}</b></p>
          <p><span>Bo</span><Dots n={outOfTen(row.ours.caught_share)} tone="blue" label={`Bo: ${outOfTen(row.ours.caught_share)} of 10`} /><b>{outOfTen(row.ours.caught_share)}</b></p>
        </div>
        <TwoBars icon="bell-off" title="False alarms in a shift (less is better)" a={row.old_way.false_per_shift} b={row.ours.false_per_shift} show={(n) => n.toFixed(1)} names={["Old way", "Bo"]} />
        <p className="quiet">Old way: ring the bell when the pile looks low. Tested on {s.test.ours.shifts} pretend shifts Bo had never seen.</p>
      </Card>

      <Card>
        <h2><Icon name="star" />Latest shifts</h2>
        <div className="scroll" tabIndex={0} role="region" aria-label="Latest shifts">
          <table>
            <thead><tr><th>Shift</th><th>Stops</th><th>False alarms</th><th>Built</th></tr></thead>
            <tbody>
              {s.shifts.slice(0, 12).map((x) => {
                const site = sites.find((k) => k.id === x.site);
                return (
                  <tr key={x.site + x.shift}>
                    <td><Icon name={site?.icon ?? "factory"} size={20} label={site?.name} /> <Icon name={shiftIcon(x.shift)} size={20} /> {shiftName(x.shift)} <small>{x.shift.slice(5, 10)}</small></td>
                    <td>{x.stops === 0 ? <span className="mark ok"><Icon name="thumbs-up" size={16} label="No stops" /></span>
                      : Array.from({ length: x.stops }, (_, i) => <span key={i} className={`mark ${i < x.caught ? "ok" : "miss"}`}><Icon name={i < x.caught ? "check" : "x"} size={16} label={i < x.caught ? "Warned" : "Missed"} /></span>)}</td>
                    <td>{x.false_alarms || "–"}</td><td>{x.units}</td>
                  </tr>
                );
              })}
            </tbody>
          </table>
        </div>
        <p className="quiet"><span className="mark ok"><Icon name="check" size={14} /></span> Bo warned us <span className="mark miss"><Icon name="x" size={14} /></span> Bo missed it</p>
      </Card>

      <Card className="health">
        <Robot mood={sick ? "asleep" : "happy"} size={72} />
        <div><h2>{sick ? "News is late" : "News is fresh"}</h2><p>{sick ? "Someone should check the data robot." : age < 1.5 ? "Just now" : `${Math.round(age)} minutes ago`}</p></div>
        <ul>
          <li><span className="mark ok"><Icon name="check" size={18} /></span><b>{loaded.toLocaleString("en-US")}</b> good notes today</li>
          <li><span className="mark miss"><Icon name="trash" size={18} /></span><b>{thrown.toLocaleString("en-US")}</b> messy notes thrown out</li>
        </ul>
      </Card>
    </div>
  );
}
