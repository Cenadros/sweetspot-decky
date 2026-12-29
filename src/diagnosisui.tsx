// The diagnosis' preview: a button in "Your games" and the dialog it opens. It's only looked at:
// nothing here keeps nor sends it, and it's copied only if the player presses the button after it.
import { callable, useQuickAccessVisible } from "@decky/api";
import { DialogButton, ModalRoot, showModal } from "@decky/ui";
import { useEffect, useRef, useState } from "react";
import { locale, t } from "./i18n";
import { Btns, ModalBody, Scroll, Stop, useEnd } from "./researchui";
import { Answer, COPY_MS, Copy, Phase, Said, View, WAIT_MS, asker, copier, steps, view } from "./diagnosis";
import { withTimeout } from "./research";

const preview = callable<[], Answer>("diagnosis_preview");
const tk = (k: string, v?: Record<string, string | number>) => t(k as any, v);
const say = (x: Said) => (typeof x === "string" ? x : tk(x.k, x.v));
const S_ROW = { display: "flex", justifyContent: "space-between", gap: "12px", fontSize: "13px" } as const;
const S_RAW = { fontFamily: "monospace", fontSize: "11px", lineHeight: 1.4, wordBreak: "break-all" } as const;
// The part the pad's on has a lighter background: its small grey text goes lighter too, to be read as well there (4.5:1 or more)
const DG_CSS = ".aa-dg.gpfocus .aa-rs-sk,.aa-dg.gpfocus .aa-rs-small{color:#a4abb4}";

const S_COPY = { minHeight: "2.8em", color: "#b9c0c8" } as const; // (two lines: what's said after doesn't move the buttons)

/** text: the document v was made from. That's what's copied */
export function DiagnosisModal({ v, text, closeModal }: { v: View; text: string; closeModal?: () => void }) {
  const e = useEnd();
  const [copy, setCopy] = useState<Copy>("idle");
  const c = useRef<ReturnType<typeof copier>>(undefined as any);
  // the clipboard of the window the dialog's in: the panel's own code runs in another one, that never has the focus
  c.current ??= copier(text, () => {
    const board = e.box.current?.ownerDocument?.defaultView?.navigator?.clipboard;
    return board?.writeText && ((x) => board.writeText(x));
  }, setCopy, (p) => withTimeout(p, COPY_MS));
  useEffect(() => () => c.current.gone(), []);
  return (
    <ModalRoot closeModal={closeModal} onCancel={closeModal}>
      <ModalBody>
        <style>{DG_CSS}</style>
        <div className="aa-rs-mt">{tk("diag.title")}</div>
        <Scroll e={e}>
          <Stop className="aa-dg" first onFocus={e.later}><div className="aa-rs-lead">{tk("diag.lead")}</div></Stop>
          {v.sections.flatMap((s) => steps(s.rows).map((rows, n) => (
            <Stop className="aa-dg" key={s.title + n} onFocus={e.later}>
              {n === 0 && <span className="aa-rs-sk">{tk(s.title)}</span>}
              {rows.map(([k, x], i) => (
                <div key={i} style={S_ROW}><span>{say(k)}</span><span style={{ textAlign: "right" }}>{say(x)}</span></div>
              ))}
            </Stop>
          )))}
          <Stop className="aa-dg" onFocus={e.later}>
            <span className="aa-rs-sk">{tk("diag.raw")}</span>
            <div className="aa-rs-small">{tk("diag.raw.desc")}</div>
          </Stop>
          {v.raw.map((x, i) => <Stop className="aa-dg" key={"r" + i} onFocus={e.later}><div style={S_RAW}>{x}</div></Stop>)}
          <Stop className="aa-dg" onFocus={e.later}><div className="aa-rs-small" style={S_COPY} role="status">{tk(`diag.copy.${copy}`)}</div></Stop>
          <Btns>
            <DialogButton className="aa-secondary" onClick={closeModal}>{tk("rs.consent.close")}</DialogButton>
            <DialogButton className="aa-secondary" onClick={() => c.current.press()}>{tk("diag.copy")}</DialogButton>
          </Btns>
        </Scroll>
      </ModalBody>
    </ModalRoot>
  );
}

export function DiagnosisRow() {
  const [phase, setPhase] = useState<Phase>("idle");
  const a = useRef<ReturnType<typeof asker>>(undefined as any);
  a.current ??= asker(preview, { phase: setPhase, show: (text) => {
    const v = view(text, tk, (n) => n.toLocaleString(locale));
    if (v) showModal(<DiagnosisModal v={v} text={text} />);
    return !!v;
  } }, (p) => withTimeout(p, WAIT_MS));
  const open = useQuickAccessVisible(); // (closed, the panel is still there: the dialog would open over the game)
  useEffect(() => { if (!open) return; a.current.back(); return () => a.current.gone(); }, [open]);
  return (
    <div className="aa-card aa-pane">
      <DialogButton className="aa-secondary" onClick={() => a.current.press()}>{tk(phase === "loading" ? "diag.loading" : "diag.open")}</DialogButton>
      <div className="aa-rs-small">{tk(phase === "failed" ? "diag.failed" : "diag.desc")}</div>
    </div>
  );
}
