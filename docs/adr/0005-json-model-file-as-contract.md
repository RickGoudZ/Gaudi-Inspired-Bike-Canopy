# A versioned JSON model file is the contract between tools

The model (pillars, chains, slack ratios, point weights, junction opt-outs, link length and settings) is stored as a versioned JSON file. Blender saves and loads it, and a future browser tool for live drag-and-drop form-finding will read and write the same file. Tools never depend on each other's internals, only on this file.

**Status:** accepted

## Consequences
- The file holds only inputs. Derived data (nodes, links, junctions, solved shapes) is always recomputed and never stored as truth.
- A `version` field is mandatory. Changes to the format need a migration step, not silent reinterpretation.
- The solver is written as a plain dynamic-relaxation loop over arrays, so it can be ported to JavaScript with little effort.
- A `web/` folder is reserved in the repository; the browser tool itself is out of scope for now.
