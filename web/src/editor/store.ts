import { dumps, loads, newModel, validate } from "../solver/model";
import type { Model } from "../solver/types";
import { applyCommand, type Command } from "./commands";
import { nextId, type IdPrefix } from "./ids";

export const UNDO_CAP = 200;

function deepFreeze<T>(o: T): T {
  if (typeof o === "object" && o !== null && !Object.isFrozen(o)) {
    Object.freeze(o);
    for (const v of Object.values(o)) deepFreeze(v);
  }
  return o;
}

export class Store {
  model: Model = deepFreeze(newModel());
  selection: string[] = [];
  error: string | null = null;

  private undoStack: Model[] = [];
  private redoStack: Model[] = [];
  private gesture: Model | null = null;
  private listeners = new Set<(m: Model) => void>();

  subscribe(fn: (m: Model) => void): () => void {
    this.listeners.add(fn);
    return () => void this.listeners.delete(fn);
  }

  private notify(): void {
    for (const fn of [...this.listeners]) fn(this.model);
  }

  private newId = (prefix: IdPrefix): string => {
    const all = [this.model, ...this.undoStack, ...this.redoStack];
    if (this.gesture) all.push(this.gesture);
    return nextId(prefix, all);
  };

  private pushUndo(snapshot: Model): void {
    this.undoStack.push(snapshot);
    if (this.undoStack.length > UNDO_CAP) this.undoStack.shift();
    this.redoStack = [];
  }

  private pruneSelection(): void {
    const ids = new Set([
      ...this.model.pillars.map((p) => p.id),
      ...this.model.chains.map((c) => c.id),
      ...this.model.point_weights.map((w) => w.id),
    ]);
    this.selection = this.selection.filter((id) => ids.has(id));
  }

  /** Replace the model; one undo step unless inside a gesture. */
  private commit(next: Model): void {
    if (!this.gesture) this.pushUndo(this.model);
    this.model = deepFreeze(next);
    this.error = null;
    this.pruneSelection();
    this.notify();
  }

  apply(cmd: Command): boolean {
    const next = structuredClone(this.model);
    try {
      applyCommand(next, cmd, this.newId);
      validate(next);
    } catch (e) {
      this.error = e instanceof Error ? e.message : String(e);
      this.notify(); // model unchanged, but the banner must show the message
      return false;
    }
    this.commit(next);
    return true;
  }

  /** Show (or clear) a message in the error banner. */
  setError(msg: string | null): void {
    this.error = msg;
    this.notify();
  }

  /** Change the selection without an undo entry. */
  select(ids: string[]): void {
    this.selection = [...ids];
    this.pruneSelection();
    this.notify();
  }

  beginGesture(): void {
    this.gesture = this.model; // committed models are frozen, so no copy is needed
  }

  endGesture(): void {
    const start = this.gesture;
    this.gesture = null;
    if (start && JSON.stringify(start) !== JSON.stringify(this.model)) this.pushUndo(start);
  }

  undo(): void {
    this.endGesture();
    const prev = this.undoStack.pop();
    if (!prev) return;
    this.redoStack.push(this.model);
    this.model = prev;
    this.error = null;
    this.pruneSelection();
    this.notify();
  }

  redo(): void {
    this.endGesture();
    const next = this.redoStack.pop();
    if (!next) return;
    this.undoStack.push(this.model);
    this.model = next;
    this.error = null;
    this.pruneSelection();
    this.notify();
  }

  open(text: string): boolean {
    this.endGesture();
    let loaded: Model;
    try {
      loaded = loads(text);
    } catch (e) {
      this.error = e instanceof Error ? e.message : String(e);
      this.notify();
      return false;
    }
    this.model = deepFreeze(loaded);
    this.undoStack = [];
    this.redoStack = [];
    this.gesture = null;
    this.error = null;
    this.pruneSelection();
    this.notify();
    return true;
  }

  save(): string {
    return dumps(this.model);
  }

  newModel(): void {
    this.endGesture();
    this.commit(newModel());
  }
}
