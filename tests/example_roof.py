"""A 14 x 40 m roof: two rows of pillars, arches across, ribs along, plus a diagonal net bay."""
from solver.model import new_model


def example_roof(bays=8):
    model = new_model()
    pitch = 40.0 / bays
    pillars, chains = model["pillars"], model["chains"]
    for b in range(bays + 1):
        y = b * pitch
        pillars.append({"id": f"W{b}", "x": 1.0, "y": y, "z": 0.0})
        pillars.append({"id": f"E{b}", "x": 13.0, "y": y, "z": 0.0})
        chains.append({"id": f"A{b}", "start": {"pillar": f"W{b}"}, "end": {"pillar": f"E{b}"}, "slack_ratio": 1.25})
    # Ribs between neighbouring arches: they load the arch crowns, and bay diagonals cross in plan.
    for b in range(bays):
        chains.append({"id": f"R{b}", "start": {"chain": f"A{b}", "at": 0.5}, "end": {"chain": f"A{b + 1}", "at": 0.5},
                       "slack_ratio": 1.03})
        chains.append({"id": f"D{b}a", "start": {"pillar": f"W{b}"}, "end": {"pillar": f"E{b + 1}"}, "slack_ratio": 1.2})
        chains.append({"id": f"D{b}b", "start": {"pillar": f"E{b}"}, "end": {"pillar": f"W{b + 1}"}, "slack_ratio": 1.2})
    return model
