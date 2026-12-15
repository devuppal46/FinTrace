import React, { useEffect, useId } from "react";
import { Modal, Button, Icon, Badge } from "../atom";
import { inr, fmtDate } from "../lib/format.js";

// Soft two-tone ring via WebAudio; returns stop(). Closed before the call's own
// AudioContext is created.
function startRing() {
  let ctx;
  try { ctx = new AudioContext(); } catch { return () => {}; }
  const out = ctx.createGain(); out.gain.value = 0.05; out.connect(ctx.destination);
  let alive = true;
  const burst = (t0) => {
    [0, 0.42].forEach((off) => {
      [660, 880].forEach((f) => {
        const o = ctx.createOscillator(), g = ctx.createGain();
        o.frequency.value = f; o.type = "sine";
        g.gain.setValueAtTime(0, t0 + off);
        g.gain.linearRampToValueAtTime(1, t0 + off + 0.03);
        g.gain.setValueAtTime(1, t0 + off + 0.3);
        g.gain.linearRampToValueAtTime(0, t0 + off + 0.36);
        o.connect(g); g.connect(out);
        o.start(t0 + off); o.stop(t0 + off + 0.4);
      });
    });
  };
  const loop = () => { if (!alive) return; burst(ctx.currentTime + 0.05); };
  loop();
  const iv = setInterval(loop, 2600);
  return () => { alive = false; clearInterval(iv); try { ctx.close(); } catch {} };
}

export default function IncomingCall({ data, onAccept, onDecline }) {
  const open = !!data;
  const titleId = useId();
  useEffect(() => {
    if (!open) return;
    const stop = startRing();
    return stop;
  }, [open]);

  const due = data?.due;
  return (
    <Modal open={open} onClose={onDecline} labelledBy={titleId}>
      {open && (
        <div className="pd-call">
          <header className="pd-call__header">
            <span className="pd-call__icon"><Icon name="phone" size={21} /></span>
            <div className="pd-call__caller">
              <div className="pd-call__label" id={titleId}>Incoming call</div>
              <h2 className="pd-call__name">FinTrace</h2>
            </div>
            {data.simulated && <Badge tone="ochre">Simulated</Badge>}
          </header>

          {due && (
            <div className="pd-call__info">
              <div className="pd-call__due">
                <span className="pd-call__due-title">{due.title}</span>
                {due.due_date && <time className="pd-call__due-date" dateTime={due.due_date}>Due {fmtDate(due.due_date, { year: false })}</time>}
              </div>
              <div className="pd-call__amt">{inr(due.amount)}</div>
            </div>
          )}

          <div className="pd-call__actions">
            <Button className="pd-call__btn pd-call__btn--decline" onClick={onDecline}>
              <Icon name="x" size={17} /> Decline
            </Button>
            <Button className="pd-call__btn pd-call__btn--accept" onClick={onAccept}>
              <Icon name="phone" size={17} /> Accept
            </Button>
          </div>
        </div>
      )}
    </Modal>
  );
}
