export type Level = "green" | "yellow" | "red" | "out";
export interface Station { id: string; name: string; icon: string }
export interface Part { id: string; name: string; icon: string; station: string; max_boxes: number }
export interface Site { id: string; name: string; icon: string; product: string; product_icon: string; takt: number; carts: number; stations: Station[]; parts: Part[] }
export interface Risk { part: string; station: string; risk: number; minutes_left: number; boxes: number; fill: number; level: Level; cause: string; action: string; cart: number }
export interface Cart { id: number; down: boolean; parts: string[]; station: string }
export interface Frame { minute: number; units: number; stop_minutes: number; stopped_by: string; carts: Cart[]; risks: Risk[]; store: Record<string, number> }
export interface Floor extends Frame { site: string; shift: string; age_min: number }
export interface Result { stop_min: number; cost: number; units: number }
export type Verdict = "better" | "worse" | "same";
export interface WhatIf { now: Result; idea: Result; saves: number; low: number; high: number; verdict: Verdict; runs: number }
export interface Idea { carts: number; boxes: number; store: number; speed: number; part: string }
export interface Fix extends Idea, Result { saves: number; low: number; verdict: Verdict }
export interface Problem { row: number; part: string; kind: string; field: string; was: string | number; now: string | number; serious: boolean }
export interface CheckResult { problems: Problem[]; can_run: boolean; carts: number; stations: number; parts: number; fixed_csv: string; before: Result | null; after: Result }
export interface Judged { caught: number; stops: number; caught_share: number; notice_min: number; false_per_shift: number; shifts: number }
export interface ShiftScore { site: string; shift: string; stops: number; caught: number; false_alarms: number; notice: number; stop_minutes: number; units: number }
export interface Score {
  test: { ours: Judged; old_way: Judged; by_notice: { need: number; ours: Judged; old_way: Judged }[]; note: string };
  shifts: ShiftScore[]; ai: boolean;
  health: { sites: { site: string; last: string; age_min: number; runs: number; failed: number; loaded: number; rejected: number }[] };
}
export interface ShiftKpi { shift: string; units: number; goal: number; stops: number; stop_minutes: number; running_pct: number; money_lost: number }
export interface Total { name: string; minutes: number; stops: number }
export interface Numbers { shifts: ShiftKpi[]; stations: Total[]; causes: Total[]; plants: { site: string; name: string; icon: string; running_pct: number; goal_pct: number; money_lost: number }[] }
export interface Answer { answer: string; docs: { id: string; title: string }[]; by: "ai" | "rules"; part: string }
export interface HowTo { id: string; title: string; text: string }

export class ApiError extends Error {
  constructor(public status: number, message: string) { super(message); }
}

async function call<T>(url: string, body?: unknown, signal?: AbortSignal): Promise<T> {
  let r: Response;
  try {
    r = await fetch(url, body === undefined ? { signal } : { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(body), signal });
  } catch (e) {
    if (e instanceof DOMException && e.name === "AbortError") throw e;
    throw new ApiError(0, "I can't reach the factory.");
  }
  if (!r.ok) {
    const detail = await r.json().then((j) => j.detail, () => null);
    throw new ApiError(r.status, typeof detail === "string" ? detail : "That did not work.");
  }
  return r.json() as Promise<T>;
}

const q = encodeURIComponent;
export const api = {
  sites: () => call<Site[]>("/api/sites"),
  floor: (site: string, s?: AbortSignal) => call<Floor>(`/api/floor?site=${q(site)}`, undefined, s),
  shifts: (site: string) => call<{ now: string; past: string[] }>(`/api/shifts?site=${q(site)}`),
  replay: (site: string, shift: string) => call<{ shift: string; frames: Frame[] }>(`/api/replay?site=${q(site)}&shift=${q(shift)}`),
  whatif: (site: string, i: Idea, s?: AbortSignal) => call<WhatIf>("/api/whatif", { site, ...i }, s),
  bestfix: (site: string) => call<Fix[]>(`/api/bestfix?site=${q(site)}`),
  template: (broken: boolean) => fetch(`/api/template.csv?site=oak&broken=${broken}`).then((r) => r.text()),
  check: (csv: string, takt: number, carts: number) => call<CheckResult>("/api/check", { csv, takt, carts }),
  numbers: (site: string) => call<Numbers>(`/api/numbers?site=${q(site)}`),
  score: () => call<Score>("/api/score"),
  ask: (site: string, text: string, about = "", earlier: string[] = []) => call<Answer>("/api/ask", { site, text, about, earlier }),
  howto: (id: string) => call<HowTo>(`/api/howto/${q(id)}`),
};
