export type Anchor = { pillar: string } | { chain: string; at: number };

export interface Pillar { id: string; x: number; y: number; z: number }
export interface Chain { id: string; start: Anchor; end: Anchor; slack_ratio: number }
export interface PointWeight { id: string; chain: string; at: number; magnitude: number }

export interface Settings {
  link_length: number;
  strain_tolerance: number;
  residual_tolerance: number;
  max_iterations: number;
  site: { x: number; y: number };
  clearance: { min_height: number; pillar_exclusion_radius: number };
}

export interface Model {
  format: "gaudi-chains";
  version: 1;
  settings: Settings;
  pillars: Pillar[];
  chains: Chain[];
  point_weights: PointWeight[];
  junction_optouts: { chains: [string, string] }[];
}

export interface Shape {
  /** N*3, inverted (roof) frame */
  X: Float64Array;
  /** M*2 */
  links: Int32Array;
  chainNodes: Record<string, Int32Array>;
  /** M */
  tension: Float64Array;
  taut: string[];
  /** filled from the discretise report */
  junctions: { node: number; pairs: [string, string][] }[];
}
