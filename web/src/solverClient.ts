// Main-thread side of the solver worker.
import type { Frame, PillarPositions } from "./solver/session";
import type { Model } from "./solver/types";
import type { FromWorker, ToWorker } from "./worker";

export interface WorkerLike {
  postMessage(m: ToWorker): void;
  onmessage: ((e: MessageEvent<FromWorker>) => void) | null;
  onerror?: ((e: { message?: string }) => void) | null;
  onmessageerror?: ((e: unknown) => void) | null;
  terminate(): void;
}

export class SolverClient {
  private worker: WorkerLike;
  private listeners = new Set<(f: Frame) => void>();
  private last: Frame | null = null;

  constructor(makeWorker: () => WorkerLike = () =>
    new Worker(new URL("./worker.ts", import.meta.url), { type: "module" }) as unknown as WorkerLike) {
    this.worker = makeWorker();
    this.worker.onmessage = (e) => {
      if (e.data.type === "frame") this.emit(e.data.frame);
    };
    this.worker.onerror = (e) => this.fail(e?.message || "The solver stopped unexpectedly");
    this.worker.onmessageerror = () => this.fail("The solver sent a message that could not be read");
  }

  private emit(f: Frame): void {
    this.last = f;
    for (const cb of [...this.listeners]) cb(f);
  }

  private fail(error: string): void {
    this.emit({ state: "invalid", shape: this.last?.shape ?? null, status: null, checks: null, error });
  }

  /** Readiness drops at once, before the worker replies, so Export disables straight away. */
  private settling(): void {
    this.emit({ state: "settling", shape: this.last?.shape ?? null, status: null, checks: this.last?.checks ?? null });
  }

  setModel(m: Model): void {
    this.settling();
    this.worker.postMessage({ type: "model", model: m });
  }

  beginDrag(): void {
    this.worker.postMessage({ type: "beginDrag" });
  }

  drag(p: PillarPositions): void {
    this.worker.postMessage({ type: "drag", pillars: p });
  }

  endDrag(m: Model): void {
    this.settling();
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
