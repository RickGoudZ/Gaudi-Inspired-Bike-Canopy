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
let lastShape: Frame["shape"] = null;

const ctx = self as unknown as {
  postMessage(m: FromWorker): void;
  onmessage: ((e: MessageEvent<ToWorker>) => void) | null;
};

function post(frame: Frame): void {
  lastPost = performance.now();
  lastState = frame.state;
  if (frame.shape) lastShape = frame.shape;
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

/** Any failure (not only ModelError) ends up as an invalid frame; the last shape stays visible but is not exportable. */
function fail(e: unknown): void {
  post({ state: "invalid", shape: lastShape, status: null, checks: null, error: e instanceof Error ? e.message : String(e) });
}

function loop(): void {
  looping = false;
  let frame: Frame;
  try {
    drain();
    frame = session.tick(12);
  } catch (e) {
    fail(e);
    return;
  }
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
  try {
    queue.push(e.data);
    schedule();
  } catch (err) {
    fail(err);
  }
};
