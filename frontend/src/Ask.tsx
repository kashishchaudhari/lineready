import { type FormEvent, useState } from "react";
import { type Answer, api, type Site } from "./api";
import { HowTo } from "./HowTo";
import { Sheet } from "./Sheet";
import { Icon, Robot } from "./ui";

const EASY = [
  { icon: "alarm", text: "What runs out first?" },
  { icon: "wrench", text: "A cart is broken!" },
  { icon: "truck", text: "The truck is late!" },
  { icon: "package", text: "How many did we build?" },
];

export function Ask({ site, close }: { site: Site; close: () => void }) {
  const [text, setText] = useState("");
  const [asked, setAsked] = useState("");
  const [reply, setReply] = useState<Answer>();
  const [error, setError] = useState("");
  const [open, setOpen] = useState("");

  const send = (q: string) => {
    if (!q.trim()) return;
    setAsked(q); setReply(undefined); setError(""); setOpen(""); setText("");
    api.ask(site.id, q).then(setReply, (e: Error) => setError(e.message));
  };
  const submit = (e: FormEvent) => { e.preventDefault(); send(text); };
  const mood = error ? "asleep" : asked && !reply ? "thinking" : "happy";

  return (
    <Sheet title="Ask Bo" close={close}>
      <div className="ask">
        <div className="talk">
          <Robot mood={mood} size={84} />
          <div className="bubble" aria-live="polite">{error || (asked ? reply?.answer ?? "Hmm…" : "Hi! I'm Bo. Ask me!")}</div>
        </div>
        {asked && <div className="bubble me">{asked}</div>}
        {reply?.docs.slice(0, 1).map((d) => open === d.id ? <HowTo key={d.id} id={d.id} />
          : <button key={d.id} className="btn soft" onClick={() => setOpen(d.id)}><Icon name="book-open" />Show me how</button>)}
        <div className="easy">{EASY.map((q) => <button key={q.text} onClick={() => send(q.text)}><Icon name={q.icon} size={28} />{q.text}</button>)}</div>
        <form onSubmit={submit}>
          <input value={text} onChange={(e) => setText(e.target.value)} maxLength={200} placeholder="Type a question" aria-label="Your question" />
          <button className="btn" aria-label="Send" disabled={!text.trim()}><Icon name="send" /></button>
        </form>
      </div>
    </Sheet>
  );
}
