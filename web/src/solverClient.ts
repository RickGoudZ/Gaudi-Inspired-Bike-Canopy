// Main-thread side of the solver worker.
import type { Frame, PillarPositions } from "./solver/session";
import type { Model } from "./solver/types";
import type { FromWorker, ToWorker } from "./worker";

export interface WorkerLike {
  postMessage(m: ToWorker): void;
  onmessage: ((e: MessageEvent<FromWorker>) => void) | null;
  terminate(): void;
}

export class SolverClient {
  private worker: WorkerLike;
  private listeners = new Set<(f: Frame) => void>();

  constructor(makeWorker: () => WorkerLike = () =>
    new Worker(new URL("./worker.ts", import.meta.url), { type: "module" }) as unknown as WorkerLike) {
    this.worker = makeWorker();
    this.worker.onmessage = (e) => {
      if (e.data.type === "frame") for (const cb of [...this.listeners]) cb(e.data.frame);
    };
  }

  setModel(m: Model): void {
    this.worker.postMessage({ type: "model", model: m });
  }

  beginDrag(): void {
    this.worker.postMessage({ type: "beginDrag" });
  }

  drag(p: PillarPositions): void {
    this.worker.postMessage({ type: "drag", pillars: p });
  }

  endDrag(m: Model): void {
    this.worker.postMessage({ type: "endDrag", model: m });
  }

  onFrame(cb: (f: Frame) => void): () => void {
    this.listeners.add(cb);
    return () => this.listeners.delete(cb);
  }

  dispose(): void {
    this.listeners.clear();
    this.worker.terminate();
  }
}
