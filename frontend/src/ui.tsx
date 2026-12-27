import {
  AlarmClock, BatteryCharging, BatteryFull, Bell, BellOff, Bolt, ChartColumn, BookOpen, Box, Cable, Check, Clock, Coins, Copy, Cpu, DoorOpen, Download, Droplet, Eye, Factory, Fan,
  Forklift, Frame, GripHorizontal, Hand, HandHelping, Hash, Hourglass, Link, type LucideIcon, MapPin, MessageCircleQuestionMark, Minus, Monitor, Moon, OctagonPause, Package, PaintBucket,
  Paperclip, Pause, Phone, Play, Plug, PlugZap, Plus, Rabbit, Radio, ScanLine, Search, Send, SlidersHorizontal, ClipboardCheck, Star, Sun, Sunset, Tag, ThumbsUp, Trash2, TreeDeciduous,
  Trophy, Truck, Turtle, Upload, Warehouse, Waves, Wrench, X, Zap, Rotate3d, Map as MapIcon, ArrowRight, Sparkles, ChevronLeft, ChevronRight, RotateCcw,
} from "lucide-react";
import type { CSSProperties, ReactNode } from "react";
import type { Mood } from "./words";

const ICONS: Record<string, LucideIcon> = {
  again: RotateCcw,
  "battery-charging": BatteryCharging, "battery-full": BatteryFull, "bell-off": BellOff, "book-open": BookOpen, "door-open": DoorOpen, "grip-horizontal": GripHorizontal,
  "map-pin": MapPin, "paint-bucket": PaintBucket, "plug-zap": PlugZap, "thumbs-up": ThumbsUp, "tree-deciduous": TreeDeciduous, alarm: AlarmClock, arrow: ArrowRight, bell: Bell,
  bolt: Bolt, chart: ChartColumn, box: Box, cable: Cable, check: Check, clipboard: ClipboardCheck, clock: Clock, coins: Coins, copy: Copy, cpu: Cpu, cube: Rotate3d, download: Download, droplet: Droplet, eye: Eye,
  factory: Factory, fan: Fan, forklift: Forklift, frame: Frame, hand: Hand, hash: Hash, helper: HandHelping, hourglass: Hourglass, left: ChevronLeft, link: Link, live: Radio, map: MapIcon,
  minus: Minus, monitor: Monitor, moon: Moon, package: Package, paperclip: Paperclip, pause: Pause, phone: Phone, play: Play, plug: Plug, plus: Plus, question: MessageCircleQuestionMark, rabbit: Rabbit,
  right: ChevronRight, scan: ScanLine, search: Search, send: Send, sliders: SlidersHorizontal, sparkles: Sparkles, star: Star, stop: OctagonPause, sun: Sun, sunset: Sunset, tag: Tag,
  trash: Trash2, trophy: Trophy, truck: Truck, turtle: Turtle, upload: Upload, warehouse: Warehouse, waves: Waves, wrench: Wrench, x: X, zap: Zap,
};

export function Icon({ name, size = 24, label }: { name: string; size?: number; label?: string }) {
  const C = ICONS[name] ?? Package;
  return <C size={size} strokeWidth={2.4} aria-hidden={label ? undefined : true} aria-label={label} role={label ? "img" : undefined} />;
}

/** Bo the robot. Its face is the quickest way to see how the factory is doing. */
export function Robot({ mood, size = 72 }: { mood: Mood; size?: number }) {
  const lamp = { happy: "#0aac23", unsure: "#fbb315", alarm: "#dc3c3d", asleep: "#8e9095", thinking: "#345dd1" }[mood];
  const ink = "#fff", steel = "#393c41";
  return (
    <svg className={`robot ${mood}`} viewBox="0 0 80 84" width={size} height={size * 1.05} aria-hidden="true">
      <rect x="38" y="10" width="4" height="12" fill={steel} />
      <circle className="lamp" cx="40" cy="9" r="7" fill={lamp} />
      <rect x="2" y="42" width="8" height="18" rx="4" fill="#8e9095" /><rect x="70" y="42" width="8" height="18" rx="4" fill="#8e9095" />
      <rect x="8" y="20" width="64" height="56" rx="16" fill="#e2e3e5" stroke="#a2a3a5" strokeWidth="1.5" />
      <rect x="16" y="30" width="48" height="36" rx="12" fill="#0d0e11" />
      {mood === "asleep" ? (
        <g stroke={ink} strokeWidth="3.5" strokeLinecap="round" fill="none"><path d="M25 45q5 5 10 0M45 45q5 5 10 0M36 57h8" /></g>
      ) : (
        <g>
          <g className="eyes" fill={ink}><circle cx="30" cy="44" r={mood === "alarm" ? 6.5 : 5} /><circle cx="50" cy="44" r={mood === "alarm" ? 6.5 : 5} /></g>
          
          {mood === "happy" && <path d="M30 54q10 9 20 0" fill="none" stroke={ink} strokeWidth="3.5" strokeLinecap="round" />}
          {mood === "unsure" && <path d="M32 57h16" stroke={ink} strokeWidth="3.5" strokeLinecap="round" />}
          {mood === "alarm" && <ellipse cx="40" cy="58" rx="6" ry="5" fill={ink} />}
          {mood === "thinking" && <g fill={ink} className="dots"><circle cx="33" cy="57" r="2.4" /><circle cx="40" cy="57" r="2.4" /><circle cx="47" cy="57" r="2.4" /></g>}
        </g>
      )}
    </svg>
  );
}

export function Waiting({ text = "Looking…" }: { text?: string }) {
  return <div className="waiting" role="status"><Robot mood="thinking" size={96} /><p>{text}</p></div>;
}
export function Oops({ text, retry }: { text: string; retry?: () => void }) {
  return <div className="waiting" role="alert"><Robot mood="asleep" size={96} /><p>{text}</p>{retry && <button className="btn" onClick={retry}>Try again</button>}</div>;
}

/** Ten dots: "7 out of 10" without needing percent. */
export function Dots({ n, tone, label }: { n: number; tone: string; label: string }) {
  return <span className="dots10" role="img" aria-label={label}>{Array.from({ length: 10 }, (_, i) => <i key={i} className={i < n ? `on ${tone}` : ""} />)}</span>;
}

/** Two bars on one scale: today and the other one. The number sits at the end, in words. */
export function TwoBars({ icon, title, a, b, show, names = ["Now", "Idea"] }: { icon: string; title: string; a: number; b: number; show: (n: number) => string; names?: [string, string] | string[] }) {
  const max = Math.max(a, b, 1e-9);
  const row = (name: string, v: number, cls: string) => (
    <div className="bar-row"><span className="bar-name">{name}</span><span className="bar-track"><span className={`bar ${cls}`} style={{ width: `${Math.max(1.5, (v / max) * 100)}%` } as CSSProperties} /></span><b>{show(v)}</b></div>
  );
  return <div className="twobars"><h3><Icon name={icon} size={22} />{title}</h3>{row(names[0]!, a, "gray")}{row(names[1]!, b, "blue")}</div>;
}

export function Stepper({ icon, label, value, set, min, max, unit }: { icon: string; label: string; value: number; set: (n: number) => void; min: number; max: number; unit?: string }) {
  return (
    <div className="stepper" role="group" aria-label={label}>
      <Icon name={icon} size={30} />
      <button aria-label={`Less ${label.toLowerCase()}`} disabled={value <= min} onClick={() => set(value - 1)}><Icon name="minus" /></button>
      <b aria-live="polite">{value}{unit && <small> {unit}</small>}</b>
      <button aria-label={`More ${label.toLowerCase()}`} disabled={value >= max} onClick={() => set(value + 1)}><Icon name="plus" /></button>
      <span>{label}</span>
    </div>
  );
}
export const Card = ({ children, className = "" }: { children: ReactNode; className?: string }) => <section className={`card ${className}`}>{children}</section>;
