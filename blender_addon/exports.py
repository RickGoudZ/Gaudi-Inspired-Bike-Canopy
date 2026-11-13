"""Result files (DESIGN 7). No bpy, so they can be checked from a terminal."""
import csv
import json


def write_obj(path, net, roof):
    with open(path, "w", encoding="utf-8", newline="\n") as f:
        f.write("# Gaudi Chains inverted shape: one polyline per chain, z up\n")
        for x, y, z in roof:
            f.write(f"v {x:.6f} {y:.6f} {z:.6f}\n")
        for chain, ids in net.chain_nodes.items():
            f.write(f"o {chain}\nl " + " ".join(str(i + 1) for i in ids) + "\n")


def write_csv(path, net, roof):
    """Writes <stem>_nodes.csv and <stem>_links.csv; returns both paths."""
    stem = str(path)[:-4] if str(path).lower().endswith(".csv") else str(path)
    nodes_path, links_path = f"{stem}_nodes.csv", f"{stem}_links.csv"
    with open(nodes_path, "w", encoding="utf-8", newline="") as f:
        out = csv.writer(f)
        out.writerow(["node", "x", "y", "z", "fixed", "chains"])
        for i, (p, owners) in enumerate(zip(roof, net.node_owner)):
            out.writerow([i, *(f"{v:.6f}" for v in p), int(net.fixed[i]), " ".join(c for c, _ in owners)])
    with open(links_path, "w", encoding="utf-8", newline="") as f:
        out = csv.writer(f)
        out.writerow(["link", "node_a", "node_b", "chain"])
        for k, ((a, b), chain) in enumerate(zip(net.links, net.link_owner)):
            out.writerow([k, int(a), int(b), chain])
    return nodes_path, links_path


def write_json(path, net, roof):
    data = {
        "nodes": [{"x": float(x), "y": float(y), "z": float(z), "fixed": bool(fixed),
                   "chains": [c for c, _ in owners]}
                  for (x, y, z), fixed, owners in zip(roof, net.fixed, net.node_owner)],
        "links": [{"a": int(a), "b": int(b), "chain": chain} for (a, b), chain in zip(net.links, net.link_owner)],
    }
    with open(path, "w", encoding="utf-8", newline="\n") as f:
        json.dump(data, f, indent=1)
