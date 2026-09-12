# Part selection: pump head, motor, sensor and consumables

Documentary half of plan Task 1. Resolves spec §14's three unknowns (pump head, motor, and
the still-provisional MOSFET behind §5.3's compensation value) against primary sources, per
`CLAUDE.md`'s "open that repository's own documents" rule extended to vendors, and
`wl-shook/docs/lessons-for-future-projects.md` §2 ("go to the vendor's own fabrication
output, not their drawings").

**Ordering, quoting, stock and lead time are explicitly out of scope here.** So is the
SONOTEC quote, already in flight with a human (Task 1 Step 2's own instruction). Where a
choice is genuinely price/lead-time/single-source-risk, this document presents options and
their tradeoffs rather than picking one — per this task's scope ruling.

Consumed by: Task 8 Step 2b (MOSFET C_iss/C_rss for the SPICE re-sweep), Task 11 (BOM lock
and pre-layout design review — specifically its checklist rows "does one revolution actually
give 50 µL" and "did τ = L/R pass, and if not has the dose moved to 300 ms").

---

## 1. The headline finding, stated first

**Spec §5's two motor constraints do not both hold off the shelf, and — this is the part
that goes further than §14 anticipated — the documented fallback does not rescue it either,
at the target 0.67 A/phase.**

Every NEMA-11 bipolar stepper I could locate and verify against its own datasheet has
τ = L/R above the nominal 0.33 ms ceiling. That much §14 already flagged as possible. What
this research adds: lengthening the dose to ~300 ms (relaxing the ceiling to 0.5 ms, per the
spec's own fallback arithmetic) **still doesn't clear it** for any 0.67 A-class winding I
could verify. The one candidate that clears the relaxed ceiling does it at 1.3 A/phase — not
0.67 A — which is a different power budget, not a drop-in substitution. Full working in §3.

The pump-head geometry constraint, by contrast, **is** satisfiable off the shelf — a
currently-sold pumphead states 0.05 mL/rev (50 µL) at 1.0 mm ID directly in its own
documentation. Full working in §2.

So the two constraints fail independently, not because no product can satisfy both at once,
but because the motor half fails on its own regardless of which pump head it drives.

---

## 2. Pump head — geometry constraint (spec §5.2)

**Requirement:** one full revolution = 50 µL, for a ~20 mm rotor, implying 1.0 mm tube ID
(spec's own derivation, confirmed independently in §2.1 below).

### 2.1 Verified: Watson-Marlow 400/N-series pumphead (formerly catalogued as 400/D)

**This is the strongest primary-source match found, and it is not one of the brief's three
named candidate vendors (Kamoer, Runze Fluid, Lefoo).** It is recorded because it directly
answers Task 11's checklist question ("does one revolution actually give 50 µL?") with a
vendor's own number, and because it establishes that the geometry constraint is solvable at
all before the cheaper-vendor search (§2.2–§2.3) is judged against it.

| Item | Value | Source |
|---|---|---|
| Vendor's own stated volume/rev at 1.0 mm ID | **0.05 mL/rev = 50 µL/rev — exact match** | Watson-Marlow Bredel, *OEM: Peristaltic Pumps for Engineers* brochure, p.4, "400/D" performance table: "Tube ID 0.5 / **1.0** / 2.0 / 3.0mm — ml/rev 0.013 / **0.05** / 0.18 / 0.33" |
| Drive options | AC, DC, BLDC, **stepper motor** | Same source, same page |
| Pumphead dimensions | 70 mm × 65 mm | Same source |
| Tube ID range | 0.5–3.0 mm, four sizes | Same source |
| Rollers | Four-roller pumphead | Same source |
| Current successor line, confirmed still sold | **400/N series**, tube IDs "0.5, 1, 2, 3 mm" | `wmfts.com/en-us/prod-oem/watson-marlow-pumps/pumpheads/400m-and-n-series-pumpheads/` — fetched live, not archival |
| "Pumphead only" is a standing OEM option | Listed under "Customisation Examples" | Same brochure, p.1 ("Our approach") |

**Document identity.** The brochure (`wmfts.com/en/resources/search-documents/brochures/en/b-oem-overview-en/`)
is a genuine Watson-Marlow Bredel PDF, print-code `H802O5` in the margin, dated 2005 in its
own page-imprint stamps ("7999_OEM_UK_2005"). **This is an old document — flagged, not
hidden.** It is not cited alone: the live `wmfts.com` product page for "400/M and N series
pumpheads," fetched today, confirms the 400/N variant (0.5/1/2/3 mm ID, the same four sizes)
is **currently sold, not discontinued**. The 2005 figure and the current listing agree on
every dimension I could re-check live; only the per-tube-size mL/rev table itself is not
reproduced on the current page (a limitation of what the live page happened to render for a
non-interactive fetch, not a contradiction).

**Independent corroboration of the geometry (not a second source for the 50 µL figure — a
sanity check on the physics behind it).** 50 µL at 1.0 mm ID implies a swept length of
50 mm³ ÷ (π·0.5²) mm² ≈ 63.7 mm per revolution — a rotor circumference matching a ~20.3 mm
diameter rotor. That is the same rotor size the design spec assumes (§5.2). This is
arithmetic on the vendor's own number, not a separate measurement — recorded so a later
reader can see the geometry is self-consistent, not just asserted.

**What would invalidate this:** the pumphead's shaft/mounting interface not accepting a
generic NEMA-11 motor (Watson-Marlow's own small pumpheads typically expect their own motor
bracket) — this needs a vendor conversation before ordering, since "pumphead only" being
offered as a customisation doesn't guarantee a bare NEMA-11-compatible shaft stub without
asking. Also: this is a premium instrument brand — see §7 for the budget consequence.

### 2.2 Checked and disqualified: Kamoer NKP series (1.0 mm ID tube, wrong motor class)

Kamoer's own product manual (`Product Manual — Kamoer Fluid Tech (Shanghai) Co., Ltd.`,
Edition A/8, dated 2022-03-03, `www.kamoer.com`, PDF retrieved directly) states a "04#" tube
option at **1.0 mm × 3.0 mm (ID × OD)**, material "PharMed® BPT (B)" or silicone (S) — an
exact ID match for the geometry constraint.

**Disqualified anyway: every NKP motor code (`DA`/`DC`/`DE`) is a DC brushed motor** ("24V DC
brushed motor," "12V DC brushed motor," "6V DC brushed motor" — manual §3.1). The design's
whole drive architecture (§5, §4.2) is a bipolar 2-phase stepper driven by linear
constant-current sources per phase, with dose size fixed by counting steps. A DC brushed
motor has no phases to drive this way and no open-loop step-count-equals-angle property —
it is not a substitutable part for this design regardless of its tube-size match. Recorded
so a later reader searching Kamoer's catalog for "1.0 mm ID" doesn't re-discover this dead
end.

### 2.3 Found but not resolvable from here: Kamoer/Runze Fluid/Lefoo stepper-driven heads

The brief names Kamoer, Runze Fluid and Lefoo as candidate OEM vendors. All three do sell
**stepper**-driven peristaltic heads (unlike §2.2's NKP line), and I could confirm their
existence, but **could not pull a vendor-stated µL/rev figure for any of them** within this
session's reach:

| Vendor | Product found | What blocked verification |
|---|---|---|
| Kamoer | KPMP10 ("micro flow stepper motor peristaltic pump") | Product/technical-parameter pages are JavaScript-rendered; only "flow range 0.001–5.9 mL/min at 100 rpm" surfaced, and **dividing that by rpm to get mL/rev would be exactly the computed estimate this task was told not to substitute for a vendor figure** — so it is reported here as unusable, not silently computed |
| Kamoer | KCM, KPST, EPST300 (all stepper-driven) | Same JS-rendering limitation; no tube-size-vs-flow table retrieved |
| Runze Fluid | "OEM Peristaltic Pump Head" product line (YZ1515X/YZ2515X); own page states "NEMA 23 or 57 stepper motors are able to be mounted into the pump head" | Confirms Runze sells head-only products, but this specific line is sized for NEMA 23/57, not NEMA-11 — no smaller variant's datasheet located |
| Lefoo | LFP101/ST, LFP302/ST, LFP601ST, LFP104 (all stepper or DC) | Only flow-range marketing figures (e.g. "1–260 mL/min") found; no tube-size/rev table or datasheet PDF located |

**This is a genuine search-depth limit, not a finding that these vendors lack a matching
product.** All three plausibly have something in the right size class; a human with direct
vendor contact (email, WeChat/Alibaba storefront, or a distributor account) would very likely
get a datasheet or a direct answer in one exchange, where automated retrieval hit a
JavaScript wall. Recorded so Task 11 doesn't treat "not found by this agent" as "does not
exist."

### 2.4 Framing for the human decision

Not picking one, per the scope ruling — the tradeoff is genuinely price/lead-time/vendor-risk:

- **Watson-Marlow 400/N-class**: verified geometry, verified currency, unverified NEMA-11
  shaft compatibility, premium price bracket (see §7 — likely well above the €60–120 line
  item spec §13 budgets for pump head **and** motor combined).
- **Kamoer/Runze Fluid/Lefoo stepper heads**: plausible fit, matches the brief's own named
  vendors and the budget class, but needs a direct vendor datasheet request before the
  50 µL/rev claim can be written down as verified rather than assumed.

---

## 3. Motor — electrical constraint (spec §5.1)

**Requirement:** bipolar stepper, ~0.67 A/phase, ~2.6 Ω/phase, τ = L/R ≤ ⅓ of the step period
(≤ 0.33 ms nominal at 1000 steps/s; ≤ 0.5 ms under the documented 300 ms-dose fallback).

### 3.1 Fully verified: Same Sky (formerly CUI Devices) / Lin Engineering NEMA11-AMT112S family

**Source:** Same Sky, *Series: NEMA11-AMT112S, Description: Stepper Servo Motor*, dated
2024-09-12 on the sheet's own header, revision history table showing rev 1.03 ("CUI Devices
rebranded to Same Sky," 2024-09-12). Retrieved directly from
`www.cuidevices.com/product/resource/nema11-amt112s.pdf` (the manufacturer's own domain, not
a distributor mirror). This datasheet covers a motor + capacitive encoder combo (the encoder
half is out of scope for Task 1 — Task 9 owns encoder selection — but the bare stepper specs
below are exactly what §5.1 asks for).

| Model | Current/phase (A) | R/phase (Ω, typ ±10%) | L/phase (mH, typ ±20%) | **τ = L/R (ms)** | vs. nominal ≤0.33 ms | vs. fallback ≤0.5 ms |
|---|---|---|---|---|---|---|
| NEMA11-13-01D-AMT112S | 0.67 | 5.6 | 3.08 | **0.550** | fails (+67%) | fails (+10%) |
| NEMA11-18-01D-AMT112S | 0.67 | 7.1 | 4.79 | **0.675** | fails | fails |
| NEMA11-18-02D-AMT112S | **1.3** | 1.3 | 0.63 | **0.485** | fails | **passes** |
| NEMA11-20-01D-AMT112S | 0.67 | 8.6 | 6.16 | **0.716** | fails | fails |
| NEMA11-20-02D-AMT112S | 1.3 | 1.9 | 1.46 | **0.768** | fails | fails |

All five variants, all directly off the datasheet's page-1 model table. **None of the four
0.67 A/phase variants clears even the relaxed 0.5 ms fallback threshold.** The single variant
that clears it (NEMA11-18-02D) does so at 1.3 A/phase — roughly double the target current,
which changes I·R drop, pass-device dissipation (§5's power table) and the sense-resistor/
setpoint design, not just a DIP-switch-level substitution.

**Confidence: High.** Read directly from the vendor's own PDF (`sameskydevices.com`), model
table on page 1, cross-checked against the same document's page-3 "Stepper Motor
Specifications" section (which points back to the same table) and page-4 torque curves
(each curve individually captioned with the matching current, confirming the table isn't a
transcription artifact).

**What would invalidate this:** a winding variant of this same physical motor family not in
this datasheet (Lin Engineering, named as the underlying motor OEM on every torque-curve
caption, sells many custom windings direct that don't appear under the Same Sky part
numbers) — a direct request to Lin Engineering for a lower-inductance 0.67 A/phase NEMA-11
winding is the next concrete step if this family is otherwise preferred.

### 3.2 Found, but UNVERIFIED: Trinamic (now Analog Devices) QSH2818 series

Two variants exist at the target 0.67 A/phase: `QSH2818-32-07-006` and `QSH2818-51-07-012`
(confirmed via DigiKey's parametric listing — both show "Current Rating (Amps) = 670 mA,"
"Step Angle = 1.8°"). This is a NEMA-11-frame ("28" in the part number) motor line, notable
because it comes from Analog Devices' own Trinamic acquisition — the same company whose
*chopper* driver ICs (TMC2209/TMC5160) the design spec explicitly rejects in §5, though the
bare *motor* is a separate product with no relationship to that decision.

**I could not retrieve the manufacturer's own datasheet for this part in this session** —
recorded honestly rather than presented as verified:

- `analog.com` (the current host for the Trinamic-heritage datasheet) refuses the
  connection from this environment at the TCP/TLS level — the same failure mode
  `wl-shook/hardware/part-selection.md` §3.5 already documented for this exact domain
  ("the TCP/TLS connection completes but the HTTP/2 stream resets before any content
  arrives"). That precedent was worked around with a live Chrome browser session;
  no browser extension was connected in this session, so that workaround was unavailable
  here.
- `farnell.com` (element14's own CDN, which the element14/Newark skill states serves
  datasheet PDFs with "no bot protection") also failed to respond in this session —
  TLS handshake completes, then the request times out with zero bytes back. This is a
  session/network-level limitation, not a documented vendor block.
- `trinamic.com`'s legacy datasheet URL now 301-redirects unconditionally to an
  `analog.com` support-landing page — no independent hosting survives there.
- alldatasheet.com and device.report (third-party datasheet mirrors) both returned
  HTTP 403 to automated fetch.

**What I have instead is secondary aggregation only** (a web search whose synthesised
answer, sourced from Newark/RS Components/Distrelec listings rather than the datasheet
PDF itself, reported **5.6 Ω phase resistance and 3.4 mH phase inductance** for
`QSH2818-32-07-006`, and 9.2 Ω / 7.2 mH for the `-51-07-012` variant). Treating those
numbers only as a hint, not a fact:

| Model (UNVERIFIED numbers) | I/phase | R/phase | L/phase | τ = L/R |
|---|---|---|---|---|
| QSH2818-32-07-006 | 0.67 A | ~5.6 Ω | ~3.4 mH | **~0.61 ms — fails nominal and fallback** |
| QSH2818-51-07-012 | 0.67 A | ~9.2 Ω | ~7.2 mH | **~0.78 ms — fails both, worse** |

**Confidence: Low — explicitly unverified.** These numbers happen to be directionally
consistent with §3.1's finding (nothing at 0.67 A/phase in the NEMA-11 frame clears even the
fallback), which is why they're recorded at all, but they must not be treated as a datasheet
citation. If this family becomes a live candidate, the next step is a distributor account
that mirrors the PDF (Mouser's page exists per search results but its API key wasn't
available this session either) or a direct request to Analog Devices/Trinamic support.

### 3.3 Ranked closest candidates, and what each costs

In order of τ (best first), across everything checked in §3.1–§3.2:

1. **NEMA11-18-02D-AMT112S — τ = 0.485 ms, verified, clears the fallback.** Cost: 1.3 A/phase
   instead of 0.67 A/phase. This roughly doubles coil I²R (§5's table), changes the sense
   resistor and V_ref setpoint, and needs the pass-device dissipation budget in §5/§8
   re-run at the higher current before it can be accepted — it is not a silent substitution.
2. **NEMA11-13-01D-AMT112S — τ = 0.550 ms, verified, at the target 0.67 A/phase.** Cost:
   fails even the relaxed 300 ms-dose fallback by 10%. The resistance (5.6 Ω) is also more
   than double the spec's ~2.6 Ω assumption, so the coil-voltage-needed arithmetic in §5's
   table (which used 2.6 Ω) would need re-deriving against this real winding regardless of
   the inductance question.
3. **QSH2818-32-07-006 — τ ≈ 0.61 ms, UNVERIFIED, at 0.67 A/phase.** Cost: same fallback
   failure as #2, worse margin, and the number itself isn't yet trustworthy (§3.2).

**No candidate meets the nominal 0.33 ms ceiling at any current I checked.** This is the
honest outcome the task brief explicitly names as acceptable: no catalogue NEMA-11 stepper
found here has τ ≤ 0.33 ms at 0.67 A/phase, and — going one step further than the brief's own
framing — none found clears the *relaxed* 300 ms-dose fallback at 0.67 A/phase either. The
one part that clears the fallback does it only by accepting roughly double the target
current.

### 3.4 What this means for the published interface constant

**If the fallback is invoked** (dose lengthened to ~300 ms), `T_fault` moves from 400 ms to
500 ms exactly as spec §2.2 already anticipates ("stated against the revolution period
rather than a hardcoded 200 ms" for exactly this reason). **This document does not invoke
the fallback on the human's behalf** — that is a design decision, not a sourcing fact, and
belongs with whoever picks the final motor. What this document adds that the spec's own
placeholder didn't have: even the fallback's relaxed 0.5 ms ceiling is not met by any
0.67 A-class candidate found, so accepting the fallback and keeping 0.67 A/phase are not
simultaneously available — the human choosing a motor is choosing between (a) 300 ms dose
and 0.67 A/phase with some inductance margin still exceeded, e.g. NEMA11-13-01D at 0.550 ms
against a 0.5 ms ceiling — a 10% miss, arguably close enough to accept with reduced torque
margin — or (b) 300 ms dose and 1.3 A/phase (NEMA11-18-02D), which clears the fallback
cleanly but changes the power budget. **Flagging this prominently because `T_fault` is a
number `wl-expcontroller` and any future decoder depend on, and because whichever of (a)/(b)
is chosen changes numbers in §5's power table that this document has not re-derived — that
re-derivation belongs to whoever closes this choice, and to Task 8's SPICE re-sweep for the
current-source side of it.**

---

## 4. Air-in-line sensor (spec §6.2) — recorded, not re-derived

Per the brief: already resolved by the design spec; this task records it and flags the one
open confirmation, and does not re-derive it.

**SONOTEC SONOCHECK ABD05.56**, rectangular, from the manufacturer's own current technical
data sheet, **Revision 4.7L, dated 2024-01-30** — retrieved directly from
`www.sonotecusa.com` (SONOTEC's own North American subsidiary domain) and read in full,
independently of the design spec's citation, as a due-diligence check rather than a
re-derivation:

| Item | Value | Confirms |
|---|---|---|
| Order number, from the sheet's own "Information for ordering" table | **200 02 0057** | Exact match to the brief |
| Channel width / typical tube OD | 1.8 mm / **2.4 mm** | Exact match to the brief and to §8's delivery-line OD |
| Order-number irregularity | Table reads `.50→0050, .51→0051, .52→0052, .53→0053, .54→0054, .55→0056 (skips 0055), .56→0057, .57→0107 (large jump)` | **Independently confirms the brief's warning that the numbering is irregular around exactly this part** — the skip from `.54`→`0054` to `.55`→`0056` is real, printed in the vendor's own current sheet, not a paraphrase. **Still confirm on the quote, per the brief — an irregular pattern that has been stable in two consecutive checks is evidence it's a real numbering quirk, not proof it won't change again.** |
| Operating voltage / ripple / current | +5 ± 0.2 VDC, max 100 mV ripple, max 60 mA | Matches spec §6.2 verbatim |
| Response time | min <0.2 ms, max 2 ms, typ 1 ms | Matches spec §6.2 verbatim |
| Measuring cycle | 200 µs (= 5 kHz) | Matches spec §6.2 verbatim |
| Output polarity | Air/bubble = H, Liquid = L, internal error = H | Matches spec §6.2 verbatim |
| Tube material acceptance | "Plastics, e.g. PVC, **PE**, silicone, PUR" | **Independently confirms spec §8's claim that "PE is on its accepted-materials list"** |
| Mounting (rectangular) | 2× M4 threaded, depth 8, on a **35 × 35 mm** body, 30 mm deep | Consistent with spec §6.4's 35×35×30 mm envelope; the sheet's own drawing gives an inner **27 mm** reference square for the hole positions, consistent with spec §6.4's "27 mm diagonal" callout, though the drawing does not itself label that dimension as a diagonal — Task 14 (chassis) should re-check this drawing directly rather than trust either paraphrase |
| ABD-IN pull-up | Internal 10 kΩ to +5 V (not previously called out in the design spec's own §6.2 excerpt) | New detail, recorded for Task 9's supervisor UART interface since ABD-IN is the UART line in default Mode 0 |

**Fluid compatibility (juice/water):** the sheet states liquid requirements generically —
"human blood, blood plasma, saline and water... low-viscosity fluids which contain no or
only little filler" — it does not name juice specifically. This matches, rather than adds
to, the design spec's own §6.2 reasoning ("clear/filtered juice... is inside spec" is an
inference from this same general clause, not a juice-specific vendor statement). Recorded so
the reader knows this is the same inference, not an independent second confirmation.

**Confidence: High** — read from the manufacturer's own current PDF, matching the design
spec's citation on every value checked, plus one genuinely new independent finding (the
order-number table's exact irregular pattern) and one new detail (ABD-IN's pull-up) useful to
later tasks.

---

## 5. Tube and consumables (spec §8)

### 5.1 Pump tube: Pharmed BPT, 1.0 mm ID

**Finding: Saint-Gobain's own standard "inventoried sizes" list does not include a 1.0 mm ID
PharMed BPT product.**

Source: Saint-Gobain Performance Plastics, *PharMed® BPT Biocompatible Tubing* factsheet,
document code `FLS-3208A-500-0107-SGCS`, **©2007** — retrieved via a distributor re-host
(`accuflowsystems.com`, which republishes the identical Saint-Gobain document; `saint-gobain.com`
and `medical.saint-gobain.com` both refuse connections from this environment, the same class
of access limitation as §3.2's analog.com case). The "PharMed® BPT Tubing Inventoried Sizes"
table lists, in inches:

| Part number | I.D. | O.D. |
|---|---|---|
| AY242605 | 0.020 in (0.51 mm) | 0.145 in |
| AY242606 | 1/32 in (0.79 mm) | 5/32 in (3.97 mm) |
| **AY242002** | **1/16 in (1.59 mm)** | **1/8 in (3.18 mm)** |
| AY242003 | 1/16 in (1.59 mm) | 3/16 in |
| … | (continues upward from here) | |

**1.0 mm ID sits between two listed sizes (0.79 mm and 1.59 mm) and is not itself one of
them.** This is an old document (2007) and Saint-Gobain's current catalog was not reachable
from this environment to confirm whether a size has been added since — so this is reported
as "not found in the one document I could open," not as "does not exist."

**Kamoer's own NKP pump manual (§2.2 above) states a 1.0 mm ID "PharMed® BPT" tube option
directly** (their "04#" code) — using the registered trademark symbol, which implies genuine
Saint-Gobain-licensed material, but this is unconfirmed. **What would invalidate this
section:** either (a) Saint-Gobain confirming a 1.0 mm ID size exists in their current
catalog that this 2007 sheet predates, or (b) Kamoer's "04#" tube turning out to be a
generic PharMed-equivalent compound sold under informal use of the trademarked name rather
than genuine licensed Saint-Gobain stock — either way, this is a one-email confirmation with
whichever vendor supplies the final pump head, not a re-derivable fact.

**What the same document does independently confirm**, useful regardless of exact ID: the
material's core properties the design spec relies on — "outlasts silicone tubing in
peristaltic pumps by up to 30 times," "temperature resistant from -60°F to 275°F," USP Class
VI / FDA 21 CFR 177.2600 compliant, cream-colored (opaque, consistent with spec §7.2's
"silicone and soft PVC generate static charge" contrast — PharMed BPT is a different polymer
class from both).

### 5.2 Delivery line: PE, 1.6 mm ID × 2.4 mm OD

**Finding: this is a real, standard tubing size, triangulated across three independent
vendor catalogs, though none states the nominal figures as exactly "1.6 × 2.4 mm" — all
three converge on ~1.67–1.68 mm ID × ~2.39–2.42 mm OD, which is almost certainly the same
physical product the spec's rounded figures describe.**

| Vendor / catalog name | ID | OD | Source |
|---|---|---|---|
| BD Intramedic "PE 240" | 1.67 mm (0.066 in) | 2.42 mm (0.095 in) | Harvard Apparatus *PolyE Polyethylene Tubing* catalog sheet (their own PY2 catalog, page A93), order numbers `PY2 59-8341`/`59-8342` (non-sterile) and `PY2 59-8370` (sterile) — PDF retrieved directly from `harvardapparatus.com` |
| Scientific Commodities Inc. "PE/11" | 1.68 mm | 2.39 mm | `scicominc.com/tubing/polyethylene-tubing-2/`, fetched live |
| (Cross-reference only, not independently re-verified here) BD's own product page names "PE# 240" for SKU 427529 | — | — | `bd.com` product page confirms the SKU/name pairing but did not render dimensional specs to this session's fetch |

**Confidence: High on the size class, Medium on treating it as an exact match to the spec's
rounded 1.6/2.4 mm.** The ~0.02–0.08 mm gap between these figures and the spec's stated
1.6 mm/2.4 mm is within the tolerance band multiple of these same catalogs print for
extruded tubing (Instech's own bulk-tubing sheet states "typically vary by ±0.002 in
(0.05 mm) from nominal" — consistent with, though not itself proof of, the gap here).

**What would invalidate this:** the ABD05.56's sensor channel is sized to "typical tube OD
2.4 mm" specifically (§4 above) — if the real tolerance stack between a 2.39–2.42 mm OD tube
and the sensor's channel geometry turns out tighter than it looks on paper, that is a
bench-verification question (already flagged as untested in spec §14), not something this
search can resolve further.

**Checked and ruled out as a source for this specific size:** Instech Laboratories, despite
being the vendor most directly aligned with this device's application domain (NHP/rodent
behavioral reward and infusion hardware) — their entire polyethylene tubing range tops out
at OD 1.27 mm (their largest catalogued PE size, "BTPE-90"), and their PE/PVC co-extrusion
tops out at 1.8 mm OD. Neither reaches the 2.4 mm OD this application needs. Recorded so a
future search doesn't re-try Instech for this particular line item.

### 5.3 Reservoir: 1 L, vented, 0.2 µm hydrophobic vent filter

**No single catalogue SKU combines "1 L bottle" and "vented cap with 0.2 µm hydrophobic
filter" into one part** in what I could find — this is normally built from a standard bottle
plus a separately-sourced vent filter, which is also how the cited vendor's own product
range is organized (filters sold to retrofit onto a customer's own bottle/cap).

**Vent filter — verified, live, from the manufacturer's own product page:**

| Item | Value |
|---|---|
| Manufacturer / SKU | Foxx Life Sciences, **25H-1621-OEM** ("EZFlow®") |
| Membrane | PTFE, **0.2 µm**, **hydrophobic** |
| Housing | Polypropylene, 50 mm |
| Connection | Stepped hose barb, supplied with 2.5 in of 1/4 in ID platinum-cured silicone tubing already attached |
| Sterility / reuse | Non-sterile; autoclavable up to 10 times |
| Source | `foxxlifesciences.com/products/25h-1621-oem`, fetched live |

**Bottle:** not a load-bearing sourcing question — any 1 L HDPE/PETG lab bottle with a
drillable cap (GL45 or 38-430 neck are both common and cheap) accepts a vent port sized to
this filter's barb. Not independently sourced here since no single figure needs verifying
against a datasheet — it's a generic container, and the vent filter above is the only part
of this line item with a technical spec worth citing a document for.

**What would invalidate this:** if the final reservoir has a non-standard neck/cap that
doesn't accept a drilled vent port cleanly — a mechanical fit question for whoever builds
the chassis, not a sourcing gap.

### 5.4 Spout: PEEK or PP, not stainless

**Finding: the specific IDEX/Upchurch PEEK tubing size closest to a plausible spout bore is
marked obsolete by the manufacturer itself, with "no direct substitute" stated on its own
product page.**

`idex-hs.com` part **1538XL** (1/16 in OD × 0.040 in ID = 1.6 mm OD × 1.0 mm ID PEEK tubing,
natural) and its shorter-length sibling **1538** (5 ft put-up, same dimensions) were both
checked directly on `idex-hs.com` — both pages state "**This product is obsolete!**" with
"No direct substitute" for the 5 ft variant.

**This does not close off PEEK as a material** — it closes off this one specific historical
SKU. PEEK tubing/rod in general is a commodity across multiple vendors (IDEX/Upchurch itself
lists other still-active ID options in the same 1/16 in OD family per its own site search;
VICI Jour, Trajan and Zeus Industrial Products are independent PEEK-tubing manufacturers not
checked in this session). **Given the spec's own material requirement is satisfied equally
by PP** (spec §8: "Plastic spout (PEEK or PP), not stainless"), and PP rod/tube stock is a
true multi-vendor commodity with no comparable obsolescence risk, **PP is the lower-risk
default** unless PEEK's specific chemical/thermal properties are wanted for another reason
not stated in the spec. Recorded as a finding, not a pick, per the scope ruling.

### 5.5 2 × stainless barb union, for the bonded fluid-column drains (spec §7.2)

**Confirmed as a real McMaster-Carr category** ("Stainless Steel Barbed Tube Fittings,"
including double-barbed/union-style parts with no threads, just two barbed ends) — but
**I could not extract a specific SKU or dimension table**: McMaster-Carr's catalog pages are
rendered client-side by JavaScript and returned no usable content to this session's fetch
tools, for either the tubing-size or the fitting-size pages. This is the same category of
limitation as §2.3's Kamoer pages, not a claim that McMaster lacks the part.

**A sizing question worth flagging rather than silently assuming either way.** Re-reading
spec §7.2 and §8's fluid-path diagram: both stainless unions sit on the delivery line
downstream of the SONOCHECK sensor (one at the enclosure wall, one — case A only — at the
booth wall), which is sized 1.6 mm ID / 2.4 mm OD throughout that run. On the most direct
reading, **both unions are the same size**, sized for that 2.4 mm OD tube, used at two
different physical bonding points rather than as a size-transition part. This document does
not flag a size-transition need between the pump tube's OD (unconfirmed — §5.1 didn't
resolve an exact 1.0 mm ID PharMed BPT product, so its OD is unknown) and the delivery
line's 2.4 mm OD, because that transition, if it exists, appears to happen before the
SONOCHECK sensor (which is itself sized to the 2.4 mm delivery-line OD, not the pump tube),
not at either stainless union. **Flagged for Task 11's design review to confirm against the
actual schematic/BOM once the pump tube's real OD is known** — if a transition coupling is
needed between pump-tube OD and 2.4 mm delivery-line OD, it is a separate small part not
counted in this "2×" total.

**What would invalidate this section:** McMaster (or an equivalent supplier — Cole-Parmer
and Value Plastics/Nordson MEDICAL also sell barbed stainless unions) not stocking a barb
sized exactly to 2.4 mm OD tube — barb fittings are usually specified by the tube ID they
grip, so the real spec to hand a vendor is "barb OD sized to grip 1.6 mm ID tubing,
316 stainless, non-threaded union" — a fit question resolvable at order time once actual
tube is in hand, which is consistent with how this category is normally bought.

---

## 6. Pass MOSFET for the linear drive (for Task 8 Step 2b)

**Proposed: Vishay Siliconix IRF510PBF** (TO-220AB, N-channel, RoHS/Pb-free suffix — order
the `PBF` suffix specifically; the bare `IRF510` part number is Obsolete at DigiKey while
`IRF510PBF` is Active).

| Parameter | Value | Condition | Source |
|---|---|---|---|
| C_iss (input capacitance) | **180 pF, typ** | V_GS = 0 V, V_DS = 25 V, f = 1.0 MHz | Vishay Siliconix, *IRF510* datasheet, Document Number 91015, **Rev. D, 02-Aug-2021**, p.2 "Specifications" table + Fig. 5 |
| C_oss (output capacitance) | 81 pF, typ | same conditions | Same source |
| C_rss (reverse transfer capacitance) | **15 pF, typ** | same conditions | Same source |
| Continuous drain current | 5.6 A @ T_C=25°C | — | Same source |
| R_DS(on) | 0.54 Ω max | V_GS=10V, I_D=3.4A | Same source |
| P_D | 43 W @ T_C=25°C, derate 0.29 W/°C | — | Same source |
| R_thJC / R_thJA | 3.5°C/W max / 62°C/W max | — | Same source |
| DigiKey lifecycle status | Active (`IRF510PBF`) | checked live via DigiKey Product Information API | — |

**Why this part over the obvious "big" choices.** The first candidate found by keyword
search (Infineon `IRLZ44NPbF`, a very common 47 A logic-level part) has **C_iss = 1700 pF
max, C_rss = 150 pF max** — both well above the SPICE model's current placeholder
(C_iss = 500 pF / C_rss = 50 pF), and spec §5.3's own finding is that **C_rss-driven Miller
feedthrough is the dominant instability mechanism** in this exact topology. A high-current
switching-oriented part is the wrong direction to search in for a loop-stability-sensitive
linear regulator drawing well under 1 A continuous. IRF510's C_rss (15 pF) is smaller than
even the SPICE model's original placeholder assumption, not just smaller than IRLZ44N's —
directionally, this should make the loop *easier* to compensate than §5.3's own numbers
assumed, not harder, though the actual re-sweep is Task 8's job, not this document's.

**Alternates checked, for comparison, all confirmed Active at DigiKey:**

| Part | C_iss (typ) | C_oss (typ) | C_rss (typ) | I_D | Package |
|---|---|---|---|---|---|
| **IRF510PBF (proposed)** | 180 pF | 81 pF | **15 pF** | 5.6 A | TO-220AB |
| IRF520NPbF | 330 pF | 92 pF | 54 pF | 9.7 A | TO-220 |
| IRLZ44NPbF | 1700 pF max | 400 pF max | 150 pF max | 47 A | TO-220AB |

IRF520NPbF's own datasheet is dated **Rev. 2.1, 2026-07-24** — Infineon's current sheet, so
this is a live, presently-maintained alternate if IRF510's specific supply is a concern.

**What would invalidate this proposal, and the one caveat that matters most for Task 8.**
All three capacitance figures above are quoted **at V_DS = 25 V**. The actual in-circuit
V_DS across this MOSFET is much lower — roughly V_BAT minus the coil's I·R drop minus the
sense-resistor drop, on the order of 4–6 V depending on battery state (spec §5's own table).
Vishay's Fig. 5 ("Typical Capacitance vs. Drain-to-Source Voltage") shows all three
capacitances **rising** as V_DS falls — MOSFET junction capacitance is depletion-width
dependent, and depletion narrows at low V_DS. **I did not read an exact figure off that
curve at the real operating point** — the graph is log-scaled and a precise value at ~5 V
is not something I can responsibly state without over-reading a chart. **Task 8 Step 2b
should read C_iss/C_rss off Vishay's Fig. 5 (or an equivalent SPICE model, if Vishay
publishes one for this part) at the actual expected V_DS, not use the 180 pF/15 pF headline
values from the 25 V table directly** — the real numbers feeding the C_c re-sweep are very
likely somewhat higher than the typ-at-25V figures recorded above.

### 6.1 Task 8 Step 2b result — Fig. 5 read at the real V_DS, C_c re-swept, IRF510PBF confirmed

**Fetched the same Vishay document (91015, Rev. D) directly** (`www.vishay.com/docs/91015/irf510.pdf`,
this session) rather than reasoning from the 25 V headline figures above, per this repo's
`CLAUDE.md` and the caveat this document itself raised. `ngspice`'s own `op` analysis on
`hardware/spice/current_source_loop.cir` gives the real operating point directly rather than
the "4–6 V" estimate: **V_DS = v(d) − v(s) = 4.43 V at V_BAT = 8.4 V (full), 2.43 V at
V_BAT = 6.4 V (empty)** — both well left of the 25 V table, exactly the concern raised above.

Fig. 5 is a log-V_DS/linear-pF chart with no printed data table, so it was read by pixel
position rather than by eye: the PDF page was rendered at 6× (≈432 dpi) with PyMuPDF, the
plot's own axis frame and gridlines were located from the rendered pixels (linear regression
against the labelled 10⁰/10¹ decade ticks gave 548 px/decade, R² effectively exact — every
one of the 13 intermediate log-spaced gridlines the chart itself draws landed within 2 px of
this fit), and the three curves (C_iss/C_oss/C_rss) were isolated from the gridlines by
requiring a run of ≥3 dark pixels not coincident with a known gridline row. **Validated
against the datasheet's own printed numbers before being trusted at the real operating
point**: read at the V_DS = 25 V gridline, the method returns C_iss ≈ 181–182 pF,
C_oss ≈ 80–82 pF, C_rss ≈ 15–15.6 pF against the table's own 180/81/15 pF typ — within 2 pF
on all three, i.e. at the resolution of the chart's own line weight.

| V_DS | Reading point | C_iss (pF) | C_rss = C_gd (pF) | C_gs = C_iss−C_gd (pF) |
|---|---|---|---|---|
| 25 V | table cross-check | 181 | 15 | 166 |
| 4.43 V | **V_BAT = 8.4 V (full) — committed default** | 210 | 40 | 170 |
| 2.43 V | **V_BAT = 6.4 V (empty) — worst case** | 225 | 56 | 169 |

**`C_gs` is essentially flat (~170 pF) across the whole real operating range; `C_gd` is what
moves (40→56 pF, empty battery worse, as expected — lower V_DS narrows the depletion region
under the gate-drain overlap).** Both real `C_gd` values sit *close to* the SPICE model's old
*assumed* 50 pF, not dramatically below it as hoped — the empty-battery corner (56 pF) is
actually slightly *above* the old assumption. Re-swept `C_c` in `current_source_loop.cir`
with the real values substituted (`Cgs=170p Cgd=40p`, `VBAT=8.4` — the committed default) and
cross-checked at the empty-battery corner (`Cgs=169p Cgd=56p`, `VBAT=6.4`):

| `C_c` | V_BAT | crossover | phase margin | settling ≈3/f_c |
|---|---|---|---|---|
| **470 pF** | 8.4 V | 5.37 kHz | **61.9°** | 559 µs |
| **470 pF** | 6.4 V | 5.32 kHz | **61.6°** | 564 µs |
| 0.001 pF (negative control) | 8.4 V | 120.1 kHz | **−30.7°** | 25 µs |

**This reproduces spec §5.3's already-quoted re-sweep (5.4 kHz / 61.8° / 558 µs, 61.6° at
6.4 V) to within rounding** — meaning that result already *was* computed against real IRF510
figures, not the placeholder 500 pF/50 pF this document's own §6 caveat (above) worried about.
**Accept ≥ 60° holds at both battery corners; the negative control fails cleanly (−30.7°),
confirming the check can fail.**

**One honest finding this re-sweep adds, not previously stated: `C_gd` barely moves the
result at all within the range a reasonable low-`C_rss` TO-220 part actually offers.**
Re-run with `C_gd` swept 10–56 pF at fixed `C_c` = 150 pF: phase margin moved from 38.2° to
39.6° — under 1.5° across a >5× change in `C_gd`. `C_gs` matters even less (450 pF → 50 pF at
fixed `C_gd` = 50 pF changed the margin by < 0.2° at every `C_c` tried). **The loop's margin
at the adopted coil is governed by `R_fb`/`C_c` and the coil's own impedance, not by which
specific low-`C_rss` MOSFET is fitted** — so "pick a lower-`C_rss` part than IRF510" would not
have bought the margin this document's own §6 speculated it might; IRF510PBF is confirmed
adequate as specified, not merely convenient. **No `C_c` value found satisfies both ≥ 60°
phase margin and < 300 µs settling simultaneously with `R_fb` fixed at 10 kΩ** (the pair
trades off directly and monotonically through `C_c` — 200 pF gives 44°/297 µs, 430 pF gives
60.1°/520 µs); the design accepts the margin side of that trade (470 pF), matching spec
§5.3's own resolution and its explicitly annotated consequence (loop settling now exceeds the
coil's own current-rise time). Recorded here rather than silently reconciled, per this
project's own house rule against a check that cannot fail.

**IRF510PBF stands as the pass MOSFET, C_c = 470 pF stands, R_fb = 10 kΩ stands unchanged.**

---

## 7. Budget cross-check against spec §13

Spec §13 estimates "OEM stepper peristaltic head + low-inductance NEMA-11 motor: €60–120"
as one combined line. This search did not find a combination that is simultaneously
electrically correct (§3) and priced in that band with verified numbers:

- The one candidate with a fully verified 50 µL/rev figure (Watson-Marlow 400/N-class, §2.1)
  is an instrument-grade OEM pumphead from a company whose own brochure lists client names
  like Beckman Coulter, PerkinElmer and Tetra Pak — nothing in what I could retrieve gives a
  unit price, but this is not a hobbyist-catalogue price bracket, and the human should expect
  a quote request before assuming it fits inside €60–120 alongside a separately-bought motor.
- The one motor family with fully verified electrical specs (Same Sky/CUI + Lin Engineering
  NEMA11-AMT112S, §3.1) is a mainstream DigiKey-stocked part; pricing wasn't pulled (out of
  scope per the brief) but nothing about it suggests premium pricing.
- The brief's own named vendors (Kamoer/Runze Fluid/Lefoo) are exactly the vendor class
  spec §13's €60–120 line item assumes, and remain the more budget-realistic path — they are
  simply the ones this session couldn't get a verified µL/rev figure from (§2.3).

**Net effect: §13's budget line for this part likely needs revisiting once a real quote
exists, regardless of which motor is chosen** — not because this research invalidates the
number, but because nothing in it confirms the number either.

---

## 8. Still open, and owned by a human

Not established here, and not this task's job to establish, per the scope ruling:

- **Final pump head selection** — between the verified-but-likely-premium Watson-Marlow
  candidate (§2.1) and the budget-class Kamoer/Runze Fluid/Lefoo vendors this session
  couldn't get a datasheet from (§2.3). A direct vendor request (email/quote) would very
  likely resolve §2.3 in one exchange.
- **Final motor selection**, and with it, **the 300 ms-dose fallback decision and the
  0.67 A-vs-1.3 A tradeoff** (§3.3–§3.4). This changes `T_fault` (a published interface
  constant) and the pass-device power budget in spec §5 — both need to be re-derived once
  this is decided, and that re-derivation is explicitly out of scope here.
- **Confirming a 1.0 mm ID PharMed BPT product actually exists** in Saint-Gobain's current
  catalog, or accepting Kamoer's bundled tube as the source (§5.1).
- **The pump-tube-to-delivery-line size transition**, if the final pump head's tube OD
  differs from the 2.4 mm delivery-line OD (§5.5) — a coupling part not counted in this
  document's "2 × stainless union" total if it turns out to be needed.
- Stock, price and lead time for every part named above, including the MOSFET (§6).
- The SONOTEC quote itself (§4) — already in flight with a human, per the brief; not
  duplicated here.
- Ordering samples of anything before committing a footprint or a fluid-path dimension to
  the schematic/chassis.

---

## 9. A note on retrieval, not a caveat on the numbers

Several primary-source domains refused connections from this environment outright
(`analog.com`, `farnell.com`/`newark.com`, `mcmaster.com`'s catalog pages, `coleparmer.com`,
`saint-gobain.com`, `portescap.com`) while general internet access, and access to most
other vendor and distributor domains used in this document, worked normally. This matches a
failure mode `wl-shook/hardware/part-selection.md` §3.5 already documented for `analog.com`
specifically ("TCP/TLS connection completes but the HTTP/2 stream resets before any content
arrives") and worked around with a live Chrome browser session — no browser extension was
connected in this session, so every number in §3.2 and §5.5 that would have come from one of
these domains is marked unverified or unresolved above, rather than silently substituted
with a distributor's parametric listing or an estimate. Every other figure in this document
was read directly from a manufacturer's own PDF or a live, manufacturer-hosted product page,
as cited inline.
