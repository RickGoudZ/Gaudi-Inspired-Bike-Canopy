// No three import: unit-testable.
export type RGB = [number, number, number];

const GREY: RGB = [0.6, 0.6, 0.6];
const BLUE: RGB = [0.2, 0.4, 1];
const RED: RGB = [1, 0.2, 0.2];

/** Grey at zero tension, then a linear blue-to-red ramp reaching red at `max`. */
export function forceColor(t: number, max: number): RGB {
  if (!(t > 0)) return [...GREY];
  const u = max > 0 ? Math.min(t / max, 1) : 1;
  if (u >= 1) return [...RED];
  return [0, 1, 2].map((i) => BLUE[i] + (RED[i] - BLUE[i]) * u) as RGB;
}

export const TAUT_COLOR = "#d33";
