"""Inversion and the post-solve check summary (DESIGN 5.1, 5.3)."""
import numpy as np


def inverted(X):
    return X * np.array([1.0, 1.0, -1.0])


def run_checks(model, net, relaxer):
    settings, status = model["settings"], relaxer.status
    roof = inverted(relaxer.X)
    pillars = np.array([[p["x"], p["y"]] for p in model["pillars"]]).reshape(-1, 2)
    radius = settings["clearance"]["pillar_exclusion_radius"]
    offset = roof[:, None, :2] - pillars[None, :, :2]
    outside = (offset * offset).sum(axis=2).min(axis=1) > radius * radius if len(pillars) else np.ones(len(roof), bool)
    clearance = float(roof[outside, 2].min()) if outside.any() else None
    site = settings["site"]
    in_site = (roof[:, 0] >= -1e-9) & (roof[:, 0] <= site["x"] + 1e-9) & (roof[:, 1] >= -1e-9) & (roof[:, 1] <= site["y"] + 1e-9)

    # Anchored chains: the host moved, so slack on the solved shape differs from the requested one.
    solved_slack = {}
    for chain, ids, length in zip(relaxer.chain_names, net.chain_nodes.values(), relaxer.chain_length):
        chord = float(np.linalg.norm(relaxer.X[ids[-1]] - relaxer.X[ids[0]]))
        solved_slack[chain] = float(length) / chord if chord > 0 else float("inf")

    return {
        "converged": status.converged,
        "out_of_iterations": status.out_of_iterations,
        "iterations": status.iterations,
        "residual": status.residual,
        "residual_link_weights": status.residual_link_weights,
        "max_strain": status.max_strain,
        "taut_chains": status.taut,
        "min_clearance": clearance,
        "clearance_ok": clearance is None or clearance >= settings["clearance"]["min_height"],
        "outside_site_nodes": int((~in_site).sum()),
        "solved_slack": solved_slack,
        "warnings": [r["message"] for r in net.report if r["kind"] == "warning"],
    }
