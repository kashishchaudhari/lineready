// Every word a person sees about trouble lives here: short, and always next to a picture.
export const CAUSE: Record<string, { icon: string; text: string }> = {
  ok: { icon: "check", text: "Plenty" },
  late_truck: { icon: "truck", text: "Truck is late" },
  empty_store: { icon: "warehouse", text: "Storeroom is empty" },
  cart_down: { icon: "wrench", text: "Cart is broken" },
  missed_call: { icon: "bell-off", text: "Nobody asked" },
  waste: { icon: "trash", text: "Used too fast" },
  on_the_way: { icon: "forklift", text: "Box is coming" },
  waiting: { icon: "hourglass", text: "Waiting for a cart" },
  surprise: { icon: "question", text: "A surprise" },
};
export const ACTION: Record<string, { icon: string; text: string; howto: string }> = {
  none: { icon: "thumbs-up", text: "Nothing to do", howto: "" },
  call_truck: { icon: "phone", text: "Call the truck", howto: "02-late-truck" },
  send_helper: { icon: "helper", text: "Send a helper", howto: "03-broken-cart" },
  ask_refill: { icon: "scan", text: "Scan the card", howto: "01-ask-for-refill" },
  check_waste: { icon: "search", text: "Look for waste", howto: "04-waste" },
  hurry_cart: { icon: "zap", text: "Rush this box", howto: "03-broken-cart" },
  wait: { icon: "eye", text: "Watch the cart", howto: "06-count-parts" },
};
export const LEVEL: Record<string, { icon: string; text: string }> = {
  green: { icon: "check", text: "Plenty" },
  yellow: { icon: "eye", text: "Watch" },
  red: { icon: "bell", text: "Help now" },
  out: { icon: "hand", text: "Empty" },
};
export const PROBLEM: Record<string, { icon: string; text: string }> = {
  no_name: { icon: "tag", text: "No name" },
  twice: { icon: "copy", text: "Listed twice" },
  no_station: { icon: "map-pin", text: "No station" },
  bad_number: { icon: "hash", text: "Not a good number" },
  tiny_box: { icon: "package", text: "Box is too small" },
  asks_too_soon: { icon: "package", text: "No room for more" },
  asks_too_late: { icon: "alarm", text: "Asks too late" },
  store_runs_dry: { icon: "truck", text: "Truck brings too little" },
  store_too_small: { icon: "warehouse", text: "Storeroom starts too low" },
  too_few_carts: { icon: "forklift", text: "Not enough carts" },
};

export type Mood = "happy" | "unsure" | "alarm" | "asleep" | "thinking";
export function floorMood(levels: string[], stopped: boolean): { mood: Mood; text: string } {
  const help = levels.filter((l) => l === "red" || l === "out").length;
  const watch = levels.filter((l) => l === "yellow").length;
  if (stopped) return { mood: "alarm", text: "Line stopped!" };
  if (help) return { mood: "alarm", text: help === 1 ? "1 part needs help" : `${help} parts need help` };
  if (watch) return { mood: "unsure", text: watch === 1 ? "Watch 1 part" : `Watch ${watch} parts` };
  return { mood: "happy", text: "All good!" };
}
export const minutes = (m: number) => (m >= 120 ? "2 h +" : m >= 60 ? "1 h +" : `${Math.max(0, Math.round(m))} min`);
export const money = (n: number) => `$${Math.abs(Math.round(n)).toLocaleString("en-US")}`;
/** Times are the factory's own clock (UTC): three shifts a day, starting at midnight, 8 and 4. */
export function clock(shift: string, minute: number): string {
  const t = "ABC".indexOf(shift.slice(-1)) * 480 + Math.min(479.99, minute);
  const h = Math.floor(t / 60);
  return `${h % 12 || 12}:${String(Math.floor(t % 60)).padStart(2, "0")} ${h < 12 ? "AM" : "PM"}`;
}
export const shiftIcon = (shift: string) => ({ A: "moon", B: "sun", C: "sunset" })[shift.slice(-1)] ?? "sun";
export const shiftName = (shift: string) => ({ A: "Night", B: "Day", C: "Evening" })[shift.slice(-1)] ?? "Day";
/** 0.74 -> 7 of 10, so chances can be shown as dots. */
export const outOfTen = (share: number) => Math.round(Math.min(1, Math.max(0, share)) * 10);
