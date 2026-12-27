import { type FormEvent, type ReactNode, useEffect, useRef, useState } from "react";
import { type Answer, api, type Site } from "./api";
import { HowTo } from "./HowTo";
import { Icon, Robot } from "./ui";

const EASY = [
  { icon: "alarm", text: "What runs out first?" },
  { icon: "wrench", text: "A cart is broken!" },
  { icon: "truck", text: "The truck is late!" },
  { icon: "package", text: "How many did we build?" },
];

export interface Turn { id: number; ask: string; reply?: Answer; error?: string }
type Chat = { turns: Turn[]; setTurns: (change: (old: Turn[]) => Turn[]) => void };

/** The chat with Bo. It sits beside the factory on a big screen and fills a phone. */
export function Ask({ site, turns, setTurns, close }: { site: Site; close: () => void } & Chat) {
  const [text, setText] = useState("");
  const box = useRef<HTMLDialogElement>(null), log = useRef<HTMLDivElement>(null), input = useRef<HTMLInputElement>(null);
  const last = turns.at(-1), waiting = !!last && !last.reply && !last.error;

  useEffect(() => {
    const d = box.current!, cameFrom = document.activeElement as HTMLElement | null, phone = matchMedia("(max-width: 760px)").matches;
    if (!d.open) { if (phone) d.showModal(); else d.show(); }
    if (!phone) input.current?.focus({ preventScroll: true }); // on a phone the keyboard would cover the easy questions
    return () => { d.close(); cameFrom?.focus({ preventScroll: true }); };
  }, []);
  useEffect(() => { const l = log.current!; l.scrollTo({ top: l.scrollHeight }); }, [turns]);

  const send = (ask: string, retry?: number) => {
    const q = ask.trim();
    if (!q || waiting) return;
    const id = retry ?? (last?.id ?? 0) + 1, before = turns.filter((t) => t.reply && t.id !== id);
    const set = (more: Partial<Turn>) => setTurns((old) => old.map((t) => (t.id === id ? { ...t, ...more } : t)));
    setText("");
    setTurns((old) => [...old.filter((t) => t.id !== id), { id, ask: q }].slice(-30));
    api.ask(site.id, q, before.at(-1)?.reply?.part ?? "", before.slice(-3).map((t) => t.ask))
      .then((reply) => set({ reply }), (e: Error) => set({ error: e.message }));
  };
  const submit = (e: FormEvent) => { e.preventDefault(); send(text); input.current?.focus(); };

  return (
    <dialog ref={box} className="chat" aria-label="Chat with Bo" onCancel={(e) => { e.preventDefault(); close(); }} onKeyDown={(e) => { if (e.key === "Escape") { e.preventDefault(); close(); } }}>
      <div className="chat-top">
        <Robot mood={waiting ? "thinking" : last?.error ? "asleep" : "happy"} size={42} />
        <div><h2>Bo</h2><small>Watching {site.name}</small></div>
        {turns.length > 0 && <button onClick={() => { setTurns(() => []); input.current?.focus(); }} aria-label="Start again" title="Start again"><Icon name="again" size={21} /></button>}
        <button onClick={close} aria-label="Close" title="Close"><Icon name="x" /></button>
      </div>

      <div className="chat-log" ref={log} role="log" aria-label="Messages" aria-busy={waiting} tabIndex={0}>
        <Says><p>Hi! I'm Bo. I watch every part. What do you want to know?</p></Says>
        {turns.map((t) => (
          <div className="turn" key={t.id}>
            <div className="bubble me">{t.ask}</div>
            {t.reply ? <Reply a={t.reply} /> : t.error
              ? <Says bad><p>{t.error}</p><button className="link" onClick={() => send(t.ask, t.id)} disabled={waiting}><Icon name="again" size={18} />Try again</button></Says>
              : <Says><span className="typing" role="img" aria-label="Bo is thinking"><i /><i /><i /></span></Says>}
          </div>
        ))}
      </div>

      <div className={`easy${turns.length ? " small" : ""}`} role="group" aria-label="Easy questions">
        {EASY.map((q) => <button key={q.text} onClick={() => send(q.text)} disabled={waiting}><Icon name={q.icon} size={turns.length ? 18 : 26} />{q.text}</button>)}
      </div>
      <form onSubmit={submit}>
        <input ref={input} value={text} onChange={(e) => setText(e.target.value)} maxLength={200} placeholder="Ask Bo…" aria-label="Your question" enterKeyHint="send" autoComplete="off" />
        <button className="btn round" aria-label="Send" disabled={!text.trim() || waiting}><Icon name="send" size={22} /></button>
      </form>
    </dialog>
  );
}

function Says({ children, bad }: { children: ReactNode; bad?: boolean }) {
  return <div className="says"><Robot mood={bad ? "asleep" : "happy"} size={30} /><div className={`bubble${bad ? " bad" : ""}`}>{children}</div></div>;
}

function Reply({ a }: { a: Answer }) {
  const [open, setOpen] = useState(false);
  const doc = a.docs[0];
  return (
    <Says>
      <p>{a.answer}</p>
      {doc && (open ? <HowTo id={doc.id} show /> : <button className="link" onClick={() => setOpen(true)}><Icon name="book-open" size={18} />Show me how</button>)}
      {a.by === "ai" && <small className="by"><Icon name="sparkles" size={14} />Claude, using live data</small>}
    </Says>
  );
}
