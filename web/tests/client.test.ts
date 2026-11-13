import { describe, expect, it } from "vitest";
import type { Frame } from "../src/solver/session";
import { newModel } from "../src/solver/model";
import { SolverClient, type WorkerLike } from "../src/solverClient";
import type { ToWorker } from "../src/worker";

function fake() {
  const sent: ToWorker[] = [];
  const w: WorkerLike = { postMessage: (m) => void sent.push(m), onmessage: null, onerror: null, onmessageerror: null, terminate() {} };
  return { w, sent };
}
const shape = { X: new Float64Array(3), links: new Int32Array(0), chainNodes: {}, tension: new Float64Array(0), taut: [], junctions: [] };

describe("SolverClient failures", () => {
  it("a worker error event becomes an invalid frame that keeps the last shape", () => {
    const { w } = fake();
    const c = new SolverClient(() => w);
    const frames: Frame[] = [];
    c.onFrame((f) => frames.push(f));
    w.onmessage!({ data: { type: "frame", frame: { state: "converged", shape, status: null, checks: null } } } as never);
    w.onerror!({ message: "out of memory" });
    const last = frames[frames.length - 1];
    expect(last).toMatchObject({ state: "invalid", error: "out of memory", checks: null });
    expect(last.shape).toBe(shape);
  });
  it("a messageerror becomes an invalid frame", () => {
    const { w } = fake();
    const c = new SolverClient(() => w);
    const frames: Frame[] = [];
    c.onFrame((f) => frames.push(f));
    w.onmessageerror!({});
    expect(frames[0].state).toBe("invalid");
    expect(frames[0].shape).toBeNull();
  });
  it("setModel drops readiness at once with a settling frame, before the worker replies", () => {
    const { w, sent } = fake();
    const c = new SolverClient(() => w);
    const frames: Frame[] = [];
    c.onFrame((f) => frames.push(f));
    c.setModel(newModel());
    expect(frames.map((f) => f.state)).toEqual(["settling"]);
    expect(sent).toHaveLength(1);
  });
});
