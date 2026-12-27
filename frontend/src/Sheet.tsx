import { type ReactNode, useEffect, useRef } from "react";
import { Icon } from "./ui";

/** A pop-up card. The browser's own dialog handles focus and the Escape key. */
export function Sheet({ title, close, children }: { title: string; close: () => void; children: ReactNode }) {
  const ref = useRef<HTMLDialogElement>(null);
  useEffect(() => {
    const d = ref.current!, cameFrom = document.activeElement as HTMLElement | null;
    if (!d.open) d.showModal();
    return () => { d.close(); cameFrom?.focus({ preventScroll: true }); };
  }, []);
  return (
    <dialog ref={ref} aria-label={title} onCancel={(e) => { e.preventDefault(); close(); }} onClick={(e) => e.target === ref.current && close()}>
      <button className="close" onClick={close} aria-label="Close"><Icon name="x" /></button>
      <div className="sheet">{children}</div>
    </dialog>
  );
}
