import { dumps, loads, newModel } from "../solver/model";
import type { Model } from "../solver/types";

export const STORAGE_KEY = "gaudi-builder.model";

export interface StorageLike {
  getItem(key: string): string | null;
  setItem(key: string, value: string): void;
}

export function autosave(m: Model, storage?: StorageLike): void {
  try {
    (storage ?? globalThis.localStorage).setItem(STORAGE_KEY, dumps(m));
  } catch {
    // storage full, blocked or missing: autosave is best effort
  }
}

export function restore(storage?: StorageLike): Model {
  try {
    const text = (storage ?? globalThis.localStorage).getItem(STORAGE_KEY);
    if (text) return loads(text);
  } catch {
    // corrupt, invalid or unreadable: start empty
  }
  return newModel();
}
