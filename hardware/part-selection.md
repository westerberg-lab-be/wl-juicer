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

> **Step 9n (2026-12-13): §§1–3, 5.1 and 6 below are the record of earlier choices.** The pump, its motor and
> encoder, the tube, the pass device, the op-amp and the crystal are now in **§18**.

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

> **Note, 2026-12-25: no longer valid.** The owner chose a stainless steel spout on 2026-12-25, as wl-xspectator's
> session reports, which designs it. The text below is the earlier choice and stays for the record.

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
typ, C_rss = 150 pF typ** (corrected at Task 11 from "max": the sheet gives no maximum) — both well above the SPICE model's current placeholder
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
| IRLZ44NPbF | 1700 pF | 400 pF | 150 pF | 47 A | TO-220AB |

**Task 11 (BOM lock) re-read every figure in this table against the makers' sheets.** All
nine capacitances are typical values at V_GS = 0 V, V_DS = 25 V, f = 1.0 MHz, and none of
the three sheets gives a minimum or maximum for them:

- IRF510PBF: 180 / 81 / 15 pF, Vishay 91015 (S21-0819-Rev. D, 02-Aug-2021), p.2.
- IRF520NPbF: 330 / 92 / 54 pF, Infineon IRF520NPbF Rev. 2.1 (2026-07-24), p.2.
- IRLZ44NPbF: 1700 / 400 / 150 pF, Infineon IRLZ44NPbF Rev. 2.1 (2026-08-12), p.2. The
  brief cites International Rectifier's PD-9.1346A; this check read Infineon's current
  sheet instead, whose revision history records only a move to Infineon's format. The
  earlier "max" in this row was the error: the column is typical.

The I_D figures are the sheets' continuous ratings at T_C = 25 °C.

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
`hardware/spice/current_source_loop.cir` (replaced at Step 9n by `phase_drive.py`) gives the real operating point directly rather than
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

> **Overturned at Step 9n (§18.2).** This section checked the loop's margin and never the gate's voltage. Neither
> this bench nor the sheet had the op-amp's output limit or the bridge switch above the pass
> device, so the drive's missing 1.57 V did not show. C_c is now 1.5 nF, with the IRL510PBF.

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

---

## 10. Supervisor MCU: STM32G030C8T6 pins, reset state, and the VBAT measurement (firmware plan 2026-11-07, Task 8)

**Sources.**

- ST DS12991 Rev 6, June 2025: `.superpowers/sdd/2026-09-12-wl-juicer/datasheets/ST_DS12991_STM32G030_rev6.pdf`.
- ST RM0454 Rev 5, November 2020: fetched first-party from st.com on 2026-12-06,
  `https://www.st.com/resource/en/reference_manual/rm0454-stm32g0x0-advanced-armbased-32bit-mcus-stmicroelectronics.pdf`,
  12,642,941 bytes, SHA-256 `b2b4e8b350d8506b9687375c9e8f6e89ee404b2fa1192a82b8e624d61245b646`.
  (st.com answered this time; earlier sessions could not reach it.)

Every LQFP48 pad is transcribed into `hardware/mcu/stm32g030c8_pins.json`, with its names,
AF0–AF7, I/O structure, 5 V tolerance, reset state and the remap of pads 33/34. The sources:

- Table 12 (pp.31–34) and Tables 13–17 (pp.35–37); the AF tables were checked against the
  rendered pages, because they are printed rotated.
- `tests/test_supervisor_sheet.py` reads the JSON.

### 10.1 Figures pulled from DS12991 Rev 6

| Item | Value | Where |
|---|---|---|
| `VREFINT` | 1.182 / 1.212 / 1.232 V min/typ/max, −40 < TJ < 105 °C | Table 24, p.42 |
| `VREFINT_CAL` | raw 12-bit reading at 30 ± 5 °C, VDDA = VREF+ = 3.0 V ± 10 mV, halfword at 0x1FFF 75AA | Table 6, p.22 |
| `VREFINT` drift | TCoeff 30 typ / 50 max ppm/°C; spread over the full range 5 typ / 7.5 max mV at VDD = 3 V; VDDCoeff 250 / 1200 ppm/V (3.0–3.6 V); long-term 300 / 1000 ppm per 1000 h at 25 °C. Every max is "specified by design" | Table 24, pp.42–43 |
| ADC total unadjusted error | ±3 typ / ±6.5 max LSB (offset 4.5, gain 5, DNL 1.5, INL 3 max) after internal calibration, whole temperature range, characterisation | Table 58, p.71 |
| ADC noise | SNR ≥ 60 dB, ENOB ≥ 9.6 bit | Table 58, p.71 |
| ADC source impedance | ≤ 15 kΩ at 39.5 cycles (12-bit). The VBAT string's Thevenin source is 7.5 kΩ: (10k + 20k) ∥ 10k | Table 57, p.70 |
| I/O leakage | ±70 nA for 0 < VIN ≤ VDDIO1; 600 nA up to VDDIO1 + 1 V; 150 nA up to 5.5 V; every I/O except FT_e | Table 48, p.61 |
| Flash | 2 KB pages; page erase 22 typ / 40 max ms; endurance 1 kcycle min (−40 to 85 °C); retention 15 years at 85 °C after 1 kcycle | Tables 41–42, p.57 |
| LSI | 31.04–32.96 kHz at 3.0 V and 30 °C; 29.5–34 kHz from VDD(min) to 3.6 V and −40 to 85 °C (characterisation) | Table 39, p.56 |
| 5 V tolerance | "FT: 5 V tolerant I/O"; VIN ≤ VDD + 4.0 V on FT_xx, but ≤ 4 V on an FT_a pin while the ADC uses it | Table 11, p.30; Table 18, p.40 |

### 10.2 Pads 33 and 34, and the remap

Pads 33 and 34 are printed "PA11 [PA9]" and "PA12 [PA10]" in Table 12, p.34.

- **At reset they are PA11 and PA12.** Note 4: "Pins PA9 and PA10 can be remapped in place of
  pins PA11 and PA12 (default mapping), using SYSCFG_CFGR1 register."
- **The remap bits reset to 0.** RM0454 §7.1.1, pp.191–192, `PA11_RMP`/`PA12_RMP`:
  "0: No remap (PA11)".
- **The firmware sets no remap.** `PRESET_CLK_MCU` is PA11 and `PRESET_LOAD_MCU` is PA12, both
  plain GPIO outputs.
- **Pads 29 and 32 stay unused.** Table 12 lists them as PA9 and PA10 (FT_f), but the installed
  KiCad symbol types them as no_connect "NC/PA9" and "NC/PA10". The documents disagree, so
  neither pad is used.

### 10.3 Pin choices

| Net | Pad | Port | Function, AF | 5 V tol. | Citation | Status |
|---|---|---|---|---|---|---|
| `ABD_IN` | 45 | PB6 | USART1_TX, AF0 | FT_f | Table 14 p.36; Table 12 p.34 | **placed** (was PA8, pad 28) |
| `STATUS_TX_MCU` | 13 | PA2 | USART2_TX, AF1 | FT_a | Table 13 p.35; Table 12 p.31 | **placed** (Task 10: into the ISO7710DWR's IN; §11) |
| `STEP_TAP_MCU` | 40 | PD2 | TIM3_ETR, AF1: external clock mode 2 (`TIMx_SMCR.ECE = 1`, RM0454 §16.3.3 pp.449–450) | FT | Table 16 p.37; Table 12 p.33 | **placed** (Task 9: +3V3 SN74LVC3G34 tap, 1 kΩ series) |
| `ARM_GATE_TAP_MCU` | 26 | PB14 | plain GPIO input; Task 14's internal pull-down allowed (+3V3 levels) | FT_f | Table 12 p.32 | **placed** (Task 9: +3V3 SN74LVC3G34 tap, 1 kΩ series) |
| `TUBE_RESET_N` | 27 | PB15 | plain GPIO input (1 kΩ from the switch node, which has 10 kΩ to +3V3) | FT | Table 12 p.32 | **placed** (Task 10: 10 kΩ, 100 nF, B3F-1002-G on `TUBE_RESET_SW`, 1 kΩ to the pin; §11) |
| `TP_BENCH_MCU` | 38 | PD0 | plain GPIO output, debug toggle only; AFs EVENTOUT/SPI2_NSS/TIM16_CH1 unused | FT | Table 12 p.33; Table 16 p.37; AN2606 Rev 71 Table 106 (absent) | **placed** (Step 9j: 1 kΩ to `TP_BENCH`, a Keystone 5000 test point; §14) |
| `REQUEST_TAP_MCU` | 28 | PA8 | TIM1_CH1, AF2: external clock mode 1; not read by any code yet | FT | Table 13 p.35 | **placed** (Step 9t fix round 3, R-L113: `REWARD_IN` through the SN74LVC3G34's third section, 1 kΩ series) |
| `QUIET_TAP_MCU` | — | — | — | — | — | deferred with the ABD05 (2026-12-05); its buffer section now carries `REQUEST_TAP`, so it needs a buffer of its own |
| `CFG_PULSE_MCU` | 24 | PB12 | plain GPIO output | FT_a | Table 12 p.32; AN2606 Rev 71 Table 106 (absent) | **placed** (was PB11, pad 23; ruling F-R18) |

**The checks behind these choices.**

- **PA8 has no USART function.** Table 13 lists MCO, SPI2_NSS, TIM1_CH1 and EVENTOUT only.
  This is the provisional pin the generator had flagged.
- **The two USARTs.** Table 9, p.27 lists USART1 and USART2. Their TX pins are USART1_TX on
  PA9 and PB6, and USART2_TX on PA2 and PA14 (Tables 13–14).
  - PA14 is SWCLK.
  - PA9 is pad 29, which is not used (§10.2).
  - That leaves PB6 and PA2, one TX on each USART.
- **`ABD_IN` takes USART1 on PB6.** The reason is the MCU's system-memory boot loader, which
  runs on an empty flash (DS12991 §3.5; RM0454 §2.5).
  - The loader listens on USART2 at PA2/PA3, and PA3 is `ABD_OUT_MCU`.
  - The ABD05's own ABD-IN is a boot-mode UART for ~1 s after each power-on (parent spec
    §6.4 (e)).
  - So `ABD_IN` stays off every pin the MCU's loader transmits on. On PB6 the loader only
    configures I2C1_SCL.
- **What the boot loader configures** (AN2606 Rev 71, §47.1, Table 106, pp.256–257; fetched
  from st.com 2026-12-06, SHA-256 `dd8e48f0…6396a`). It configures these pins, and no other GPIO:
  - USART1 on PA9/PA10 and USART2 on PA2/PA3: "alternate push-pull, pull-up mode";
  - I2C1 on PB6/PB7 and I2C2 on PB10/PB11: "open-drain pull-up mode".

  The loader runs on an empty flash. It also runs on every system reset after the first
  programming, until a power reset or `OBL_LAUNCH`, because the EMPTY flag "is updated only
  during Option bytes loading" (RM0454 §2.5, p.51). Each of those pads carries a `boot_loader`
  field in `hardware/mcu/stm32g030c8_pins.json`.
- **`CFG_PULSE_MCU` moved from PB11 to PB12** (ruling F-R18; Task 8 review 1, I-1).
  - In the loader PB11 is I2C2_SDA with a pull-up. RPU is 25–55 kΩ (DS12991 Table 48). Against
    R100's 100 kΩ to GND that holds the pin at 2.05–2.80 V over +3V3's corners, which is above
    HCT's 2.0 V VIH.
  - So `CFG_PULSE` went LOW, and with ARM LOW the witness read LOW: "armed, healthy, idle",
    with no firmware running.
  - PB12 (pad 24, FT_a) is not in Table 106. Task 9c had left it unassigned when it removed the
    `DOSE_ACTIVE_MCU` divider tap. The tap was the hazard, not the pad, and none returns.
  - **The rule** (the JSON's `rules`, enforced by `tests/test_supervisor_sheet.py`): every
    MCU output whose idle level is load-bearing sits on a pad the loader leaves alone. Those
    outputs are `ARM_SW_MCU` (PB0), `CFG_PULSE_MCU` (PB12), `QUEUE_OVERFLOW_CLR_N_MCU` (PB2),
    `QUIET_SW_MCU` (PB1) and `PRESET_CLK`/`PRESET_LOAD` (PA11/PA12). None is in Table 106.
- **PB6's loader pull-up against a powered ABD05** (Task 8 review 1, M-1).
  - DS12991 Table 21 note 2: "For operation with voltage higher than VDD +0.3 V, the internal
    pull-up and pull-down resistors must be disabled".
  - ABD-IN's 10 kΩ pull-up to the sensor's +5 V puts PB6 at about 4.85–5.19 V while `+5V_ABD`
    is up. The 10 kΩ limits the current to about 0.1–0.2 mA, and ARM is unaffected.
  - It happens only with the ABD05 fitted (deferred) and only in the loader. PA2 and PA9, the
    other USART TX pins, carry the same pull-up, so PB6 stays.
  - It is parent §6.4's precondition (h). The same clause binds Task 14's internal pull-down on
    PB14 (`ARM_GATE_TAP_MCU`). **Settled by Task 9:** the tap is a +3V3 SN74LVC3G34 (TI
    SCES366L) through 1 kΩ, so PB14 never exceeds VDD and the internal pull-down is allowed.
    Against 1 kΩ an RPD of 25–55 kΩ holds a HIGH at ≥ 0.96 × (VDD − 0.1 V), above VIH = 0.7 VDD.
- **Timers.**
  - TIM3 has the slave-mode controller, with external clock mode 1 (TI1/TI2) and mode 2 (ETR)
    (RM0454 §16.2 p.434, §16.3.3).
  - TIM14 (§18.2.1 p.521) and TIM16/TIM17 (§19.3 p.548) list no synchronisation circuit or
    trigger input, and their register sets have no SMCR (§18.4, §19.6). TIM15 has one but is
    not on the G030 (DS12991 Table 7).
  - TIM1_ETR is on PA12, which is `PRESET_LOAD_MCU`.
  - TIM3_CH1/CH2 are on PA6/PA7 (taken), PC6/PC7 and PB4/PB5, all free. PD2's ETR uses no
    capture channel.
- **No SWD pin and no remapped pin** is used for any new function. PA14 is also BOOT0, but:
  - the pin is consulted only when `nBOOT_SEL` = 0 (RM0454 §2.5 Table 7, p.51);
  - ST ships the user option bytes at 0xDFFF E1AA (RM0454 §3.4, pp.64–65), which is
    `nBOOT_SEL` = 1 and `nBOOT0` = 1: boot from main flash.

### 10.4 ARM's reset state

Every I/O the sheet assigns, except PA13/PA14, leaves reset as an analog input with no pull:

- DS12991 Table 11: "Upon reset, all I/Os are set as analog inputs, unless otherwise specified";
- RM0454 §6.4.1 (p.182): `GPIOx_MODER` resets to 0xEBFF FFFF on port A and 0xFFFF FFFF on
  every other port;
- RM0454 §6.4.4 (p.183): `GPIOx_PUPDR` resets to 0x2400 0000 on port A (PA13 pull-up, PA14
  pull-down) and 0 on every other port.

So PB0 (`ARM_SW_MCU`) floats from power-on, during NRST, and until firmware drives it. Then:

- its 100 kΩ to GND holds it LOW;
- two 74HCT04 stages make `ARM_SW` LOW;
- the sequencer's own pull-down holds `ARM_SW` LOW as well.

The result is disarmed. `tests/test_supervisor_sheet.py` pins all of it, including the
reset-state field in the JSON. `CFG_PULSE_MCU` (PB12 since F-R18) and `QUEUE_OVERFLOW_CLR_N_MCU`
(PB2) behave the same way: one stage each, held idle by R100 and R98, idling safe.

**In the boot loader too.** The loader configures only the pins in AN2606 Table 106 (§10.3).
PB0, PB1, PB2, PB12, PA11 and PA12 are not among them, so they stay analog with no pull there,
as at reset. The witness reads FAULT through an empty-flash boot and through a reset after
the first programming. Parent §12 has the bring-up row that checks it on the first board.

### 10.5 The VBAT string: 0.1 % parts (Jake, 2026-11-07)

R12 (power sheet, 10k), R94 (20k) and R95 (10k) are now Value `10k 0.1% 25ppm`,
`20k 0.1% 25ppm` and `10k 0.1% 25ppm`. DigiKey API, 2026-12-06:

| MPN | Description | Stock | Unit price (qty 1) |
|---|---|---|---|
| Panasonic ERA-3AEB103V | 10 kΩ ±0.1 % ±25 ppm/°C thin film 0603 1/10 W, Active | 145,636 | $0.10 |
| Panasonic ERA-3AEB203V | 20 kΩ ±0.1 % ±25 ppm/°C thin film 0603 1/10 W, Active | 201,784 | $0.10 |

Vishay TNPW060310K0BEEA and TNPW060320K0BEEA (in stock, $0.26–0.28) are the second source.
Use one series for all three resistors.

The pack strings stay 1 %. The owner decided this with ruling F-R17 (2026-12-06): the pack
readings are reporting only and carry no authority, so a difference of up to ~1.5 % from VBAT
is accepted. `_place_pack_sense()` records the decision.

### 10.6 The VBAT error budget (Step 6): failed at 6.55 V; ruling F-R17 raised the cutoff

**Ruling F-R17 (owner, 2026-12-06).** Option 1 below: `VBAT_OFF_MV` 6550 → **6700** and
`VBAT_ON_MV` 6750 → **6900**, keeping the 200 mV band. There is no hardware change.

- The budget below was computed at 6.55 V: 114.8 mV linear, 141.3 mV with the inferred
  calibration term. That needs a threshold of about 6690 mV; 6700 is the owner's choice.
- Re-evaluated at 6.70 V, the proportional terms grow about 2 %. The totals are 116.8 mV
  linear, 143.9 mV with the inferred term, and 47.5 mV RSS (`VBAT_ADC` code 1958).
  6700 − 135 − 5 − 143.9 = 6416.1 mV, so 6400 still clears by 16 mV. **This holds for the MCU
  and the string at an interior temperature of 40 °C or less, and for 1000 h or less of VREFINT
  drift** (ruling F-R18, Task 8 review 1 I-2). The interior is allowed up to 66 °C (parent §5,
  §14). At 60 °C, E = 152.3 mV and the margin is 7.7 mV; at 66 °C, 155.8 mV and 4.2 mV. Both are
  before the warm FETs grow past their 40 °C figure. At 3000 h, linear past ST's 1000 h, the
  margin is 2.7 mV. The string's own life drift is not budgeted (TNPW: ≤ 0.05 % per 1000 h at
  full P70; this string runs at ~2 mW). So:
  - parent §12's thermal row feeds the measured interior back here. Above 40 °C the budget is
    recomputed and goes to the owner with `VBAT_OFF_MV`;
  - parent §9 compares `vbat=` against a meter at each tube change;
  - plan Task 16's O-1 fails a reading high by more than 141 mV: 160 mV less the 18.8 mV that
    bring-up cannot see (tempco 8.4, TCR 3.8, long-term 6.7).
  `tests/test_supervisor_battery.py` computes E from these terms (`vbat_error_terms_mv`).
- The runtime cost is unpriced, because no NP-F discharge curve is published. Parent §12's
  per-brand row now logs usable Ah down to 6.70 V, which prices it.
- The 135 mV is still the assumption it was (parent §5.4). Its main term, 100 mΩ for pack,
  plate and wiring, is unmeasured. If §12 measures more, the threshold has to move again.
- Since Step 9g fix round 1 (ruling R-L67) the three power-path FETs are the SiRA01DP,
  ≤ 8.2 mΩ at −4.5 V against the SI4435DDY's 35 mΩ (§12 below; round 0's SiR167DP was
  ≤ 9.3 mΩ). The same conditions give ~100 mV; parent §5.4 keeps 135 mV as a bound, so nothing
  below moves. The SI4435DDY terms below are history.

The text below is the analysis as escalated, at 6.55 V.

**The requirement.** VBAT_OFF − E − 135 mV ≥ 6.4 V. With `VBAT_OFF_MV` = 6550 that leaves
**15 mV**.

The 135 mV is a 25 °C, cold-fuse figure on an assumed 100 mΩ (parent §5.4). Parent §5.4's own
temperature terms take more of it:

- the SI4435DDY pair, about 6 % warm at 40 °C: ~4 mV per §5.4, or 2.8 mV recomputed at
  ΔI = 0.664 A;
- the fuse: about 1 mV.

That leaves **~10 mV** for E. Only the high-reading side matters, because a reading that is
too low only withholds ARM sooner.

**The worst case at 6.55 V**, with VDDA at +3V3's 3.503 V high corner (codes: VBAT_ADC 1914,
VREFINT 1382 at its 1.182 V minimum):

| Term | mV | Basis |
|---|---|---|
| String, 0.1 % | 9.8 | ratio sensitivity 1.5 × tolerance |
| String TCR, 25 ppm/°C over 25 → 40 °C | 3.7 | ERA-3AEB TCR; tracking not guaranteed |
| PA0 leakage, ±70 nA × 7.5 kΩ × 4 | 2.1 | Table 48 |
| `VREFINT_CAL` taken at VDDA 3.000 V ± 10 mV (±0.33 %) | 21.8 | Table 6 |
| `VREFINT_CAL` word rounding, ±0.5 LSB of 1608 | 2.0 | 12-bit word |
| `VREFINT` tempco: cal 30 ± 5 °C vs TJ 10–40 °C, 25 °C × 50 ppm/°C | 8.2 | Table 24, by design |
| `VREFINT` VDD coefficient: 3.0 V vs 3.503 V, 0.503 V × 1200 ppm/V | 4.0 | Table 24, by design |
| `VREFINT` long-term, 1000 ppm per 1000 h | 6.5 | Table 24, by design |
| ADC TUE on VBAT_ADC, 6.5 LSB / 1914 | 22.2 | Table 58 |
| ADC TUE on VREFINT, 6.5 LSB / 1382 | 30.8 | Table 58 |
| Noise after the ≥ 100-sample mean, 3σ (SNR 60 dB → 1.45 LSB rms per conversion) | 3.6 | Table 58 |
| Integer floors in `vbat_mv_from_adc` and the window mean | 0 high (−2 low) | `supervisor.py` |
| **Total, linear** | **114.8** | |
| Total, root-sum-square | 46.7 | |
| *Not stated by ST:* the ADC error in ST's own acquisition of `VREFINT_CAL` ("raw data acquired"), if taken by this ADC: 6.5 LSB / 1608 | *26.5* | inferred from Table 58; linear total with it 141.3 |

**Every way of reading it fails.**

- The `VREFINT_CAL` term alone is 21.8 mV. The brief expected ±15 mV; Table 6's ±10 mV on
  3.000 V is ±0.33 %, which is 21.8 mV at 6.55 V.
- Either ADC TUE term alone also exceeds 15 mV.
- At 1 % the string alone would be 98 mV.
- No term was trimmed to make it fit, and `VBAT_OFF_MV` stayed 6550 until the owner ruled
  (R-L57). The ruling was F-R17 (above).

**Options for the owner** (costs as far as the documents go):

1. **Raise `VBAT_OFF_MV` to cover E.**
   - The threshold needed is 6400 + 135 + 5 + E:
     - ≈ **6660 mV** on the stated worst case;
     - ≈ 6690 mV with the inferred calibration term;
     - ≈ 6590 mV if a root-sum-square budget is accepted.
   - `VBAT_ON_MV` moves with it, to keep the 200 mV band.
   - Cost: runtime, which no document prices. No NP-F vendor publishes a discharge curve; a
     web search on 2026-12-06 found only retail listings, and the packs' own thresholds are
     unpublished (parent §5.4).
   - Parent §12 row 2 ("usable Ah to 6.55 V at 0.9 A") could also log Ah to 6.66 V, which
     would price this option per brand. (Taken: since F-R17 the row logs Ah to 6.70 V.)
   - No hardware change, and the +5 V LDO's margin only grows.
2. **A one-point bench calibration per board, at the threshold.**
   - Apply a known ~6.55 V (±1 mV meter) and store a gain word in flash. That cancels:
     - the string's tolerance;
     - `VREFINT_CAL`'s VDDA error and its acquisition error;
     - the calibration-temperature and VDD-coefficient terms;
     - the static TUE at that code.
   - What is left, linear:
     - TCR 3.7, `VREFINT` tempco over ±15 °C 4.9, long-term 6.5, noise 3.6, leakage 2.1,
       meter 1;
     - **≈ 22 mV**, or ≈ 15 mV without the long-term term.
     - Plus the ADC's drift with temperature after calibration, which ST does not publish.
   - It then needs `VBAT_OFF_MV` ≈ 6570 and a periodic recalibration for the long-term term.
   - Costs:
     - a calibration word and its guarded write (Task 15/16's flash log and command);
     - a §12 bench row per board;
     - a calibrated supply and meter.
3. **An external reference on VREF+ (LQFP48 pad 5 is its own pin), with option 2.**
   - On its own it does not close the budget: about 37 mV remains, because the VBAT
     conversion's own TUE is 19 mV at VREF+ = 3.0 V and the string is 9.8 mV.
   - With a bench calibration, the residual falls to about 9–10 mV, inside the 10 mV on
     paper. The ADC's post-calibration temperature drift is still unpublished.
   - Costs:
     - a ≤ 0.05 %, low-drift 3.0 V series reference and its decoupling, chosen against its own
       datasheet (none read here);
     - VREF+ must stay ≤ min(VDD + 0.4 V, 4.0 V) at every instant (Table 18), including
       power-up;
     - VREF+ ≥ 2 V (Table 56);
     - `vbat_mv_from_adc` changes from the VREFINT ratio to VREF+ directly.

Whichever option is taken, the 135 mV it budgets against is itself an assumption; §12 row 2
measures it per brand.

## 11. Status link and tube-reset button (firmware plan 2026-11-07, Task 10)

Built on the sensors sheet: `gen_juicer_sensors.py` `_place_status_link()` and
`_place_tube_reset()`. The refdes on the sheet as generated today are U57 (isolator), C101 and C102
(its decoupling; C102, on VCC2, is 1 µF), J12 (M8), R113 (TXD series), D10 (BAT54C) and D11
(TPD2E1B06) (the panel-pin protection, fix round 1 and re-review 1), and R114, C103, SW7 and R115 (button); refdes move whenever parts are
added, so find them by symbol. DigiKey stock and prices are from the DigiKey API on 2026-12-06 (US, USD).

### 11.1 The isolator: TI ISO7710DWR

**SUPERSEDED in Step 9o (§19): the status link is fiber; U57 is retired. Kept as the record.**


**Source.** TI SLLSER9E, "ISO7710 High-Speed, Robust EMC Reinforced and Basic Single-Channel
Digital Isolator", Rev. E (November 2016, revised December 2024). Fetched via DigiKey's
datasheet link on 2026-12-06; SHA-256
`42fc3c704c9ca0c451282373b4a7ffb22d4691d56029b2b485ab111f3cc431c5`.

| Question | Answer | Where |
|---|---|---|
| One channel, one direction? | "1 Forward, 0 Reverse" | Table 7-1 |
| Box side on +3V3, host side on 3.3 V or 5 V? | VCC1 and VCC2 each 2.25–5.5 V, independently | §5.3 |
| Output when the box side is unpowered? | **HIGH.** "When VCC1 is unpowered, a channel output assumes the logic state based on the selected default option. Default is High for ISO7710 and Low for ISO7710F." | Table 7-2 and its notes |
| Output when IN is open (PA2 from reset until USART2 is set up: analog, no pull)? | **HIGH.** "When IN is open, the corresponding channel output goes to the default logic state." | Table 7-2 |
| Barrier (DW-16) | VISO 5000 VRMS for 60 s (UL 1577); VIOWM 1500 VRMS / 2121 VDC; VIOTM 8000 VPK; RIO > 10¹² Ω at 500 V; CIO ≈ 0.4 pF | §5.6 |
| ESD | HBM ±6 kV all pins; CDM ±1.5 kV; IEC 61000-4-2 contact ±8 kV across the barrier | §5.2 |
| Decoupling | 0.1 µF VCC1–GND1 and VCC2–GND2 | Table 8-1 |
| DW pinout | VCC1 3; GND1 1, 7; IN 4; OUT 13; VCC2 14; GND2 9, 16; NC 2, 5, 6, 8, 10, 11, 12, 15 | §4 |

Functional isolation is all the link needs (plan, Global Constraints); the rating is stated,
not relied on for safety. **Never order the F suffix:** its default is LOW, a UART break that a
host would see whenever the box is off.

**Package.** DW (SOIC-16 wide), not D (SOIC-8, 3000 VRMS), on stock alone: DigiKey held 3953
of ISO7710DWR (296-45340-1-ND, cut tape; $2.14 at 1, $1.581 at 10) and none of ISO7710DR
($1.59). No installed KiCad symbol is a single-channel digital isolator (Isolator.kicad_sym's TI
parts are dual), so `wl-juicer:ISO7710DW` is generated by `gen_wl_juicer_lib.py`, IN typed
input and OUT output, on the stock `Package_SO:SOIC-16W_7.5x10.3mm_P1.27mm`
(`tests/test_custom_lib.py` checks the pins against both).

**Considered.** Skyworks (Silicon Labs) Si8610EC-B-IS (datasheet Si861x/2x Rev. B, September
2023, Table 3; SHA-256 `f8700ac212221b8705da7c0775ba8caa41a4b24852ed7efbd79171af29b376c6`):
default HIGH, 354 in stock at $2.17, a fit, and the second source. Its BB/BC suffixes default
LOW and are not. ADI ADuM110N0BRZ (8065 in stock, $2.52) was not used: its datasheet could not
be downloaded (analog.com refused the fetch), and the owner's rule is no part whose datasheet
has not been read.

**What it costs the battery** (parent spec §7.4; Task 5b's form). ICC1 at VCC1 = 3.3 V (§5.12):
0.5 mA typ / 1.2 mA max with IN HIGH; 1.6 / 2.4 mA with IN LOW; 1.1 / 1.8 mA at 1 Mbps. +3V3 is
a linear LDO off VBAT, so the pack supplies that current at ~7.4 V. Against the 0.88 A average
draw:

| Condition | Current (typ / max) | Power from the pack | Share of average draw |
|---|---|---|---|
| Idle, line HIGH (box on, cable attached or not) | 0.5 / 1.2 mA | 3.7 / 8.9 mW | 0.06 % / 0.14 % |
| 115200 baud, a 208-byte line each second (~1 % LOW) | +0.01 mA | — | no visible change |
| 115200 baud, a line every 50 ms (~22 % LOW, the busiest legal traffic) | 0.74 / 1.46 mA | 5.5 / 10.8 mW | 0.08 % / 0.17 % |
| 115200 baud continuous (~50 % LOW, a bound) | 1.05 / 1.8 mA | 7.8 / 13.3 mW | 0.12 % / 0.20 % |
| TX stuck LOW (a fault) | 1.6 / 2.4 mA | 11.8 / 17.8 mW | 0.18 % / 0.27 % |

At the idle typical, that is about 25 s of a 12–13 h runtime. The host side's ICC2, the
Schottky and the clamp are paid by the adapter, not the pack.

**Output undetermined at power-up.** Table 7-2 note (2): while VCC1 is between 1.7 and 2.25 V the
output is undetermined. A power-up or power-down can therefore put one stray byte ahead of the
next line; that line then fails the host's match and is lost, and `seq` shows the gap (the
interface note says so).

**Barrier on the board.** §5.6 gives CLR and CPG of 8 mm for DW. The isolation and the ≈ 0.4 pF
CIO hold only if no copper on any layer bridges between U57's pin rows, and the GND_ISO island
(U57 side 2, C102, D10, D11, R113, J12 pads 1–3) stays ≥ 8 mm from side-1 copper with the inner
planes cut back under it: a GND plane under the island adds tens of pF from the computer's earth
to the box's 0 V (2 cm² over 0.2 mm of prepreg is ≈ 39 pF). Parent §7.5 ISO-KO; main plan
Task 12. (J12's own footprint leaves ≈ 1.0 mm between its SH pads, on CHASSIS, and pads 1 and 3;
the part fixes that, and it is acceptable for functional isolation.)

### 11.2 What the line shows while the boot loader runs

AN2606 Rev 71, §47.1 Table 106 (pp.256–257) and Figure 63: on an empty flash, or after a reset
until the next power cycle (the loader's entry conditions on this part), the system boot loader
sets PA2 to USART2_TX, "alternate push-pull, pull-up", and PA3 to USART2_RX. It transmits nothing
until it receives 0x7F on PA3, which is `ABD_OUT_MCU`. PA3 idles HIGH, and drops LOW in each
QUIET window (QUIET turns `+5V_ABD`, and with it ABD_OUT's only pull-up, off), which PRIME and
PURGE can cause even in the loader (ARM_SW is LOW there, so no reward dose runs). No plausible
QUIET pattern forms 0x7F: that needs a LOW of length T followed exactly 8T later by another. On
loader V5.1/V5.2 a held LOW parks it in USART2 detection (AN2606 Table 107), which is harmless.
Anything it then sends is 8E1 ACK bytes at an autobauded rate, never a `JUICER` line. So the isolated
line idles HIGH, and the host, which counts only lines that start `JUICER` and carry a valid
CRC-8, sees silence; its 2500 ms rule reports the box unplugged or dead. Ruling F-R18's
boot-loader pin rule does not bind PA2: it covers outputs whose idle level arms, announces or
clears something, and a report line does none of those.

### 11.3 The connector: Amphenol LTW M8S-03PMMR-SF8001

**SUPERSEDED in Step 9o (§19): J12 is retired. Kept as the record.**


**Source.** Drawing M8S-XXPMMR-SF8001, Rev. C (2022-12-19); fetched from DigiKey's copy
(mm.digikey.com; Amphenol LTW's own link failed), SHA-256
`93be57e862630aa0a505e7490737dc888803affb2a5a3ed153244498ad5a17ed`. The drawing is an image; it
was read rendered. **The current revision is Rev D (2025-06-19)**, RS's copy (the plan's datasheets folder,
`amphenolltw-m8s/rs-A700000015088334.pdf`); every mechanical figure for J12 is cited from it (re-review 2,
N-7). Rev C and Rev D agree on the panel range (2.0–4.0), the O-ring, the 8.1 / 7.1 cut-out, 12.0 and 17.0,
"pcb thickness max: 1.6mm" and the 3P pin assignment; Rev D adds 6.3 (the seat to the axis), 3.35, 15.9 (Rev C:
16.0), IP69K mated and a 6P layout. Neither prints a pin-to-flange figure. The pin assignment below is read from
Rev C and is the same on Rev D's sheet 2. The nut torque, 4–6 kgf·cm, is printed only on Rev A (2016-01-20,
Farnell's copy `farnell-2258851.pdf`). In the same folder, `farnell-2258850.pdf` is the female M8S-XXPFFR
(Rev A) and `farnell-4783437.pdf` an M12 (M12A-XXPMMR-SF8001, Rev L): neither is this part.

- M8 × 1.0, 3-pin male, panel mount from the front with a nut, 90° PCB mount; panel 2.0–4.0 mm,
  PCB ≤ 1.6 mm; IP68 mated. Shield, ground legs and nut are metal.
- DigiKey 1754-M8S-03PMMR-SF8001-ND: 2125 in stock, $11.29 at 1, $9.597 at 10.
- KiCad: `Connector_Amphenol:Amphenol_M8S-03PMMR-SF8001` (installed; its own description links
  this drawing) with `Connector_Generic_Shielded:Conn_01x03_Shielded`. Footprint pad `SH` (both
  ground legs) is the shell, on `CHASSIS`, as each BNC shell is.
- **Pads to contacts, from the drawing** (settled in Task 10 review 1). "Pin Assignments Front
  View" numbers the 3P insert 3 upper-left, 1 upper-right, 4 bottom. The drawing's views of the
  mounted part show that insert turned 180°:
  - the front view (zone E, legs at the bottom) has the narrow pair of contacts on top, where
    the 4P assignment view has the wide pair (3, 1);
  - the back view (zone E7) draws the narrow pair's legs in front of the wide pair's, farther
    from the face; the section view (zone C5) puts their pin ends farther back;
  - the 4P PCB layout's far row (+1.95 mm) has the 2.15 mm spacing, the narrow pair.

  So the upper contacts bend down on the far row. In 3P the lone far hole, pad 2, is contact 4;
  seen from the face with the board below, pad 1 (KiCad −y) is contact 1 and pad 3 contact 3.
  **Pad 1 = contact 1 (brown) = `STATUS_VCC_ISO`; pad 2 = contact 4 (black) = `STATUS_TXD_ISO`;
  pad 3 = contact 3 (blue) = `GND_ISO`.** The cordset's female front view (Rev F p.2: 4 top,
  3 left, 1 right) is its mirror, as two mating faces must be, and both follow the M8 sensor
  convention. `tests/test_supervisor_sheet.py` pins all three pads; a swap of 1 and 3 fails it.
  The cut end is still beeped to J12's pads before it is wired, as bench confirmation (parent
  §12).

### 11.4 The panel-pin protection (fix round 1, ruling F-R20)

**SUPERSEDED in Step 9o (§19): no panel pin remains on the status link. Kept as the record.**


J12's pins are bare on the panel with the cable off (the receptacle is male), and the isolator's
side-2 pins rate HBM ±6 kV only: SLLSER9E §5.2's IEC ±8 kV is "applied across the barrier with
all pins on each side tied together", not pin to GND2. So J12 gets what R-L62 gave each BNC,
series resistance and a clamp, all on the isolated side and clamped to `GND_ISO`, never to `GND`
or `CHASSIS` (`tests/test_supervisor_sheet.py` holds that the isolator is the only part with pins
on both sides).

**Series resistor, 1 kΩ 0603, U57 OUT → J12 pad 2** (`STATUS_OUT_ISO` → `STATUS_TXD_ISO`). It
bounds what an ESD event, a reversed cable, or a 3.3 V-only host RX on a 5 V supply can drive
into OUT. At 115200 baud, ≈ 250 pF of cable and host input gives τ ≈ 0.25 µs against an
8.68 µs bit.

**ESD array: TI TPD2E1B06DRLR.** Source: TI SLVSC77D, "TPD2E1B06 Dual-Channel High-Speed ESD
Protection Device", Rev. D (August 2013, revised April 2016), fetched from ti.com on 2026-12-06,
SHA-256 `dcc0da39a5619bf84ec04956b7779a5f17969728738889cf6c318053fac46644`.

| Question | Answer | Where |
|---|---|---|
| IEC 61000-4-2 | ±10 kV contact, ±15 kV air (above ES-001's 8 kV) | §6.2 |
| Bidirectional? | yes: "2 channels of back-to-back diodes", IOA1–IOA2 (pins 1–5) and IOB1–IOB2 (pins 2–4) | §8.1; p.1 schematic, Figure 13, §6.3 VIO row ("Pin IOA1 to IOA2; Pin IOB1 to IOB2") |
| Working voltage | VRWM 5.5 V; VIO −5.5 to +5.5 V; VBR 7–9.5 V at 1 mA | §6.3, §6.5 |
| Leakage | 10 nA max (1 typ) at 2.5 V | §6.5 |
| Capacitance | 0.85 pF typ (lines on 2 and 5) | §6.5 |
| Clamp | 11 V at 1 A, 15 V at 5 A TLP; RDYN 0.9 Ω | §6.5 |
| Wiring | Routing Option 1: GND on pins 1 and 4, lines on 2 and 5; NC 3, 6. So it clamps pin 5 (VCC) to pin 1 and pin 2 (TXD) to pin 4 | Figure 13, §5 |

- Why bidirectional: a reversed cable puts the cable's VCC at −3.3 to −5.5 V against `GND_ISO`. A
  unidirectional array (the installed TPD2E2U06, say) would forward-conduct across the adapter's
  supply there; this one sits inside its ±5.5 V. A 5 V adapter stays at or under VRWM: USB 2.0
  allows ≤ 5.25 V, and a USB Type-C source's vSafe5V up to 5.5 V, exactly VRWM and still below
  VBR's 7 V minimum, so it does not conduct.
- What the line tolerates: 10 nA is 10 µV across the 1 kΩ, and 0.85 pF is nothing at 115200.
- Placed within 10 mm of J12 (parent §7.5 ES-001; main plan Task 12).
- Package DRL (DRL0006A, JEDEC MO-293 variation UAAD, its note 4) = KiCad's stock
  `Package_TO_SOT_SMD:SOT-563`. No installed symbol, so `wl-juicer:TPD2E1B06` is generated
  (`tests/test_custom_lib.py` checks it against both).
- DigiKey 296-37298-1-ND (cut tape): 9203 in stock, $0.89 at 1, $0.551 at 10 (and 367 133 in
  bulk).

**Reverse-cable guard and clamp: Nexperia BAT54C,215, anode 1 on J12 pad 1, anode 2 on
`GND_ISO`, common cathode on VCC2** (`STATUS_VCC_ISO` → `STATUS_VCC2_ISO`, with C102 after it;
re-review 1, N-3, in place of fix round 1's single BAT54,215). Table 2: "1 anode (diode 1),
2 anode (diode 2), 3 common cathode". Same SOT-23 footprint and the same data sheet as the
sequencer's damping diodes: Nexperia BAT54 series product data sheet, Rev. 5 (5 October 2012),
SHA-256 `5b473320b8a6d9c9f3db43c089fc2c58626c7a1a5ed6af1f96d3c02e1ebdb763` (Nexperia's server
refused a fresh fetch on 2026-12-06; this session's earlier copy was used).

- Why: reversed, the cable's VCC sits at −3.3 to −5.5 V against `GND_ISO`; VCC2's absolute
  minimum is −0.5 V (SLLSER9E §5.1), and without a guard the current would be limited only by
  the adapter. Diode 1 is then reverse-biased (VR 30 V, Table 5) and passes only its leakage
  (Table 7: IR ≤ 2 µA at 25 V, 25 °C; Fig 2: ≈ 25 µA at 5 V, 85 °C). Diode 2 carries that
  leakage and holds VCC2 at its own forward drop: ≤ ≈ 0.16 V (Fig 1: ≈ 0.16 V at 0.1 mA, 25 °C,
  its lowest plotted current; ≈ 0.06 V at 85 °C), inside the −0.5 V limit. Fix round 1's
  single diode left that leakage to the isolator's own GND2–VCC2 junction, which SLLSER9E does
  not document (Task 10 re-review 1's reversed-cable table). In use diode 2 is reverse-biased
  by VCC2 (≤ 5.5 V against VR 30 V) and leaks sub-µA (Fig 2, 25 °C).
- **VCC2 margin, 3.3 V adapter.** Load: ICC2 ≤ 1.2 mA at 3.3 V and at 2.5 V, DC and up to 1 Mbps
  (SLLSER9E §5.12, §5.14), plus ≤ 0.1 mA allowed for the host's input: 1.3 mA. VF at 1.3 mA
  ≤ 329 mV at 25 °C (Table 7: 320 mV at 1 mA, 400 mV at 10 mA, log-interpolated). Fig 1's
  typical curves fall ≈ 1.5 mV/°C at 1 mA between 25 and 85 °C; Fig 1 has no curve below
  25 °C, so extrapolated to the 10 °C floor of the lab's 25 ± 15 °C (parent §6.4's temperature
  basis), VF ≤ ≈ 352 mV. With the adapter at 3.3 V − 10 % = 2.97 V (the lower bound of
  SLLSER9E's own 3.3 V tables): **VCC2 ≥ 2.62 V, 0.37 V above the 2.25 V minimum** (§5.3). Hot,
  VF only falls.
- **VOH margin.** At VCC2 = 2.62 V the 2.5 V table applies: VOH ≥ VCC2 − 0.2 V at −1 mA
  (§5.13). The host's input draws far less; 0.1 mA through the 1 kΩ is another 0.1 V. The host
  sees **≥ 2.32 V**. **Assumed host VIH: 0.7 × its own I/O supply** (the CMOS figure), with that
  supply the adapter's VCC pin (M-7a: the interface note says to take VCC from the adapter's
  I/O-level supply): 0.7 × 2.97 = 2.08 V, **a 0.24 V margin**. It grows with the supply:
  VOH_host − VIH = 0.3 × V_adapter − 0.65 V. A TTL-threshold input (VIH 2.0 V) has more.
- DigiKey on 2026-12-06: **BAT54C,215** (1727-2902-1-ND, cut tape) 243 259 in stock, $0.15 at
  1, $0.093 at 10; **BAT54C,235**, the same part on a 10 000-piece 13-inch reel
  (1727-1867-1-ND), 35 745 in stock, $0.14 at 1, $0.087 at 10. Either is the part (Task 11's
  BOM lock). (The sequencer's two single BAT54,215 are still at 0, with BAT54,235 at 7900.)
- KiCad: `Diode:BAT54C` (pins 1, 2, 3 passive; anode 1, anode 2, common cathode, as Table 2) on
  `Package_TO_SOT_SMD:SOT-23`.

**VCC2 capacitor: 1 µF 16 V X7R 0603, Murata GCM188R71C105KA64D** (C102; re-review 1, N-2, in
place of 100 nF; Table 8-1's 0.1 µF is a minimum). Source: Murata reference sheet
GCM188R71C105KA64-04A ("specifications ... as of Apr.8,2026"), fetched from DigiKey's datasheet
link on 2026-12-06, SHA-256 `0f79179df5733be0f8754ee0cc563c7f10c1ebb7abfadee226e1a6163ffdbecd`.

- Why: with the cable off the isolated island is unpowered and C102 sits at 0 V. A strike that
  enters at pad 1 charges C102 through BAT54C diode 1 until the TPD2E1B06's VCC channel
  conducts, at VBR 7–9.5 V (SLVSC77D §6.5); its clamp is 11–15 V at 1–5 A TLP. VCC2's absolute
  maximum is 6 V (SLLSER9E §5.1), and nothing but VCC2 itself discharges C102. 8 kV on
  IEC 61000-4-2's 150 pF is 1.2 µC: 12 V on 100 nF, ≤ 1.2 V on 1 µF. The reference sheet warns
  that X7R capacitance falls with DC voltage (§5, "DC Voltage and AC Voltage Characteristic")
  but plots no curve for this part; starting from 0 V, even half the value leaves ≤ 2.4 V.
  Likelihood is low in any case: the M8's male pins sit inside its metal barrel, so a strike
  normally lands on the shell (CHASSIS).
- Rating: DC 16 V (≥ 10 V asked), X7R ±15 % over −55 to 125 °C ("Rated Value"); voltage proof
  250 % (item 21); IR > 500 Ω·F at 25 °C (item 19), i.e. > 500 MΩ, nA from the adapter.
  AEC-Q200 Rev. D.
- Hot-plug and the BAT54C's surge: 1 µF to 5.5 V is 5.5 µC. Even at diode 1's IFSM of 600 mA
  (Table 5: square wave, tp < 10 ms) that charge passes in 9 µs, three decades inside the
  rating's 10 ms; an RC charge's ∫i²dt = C·V²/2R is 3 × 10⁻⁶ A²s at 5 Ω, under a thousandth of
  600 mA for 10 ms (3.6 × 10⁻³ A²s). To the adapter it is an ordinary 1 µF load. The power-up
  time constant, ≈ 5 µs, is nothing to the link.
- DigiKey 490-5241-1-ND (cut tape): 599 820 in stock, $0.15 at 1, $0.082 at 10. TDK
  C1608X7R1C105K080AC (410 399) and KEMET C0603C105K4RACTU (2 575 779) are the same value,
  rating and size in stock; their datasheets were not read. Value string `1uF 16V X7R`, as the
  power sheet's C14.

### 11.5 The cable: Amphenol LTW M8S-03BFFM-SL7Dxx

**SUPERSEDED in Step 9o (§19): the status line leaves on fiber. Kept as the record.**


**Source.** Drawing M8S-XXBFFM-SL7DXX, Rev. F (2022-12-20), SHA-256
`3a77f4d20f50899a93b1f85392994c801a14a461f9abaa3e700e0b7ec10dd7a7`; read rendered.

- M8 3-pin female, straight, cordset to free leads; 1 brown, 3 blue, 4 black, plus an overall
  braid; AWG 24; OD 4.6 mm; UL2517 PVC; nut and shield metal.
- The braid is bonded at the box only (through the coupling nut and the receptacle's shell). At
  the computer it is cut back and insulated, never put on the adapter's ground. Routed with the
  coaxes.
- DigiKey: SL7D01 (1 m) 10 in stock, $13.63; SL7D02 and SL7D03 none in stock ($13.081 and
  $14.851, MOQ 10); SL7D05 ≈ $18.18, none in stock. Length is the floorplan's to set.
- The drawing does not state braid-to-nut continuity in words; parent §12 measures it.

### 11.6 The tube-reset switch: Omron (Aratas) B3F-1002-G

**Source.** Omron B3F catalogue, Cat. No. A070-E1-08, SHA-256
`be9cf69e5f43fb7689448a2097c19858e5643c0e2e49cd77d018881543e27a1f`.

- 6 × 6 mm through-hole tactile, 4.3 mm, 1.76 N, gold-plated contacts.
- B3F-G rating 100 µA–50 mA at 3–24 VDC: the 10 kΩ pull-up's 0.33 mA at 3.3 V is inside it. The
  silver B3F-1000 (13 758 in stock, $0.35) is rated from 1 mA and is not used.
- Bounce 5 ms max; ambient −25 to +70 °C (the interior is allowed 66 °C, parent §5); contact
  resistance 100 mΩ max.
- 10 kΩ × 100 nF = 1 ms against the 5 ms bounce and the firmware's 2000 ms hold. All three sit
  on `TUBE_RESET_SW`, which reaches PB15 (`TUBE_RESET_N`) through 1 kΩ (review 1, M-9, fitted by
  ruling): an operator touches the switch with the lid open, and the 1 kΩ bounds what an ESD
  event there drives into the pin.
- DigiKey SW787-ND: 593 in stock, $3.17 at 1, $2.655 at 10.
- KiCad: `Switch:SW_Push` on `Button_Switch_THT:SW_PUSH_6mm_H4.3mm`.
- Recessed inside the lid, reachable only with it open: main plan Task 12 (floorplan) and Task
  14 (chassis) place it; firmware Task 17 carries the note.

### 11.7 How the datasheets were read

The kicad-happy datasheets skill was loaded; its extraction pipeline (`plan_extraction.py`) was
not run. Each PDF was read directly (`pdftotext`, and `pdftoppm` for the two image-only Amphenol
drawings and the BAT54's Fig 1), and every figure above is quoted from the page cited.

## 12. The battery power path, hardened (Step 9g, rulings R-L63 and R-L67)

Built on the power sheet: `gen_juicer_power.py` (Q1, `place_powerpak_pfet()` for the two
ideal-diode FETs, `_place_power_path_protection()`). As generated today the new parts are R14,
C29, C30 (Q1's soft-start), D2, D3 (the surge Schottkys) and R15, R16 (the gate resistors, fix
round 1); Q1, Q2 and Q5 changed part. Refdes move whenever parts are added, so find them by
role (`tests/test_power_path.py` does). DigiKey API, 2026-12-06 (round 0) and 2026-12-07 (fix
round 1; US, USD, cut tape). Why each exists, and the simulation behind each figure: parent
spec §7.3, §14 and `hardware/spice/power_path.py`.

### 12.1 The three P-FETs: Vishay SiRA01DP-T1-GE3 (Q1 and both ideal-diode FETs)

Fix round 1 (ruling R-L67) replaced round 0's SiR167DP. The ruling's criteria, in order:
VCELL ≥ 2.5 V through a plate short; the event inside the FET's pulse rating at the VGS it
actually has, with Tj from Vishay's thermal RC model; RDS(on) is not one.

- Data sheet: Vishay document 75510, S17-1412-Rev. A (11-Sep-17),
  https://www.vishay.com/docs/75510/sira01dp.pdf. VDS −30 V; **VGS +16 / −20 V**; **IDM −150 A
  at t = 100 µs**; RDS(on) ≤ 4.9 mΩ at −10 V, **≤ 8.2 mΩ at −4.5 V**; VGS(th) −1.0 to −2.2 V;
  **Ciss 3490 pF, Crss 70 pF** typical at −15 V; Qg 27 nC typical at −4.5 V; IDSS ≤ −15 µA at
  70 °C; RthJA 20 / 25 °C/W (t ≤ 10 s); PowerPAK SO-8, S pins 1–3, G 4, D 5–8 and the pad.
- SPICE: Vishay's own PSpice subcircuit and thermal RC networks,
  https://www.vishay.com/docs/78229/sira01dp_ps_reva.zip (ECN S17-1635 Rev. A), adapted for
  ngspice as `hardware/spice/vishay_sira01dp.lib` (syntax, plus the body diode's grading
  coefficient 1 → 0.999, which ngspice cannot take at exactly 1; its header says why that is
  immaterial) and `vishay_sira01dp_zth.lib` (values unchanged). Headers carry the SHA-256s.
- KiCad: stock `Transistor_FET:Si7141DP` (P-channel PowerPAK SO-8: S 1–3, G 4, D 5) on
  `Package_SO:PowerPAK_SO-8_Single`, Value `SIRA01DP-T1-GE3`.
- DigiKey SIRA01DP-T1-GE3CT-ND: **16,552 in stock, Active, US$2.46 (1), US$1.578 (10)**; ×3.
- The comparison (`power_path.py --compare`; plate short on the supplying pack and with the
  packs sharing; lead 25 nH–2 µH; the LTC4412HV's typ/slow/fast corners; the 1 kΩ gate
  resistors; every Tj from 66 °C):

  | FET | VCELL min, slow / typ / fast (supplying pack) | Peak, 25 nH / 0.1 µH | VDS and VGS at the peak | Peak vs the 100 µs SOA line | Tj max | No GATE junction |
  |---|---|---|---|---|---|---|
  | **SiRA01DP** (maker's model) | **1.98–2.73 / 2.76–3.88 / ≥ 4.20 V** | 91.5 / 77.7 A | 2.0–5.7 V, −2.8 to −3.6 V | no 100 µs line drawn; inside the IDM (100 µs) region, 0.61× | 71.9 °C | **recovers** at every L |
  | SiR167DP, round 0 (maker's model) | 1.68–2.04 / 2.20–3.23 / ≥ 3.77 V | 90.2 / 78.1 A | 1.8–5.6 V, −2.7 to −3.7 V | up to 1.35× (25 nH), 1.05× (0.1 µH) | 72.5 °C | **latches** at 0.1–1 µH |
  | SiR1309DP (**proxy**, not the maker's) | 1.57–1.92 / 1.90–2.95 / ≥ 3.43 V | 96.0 / 82.2 A | 1.1–5.7 V, −2.8 to −4.2 V | not read | 72.0 °C (SiR167DP networks; optimistic) | not run |

  Every SOA reading is outside the chart's own condition: Vishay draws it for |VGS| at or
  above the RDS(on) specification point, 4.5 V, and these FETs conduct the peak at
  −2.8 to −3.7 V, saturated. The junction temperature from the maker's RC networks is the
  check that applies, and it is ≤ 72 °C for all three. Those networks assume a uniformly heated
die; below the zero-temperature-coefficient point (about −4 V VGS on the transfer chart), where
each FET conducts the peak, current can crowd into hot spots, so the margin to 125 °C, not the
72 °C figure itself, is what the choice relies on (Step 9g re-review 1, N-1). The SiR1309DP has no maker's model
  (Vishay's design-tools page lists none), so it was ranked on a scaled SiR167DP model and
  could not have been chosen on it; it ranked last on VCELL despite its lower Ciss (3250 pF),
  because its Crss (375 pF) is five times the SiRA01DP's.
- **Why this part.** It holds VCELL highest wherever VCELL falls furthest (a short on the
  supplying pack: every inductance and corner, equal at 2 µH fast), and it is the only one that
  recovers without the GATE junction; its 150 A IDM keeps the 1.5× margin down to 10 nH of lead
  (102 A at 1 nH). **It does not meet the ruling's first criterion**: no candidate keeps VCELL
  ≥ 2.5 V at the controller's slow corner, and 1.98 V is the best achievable here (parent
  §14). Its VGS rating is +16 / −20 V where the SiR167DP's was ±25 V; the bench holds every
  case to it, and the gate swings −8.3 to +1.6 V (Q1 on its 100 nF / 10 nF soft-start; the
  ideal-diode FETs under the LTC4412HV's 6.3–7.7 V clamp). Its SOA chart has no 100 µs line,
  only an "IDM limited" region (IDM being the t = 100 µs rating) out to 30 V; the peak sits
  inside it, but the chart does not answer the question at this VGS, which is why Tj does.
- Candidates read in round 0, all Vishay P-channel 30 V: Si4143DY (IDM −70 A at 300 µs),
  Si4425DDY (−50 A), Si4435FDY (−32 A), Si4483ADY (−70 A), Si4491EDY (−60 A at 300 µs),
  Si7143DP (−60 A), Si7149DP (−70 A), Si4153DY (−100 A at 100 µs), Si4151DY, SiR1309DP (−150 A
  at 100 µs, Ciss 3250 pF) and SiRA01DP; and Diodes DMP3011SSS (−90 A), DMP3021SSS (−128 A),
  both rated at a 10 µs pulse, not 100 µs. Fix round 1 also read Diodes DMP34M4SPS (IDM −350 A
  at a 380 µs pulse, but Qg 127 nC typical, ~4.7× the SiRA01DP's, and no maker's model the
  bench could run). Round 0 chose the
  SiR167DP (IDM −120 A, VGS ±25 V) for the lowest RDS(on) at −4.5 V among the ±25 V parts —
  a figure the design does not use (parent §5.4 keeps 135 mV as a bound) — and its 3.2× the
  SI4435DDY's input capacitance is what took VCELL below 2.5 V (review 1, I-4).
- Controllers (R-L63 options (i), (iii)): no linear, charge-pump-free P-FET controller of the
  LTC4412's class bounds the first microsecond (4412hvfs p.8, "Protection"; review 1, M-1);
  ADI's LTC4414 and LTC4416 data sheets could not be fetched from this network in round 0,
  and the owner is fetching them for round 2 (the bench's CONTROLLERS hook takes their
  models). Round 2 ran them; **Step 9m (ruling R-L75) replaced the LTC4412HV with the LTC4414**,
  §12.6.

### 12.2 The surge Schottkys: onsemi MBRS540T3G (one from GND to each fused PACK_x)

- Data sheet: onsemi MBRS540T3/D, Rev. 13 (February 2026),
  https://www.onsemi.com/pdf/datasheet/mbrs540t3-d.pdf. VRRM 40 V; IF(AV) 5 A; IFRM 10 A;
  **IFSM 190 A** (60 Hz half-sine); VF ≤ 0.50 V at 5 A, 25 °C; iR ≤ 0.3 mA at 40 V, 25 °C
  (Figure 4 at 8.4 V: ~60 µA at 25 °C, ~0.5–0.7 mA at 66 °C, ~4–5 mA at 100 °C); SMC.
- SPICE: onsemi publishes no model on the part's page; `power_path.py`'s MBRS540 is a fit to
  the 25 °C Figure 2 maximum curve and the table's 0.50 V at 5 A (stated in the bench).
- Duty here: at most 21.5 A (1 µH, fast corner) and 0.40 mC per plate short, against 190 A for
  a ~8.3 ms half-sine; PACK_x stays ≥ −0.80 V against the LTC4412HV's −14 V VIN minimum (it
  reached −14.5 V at 2 µH without it); the LTC4414's VIN minimum is the same −14 V (4414fc p.2).
- Leakage (review 1, M-5): ~60 µA per diode at 8.4 V and 25 °C, but ~0.5–0.7 mA at the
  66 °C interior and ~4–5 mA at 100 °C (Figure 4), against the 40 kΩ PACK_x_SENSE string's
  ~210 µA. It loads the pack, not the reading (the string reads PACK_x itself): a drain only
  while the box is warm, which is while it runs (the 0.7 A hold dwarfs it). An empty slot's
  PACK_x is held nearer 0 V by it, so the empty-slot reading only gains. That is not credited:
  no data sheet guarantees a minimum leakage, so the empty-slot figure and the reader's 3.00 V
  threshold (ruling R-L76) are computed without it (parent §7.3).
- Placement (review 1, M-5; main plan Task 12): at its pack node, beside its controller's VIN
  (U4/U5 pin 7, the LTC4414 since Step 9m) and the FET's drain, with the shortest GND return the layout allows. The bench models it
  with no inductance, so the −0.81 V PACK_x figure assumes that.
- KiCad: stock `Device:D_Schottky` (1 = K, 2 = A) on `Diode_SMD:D_SMC`.
- DigiKey MBRS540T3GOSCT-ND: **71,977 in stock, Active, US$1.06 (1), US$0.66 (10)**; ×2.

### 12.3 Q1's soft-start: 100 kΩ, 100 nF 50 V X7R, 10 nF 50 V X7R (0603)

Values are on the sheet as `100k`, `100nF 50V X7R`, `10nF 50V X7R`, on the house 0603
footprints; the MPNs below are examples priced for the cost line, not fixed.

- 100 nF 50 V X7R 0603, Murata GCM188R71H104KA57D: DigiKey 490-4779-1-ND, 892,495 in stock,
  US$0.20 (1). 10 nF 50 V X7R 0603, Murata GCM188R71H103KA37D: 490-4778-1-ND, 4,215,540 in
  stock, US$0.12 (1). 100 kΩ 1 % 0603, Panasonic ERJ-3EKF1003V: P100KHCT-ND, US$0.10 (1);
  the API returned no stock figure for it (nor for Yageo RC0603FR-07100KL), so stock is
  unconfirmed for the resistor; any 100 kΩ 0603 serves.
- Why 50 V: the gate-to-drain cap sees up to VCELL (8.45 V) and, in a plate short, VGS of
  Q1 reaches about −8.3 V; 50 V X7R keeps the DC-bias loss small at 8 V.

### 12.5 The gate resistors: 1 kΩ 0603 from each controller's GATE to its FET's gate (R15, R16)

**Kept at Step 9m (ruling R-L75), with the LTC4414**, though the reason below was the
LTC4412HV's and does not arise with it (ADI's LTC4414 model holds GATE ≥ +3.9 V through every
counted plate short). Kept because every LTC4414 run but three has them, so they are the
circuit the evidence describes; because in forward regulation they drop ≤ 0.5 V (IG(SNK)
≤ 500 µA) or ≤ 25 mV (IG(SRC) ≤ 25 µA) against an 8–9 V clamp (4414fc p.3); and because
deleting them would renumber every later resistor by −2. Their cost with the LTC4414, from the
three runs without them: a higher reverse peak (65.2 against 48.7 A at 0.1 µH) and a longer
feed (5.9 against 4.1 µs), inside the 100 A held; at 10 nH the kept circuit peaks at 93.8 A,
6 % under parent §12's 100 A fail line, and no run without them exists there. Their function
can be removed without renumbering: fit 0 Ω in the same places (review 1, M-5). Parent §7.3 has the figures. What follows is
the Step 9g record, for the LTC4412HV.

Fix round 1 (ruling R-L67 (2), review 1 I-5). Value `1k` on the house 0603 footprint, like the
board's other resistors. In a plate short at the controller's slow corner, the FET's gate
charge drags the GATE pin below its −0.3 V absolute minimum; 1 kΩ cuts the pin's current
about ten times (0.2 µH: 1.31 → 0.14 mA with the SiRA01DP) and adds no leakage to GND, so the
LTC4412HV's IG(SRC) (1 µA minimum) and the reverse-current figure are untouched. It costs
~10 µs of slow-corner feed at 0.2 µH (31 → 41 µs), and 1 V across it while the controller's
~1 mA turn-off current flows (the pin side rises, the FET's gate follows within ~3.5 µs,
1 kΩ × 3.49 nF). Parent §14 has the table with and without it. Dissipation: ≤ 1 mW.
Example, priced for the cost line: Panasonic ERJ-3EKF1001V, DigiKey P1.00KHCT-ND, 3,685,095 in
stock, Active, US$0.10 (1); any 1 kΩ 0603 serves.

### 12.6 The ideal-diode controllers: ADI LTC4414IMS8#TRPBF (U4, U5), Step 9m

Ruling R-L75 (the owner, 2026-12-08, after Step 9g round 2) replaced both LTC4412HVs
(LTC4412HVIS6#TRMPBF, TSOT-23-6, Step 9e) with the LTC4414, which §14 of the parent spec had
recommended: on ADI's own models the LTC4412 lets VCELL fall below its 2.5 V range in a plate
short, and the LTC4414 turns the shorted pack's FET off with VCELL ≥ 5.70 V. Why, and the
figures: parent spec §7.3 and §14.

- Data sheet: ADI LTC4414, `4414fc.pdf` (Rev C),
  https://www.analog.com/media/en/technical-documentation/data-sheets/4414fc.pdf — the copy in
  this plan's datasheets folder (not committed: ADI's), the same file DigiKey's listing links.
  Operating range **3–36 V on VIN and/or SENSE**; VIN −14 to 40 V absolute, SENSE −14 to 40 V,
  CTL and STAT −0.3 to 40 V, GATE −0.3 V to the higher of VIN and SENSE + 0.3 V (p.2); VFR and
  VRTO 10–32 mV; IQFL **31 typ / 60 max µA**, IQFH 36 / 61 µA; ILEAK −10 to +1 µA at 25 °C
  (p.2; the maximum has no full-range bullet, and p.4 G04's typical curve runs about −1.3 µA at
  25 °C, −1.45 µA at 66 °C, −1.6 µA at 125 °C); IG(SRC) −25 to −7 µA, IG(SNK) 190–500 µA, VG(ON) clamp 8–9 V, **tG(OFF) ≤ 20 µs into
  17 nF**, tG(ON) ≤ 600 µs (p.3); STAT IS(OFF) ±1 µA, IS(SNK) 50–200 µA; CTL VIL 0.35 V, VIH
  0.9 V, 3.5 µA pull-down (p.3, p.8); θJA 200 °C/W, TJMAX 125 °C (p.2).
- Pinout (p.2, MS8 top view): **1 STAT, 2 CTL, 3 GND, 4 NC, 5 NC, 6 SENSE, 7 VIN, 8 GATE**.
- Package (p.12, MS8, LTC DWG 05-08-1660): body 3.00 ± 0.102 × 3.00 ± 0.102 mm, 4.90 ± 0.152 mm
  across the leads, 1.10 mm max high, 0.65 mm pitch, leads 0.22–0.38 mm wide; **no exposed
  pad**. Recommended pads 0.889 ± 0.127 × 0.42 ± 0.038 mm, ≥ 5.23 mm across, 3.20–3.45 mm
  between.
- KiCad: this project's own symbol `wl-juicer:LTC4414` (`gen_wl_juicer_lib.py`; KiCad's library
  has the LTC4412 but not the LTC4414) on its own land `wl-juicer:MSOP-8_3x3mm_P0.65mm_ADI-MS8`
  (`gen_wl_juicer_footprints.py`: pads 0.89 × 0.42 mm, centres ±2.17 mm, SMD), checked against
  the data sheet by `tests/test_custom_lib.py`. KiCad's stock `Package_SO:MSOP-8_3x3mm_P0.65mm`
  uses IPC-derived 1.625 × 0.4 mm pads, not the maker's.
- Wiring (Figure 5, p.11, one per pack): VIN 7 = `PACK_x`, SENSE 6 = `VCELL`, GATE 8 =
  `PACK_x_GATE`, GND 3 and **CTL 2 to GND**; **STAT 1 open** (open drain, nothing reads it);
  NC 4 and 5 open. `tests/test_power_path.py` pins it.
- Orderable, DigiKey API 2026-12-08 (US, USD; ProductStatus for each):

  | MPN | Grade | Status | Stock | Price (1) |
  |---|---|---|---|---|
  | **LTC4414IMS8#TRPBF** (chosen; cut tape LTC4414IMS8#TRPBFCT-ND) | I, −40 to 125 °C | Active | **6,057** | **US$7.57** (US$5.847 at 10) |
  | LTC4414EMS8#TRPBF | E, −40 to 85 °C | Active | 4,780 | — |
  | LTC4414EMS8#PBF | E | Active | 1,161 | — |
  | LTC4414IMS8#PBF | I | Active | 200 | — |

  The I grade because it has the most stock and the wider range; #TRPBF is tape and reel, which
  PCBWay's turnkey assembly takes by MPN. MSL 1, RoHS3. ×2.
- What it costs against the LTC4412HV: quiescent current up to ~3× (31 / 60 µA against
  11 / 19 µA), drawn box ON or OFF; an empty slot's `packs=` figure up to ~0.50 V at 25 °C and
  ~1.55 V at 66 °C from data sheet maxima (ILEAK 10 µA, 20 µA taken hot, against the
  LTC4412HV's 3 µA, with the SiRA01DP's IDSS of 15 µA at 70 °C), which moved the reader's
  threshold from 1.00 V to 3.00 V (fix round 1, ruling R-L76; parent §7.3); an MSOP-8 in place of a TSOT-23-6; and pack A's takeover and two
  packs sharing, which ADI's model cannot run, measured on the board instead (parent §12).

### 12.4 How the datasheets were read

As §11.7: each PDF read directly with `pdftotext`, and `pdftoppm` for the SiR167DP's and
SiRA01DP's figures (both SOA charts at 300 dpi) and the MBRS540T3's Figures 2 and 4; every figure above is quoted from the page cited. The
Littelfuse MINI 297 sheet (REV11042021) was re-read for the fuse terms: typical melting I²t
9.4 A²s for the 0297003, and 0.03–0.1 s opening at 600 % of rating.

## 13. The BNC input and witness couplers (Step 9h, rulings R-L65 and R-L66)

**SUPERSEDED in Step 9o (§19): U6 and U9 are retired. Kept as the record.**


### 13.1 The input's two resistors: 1 % parts (R17, R18)

`R17` (100 Ω, the series resistor after `FB1`) and `R18` (3.6 kΩ, `U6`'s LED resistor) are now
Value `100 1%` and `3.6k 1%`, on the house 0603 footprint, following §10.5's precedent: a
tolerance the design relies on is written into the Value, where the BOM carries it. The
kiosk's bounded drive (spec §4.1; `hardware/spice/bnc_loops.py` case `I_kiosk_bounded`) takes
both at +1 % and comes to 0.613 mA, ≥ 0.61 mA; at 5 % it would be ~0.59 mA. DigiKey API,
2026-12-07, examples priced for the cost line, not fixed:

| MPN | Description | Status | Stock | Unit price (qty 1) |
|---|---|---|---|---|
| Panasonic ERJ-3EKF1000V | 100 Ω ±1 % 1/10 W 0603 (P100HCT-ND) | Active | 2,181,627 | $0.10 |
| Panasonic ERJ-3EKF3601V | 3.6 kΩ ±1 % 1/10 W 0603 (P3.60KHCT-ND) | Active | 45,353 | $0.10 |

Any 1 % 0603 of these values serves. `R23` (the witness's 100 Ω) is not in the bounded
case and keeps its plain Value.

### 13.2 OPEN BOM-LOCK ITEM: the TLP291(SE data sheet (U6, U9)

**Before BOM lock, re-read Toshiba's current `TLP291(SE` data sheet and confirm the figures
below against it** (ruling R-L66). The schematic Value is `TLP291(GB,E)`, after the
2014-09-22 data sheet the spec cites, which is watermarked "Not Recommended for New Design".
The orderable parts are the `(SE` series: DigiKey API, 2026-12-07, **`TLP291(GB,SE`**
(TLP291(GBSE-ND) Active, 51,197 in stock, $0.53, and **`TLP291(GB-TP,SE`** (tape and reel)
Active, 428,004, $0.56. DigiKey links the 2019-07-08 data sheet. Toshiba's product page lists
a newer one, "Sep 2026". Its direct download is refused to scripts here (HTTP 403); it was
fetched once through a web fetch on 2026-12-07 and read with `pdftotext`, and `pdftoppm` for
pp.6–7: **TLP291(SE, 2026-09-30, Rev.3.0, 15 pages** (PDF title `TLP291(SE_E_20260929`).

What it says against the figures the design relies on (spec §2.3, §4.1; rulings R-L61, R-L65,
R-L66):

| Figure | 2014-09-22 (cited) | 2026-09-30 Rev.3.0 | Matters to |
|---|---|---|---|
| Rank GB CTR, IF 5 mA, VCE 5 V | 100–400 % | **100–600 %** | U9's sink (min unchanged) |
| Saturated CTR, IF 1 mA, VCE 0.4 V, Rank GB | ≥ 30 % (typ 60) | ≥ 30 % (typ 60), now listed for GR, GB, BL, GRL, GRH, BLL | U6's guarantee; R-L65's aged sink |
| VCE(sat), IC 0.2 mA, IF 1 mA, Rank GB | ≤ 0.3 V (typ 0.2) | ≤ 0.3 V (typ 0.12) | the witness LOW |
| VCE(sat), IC 2.4 mA, IF 8 mA | ≤ 0.3 V | ≤ 0.3 V | the witness LOW |
| VF, IF 10 mA | 1.1 / 1.25 / 1.4 V | 1.1 / 1.25 / 1.4 V | the kiosk's bounded drive |
| VR / IF / Topr | 5 V / 50 mA / −55 to 110 °C | same | D4's reverse clamp |
| Dark current, VCE 48 V, 25 °C | ≤ 0.08 µA | ≤ 0.08 µA (typ 0.001), p.2 §7 | the released witness HIGH (§13.3) |
| Dark current, VCE 48 V, 85 °C | ≤ 50 µA (typ 2) | ≤ 50 µA (typ 1), p.2 §7 | the released witness HIGH (§13.3) |
| IC(off), VF 0.7 V, VCE 48 V | ≤ 10 µA | ≤ 10 µA | — |
| ton / ts / toff, RL 1.9 kΩ, IF 16 mA (typ) | 2 / 30 / 60 µs | **0.5 / 25 / 40 µs** | reference only |
| Switching time vs RL, toff at 100 kΩ (curve) | ≈ 2 ms (spec §4.1) | **≈ 1 ms** (Fig. 11.14) | spec §3.1's ≥ 5 ms LOW |
| VCE(sat)–Ta, IF 1 mA (curve), 25 → 66 °C | ≈ ×1.20 | ≈ ×1.2 (Fig. 11.10, read by eye) | the hot case |
| IC–Ta, IF 1 mA (curve), 25 → 66 °C | ≈ ×0.75 | ≈ ×0.75–0.8 (Fig. 11.13, read by eye) | the hot case |
| CTR ageing | none stated | **none stated** | R-L65 uses AKX00788's Dt 0.5 |

**Result: every guaranteed figure the rulings rely on is unchanged.** The data sheet still
publishes no ageing figure, so Dt = 0.5 remains the application note's (AKX00788 Rev.3.0,
p.12). Two differences are recorded here and not acted on (no redesign in Step 9h): Rank GB's
CTR maximum rises to 600 % (no DC figure the design uses is a CTR maximum, since forced-ratio
and saturation arguments only gain from a higher CTR; but spec §4.1's toff is a typical
curve at IF = 16 mA, which says nothing about a 600 % part that saturates deeper, so spec §12's
per-board input row measures toff on every board, review 1, M-1); and the reference
switching curves are faster, so spec §4.1's "turn-off about 2 ms" and spec §3.1's ≥ 5 ms rule are now
conservative against the newer typical curve, not wrong. Both are typical curves, and neither
data sheet states switching time against CTR rank. **The PDF is saved** at
`.superpowers/sdd/2026-09-12-wl-juicer/datasheets/TLP291_SE_2026-09-30_Rev3.0.pdf` (beside
ST DS12991, §10), sha256 `f83be3f022db7a1226a1a964cf78aa92af18ae249e0f3ab88d3773e42f7d00a8`.
What BOM lock still owes: change the Value to the `(SE` orderable (`TLP291(GB,SE` or
`TLP291(GB-TP,SE`), and re-read the then-current data sheet against this table (a newer
revision than the hash above is a new read).

### 13.3 The released witness leakage at 66 °C, against the kiosk's 43 µA (rulings R-L69, R-L71)

**The budget.** `wl-touchtrain`'s `hardware/part-selection.md` §15.4, "The released HIGH at
66 °C (ruling R38(c))", read at `main`, merge 3e11dcf (2026-12-07): "the budget
is taken at R34's tolerance end, 10.01 kΩ: since ruling R71 R34 is a 0.1 % thin-film part,
YAGEO RT0603BRB0710KL […] That gives at most 51.00 µA in all, 44.00 µA once our own 7 µA
(LVC1G17 II 5 µA, BAT54S 2 µA, the carrier at lab ambient ≤ 40 °C, assumed) is taken out. Our
ESD321 at J7 (ruling R46) adds ≤ 50 nA, which leaves 43.95 µA." Their carrier BOM
(`hardware/carrier/carrier-bom.csv` at 3e11dcf) fits R34 as RT0603BRB0710KL, "10k 0.1%".
Checked: (3.2505 − 2.74) V / 10.01 kΩ = 51.00 µA; less 7 µA, 44.00 µA; less 0.05 µA,
43.95 µA. This side promises **≤ 43 µA** (ruling R-L71), which leaves them **about 0.95 µA,
about 9.5 mV** at their node (their §15.4 and ruling R71, which call 43 µA a hard ceiling).
R34's 9.99 kΩ low end still meets our 9.90 kΩ floor. On spec §12's 5.00 V / 10 kΩ fixture
the promise is a reading of ≥ 4.57 V; the fixture's own uncertainty, ±0.45 µA soaked at
66 °C with a ±2 mV meter, is worked in that row. *(Until Step 9k this paragraph derived
43.5 µA from the 1 % RC0603FR-0710KL that R34 was before their R71.)* `wl-sync`'s own bound is looser:
(4.75 − 2.15) V / 10 kΩ ≈ 260 µA at nominal 10 kΩ (its LVC541A V_IH 2.0 V, `wl-sync`
`hardware/datasheet-params.toml` `[sn74lvc541a]`, plus the LOW's 0.15 V guard; a +5 V rail
5 % low and the 10 kΩ floor, both assumed, as its witness input is not drawn yet).

**What leaks.** With the line released, `WITNESS_DRV` (= `J5`'s centre through `R23` and
`FB2`, series parts that leak nothing) carries three parts to `WIT_RTN` (= `J5`'s shell): `U9`'s
collector, `D5`'s cathode and `TVS2`. `U9`'s LED is off: its anode is on +5V through `R22`
and its cathode on the 74HC157's output, which is ≥ VCC − 0.1 V at −20 µA over temperature
(TI SCLS113F, rev. February 2025, §4.4, VOH), so VF ≤ 0.1 V, below the IC(off) row's 0.7 V;
the row that applies is the dark current's (IF = 0).

| Leak at 66 °C | Guaranteed row (the data sheet's own conditions) | Scaled to 66 °C along the vendor's curve | Source |
|---|---|---|---|
| `U9` TLP291 dark current | **≤ 50 µA at 85 °C**, VCE 48 V (bounds 66 °C: Fig. 11.9 rises monotonically); ≤ 0.08 µA at 25 °C | **7.5 µA**: 50 µA × 10^(−0.0435 × 19) = 7.4 µA, the larger of that and 0.08 µA × 10^(0.0435 × 41) = 4.9 µA. Fig. 11.9's lines are straight on the log axis at ≈ 0.0435 decade/K (VCE 5–48 V, 0–110 °C; read from the figure) | `TLP291(SE` 2026-09-30 Rev.3.0, p.2 §7 (IDARK), p.6 Fig. 11.9 (IDARK–Ta, typical); IC(off) ≤ 10 µA at VF 0.7 V is p.3 §8 |
| `D5` Nexperia BAT54,215 reverse current | **≤ 2 µA at VR 25 V, 25 °C only** (Table 7). No row above 25 °C | **8.3 µA**: Fig. 2 (typical) 0.42 µA at 25 °C and 24 µA at 85 °C at VR 3.3 V, log-interpolated to 6.7 µA at 66 °C, × 1.25 (Table 7's max / Fig. 2's ≈ 1.6 µA typical at 25 V). At the fixture's ~4.6 V, Fig. 2 reads ~5 % higher | BAT54 series product data sheet Rev. 5, 2012-10-05, Table 7, Fig. 2 |
| `TVS2` Bourns CDSOD323-T08L | **≤ 2 µA at VWM 8 V, 25 °C only.** No temperature data at all | **none documented**; 2 µA assumed (as `wl-touchtrain` §15.4 assumes) | Bourns CDSOD323-TxxLC, REV. 04/25/23, p.1 |
| Board surface, flux, the BNC's insulation | none | none | — |
| **Total** | **≥ 50 µA from `U9` alone, and no bound at all on `D5` and `TVS2` at 66 °C** | **≈ 18 µA** (7.5 + 8.3 + 2), 25 µA inside 43 µA | — |

**The budget does not close by guarantee.** The only row that reaches 66 °C is `U9`'s 85 °C
one, and 50 µA alone exceeds 43 µA; `D5` and `TVS2` are guaranteed at 25 °C only. Scaled
along each vendor's own reference curve — the basis `wl-touchtrain`'s ruling R39 adopts as its
design case — it closes with 25 µA to spare, so `TVS2` could leak about 27 µA at 66 °C before
the 43 µA is spent. The unscaled stack (50 + 30 + 2 = 82 µA, `wl-touchtrain`'s reported column,
the BAT54's 85 °C curve × 1.25) would put the kiosk's node at 2.35 V, below its 2.74 V.
**What this side can promise is therefore a measurement, not a data-sheet figure:** spec §12's
hot-soak row holds every board to ≤ 43 µA at 66 °C, and the design estimate is ≈ 18 µA. Spec
§14 carries it as an open cross-repo risk. (`wl-touchtrain`'s §15.4 named the BAT54 `D3`
until its counterpart note r2; at 3e11dcf it reads "D5 (D3 before wl-juicer's Step 9g)", our
`D5` since Step 9g's renumbering, `hardware/gen/bnc_designators.py`.)

## 14. The bench timing test point (Step 9j)

Firmware Task 13 review 1 ("findings for later tasks") found that three IWDG bench rows
(firmware plan Task 13's bench rows, which Task 13 adds to §12) time a GPIO toggle on a logic analyser, and that no spare pad was brought out:
gate-sample-to-kick, kick-to-kick, and the deliberate hang. A debug build toggles the pin at the
gate's sample and at the kick. The pad must exist before the PCBWay order.

### 14.1 The pin: PD0, pad 38

- **DS12991 Rev 6 Table 12, p.33:** LQFP48 pad 38 is `PD0`, pin type I/O, I/O structure FT,
  no note, and no additional function, so no ADC input.
- **Table 16, p.37 (port D):** AF0 EVENTOUT, AF1 SPI2_NSS, AF2 TIM16_CH1, nothing on AF3–AF7.
  It has no TIM3 (the STEP counter, on PD2's ETR), no TIM14 (the firmware's time base), no
  USART and no SWD.
- **Reset state:** an analog input, high impedance, no pull. Table 11's note (p.30) says "Upon
  reset, all I/Os are set as analog inputs, unless otherwise specified", and Table 12 gives PD0
  no note. RM0454 Rev 5 §6.4.1 resets GPIOx_MODER to 0xFFFF FFFF on every port but A.
- **Boot loader:** absent from AN2606 Rev 71 Table 106, so the loader leaves it analog too.
  Until firmware drives it, `TP_BENCH` floats, and nothing on the board reads it.
- **Port D holds no safety output.** `ARM_SW_MCU`, `CFG_PULSE_MCU` and the rest are on ports A
  and B, so a debug write to `GPIOD` cannot touch one. PD2 (`STEP_TAP_MCU`) is an input, so a
  BSRR write cannot drive it.
- **Its neighbours, pads 37 (PA15) and 39 (PD1), are unused,** so the toggling trace runs next
  to no signal at the package. PD1 was the other candidate. PD0 puts one more pad between the
  toggle and PD2's STEP input.
- **Rejected:** PB4/PB5 and PC6/PC7 (TIM3 channels); PF0 (TIM14_CH1); PB3 and PD3 (USART1_RTS
  and USART2_CTS); PA15 (USART2_RX); PB10/PB11 (ADC, and the loader's I2C2); PB7, PA9 and PA10
  (in the loader's table; PA9/PA10 also in the symbol–datasheet disagreement, §10.2); PC13–PC15
  (RTC domain, whose state survives a system reset); and PA8 (MCO, and ABD_IN's provisional pin,
  whose history the sheet still describes).

### 14.2 The series resistor: 1 kΩ 0603, not 100 Ω

The resistor protects the pin from a probe that slips. DS12991 Table 19 (p.40) caps the current
any I/O sources, and any I/O but an FT_f sinks, at **15 mA**.

- **A slip onto `GND` with the pin HIGH:** 100 Ω allows about 33 mA, over the limit. 1 kΩ allows
  at most 3.5 mA at +3V3's top.
- **A slip onto +5 V with the pin LOW:** 1 kΩ sinks 5 mA. PD0 is FT, so 5 V on the pad is inside
  Table 18.
- **Timing:** against a logic analyser's ~10 pF input, 1 kΩ is a ~10 ns time constant. The rows
  record milliseconds.
- **Part:** the 1 kΩ 0603 already on this sheet (the taps, the tube reset). It adds no BOM line.
- Netlist: `TP_BENCH_MCU` (PD0 to R116) and `TP_BENCH` (R116 to TP1).

### 14.3 The test points: Keystone 5000 (red) and 5001 (black)

**Source.** Keystone catalogue page M65p56, "(THM) THRU HOLE MOUNT TEST POINTS - COLOR KEYED",
fetched 2026-12-07 from `https://www.keyelco.com/userAssets/file/M65p56.pdf`, 278,293 bytes,
SHA-256 `90ba77f0f3b002c1c7b51cf52e43d0f94f1b00188f4c08306967904b0260b388`.

- **Miniature series:** catalogue numbers 5000 RED and 5001 BLACK. Phosphor bronze, silver
  plated, on a Nylon 46 base (UL 94V-0). Mounting hole .040 in (1.0 mm). "Secure grip for J
  hooks, EZ hooks, grabbers, alligator clips, tips or probes".
- **TP1 = 5000, red, on `TP_BENCH`. TP2 = 5001, black, on `GND`, beside it** for the probe's
  ground lead.
- **KiCad:** `Connector:TestPoint` on `TestPoint:TestPoint_Keystone_5000-5004_Miniature`, whose
  pad drill is 1.0 mm, the catalogue's mounting hole. The `TestPoint` footprint library is
  registered in `hardware/juicer/fp-lib-table` for this.
- **Through-hole.** On the one assembled board they are fitted with the other THT parts, like
  the tube-reset switch (§11.6).
- **Placement:** both loops must take a grabber on the assembled board, with the lid open (main
  plan Task 12).
- **A probe ground earths the box.** A mains-powered analyser's ground on TP2 joins `GND` to
  earth, as an SWD probe does. The floating-box row of parent §12 forbids both during that row.
  The timing rows do not need the box to float.
- Not yet priced or stocked against a distributor. Task 11 (BOM lock) does that with the rest.

## 15. D1, the sensor-rail TVS, replaced (Task 11 fix round 1, ruling R-L79)

**Why.** D1 was Nexperia PTVS5V0Z1USK (DSN1608-2). At BOM lock every orderable code was gone:
PTVS5V0Z1USKYL and PTVS5V0Z1USKPYL Discontinued at DigiKey, PTVS5V0Z1USKNYL Obsolete
(`hardware/procurement-check.md` §2.3). Ruling R-L79 chose the review's first candidate.

**The part.** Nexperia **PTVS5V0S1UR,115**, unidirectional, in SOD123W (Nexperia's CFP3). On
KiCad's stock `Diode_SMD:Nexperia_CFP3_SOD-123W` land, drawn with `Device:D_Zener` (KiCad has
no symbol of its own for it; the interface sheet's TVS1/TVS2 use the same symbol). Cathode on
`+5V_ABD`, anode on `GND`, as before.

**Source.** Nexperia, "PTVSxS1UR series: 400 W Transient Voltage Suppressor", product data
sheet Rev. 3, 10 January 2011 (© Nexperia B.V. 2017 on the pages), obtained from Farnell's
datasheet CDN (`farnell.com/datasheets/2648647.pdf`, via the element14 API's listing for
Farnell 1829262) because nexperia.com refused the download. Not committed: the repository is
public. Read with `pdftotext -layout`.

| Figure | Value | Where |
|---|---|---|
| VRWM, reverse standoff voltage | 5.0 V max | Table 9, p.4, PTVS5V0S1UR row (Tj = 25 °C) |
| VBR, breakdown voltage | 6.40 min, 6.70 typ, 7.00 max V, at IR = 10 mA | Table 9 |
| IRM, reverse leakage at VRWM | 5 µA typ, 400 µA max | Table 9 |
| VCL, clamping voltage | 9.2 V max at IPPM = 43.5 A | Table 9 |
| PPPM, peak pulse power | 400 W (10/1000 µs, IEC 61643-321) | Table 5, p.3 |
| IFSM; Tj max | 50 A; 150 °C | Table 5 |
| ESD | 30 kV contact (IEC 61000-4-2) | Table 6, p.3 |
| Pinning | pin 1 cathode, pin 2 anode; "The marking bar indicates the cathode" | Table 2, p.2 |
| Packing | "-115": 4 mm pitch, 8 mm tape and reel, 3000 | Table 11, p.8 |

**Lifecycle and stock (2026-12-08, read-only).** DigiKey: Active, 66,242 in stock, 12-week
lead, US$0.58 at 1, 1727-5229-1-ND. Newark 84R0320 and Farnell 1829262 also stock it.

**What it changes, and what it does not.**

- VRWM and VBR(min) equal the old part's (5 V, 6.4 V), so the generator's start-up claim keeps
  its basis. Since C17 also became 22 µF in this round (BL-35), the negative control's 8.5 Ω
  corner now reaches 6.55 V, past the 6.40 V minimum; `gen_juicer_power.py` states that case.
  The committed design has no overshoot to clamp.
- The rail runs 4.80–5.19 V, up to 0.19 V above VRWM. The sheet tabulates no leakage there;
  its 400 µA maximum at VRWM is small against F1's 0.16 A hold.
- The ABD05's own absolute maximum is still not in the design spec, so whether 6.4–7.0 V is
  below the sensor's limit is the same open judgment the old part carried. The slot is empty on
  the first build (spec §6.4).
- Rejected: Bourns CDSOD323-T05S-Q on the existing SOD-323 land. Its 6.0 V VBR would have
  required restating the start-up claim; the review ranked it second.

## 16. J4 and J5: the right-angle bulkhead BNC (owner's decisions 2026-12-12 and 2026-12-13)

**SUPERSEDED in Step 9o (§19): J4 and J5 are retired. Kept as the record.**


**Chosen: Cinch Connectivity Solutions (Vitelec) VBM511-1502** (owner, 2026-12-13; Step 9n Part 2).
DigiKey 2111-VBM511-1502-ND, Active, 496 in stock, manufacturer lead time 16 weeks, **€14.57 at 1**
(US$15.86), read-only on 2026-12-13. element14 (Farnell BE and UK, Newark) does not list it (0 results
by MPN, 2026-12-13). It replaces the Amphenol RF 112487 (fix round 1, 2026-12-12), which replaced the
vertical 112404. NO SUBSTITUTION: the land and the board's notches are drawn for this part.

**Why it replaced the 112487.** The 112487's drawing did not dimension the shoulder that seats on the wall,
and three sources gave 12.0 to 12.6 mm for it (design-review BL-31). This drawing prints it.

**Source.** Vitelec drawing VBM511-1502, **issue 6**, "Dimension Update", 15 May 15: millimetres, ± 0.2
unless stated, "Not To Scale". SHA-256
`079a352334a760e0eef0bd09e95428e8f0000d03f5c6bb6cb98ed791c85ff614`. It was read here and is not committed:
the repository is public. [P] printed, [C] arithmetic on printed figures, [S] scaled (the drawing says not to).

| Figure | Value | Where |
|---|---|---|
| Land | four **1.7 mm** holes on the corners of a **6.35 × 6.35** square, one **1.0 mm** hole at its centre (3.17 from each side) | [P] "RECOMMENDED PCB LAYOUT" |
| Centre pin in the square | midway between the front and rear legs, so the square is centred on it | [P] side view |
| Centre pin to the flange's rear face | **7.12** | [P] |
| Flange | **1.3** thick, **15.1** wide, **12.2** high, centred on the axis | [P] |
| **Centre pin to the seat** (the flange's front face, on the wall) | **8.42**, ± 0.4 stacked | [C] 7.12 + 1.3 |
| Axis above the seating plane | **4.4** | [P] end view |
| Flange below the board's top surface | **1.7** | [C] 12.2 / 2 − 4.4 |
| Flange front to the bayonet tip; plain bayonet | 20.3; 10.5, so **9.8** mm of 1/2-28 UNEF thread | [P]; [C] |
| Overall length; body behind the centre pin | 33.5; 4.78 | [P]; [C] 33.5 − 20.3 − 1.3 − 7.12 |
| Body width behind the flange | about 9.5 | [S] |
| Panel cut-out | **12.8 mm** across, **two flats 11.2 mm apart**, flats parallel to the board | [P] "RECOMMENDED PANEL CUTOUT" |
| Materials | shell (item 1) zinc alloy, nickel; insulator (item 2) polypropylene; contact (item 3) phosphor bronze, gold | [P] parts list |
| Hardware | item 4 **lock washer** (15.8, iron, nickel); item 5 **hex nut** (14 hex, 2.6 thick, brass, nickel) | [P] parts list |

**The land is this project's own** (`hardware/gen/gen_wl_juicer_footprints.py`,
`BNC_Cinch_VBM511-1502_RightAngle_Bulkhead`); KiCad has none for this part. Pads 1.8 and 2.7 mm across
(annular rings 0.4 and 0.5). **Which net each leg takes:** the parts list has one contact in one
insulator, and everything else is the shell, cast with its four legs. So pad 1 (the 1.0 mm hole) is the
centre contact, the signal (RWD_IN_BNC on J4, WITNESS_BNC on J5), and pad 2 is all four 1.7 mm legs,
**CHASSIS** (spec §7.2). That is the 112487's assignment, so the schematic, NT1/NT2 and the clamp paths do
not change (floorplan.md §6.1 re-measures them). `tests/test_footprint.py` holds the pads to the drawing.

**The flange and the board.** The flange reaches 1.7 mm below the board's top surface, through it, so the
board stops behind it: a 17.0 × 1.5 mm notch under each BNC, the edge 6.42 mm in front of the centre pin,
0.5 mm short of the flange's worst-case rear face (6.92) and 2.0 mm from the wall (floorplan.md §2).

**The nut and washer should come with the part.** They are items 4 and 5 of the drawing's own parts list.
(DigiKey's "Bulkhead – Front Side Nut" is its Mounting Type field, not a statement of what ships: review M-6.)
No BOM line; **check on receipt.**

**Rejected, kept for the record.** The Amphenol RF 112487 (shoulder not dimensioned; its land, its BOM line
and BL-31's open wording are retired) and the Amphenol RF 112412 (its housing is "PBT +15% glass fiber",
so the thread is plastic and the nut would not bond the shell to the wall, which spec §7.2 wants).

## 17. The panel switches and their headers (Task 12 fix round 1, owner's decision 2026-12-12)

Spec §7.3 has the circuit and the single-fault table. All stock and prices: DigiKey, read-only,
2026-12-12.

**The contacts switch almost nothing:** 0.5 mA at 5 V for PRIME and PURGE, 85 µA for power. Silver
contacts need more than that to stay clean, so every contact in these paths is gold.

| Ref | Part | DigiKey | Figures read, and where |
|---|---|---|---|
| SW8 PRIME, SW9 PURGE | **APEM ISR3SAD200** | 679-1094-ND, Active, 8,167, US$11.19 | IS series sheet (SHA-256 `8db1258d…`): momentary, function 3 (NO); contacts silver, gold plated; case, bushing and actuator plastic; IP67 at the panel; panel cut-out **Ø13.60 mm with a flat, 12.90 mm across it**, panel 1.5–4 mm (p.2, "Mounting standard bezel"; the sheet calls the series "threaded bushing Ø 12 mm", which is not the hole); 1,000 Vrms; 1,000,000 cycles at low level; −40 to 85 °C |
| SW10 PURGE, stays in (Step 9v, 2026-12-24) | **APEM IPR1SAD2** | 679-1099-ND, Active, 2,053, €15.81 at 1 (2026-12-24) | IP series latching sheet (SHA-256 `72156a19…`), function 1 (OFF–ON): contacts silver, gold plated; case thermoplastic, actuator polyamide, **bushing and bezel painted zinc**; IP67 at the panel; the same cut-out, Ø13.60 mm with a 12.90 mm flat, panel 1.5–5.5 mm, 19.1 mm behind it; 1,000 Vrms terminals to frame; 200,000 cycles at low level; −40 to 85 °C; travel 2.5 ± 0.3 mm, the actuator 2.0 mm proud when out |
| SW1 power | **E-Switch 100SP1T1B1M1REH** | EG2351-ND, Active, 1,077, US$4.55 | 100 series sheet (SHA-256 `2e9a5cc9…`): SP1 is SPDT On-None-On; R, gold, 0.4 VA at 20 V maximum; solder lugs, epoxy seal, hardware included; 1,000 V RMS; −40 to 85 °C |
| J13 | **Molex 0430450413**, Micro-Fit 3.0 2 × 2 | WM2649-ND, Active, 6,676, US$1.72 | gold, vertical |
| J14 | **Molex 0436500316**, Micro-Fit 3.0 1 × 3 | WM1923-ND, Active, 5,590, US$1.47 | gold, vertical |
| Plugs | Molex 0430250400 (J13), 0436450300 (J14), contacts 0430300008 × 7 (gold, 20–24 AWG) | WM1784-ND, WM1846-ND, WM2773-ND | US$0.42, US$0.42, US$0.29 each |

- **SW10: why this one.** APEM's IS family (SW8, SW9) has no latching version: its sheet lists function 3, momentary, only. The IP family is the same size and hole and has one.
  - **DigiKey's data-sheet link for IPR1SAD2 opens the momentary IP sheet,** which does not list function 1. The latching sheet is APEM's own: `pusbutton-switches-serie-IP latch.pdf` on apem.com. APEM's older catalogue says
    of the same series "Actuator remains in the low position when ON".
  - **All-plastic alternative:** APEM IZPP1F462 (IZ series, polyamide bushing, red, 16 mm): €61.36, 72 in stock. Not taken: four times the price, and a different hole.
  - **A red one:** IPR1SAD6, the same switch, €28.89, 439 in stock. It is the choice if the owner wants the colour to tell the two `PURGE` buttons apart.
  - E-Switch PVA6L: gold flash only, a metal housing, 100,000 cycles. Not taken.
- **SW1's contact sequence is not stated** (design-review BL-38). Its throws go to GND and VCELL. The
  100 series closure table, shared by SP1 to SP5, reads 2–3, OPEN, 2–1, and SP1's middle position is
  "NONE". Break before make is therefore an inference. It does not matter: if the contacts bridge, the
  10 kΩ in the VCELL throw limits the current to 0.85 mA.
- **SW1 is not splash-proof at the lever.** E-Switch sells boots for the bushing. Choose one with
  the enclosure if the panel can be wetted.
- **A toggle lever can be knocked.** Its position on the panel, and a guard if needed, go with the
  enclosure.
- **Molex's drawings were not read:** molex.com refused the request. The lands are KiCad's stock ones,
  which name the part families. Check them against the drawings before the order.

## 18. The Boxer pump, its drive and its clock (Step 9n, 2026-12-13)

Marks: **[V]** the maker states it, **[C]** calculated or simulated here, **[A]** assumed, **[I]** inferred.

### 18.1 The pump: Boxer 9QX 9802.740

| Figure | Value | Where |
|---|---|---|
| Motor | [V] NEMA 14, two-phase bipolar, 1.8°, class B, at most 80 °C rise, −20 to +50 °C ambient | D9032.003 p.2 |
| Winding | [V] 1.0 A, 2.7 Ω ±10 %, 4.3 mH ±20 % a phase; "A current limiter should be set at approx. 1.0 A" | p.2 |
| Leads | [V] 26 AWG, 300 mm; phases black–green and red–blue | p.2 |
| Starting | [V] without a ramp below 300 rpm; we run at 202.5 rpm | p.4, p.6 |
| Encoder | [V] 200 PPR `A`/`B`, `Z` once a revolution, 3.0–5.5 V, 14 mA at most; high ≥ supply − 0.5 V, low ≤ 0.5 V | p.7 |
| Encoder plug | [V] JST ZR, 8 ways; mating part with 30 cm leads supplied | p.7 |
| **`Z` width, and its edges against `A`/`B`** | **not stated** | spec §6.1 |
| Who makes the motor | [I] SOYO, SY35ST36-1004A, from the name inside Boxer's STEP file; that sheet gives 1.4 kg·cm holding and 14 g·cm² | not a Boxer statement |
| Who makes the encoder IC | [I] MagnTek MT6701, whose index width is programmable | not a Boxer statement |

**The encoder's harness.** Red to `J6` pin 1 (+5 V), black to 2 (GND), purple to 3 (`A`), yellow to 4 (`B`), blue to 5
(`Z`). Orange, white and green are insulated. The pump's ZR plug stays on the pump, so a pump change needs no soldering.
The motor: black, green, red, blue to `J7` pins 1 to 4.

**Tube.** Innovaprene P60, 1.0 mm bore and wall (81010.601, 1 m). Alternative: Pharm-a-line (9000.535).
Boxer says "These peristaltic pumps are not suitable for in-vivo applications" (D9032.001 p.5, the 9QX stepper's
earlier sheet; also D9031.001 p.6 and D29012.001 p.7; D9032.003 r24 does not carry it); the owner accepts
food-contact tube (spec §8).

### 18.2 The phase drive: IRL510PBF, MCP6002, 1.5 nF

`hardware/spice/phase_drive.py` simulates the whole path: +5 V op-amp with its output limit, gate, pass
device, sense resistor, coil and the bridge switch above it. All [C], from [V] limits.

| | V_GS available less V_GS needed, 0.68 A, typical / threshold-shift estimate |
|---|---|
| IRF510 + LM2904 (the board accepted on 2026-12-08) | **−1.57 / −1.87 V** |
| IRL510 + LM2904 | +0.68 / +0.36 V |
| **IRL510 + MCP6002** | **+2.13 / +1.79 V** |
| the same, at 1.0 A | +1.82 / +1.48 V |
| IRL510 + MCP6002, Fig. 3 moved by the whole stated threshold range (1.0–2.0 V), 0.68 / 1.0 A | +0.90 / +0.59 V |

The second column moves Vishay's typical Fig. 3 curve by its fitted threshold's distance to the stated maximum; it is an
estimate, not a stated worst case (review minor 2). The last row is the bound. `R_gate` is 470 Ω since fix round 1
(Microchip DS20001733L Fig. 4-4; spec §5.3).

- **IRL510PBF** (Vishay 91297 Rev C): logic level, TO-220, the IRF510's outline and pin order.
- **MCP6002T-I/SN** (Microchip DS20001733L, p.1, p.3–4): output to within 25 mV of the supply with 0.5 V of input overdrive,
  1.0 MHz, 1.8–6.0 V, the LM2904's pin-out.
- **1.5 nF C0G**: 66.3 to 81.4° over the coil's tolerance and both ends of the pack. With 470 pF it is under 60°.
- **531102B02500G** (Boyd catalogue p.59): 38.1 mm, 10.4 °C/W against 13.4. See spec §5 for the temperatures.

### 18.3 The crystal: Abracon ABL-11.0592MHZ-B2

11.0592 MHz / 2¹⁴ = 675 Hz exactly. ESR 50 Ω at most, 18 pF (ABL rev 03-31-23, Table 1). Margin ≥ 4.8 × ESR at the worst corner with the
new network, and −0.4 × with the old one [C]: `hardware/spice/step_clock_osc.py`, from Nexperia's 74HC4060 Rev 7, Fig. 13.
Considered and not chosen: 2.7648 MHz / 2¹², which gives the same clock, but is below the ABL series' range (3.579545 MHz).

### 18.4 The index gate: SN74HC11DR

Spec §6.1. Delay 10 ns typical and 25 ns at most at 4.5 V, −40 to 85 °C (TI SCLS084E §6.6).

### 18.5 The index gate's selects: Würth 61300311121 and one shunt each (fix round 1, review I-1)

Two 1×3 headers, `J201` (`A`) and `J202` (`B`): pin 1 the channel, pin 2 `IDX_SEL`, pin 3 the channel's inverse,
with a 100 kΩ pull-up on each `IDX_SEL` (`R204`, `R208`). One Würth 60900213421 shunt each, the part `J10` already
uses (so three on the BOM), fitted parked on pin 1 alone: the bypass. A shunt covers two neighbouring pins, so it
selects 1–2 or 2–3, never both, and never joins the channel to its inverse; +5 V is not on the header. The six 0 Ω
lands this replaces let a second link short an encoder output to +5 V. `tests/test_index_width.py` reads the
pads off the board and fails if a select can take two connections.

### 18.6 The encoder's inputs: TPD2E1B06DRLR, 1 kΩ, 27 pF C0G, CD74HC14M96 (fix round 1, review I-2, ruling R-L85)

- **ESD:** TI TPD2E1B06DRLR × 2 (`D201`: `A`, `B`; `D202`: `Z`, its second channel grounded), the part `J12` and
  `J13` use: 0.85 pF a line, ±5.5 V working (SLVSC77D). Within 10 mm of `J6`, before the series resistor.
- **Filter:** 1 kΩ 1 % (ERJ-3EKF1001V) and 27 pF 5 % C0G (C0603C270J5GACTU), both already on the BOM. τ 26–49 ns [C].
- **Schmitt:** TI **CD74HC14M96** (SCHS129G, May 2021). §6.5 p.5 at 4.5 V, −40 to 85 °C: VT+ 1.7–3.15 V, VT−
  0.9–2.2 V, ΔVT 0.4–1.4 V, Ci 10 pF [V]. §6.6 p.6: tpd 34 ns max at 4.5 V and 50 pF, −40 to 85 °C; 11 ns typical
  at 5 V and 15 pF [V]. Boxer's levels (D9032.003 p.7: high ≥ supply − 0.5 V, low ≤ 0.5 V [V]) clear both
  thresholds. Two gates a channel, so the logic's nets keep their sense.
- **Not chosen:** TI SN74HC14DR (SCLS085L: VT+ 1.55–3.13 V, VT− 0.9–2.45 V, tpd 31 ns max), no stock at DigiKey
  (26 weeks) or Farnell on 2026-12-13. Nexperia 74HC14D,653 is stocked (136,980, €0.19) but its data sheet could
  not be fetched, so its thresholds are unread. An HCT14 (the `U7` part) is not suitable: its VT− minimum is
  0.5 V at 4.5 V (TI SCLS225G §6.5 p.5), level with Boxer's stated low.
- **Timing** [C]: an edge reaches its Schmitt 9–68 ns (rising) or 19–112 ns (falling) after the encoder's, then
  two gates; `tests/timedsim.py` `ENC_RC` and spec §6.1.

### 18.7 GL: SN74HC74DR, 10 kΩ, 1 nF C0G, and spare gates (Step 9n Part 1b, the owner's ruling of 2026-12-13)

Spec §6.1. No new BOM line: every part is one already fitted, by the same MPN.

- **L:** TI **SN74HC74DR** (`U203`), the part R-L47, R-L49 and R-L50 fix for every 74HC74 here (hold time 0, TI
  SN74HC74 data sheet; CD74HC74 is the part R-L47 rejected). Its 100 nF is `C206`, GCM188R71H104KA57D. Newark
  33AH4877: 442 in stock, US$0.568 at 1, $0.422 at 10, $0.345 at 100 (element14 API, 2026-12-13) [V], against the
  ten now needed. DigiKey still 0.
- **RC:** 10 kΩ 1 % (`R212`, Panasonic ERJ-3EKF1002V; Newark 64R5309, 3 150 in stock) and 1 nF 5 % C0G (`C207`, Murata
  GCM1885C1H102JA16D; Newark 94AK6842, 80 379 in stock) [V]. C0G so that τ does not move with temperature or bias.
  τ = 9.4–10.7 µs with `U7`'s input and the trace [C]. 1 nF gives a set delay of at least 2.3 µs from any node
  state (2.37 µs on the 5.5 V row, 2.7 µs on the 4.5 V row) and 12.4 µs from a settled one, and its set time (≤ 25.7 µs) and clear time (≤ 6.1 µs) both stay under one
  sub-tick (46.3 µs) [C]. GdRC's 470 pF would also clear the race (about 1.1 µs from any state), but the BOM no
  longer has a 470 pF line (C86/C89 became 1.5 nF at Step 9n), and 1 nF C0G is one, so 1 nF adds no line and doubles
  the margin.
- **Schmitt:** the three spare units of `U7`, TI **SN74HCT14** (already fitted), and its fourth spare for
  `V_GE_192_G`. Thresholds from TI SCLS225G §6.5 p.5, −40 to 85 °C: VT+ 1.2–1.9 V and VT− 0.5–1.2 V at 4.5 V, 1.4–2.1 V
  and 0.6–1.4 V at 5.5 V, ΔVT ≥ 0.4 V; tpd 40 ns max, tt 19 ns max at 4.5 V [V]. An HCT14 is wrong for the encoder
  (§18.6) but right here: the node it reads is a slow exponential from a CMOS output, not a cable.
- **AND3:** the two spare units of `U201`, SN74HC11DR (§18.4): `L_N = AND(L_R_N, L_F_N)` and
  `HONOUR_EN = AND(V_GE_192_G, L_N_D)`.
- **Not chosen:** a second `74HC00` (GdRC's form, and GL's while it was held in reserve): a package more than the spare gates, for
  the same function.
- **The race** [C]: U33 must take `D` before `L_D` follows `Z`. The envelope is one HC11 transition (19 ns, TI
  SCLS084E) plus th = 0; the RC gives at least 2.37 µs from any node state, 2.37 µs / 19 ns, about 125 times (spec §6.1). `tests/test_timed_model.py` section 13 measures it.

## 19. The fiber links (Step 9o Part A, the owner's decisions of 2026-12-14)

The owner's decisions of 2026-12-14: the box sits outside the booth at the juice passthrough (mounting
case A); all three signals go on fiber, the reward in, the witness out, and the status line; one
interface everywhere, the Touchtrain kiosk included; the BNCs, the M8 and the ISO7710 come off, with no
BNC variant; and the box's mount is insulated. **This section supersedes §11.1, §11.3, §11.4 and
§11.5 (the isolator, the M8 and its cable), §13 (the TLP291 couplers) and §16 (the BNCs).** Those
sections stay as the record of what was there. Their references are retired and never reused
(`hardware/gen/juicer_refs.py` `RETIRED_REFS`). The worst-case arithmetic is
`hardware/gen/fiber_links.py`, and `tests/test_fiber_links.py` checks it.

Source for every figure marked [V]: Broadcom **AV02-0176EN**, "HFBR-14xxZ and HFBR-24xxZ Series Data
Sheet", June 23, 2025, read in full. It is copied to the sdd datasheets folder. [C] marks a
calculation and [A] an assumption.

### 19.1 The parts

- **Transmitter: Broadcom HFBR-1414TZ** (`U206` witness, `U207` status). An 820 nm LED with a threaded
  ST port; "T" is the threaded-port option (p.4). The port is the standard plastic one: the conductive (C) and
  metal (M) port options, whose port is tied to pins 1, 4, 5 and 8, are not used. Pins 2, 6 and 7 are the anode, 3 the cathode, and
  1, 4, 5 and 8 NC (p.19) [V].
  - VF is 1.48 / 1.70 / 2.09 V at IF = 60 mA, −40 to +85 °C (p.20).
  - The absolute maximum IF is 100 mA dc, and 200 mA peak for ≤ 2 ns (p.19).
  - Launched power at the end of 1 m of 50/125 µm (NA 0.2), −40 to +85 °C: −19.8 to −12.8 dBm at
    60 mA, and −18.9 to −10.8 dBm at 100 mA. The 62.5/125 µm figures are −16.0 to −9.0 and −15.1 to
    −7.0 dBm (p.21) [V].
  - These are the **14x4Z rows**. Xcon's survey quoted the 14x2Z rows, which are the 200 µm-optimised
    part.
- **Receiver: Broadcom HFBR-2412TZ** (`U204` reward). A photodiode, amplifier and open-collector
  output, with a threaded ST port.
  - Pins: 2 VCC, 3 and 7 COMMON, 6 DATA, and 1, 4, 5 and 8 NC (pp.25–26) [V].
  - VCC 4.75–5.25 V; every characteristic is stated over that range.
  - **No internal pull-up.** IOH ≤ 250 µA dark (PR < −40 dBm, VO = 18 V). VOL ≤ 0.5 V at 8 mA lit
    (PR > −24 dBm).
  - ICC ≤ 6.3 mA dark and ≤ 10 mA lit, at 5.25 V.
  - It reads LOW for PR from −24.0 to −10.0 dBm, −40 to +85 °C (p.26).
  - **It is guaranteed HIGH (dark) only below −40 dBm, 0.1 µW** (the IOH row's condition). Between
    −40 and −24 dBm its output is not specified and may chatter [V]. Fix round 1 (review I-1)
    corrects Part A, which put the ambient-light threshold at 4 µW: the margin is 40× smaller.
    Review 1 estimates about −47 dBm into an open port in office light, ~7 dB under the undefined
    band; a lamp or window in view, or a torch, can enter it [A, the review's estimate].
  - **The cap.** The reward port wears **L-com DSTCP-RSTADPTN**, a rigid nickel-plated brass ST cap
    on a lanyard (DigiKey 5073-DSTCP-RSTADPTN-ND, €51.84, 5 in stock, 2026-12-14). **No maker
    publishes an 820 nm opacity for any ST cap found** (L-com, Essentra); a solid metal cap is
    opaque by its material [A]. Its seat on the HFBR threaded port is shown by category only (L-com's
    drawing was not readable); spec §12 checks it seats and stays. Fallback: L-com DSTCP-RSTADPTS,
    stainless, €56.12. The transmitter ports take Essentra EFA02-43-002 (black PVC, €2.72)
    for dust only. **Broadcom's shipped protective plug is not a cap:** AV02-0176EN's handling notes
    say it is "not meant to remain on the part". Spec §12's ambient-light row tests the cap with a
    torch.
  - **Handling (p.6) [V].** Keep the protective plug on while soldering; no acetone, MEK or
    halogenated cleaners. These go on the PCBWay notes (review M-8).
  - The specification holds for fiber with a core ≤ 100 µm and NA ≤ 0.35 [V].
  - Bypass: 100 nF from pin 2 to pin 3, leads ≤ 20 mm (p.26) [V].
- **Sense.** LIT pulls DATA LOW; DARK leaves DATA to its pull-up, HIGH. The first item after a
  power-on is therefore never a lit fiber [V].
- **Timing.** At PR = −21 dBm and 5 MBd, typical tPLH 72 ns and tPHL 46 ns, and the system PWD
  typically 26 ns. Figure 7 gives about 25–55 ns over the received power.
  - **No maximum is published.** Propagation adds 5 ns/m (p.27) [V].
  - `fiber_links.py` assumes 1 µs end to end as the missing maximum [A].
- **Mechanical.** Threaded ST: a 3/8-32 UNEF-2A thread through a wall of at most 2.8 mm, with the
  HFBR-4411Z hex nut (12.70 mm, 1.65 mm thick) and washer (14.27 mm outside, 0.46 mm thick); p.11 [V]. The
  HQ011EMS's wall is 2.5 ± 0.3 mm (Gainta's drawing; `enclosure.json`), at most the 2.8 mm (p.4).
  - **An equivalent nut (review M-4; ruling R-L94).** The ruling asked for a single 3/8-32 UNEF-2B
    nut ≤ 1.65 mm thick in place of the kit. **None was found in a published drawing** [V, makers'
    drawings, 2026-12-14]:

    | Nut | Thickness | Price, stock (DigiKey BE) |
    |---|---|---|
    | C&K 472706201 (the reviewer's candidate) | 0.090 in, **2.29 mm** (C&K catalogue p. L-22; 12.37 mm flats) | €0.75, 2195 |
    | CTS 45T3 "thin" | 0.092 ± 0.009 in, 2.34 mm | €0.39, 2140 |
    | Keystone 1456 | 0.093 in, 2.36 mm | €0.36 |
    | Essentra 0437532HJNB (nylon) | 0.125 in, 3.18 mm | — |

    **The nut: ruling R-L96 (2026-12-16), from `step-9o-nut-research.md`.** The ≤ 1.65 mm "limit"
    was wrong: it was only the kit nut's own thickness. Broadcom **AV02-3593EN** ("HFBR-0400TZ
    Threaded ST Port Option", 2017-06-14; copied to the sdd datasheets folder, SHA-256
    `bb93dba2…6520`) prints the thread as **5.1 mm** of 3/8-32 UNEF-2A (p.1) and the rule: "Any
    standard size nut and washer will work, provided the total thickness of the wall, nut, and
    washer does not exceed 0.2 inch (5.1 mm)" (p.2) [V]. The nut torque "should not exceed
    0.8 N-m" (p.2) [V].
    - **Three C&K 472706201 (2.29 mm), fitted without the washer**, so the wall must be
      **≤ 5.1 − 2.29 = 2.81 mm** [C]: the HQ011's whole 2.2–2.8 mm band. DigiKey CKN1828-ND,
      €0.75, 2195 in stock (2026-12-16) [V].
    - **≤ 0.8 N·m, with a torque-stripe witness mark** across the nut and the wall. No lock washer,
      and **no thread retainer** (ruling R-L97, Step 9o Part B): retainers made for plastic threads exist
      (LOCTITE 425 is one), but **no adhesive is used near the optics**. The stripe is inspected at
      every tube change (spec §9, §12). *(Corrected: this line said "none was sourced as safe on the
      port's plastic", which was wrong.)*
    - **M4's pass: wall ≤ 2.81 mm at the ports.** The drawing's thickest is 2.80 (Step 9q). Only above 2.81
      would the HFBR-4411Z kit be bought (Farnell 2401094, €104.66). The spot-face option is dropped.
    - **Cut-out:** Broadcom's keyed hole, **Ø 9.80 mm with two flats 8.0 mm apart** (AV02-3593EN
      Fig. 2) on the thread's 7.6 mm flats, so the bayonet's twist goes into the wall, not the pins.
    - **No room for shims:** at a 2.8 mm wall the C&K nut leaves 0.01 mm of thread. Each housing
      face must seat on the wall directly at every tolerance corner (Part B).
  - The footprint is 2 × 4 pins on 2.54 mm, holes ≥ 1.02 mm [V].
  - Land: `wl-juicer:Broadcom_HFBR-x41xTZ_ST_Threaded` (`gen_wl_juicer_footprints.py`), mirrored from
    the datasheet's bottom view.

### 19.2 The values and their worst cases [C]

- **+5V moves inside the receiver's window.** Since Task 5b, U1's divider (12.7k/4.02k, 1 %) let +5V
  reach 5.352 V, above the 5.25 V the receiver is specified at. It is now **12.4 kΩ / 4.02 kΩ, 0.1 %,
  25 ppm**, Panasonic ERA-3AEB1242V and ERA-3AEB4021V.
  - That gives 4.788–5.184 V, nominal 4.942 V (`gen_juicer_power.py` `U1_TOP`).
  - `tests/test_ldo_feedback.py` holds the window. Its negative control is the old divider.
- **LED current.** Each LED is fed from +5V through **43 Ω 1 % 1 W, YAGEO RC2512FK-0743RL**, switched
  on the low side by an **AOS AO3400A**.
  - The AO3400A's RDS(on) is < 32 mΩ at VGS 4.5 V and < 48 mΩ at 2.5 V; VGS(th) is 0.65–1.45 V.
  - **Alpha & Omega's AO3400A only, NO SUBSTITUTION** (fix round 1, review I-6). Other makers sell
    parts under the same name (DigiKey lists GOODWORK, UMW and EVVO), with their own limits. A
    shorted Q201 holds the witness lit, "armed, idle", and masks doses and faults.
  - **Since Step 9t the same part is also `Q203`, the motor cut-off** (spec §4.2): VREF 0.22 V to GND, gate from 3.3 V. Its data sheet (Rev 3.1, July 2023) gives IDSS ≤ 5 µA at 55 °C and VDS 30 V,
    Ciss 630 pF; `hardware/spice/motor_cut.py` works out what they do to `VREF`.
  - The current is **62.1–87.0 mA**: inside the 60–100 mA the launched-power rows span, and under the
    100 mA absolute maximum. The resistor dissipates at most 0.33 W.
  - The 1 % tolerance is load-bearing: at 5 % the floor falls to 59.7 mA.
- **The optical budget on 50/125 µm.** The weakest new LED (−19.8 dBm), less 1.5 dB for ageing, has
  **2.7 dB** to the receiver's −24 dBm floor. The brightest (−10.8 dBm) stays **0.8 dB** under the
  −10 dBm ceiling at zero loss, so no attenuator is needed at any length.
  - At 3.5 dB/km and 0.75 dB a mated pair [A, ANSI/TIA-568 limits], **the contract corner
    (≤ 100 m, ≤ 2 inline matings) leaves 0.85 dB beyond ageing** (`contract_corner_margin_db`). That
    margin, not a maximum length, is what the draft publishes (fix round 1, review I-4; the Part A
    "343 m" spent the whole margin).
  - **Install pass: ≥ −22.5 dBm received**, the −24 dBm floor plus the 1.5 dB ageing allowance
    (`INSTALL_PASS_DBM`). The 1.5 dB has no published current, temperature or hours, so spec §12
    measures the witness LED hot and after burn-in.
  - **On 62.5/125 µm (OM1) a short link can overdrive the receiver by up to 3.0 dB,** and 200 µm PCS
    by up to 10.5 dB. 200 µm PCS is also outside the receiver's stated fiber range.
- **The reward receiver's pull-up.** `R19` is **2.2 kΩ 1 %, Panasonic ERJ-3EKF2201V**, to +5V.
  - Dark: REWARD_IN_RAW ≥ 4.788 − 250 µA × 2.222 kΩ = **4.23 V**, 1.08 V over the 74HC14's VT+ max of
    3.15 V. (The filter's R218 adds at most 1 µA × 10 kΩ = 10 mV of the HC14's input leakage.)
  - Lit: the receiver sinks ≤ 2.38 mA, inside the 8 mA at which VOL ≤ 0.5 V is stated, and 0.5 V is
    0.4 V under VT− min 0.9 V.
- **The lit-width filter (fix round 1, review I-2; ruling R-L94).** `R218` **10 kΩ 1 %** (Panasonic
  ERJ-3EKF1002V, already the board's 10k) from REWARD_IN_RAW to REWARD_IN_FILT, and `C214` **10 nF
  C0G 5 %** (Murata GCM1885C1H103JA16D, DigiKey 490-GCM1885C1H103JA16DCT-ND, €0.18, 13 278 in stock)
  to GND. `U205` unit 1 reads REWARD_IN_FILT.
  - **Rejects** any lit interval under **54.9 µs** at every corner (τ −1 %/−5 %; the dark level at
    4.788 V less the full leakage; VT− at its maximum, interpolated in VCC from SCHS129G); about
    85 µs typically. A 50 µs flash is rejected.
  - **Detects** a 1 ms command at every corner within **238 µs** (4.2× margin); **releases** within
    0.21 ms.
  - Without the filter, the receiver's ~0.1 µs answer and the request's monostable make any flash
    over ~10 µs a dose (the negative control in `tests/test_fiber_links.py`).
  - **Why not 15 kΩ:** ERJ-3EKF1502V had none in stock, and no 15 nF C0G 0603 was found at DigiKey;
    10k/10n meets the 50 µs requirement with ~10 % margin at the worst corner.
  - C0G is NO SUBSTITUTION: an X7R part's bias and ageing loss would shorten τ.
  - Not a POR hold: it filters at every moment.
- **The Schmitt is a 74HC14, TI CD74HC14M96** (`U205`), not an HCT14. The HCT14's VT− min is 0.5 V,
  level with the receiver's VOL max, so a lit fiber might not read LOW.
  - Its unit 1 inverts REWARD_IN_FILT into REWARD_IN. Unit 2 inverts WITNESS_OUT into WIT_TX_ON, the
    witness LED switch's gate. Units 3–6 are tied off.
  - The old input Schmitt `U7` unit 1 is now spare.
- **Gate pull-downs.** `R214` and `R216` are 100 kΩ to GND, so an unpowered or unseated driver
  leaves each LED dark.
  - `R217` is 100 kΩ from +3V3 to STATUS_TX_MCU, so PA2 floating (reset, the loader before USART2)
    is a UART mark.
- **The far end's pull-up rule.** A receiver's pull-up must satisfy:
  - R ≤ (V_pu,min − V_IH − 0.15 V) / 250 µA, so that a dark receiver still reads HIGH;
  - R ≥ V_pu,max / 8 mA, so that a lit one reaches VOL.
  - **To 3.3 V into an LVC541: 433 Ω to 3.94 kΩ** (3.3 kΩ leaves 2.31 V). To 5 V: 656 Ω to 10.4 kΩ, for an input whose V_IH is 2.0 V.
  - wl-sync's planned 15 kΩ and wl-touchtrain's 10 kΩ to 3.3 V both fail it: **a dark fiber may read
    LOW at the guaranteed leakage** (typical leakage is 5 µA; `tests/test_fiber_links.py`).
  - The rule holds only with the receiver's VCC at 4.75–5.25 V, and with the far end's own input and
    clamp leakage added to the 250 µA (review M-1).
- **Timing.** At the assumed 1 µs and a 300 m run, any edge moves by < 0.3 % of the 1 ms command, the
  35 ms config ceiling or the 46 ms witness LOW.
  - At 115200 baud, 8N1, the assumed 1 µs is 0.115 of an 8.68 µs bit; the typical 26 ns is 0.003. A
    16×-oversampling UART tolerates about 0.25–0.4 of a bit.

### 19.3 What it adds to the supply (spec §7.4) [C]

Each figure is the typical-to-worst range, drawn from +5V.

| Item | Draw | Notes |
|---|---|---|
| Witness LED | 62–87 mA | Lit while the box is armed and idle, so most of a session |
| Reward receiver | 6.3–10 mA | Dark, then lit |
| R19 | ≤ 2.4 mA | Only while a command is lit |
| Status LED | ~1 % of 62–87 mA | Lit only on space bits; a line about every 50 ms to 1000 ms |

- **What came off:** U9's LED (~8 mA while armed), U6's (~1 mA) and the ISO7710's box side (~1–2 mA).
- **Net: about +60 to +90 mA while armed.** Against spec §7.4's basis (0.93 A average; 2 × 6.6 Ah
  packs, 80–90 % usable) the runtime falls by about 6–9 %, from 11.4–12.8 h to about 10.4–12.0 h.
  The figure is to be measured (spec §12). (Fix round 1, review M-5: the Part A text used an older
  300 mA, 2.2 Ah basis.)
- **Heat (fix round 1, review I-4).** At VBAT 8.4 V: U1's extra drop ~0.31 W, R213 ~0.33 W, the
  witness LED ~0.16 W, about **0.8 W** in all (`fiber_links.added_heat_watts`). The LED junction
  sits about 78 K above the interior at θJA 490 K/W (AV02-0176EN, 2023 revision, as review 1 read
  it; the 2025 copy read here gives no θJA). Its rated ambient is −40 to +85 °C at IF dc ≤ 100 mA.
  Part B gives the anode pins (2, 6, 7) copper for heat spreading.

### 19.4 Sourcing (read-only lookups, 2026-12-14; DigiKey BE and Farnell BE) [V]

| Part | DigiKey | Farnell | Lead time | Price |
|---|---|---|---|---|
| HFBR-1414TZ | 516-2039-ND, 3223 in stock | 1247627 | DigiKey 18 weeks if out | €29.32 at 1 and €22.996 at 15 (DigiKey); €25.39 at 1 and €22.59 at 5 (Farnell) |
| HFBR-2412TZ | 516-2055-ND, 2120 in stock | 1247650 | — | €28.67 at 1 (DigiKey); €24.52 at 1 and €21.14 at 5 (Farnell) |
| HFBR-4411Z nut-and-washer kit, 100 of each | 516-2202-ND, 105 in stock | 2401094, 6 in stock | — | €126.62 (DigiKey); €104.66 (Farnell) |
| AO3400A | 785-1000-1-ND | — | — | €0.48 at 1 |
| RC2512FK-0743RL | 13-RC2512FK-0743RLCT-ND | — | — | €0.32 at 1 |
| ERJ-3EKF2201V | P2.20KHCT-ND | — | — | — |
| ERA-3AEB1242V | P12.4KDBCT-ND | — | **55 weeks when out of stock** | — |
| ERA-3AEB4021V | P4.02KDBCT-ND | — | — | — |
| CD74HC14M96 | 296-9179-1-ND | — | — | — |
| GCM1885C1H103JA16D (C214, fix round 1) | 490-GCM1885C1H103JA16DCT-ND, 13 278 in stock | — | — | €0.18 at 1 |
| L-com DSTCP-RSTADPTN (reward port cap) | 5073-DSTCP-RSTADPTN-ND, 5 in stock | — | — | €51.84 |
| Essentra EFA02-43-002 (× 2) | EFA02-43-002-ND, 284 in stock | — | — | €2.72 |

- **The kit costs €126.62 (DigiKey) or €104.66 (Farnell), and a build uses three nuts.** Since
  ruling R-L96 the BOM buys three C&K 472706201 (CKN1828-ND, €0.75) instead; the kit only for
  a wall above 2.81 mm, which the box drawing does not allow (§19.1).
- **HFBR-4120Z is Broadcom's own ST port plug**, 500 a pack (AV02-0176EN, "Port Cap Hardware"). It
  would be the natural dust cap, but DigiKey lists it at an MOQ of 12 500 with none in stock
  (516-2595-ND, €0.29 each, 2026-12-14). It is not an option for five boards.
- **All three HFBR parts, the two 0.1 % divider resistors, the 43 Ω parts, the AO3400A and C214
  are marked NO SUBSTITUTION in the PCBWay upload** (`gen_juicer_bom.py`).
- **Not chosen yet:** the fiber cables (the site's run).
- **The insulated mount, chosen in Step 9o Part B (2026-12-16) [V]:** **Keystone 25534**, hex standoff,
  M4, 20 mm, female–female, 6.0 mm hex, **nylon 6/6, UL94V-2** (Keystone catalogue K75 p.87, which notes
  that female standoffs over 19 mm may be tapped from both ends). DigiKey 36-25534-ND, **€1.04** at 1
  (€0.777 at 10), 1615 in stock (2026-12-16). Four, under the box's floor, an M4 × 10 A2 pan head from
  each end (TR Fastenings, Farnell 1420039, €6.52 the 100): about 6 mm of nylon between the tips.
  - **Why standoffs, not a plastic bracket:** the HQ011's base has no outside mounting feature, and a
    catalogue standoff has a published material and flammability rating; a bracket would be cut to
    drawing with neither.
  - **Alternative:** Keystone 25525 (male–female, DigiKey 36-25525-ND, €0.81), if the shelf is tapped.
  - **Farnell BE lists no nylon M4 standoff of this length** (element14 search, 2026-12-16).
  - **The holes through the box's floor are the owner's** to place, with the booth's shelf.
