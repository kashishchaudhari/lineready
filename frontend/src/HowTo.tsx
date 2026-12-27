import { useEffect, useRef, useState } from "react";
import { api, type HowTo as Doc } from "./api";

export function HowTo({ id, show }: { id: string; show?: boolean }) {
  const box = useRef<HTMLDivElement>(null);
  const [doc, setDoc] = useState<Doc>();
  const [bad, setBad] = useState("");
  useEffect(() => {
    let on = true;
    setDoc(undefined);
    api.howto(id).then((d) => on && setDoc(d), (e: Error) => on && setBad(e.message));
    return () => { on = false; };
  }, [id]);
  useEffect(() => { if (doc && show) box.current?.scrollIntoView({ block: "nearest" }); }, [doc, show]);
  if (bad) return <p>{bad}</p>;
  if (!doc) return <p>…</p>;
  const steps = doc.text.split("\n").filter((l) => /^\d+\. /.test(l)).map((l) => l.replace(/^\d+\. /, ""));
  return <div className="howto" ref={box}><h3>{doc.title}</h3><ol>{steps.map((s) => <li key={s}>{s}</li>)}</ol></div>;
}
