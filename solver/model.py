"""The model file: a validated plain dict that mirrors the JSON exactly (ADR 0005)."""
import json
import math

FORMAT = "gaudi-chains"
VERSION = 1


class ModelError(ValueError):
    pass


def default_settings():
    return {
        "link_length": 0.25,
        "strain_tolerance": 1e-4,
        "residual_tolerance": 1e-6,
        "max_iterations": 200000,
        "site": {"x": 14.0, "y": 40.0},
        "clearance": {"min_height": 2.5, "pillar_exclusion_radius": 1.0},
    }


def new_model():
    return {
        "format": FORMAT,
        "version": VERSION,
        "settings": default_settings(),
        "pillars": [],
        "chains": [],
        "point_weights": [],
        "junction_optouts": [],
    }


def dumps(model):
    return json.dumps(model, indent=2) + "\n"


def loads(text):
    try:
        model = json.loads(text)
    except json.JSONDecodeError as e:
        raise ModelError(f"Not valid JSON: {e}") from e
    validate(model)
    return model


def load(path):
    with open(path, encoding="utf-8") as f:
        return loads(f.read())


def save(model, path):
    validate(model)
    text = dumps(model)
    with open(path, "w", encoding="utf-8", newline="\n") as f:
        f.write(text)


def _number(value, label, minimum=None, exclusive=False):
    if isinstance(value, bool) or not isinstance(value, (int, float)) or not math.isfinite(value):
        raise ModelError(f"{label} must be a finite number, got {value!r}")
    if minimum is not None and (value <= minimum if exclusive else value < minimum):
        raise ModelError(f"{label} must be {'>' if exclusive else '>='} {minimum}, got {value!r}")


def _at(value, label):
    _number(value, label)
    if not 0 <= value <= 1:
        raise ModelError(f"{label} must be within [0, 1], got {value!r}")


def _unique_ids(items, kind):
    if not isinstance(items, list):
        raise ModelError(f"{kind} must be a list")
    seen = set()
    for item in items:
        if not isinstance(item, dict) or not isinstance(item.get("id"), str) or not item["id"]:
            raise ModelError(f"Every entry in {kind} needs a text id: {item!r}")
        if item["id"] in seen:
            raise ModelError(f"Duplicate id {item['id']!r} in {kind}")
        seen.add(item["id"])
    return seen


def chain_order(model):
    """Chains with every host before the chains anchored on it. Rejects cycles."""
    chains = {c["id"]: c for c in model["chains"]}
    order, state = [], {}

    def visit(cid, path):
        if state.get(cid) == "done":
            return
        if state.get(cid) == "visiting":
            raise ModelError("Cyclic anchoring: " + " -> ".join(path + [cid]))
        state[cid] = "visiting"
        for end in ("start", "end"):
            host = chains[cid][end].get("chain")
            if host:
                visit(host, path + [cid])
        state[cid] = "done"
        order.append(chains[cid])

    for cid in chains:
        visit(cid, [])
    return order


def _validate_anchor(anchor, chain_id, end, pillar_ids, chain_ids):
    label = f"Chain {chain_id!r} {end}"
    if not isinstance(anchor, dict) or ("pillar" in anchor) == ("chain" in anchor):
        raise ModelError(f"{label} must name either a pillar or a chain")
    if "pillar" in anchor:
        if anchor["pillar"] not in pillar_ids:
            raise ModelError(f"{label} references unknown pillar {anchor['pillar']!r}")
    else:
        if anchor["chain"] not in chain_ids:
            raise ModelError(f"{label} references unknown chain {anchor['chain']!r}")
        _at(anchor.get("at"), f"{label} 'at'")


def _validate_settings(settings):
    if not isinstance(settings, dict):
        raise ModelError("settings must be an object")
    try:
        _number(settings["link_length"], "link_length", 0, exclusive=True)
        _number(settings["strain_tolerance"], "strain_tolerance", 0, exclusive=True)
        _number(settings["residual_tolerance"], "residual_tolerance", 0, exclusive=True)
        _number(settings["max_iterations"], "max_iterations", 1)
        _number(settings["site"]["x"], "site x", 0, exclusive=True)
        _number(settings["site"]["y"], "site y", 0, exclusive=True)
        _number(settings["clearance"]["min_height"], "clearance min_height")
        _number(settings["clearance"]["pillar_exclusion_radius"], "pillar_exclusion_radius", 0)
        grading = settings.get("grading")
        if grading is not None:  # optional (ADR 0008): graded link lengths
            _number(grading["min"], "grading min", 0, exclusive=True)
            _number(grading["max"], "grading max", grading["min"])
            _number(grading["spread"], "grading spread", 0, exclusive=True)
            if grading["spread"] > 1 or not isinstance(grading["short_ends"], bool):
                raise ModelError("grading spread must be in (0, 1] and short_ends true or false")
    except (KeyError, TypeError) as e:
        raise ModelError(f"settings is missing {e}") from e


def validate(model):
    if not isinstance(model, dict) or model.get("format") != FORMAT:
        raise ModelError(f"Not a {FORMAT} model file")
    if "version" not in model:
        raise ModelError("The model file has no version")
    if model["version"] != VERSION:
        raise ModelError(f"Unsupported model version {model['version']!r}; this tool reads version {VERSION}")
    for key in ("settings", "pillars", "chains", "point_weights", "junction_optouts"):
        if key not in model:
            raise ModelError(f"The model file is missing {key!r}")

    _validate_settings(model["settings"])
    pillar_ids = _unique_ids(model["pillars"], "pillars")
    chain_ids = _unique_ids(model["chains"], "chains")
    _unique_ids(model["point_weights"], "point_weights")

    for p in model["pillars"]:
        for axis in "xyz":
            _number(p.get(axis), f"Pillar {p['id']!r} {axis}")
    for c in model["chains"]:
        _number(c.get("slack_ratio"), f"Chain {c['id']!r} slack_ratio", 1.0)
        if "peak_height" in c:  # optional (ADR 0007): solve adjusts slack_ratio to reach this world Z
            _number(c["peak_height"], f"Chain {c['id']!r} peak_height")
        if c.get("flat") and not ("pillar" in c.get("start", {}) and "pillar" in c.get("end", {})):
            raise ModelError(f"Chain {c['id']!r} can only be flat between two pillars")
        if "flat" in c and not isinstance(c["flat"], bool):
            raise ModelError(f"Chain {c['id']!r} flat must be true or false")
        if "rise" in c:  # optional (ADR 0008): height square to the chord, in its vertical plane
            _number(c["rise"], f"Chain {c['id']!r} rise", 0)
        if "group" in c and not (isinstance(c["group"], str) and c["group"]):
            raise ModelError(f"Chain {c['id']!r} group must be a non-empty name")
        _validate_anchor(c.get("start"), c["id"], "start", pillar_ids, chain_ids)
        _validate_anchor(c.get("end"), c["id"], "end", pillar_ids, chain_ids)
    for w in model["point_weights"]:
        if w.get("chain") not in chain_ids:
            raise ModelError(f"Weight {w['id']!r} references unknown chain {w.get('chain')!r}")
        _at(w.get("at"), f"Weight {w['id']!r} 'at'")
        _number(w.get("magnitude"), f"Weight {w['id']!r} magnitude", 0)
    if not isinstance(model["junction_optouts"], list):
        raise ModelError("junction_optouts must be a list")
    for o in model["junction_optouts"]:
        names = o.get("chains") if isinstance(o, dict) else None
        if not isinstance(names, list) or len(names) != 2 or not set(names) <= chain_ids:
            raise ModelError(f"Junction opt-out must name two known chains: {o!r}")

    # Also rejects cycles, so anchor positions below are well defined.
    positions = {}
    pillars = {p["id"]: (p["x"], p["y"], p["z"]) for p in model["pillars"]}

    def anchor_position(anchor):
        if "pillar" in anchor:
            return pillars[anchor["pillar"]]
        a, b = positions[anchor["chain"]]
        return tuple(p + anchor["at"] * (q - p) for p, q in zip(a, b))

    for c in chain_order(model):
        a, b = anchor_position(c["start"]), anchor_position(c["end"])
        if math.dist(a, b) < 1e-9:
            raise ModelError(f"Chain {c['id']!r} has coinciding anchors")
        positions[c["id"]] = (a, b)
