# wl-juicer mass module Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** A standalone, battery-powered, shielded mass instrument, **built with one bottle on one
load cell (W)**, that measures the fluid actually leaving the juicer's reservoir and reports it live
on one analog BNC into a `wl-sync` misc analog input — built, calibrated against a traceable mass,
and bench-verified against the rig's own noise floor with the module powered versus off. A
twin-bottle differential mode is **reserved, not built**: the carrier, the board and the firmware
keep its slot, a board strap selects it, and it comes back only on the bench evidence of §10's
bring-back row.

> **Amended 2026-12-07 (ruling R-M1).** The Goal said "twin-bottle". Jake chose one bottle and
> kept the slot. The spec carries the reasons in its own dated blocks (§1, §3.3, §4, §6.3–§6.5,
> §7–§10, §12, §13). Tasks M3, M5–M10, M13–M16 below are amended to match. Track M-1's shipped
> software needs no behaviour change: it works in grams and never knew how many cells there were.

**Architecture:** *(Twin mode as first written; as built, read the amendment below.)* Two
identical 1 L bottles on two load cells on one carrier plate; one plumbed to
the juicer's inlet, one a reference with no inlet fitting. A battery-powered instrument reads both
bridges at 250 SPS in 24 bits, subtracts them, removes ring-down using modes it identifies from
the pump's own dose impulses, and drives a ±5 V output whose negative half, beyond 2 g of valid headroom below zero, carries
validity codes. Nothing connects to the juicer.

> **Amended 2026-12-07 (ruling R-M1): as built.** One 1 L bottle on one load cell (W), on a carrier
> that keeps the reference platform with no tube route. The instrument reads that one bridge at
> 250 SPS in 24 bits and tares it. Each dose is measured plateau to plateau, which removes the slow
> terms the twin used to cancel. The rest is unchanged: ring-down removal, the same ±5 V output and
> the same validity codes. The board keeps `J_CELL_R`'s footprint and the ADC's second channel,
> unpopulated. A two-position strap read at boot says which mode the module is in. It is never
> inferred from the cells.

**Tech Stack:** KiCad 10.0.5 with `kicad-cli` for headless ERC/DRC/BOM/fab, reusing the vendored
generators in `hardware/gen/kicad_sch.py` and `kicad_pcb.py` built by juicer Task 2. Python 3.11+
for the generators, the netlist contract checks, and the `wl_juicer.mass` codec and estimator.
MicroPython on the module MCU, same thin-layer discipline as juicer Task 9b.

**Spec:** [`../specs/2026-09-19-wl-juicer-mass-module-design.md`](../specs/2026-09-19-wl-juicer-mass-module-design.md)

**Depends on:** juicer Task 2 (vendored generators) must be complete — it is. Per spec decision 14's
pattern and `wl.yaml`'s `status.next`, **this plan is sequenced after the witness fix loop closes**.
Track M-1 (software) has no such dependency and can run at any time.

## Global Constraints

Exact values, copied from the spec. Every task's requirements implicitly include this section.
A bare `§n` is the **mass module** spec; the juicer's own spec is written `juicer §n`.

- **The module connects to nothing on the juicer.** No header, no shared power, no shared ground,
  no net in common. The only couplings are the inlet fluid column and bottle height (§3.4).
- **Output is ±5 V into a `wl-sync` misc analog BNC at the ÷1 setting.** That board is ±5 V
  board-wide; misc inputs carry ÷1/÷2 so they accept ±10 V (`wl-sync` breakout spec §7).
- **Full scale is 500 g** — juicer §7.4's worst case, 5000 rewards × 2 doses × 50 µL.
- **Output encoding (§3.3), and these exact numbers:**
  `0 V` = absent/dead (`|v| ≤ 0.05 V`); `−5.0 … −0.5 V` = invalid, carrying a fault code;
  `−0.5 … +0.0804 V` = guard (outside the absent window); `+0.0804 … +0.1 V` = valid, below zero
  delivered, −2 g to 0 g (`MIN_VALID_G = -2.0`, `V_VALID_MIN = V_ZERO + MIN_VALID_G *
  VOLTS_PER_GRAM`; Task M2b — the firmware emits a fault below it and never clamps);
  `+0.1 V` = valid, exactly zero delivered; `+0.1 … +5.0 V` = valid, 0 → 500 g.
  Scale is therefore **(5.0 − 0.1) / 500 = 9.8 mV/g**, and one 50 mg dose is **0.49 mV**.
- **No failure may decode as "valid, zero delivered."** Including "never fitted" (§3.3).
- **DESIGN RULE 1 — the MCU never sleeps between samples.** A duty-cycled sample loop modulates
  supply current at 250 Hz, inside LFP and at the floor of the spike band (§5.4).
- **DESIGN RULE 2 — the output is deliberately under-filtered.** It must pass enough noise to
  dither NI's ADC (≥ ~1 LSB ≈ 15.6 mg), or quantisation becomes a bias rather than averaging
  noise (§6.5). *In single mode the cell's own ~12 mg is 0.77 LSB. That still dithers, to about
  4 × 10⁻⁵ mg of bias (§6.5's 2026-12-07 amendment). Do not filter it, and do not add noise to
  reach 15.6 mg.*
- **One bottle, one cell (W), as built — ruling R-M1.** Cell R and the second bottle are not
  fitted. The board keeps `J_CELL_R`'s footprint, `R_SIG_P`/`R_SIG_N` and the ADC's second channel,
  with the connector (and anything serving only cell R) DNP. The carrier keeps the reference
  platform with no tube route. Fitting the twin is a parts change, never a redesign (§4).
- **The mode comes from a two-position board strap read at boot, and is never autodetected.**
  `MODE_SINGLE_N` and `MODE_TWIN_N`, each an MCU pin with a pull-up. Exactly one is strapped low;
  neither or both is a fault and the module never goes valid. A broken cell R must not look like
  "not fitted". The mode goes in the flash log header and on the display. Assembly default:
  `SINGLE` (§4, decision 15).
- **`CELL_R_FAULT` is reserved, emitted only in twin mode.** Its code and level do not change.
- **Sample rate 250 SPS per channel, 24-bit: cell W's bridge, and cell R's in twin mode.** Output band-limited below ~100 Hz,
  honouring the breakout's stated expectation that *"the sensors, joystick and misc inputs are
  all slow"* (`wl-sync` breakout spec §6.4).
- **DAC updated well above the recording band** (tens of kHz, interpolated), with a
  reconstruction low-pass after it, and a constant-current DAC topology (§5.4).
- **Load cells are 2 kg capacity.** Gross load is ~1.1 kg; a 1 kg cell is over capacity (§4).
- **One carrier plate with both bottle positions**, sized for two. In twin mode both bottles sit
  on it, because separate brackets remove common-mode rejection of structural vibration (§4,
  decision 12).
- **The reference platform has no tube route, in both modes**, and in twin mode the reference
  bottle has no inlet fitting. There is no port to plumb; this is not a rule about plumbing (§4,
  decision 11).
- **Fill at least ~30 min before the session-start tare** (§4). In single mode a cell's creep
  under a new load (0.22–0.55 g, class) is not cancelled. A mid-session refill still re-tares at
  once.
- **Carrier first mode above ~120 Hz**, ≈3× the cell assembly's ~42 Hz, or else measured and
  stable within a session (§4).
- **Display is e-ink, momentary-powered, and no value ever appears without its own timestamp**
  (§7, decisions 7 and 8).
- **The e-ink charge pump is the design's only switching exception**, update-triggered only, and
  the module marks its output invalid while the button is held (§5.5).
- **No continuously-lit indicator.** juicer §7.2, inherited: nothing on this panel may be a light
  source in front of an animal doing visual psychophysics.
- **PCB-mount BNC only.** `Connector_Coaxial:BNC_TEConnectivity_1478204_Vertical`, orderable as
  **Amphenol RF 112404**. Never `BNC_PanelMountable_Vertical` — its pad 2 is a 15.24 mm annular
  ring on a 9.65 mm drill at local (−12.7, 0), **outside its own courtyard** (juicer §12).
- **Every panel connection carries series resistance and clamp diodes** — house convention.
- **A common-mode choke at the BNC**, inboard of the 360° shield bond (juicer decision 16).

## Who executes what

- **[agent]** — generators, schematic, netlist checks, BOM, chassis model, codec, estimator, docs
- **[human]** — ordering, quoting, soldering, plumbing, filling, measuring
- **[human-led]** — agent produces the floorplan and constraint set; a person drives the tool

Same division as the juicer plan, and for the same reason: `kicad-cli` has no Specctra DSN export,
so there is no headless path to routing.

## File structure

| Path | Responsibility |
|---|---|
| `wl_juicer/mass.py` | The output-channel codec — what other repos decode the analog line with |
| `wl_juicer/mass_fit.py` | Staircase estimator: per-dose steps, cumulative, plateau slopes |
| `hardware/gen/gen_massmod_lib.py` | Custom symbols (load cell connector, e-ink FPC, cell pigtail) |
| `hardware/gen/gen_massmod_footprints.py` | Custom footprints |
| `hardware/gen/gen_massmod.py` | Root sheet + hierarchy |
| `hardware/gen/gen_massmod_afe.py` | Bridges, excitation reference, 2-channel 24-bit ADC |
| `hardware/gen/gen_massmod_io.py` | MCU, DAC, output stage, e-ink, flash, button, BNC |
| `hardware/gen/gen_massmod_power.py` | Battery, BMS, charger + interlock, LDOs |
| `hardware/gen/gen_massmod_pcb.py` | Placed, unrouted board, from `tests/schgraph.build_graph` |
| `tests/schgraph.py` | `build_graph(sheets_dir)`, extracted from `test_netlist.py` (Task M9) |
| `hardware/massmod/massmod.kicad_sch`, `sheets/*.kicad_sch` | Root plus three child sheets |
| `hardware/massmod/massmod.kicad_pcb`, `fab/`, `massmod-bom.csv` | Layout and fab outputs |
| `hardware/massmod/floorplan.md`, `bringup.md` | Placement rationale, bench procedure |
| `hardware/massmod-part-selection.md` | Primary-source part decisions, with datasheet citations |
| `chassis/gen_carrier.py`, `chassis/out/` | Carrier plate, bottle platforms, height spacer |
| `firmware/massmod/main.py` | MicroPython thin layer. No policy — see Task M14 |
| `docs/mass-module-interface-note.md` | Handed to `wl-expcontroller` (Task M17) |
| `tests/test_mass_codec.py`, `test_mass_fit.py`, `test_massmod_netlist.py` | |
| `analysis/massmod/` | `kicad-happy` analyzer output, run-tracked |

## Net naming convention

Cross-sheet consistency is asserted in Task M9.

| Class | Names |
|---|---|
| Power | `VBATM`, `+5VA`, `+3V3M`, `GNDA`, `GNDD`, `CHASSISM` |
| Excitation | `VEXC_P`, `VEXC_N` |
| Bridge W | `W_SIG_P`, `W_SIG_N` |
| Bridge R | `R_SIG_P`, `R_SIG_N` — kept, to an unpopulated `J_CELL_R` (ruling R-M1) |
| ADC | `ADC_SCLK`, `ADC_MISO`, `ADC_MOSI`, `ADC_CS_N`, `ADC_DRDY_N` |
| Output | `MASS_OUT` |
| Panel | `BTN_DISP_N`, `VBATM_SENSE` |

**18 contract nets, and only those.** Each sheet generator asserts its own set; Task M9 asserts the
union is exactly 18.

> **`VEXC_P`/`VEXC_N` are contract nets rather than local, and that is deliberate.** The whole
> error budget's cancellation of excitation drift (§6.3) depends on **both bridges seeing the
> identical excitation**, and on the ADC measuring ratiometrically against that same reference. A
> second regulator, or a second reference, silently removes a cancellation the spec claims. Making
> them cross-sheet contract nets means Task M9 asserts there is exactly one source.

Nets that are real but deliberately **not** contract nets, because they never cross a sheet
boundary: `MASS_OUT_BNC` (panel pin before its series resistor), `DAC_SCLK`, `DAC_MOSI`,
`DAC_CS_N`, `FLASH_CS_N`, `EPD_*`, `VCELLM`, `SW_CHG_INH_M`, and the mode strap's `MODE_SINGLE_N`
and `MODE_TWIN_N` (IO sheet; ruling R-M1).

> **Amended 2026-12-07 (ruling R-M1).** The `VEXC` note above still holds. As built there is one
> bridge, so excitation drift cancels because the ADC is ratiometric to the one source. That is the
> same property, needing no second bridge. `J_CELL_R` stays on `VEXC_P`/`VEXC_N`, so a fitted cell
> R inherits it.

---

## Track M-1 — software, which depends on no hardware and no other task

### Task M1: The `wl_juicer.mass` output codec **[agent]**

**Files:**
- Create: `wl_juicer/mass.py`, `tests/test_mass_codec.py`

**Interfaces:**
- Produces: `Status` (enum), `FaultCode` (enum), `MassReading` (frozen dataclass with
  `status: Status`, `grams: float | None`, `fault: FaultCode | None`),
  `encode_valid(grams: float) -> float`, `encode_fault(fault: FaultCode) -> float`,
  `decode(volts: float) -> MassReading`, and the module constants `FULL_SCALE_G`,
  `VOLTS_PER_GRAM`, `V_ZERO`, `V_MAX`, `V_GUARD_LO`, `V_INVALID_MIN`, `V_ABSENT_TOL`,
  `V_FAULT_TOL`, `V_OVER_TOL`, and (Task M2b) `MIN_VALID_G`, `V_VALID_MIN`. There is
  deliberately no `V_GUARD_HI`: it read 0.0, which `decode` answers ABSENT, and no voltage anywhere near 0.0 V decodes GUARD.
  Task M3 consumes `decode`; Task M14's firmware mirrors `encode_valid`/`encode_fault`.

- [ ] **Step 1: Write the failing tests**

```python
# tests/test_mass_codec.py
import math

import pytest
from wl_juicer.mass import (
    Status, FaultCode, decode, encode_valid, encode_fault,
    FULL_SCALE_G, MIN_VALID_G, VOLTS_PER_GRAM, V_ZERO, V_MAX, V_VALID_MIN,
    V_ABSENT_TOL, V_FAULT_TOL, V_OVER_TOL,
)


def test_scale_is_the_spec_value():
    """SS3.3: (5.0 - 0.1) / 500 = 9.8 mV/g, and one 50 mg dose is 0.49 mV."""
    assert VOLTS_PER_GRAM == pytest.approx(0.0098, rel=1e-6)
    assert encode_valid(0.050) - encode_valid(0.0) == pytest.approx(0.00049, rel=1e-6)


def test_valid_round_trip_across_the_range():
    for grams in (MIN_VALID_G, -1.0, -0.05, 0.0, 0.05, 1.0, 250.0, FULL_SCALE_G):
        r = decode(encode_valid(grams))
        assert r.status is Status.VALID
        assert r.grams == pytest.approx(grams, abs=1e-6)
        assert r.fault is None


def test_zero_delivered_is_not_zero_volts():
    """The whole point of SS3.3: absent and valid-zero must not collide."""
    assert encode_valid(0.0) == pytest.approx(V_ZERO)
    assert decode(0.0).status is Status.ABSENT


def test_no_failure_decodes_as_valid_zero_delivered():
    """SS3.3's central property, and SS10's matrix row.

    Every failure state -- dead, unpowered, never fitted, and every fault code --
    must be distinguishable from 'valid, nothing was delivered'.
    """
    failures = [0.0] + [encode_fault(f) for f in FaultCode]
    for v in failures:
        r = decode(v)
        assert r.status is not Status.VALID, f"{v} V decoded as VALID"
        assert r.grams is None


def test_no_failure_decodes_as_valid_zero_delivered_anywhere_in_the_range():
    """SS3.3's central property again -- swept, not sampled.

    Ten discrete points let two real mutations through. Returning
    MassReading(Status.VALID, grams=0.0) from the unnamed-invalid fall-through --
    exactly what SS3.3 forbids -- kept all nine tests green, and so did moving the
    VALID gate from `volts >= V_ZERO` to `volts > V_GUARD_HI`, which decoded the
    (0.05, 0.1) V band as VALID with NEGATIVE grams. (Task M2b made negative grams
    legitimate down to MIN_VALID_G, so the sweep now holds the gate at V_VALID_MIN
    instead: below it nothing is VALID, and a VALID reading is negative exactly
    when its voltage is below V_ZERO.) -6 V to +6 V in 0.1 mV steps
    is 120001 points and runs in ~0.2 s, and it includes -0.5 V and 0.05 V
    exactly, the two boundary points nothing else touched. Both edges are
    EXCLUSIVE, which is not obvious from the constants: -0.5 V is not guard but
    unnamed-invalid, and +0.05 V is not guard but absent.
    """
    zero_grams_at = []
    for i in range(120001):
        v = round(-6.0 + i * 1e-4, 4)
        r = decode(v)
        if v < V_VALID_MIN:
            assert r.status is not Status.VALID, f"{v} V decoded as VALID"
        if r.status is Status.VALID:
            assert r.grams is not None and r.grams >= MIN_VALID_G - 1e-9, \
                f"{v} V -> {r.grams} g"
            assert (r.grams < 0.0) == (v < V_ZERO), f"{v} V -> {r.grams} g"
            if r.grams == 0.0:
                zero_grams_at.append(v)
        else:
            assert r.grams is None, f"{v} V -> {r.grams} g as {r.status}"
    assert zero_grams_at == [V_ZERO]
    assert decode(-0.5).status is Status.INVALID
    assert decode(-0.5).fault is FaultCode.UNKNOWN
    assert decode(-0.4999).status is Status.GUARD
    assert decode(0.05).status is Status.ABSENT
    assert decode(0.0501).status is Status.GUARD


def test_every_fault_code_round_trips():
    for f in FaultCode:
        r = decode(encode_fault(f))
        assert r.status is Status.INVALID
        assert r.fault is f


def test_fault_codes_are_separated_by_more_than_decode_tolerance():
    """A code table whose entries can be confused by noise is not a code table.

    The hard-coded 0.4 that stood here could not fail for the reason the name
    gives: it never read the tolerance. Raising V_FAULT_TOL from 0.2 to 0.25 makes
    every adjacent pair of decode windows touch, so the eight midpoints satisfy two
    codes at once and the loop silently returns whichever comes first in FaultCode
    order -- and all nine tests stayed green. The comparison is strict because two
    closed +-tol windows are disjoint only when the gap EXCEEDS 2*tol; `>=` still
    passes at 0.25.
    """
    volts = sorted(encode_fault(f) for f in FaultCode)
    gaps = [b - a for a, b in zip(volts, volts[1:])]
    assert min(gaps) > 2 * V_FAULT_TOL


def test_guard_band_is_its_own_answer():
    assert decode(-0.25).status is Status.GUARD


def test_out_of_range_is_never_valid():
    for v in (-9.0, 5.5, 12.0):
        assert decode(v).status is not Status.VALID


def test_the_clamp_above_full_scale_is_bounded_and_named():
    """SS3.3 defines nothing above +5.0 V; `V_OVER_TOL` is what the decoder allows.

    Inside that margin the reading is CLAMPED rather than refused, so 5.2 V reports
    exactly 500.0 g where the scale says 520.408 -- 20.4 g, 408 doses of 50 mg,
    absorbed with no status change. Removing the clamp left every other test green,
    so this pins both edges: the margin cannot be widened, and the clamp cannot be
    dropped, without someone deciding to. M17 Step 1 carries the spec gap.
    """
    assert decode(V_MAX).grams == pytest.approx(FULL_SCALE_G, abs=1e-9)
    edge = decode(V_MAX + V_OVER_TOL)
    assert edge.status is Status.VALID
    assert edge.grams == FULL_SCALE_G
    raw = (V_MAX + V_OVER_TOL - V_ZERO) / VOLTS_PER_GRAM
    assert raw - FULL_SCALE_G == pytest.approx(20.408, abs=0.001)
    assert decode(V_MAX + V_OVER_TOL + 1e-5).status is Status.OUT_OF_RANGE


def test_encode_valid_refuses_out_of_range_mass():
    with pytest.raises(ValueError):
        encode_valid(MIN_VALID_G - 0.001)
    with pytest.raises(ValueError):
        encode_valid(FULL_SCALE_G + 1.0)


def test_the_valid_band_has_headroom_below_zero():
    """Task M2b. A measurement of zero delivered is not monotonic: dither, creep and
    condensation put correct readings below zero, and the codec used to have no value
    for them. MIN_VALID_G is that headroom, and it costs no resolution because it
    takes band SS3.3 left undefined."""
    assert MIN_VALID_G == -2.0
    assert V_VALID_MIN == V_ZERO + MIN_VALID_G * VOLTS_PER_GRAM
    assert V_VALID_MIN == pytest.approx(0.0804, abs=1e-12)
    assert encode_valid(MIN_VALID_G) == V_VALID_MIN
    assert V_VALID_MIN - V_ABSENT_TOL == pytest.approx(0.0304, abs=1e-12)


def test_the_valid_band_boundary_is_exact():
    edge = decode(V_VALID_MIN)
    assert edge.status is Status.VALID
    assert edge.grams == pytest.approx(MIN_VALID_G, abs=1e-9)
    assert decode(math.nextafter(V_VALID_MIN, 0.0)).status is Status.GUARD
    assert decode(V_VALID_MIN - 1e-6).status is Status.GUARD
    assert decode(V_ABSENT_TOL + 1e-6).status is Status.GUARD
    assert decode(V_ABSENT_TOL).status is Status.ABSENT


def test_a_negative_reading_is_returned_as_is_not_clamped_to_zero():
    for grams in (-0.0156, -0.5, -1.999):
        r = decode(V_ZERO + grams * VOLTS_PER_GRAM)
        assert r.status is Status.VALID
        assert r.grams == pytest.approx(grams, abs=1e-9)
        assert r.grams < 0.0
    assert encode_valid(-0.0156) < V_ZERO


def test_valid_zero_delivered_is_still_exactly_v_zero():
    """The headroom must not let anything else read 0.0 g: only V_ZERO does."""
    assert decode(V_ZERO).grams == 0.0
    for v in (math.nextafter(V_ZERO, 0.0), math.nextafter(V_ZERO, 1.0), V_VALID_MIN):
        assert decode(v).grams != 0.0
```

- [ ] **Step 2: Run tests to verify they fail**

Run: `python3 -m pytest tests/test_mass_codec.py -v`
Expected: FAIL — `ModuleNotFoundError: No module named 'wl_juicer.mass'`

- [ ] **Step 3: Write the implementation**

```python
# wl_juicer/mass.py
"""Codec for the mass module's analog output channel.

One wire carries both the measurement and its validity, using the half of the
range that a measurement of delivered mass does not need. The delivered quantity
is monotonic; a measurement of it at zero is not, so the valid band reaches
MIN_VALID_G below zero. See the design spec SS3.3.

This module is the single definition of that encoding. Task M14's firmware
mirrors it; anything decoding the recorded NI channel imports it.
"""

from dataclasses import dataclass
from enum import Enum

FULL_SCALE_G = 500.0       # SS3.3, from juicer SS7.4's worst-case session
V_ZERO = 0.1               # valid, zero delivered
V_MAX = 5.0                # valid, full scale
V_GUARD_LO = -0.5
V_INVALID_MIN = -5.0
V_ABSENT_TOL = 0.05        # |v| below this reads as nothing connected
V_FAULT_TOL = 0.2          # decode window around each fault level
V_OVER_TOL = 0.2           # headroom above V_MAX -- NOT a fault window; the two
                           # were one constant until the reuse was noticed

VOLTS_PER_GRAM = (V_MAX - V_ZERO) / FULL_SCALE_G
MIN_VALID_G = -2.0         # headroom: dither, creep and condensation put correct
                           # readings below zero delivered; the firmware must emit
                           # a fault below this, never clamp to it
V_VALID_MIN = V_ZERO + MIN_VALID_G * VOLTS_PER_GRAM    # 0.0804 V


class Status(Enum):
    ABSENT = "absent"        # 0 V: dead, unpowered, or never fitted
    INVALID = "invalid"      # alive, not producing a valid measurement
    GUARD = "guard"          # between the two, and never legitimate
    VALID = "valid"
    OUT_OF_RANGE = "out_of_range"


class FaultCode(Enum):
    """Levels in the invalid region. Spaced 0.5 V, decoded to +-0.2 V."""
    UNKNOWN = -5.0
    WARMING_UP = -4.5
    TARING = -4.0
    CELL_W_FAULT = -3.5
    CELL_R_FAULT = -3.0      # twin mode only (ruling R-M1): reserved, and never
                             # emitted in single mode, where channel R is not read
    REFILL_RETARE = -2.5
    DISPLAY_BUTTON = -2.0
    MOUNT_SHIFTED = -1.5
    UNCALIBRATED = -1.0


@dataclass(frozen=True)
class MassReading:
    status: Status
    grams: float | None = None
    fault: FaultCode | None = None


def encode_valid(grams: float) -> float:
    if not (MIN_VALID_G <= grams <= FULL_SCALE_G):
        raise ValueError(f"{grams} g outside {MIN_VALID_G}..{FULL_SCALE_G} g")
    return V_ZERO + grams * VOLTS_PER_GRAM


def encode_fault(fault: FaultCode) -> float:
    return fault.value


def decode(volts: float) -> MassReading:
    if abs(volts) <= V_ABSENT_TOL:
        return MassReading(Status.ABSENT)
    if volts > V_MAX + V_OVER_TOL or volts < V_INVALID_MIN - V_FAULT_TOL:
        return MassReading(Status.OUT_OF_RANGE)
    if volts >= V_VALID_MIN:
        # Below V_ZERO the grams are negative and are returned as they are: a
        # correct reading at zero delivered, not a fault, and never clamped to 0.
        # Clamped inside the over-range margin: 5.2 V reports exactly 500.0 g
        # where the raw scale says 520.408, so 20.4 g -- 408 doses of 50 mg --
        # is absorbed silently. SS3.3 defines nothing above +5.0 V; M17 reconciles.
        grams = (volts - V_ZERO) / VOLTS_PER_GRAM
        return MassReading(Status.VALID, grams=min(grams, FULL_SCALE_G))
    # The guard region's upper edge is V_VALID_MIN, not 0 V, and SS3.3's table says
    # so. There is deliberately no V_GUARD_HI constant -- it read 0.0, which decodes
    # ABSENT.
    if volts > V_GUARD_LO:
        return MassReading(Status.GUARD)
    for f in FaultCode:
        if abs(volts - f.value) <= V_FAULT_TOL:
            return MassReading(Status.INVALID, fault=f)
    return MassReading(Status.INVALID, fault=FaultCode.UNKNOWN)
```

- [ ] **Step 4: Run tests to verify they pass**

Run: `python3 -m pytest tests/test_mass_codec.py -v`
Expected: PASS, 15 tests

- [ ] **Step 5: Commit**

```bash
git add wl_juicer/mass.py tests/test_mass_codec.py
git commit -m "mass: the output codec -- one wire carries the measurement and its validity"
```

---

### Task M2: The staircase estimator **[agent]**

The estimator is where §10's two hardest negative controls live. It must **not** know the nominal
dose size — a fit that does can reproduce 50 µL from noise, which is juicer §6.1's failure class.

> **The code below was executed against its own tests while this plan was written, and the first
> version failed.** Fitting a line to each plateau and evaluating both at the dose-gap midpoint —
> the obvious formulation, and one that passes every noise-free test — put the two fits ~one dose
> period apart in dose-relative coordinates, so a ring-induced slope error got multiplied by that
> lever arm: **6.7 mg of bias on a 50 mg dose, silent, and under-reporting delivery.** The
> centroid-difference formulation below cuts that to 0.85 mg. Running it also found that at 0.5 s
> ITI with a 0.3 s ring-down the estimator does not degrade gracefully — per-dose results ran 4 mg
> to 82 mg — which is why `ring_tau_s` exists and why it refuses rather than reports.

**Files:**
- Create: `wl_juicer/mass_fit.py`, `tests/test_mass_fit.py`

**Interfaces:**
- Consumes: nothing from Task M1 at runtime (it works in grams, not volts); callers decode first.
- Produces: `DoseFit` (frozen dataclass with `steps_g: list[float]`,
  `cumulative_g: float`, `plateau_slopes_g_per_s: list[float]`, `n_doses: int`) and
  `fit_doses(t_s, mass_g, dose_windows, *, ring_tau_s, settle_s=0.05,
  min_plateau_samples=4, min_plateau_taus=5.0) -> DoseFit`, where `dose_windows` is a list of
  `(t_start, t_end)` taken from the witness record and `ring_tau_s` is the ring-down time
  constant Task M14's `ringdown.py` identifies from the dose impulses (§4).
  **`ring_tau_s` is required and keyword-only.** It had a `None` default, and `None` skips the
  ring floor entirely: on the 0.5 s ITI / 1 g / 42 Hz / 0.3 s scenario the defaulted call
  returns 199.9 mg against 250 mg true, a 20% silent under-report, where the same call with the
  real tau refuses. A caller with no identified ring must now write `ring_tau_s=None` at the
  call site, where a reader can see the choice being made.

- [ ] **Step 1: Write the failing tests**

```python
# tests/test_mass_fit.py
import math
import pytest
from wl_juicer.mass_fit import fit_doses, DoseFit

FS = 250.0


def _trace(step_g, n_doses, ito_s, drift_g_per_s=0.0, ring_g=0.0, ring_hz=42.0,
           ring_tau_s=0.3, noise_g=0.0, seed=1, ito_jitter_s=0.0):
    """Synthetic staircase. Dose at t=1.0, then every (0.2 + ito_s).

    `ito_jitter_s` draws each inter-dose interval uniformly from
    ito_s +- ito_jitter_s, so consecutive plateaus stop being the same length.
    That is the precondition the ring cancellation rests on, and primate rigs
    jitter their ITIs by design.
    """
    import random
    rng = random.Random(seed)
    dose_dur = 0.2
    windows, t0 = [], 1.0
    for _ in range(n_doses):
        windows.append((t0, t0 + dose_dur))
        t0 += dose_dur + ito_s
        if ito_jitter_s:
            t0 += rng.uniform(-ito_jitter_s, ito_jitter_s)
    total = t0 + ito_s
    n = int(total * FS)
    t = [i / FS for i in range(n)]
    mass = []
    for ti in t:
        m = drift_g_per_s * ti
        for (ws, we) in windows:
            if ti >= we:
                m += step_g
                if ring_g:
                    dt = ti - we
                    m += ring_g * math.exp(-dt / ring_tau_s) * math.cos(2 * math.pi * ring_hz * dt)
            elif ti > ws:
                m += step_g * (ti - ws) / dose_dur
        if noise_g:
            m += rng.gauss(0.0, noise_g)
        mass.append(m)
    return t, mass, windows


def _retare(t, mass, windows, after_dose, step_g, frac=0.25):
    """Splice SS3.3's refill re-tare into a trace.

    Mass returns to a new zero `frac` of the way through the plateau that follows
    dose index `after_dose` -- what the module does on a refill, minus the invalid
    interval that marks it, which is exactly what a caller loses by not splitting
    the record there.
    """
    gap_start = windows[after_dose][1]
    gap_end = windows[after_dose + 1][0]
    t_re = gap_start + frac * (gap_end - gap_start)
    delivered = (after_dose + 1) * step_g
    return [m - delivered if ti >= t_re else m for ti, m in zip(t, mass)]


def test_clean_staircase_recovers_every_step():
    t, mass, w = _trace(0.050, 5, ito_s=2.0)
    fit = fit_doses(t, mass, w, ring_tau_s=None)
    assert fit.n_doses == 5
    for s in fit.steps_g:
        assert s == pytest.approx(0.050, abs=1e-4)
    assert fit.cumulative_g == pytest.approx(0.250, abs=5e-4)


def test_the_fit_does_not_hallucinate_the_expected_dose():
    """SS10's control. A worn tube delivering 30% low must report 30% low.

    This is the test that would have caught juicer SS6.1's original defect class:
    a mechanism certifying what it expected rather than what happened.
    """
    t, mass, w = _trace(0.035, 5, ito_s=2.0, noise_g=0.002)
    fit = fit_doses(t, mass, w, ring_tau_s=None)
    mean_step = sum(fit.steps_g) / len(fit.steps_g)
    assert mean_step == pytest.approx(0.035, abs=0.002)
    assert abs(mean_step - 0.050) > 0.010


def test_injected_drift_appears_in_the_plateau_slopes():
    """SS6.1: plateau slope is how residual drift becomes observable.

    A fit that detrends plateaus by construction absorbs the drift and the
    diagnostic is worthless, so this asserts the drift SURVIVES into the report.
    """
    t, mass, w = _trace(0.050, 5, ito_s=2.0, drift_g_per_s=0.004)
    fit = fit_doses(t, mass, w, ring_tau_s=None)
    mean_slope = sum(fit.plateau_slopes_g_per_s) / len(fit.plateau_slopes_g_per_s)
    assert mean_slope == pytest.approx(0.004, rel=1e-12)


def test_steps_survive_the_drift_that_the_slopes_report():
    t, mass, w = _trace(0.050, 5, ito_s=2.0, drift_g_per_s=0.004)
    fit = fit_doses(t, mass, w, ring_tau_s=None)
    for s in fit.steps_g:
        assert s == pytest.approx(0.050, abs=0.002)


def test_ring_down_does_not_corrupt_the_step():
    """A 42 Hz cell mode (SS4) ringing at 20x a dose must not move the answer."""
    t, mass, w = _trace(0.050, 5, ito_s=2.0, ring_g=1.0, ring_hz=42.0)
    fit = fit_doses(t, mass, w, ring_tau_s=0.3)
    for s in fit.steps_g:
        assert s == pytest.approx(0.050, abs=0.003)


def test_short_plateaus_are_refused_rather_than_guessed():
    """A gap shorter than settle_s leaves no post-dose plateau at all.

    With ito_s=0.008 s against the default settle_s=0.05 s, the post-window
    [dose_end + settle_s, next_dose_start] runs from +0.050 s to +0.008 s --
    negative duration -- so it holds 0 samples and the raise reads
    "plateau too short: 251/0 samples, need 4". The 251 is dose 0's pre-window,
    the 1 s of trace before the first dose. juicer SS3.1's 50 ms sustained
    maximum is the exact boundary of this case: there gap == settle_s and the
    window is empty too. The estimator must decline, not invent.
    """
    t, mass, w = _trace(0.050, 5, ito_s=0.008)
    with pytest.raises(ValueError, match="plateau"):
        fit_doses(t, mass, w, ring_tau_s=None, min_plateau_samples=4)


def test_no_doses_is_a_valid_answer_not_an_error():
    t = [i / FS for i in range(500)]
    fit = fit_doses(t, [0.0] * 500, [], ring_tau_s=None)
    assert fit.n_doses == 0
    assert fit.cumulative_g == 0.0


def test_ring_tau_s_must_be_chosen_rather_than_inherited():
    """The unguarded path used to be the default, and it is the dangerous one.

    Six of the ten tests here reached it by not typing anything, so the
    best-tested path was the one with no ring floor. On this trace -- 0.5 s ITI,
    1 g / 42 Hz ring, tau 0.3 s -- the unguarded fit returns 4.4, 26.6, 81.6,
    27.4 and 59.9 mg per dose on a true 50 mg dose: 199.9 mg cumulative against
    250 mg, a 20% under-report of fluid an animal received, raising nothing. The
    same call with the real tau refuses. Both remain reachable; neither is
    reachable by omission.
    """
    t, mass, w = _trace(0.050, 5, ito_s=0.5, ring_g=1.0, ring_hz=42.0, ring_tau_s=0.3)
    with pytest.raises(TypeError, match="ring_tau_s"):
        fit_doses(t, mass, w)
    unguarded = fit_doses(t, mass, w, ring_tau_s=None)
    assert [round(x * 1000, 1) for x in unguarded.steps_g] == [4.4, 26.6, 81.6, 27.4, 59.9]
    assert unguarded.cumulative_g == pytest.approx(0.1999, abs=1e-4)
    with pytest.raises(ValueError, match="ring"):
        fit_doses(t, mass, w, ring_tau_s=0.3)


def test_a_ring_that_outlasts_the_plateau_is_refused_rather_than_fitted():
    """At 0.5 s ITI with a 0.3 s ring-down there is no ring-free portion of the
    plateau to take the drift slope from, and the estimator does not merely get
    noisy -- measured per-dose results ran from 4 mg to 82 mg on a true 50 mg
    dose. Refusing is the only honest answer; SS4's mode identification is what
    supplies ring_tau_s."""
    t, mass, w = _trace(0.050, 5, ito_s=0.5, ring_g=1.0, ring_hz=42.0, ring_tau_s=0.3)
    with pytest.raises(ValueError, match="ring"):
        fit_doses(t, mass, w, ring_tau_s=0.3)


def test_the_same_ring_is_fitted_happily_when_the_plateau_is_long_enough():
    t, mass, w = _trace(0.050, 5, ito_s=2.0, ring_g=1.0, ring_hz=42.0, ring_tau_s=0.3)
    fit = fit_doses(t, mass, w, ring_tau_s=0.3)
    for s in fit.steps_g:
        assert s == pytest.approx(0.050, abs=0.003)


def test_a_re_tare_sized_plateau_drop_is_refused():
    """SS3.3 marks a refill by going invalid, re-taring and re-entering at a new
    zero. `fit_doses` cannot see that marker -- it works in grams -- so a caller
    that did not split the record there hands it a trace with the drop inside a
    plateau. Measured with the guard off: steps of 50.0, 50.0, 50.0, -104.1, 4.1
    and 50.0 mg, cumulating to 100.0 mg against 300 mg truly delivered -- a 67%
    under-report of fluid an animal received. The drop is 104.1 mg where the
    quieter bounding plateau has no scatter at all, so it is refused.
    """
    t, mass, w = _trace(0.050, 6, ito_s=2.0)
    mass = _retare(t, mass, w, after_dose=3, step_g=0.050)

    unguarded = fit_doses(t, mass, w, ring_tau_s=None, retare_sigmas=float("inf"))
    assert [round(s * 1000, 1) for s in unguarded.steps_g] == [
        50.0, 50.0, 50.0, -104.1, 4.1, 50.0]
    assert unguarded.cumulative_g == pytest.approx(0.100, abs=1e-4)

    with pytest.raises(ValueError, match="re-tare"):
        fit_doses(t, mass, w, ring_tau_s=None)


def test_a_true_zero_dose_may_measure_negative_and_is_still_reported():
    """SS10's tube-out control, and the trap in the test above.

    Pump with the inlet tube out of the bottle: the witness reports N complete
    doses while the module must read zero delivered. That is the single test
    justifying this subsystem, and it only works if a genuinely-zero dose is free
    to come out negative -- at SS6.4's precision the measurement scatters about
    zero. Measured here at 2 mg per-sample noise: -1.29 to +0.73 mg per dose, one
    of them negative. A blanket "delivered mass is monotonic, reject negatives"
    would refuse this trace and turn "nothing was delivered" into an error rather
    than a measurement. The guard is scaled to the plateaus' own scatter for
    exactly this reason: -1.29 mg is 1.7 sigma, not 8.
    """
    t, mass, w = _trace(0.0, 5, ito_s=2.0, noise_g=0.002)
    fit = fit_doses(t, mass, w, ring_tau_s=None)
    assert fit.n_doses == 5
    assert [round(s * 1000, 2) for s in fit.steps_g] == [-1.29, 0.49, 0.73, 0.06, 0.21]
    assert min(fit.steps_g) < 0.0
    assert fit.cumulative_g == pytest.approx(0.0, abs=0.002)


def test_iti_jitter_costs_per_dose_accuracy_but_not_the_session_total():
    """The ring cancellation's one precondition that nothing varied.

    mass_fit's docstring says the contamination cancels "when each is evaluated at
    the same offset within its own window" -- consecutive plateaus being the same
    shape. Every other test here passes one scalar ito_s, so every window is
    identical by construction, and primate rigs jitter ITIs by design.

    Measured on the same 1 g / 42 Hz / 0.3 s ring at 2 s mean ITI with +-0.5 s of
    jitter: worst per-dose error 3.77 mg on this trace and 5.60 mg over seeds
    1-40, five more of which the ring floor refuses outright, against 1.77 mg for
    the uniform-ITI trace -- past the +-3 mg that test enforces. The session total
    is not what suffers: cumulative error is -2.43 mg on 250 mg here, 1.0%, and
    -7.5 to +9.0 mg over those seeds, because the per-dose errors are not
    one-signed. The per-dose number is what a calibration-drift claim rests on.
    """
    t, mass, w = _trace(0.050, 5, ito_s=2.0, ring_g=1.0, ring_hz=42.0, ring_tau_s=0.3)
    uniform = max(abs(s - 0.050) for s in fit_doses(t, mass, w, ring_tau_s=0.3).steps_g)

    t, mass, w = _trace(0.050, 5, ito_s=2.0, ring_g=1.0, ring_hz=42.0,
                        ring_tau_s=0.3, ito_jitter_s=0.5)
    fit = fit_doses(t, mass, w, ring_tau_s=0.3)
    jittered = max(abs(s - 0.050) for s in fit.steps_g)

    assert uniform == pytest.approx(0.00177, abs=1e-5)
    assert jittered == pytest.approx(0.00377, abs=1e-5)
    assert jittered > 0.003
    assert jittered < 0.006
    assert fit.cumulative_g == pytest.approx(0.250, abs=0.010)


def test_the_first_and_last_dose_carry_an_edge_bias_the_interior_doses_do_not():
    """The first pre-window contains no ring; the last post-window is longer.

    Measured on a 1 g / 42 Hz / 0.3 s ring at a uniform 2 s ITI: dose 1 reads
    1.772 mg low, dose 5 reads 0.513 mg high, and the three interior doses all
    read 0.990 mg low. The interior figure is what the cancellation is worth; the
    two edges are what it cannot reach. Task M2a owns the first window, because
    only the caller knows where a segment begins.
    """
    t, mass, w = _trace(0.050, 5, ito_s=2.0, ring_g=1.0, ring_hz=42.0, ring_tau_s=0.3)
    errs = [s - 0.050 for s in fit_doses(t, mass, w, ring_tau_s=0.3).steps_g]
    assert errs[0] == pytest.approx(-0.001772, abs=1e-6)
    assert errs[-1] == pytest.approx(+0.000513, abs=1e-6)
    for e in errs[1:-1]:
        assert e == pytest.approx(-0.000990, abs=1e-6)
    assert abs(errs[0]) > max(abs(e) for e in errs[1:-1])


def test_late_half_plateau_too_short_is_refused():
    """The late-half plateau (from midpoint to end) must also meet min_plateau_samples.

    A full plateau can pass the `ring_tau_s` duration floor yet have a late half too
    short to measure drift from. Without this check, the estimator silently falls back
    to the ring-contaminated full plateau. Measured on a 1 g / 42 Hz ring with 0.3 s
    tau: a 1.5 s plateau passing the 1.5 s floor at min_plateau_samples=250 puts
    the step from 48.6 mg to 40.6 mg on a true 50 mg dose -- an 8 mg / 19% silent
    swing. This refusal enforces the promise in fit_doses's docstring: no ring-free
    portion = refusal, not substitution.
    """
    t, mass, w = _trace(0.050, 5, ito_s=1.6, ring_g=1.0, ring_hz=42.0, ring_tau_s=0.3)
    with pytest.raises(ValueError, match="late half"):
        fit_doses(t, mass, w, ring_tau_s=0.3, min_plateau_samples=250)
```

- [ ] **Step 2: Run tests to verify they fail**

Run: `python3 -m pytest tests/test_mass_fit.py -v`
Expected: FAIL — `ModuleNotFoundError: No module named 'wl_juicer.mass_fit'`

- [ ] **Step 3: Write the implementation**

```python
# wl_juicer/mass_fit.py
"""Estimate delivered mass from a recorded trace and known dose times.

The dose times come from the witness record (juicer SS2.2), so this is not step
DETECTION -- it is amplitude estimation for a staircase whose step times are
already known. That is why precision goes as noise/sqrt(N) rather than as a
threshold, and it is the whole reason the two subsystems are worth having
together (spec SS2.4).

The estimator must never be given the nominal dose size. See
tests/test_mass_fit.py::test_the_fit_does_not_hallucinate_the_expected_dose.

WHY EACH PLATEAU IS DIFFERENCED AT ITS OWN CENTROID, rather than both being
extrapolated to the dose boundary. The obvious formulation -- fit a line to each
plateau, evaluate both at the midpoint of the dose gap -- is wrong in a way that
looks right and passes every noise-free test. Consecutive plateaus contain the
SAME ring-down shape measured from their own preceding dose, so the contamination
cancels exactly when each is evaluated at the same offset within its own window.
Evaluating both at an absolute midpoint instead puts them ~one dose period apart
in dose-relative coordinates, so any ring-induced slope error is multiplied by
that lever arm. Measured on a 1 g / 42 Hz ring at 2 s ITI: 6.7 mg of bias on a
50 mg dose -- 13%, silent, and in the direction of under-reporting delivery.

EDGE ASYMMETRY, AND WHAT IT COSTS. That cancellation needs consecutive windows to
be the same shape, and two of them are not. The FIRST dose's pre-window is
whatever precedes it, which at the start of a record holds no ring at all; the
LAST dose's post-window runs to the end of the trace rather than to the next
dose. Measured on a 1 g / 42 Hz / 0.3 s ring at a uniform 2 s ITI: dose 1 reads
1.77 mg low and dose 5 reads 0.51 mg high, against 0.99 mg low for the three
interior doses. Jitter the ITI and the same mechanism reaches every dose: at 2 s
mean with +-0.5 s of jitter the worst per-dose error measured 3.77 mg on the
trace test_iti_jitter_costs_per_dose_accuracy_but_not_the_session_total uses and
5.60 mg over seeds 1-40, past the +-3 mg the uniform-ITI ring test enforces.
Primate rigs jitter ITIs by design, so this is the ordinary case, not an edge one.

The welfare total is not what is at risk: cumulative error over those same 40
jittered traces ran -7.5 to +9.0 mg on 250 mg delivered, because the per-dose
errors are not one-signed and largely cancel in the sum. What is at risk is the
per-dose number, and the per-dose number is what any calibration-drift claim
rests on. Task M2a owns the first window's missing ring.
"""

from dataclasses import dataclass


@dataclass(frozen=True)
class DoseFit:
    steps_g: list[float]
    cumulative_g: float
    plateau_slopes_g_per_s: list[float]
    n_doses: int


def _linfit(xs: list[float], ys: list[float]) -> tuple[float, float]:
    """Least-squares y = a + b*x. Returns (a, b)."""
    n = len(xs)
    mx = sum(xs) / n
    my = sum(ys) / n
    sxx = sum((x - mx) ** 2 for x in xs)
    if sxx == 0.0:
        return my, 0.0
    sxy = sum((x - mx) * (y - my) for x, y in zip(xs, ys))
    b = sxy / sxx
    return my - b * mx, b


def _residual_sd(xs: list[float], ys: list[float]) -> float:
    """Scatter of a plateau about its own fitted line."""
    a, b = _linfit(xs, ys)
    ss = sum((y - (a + b * x)) ** 2 for x, y in zip(xs, ys))
    return (ss / len(xs)) ** 0.5


def _slice(t_s, mass_g, lo, hi):
    xs, ys = [], []
    for ti, mi in zip(t_s, mass_g):
        if lo <= ti <= hi:
            xs.append(ti)
            ys.append(mi)
    return xs, ys


def fit_doses(
    t_s: list[float],
    mass_g: list[float],
    dose_windows: list[tuple[float, float]],
    *,
    ring_tau_s: float | None,
    settle_s: float = 0.05,
    min_plateau_samples: int = 4,
    min_plateau_taus: float = 5.0,
    retare_sigmas: float = 8.0,
) -> DoseFit:
    """Fit each dose's step as the difference between the plateaus either side.

    Plateau-to-plateau by construction (spec SS6.2): every transient that returns
    to baseline -- fluid momentum, dose-synchronous tube tension, ring-down --
    cancels out of a difference of two identically-shaped windows.

    PRECONDITION: `t_s`/`mass_g` must be ONE validity-clean, single-tare interval.
    The caller decodes the channel first (`wl_juicer.mass.decode`), drops every
    non-VALID sample and splits the record at each re-tare; `fit_doses` works in
    grams, never sees volts, and so cannot see SS3.3's refill marker itself.

    `ring_tau_s` is REQUIRED and keyword-only, because its absence is a decision
    and must be made where it can be read. It is the ring-down time constant the
    module identifies from the dose impulses (spec SS4). When given, plateaus
    shorter than `min_plateau_taus * ring_tau_s` are REFUSED rather than fitted:
    below that there is no ring-free portion of the plateau from which to take
    the drift slope, and the result is not merely noisy but wrong by tens of
    percent in both directions. Measured at 0.5 s ITI with a 1 g / 42 Hz / 0.3 s
    ring: per-dose estimates of 4.4, 26.6, 81.6, 27.4 and 59.9 mg on a true
    50 mg dose, cumulating to 199.9 mg against 250 mg -- a 20% under-report that
    raises nothing. A caller with no identified ring writes `ring_tau_s=None`
    and takes that risk visibly; it must not inherit it by omission.

    `settle_s` is the time allowed after each dose's end before the post-dose
    plateau begins. The 0.05 s default is a conservative choice and nothing more.
    It is NOT derived from the spec's 50 ms figure: that figure is an inter-dose
    GAP (SS6.4), not a settling time, and SS4 declines to require settling at all
    -- "what the ring-down removal needs is not that the structure settle".
    Against a 0.3 s ring, 0.05 s is 0.17 time constants, so the window opens with
    the ring still at 85% of its amplitude, which is the opposite of settled.
    What the default does have is a hard consequence: at an inter-dose gap
    <= `settle_s` the post-window has zero or negative duration, so the estimator
    REFUSES. SS10's "per-dose precision degrades with rate, as predicted" control
    must therefore pass `settle_s` explicitly to reach its most informative
    point, juicer SS3.1's 50 ms sustained maximum; at the default it is refused
    there rather than measured.

    `min_plateau_samples` is the minimum number of samples required in each plateau.
    Both the full plateau and the late-half plateau (from the plateau's midpoint)
    must meet this threshold; otherwise the fit is refused rather than attempted.

    `retare_sigmas` is the backstop for the precondition above being broken. SS3.3
    signals a refill by dropping into the invalid region, re-taring and re-entering
    at a new zero, "rather than emit a downward jump that preprocessing must guess
    at" -- but a trace not split there puts that jump inside a plateau. Measured on
    a 6-dose trace re-tared a quarter of the way through the plateau after dose 4:
    steps of 50.0, 50.0, 50.0, -104.1, 4.1 and 50.0 mg, cumulating to 100.0 mg
    against 300 mg true -- a 67% under-report.

    This is NOT "delivered mass is monotonic, so reject negative steps". SS10's
    tube-out control -- the single test that justifies this subsystem -- feeds a
    true 0 mg dose, and at SS6.4's precision a genuinely-zero dose must be free to
    measure negative: -1.29 to +0.73 mg per dose, measured at 2 mg per-sample
    noise. Refusing those would turn "nothing was delivered" into an error rather
    than a measurement, which is this project's recurring defect wearing a safety
    check's clothes.

    So the yardstick is the step's own standard error, propagated from plateau
    scatter -- residual SD about each plateau's own fitted line -- taking the
    QUIETER of the two plateaus bounding the step, because a plateau inflated by
    the very discontinuity under test must not be allowed to excuse it. Measured,
    step/SE has RMS ~1.05 and a worst excursion of -3.9 over 1000 true-zero doses
    spanning 0.5-5 s ITI, while the re-tare above reaches -104.6 noiseless and
    -12.2 at 17 mg per-sample noise. The 8.0 default sits between: 2x clear of the
    worst noise excursion measured, 1.5x inside the worst re-tare measured.

    It is a backstop and is deliberately bounded, and the bound is a MAGNITUDE,
    not a placement. A level shift inside a plateau moves that plateau's mean by
    the shift times the fraction of the plateau after it, so a small shift lands
    inside the step's own noise however it is placed. Bisected to 1 mg, sweeping
    placement 0.05-0.95 over three seeds, the smallest shift caught at EVERY
    placement is:

        ITI 0.5 s  110 mg at 2 mg/sample noise,  546 mg at 17 mg
        ITI 2.0 s  115 mg                        242 mg
        ITI 5.0 s  110 mg                        188 mg

    17 mg was the twin build's differential figure. The single cell built under
    ruling R-M1 is ~12 mg per sample (class), between the two columns, and its
    band was not measured.

    Below that band a spurious shift is absorbed silently. That is acceptable
    only because it is not what this guard is for: SS3.3's re-tare follows a
    REFILL of a 1 L reservoir, so it is hundreds of grams. Checked at 5 g, 50 g
    and 400 g across all four cadences and every placement -- 228/228 caught,
    with no false refusal in 1200 true-zero traces. Buying the sub-gram band
    back would cost the tube-out control its margin, so the precondition above,
    not this, is what must hold for anything smaller than a refill.
    """
    if not dose_windows:
        return DoseFit([], 0.0, [], 0)

    bounds = []
    prev_end = t_s[0]
    for i, (ws, we) in enumerate(dose_windows):
        nxt = dose_windows[i + 1][0] if i + 1 < len(dose_windows) else t_s[-1]
        bounds.append((prev_end, ws, we + settle_s, nxt))
        prev_end = we + settle_s

    if ring_tau_s is not None:
        floor = min_plateau_taus * ring_tau_s
        for (_, _, bl, bh) in bounds:
            if bh - bl < floor:
                raise ValueError(
                    f"plateau {bh - bl:.3f} s is shorter than "
                    f"{min_plateau_taus} ring time constants ({floor:.3f} s); "
                    "no ring-free portion to take the drift slope from"
                )

    steps, slopes = [], []
    for i, (pre_lo, pre_hi, post_lo, post_hi) in enumerate(bounds):
        xs_a, ys_a = _slice(t_s, mass_g, pre_lo, pre_hi)
        xs_b, ys_b = _slice(t_s, mass_g, post_lo, post_hi)
        if len(xs_a) < min_plateau_samples or len(xs_b) < min_plateau_samples:
            raise ValueError(
                f"plateau too short: {len(xs_a)}/{len(xs_b)} samples, "
                f"need {min_plateau_samples}"
            )

        # Drift slope from the LATE half of the plateau, where the ring has decayed.
        xs_l, ys_l = _slice(t_s, mass_g, (post_lo + post_hi) / 2.0, post_hi)
        if len(xs_l) < min_plateau_samples:
            raise ValueError(
                f"plateau late half too short: {len(xs_l)} samples, "
                f"need {min_plateau_samples}; no ring-free portion to take the drift slope from"
            )
        _, slope = _linfit(xs_l, ys_l)

        c_a = sum(xs_a) / len(xs_a)
        c_b = sum(xs_b) / len(xs_b)
        l_a = sum(ys_a) / len(ys_a)
        l_b = sum(ys_b) / len(ys_b)

        step = (l_b - l_a) - slope * (c_b - c_a)

        # Standard error of that step, from the quieter plateau's own scatter.
        sd = min(_residual_sd(xs_a, ys_a), _residual_sd(xs_b, ys_b))
        m_l = sum(xs_l) / len(xs_l)
        sxx_l = sum((x - m_l) ** 2 for x in xs_l)
        var = sd * sd * (1.0 / len(xs_a) + 1.0 / len(xs_b))
        if sxx_l:
            var += (c_b - c_a) ** 2 * sd * sd / sxx_l
        se = var ** 0.5
        if step < -retare_sigmas * se:
            sigmas = abs(step) / se if se else float("inf")
            raise ValueError(
                f"dose {i}: step {step * 1000:.1f} mg is {sigmas:.1f} sigma below "
                f"zero, past the {retare_sigmas} allowed. Delivered mass does not "
                "fall, so this trace spans a re-tare (spec SS3.3) the caller did "
                "not split it at"
            )

        steps.append(step)
        slopes.append(slope)

    return DoseFit(steps, sum(steps), slopes, len(steps))
```

- [ ] **Step 4: Run tests to verify they pass**

Run: `python3 -m pytest tests/test_mass_fit.py -v`
Expected: PASS, 15 tests

- [ ] **Step 5: Commit**

```bash
git add wl_juicer/mass_fit.py tests/test_mass_fit.py
git commit -m "mass: staircase estimator, and the test that it cannot hallucinate a dose"
```

---

### Task M2a: The `decode()` → `fit_doses()` join **[agent]**

`wl_juicer/mass.py` says *"anything decoding the recorded NI channel imports it"* and
`fit_doses` states a precondition — one validity-clean, single-tare interval — but no task
writes the caller between them, and that seam is where the silent failures live. Measured with
the seam absent: a re-tare inside a 6-dose trace fits as steps of 50.0, 50.0, 50.0, −104.1, 4.1
and 50.0 mg, cumulating to 100.0 mg against 300 mg truly delivered — a 67% under-report of
fluid an animal received. Task M2's `retare_sigmas` catches that one, but a backstop is not an
owner: it is bounded by MAGNITUDE, absorbing level shifts below ~110-550 mg depending on
cadence and noise. Refill-scale re-tares -- what SS3.3 actually signals -- are caught 228/228.

**Files:**
- Create: `wl_juicer/mass_session.py`, `tests/test_mass_session.py`

**Interfaces:**
- Consumes: `wl_juicer.mass.decode`, `wl_juicer.mass_fit.fit_doses`, and the dose windows from
  the witness record (juicer §2.2).
- Produces: a segmenter that turns one recorded NI channel plus its dose windows into a list of
  per-segment `DoseFit`s, each covering one contiguous validity-clean, single-tare interval,
  and a per-session total that is the sum of those.

- [ ] **Step 1: Split the record; do not clean it**

Every non-`VALID` sample ends a segment, and the `FaultCode` that ended it is part of that
segment's record rather than something to drop. `REFILL_RETARE` and `TARING` establish a new
tare origin, so the segments either side of one are separate measurements and must never be
differenced — which is precisely what §3.3 bought by dropping into the invalid region *"rather
than emit a downward jump that preprocessing must guess at."* Nothing is interpolated across a
gap. A session total is the sum of the segments, and that is the only place a refill is allowed
to add up.

- [ ] **Step 2: A dose straddling a boundary belongs to neither segment**

A dose window overlapping a non-`VALID` interval has no plateau on one side. Drop it from the
fit and report it as dropped, with its reason and its time. A dose silently absent from a fit
is the under-report this module exists to prevent, so "dropped" must be a number the caller
reads, not an omission it cannot see.

- [ ] **Step 3: The first pre-window has no ring, and this is where that is owned**

`fit_doses` takes the first dose's pre-plateau from whatever precedes it, which at the start of
a segment contains no ring-down at all — measured at −1.77 mg against −0.99 mg for the interior
doses, on a 1 g / 42 Hz / 0.3 s ring at 2 s ITI. `fit_doses` cannot tell a segment start from
an ordinary plateau; this caller can, so the ring-floor check for that one window belongs here.

- [ ] **Step 4: Tests**

A synthetic record with a mid-run refill must yield two segments whose masses sum to the truth,
and must never yield one segment spanning the re-tare. A record with a fault burst across a
dose must drop that dose and say so. A record with no faults at all must produce exactly one
segment and the same answer `fit_doses` gives directly — otherwise the seam is not transparent
when nothing is wrong.

- [ ] **Step 5: Commit**

```bash
git add wl_juicer/mass_session.py tests/test_mass_session.py
git commit -m "mass: the decode-to-fit seam, which is where the silent failures live"
```

> **Done 2026-11-06** (`51e16e4`, `ace9f82`, `7ce44e3`) as `wl_juicer/mass_session.py`, with 23
> tests. Beyond Steps 1–4:
>
> - A dose dropped at either end of a segment takes its samples with it, so its step can never
>   land inside a neighbour's plateau.
> - A segment whose plateau is exactly undithered is refused, naming DESIGN RULE 2.
> - A session that had doses and fitted none of them reports `total_g = None`, never 0, and
>   so does a record with no `VALID` sample. With no doses and a valid record it is 0.0, with
>   `complete=True`.
>
> Its review found that §3.3's encoding has no value for a valid reading below zero delivered,
> which DESIGN RULE 2's dither produces after every tare. That is Task M17's reconciliation item
> 6, and the codec choice was open. Task M2b resolved it.

### Task M2b: Give the valid band headroom below zero **[agent]**

> Added 2026-11-06. Jake chose this resolution to Task M17's reconciliation item 6, over a
> firmware clamp (silent, about 6.2 mg low on the first dose after every tare) and over leaving
> it as guard (that dose is dropped every time).

**The defect.** §3.3 reserves the negative half of the range because delivered mass "is
unreachable by any valid measurement". The delivered *quantity* is monotonic. A *measurement* of
it at zero is not:
- DESIGN RULE 2's ≥ 15.6 mg dither puts about half the samples below zero after every tare.
- §6.3 budgets ~400 mg of creep divergence and 100–200 mg of cell nonlinearity over a worst-case
  session. Nothing gives either term a sign, so the floor is sized to hold them in full, as if
  one accrued before delivery began.
- §10's own re-tare test adds mass "at condensation rate" and requires that it "**does** appear
  as plateau drift". Near zero delivered, that is a valid negative reading.

The codec has no value for any of these. `encode_valid` raises on negative grams, and
`decode()` reads (0.05, 0.1) V as `GUARD`.

**The values.** Use these exactly:
- `MIN_VALID_G = -2.0`, a new constant in `wl_juicer/mass.py`.
- `V_VALID_MIN = V_ZERO + MIN_VALID_G * VOLTS_PER_GRAM`, i.e. 0.1 − 2 × 0.0098 = **0.0804 V**.

Why −2 g and not −1 g: it covers the quantified sub-zero terms (creep divergence ~0.4 g plus
nonlinearity ~0.2 g plus 5 σ of dither ~0.08 g, about 0.7 g) with about 3× margin. That margin
is for what nothing quantifies: the inlet-tube creep and thermal tension drift §13 calls
"unquantified", and §10's condensation rate, which no section gives a number for. It costs no
resolution, because it
uses band that §3.3 leaves undefined (item 1). It leaves 30.4 mV of guard between it and
`V_ABSENT_TOL` (0.05 V), about 200 σ of dither.

**Files:**
- Modify: `wl_juicer/mass.py`, `tests/test_mass_codec.py`
- Modify: `wl_juicer/mass_session.py` (LIMITS), `tests/test_mass_session.py`
- Modify: `docs/superpowers/specs/2026-09-19-wl-juicer-mass-module-design.md` (§3.3 table and
  its first paragraph, decision 6 in §9)
- Modify: this plan, in four places:
  - Global Constraints' encoding bullet;
  - Task M1's two code blocks, which must stay byte-identical to the two files;
  - Task M14's mirrored-constants list and Task M16 Step 4's assertion list, both gaining
    `MIN_VALID_G` and `V_VALID_MIN`;
  - Task M17 items 1 and 6, marked resolved by this task.

- [x] **Step 1: The codec**

`encode_valid(g)` accepts `MIN_VALID_G <= g <= FULL_SCALE_G`. `decode(v)` returns `VALID` with
`grams = (v − V_ZERO) / VOLTS_PER_GRAM` for `v >= V_VALID_MIN`. Those grams are negative below
`V_ZERO` and must not be clamped to 0. `(V_ABSENT_TOL, V_VALID_MIN)` stays `GUARD`.
"Valid, zero delivered" is still exactly `V_ZERO`, and no failure may decode as it. Below
`MIN_VALID_G` the firmware must emit a fault, never clamp; which fault is Task M14's choice, and
§3.3 says so.

- [x] **Step 2: Codec tests**

- Boundaries: `V_VALID_MIN` decodes `VALID` at −2.0 g; just below it decodes `GUARD`; `V_ZERO`
  is still the only voltage that reads 0.0 g.
- The round trip holds across [−2, 500] g.
- `encode_valid(-2.0)` succeeds; `encode_valid(-2.001)` raises.
- Every existing "no failure reads as valid zero" sweep still passes, unchanged.

- [x] **Step 3: The seam inherits it**

`mass_session`'s LIMITS loses the I-1 paragraph's open question: state the resolution and its
bound. The no-clamp test at 15.6 mg must now FIT dose 0, unbiased within a measured tolerance,
rather than pin its drop. Keep a test that a sub-floor excursion (e.g. −2.5 g) still ends a
segment as `GUARD`. Remove the `clamp_at_zero` fixture parameter if nothing still needs it.

- [x] **Step 4: The documents**

- §3.3: amend the table and the "unreachable" sentence so that they say what is monotonic and
  what is not. Amend decision 6 in §9 to match.
- Mark M17 items 1 and 6 resolved by M2b, keeping their text as the record.
- Re-verify that the four plan code blocks match the files byte for byte.

- [x] **Step 5: Commit**

```bash
git add wl_juicer/mass.py tests/test_mass_codec.py wl_juicer/mass_session.py \
        tests/test_mass_session.py docs/superpowers/specs/2026-09-19-wl-juicer-mass-module-design.md \
        docs/superpowers/plans/2026-09-19-wl-juicer-mass-module.md
git commit -m "mass: a valid reading may sit 2 g below zero, because a measurement at zero is not monotonic"
```

> **Done 2026-11-06** (`adccce6`) as `MIN_VALID_G = -2.0` and `V_VALID_MIN` in
> `wl_juicer/mass.py`, with 15 codec tests and 28 session tests. Beyond Steps 1-4:
>
> - **Step 2's "unchanged" did not hold for the one sweep.** Its not-VALID gate moved from
>   `v < V_ZERO` to `v < V_VALID_MIN`, and it gained `(grams < 0) == (v < V_ZERO)` for every
>   VALID reading, because the old gate is exactly what this task reverses. Its other
>   assertions are unchanged, and the task review mutation-tested it as no weaker.
> - `clamp_at_zero` is gone: every session fixture is unclamped, which is what the firmware must
>   emit. All nine tolerances were re-measured; none grew, and `TOL_BURST_TOTAL` fell from
>   0.004 to 0.003.
> - The spec's §3.3 and decision 6 now say what is monotonic (the delivered quantity) and what
>   is not (a measurement of it at zero).

---

## Track M0 — the things that must not wait

### Task M3: Close the specialty parts **[human quotes, agent produces the shortlist]**

§13 records that **no load cell, ADC, DAC, MCU or panel has been selected**, so every
part-dependent figure in the spec is provisional. This task closes that, from primary sources,
per `CLAUDE.md`: open the datasheet and read the passage relied on.

**Files:**
- Create: `hardware/massmod-part-selection.md`

- [ ] **Step 1: Load cells — 2 kg, one fitted, a matched second named for the twin**

Requirement: 2 kg capacity (gross load ~1.1 kg), single-point, with a published **temperature
effect on zero** figure. Record it — §6.3 carries thermal drift as a class estimate and this is
what replaces it. Two cells from the same batch; note the batch, because §6.3's cancellation
assumes matched behaviour rather than merely matched nominal capacity.

> **Amended 2026-12-07 (ruling R-M1).** Buy **one** cell for the build. Name the part and batch
> rule for a matched second, so that the twin stays a parts order, but do not order it. In single
> mode two figures are no longer cancelled, and they now set the valid floor's margin (§3.3), so
> record both from the datasheet:
> - **temperature effect on zero**, replacing the class 40–100 mg/°C;
> - **creep**, replacing the class 0.22–0.55 g after a fill, and **in what units**. If it is % of
>   rated output at rated load, it scales with the applied 1.1 kg. If the datasheet says it does
>   not scale, §3.3's bad-end sum becomes 1.79 g against the 2 g floor. Either way, say which in
>   §3.3.

Also record **rated deflection at capacity**. §4's 42 Hz assumes ~0.25 mm; the real figure moves
the resonance and therefore the carrier-stiffness requirement.

- [ ] **Step 2: Bridge ADC — the figure that propagates into every precision number**

Requirement: 2 differential channels (or 1 with a low-leakage mux), 24-bit, **ratiometric to the
same excitation that drives both bridges** (§6.3 — this is what cancels excitation drift), ≥ 250
SPS with the noise figure read from the part's own noise table **at that rate and gain**, not
scaled.

§6.4's ~12 mg RMS/sample/cell is a class estimate. Replace it here and, if it differs materially,
say so rather than leaving §6.4 stale.

> **Amended 2026-12-07 (ruling R-M1).** Keep a 2-channel part: channel R is the twin's slot. If it
> multiplexes, record that single mode never selects channel R, so an open input cannot disturb W.
> Then **re-run §6.4's single-cell column at the selected part's noise figure**, with the same
> harness: `tests/test_mass_fit.py::_trace`, 6 × 50 mg, `ring_tau_s=None`, seeds 1–40, through
> `fit_doses` and `segment_session`. Do not rescale it by hand. §10's bring-back threshold is
> 2× its 2 s row, so a stale column makes that threshold wrong.

- [ ] **Step 3: DAC — and check the criterion that is easy to miss**

Requirement: ≥ 18-bit, and a **constant-current topology**, so update rate does not modulate
supply current (§5.4 mitigation 3). This is a selection criterion, not a nice-to-have: it is one
of the three independent mitigations for the only in-band mechanism in the design.

- [ ] **Step 4: E-ink panel — resolve §13's open assumption**

§5.5's claim that the switching exception is *bounded* rests on the charge pump being
**update-triggered only**. §13 records this as assumed, not read. Read the driver datasheet and
record: topology, switching frequency, whether it free-runs while powered, and current draw during
and between updates.

**If it free-runs while powered, §5.5's argument fails as written** and the fallback is the
reflective-LCD path from decision 7's rationale. Record that outcome rather than working around it.

- [ ] **Step 5: MCU, flash, battery, enclosure, calibration mass**

MCU: any 3.3 V part with two SPI buses and enough RAM for the ring-down identification; note that
DESIGN RULE 1 forbids sleep modes, so low-power figures are irrelevant to the choice.
Flash: ≥ 32 Mbit (§12's forensic log; 250 SPS × 2 ch × 24 bit × 4 h ≈ 11 MB).
Battery: sized for days at ~50 mA with **no duty cycling**.
Enclosure: die-cast, with room for a mesh-backed display window (§7).
Calibration mass: 500 g, class M1, traceable (§8).

- [ ] **Step 6: Reconcile §12 and commit**

Update the cost table against real quotes. §12 already records that the ~€120–160 figure quoted
during design was wrong; do not let the ~€200–270 replacement go stale the same way. *(R-M1: §12
now carries two figures: ~€180–245 for the single build and ~€200–270 with the twin option. Update
both.)*

```bash
git add hardware/massmod-part-selection.md docs/superpowers/specs/2026-09-19-wl-juicer-mass-module-design.md
git commit -m "parts: mass module selections from primary sources, and what they change in the spec"
```

---

### Task M4: Confirm the `wl-sync` misc analog input **[human confirms at the rig]**

§11.1 claims this design owes `wl-sync` nothing. That claim rests on three misc analog BNCs being
available, which was read from a design document, not from the rig.

- [ ] **Step 1: Confirm at the board, not in the document**

Three things:
1. All three misc analog inputs are physically present and unoccupied.
2. Which one carries the quad comparator's fourth channel, brought out **unpopulated** per that
   board's §6.5 — the module should not take that one if a comparator may ever be populated there.
3. The ÷1/÷2 switch is reachable and set to **÷1** for the chosen input.

- [ ] **Step 2: If any of the three is false, this is a plan change, not a workaround**

§11.1 is a load-bearing claim. If the inputs are spoken for, stop and re-open §3.2 rather than
improvising a destination — juicer §2.3 already records `wl-sync` as having no spare digital
channel, and quietly discovering the same on the analog side would invalidate the architecture's
central simplification.

- [ ] **Step 3: Record the answer in the interface note stub**

```bash
git add docs/mass-module-interface-note.md
git commit -m "docs: which misc analog input the mass module takes, confirmed at the rig"
```

---

## Track M2 — schematic

### Task M5: Module symbols, footprints, and the sheet hierarchy **[agent]**

**Files:**
- Create: `hardware/gen/gen_massmod_lib.py`, `hardware/gen/gen_massmod_footprints.py`,
  `hardware/gen/gen_massmod.py`, `hardware/massmod/massmod.kicad_sch`,
  `hardware/massmod/sym-lib-table`, `hardware/massmod/fp-lib-table`
- Modify: `tests/test_footprint.py` (extend to cover `hardware/lib/wl-massmod.pretty/`)

**Interfaces:**
- Produces: the root sheet with three `(sheet ...)` symbols named `afe`, `io`, `power`.
  Tasks M6–M8 each write one child sheet into `hardware/massmod/sheets/`.

- [ ] **Step 1: Custom footprints stock KiCad does not carry**

Two, both mechanical:

1. **Load cell pigtail land** — 4-way keyed, one per cell. Keying matters: the two bridges are
   wired in opposition (§1), so a reversed cell inverts a channel and the differential silently
   becomes a sum. §10's polarity test catches it at bring-up; the keying stops it happening.
   *(R-M1: both lands are still generated and placed. `J_CELL_R` is the twin's slot and is DNP.
   In single mode a reversed W reads a lifted mass as −500 g and faults below the floor, which is
   §10's single-mode polarity row.)*
2. **E-ink FPC land** — per the panel selected in Task M3 Step 4.

- [ ] **Step 2: Extend the geometry tests to the new footprint library**

`tests/test_footprint.py` already ports `wl-shook`'s three assertions — courtyard-encloses-pads,
no pad of one component overlapping another's, nothing inside another part's hole. Parameterise
its library path so it runs over `wl-juicer.pretty/` and `wl-massmod.pretty/` both.

Run it with a deliberate negative control — a footprint whose courtyard is knowingly too small —
and confirm it fires for the new library too. A test that only ever ran against the old library is
a check that cannot fail on this board.

- [ ] **Step 3: Register the BNC footprint, and register the right one**

`Connector_Coaxial:BNC_TEConnectivity_1478204_Vertical`, ordered as **Amphenol RF 112404**.

**Never `Connector_Coaxial:BNC_PanelMountable_Vertical`.** Per `wl-shook/docs/wl-sync-bnc-warning.md`
its pad 2 is a 15.24 mm annular ring around a 9.65 mm drill at local (−12.7, 0) — **outside its own
courtyard**, so courtyard-based collision checks are blind to it. On `wl-shook` it put a hole
through two op-amps. This is the second board in this repo to carry a panel BNC and therefore the
second chance to pay for that lesson.

- [ ] **Step 4: Root sheet and three child sheets**

Use `Sch.sheet()` for each, same as `gen_juicer.py`. Global labels connect project-wide by name, so
no hierarchical sheet pins are needed.

- [ ] **Step 5: Run, verify, commit**

```bash
python3 hardware/gen/gen_massmod_footprints.py
python3 hardware/gen/gen_massmod_lib.py
python3 hardware/gen/gen_massmod.py
python3 -m pytest tests/test_footprint.py -v
git add hardware/ tests/test_footprint.py
git commit -m "hardware: mass module symbols, footprints, sheet hierarchy"
```

---

### Task M6: Analog front end sheet **[agent]**

**Files:**
- Create: `hardware/gen/gen_massmod_afe.py`, `hardware/massmod/sheets/afe.kicad_sch`

**Interfaces:**
- Consumes: `+5VA`, `GNDA`, `+3V3M`, `GNDD` (Task M8).
- Produces: `VEXC_P`, `VEXC_N`, `W_SIG_P`, `W_SIG_N`, `R_SIG_P`, `R_SIG_N`,
  `ADC_SCLK`, `ADC_MISO`, `ADC_MOSI`, `ADC_CS_N`, `ADC_DRDY_N`.

- [ ] **Step 1: One excitation source, and assert it in `self_check()`**

Both bridges take `VEXC_P`/`VEXC_N` from **one** reference, and the ADC measures ratiometrically
against that same pair. §6.3 lists excitation drift as cancelling; that cancellation is a property
of there being one source, and nothing else on the sheet enforces it.

Follow the sibling idiom: `self_check()` asserts the net appears exactly once as a source, the way
`gen_juicer_sensors.py` asserts `STEP`, `DIR` and `WITNESS_OUT` never appear as label text.

- [ ] **Step 2: The two bridges, wired in opposition — cell R's kept, unpopulated**

> **Amended 2026-12-07 (ruling R-M1).** Draw both, exactly as below, and mark `J_CELL_R` (and any
> part that serves only cell R) **DNP** with KiCad's `dnp` flag, so that the BOM in Task M10 omits
> it and the board keeps the footprint. `R_SIG_P`/`R_SIG_N` still reach the ADC's second channel
> and `J_CELL_R` still takes `VEXC_P`/`VEXC_N`: fitting cell R must not need a board change. The
> silkscreen at `J_CELL_R` reads `CELL R — TWIN MODE ONLY, SET STRAP`.

Cell W and cell R differ only in which way their signal pair lands. Add a silkscreen note at each
connector naming which is which — §10's polarity test (500 g on W, then on R, opposite directions)
is the check, and a legible board is what makes the check quick rather than an afternoon.

- [ ] **Step 3: DC excitation only — no chopping**

A chopped bridge is the standard precision-weighing trick and it is **forbidden here**: it is a
deliberate RF source beside headstages, which juicer decision 6 and `wl-sync` decision 3 both
reject in those words. The 1/f drift that chopping would remove is handled by the windowed
differential measurement instead (§6.1). Put that reasoning in the sheet's annotation block, not
only in the plan — the next reader will otherwise "fix" it.

- [ ] **Step 4: ADC, decoupling, and the analog/digital ground boundary**

`GNDA` and `GNDD` join at exactly one point, on this sheet, at the ADC. Assert the single join in
`self_check()`.

- [ ] **Step 5: Run, verify, commit**

```bash
python3 hardware/gen/gen_massmod_afe.py
kicad-cli sch erc --exit-code-violations hardware/massmod/massmod.kicad_sch
git add hardware/
git commit -m "hardware: mass module AFE -- one excitation, two opposed bridges, DC by decision"
```

---

### Task M7: IO sheet — MCU, DAC, output stage, display, flash **[agent]**

**Files:**
- Create: `hardware/gen/gen_massmod_io.py`, `hardware/massmod/sheets/io.kicad_sch`

**Interfaces:**
- Consumes: `+3V3M`, `GNDD`, `+5VA`, `GNDA`, `VBATM_SENSE`, and all five ADC nets from Task M6.
- Produces: `MASS_OUT`, `BTN_DISP_N`. Local, not contract (R-M1): `MODE_SINGLE_N`, `MODE_TWIN_N`.

- [ ] **Step 1: Output stage, scaled to the codec's constants**

The output spans `V_INVALID_MIN = −5.0 V` to `V_MAX = +5.0 V` at the BNC, into the breakout's ÷1
setting. Task M1's `VOLTS_PER_GRAM = 9.8 mV/g` is the number the gain-setting network must realise;
take it from `wl_juicer.mass`, and put the constant's *name* in the sheet annotation so the two
cannot drift apart silently.

- [ ] **Step 2: Reconstruction filter — and the trap in choosing its corner**

A low-pass after the DAC removes update steps from the signal. **It must not remove the dither.**
DESIGN RULE 2: the output must still pass ≥ ~1 LSB of NI noise (~15.6 mg, i.e. ~153 µV), or the
quantiser stops averaging and starts biasing (§6.5).

Corner placed above the module's own noise bandwidth and below the DAC update rate. Record both
numbers in the annotation block, because the correct value here looks like a mistake to anyone who
has not read §6.5.

- [ ] **Step 3: Series resistance, clamps, and a common-mode choke at the BNC**

House convention, and juicer decision 16 for the choke — inboard of the 360° shield bond.

- [ ] **Step 4: Display — momentary power, not momentary backlight**

`BTN_DISP_N` gates power to the **whole display module**, so the driver's oscillator is
electrically absent during a session (§7). Spring-return, no latch. The same signal reaches the MCU
so firmware can mark the output invalid while it is held (Task M14).

- [ ] **Step 5: Flash for the forensic log**

≥ 32 Mbit on its own chip select. Its only job is §12's forensic log — the live channel is what the
experiment uses, and this is what gets opened when a session looks wrong.

- [ ] **Step 5a: The mode strap** *(added 2026-12-07, ruling R-M1)*

Two MCU inputs, `MODE_SINGLE_N` and `MODE_TWIN_N`, each with its own pull-up to `+3V3M`, and one
3-pin header `SINGLE – GND – TWIN` (or two solder jumpers) that pulls exactly one of them to `GNDD`.
Assemble it strapped `SINGLE`. There must be two pins and not one: with a single pin and a
pull-up, a broken strap reads as whichever mode the pull-up means, and §4 forbids a mode the
module did not positively read. Silkscreen the two positions by name, beside `J_CELL_R`'s note.
`self_check()` asserts that each strap net reaches exactly one MCU pin, one pull-up and the
header, and that neither strap net is tied to a supply. Put §4's reason in the annotation block:
*"never autodetected — a broken cell R must not look like not fitted"*.

- [ ] **Step 6: Run, verify, commit**

```bash
python3 hardware/gen/gen_massmod_io.py
kicad-cli sch erc --exit-code-violations hardware/massmod/massmod.kicad_sch
git add hardware/
git commit -m "hardware: mass module IO -- output stage, deliberately under-filtered, momentary display"
```

---

### Task M8: Power sheet **[agent]**

**Files:**
- Create: `hardware/gen/gen_massmod_power.py`, `hardware/massmod/sheets/power.kicad_sch`

**Interfaces:**
- Produces: `VBATM`, `+5VA`, `+3V3M`, `GNDA`, `GNDD`, `CHASSISM`, `VBATM_SENSE`.

- [ ] **Step 1: Battery, BMS, and LDOs only**

No switching regulator in the signal path. The charger is a switcher and runs only out of session,
exactly as juicer §5 and §7.3 have it.

- [ ] **Step 2: The charge interlock, mechanically**

juicer decision 11 and §7.3: a sliding cover plate that exposes the charge jack **or** permits the
power switch to reach RUN, never both. This module is battery-powered and floating for the same
reason the juicer is; a USB cable left plugged in bonds its reference to mains earth the instant it
mates, whether or not charging is inhibited.

Same failure, same fix, and it is a machined plate rather than a checklist line.

- [ ] **Step 3: Sized for DESIGN RULE 1**

The MCU never sleeps (§5.4), so size the pack against a flat ~50 mA, not against a duty-cycled
average. Days of runtime, not hours. Record the figure so Task M16 can check it.

- [ ] **Step 4: Chassis reference**

Internal 0 V to `CHASSISM` through 1 MΩ ∥ 10 nF, same treatment as juicer §7.2 — potential defined,
no DC loop. The coax shield bonds 360° at entry.

- [ ] **Step 5: Run, verify, commit**

```bash
python3 hardware/gen/gen_massmod_power.py
kicad-cli sch erc --exit-code-violations hardware/massmod/massmod.kicad_sch
git add hardware/
git commit -m "hardware: mass module power -- LDOs only, mechanical charge interlock"
```

---

### Task M9: Netlist contract tests and full ERC **[agent]**

**Files:**
- Create: `tests/schgraph.py`, `tests/test_massmod_netlist.py`
- Modify: `tests/test_netlist.py` (import the extracted graph builder instead of defining it)

**Interfaces:**
- Produces: `build_graph(sheets_dir: Path) -> dict[str, set[str]]`, mapping net name → set of
  `"REF.PIN"`, reconstructed from `*.kicad_sch` in `sheets_dir`.

> **This reads the schematics, not an exported netlist — and that is the house idiom, not a
> shortcut.** `tests/test_netlist.py` already reconstructs connectivity from the project's own
> `.kicad_sch` files, because *"a net joins every pin labelled with its text (the house idiom: a
> global label at each pin's own coordinate, no wires)"* and *"the test needs no kicad-cli."* A
> second, parallel path through `kicad-cli sch export netlist` would be a second source of truth
> about the same board. There is no `check_juicer_netlist.py` in this repo; do not write a
> `check_massmod_netlist.py` to match a file that was never built.

- [ ] **Step 1: Extract `build_graph` from `test_netlist.py`, parameterised by sheets directory**

Move `build_graph()` from `tests/test_netlist.py` into `tests/schgraph.py`, changing its hardcoded
`SHEETS` constant into a `sheets_dir` argument. Keep the `sys.path` insertion that lets it
`from kicad_sch import extract_symbol, pin_pos, unit_pins`.

- [ ] **Step 2: Point `test_netlist.py` at it and prove nothing broke**

```python
# tests/test_netlist.py  -- replace the local build_graph definition with:
from tests.schgraph import build_graph

SHEETS = REPO_ROOT / "hardware" / "juicer" / "sheets"

@pytest.fixture(scope="module")
def graph():
    return build_graph(SHEETS)
```

Run: `python3 -m pytest tests/test_netlist.py -v`
Expected: PASS, every test, unchanged.

**This is the guard on the whole task.** `test_netlist.py` is what proves juicer §4.3's welfare
property — that the supervisor cannot reach the step or witness path. If refactoring it changes any
result, stop and revert; the mass module does not get to put that property at risk.

- [ ] **Step 3: Write the failing tests**

```python
# tests/test_massmod_netlist.py
from pathlib import Path

import pytest

from tests.schgraph import build_graph

REPO_ROOT = Path(__file__).parents[1]
MASSMOD_SHEETS = REPO_ROOT / "hardware" / "massmod" / "sheets"
JUICER_SHEETS = REPO_ROOT / "hardware" / "juicer" / "sheets"

CONTRACT_NETS = {
    "VBATM", "+5VA", "+3V3M", "GNDA", "GNDD", "CHASSISM",
    "VEXC_P", "VEXC_N",
    "W_SIG_P", "W_SIG_N", "R_SIG_P", "R_SIG_N",
    "ADC_SCLK", "ADC_MISO", "ADC_MOSI", "ADC_CS_N", "ADC_DRDY_N",
    "MASS_OUT",
}


@pytest.fixture(scope="module")
def nets():
    return build_graph(MASSMOD_SHEETS)


def test_the_contract_is_exactly_eighteen_nets(nets):
    assert len(CONTRACT_NETS) == 18
    assert CONTRACT_NETS <= set(nets)


def test_one_excitation_source_only(nets):
    """SS6.3's cancellation of excitation drift is a property of there being ONE
    source measured ratiometrically. Two regulators, or a second reference, would
    silently remove a cancellation the spec claims -- and nothing on the sheet
    would look wrong."""
    for net in ("VEXC_P", "VEXC_N"):
        drivers = {p.split(".")[0] for p in nets[net]
                   if p.split(".")[0].startswith(("U", "REF"))}
        assert len(drivers) == 1, f"{net} driven by {drivers}"


def test_both_bridges_see_the_same_excitation(nets):
    refs = {p.split(".")[0] for p in nets["VEXC_P"]}
    assert {"J_CELL_W", "J_CELL_R"} <= refs


def test_analog_and_digital_ground_join_exactly_once(nets):
    join = nets["GNDA"] & nets["GNDD"]
    assert len(join) <= 1, f"GNDA/GNDD joined at {sorted(join)}"


def test_the_module_shares_no_net_name_with_the_juicer():
    """SS3.4: the module connects to nothing on the juicer. Colliding net names are
    how two boards quietly become one board in a reader's head, and then in a
    reviewer's."""
    juicer = set(build_graph(JUICER_SHEETS))
    assert CONTRACT_NETS.isdisjoint(juicer)


def test_no_net_has_only_one_pin(nets):
    """Ported from test_netlist.py: a one-pin net is a typo that ERC will not catch."""
    singles = {n for n, pins in nets.items() if len(pins) < 2}
    assert not singles, f"single-pin nets: {sorted(singles)}"


def test_the_cell_r_slot_is_kept(nets):
    """Ruling R-M1: one bottle is built, and the twin stays a parts change. Cell R's
    footprint stays on its signal pair and on the one excitation, unpopulated."""
    for net in ("R_SIG_P", "R_SIG_N", "VEXC_P", "VEXC_N"):
        assert "J_CELL_R" in {p.split(".")[0] for p in nets[net]}, net


def test_the_mode_strap_reaches_the_mcu(nets):
    """Ruling R-M1: the mode comes from a strap read at boot, never from the cells.
    Two positions on two pins, so a broken strap (neither) is detectable."""
    for net in ("MODE_SINGLE_N", "MODE_TWIN_N"):
        refs = {p.split(".")[0] for p in nets.get(net, ())}
        assert any(r.startswith("U") for r in refs), f"{net}: no MCU pin"
        assert any(r.startswith("R") and not r.startswith("REF") for r in refs), f"{net}: no pull-up"
        assert any(r.startswith("J") for r in refs), f"{net}: no strap header"
```

> **Amended 2026-12-07 (ruling R-M1).** The last two tests are new. Add a third, which
> `build_graph` cannot express because it returns nets only: read the symbol instances in
> `hardware/massmod/sheets/afe.kicad_sch` and assert that `J_CELL_R` carries KiCad's `dnp` flag and
> `J_CELL_W` does not. Its negative control is to clear the flag in a scratch copy and confirm the
> test fails. If the strap uses solder jumpers rather than a header, change the `"J"` prefix to the
> jumpers' reference prefix; do not delete the assertion.

- [ ] **Step 4: Run tests to verify they fail**

Run: `python3 -m pytest tests/test_massmod_netlist.py -v`
Expected: FAIL — `hardware/massmod/sheets` has no schematics until Tasks M6–M8 have run.

- [ ] **Step 5: Run the module generators, then the tests and full ERC**

```bash
python3 hardware/gen/gen_massmod_afe.py
python3 hardware/gen/gen_massmod_io.py
python3 hardware/gen/gen_massmod_power.py
python3 -m pytest tests/test_massmod_netlist.py tests/test_netlist.py -v
kicad-cli sch erc --exit-code-violations hardware/massmod/massmod.kicad_sch
```
Expected: PASS, 9 new tests (6, plus R-M1's three), juicer tests unchanged; ERC clean

- [ ] **Step 6: Run the EMC rule set, and record what it cannot see**

```bash
python3 -m kicad_happy.emc --schematic hardware/massmod/massmod.kicad_sch \
  --out analysis/massmod/emc.json
```

§13 records that this analyzer *"cannot account for enclosure effects (shielding, apertures,
seams)"* — which on this board includes the display window. Commit the output **and** a note saying
what it did not check, so a clean run is never mistaken for a clean board.

- [ ] **Step 7: Commit**

```bash
git add tests/schgraph.py tests/test_massmod_netlist.py tests/test_netlist.py analysis/massmod/
git commit -m "hardware: mass module contract tests on the shared schematic graph, ERC clean"
```

---

## Track M3 — layout, enclosure, fabrication

### Task M10: BOM lock and pre-layout review **[agent produces, human signs off]**

- [ ] **Step 1: BOM from the schematic, reconciled against §12**

```bash
kicad-cli sch export bom -o hardware/massmod/massmod-bom.csv \
  hardware/massmod/massmod.kicad_sch
```

§12 already carries one correction — the ~€120–160 quoted in conversation omitted the enclosure,
battery, BNC, carrier plate, second bottle and calibration mass. Reconcile the real BOM against the
~€200–270 table and correct it in the spec rather than in a comment.

> **Amended 2026-12-07 (ruling R-M1).** The exported BOM must **omit `J_CELL_R`** (DNP). If it
> lists it, the `dnp` flag is not set. Keep a separate, short **twin option** list, quoted but not
> ordered: cell R from the same batch rule as cell W (Task M3 Step 1), the second bottle and its
> 0.2 µm vent filter, and the mating half of `J_CELL_R`. Reconcile §12's two figures: the single
> build (~€180–245) and the twin option (back to ~€200–270).

- [ ] **Step 2: Every part has a real orderable number, in stock**

Same standard as juicer Task 11. A BOM line without a distributor part number is not locked.

- [ ] **Step 3: Human sign-off gate**

Do not proceed to layout without it. This mirrors juicer Task 11's gate and exists for the same
reason: layout is where mistakes become expensive.

```bash
git add hardware/massmod/massmod-bom.csv docs/superpowers/specs/2026-09-19-wl-juicer-mass-module-design.md
git commit -m "hardware: mass module BOM locked, SS12 reconciled against real quotes"
```

---

### Task M11: Floorplan and placement **[human-led, agent produces the floorplan]**

**Files:**
- Create: `hardware/gen/gen_massmod_pcb.py`, `hardware/massmod/floorplan.md`,
  `hardware/massmod/massmod.kicad_pcb`

- [ ] **Step 1: Floorplan, with the bridge inputs as the organising constraint**

The bridge signals are the only microvolt-level nets on the board. Keep them short, differential,
away from the MCU and the e-ink drive, and away from the DAC update edges. Everything else can move.

- [ ] **Step 2: Placement, then the geometry tests**

```bash
python3 hardware/gen/gen_massmod_pcb.py
python3 -m pytest tests/test_footprint.py -v
```

- [ ] **Step 3: DRC after routing**

```bash
kicad-cli pcb drc --exit-code-violations hardware/massmod/massmod.kicad_pcb
```

- [ ] **Step 4: Re-run the EMC rule set at layout**

```bash
python3 -m kicad_happy.emc --pcb hardware/massmod/massmod.kicad_pcb \
  --out analysis/massmod/emc-pcb.json
```

- [ ] **Step 5: Commit**

```bash
git add hardware/ analysis/massmod/
git commit -m "hardware: mass module placed, routed, DRC clean"
```

---

### Task M12: Fab outputs **[agent]**

- [ ] **Step 1: Gerbers, drill, position files**

```bash
kicad-cli pcb export gerbers -o hardware/massmod/fab/ hardware/massmod/massmod.kicad_pcb
kicad-cli pcb export drill   -o hardware/massmod/fab/ hardware/massmod/massmod.kicad_pcb
kicad-cli pcb export pos     -o hardware/massmod/fab/massmod-pos.csv hardware/massmod/massmod.kicad_pcb
```

- [ ] **Step 2: Commit**

```bash
git add hardware/massmod/fab/
git commit -m "hardware: mass module fab outputs"
```

---

### Task M13: Carrier, bottle platforms, height spacer, display window **[agent]**

**Files:**
- Create: `chassis/gen_carrier.py`, `chassis/out/`

- [ ] **Step 1: One carrier plate, both cell positions**

§4 and decision 12: both bottles on one plate, or structural vibration stops being common mode.
The plate is the part that makes the twin work, so it is the part whose stiffness is specified.

> **Amended 2026-12-07 (ruling R-M1).** The single build mounts cell W only, but the plate still
> carries both cell positions and both platforms, and it is sized for **two** full bottles. Two
> bottles are the heavier case, so the lower first mode, so Step 2's requirement is met for the
> twin and holds with margin for the single build. Fitting cell R must stay a parts change. The
> unfitted cell R position takes nothing in the single build: no spacer, and no bottle on the
> reference platform.

- [ ] **Step 2: Carrier first mode above ~120 Hz**

≈3× the cell assembly's ~42 Hz, so the two modes are unambiguous in Task M14's fit. Compute the
plate's first mode from its geometry and material and record the number in `floorplan.md`. If the
geometry cannot reach 120 Hz, say so — §4 permits a lower, *measured and stable* mode, and that is
a different requirement on the firmware, not a smaller number in the same one.

- [ ] **Step 3: The reference bottle platform has no tube route**

Not "leave the port unused" — there is no port and no route for one. §4, decision 11: the failure
is made impossible, not discouraged.

- [ ] **Step 4: Bottle-height spacer for the unfitted build**

A solid block of the same stack height as the cell assembly (§3.4). Inlet head is a back-pressure
term in juicer §9's dose calibration, so this is what makes the module fittable later without
recalibrating. Unlike juicer §6.4's dummy block, the claim is a ruler check — Task M16 makes it.

- [ ] **Step 5: Inlet tube service loop**

Specify loop length and the clamp position on the juicer side. §6.3 lists tube tension as the one
systematic the twin cannot cancel, and §13 records that its creep and thermal drift are
unquantified. A specified loop is what makes the unquantified term at least *repeatable*. *(R-M1: in
single mode it is one uncancelled slow term among several, and still the only one with no class
figure.)*

- [ ] **Step 6: Display window with a conductive mesh**

Mesh bonded 360° to the bezel. juicer §7.2 refuses a viewing window on the juicer because it is
*"a permanent hole in the shield"*; this board accepts one and pays for it here.

- [ ] **Step 7: Commit**

```bash
git add chassis/
git commit -m "chassis: carrier plate, reference platform with no tube route, height spacer"
```

---

## Track M4 — firmware

### Task M14: Module firmware **[agent]**

**Files:**
- Create: `firmware/massmod/main.py`, `firmware/massmod/ringdown.py`

**Interfaces:**
- Consumes: `wl_juicer.mass` constants and encodings — mirrored, not imported, since this runs on
  MicroPython. Task M16 asserts the mirror matches.
- Produces: the module's runtime behaviour. No policy lives in `main.py`; see Step 1.

- [ ] **Step 1: DESIGN RULE 1 is a firmware requirement, and it is counterintuitive**

**The MCU never sleeps between samples.** A duty-cycled sample loop modulates supply current at
250 Hz, inside LFP and at the floor of the spike band — juicer §6.2's identified mechanism,
verbatim: *"supply-current modulation is the coupling path."*

Every MCU tutorial optimises the other way. Write the reason in the file header, because the first
person to profile this will try to fix it.

- [ ] **Step 2: DESIGN RULE 2 is also a firmware requirement**

The output must pass ≥ ~1 LSB of NI noise (~15.6 mg) so the downstream quantiser stays dithered
(§6.5). **Do not clean up the output.** Same header, same reason.

*(R-M1: in single mode the cell's own ~12 mg is 0.77 LSB, and by §6.5's amendment that still
dithers. **Do not add noise** to reach 15.6 mg: it would give back most of the single cell's
noise advantage and buy nothing.)*

- [ ] **Step 2a: Read the mode strap at boot, and never infer it** *(added 2026-12-07, ruling R-M1)*

Before anything can go valid, read `MODE_SINGLE_N` and `MODE_TWIN_N` once. Exactly one low selects
the mode. **Neither or both is a fault, and the module never enters valid.** Choose which existing
`FaultCode` and write the reason in the file header; adding a code is a codec change, as in Step 3.
Do not read the strap again until the next boot, so a strap knocked mid-session changes nothing
silently. Write the mode to the forensic log's header and into every fault record, and show it on
the panel (Step 7).

- **Twin mode:** both channels, as the rest of this task describes. A fault on cell R emits
  `CELL_R_FAULT`. A missing cell R is a fault, never a reason to fall back to single mode.
- **Single mode:** channel R is not converted (if the ADC multiplexes, it is never selected), the
  output is W against its tare, and **`CELL_R_FAULT` is never emitted**.
- **Nothing decides the mode from what channel R reads.** A broken cell R must not look like "not
  fitted" (spec §4, decision 15). This is the step a future reader will want to make "smarter";
  write that in the header too.

- [ ] **Step 3: Mirror the codec exactly**

`V_ZERO`, `V_MAX`, `VOLTS_PER_GRAM`, `MIN_VALID_G`, `V_VALID_MIN`, `V_GUARD_LO`, `V_INVALID_MIN`,
`V_FAULT_TOL`, `V_ABSENT_TOL` and every `FaultCode` level come from `wl_juicer/mass.py`. Copy the values; Task M16 asserts the
copy still matches. The two tolerances are on that list because the firmware re-declares them by
hand: a firmware fault window wider than the codec's would put two codes in one decode window,
with nothing on either side noticing.

- **Below `MIN_VALID_G` the firmware emits a fault and never clamps.** Choose which `FaultCode`
  (spec §3.3 leaves it to this task) and write the reason in the file header. A clamp at the
  floor would report a reading that has gone wrong as a valid −2 g. `FaultCode` has no
  dedicated level for this, and adding one is a codec change: `wl_juicer/mass.py`, Task M1's
  two code blocks, and Task M16's battery would all change with it.

- [ ] **Step 4: Automatic tare, and the refill detector that must not over-trigger**

Tare at power-up, and on a detected refill — a large fast **positive** step on W with no
corresponding dose activity. While taring, output `FaultCode.TARING`; on refill, `REFILL_RETARE`,
then re-enter valid at the new zero (§3.3).

A slow mass increase at condensation rate must **not** re-tare — §10's control. A re-tare detector
that fires on anything is a liability.

*(R-M1: in single mode the creep after a refill, 0.22–0.55 g over about 30 min (class), is not
cancelled. Re-enter valid at once, as §3.3 says, and let the plateaus carry the creep (spec §4). You
may hold `REFILL_RETARE` through a fast first part of the creep if bring-up measures one; say so in
the header. The creep reads as negative delivery, so the detector must also not mistake it for
anything. Its sign is the opposite of a refill's, so it cannot re-trigger the refill detector.)*

- [ ] **Step 5: Ring-down identification from the dose impulses**

`ringdown.py` identifies mode frequencies and Q from the ~10,000 impulses a session provides (§4).
If the identified modes shift mid-session, output `FaultCode.MOUNT_SHIFTED`.

The estimator in `wl_juicer/mass_fit.py` is the reference implementation of the plateau-to-plateau
measurement; the firmware's job is the *real-time* path and the validity reporting, not to
reproduce the offline fit.

- [ ] **Step 6: Button held → invalid**

`BTN_DISP_N` asserted outputs `FaultCode.DISPLAY_BUTTON` for as long as it is held and through the
display update that follows. This is what confines §5.5's charge-pump transient to an interval the
record has already declared bad.

- [ ] **Step 7: Every displayed value carries its own age**

Decision 8. The panel renders `W`, `R`, `Δ` and `as of HH:MM:SS`. **A value is never rendered
without a timestamp** — the bistability that makes e-ink right is what makes a stale reading
indistinguishable from a live one.

*(R-M1: that is twin mode, with `TWIN` shown. In single mode the panel renders `W`, `SINGLE` and
`as of HH:MM:SS`, with no `R` and no `Δ`. There is no matched fill to support (spec §7). The mode
is always rendered.)*

On entering a fault, write the fault name and time to the panel as the last act, so a dead module
reports why (§7).

- [ ] **Step 8: Forensic log**

Both bridges, 24-bit, 250 SPS, to flash. ~11 MB/session. *(R-M1: in single mode cell W's bridge
only, about half that. The mode read in Step 2a goes in the log header.)*

- [ ] **Step 9: Commit**

```bash
git add firmware/massmod/
git commit -m "firmware: mass module -- never sleeps, never over-smooths, and says why it died"
```

---

## Track M5 — build and bring-up

### Task M15: Order and assemble **[human]**

- [ ] **Step 1: Order from the locked BOM (Task M10)**
- [ ] **Step 2: Assemble the board, carrier, the bottle on cell W, and the enclosure, with the
      strap on `SINGLE`.** *(R-M1: was "both bottles". `J_CELL_R` stays unpopulated; the
      reference platform stays empty.)*
- [ ] **Step 3: Fit the height spacer to the juicer's bottle position before fitting the module** —
      Task M16's calibration comparison needs the before case to exist.

---

### Task M16: Bring-up and the negative-control battery **[human, procedure written by agent]**

**Files:**
- Create: `hardware/massmod/bringup.md`

This is §10 executed. Every row has a control that fires if the checked property is broken; a check
that cannot fail is the default rather than the exception.

- [ ] **Step 1: Write `bringup.md` as §10's table with actual bench steps**

**§10 has 22 rows; `bringup.md` gets 22 sections**, each naming the instrument, the expected number,
and what failure looks like. Steps 2–7 below are the subset that need a particular order or a
particular care; they do not replace the other rows. They cover ten rows: tube out, worn tube, gain
and polarity, the failure matrix, the strap, the rig noise floor, rules 1 and 2, the spacer and the
bring-back test. A bring-up that runs only Steps 2–7 has skipped twelve, three of which are
twin-mode rows. *(The earlier "thirteen" did not match its own count: Steps 2–6 covered eight of
19 rows, so eleven were skipped.)*

> **Amended 2026-12-07 (ruling R-M1).** Was 19 rows. R-M1 added single-mode gain and polarity, the
> strap, and the bring-back test. The three rows §10 marks **Twin mode** are written out in full and
> marked *not run: single mode*, so the procedure is ready on the day the twin is fitted. A
> single-mode bring-up runs the other nineteen.

- [ ] **Step 2: Run the three checks that justify the whole subsystem first**

Before anything else, in this order:

1. **Pump with the inlet tube out of the bottle.** The witness must report N complete doses while
   the module reads **zero delivered**. If this fails, nothing else matters — it is the exact
   failure juicer §6.1 says the encoder cannot see, and the reason this module exists.
2. **Worn tube, true dose ~30% low.** The module must report 30% low, **not** 50 µL.
3. **Single mode (R-M1): tare with the 500 g traceable mass on W, then lift it.** Delivered must read
   **+500 g** within the gain tolerance — gain and polarity in one test. Negative control: reverse
   W's signal pair with a test lead; lifting the mass must now **fault** below the −2 g floor, never
   read +500 g. *Twin mode:* 500 g on W, then on R; the differential must move the same amount in
   opposite directions, read from the forensic log, because the W leg is below the floor on the
   analog channel.

- [ ] **Step 3: The failure matrix**

Unplug the module; unplug cell W; unplug cell R; kill power mid-session; disconnect the BNC. Each
must occupy its own region in the NI record, and **none may decode as "valid, zero delivered."**

*(R-M1: "unplug cell R" is twin mode. In single mode, run §10's strap row in its place: strap `TWIN`
with no cell R fitted must emit `CELL_R_FAULT` and never go valid; strap `SINGLE` with a cell R
fitted and then unplugged must stay `SINGLE` and emit no `CELL_R_FAULT`; strap neither or both
must fault.)*

Decode with `wl_juicer.mass.decode` — the same function Task M1 tested — so the bench and the
analysis agree by construction.

- [ ] **Step 4: Assert the firmware's mirrored constants still match**

```bash
python3 -c "
import re, wl_juicer.mass as m
src = open('firmware/massmod/main.py').read()
for name in ('V_ZERO','V_MAX','VOLTS_PER_GRAM','MIN_VALID_G','V_VALID_MIN',
             'V_GUARD_LO','V_INVALID_MIN','V_FAULT_TOL','V_ABSENT_TOL'):
    want = getattr(m, name)
    hit = re.search(rf'^{name}\s*=\s*([-0-9.eE]+)\s*(#.*)?$', src, re.M)
    assert hit, f'{name}: firmware does not declare it as a numeric literal'
    got = float(hit.group(1))
    assert abs(got-want) < 1e-9, f'{name}: firmware {got} != codec {want}'
print('firmware mirror matches codec')
"
```

- [ ] **Step 5: The measurement §14 says the juicer cannot have**

Record the rig's noise floor with the module **powered and sampling** versus **off**. juicer §14
records that the equivalent test for the juicer *"requires hardware that does not exist."* This one
does not: switch the module off and the rig is exactly as it was.

Then the two rule-justifying controls, both of which require deliberately wrong builds:

- Flash firmware that **sleeps** between samples; confirm a **250 Hz line appears in the LFP band**.
- Flash firmware with **aggressive output filtering**; confirm **dead bands** appear in recovered mass.

If either control does **not** fire, the corresponding design rule is unproven and §5.4 or §6.5
needs rewriting — not the test relaxing.

- [ ] **Step 6: Bottle-height spacer preserves dose calibration**

Calibrate dose volume with the spacer, fit the module, recalibrate. The two must agree inside dose
CV. Then repeat with a deliberately wrong-height spacer and confirm the calibration **does** shift —
otherwise the check cannot fail.

- [ ] **Step 7: The bring-back test — the twin returns only on bench evidence** *(added 2026-12-07,
      ruling R-M1)*

§10's bring-back row, in single mode. Before running it, re-run spec §6.4's single-cell column at
Task M3's ADC figure. The threshold is 2× its 2 s row: 10.7 mg at the class 12 mg.

1. **Reference point first.** Take a quiet dead-weight run: no pump, a fixed mass on W. Fit it with
   `fit_doses` against dose windows placed every 2.2 s, whose true step is 0. Its per-dose SD must
   sit near the electrical prediction (5.4 mg at the class figure). If it does not, the harness or
   the noise figure is wrong, and nothing after this is meaningful until that is settled.
2. **Plateau drift.** Over a full session, with the tare taken ≥ 30 min after the last fill and the
   room temperature logged, sum the plateau slopes × time. The test fires above **0.5 g at a swing
   of a few °C**.
3. **Per-dose SD** at a 2 s gap on a real dosing run. The test fires above **2× the prediction**.
4. **Negative controls, both required.** Add mass to the W platform at a known slow rate (a syringe
   pump into a dish, ~1 g over the session): drift must fire, and the plateaus must recover the
   injected amount. Clamp a known vibration source to the bench, or use a deliberately soft mount:
   the per-dose SD must exceed the threshold and fire. A bring-back test that never fires on a
   deliberate disturbance is not evidence that the twin is unneeded.
5. **If either fires, the next step is to fit cell R and the second bottle, set the strap to `TWIN`,
   and run the three twin-mode rows.** The twin is not simply declared better. Criterion 3 also
   fires on noise the twin cannot cancel (air currents on one bottle, noise carried by the tube),
   and only the twin rows show whether it cancels. Record the outcome either way.

- [ ] **Step 8: Commit the measured numbers, including the ones that disappoint**

```bash
git add hardware/massmod/bringup.md
git commit -m "bringup: mass module measured, including what the negative controls found"
```

---

### Task M17: Close the loop **[agent]**

- [ ] **Step 1: Replace §13's estimates with measurements, and close the gaps the code found**

§13 lists ten things this design does not know, and R-M1's block adds seven. Every one that Task
M16 measured gets replaced with the measurement, and every one still open stays listed. The largest is **the mechanical noise
floor**, which §6.4 admits sets the real precision while its own table gives only an electrical
floor. Task M16 Step 5 produces that number.

Do not delete entries that are still true. juicer §14 keeps its closed entries struck through with
the task that closed them, and that is the format.

**Then the reconciliation list.** Writing Tasks M1, M2 and M2a found six places where the spec is
underdetermined or overstated and the code had to decide. Each is decided in code today, tested,
and commented at the decision site; none of them is in the spec. Every one goes back into §3.3,
§4 or §6.4 here — or, where the code should change instead, gets a task. They also feed Step 4.

1. **[Resolved by Task M2b.] §3.3 defines nothing in (0.05, 0.1) V.** The table jumps from "0 V, or nothing connected"
   to "+0.1 V, valid, zero delivered", and gives the guard band as −0.5 to 0 V. `decode()` has to
   answer for the band between, and answers `GUARD` — so the guard region's real upper edge is
   `V_ZERO`, not 0 V. That divergence is why `V_GUARD_HI = 0.0` was deleted rather than corrected:
   `decode(0.0)` returns `ABSENT`. Either §3.3's guard row says "−0.5 to +0.1 V" or the encoding
   gains a defined band; it cannot stay silent, because Task M14's firmware mirrors this file.

   *Resolution (Task M2b):* the encoding gained a defined band. (0.05, 0.0804) V is the guard
   band's upper part, and [0.0804, 0.1) V is valid, below zero delivered (item 6). §3.3's table
   says so.

2. **§3.3 defines nothing above +5.0 V.** `decode()` resolves it permissively: anything up to
   `V_MAX + V_OVER_TOL` decodes `VALID` with `grams` clamped to exactly 500.0, so 5.2 V absorbs
   20.408 g — **408 doses of 50 mg** — with no status change. The clamp is now tested at both
   edges, but the margin's width is a decision §3.3 never made. It is also the top of full scale,
   where a real module that has genuinely delivered 500 g sits, so refusing instead of clamping
   is not obviously safer. Decide it in the spec.

5. **§6.4's whole precision table is 7–12× optimistic, and §6.4 now carries the correction
   in place.** The arithmetic omitted the late-half slope's lever arm, which dominates the two
   plateau-mean terms it did count. Measured SD against the shipped estimator at 17 mg
   per-sample: 27.0 mg at 500 ms (vs 2.2), 7.6 mg at 2 s (vs 1.1), 4.9 mg at 5 s (vs 0.70).
   §10's rate-degradation control would otherwise have read a spec error as a hardware fault.
   M17 confirms the amended table against bench data rather than against the derivation.
   *(R-M1: §6.4 now also carries a measured single-cell column at 12 mg: 19.3, 5.4 and 3.5 mg.
   That is the column for the build as made, and the one M17 confirms.)*

3. **§6.4's 50 ms row is not reachable at `fit_doses`'s default.** The table gives 12 samples,
   7.1 mg and 14% of a dose at a 50 ms inter-dose gap and concludes the design *"constrains no
   paradigm"*. `settle_s` defaults to 0.05 s, and at a gap ≤ `settle_s` the post-window has zero
   or negative duration, so the estimator refuses rather than returning 7.1 mg. The 50 ms figure
   is a *gap*, not a settling time — §4 declines to require settling at all — and 0.05 s is 0.17
   ring time constants, so the window would open with the ring at 85% amplitude anyway. The
   default is deliberately not moving: changing it would silently move every past and future
   fit's answer. So §6.4's claim needs the qualification, and §10's *"per-dose precision degrades
   with rate, as predicted"* control must pass `settle_s` explicitly to reach its most
   informative point.

4. **§3.3's refill marker has no reader.** §3.3 drops into the invalid region and re-tares
   *"rather than emit a downward jump that preprocessing must guess at"*, but no task consumed
   that marker until **Task M2a**. `fit_doses` carries a bounded backstop (`retare_sigmas`), and
   a backstop is not an owner. Confirm M2a shipped, and that §3.3 names the reader.

6. **[Resolved by Task M2b.] §3.3 has no value for a valid reading below zero delivered, and §6.5's dither makes one
   about half the time.** §3.3 reserved the negative half because that half "was unreachable by any
   valid measurement" (its words then), but DESIGN RULE 2 requires about 15.6 mg of dither, and a correct
   reading at zero delivered is then negative on about half its samples. `decode()` puts
   (0.05, 0.1) V in `GUARD`, so each of those samples ends a segment. This is not item 1 (what
   the band *means*) but what the band *costs*. It is measured through Task M2a's seam on a
   6-dose, 50 mg, 2 s ITI trace at 15.6 mg per-sample noise, seeds 1-40, **at
   `ring_tau_s=None`** (the end of this item says why), and the firmware has two ways to meet
   it. **(a) Emit no valid sample below zero (clamp at 0 g).** Nothing is dropped and nothing
   is flagged, but the clamp lifts a zero-mean baseline by sigma/sqrt(2*pi) = 6.22 mg at
   15.6 mg, so dose 0 after every tare — session start and every refill — reads about 6.2 mg
   low, about 12% of a 50 mg dose, with `complete=True`. Measured paired (same noise draws,
   clamp on versus unclamped with a 94 mg tare offset), the clamp's own effect on dose 0 is
   −6.01 mg (SE 0.08) over seeds 1-40 and −6.25 mg (SE 0.03) over seeds 41-400. **(b) Tare to
   a small positive offset (headroom above the boundary).** At 94 mg there were 0 guard
   samples in seeds 1-40, and dose 0's mean error was +0.35 mg (SE 0.34) over seeds 41-400,
   against a true 50 mg: unbiased for the doses it keeps. (Single 40-seed absolute dose-0
   errors, −8.18 mg clamped and −2.17 mg at 94 mg, share about 2 mg of seed noise and are not
   either option's bias.) At 47 mg (3 sigma) `complete` held on 40/40 seeds with at most 2
   guard samples. The cost of (b) is that "valid, zero delivered" is no longer exactly
   +0.1 V, so absolute mass carries a constant offset that only the differenced fit cancels.
   With neither, the first dose after a tare is dropped as `GUARD` and reported (dose 0 on
   40/40 seeds and no other dose, with 107 to 147 guard samples per seed) — loud, but lost.
   **Why `ring_tau_s=None`:** the trace's first dose is 1.0 s in, under the 1.5 s floor that
   `ring_tau_s` 0.3 applies, so at tau 0.3 dose 0 is dropped whatever the firmware does — as
   `GUARD` with neither, by the floor under (a) or (b) — and `complete` is False on 40/40 in
   each case. At tau 0.3 this trace cannot tell the options apart. A third option is a codec
   change (read part of the guard band as a small negative valid reading), which touches
   `mass.py` and Task M14's mirror. **The codec choice is Jake's**; M2a states the consequence
   in `mass_session`'s LIMITS and pins the no-clamp behaviour in a test, and decides nothing.

   *Resolution (Task M2b):* Jake chose the codec change, over (a) and (b) and over leaving it as
   guard. `MIN_VALID_G = -2.0` and `V_VALID_MIN = V_ZERO + MIN_VALID_G * VOLTS_PER_GRAM`
   (0.0804 V): [0.0804, 0.1) V decodes `VALID` with negative grams, never clamped, and below
   0.0804 V stays `GUARD`, so the firmware emits a fault there (which one is Task M14's
   choice). On the same trace and seeds 1-40 there are no `GUARD` samples, dose 0 is fitted and
   `complete` holds on 40 of 40; dose 0's mean error is +0.35 mg (SE 0.34) over seeds 41-400.
   Task M14 mirrors `MIN_VALID_G` and `V_VALID_MIN`, and Task M16 Step 4 asserts both.

- [ ] **Step 2: `wl-expcontroller` interface note**

§11.2: delivered volume in the session snapshot now has a *measured* source alongside the dose
count. State it where the pump calibration identity is recorded, per juicer §11.2's existing debt.

- [ ] **Step 3: `wl.yaml`**

§11.3 records what is owed and this is when it comes due:
- `status.next` gains the module, now that it is in the plan.
- `third_party` gains the firmware toolchain selected in Task M3 Step 5, with a `why`.
- **No `requires` edge** — like the BNC control line, this is an electrical contract, not a
  software artifact.

```bash
pip install git+https://github.com/jakewesterberg/wl-manifest.git && wl-check
```

- [ ] **Step 4: Reconcile the spec against what was built**

A plan that silently diverges from its spec is how the documents go stale — juicer Task 17's words.
Anything this plan decided that the spec does not say goes back into the spec.

```bash
git add docs/ wl.yaml
git commit -m "docs: close the mass module loop -- measured numbers, interface note, manifest"
```
