# wl-juicer mass module — design spec

**Written 2026-09-19.** An optional, standalone twin-bottle mass module that measures the
fluid actually leaving the reservoir and reports it live, on one analog channel, into the
rig's existing acquisition path.

It is **not part of wl-juicer's board, enclosure, power or witness path.** Nothing in
`2026-09-12-wl-juicer-design.md` changes because this exists. That separation is the design,
not a convenience — §3.1 gives the reason.

Every claim below about another repository was checked by opening that repository's own files
and reading the passage relied on, per this repo's `CLAUDE.md`. File paths are cited so the
next reader can re-check rather than trust. Nothing here has been fabricated, assembled or
measured — see §13.

Throughout, a bare `§n` refers to a section of **this** document; references to the juicer's
own spec are written `juicer §n`.

---

## 1. What this is, and what it is not

Two identical 1 L bottles on two load cells on one carrier plate. One is the working
reservoir, plumbed to the juicer's inlet. The other is a reference: same bottle, same vent
filter, same fill, same air, **no inlet fitting**. A small battery-powered instrument reads
both, subtracts them, and drives one analog output.

The subtraction is the measurement. Everything that is not *fluid pumped out* — temperature,
creep, evaporation, air buoyancy, bench vibration, excitation drift — acts on both bottles
and cancels.

**What it claims:** *this much mass left the working reservoir, over this interval.*

**What it does not claim:**

- **Not that fluid reached the animal.** It measures upstream of the pump. A disconnected
  line, a leak at the union, or a spout on the floor all read as perfect delivery. The
  ABD05 (juicer §6.2) sits downstream and sees exactly that case. This does not replace it.
- **Not a lick detector.** juicer §6 is unchanged: there is none, and none planned.
- **Not part of the witness.** It cannot gate `ARM`, cannot produce, lengthen or shorten a
  dose pulse, and has no electrical path to anything that can. juicer §4.3's property is
  untouched because this subsystem is not connected to the circuit that holds it.
- **Not required.** The juicer is complete and correct without it (§3.4).

---

## 2. Why it exists — the gap the witness names about itself

juicer §6.1 states the gap in its own words, and this document exists to close it:

> **What this still does not certify, stated rather than left to be discovered.** Not volume.
> The claim is that the rotor turned `N` revolutions; §5.2's geometry is what converts that
> to microlitres, and a collapsed tube or a dry reservoir turns the rotor exactly as well as
> juice does.

Three things follow from measuring the reservoir directly:

**2.1 Calibration stops being a ritual and becomes a measurement.** juicer §9 is already
gravimetric — *"run 100 doses into a tared vessel, weigh, divide"* — and its recalibration
trigger is *"total revolutions since tube change"*, a proxy for tube fatigue. This module is
a scale under the reservoir: it performs juicer §9's measurement continuously, in the
opposite direction, and the drift in µL/dose becomes observable rather than inferred from a
revolution count.

**2.2 The dry-reservoir and collapsed-tube failures become visible.** Mass that does not
leave the bottle was not delivered, whatever the rotor did.

**2.3 Welfare accounting gains a directly measured total.** juicer §3 upgrades
`wl-expcontroller`'s *"commanded total is a lower bound on fluid delivered"* from a bound to
a count of doses. This makes it a mass.

**2.4 And the two subsystems make each other better.** This is not a one-way debt. The
witness line already records every dose edge (juicer §2.2, decision 3), so the offline
problem is not *"find steps of unknown size at unknown times."* It is *"estimate the
amplitude of a staircase whose step times are already known"* — a linear estimate whose
precision goes as `noise/√N` rather than as a detection threshold. That only works because
juicer §2.2 was built the way it was.

---

## 3. Architecture

```
        ┌──────────── one rigid carrier plate ─────────────┐
        │   [working bottle]           [reference bottle]  │
        │    vent filter                vent filter        │
        │    inlet ──┐                  NO inlet fitting   │
        │   ════════ │                 ════════            │
        │   cell W   │                 cell R              │
        └────────────┼─────────────────────────────────────┘
          service    │            │
           loop ─────┘            │  2 × bridge
                 ↓                ↓
          juicer inlet     ┌──────────────┐
                           │  MASS MODULE │  battery, shielded, in booth
                           │  2×24b ADC   │
                           │  MCU + DAC   │  e-ink, momentary
                           │  SPI flash   │
                           └──────┬───────┘
                                  │ one coax, ±5 V
                                  ↓
                    wl-sync breakout, misc analog BNC
                                  ↓
                          NI PXIe-6353 / Intan mux
```

### 3.1 Why standalone, and not a circuit on the juicer board

The obvious arrangement — a small circuit on the juicer that does the comparison and drives
an output — is not available, for a specific and checkable reason.

The destination is a **BNC**. `wl-sync`'s breakout spec records the path exactly
(`docs/superpowers/specs/2026-08-13-syncbox-breakout-pcb-design.md`, §12 item 7, closed):

> Each misc BNC runs one way: clamp → /1÷/2 divider → INA105 `+` input → `A_MISCn`

Whatever drives that connector bonds its 0 V to the breakout's AGND through the coax shield,
at near-zero ohms. juicer §7.2 specifies that the juicer's internal 0 V **floats**, referenced
to chassis only through **1 MΩ ∥ 10 nF** — *"potential defined, no DC loop."* An analog output
referenced to that 0 V, run to a rig BNC, hard-bonds the juicer's floating reference to rig
ground. The scheme does not degrade; it ends.

It cannot be patched by isolating the output either. Every affordable analog isolator is a
switching modulator, which juicer decision 6 forbids outright, and which `wl-sync` decision 3
rejects in almost the same words:

> **Optocouplers** on digital, **not** capacitive/magnetic digital isolators | Digital
> isolators transmit by modulating an RF carrier — a deliberate RF source beside headstages.

A battery-powered standalone module has no such problem: its 0 V has nothing else to loop
with, so bonding it through the coax shield is free.

**There is a second, independent reason.** juicer §4.3 keeps the supervisor's job small so
that "it can only ever subtract" remains reviewable. Hanging a 2-channel, 250 SPS real-time
logging workload on it would mean this feature could never be touched without touching
arming-critical firmware. Separate hardware keeps both arguments intact.

### 3.2 The output channel and where it lands

`wl-sync`'s breakout is the rig's patch panel and says so (§1 of that spec):

> **Scope decision:** the board is the rig's complete patch panel, not only the event-code
> fan-out. Signals that never reach the Pi (**analog sensors bound for the recorders**, the
> stim trigger's ephys copies) still terminate here, because a signal routed outside the box
> is a signal nobody recorded a decision about.

Its §3.2 inventory provides **three misc analog inputs — panel BNC, ÷1/÷2 selectable** —
fanned to the task PC, NI and the Intan mux. The module takes one. **No `wl-sync` change is
required**, and none is requested.

**This is not a new class of device on that board.** Of its sixteen analog sources, five are
battery-powered in-booth instruments: ambient light, joystick ×2, microphone, and an
*"accelerometer motion energy — battery-powered custom device."* The module is the sixth
instance of an existing, accepted pattern.

**Alignment needs no new mechanism.** That spec's §3.2 states *"every device is aligned into
session time by barcode, so a channel recorded on NI is available in Intan's timebase after
preprocessing"*, and `2026-08-16-syncbox-continuous-recording-design.md` §4 is titled *"The
barcode counter is a clock."* Mass arrives in the NI record; the witness edges arrive in
`wl-sync`'s log; both carry the same barcode clock. The dose times and the mass trace meet in
preprocessing.

Electrical envelope, from that spec's §7: **±5 V board-wide** (inside NI's ±10 V and Intan's
±10.24 V), with the misc inputs carrying switchable ÷1/÷2 so they accept ±10 V. The module
outputs ±5 V and the divider is set to ÷1.

Sampling, from its §9.3: the recording card is a **PXIe-6353** and **every channel is scanned
at 40 kHz** — one multiplexed ADC, one timing engine, the microphone setting the rate. The
module's content is below ~100 Hz, so there is no aliasing concern and enormous oversampling
headroom. That spec's §6.4 notes NI X-series has **no anti-alias filter** and that *"the
sensors, joystick and misc inputs are all slow"* — an expectation this module honours by
band-limiting its own output.

### 3.3 One wire carries the measurement and its validity

The delivered *quantity* is **monotonic** — fluid only ever leaves. A *measurement* of it at
zero is not: the dither §6.5 requires puts about half a zero baseline's samples below zero, and
the terms §6.3 lists as accumulating (creep divergence ~400 mg, cell nonlinearity ~100–200 mg)
and §10's condensation-rate test have no sign guaranteed. So the valid band reaches **2 g below
zero**, which costs no resolution because it uses band this table used to leave undefined, and
the rest of the negative half is available for status, in the same way juicer §2.2 puts three
states on one witness line:

| Output | Meaning |
|---|---|
| **0 V, or nothing connected** (\|v\| ≤ 0.05 V) | module dead, unpowered, or never fitted |
| **−5.0 to −0.5 V** | alive but **not valid** — warming up, taring, cell fault, reference fault, mid-refill, display button held |
| **−0.5 to +0.0804 V**, outside the ±0.05 V row above | guard band |
| **+0.0804 to +0.1 V** | valid, **below zero delivered**: −2 g to 0 g, returned as a negative reading and never clamped |
| **+0.1 V** | valid, exactly zero delivered |
| **+0.1 to +5.0 V** | valid, 0 → 500 g delivered |

The floor is 2 g, not 1 g: the quantified sub-zero terms come to about 0.7 g (creep divergence
~0.4 g, nonlinearity ~0.2 g, 5 σ of 15.6 mg dither ~0.08 g), and the margin over that is for
what nothing here quantifies — inlet-tube creep and thermal tension drift (§13), and §10's
condensation rate. **Below the floor the module emits a fault, never a clamp.** A clamp at zero
is silent and lifts a zero-mean baseline by σ/√(2π); a clamp at the floor is silent for a
different reason, since it reports a reading that has gone wrong as a valid −2 g that the record
cannot tell from a real one. Which fault is Task M14's choice. 30.4 mV
of guard separates the floor from the "nothing connected" row.

**Every failure — including "never fitted" — lands somewhere a decoder can name, and none of
them reads as "valid, zero delivered."** That is juicer §6.2's property, in analog, and it is
the reason the encoding exists rather than simply scaling 0–500 g across the full range.

Full scale is set by juicer §7.4's worst case: 5000 rewards × 2 doses × 50 µL = **500 g**.
Scale is therefore ~9.8 mV/g and one dose is ~0.49 mV.

**The cost, stated:** reserving the negative half halves amplitude resolution, so a dose is
~3 LSB on NI rather than ~6.5. §6 shows why that is not the binding limit.

**Refills use the same mechanism.** A refill is a legitimate large negative step in delivered
mass. Rather than emit a downward jump that preprocessing must guess at, the module drops to
the invalid region, re-tares, and re-enters at the new zero — an unambiguous marker in the
record.

### 3.4 Why "works entirely without it" costs nothing here

juicer decision 14 had to build real apparatus to make the ABD05 a drop-in: a dummy block, a
bypass link, a capability flag, a connector and an LDO on the board. It needed all of that
because the sensor sits **in the fluid path**, and juicer §14 still records the resulting
equivalence claim as *"asserted, not measured."*

This module is not in the fluid path and not connected to the juicer at all. The only
equivalence to preserve is **bottle height**, because inlet head is a back-pressure term in
juicer §9's dose calibration. Unfitted, a solid spacer of the same stack height carries the
bottle. That claim is checkable with a ruler.

No bypass link, no capability flag, no board slot, no `wl.yaml` `requires` edge. The juicer
does not know this exists.

---

## 4. Mechanical

**Both bottles on one carrier plate.** This is what makes structural vibration common-mode.
On separate brackets the two cells see different motion and the subtraction stops cancelling
it, which would quietly remove the main reason for the twin.

**The reference bottle has no inlet fitting.** Not "do not plumb it" — no port to plumb.
Same bottle, same 0.2 µm hydrophobic vent filter (juicer §8 requires the reservoir be
vented), same fill, same height, same airflow, so evaporation, temperature and buoyancy stay
matched, while connecting it to the pump is physically impossible. This is juicer decision
11's and §7.3's idiom: make the failure impossible rather than discouraged.

**Mounting stiffness is a requirement the instrument verifies.** The bottle carrier's
mounting is rig-dependent and is not fixed by this spec. What the ring-down removal needs is
not that the structure *settle* — superposed ring-downs are linear and separable — but that
its impulse response be **identifiable and stationary**:

- **The cell assembly's own mode is ~42 Hz.** A 2 kg single-point cell (the capacity §6.4
  requires, since gross load is ~1.1 kg) deflecting ~0.25 mm at rated load gives
  `k = 19.6 N / 0.25 mm = 78.5 kN/m`, and with 1.1 kg on it
  `f = (1/2π)·√(78500/1.1) = 42 Hz`.
- The carrier's first mode should therefore sit **above ~120 Hz** — roughly 3× the cell mode,
  so the two are unambiguous in the fit rather than merely distinct.
- Where it cannot (a wall bracket in juicer §7.4's case B), the mode must instead be measured
  and stable within a session.
- **The module measures this itself**, continuously, from the dose impulses: the pump is a
  shaker that fires ~10,000 times a session. If the identified modes shift mid-session — a
  bolt loosens, someone re-clamps a bracket — it enters the invalid region and says so.

**Inlet tube service loop.** The one force path between the working bottle and the juicer
chassis, and the one systematic the twin cannot cancel (§6). Loop length and clamp position
are specified rather than left to whoever routes the tube. Re-seating the tube is a re-tare
event.

**Bottle-height spacer** for the unfitted build, per §3.4.

---

## 5. EMC

The module is a clocked instrument in the booth, ~1.5 m from an animal, near headstages, in a
design whose decision 6 forbids switching regulators *"anywhere."* This section is the price
of that, and §13 records what it does not know.

### 5.1 Radiated: not the mechanism

Apply juicer §7.1's own method. It puts the **stepper** — amps through motor windings at
1.5 m — at **~6 nV** into a 100 cm² cable loop and calls that *"orders of magnitude under any
relevant noise floor."* The module's in-band currents are tens of milliamps through square
centimetres of PCB; scaling that arithmetic puts it sub-nanovolt. Its MHz content is outside
any recording band and attenuated by the enclosure.

juicer §7.1's conclusion transfers intact: *"The real coupling paths are conducted and
capacitive, via the two things that leave the box: the cables and the fluid."*

### 5.2 The fluid path: already defended by structure that exists

The working bottle is tied to the juicer by the inlet tube, so the fluid column is a shared
conductor. By juicer §8.1's method (1.7 MΩ/m at 1.6 mm ID, 6.6 MΩ/m at 0.8 mm ID; the inlet
is 1.0 mm ID Pharmed BPT), a 30 cm service loop is **~1.3 MΩ**.

The resistance is not the decisive part. juicer §7.2's outlet union is:

> **Stainless barb union on the outlet, inside the box, bonded to the enclosure.** This is
> the triboelectric defence. [...] Draining the fluid column at the box boundary does.

Anything the module injects upstream is drained to the juicer's enclosure **before** the
delivery line, for the same reason that union defeats roller triboelectric charge. juicer
§8.1's own worked example — 100 mV of common mode injecting ~20 nA, ~1 µV across a 50 kΩ
electrode — bounds it, with the module's common mode far below 100 mV.

### 5.3 The cable out

One coax, treated as juicer §7.2 treats any conductor penetrating a shield: shield bonded at
the booth wall, CM choke per juicer decision 16. This is the same treatment the five existing
battery-powered in-booth analog sensors already receive (§3.2).

### 5.4 The one genuinely in-band mechanism, and it is firmware

juicer §6.2 identifies the mechanism precisely, for the ABD05:

> **The 5 kHz repetition rate is in the spike band**, and supply-current modulation is the
> coupling path.

A sampling loop that **sleeps between samples** creates a 250 Hz supply-current envelope.
250 Hz sits in LFP and at the floor of the spike band. Therefore:

> **DESIGN RULE 1 — the low-power firmware architecture is the EMI-bad one.** The MCU runs at
> constant activity, busy rather than duty-cycled, so its current draw is flat. Battery life
> is irrelevant (§12 sizes days of runtime); spectral flatness is not. This is the opposite
> of what an MCU firmware default does, and §10 measures it rather than trusting it.

Three further mitigations, all cheap:

1. **DAC updated well above the recording band** — interpolate 250 SPS measurements up to
   tens of kHz. Moves the update line out of band *and* shrinks per-update step amplitude.
2. **Reconstruction low-pass after the DAC**, for signal-path step artifacts. Note this does
   *not* address the supply-current line; (1) is what does.
3. **Constant-current DAC topology as a selection criterion**, so update rate does not
   modulate supply current at all.

### 5.5 The one switching exception, bounded and self-announcing

The e-ink panel's driver generates ~±15 V rails to flip pigment, which means a charge pump —
switching, which juicer decision 6 forbids. It is bounded to display updates, which occur on
a momentary button press between sessions, never autonomously.

It cannot be eliminated, so it is made **self-announcing**: §7 marks the module's output
invalid while the button is held, so the design's only switching event lands inside an
interval the data stream has already declared bad, at a time the record names. A transient
you can point to is recoverable; an anonymous one is not. That is juicer §2.2.1's principle
applied to a button.

The specific topology and switching frequency must be read from the selected panel's driver
datasheet at BOM lock, not assumed.

---

## 6. Error budget

### 6.1 The structural property

Delivered mass is monotonic, so **between doses the true signal is exactly flat.** Any plateau
slope is the sum of every uncancelled drift term — tube creep, thermal mismatch, evaporation
residual, cell creep divergence — and there are ~10,000 plateaus per session.

The budget's job is therefore not to *predict* drift. It is to establish what the plateaus
**cannot** see, and show those terms are small.

### 6.2 The measurement is defined plateau-to-plateau

Not "integrate during the dose." That choice dissolves every transient that returns to
baseline:

- **Momentum of exiting fluid.** ṁ = 50 mg / 200 ms = 0.25 g/s; in 1.0 mm ID bore
  (A = 0.785 mm²) that is v = 0.32 m/s, so `ṁv = 2.5e-4 × 0.318 = 80 µN` ≈ **8 mg-force** —
  16% of a dose — present only during the dose.
- **Inlet tube tension under pump suction.** Magnitude unknown; returns to atmospheric
  between doses.

Both distort the *shape* of a step. Neither changes the difference between the settled levels
either side of it.

### 6.3 What accumulates and does not cancel

| Term | Worst-case session | As doses |
|---|---|---|
| **Differential gain error, 1%** | **5 g** | **100** |
| Cell nonlinearity as W and R diverge (0.02% FS class) | ~100–200 mg | 2–4 |
| Creep divergence (W unloads, R does not) | ~400 mg | ~8 |
| Buoyancy (1 L displaces ~1.2 g of air; ~36 mg per 30 hPa) | cancels — identical external volume | 0 |
| Excitation drift | cancels — ratiometric | 0 |
| Evaporation | cancels to fill mismatch (§7) | — |

**Gain calibration dominates by an order of magnitude**, and it is a procedure rather than a
noise problem: the module is a scale, so it calibrates against a traceable mass (§8).

Cell figures are class estimates in juicer §13's sense — *"estimated by class, not quoted"* —
and a selected part's datasheet replaces them.

### 6.4 Per-dose precision: the electrical floor

Cell 2 kg, 2 mV/V at 5 V excitation (10 mV FS). Taking a representative 24-bit bridge ADC's
quoted low-rate noise and scaling by √BW to 250 SPS gives **~12 mg RMS per sample per cell**;
the differential is ×√2. *(Class figure. The selected part's own noise table must be read at
BOM lock.)*

| Inter-dose gap | Samples/plateau | Step precision | % of a 50 mg dose |
|---|---|---|---|
| 50 ms (juicer §3.1 sustained max) | 12 | 7.1 mg | **14%** |
| 500 ms | 125 | 2.2 mg | 4.4% |
| 2 s (typical ITI) | 500 | 1.1 mg | **2.2%** |
| 5 s | 1250 | 0.70 mg | 1.4% |

**Electrically, individual doses are resolved across the whole rate range**, including juicer
§3.1's sustained maximum — and the design therefore constrains no paradigm. Precision
degrades gracefully with cadence rather than failing at a threshold.

> **Amended 2026-09-19, and the table above is optimistic by 7–12×.** The arithmetic that
> produced it counted only the two plateau-mean terms and **omitted the late-half slope's
> lever arm entirely** — `(c_b − c_a)² · sd² / sxx_l`, which dominates the plateau means by
> more than an order of magnitude, because the drift slope is fitted on half a plateau and
> then extrapolated across the gap between two plateau centroids. Measured against the
> shipped estimator at 17 mg per-sample differential noise, 40 seeds:
>
> | Inter-dose gap | this table says | measured SD | ratio |
> |---|---|---|---|
> | 50 ms | 7.1 mg | *refused* — see reconciliation item 3 | — |
> | 500 ms | 2.2 mg | **27.0 mg** | 12.3× |
> | 2 s | 1.1 mg | **7.6 mg** | 6.9× |
> | 5 s | 0.70 mg | **4.9 mg** | 7.0× |
>
> So **§10's control "per-dose precision degrades with rate, as predicted" will find precision
> 7–12× worse than predicted at every cadence**, and would have been read as a hardware fault
> rather than a spec error. The *shape* of the claim survives — precision still degrades
> gracefully with cadence, and a 2 s ITI still resolves a 50 mg dose at ~15% — but "resolved
> across the whole rate range" now rests on the 50 ms row, which the estimator refuses. The
> numbers above are replaced by the measured column; the derivation in §6.5 that called
> quantisation "not the binding limit" is unaffected, since 7.6 mg still exceeds both
> quantisers. **This was found by executing the estimator, not by re-reading the arithmetic.**

**This table is electrical noise only.** Residual ring-down, building vibration, HVAC air
currents on a 1 L bottle and anything touching the bench are unquantified and will dominate
in practice. It is a floor, not a prediction. §13 records this as the design's largest
unknown.

### 6.5 The output chain contributes nothing — and the second design rule

At the DAC the signal is **volts**. A long booth cable carrying volts is immune to the thermal
EMFs, leakage and pickup that would destroy a bridge-level signal on the same run. That — as
much as §3.1's ground-loop argument — is why digitisation happens at the bottles.

After averaging, both quantisers vanish: even a 16-bit DAC over 500 g is 7.6 mg/LSB (§12
specifies 18-bit) and NI's is 15.6 mg/LSB, both under ~17 mg of module noise, averaging to
well below 0.2 mg. But that depends on the noise being there:

> **DESIGN RULE 2 — the module must not over-smooth its output.** Filter the analog channel
> below ~1 LSB of downstream noise and the quantisers stop being dithered: dead bands appear
> and quantisation becomes a **bias** rather than noise that averages away. The module
> deliberately passes enough noise to dither NI's ADC. Like rule 1, this is the opposite of
> the default, and §10 measures it.

---

## 7. The display

Matched fill levels are what make the twin's evaporation and thermal cancellation work
(§6.3), so filling must be a measurement rather than an eyeball estimate.

This collides with juicer §7.2:

> **No continuously-lit panel indicator.** `wl-shook`'s design spec (decision 11) forbids any
> panel light source in front of an animal performing visual psychophysics; indicators here
> are momentary-check only.

**E-ink, on that rule's own terms.** Non-emissive, and bistable — it holds its image with no
drive at all, so idle activity is physically zero rather than switched off by firmware.

Three consequences follow, and the third is a hazard:

1. **Reading costs nothing.** A press puts force into the structure the cells are measuring,
   so §4's rule is *button held → invalid*. With a bistable display that applies only while
   *filling*; a routine glance perturbs nothing.
2. **It can report its own cause of death.** A faulting module writes `CELL R FAULT — 08:14`
   as its last act and the message survives loss of power indefinitely. Same instinct as
   juicer §2.2's fault state and §6.2.1's power-up-in-FAULT.
3. **A persistent value is a stale value.** A blank screen says "off." An e-ink panel reading
   `1043 g` says so forever, including hours after the module died — a plausible-looking
   number that is simply false, which is the failure class juicer §6.1 spent five fix rounds
   on.

**Therefore a value never appears without its own age:**

```
   W 1043 g    R 1038 g
   Δ  +5 g
   as of 08:14:02
```

Δ is the actionable number: matching fills is a zeroing task, and asking an operator to
subtract two four-digit figures at 8 a.m. is how mismatches happen.

**Mechanics.** Momentary, spring-return, and the button powers the display *module*, not only
its backlight, so the driver's oscillator is electrically absent during a session. Partial
refresh at ~1 Hz while held is ample for pouring. The window is an aperture in the module's
shield and carries a conductive mesh bonded 360° to its bezel — juicer §7.2 refuses a viewing
window on the juicer precisely because it is *"a permanent hole in the shield"*, and §13
records that no analyzer checks this.

---

## 8. Calibration and maintenance

- **Module gain:** a 500 g class-M1 traceable mass on W, then on R. §10 makes this one test
  of gain *and* polarity.
- **Dose volume:** this module performs juicer §9's gravimetric procedure automatically and
  continuously. juicer §9's recalibration trigger — revolutions since tube change — becomes a
  cross-check on a measured quantity rather than the primary signal.
- **Matched fill is an operational obligation**, not a nicety. §6.3's evaporation cancellation
  degrades with fill mismatch, and §7 exists to make the obligation easy. Both bottles are
  topped together.
- **The reference bottle is a consumable too.** Same fluid, same cleaning schedule. A
  reference bottle growing biofilm is a reference bottle changing mass for its own reasons.

---

## 9. Decisions register

| # | Decision | Rationale |
|---|---|---|
| 1 | Twin bottle, differential, not a single cell | Thermal drift, creep, evaporation, buoyancy and bench vibration are all slow or common-mode and all cancel. The alternative leaves them uncancelled and mostly unmeasured for ~€15 saved (§6.3) |
| 2 | Standalone module, not a circuit on the juicer | A rig BNC bonds its source's 0 V to AGND through the shield, which would end juicer §7.2's 1 MΩ float; and isolating an analog output requires the switching modulator juicer decision 6 and `wl-sync` decision 3 both reject (§3.1) |
| 3 | Live analog out to a `wl-sync` misc BNC, not an in-box log | Places the measurement in the neural record's own timebase with no post-hoc fiducial step, using three inputs that already exist and are already fanned to NI and Intan (§3.2) |
| 4 | Digital module (ADC + MCU + DAC), not a passive instrumentation-amp subtraction | The passive path has no clock at all — genuinely attractive here — but is limited by amplifier offset drift (~1–4 doses/°C) and needs a session-start tare control, which is the checklist line juicer decision 11 and §7.3 both refused elsewhere. Chosen for automatic tare, validity codes and forensic logging, at the cost of §5's whole argument |
| 5 | One output channel, not two | The monotonic staircase makes residual drift observable in its own plateaus (§6.1), which was the second channel's entire purpose. The freed range carries validity codes instead (§3.3) |
| 6 | Validity encoded in the negative half, beyond a 2 g valid floor | The delivered quantity cannot be negative, but a measurement of it at zero can be (dither, creep, condensation: §3.3), so the valid band keeps 2 g below zero and status takes the rest of the negative half. That costs no valid signal range — only amplitude resolution, which §6.5 shows is not binding. Gives juicer §6.2's "every failure lands somewhere nameable" property on one wire. Amended by Task M2b; the original rationale, that no valid measurement reaches below zero, did not survive DESIGN RULE 2's dither |
| 7 | E-ink, not reflective LCD | Bistable, so reading applies no force to the cells and a dead module still reports why. Costs one bounded switching exception (§5.5) and requires the timestamp guard (§7) |
| 8 | Every displayed value carries its own age | The bistability that makes decision 7 good also makes a stale reading indistinguishable from a live one — the exact failure class juicer §6.1 was rewritten five times over |
| 9 | MCU runs busy, never sleeps between samples | A duty-cycled sample loop modulates supply current at 250 Hz, inside LFP and at the floor of the spike band — juicer §6.2's identified mechanism. Battery life is irrelevant at this size (§12) |
| 10 | Output is deliberately under-filtered | Downstream quantisers must stay dithered or quantisation becomes a bias rather than averaging noise (§6.5) |
| 11 | Reference bottle has no inlet fitting | juicer decision 11's idiom: make the failure impossible rather than discouraged |
| 12 | Both bottles on one carrier | Common-mode rejection of structural vibration requires it; separate brackets silently remove it |
| 13 | Measurement defined plateau-to-plateau | Dissolves every transient that returns to baseline — fluid momentum, dose-synchronous tube tension — without needing to quantify either (§6.2) |
| 14 | Mounting stiffness stated as a requirement the instrument verifies | The mounting is rig-dependent and will not be fixed by this spec; the pump provides ~10,000 free impulse-response measurements a session (§4) |

---

## 10. Test plan, with negative controls

Same discipline as juicer §12: *"a check which cannot fail is the default rather than the
exception."* Every row has a control that would fail if the checked property were broken.

| Check | Negative control |
|---|---|
| **Delivered mass agrees with gravimetric truth** — 100 doses, module differential vs. tared vessel | **Pump with the inlet tube out of the bottle.** The witness must report N complete doses while the module reads **zero delivered**. This is the exact failure juicer §6.1 says the encoder cannot see, and the single test that justifies the subsystem |
| **The fit does not hallucinate the expected dose** | Run a deliberately worn/loose tube whose true dose is ~30% low. The module must report 30% low, **not** 50 µL. A model-based fit that knows the nominal dose can reproduce it from noise — juicer §6.1's failure class, a mechanism certifying what it expected |
| **Plateau slope observes residual drift** | Inject a known slow drift (warm one cell a few °C, shield the other). It must **appear** in the plateaus. A fit that detrends plateaus by construction absorbs the drift and the diagnostic is worthless |
| **The twin actually cancels** | Change room temperature several °C: differential flat, both absolutes moving together. Then **disable cell R and repeat** — the differential must now drift. A cancellation that cannot be broken has not been demonstrated |
| **Evaporation cancellation depends on matched fills** | Mismatch the bottles by ~300 mL; plateau slope must **increase**. If it does not, the term is not being observed and §7's display is decorative |
| **Mounting resonance is tracked, not assumed** | Loosen a carrier bolt mid-run: the identified mode must shift and the module must flag it. A tracker that never reports a change is not tracking |
| **Every failure is nameable, and none reads as "valid, zero delivered"** | Matrix: unplug the module; unplug cell W; unplug cell R; kill power mid-session; disconnect the BNC. Each must occupy its own region in the NI record |
| **Gain and polarity are right** | 500 g traceable mass on W, then on R: the differential must move the same amount in **opposite** directions. One test, both properties |
| **Re-tare fires on refills and nothing else** | Refill mid-run → invalid, re-tare, re-enter at zero. Then add mass at condensation rate and confirm it does **not** re-tare but **does** appear as plateau drift |
| **A display press reaches the recording** | Press mid-run; confirm the invalid transition appears in the **NI record**, not only in the module. A marker that does not arrive is not a marker |
| **The stale-value guard works** | Pull the battery uncleanly. The last value must persist **with its timestamp**, visibly old an hour later |
| **The inlet service loop spec does something** | Re-route within spec: shift inside budget. Route taut, outside spec: a **large** shift must appear |
| **Bottle-height spacer preserves dose calibration** | Calibrate with the spacer, fit the module, recalibrate — agree inside dose CV. Repeat with a deliberately wrong-height spacer and confirm the calibration **does** shift |
| **The module cannot affect the juicer** | With it fitted and running, confirm dose volume, witness behaviour and arming unchanged. Not vacuous — the two are coupled by the inlet fluid column and by bottle height |
| **Per-dose precision degrades with rate, as predicted** | Measure at 5 s, 2 s, 500 ms and 50 ms ITI against §6.4. Precision that does **not** degrade means the estimator is regularising toward an assumption |
| **Rig noise floor, module running vs. off** | The direct measurement — and unlike juicer §14's equivalent, it needs no hardware that does not yet exist |
| **Design rule 1 was necessary, not superstition** | Build firmware that sleeps between samples; confirm a **250 Hz line appears in the LFP band**. juicer §12's own standard for a gated clock: measured rather than trusted |
| **Design rule 2 likewise** | Build with aggressive output filtering; confirm **dead bands** appear in recovered mass |
| **The charge-pump transient is confined to marked-invalid intervals** | Press the display button during recording. Confirm the transient is present in the neural data **and** that the module's output was already invalid across it |

**Order of operations** follows `wl-shook/docs/lessons-for-future-projects.md` §11, as juicer
§12 does.

**One inherited trap, and this board can pay for it twice.** juicer §12 records that
`Connector_Coaxial:BNC_PanelMountable_Vertical` has a 15.24 mm annular pad on a 9.65 mm drill
sitting 12.7 mm off-centre, **outside its own courtyard**, and that on `wl-shook` it put a
hole through two op-amps with no courtyard check catching it. This module has a panel BNC.
Use the PCB-mount part: `Connector_Coaxial:BNC_TEConnectivity_1478204_Vertical`, orderable as
**Amphenol RF 112404**.

---

## 11. What this owes other repositories

**11.1 `wl-sync` — nothing, and that is the finding.** Three misc analog inputs exist, are
÷1/÷2 selectable, and are already fanned to the task PC, NI and the Intan mux. One is
consumed; no board change, no firmware change, no new port. This is worth stating explicitly
because juicer §2.3 *does* ask `wl-sync` for a board change (a bias pull-up on `J5B`) and
records its channel availability as unconfirmed — that concerns the **digital** witness port
and does not generalise to the analog side.

One detail to confirm at build rather than assume: that breakout's §6.5 notes the quad
comparator's *"fourth is brought out to a misc input, unpopulated."* Which misc input carries
it does not affect this design, but the module should not be plugged into it if a comparator
is ever populated there.

**11.2 `wl-expcontroller` — an interface note, when this is built.** juicer §11.2 already
owes it one. If mass is recorded, delivered volume in the session snapshot has a *measured*
source alongside the dose count, and that should be stated where the pump calibration
identity is recorded rather than discovered later.

**11.3 This repo's `wl.yaml` — not yet.** Nothing is built and the plan has not changed, so
`status` still correctly describes the witness fix loop. When this enters the plan, `status.next`
gains a line. Firmware will add a toolchain to `third_party` at that point; none exists today.
No `requires` edge: like the BNC control line in juicer's own manifest comment, this is an
electrical contract, not a software artifact.

---

## 12. Cost

Estimated by class, not quoted, in juicer §13's sense.

| | € |
|---|---|
| 2 × 2 kg single-point load cell | 20–30 |
| 24-bit bridge ADC (2 channels) | 8–15 |
| MCU | 2–4 |
| 18-bit DAC + output buffer | 8–12 |
| SPI flash (forensic log) | ~2 |
| E-ink panel + driver | 15–25 |
| LDOs, references, passives | ~15 |
| Battery, BMS, charger | 20–30 |
| Die-cast enclosure, mesh window, bezel | 25–40 |
| Panel BNC (Amphenol RF 112404), CM choke | ~12 |
| Carrier plate, bottle platforms, height spacer | 20–30 |
| Second bottle + vent filter | 8–12 |
| PCB, 5 off | ~25 |
| 500 g class-M1 calibration mass | ~20 |
| **Total** | **~200–270** |

> **This is higher than the ~€120–160 quoted while the design was being talked through, and
> it is recorded rather than quietly adjusted.** That figure counted the sensing chain and
> omitted the enclosure, battery, panel BNC, carrier plate, second bottle and calibration
> mass — i.e. everything that makes it a standalone instrument rather than a daughterboard.
> The architecture that removed every cost from the juicer's own build moved those costs
> here; it did not delete them.

Entirely separable from the juicer's ~€320–420 base build, and it adds **€0** to it.

---

## 13. What this design does not know

Included because a spec that lists only its strengths is itself a check that cannot fail.

- **Nothing has been fabricated, assembled or measured.** Every figure here is derived or from
  a datasheet class estimate. Not one is a measurement.
- **The mechanical noise floor is completely unknown, and it — not the electronics — sets the
  achievable precision.** §6.4's table is an electrical floor. Residual ring-down, building
  vibration, HVAC air currents on a 1 L bottle and anyone touching the bench are unquantified.
  This is the largest unknown in the document and the one most likely to change conclusions.
- **Inlet tube creep and thermal tension drift on the working bottle are unquantified**, and
  they are the one systematic the twin cannot cancel. Visible in the plateaus, so bounded by
  data rather than prediction — but no number exists.
- **Evaporation is never quantified anywhere here.** It is *cancelled*, conditional on §7's
  display being used as intended. If fills are habitually mismatched, the term reappears
  unbounded and nothing in the design detects that except §10's deliberate-mismatch test.
- **The EMC argument is arithmetic, not measurement** — the same caveat juicer §14 places on
  its own EMI claim. `kicad-happy:emc` will cover the module's board and, in its own words,
  *"cannot account for enclosure effects (shielding, apertures, seams)"* — which now includes
  the display aperture. No analyzer checks that.
- **The e-ink driver's switching topology and frequency are assumed, not read.** §5.5's claim
  that the exception is bounded rests on it being update-triggered only; that must be
  confirmed from the selected panel's driver datasheet at BOM lock.
- **The ADC noise figure is scaled from a representative part, not the selected one.** §6.4's
  ~12 mg/sample is a class estimate and propagates into every precision number in this spec.
- **No load cell, ADC, DAC, MCU or panel has been selected**, so §12 is priced by class and
  every part-dependent figure above is provisional.
- **The mounting is undecided by design (§4), so the carrier's resonance is unknown.** The
  instrument is built to measure it; that it *can* is itself untested.
- **Nothing here has been checked against a real primate session.** The claim that per-dose
  precision is adequate at real inter-trial intervals rests on §6.4's arithmetic and on a
  stated cadence, not on a recorded session.
