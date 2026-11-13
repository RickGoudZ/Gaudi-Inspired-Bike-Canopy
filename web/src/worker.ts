// Module worker: owns a SolveSession, applies messages, loops tick() while the solve is running.
import { SolveSession } from "./solver/session";
import type { Frame, PillarPositions } from "./solver/session";
import type { Model } from "./solver/types";

export type ToWorker =
  | { type: "model"; model: Model }
  | { type: "beginDrag" }
  | { type: "drag"; pillars: PillarPositions }
  | { type: "endDrag"; model: Model };
export type FromWorker = { type: "frame"; frame: Frame };

const FRAME_INTERVAL_MS = 16;
const session = new SolveSession();
const queue: ToWorker[] = [];
let looping = false;
let lastPost = 0;
let lastState: string | null = null;

const ctx = self as unknown as {
  postMessage(m: FromWorker): void;
  onmessage: ((e: MessageEvent<ToWorker>) => void) | null;
};

function post(frame: Frame): void {
  lastPost = performance.now();
  lastState = frame.state;
  ctx.postMessage({ type: "frame", frame });
}

function drain(): void {
  let lastDrag: ToWorker | null = null;
  const flushDrag = (): void => {
    if (lastDrag && lastDrag.type === "drag") session.dragPillars(lastDrag.pillars);
    lastDrag = null;
  };
  for (const msg of queue.splice(0)) {
    if (msg.type === "drag") {
      lastDrag = msg; // only the latest drag of a run counts
      continue;
    }
    flushDrag();
    if (msg.type === "model") session.setModel(msg.model);
    else if (msg.type === "beginDrag") session.beginDrag();
    else if (msg.type === "endDrag") session.endDrag(msg.model);
  }
  flushDrag();
}

function loop(): void {
  looping = false;
  drain();
  const frame = session.tick(12);
  // A finished draft waits for endDrag; do not spin on it.
  const running = (frame.state === "settling" || frame.state === "verifying") && !(frame.draft && frame.status?.done);
  if (frame.state !== lastState || !running || performance.now() - lastPost >= FRAME_INTERVAL_MS) post(frame);
  if (running) schedule();
}

function schedule(): void {
  if (looping) return;
  looping = true;
  setTimeout(loop, 0);
}

ctx.onmessage = (e) => {
  queue.push(e.data);
  schedule();
};
