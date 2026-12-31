# Baseplate & Foundation Interface Engineering Specification (ISO Standards)

**Project:** Gaudí-Inspired Bike Canopy (`Roof_A_CalmCrown`, 20.0 m × 10.0 m × 6.50 m apex)  
**Model:** [Barca Roof A Frame v2.SLDPRT](Barca%20Roof%20A%20Frame%20v2.SLDPRT)  
**Scope:** Structural rationale, manufacturable CHS tube sizing, base de-clustering, and concrete-interface baseplate specification for future FEM/FEA verification and fabrication.

---

## 1. Structural Hierarchy & Manufacturable CHS Tube Sizing

To decouple primary load paths from secondary ribs and eliminate multi-tube weld congestion at the six ground supports, the 17 primary arches are split into two standardized circular hollow section (CHS) tiers manufactured to **ISO 630-2** (structural steel **S355J2**, $f_y = 355\text{ MPa}$, $f_u = 470\text{ MPa}$) and **ISO 10799-1 / EN 10210** (hot-finished structural hollow sections):

| Tier | Members | Profile (BSI / ISO) | OD × Wall [mm] | Mass [kg/m] | Section Class | Structural Role |
|---|---|---|---|---|---|---|
| **Tier 1 — Primary Cross-Beams** | 2× 22.36 m diagonals (`Rank 1–2`) + 1× 10.00 m cross arch `C13` (`Rank 3`) | **`CHS193.7x8.0`** | `193.7 × 8.0` | `36.6` | Class 1 ($d_0/t_0 = 24.2 \le 50\varepsilon^2$) | Primary vault spine carrying 78.1 m² direct tributary area + crown transfer; **sole members landing on the 6 baseplates**. |
| **Tier 2 — Lifted Secondary Arches** | 6× 10.00 m perimeter arches (`Rank 4–5`) + 8× 5.50 m half-arches (`Rank 6–7`) | **`CHS114.3x5.0`** | `114.3 × 5.0` | `13.5` | Class 1 ($d_1/t_1 = 22.9 \le 50\varepsilon^2$) | Perimeter & vault-rib arches lifted onto the `CHS193.7` legs above the baseplates. |

### Cold 3-Roll Bending Manufacturability Check (`CHS193.7x8.0`)
- **Tightest bend radius in primary cross-beams:** `R_min = 2.995 m` (`2,995 mm`) at the crown arc of cross arch `C13`; the 22.36 m diagonals have `R_min = 11.062 m` (`11,062 mm`).
- **Bend-to-diameter ratio ($R_{\min} / d_0$):** `2,995 / 193.7 = 15.5 ≥ 15.0` — within standard **cold 3-roll pyramid bending** limits for structural CHS without mandrel or hot-induction bending (though 8.0 mm wall also resists ovalization well if induction-bent at `C13` crown).
- **Wall-thickness ratio ($d_0 / t_0$):** `193.7 / 8.0 = 24.2 ≤ 30` — prevents cross-sectional flattening/wrinkling during rolling without internal filler.
- *(Note: Stepping further up to `CHS219.1` drops $R_{\min}/d_0$ to `13.7 < 15`, approaching mandrel/hot-bending territory on `C13`; `CHS193.7x8.0` is the largest cold-rollable standard BSI size.)*

### Hollow-Section Joint Compatibility (**ISO 14346** / EN 1993-1-8 §7)
For circular hollow section brace-to-chord joints under **ISO 14346**:
- **Diameter ratio ($\beta = d_1 / d_0$):** `114.3 / 193.7 = 0.590` — optimal $0.2 \le \beta \le 1.0$ ratio, giving clean saddle wraps around the `193.7 mm` chord and avoiding narrow edge-grazing cuts.
- **Chord wall slenderness ($2\gamma = d_0 / t_0$):** `193.7 / 8.0 = 24.2` (validity range $10 \le 2\gamma \le 50$) — stiff 8.0 mm wall resists local shell plastification where lifted `CHS114.3` arches weld into the primary cross-beams.

---

## 2. Base De-Clustering Strategy

De-clustering lifts all secondary arch feet onto the single `CHS193.7x8.0` primary cross-beam leg above each foundation:
- **Ground / Baseplate Interface (`Y = 0.025 m` top of plate):** Only **one** `CHS193.7x8.0` leg lands on each baseplate (at the 4 corners `±5.0, ±10.0` via the 22.36 m diagonals, and at the 2 mid-sides `±5.0, 0.0` via `C13`).
- **Perimeter Side & End Arches (`Y = 0.350 m`):** Centerline lifted to `0.350 m` (`325 mm` above top of plate), leaving full wrench and weld access around the `350 × 350 mm` anchor bolt pattern.
- **Half-Arches (`Y = 0.600 m`):** Centerline lifted to `0.600 m` (`575 mm` above top of plate), staggering secondary welds vertically along the `CHS193.7` chord.

---

## 3. Design Actions & Foundation Reaction Estimates

Preliminary ULS reaction envelope for the `20.0 m × 10.0 m` (`~250 m²` surface area) canopy:
- **Permanent loads ($G_k$):** Primary steel frame + secondary framing + cladding/purlins (`~0.35 kN/m²`) $\approx 145\text{ kN}$ total.
- **Snow load ($S_k$, ISO 4355):** `0.75 kN/m²` ground snow $\times$ shape factor $\approx 150\text{ kN}$ vertical.
- **Wind load ($W_k$, ISO 4354):** `0.65 kN/m²` peak velocity pressure (downward/uplift + lateral drag).
- **Estimated ULS support reactions ($1.35 G + 1.5 S$):**
  - Axial compression along `~52°` inclined `CHS193.7` leg: $N_{Ed} \approx 125\text{ kN}$ (vertical $V_{Ed} \approx 98\text{ kN}$, horizontal arch thrust $H_{Ed} \approx 78\text{ kN}$).
  - Uplift / wind-reversal tension: $N_{t,Ed} \approx 35\text{ kN}$ (to be verified in FEM).

---

## 4. Baseplate Specification (`450 × 450 × 25 mm`, S355J2)

| Parameter | Specification | Governing Standard |
|---|---|---|
| **Plate Dimensions** | **`450 × 450 × 25 mm`** square plate | **ISO 7452** (hot-rolled steel plate tolerances) |
| **Plate Material** | **S355J2** ($f_y = 355\text{ MPa}$) | **ISO 630-2** |
| **Anchor Pattern** | **4× M20** on **`350 × 350 mm`** square pitch (`50 mm` edge distance) | **ISO 273** / **EN 1993-1-8 Table 3.3** ($e_1 = e_2 = 50\text{ mm} \ge 1.2 d_0 = 26.4\text{ mm}$) |
| **Bolt Clearance Holes** | **4× Ø22 mm** (normal/medium clearance series for M20) | **ISO 273** |
| **Anchor Bolts** | **4× M20 Property Class 8.8** ($f_{ub} = 800\text{ MPa}$), hot-dip galvanized (`≥ 50 µm`) or **A4-80** stainless | **ISO 898-1** / **ISO 10684** (HDG) / **ISO 3506-1** (stainless) |
| **Nuts & Washers** | **ISO 4032** hex nuts (Class 8) + **ISO 7089 / ISO 7090** hardened heavy washers | **ISO 4032**, **ISO 7089**, **ISO 7090** |
| **Concrete Plinth & Grout** | **C30/37** concrete plinth (`≥ 630 × 630 mm`) + **20–30 mm** non-shrink cementitious grout bed | **ISO 22965** (concrete), **EN 1993-1-8 §6.2.5** |
| **Tube-to-Plate Weld** | Full-circumference fillet weld, throat $a \ge 6\text{ mm}$ (or partial-penetration butt + fillet), Quality Level **B/C** | **ISO 5817**, **ISO 2553**, **ISO 15614-1** |

### Geometry & Capacity Checks
1. **Weld Footprint Clearance:**  
   The `193.7 mm` OD tube meets the plate at `~52°` from horizontal, forming an elliptical footprint of `193.7 mm` × `193.7 / sin(52°) ≈ 246 mm`. With a `350 × 350 mm` bolt pitch (`±175 mm`), the minimum clearance between the weld toe and the `Ø22 mm` hole edge is `~41 mm` (`> 25 mm` socket clearance for an M20 30 mm A/F wrench).
2. **Concrete Bearing Pressure (EN 1993-1-8 §6.2.5):**  
   For a `450 × 450 mm` plate ($A = 202{,}500\text{ mm}^2$) and design bearing strength $f_{jd} \approx 0.67 f_{cd} = 13.4\text{ MPa}$ (C30/37), uniform bearing capacity exceeds `2,700 kN` ($V_{Ed} / N_{Rd} < 0.04$). With a `25 mm` plate thickness, T-stub bending around the `CHS193.7` wall remains elastic with minimal prying.
3. **Anchor Shear & Tension Capacity (ISO 898-1 M20 8.8, $A_s = 245\text{ mm}^2$):**  
   - Tensile resistance per bolt: $F_{t,Rd} = \frac{0.9 f_{ub} A_s}{\gamma_{M2}} = 141.1\text{ kN}$ (`4×` = `564 kN` total vs `~35 kN` uplift).
   - Shear resistance per bolt (threaded): $F_{v,Rd} = \frac{0.6 f_{ub} A_s}{\gamma_{M2}} = 70.6\text{ kN}$ (`4×` = `282 kN` vs `~78 kN` arch thrust; use shear key or welded plate washers if zero slip is required under cyclic wind).
