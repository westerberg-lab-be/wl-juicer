# Welfare review: the juicer's links move to fiber (Step 9o)

> **Signed by the PI on 2026-12-19 (the signature block at the end), on the text at `9e935a2`. Step 9p's
> changes since then are marked in place and listed under the signature, and the PI re-confirmed them
> the same day ("Confirm").** Two sentences recorded after that re-confirmation, both his own answers,
> are marked *[recorded after re-confirmation]*.
> *(Until signing: "For the owner to read and sign. It is not signed.")* Written 2026-12-14, after the owner's
> decisions of the same day. The technical contract is `docs/fiber-interface-draft.md`, and the
> arithmetic is `hardware/gen/fiber_links.py`. Revised the same day after review 1 (fix round 1):
> the receiver's light threshold, a filter on the reward input, the metal cap, the power-up figures,
> the earth check and the battery figure. Revised again in fix round 2 (re-review 1): the "ready"
> rule, and the controller's rulings on the technical questions. Revised in fix round 4 (the peers'
> reviews): a stuck witness light now stops the kiosk, and who paces the rewards on the chair rig.
> Revised in fix round 5: **a jammed pump does not hold back the waiting rewards**, as the earlier
> text said; the table, the chair rig and a new decision (a proposed stall hold) are corrected.
> *[changed after signing, Step 9p]* Revised in Step 9p (2026-12-19), after the owner's decisions of that day: **the stall hold is
> built**, so a jammed pump now does hold back the waiting rewards; the table and the hold's section
> state what the design does, as analysed and tested, not what it was meant to do; the two layers
> on the chair rig and the rule for uncertain rewards are the owner's decisions.

## What changed, in plain words

The juicer used to talk to the rest of the rig over three cables: two coax cables (one for "give a
reward", one for "a reward was given") and one small status cable. Each is now a glass fiber
carrying light, and the cables, their connectors and the isolator behind the status cable are gone.
The box also sits outside the booth on an insulated mount.

Glass carries no electricity. Every ground-loop problem the old cables could cause is gone, along
with the forged reward that Step 9f found and fixed. That was a reward the animal never earned,
caused by current finding a path through a cable.

What the animal can get, and when, is decided by the same hardware as before. That covers the dose
size, the 300 ms dose, the queue of up to 15 rewards, the arming rules, and the encoder that proves
each dose. Only the wire between the boxes changed.

## What the animal experiences in each failure

| What happens | What the animal experiences | Why |
|---|---|---|
| The reward fiber is pulled, cut, or the far end is off | No rewards until it is fixed | No light means no command |
| The juicer is switched off or its battery dies | No rewards. The recording shows a fault | No light on the witness reads as a fault |
| The witness fiber is pulled or cut | Rewards continue as commanded. The recording shows a fault, and the kiosk stops sending after 15 unconfirmed rewards | The kiosk paces on the witness |
| *[added after signing, Step 9p]* **The witness fiber is unplugged at the kiosk or sync box, and its receiver there is left uncapped** | **No rewards for up to 15 requests:** room light into the open receiver can read as "ready", so the kiosk or sync box sends requests that never reach the juicer, then stops (rule 4) | Added in Step 9p. The receiver reads "no light" for certain only below a tenth of a microwatt. The defence: an opaque cap (metal or black, never clear) on that receiver whenever its fiber is out. The draft asks both teams for it (§2.2, §12) |
| The status fiber is pulled | Nothing changes for the animal. The computer reports the box as silent after 2.5 s | The status line only reports |
| The sending side's light gets stuck on | **One** extra reward, then nothing more from that line | The juicer counts the start of a command, not how long it lasts |
| The sending box (sync box or kiosk) flickers its light while it powers up or down | A flicker shorter than about 55 µs: **nothing**, because a filter on the juicer's input ignores it. A flash lasting longer: **up to one reward per flash, delivered later.** If the juicer is not armed, they wait and are given when it arms | The juicer holds requests it receives while not armed. The far ends must keep their light off while powering. **This is asked of them, not yet shown** |
| **Room light or sunlight shines into an empty reward port, or into the loose end of a reward fiber still plugged into the juicer** | **Possibly unearned rewards, up to 15 at a time, given when the box arms** | The receiver is only guaranteed to read "no command" below a tenth of a microwatt of light, a level a torch or a bright lamp in view can pass. Between that and its guaranteed "command" level it may flicker. **This is the one new way to give an unearned reward.** The defence is a metal cap on a lanyard on the empty reward port, unplugging the reward fiber at the juicer first, and a test with a torch |
| The juicer's own witness light gets stuck on | Rewards continue for a short while, unrecorded: the kiosk sends **at most 15 more**, and only one if its rewards are more than 0.35 s apart, then stops until someone resets the session. The recording wrongly shows "ready, idle" meanwhile | A part failure. The kiosk sees rewards it asked for never confirmed, with no fault to explain them, and stops. The status line still reports the box |
| *[changed after signing, Step 9p]* **On the chair rig, the pump jams** | **The reward in progress stops at the jam; nothing more is given until someone clears it and presses `PRIME`.** The motor is not driven into the jam again. The task computer pauses within about 0.15 s | The stall hold (Step 9p) closes the juicer's arming gate: the status line says "not armed", which the task computer already pauses on. The sync box also reports the dark light (the owner's "Both A and B"). See "A jam or a dead encoder" below |
| *[changed after signing, Step 9p]* **On the chair rig, the pump's encoder dies or is unplugged** | **The reward in progress is cut short where the juicer notices** (at most about 1.1 turns after the last good reading), **then nothing until someone fixes it and presses `PRIME`.** That reward is unrecorded | The same hold. The part of that reward that was pumped cannot be known from the recording, so it is shown as uncertain (below) |
| *[changed after signing, Step 9p]* **At the kiosk, the pump jams or the encoder dies** | The same as on the chair rig: the reward in progress stops, and nothing more is given until `PRIME`. The rewards the kiosk had already asked for (up to 15) wait in the juicer and are **given back to back after `PRIME`** | The kiosk also stops asking once the light has been off for `T_fault` (0.5 s at one revolution, 1.4 s at four; 1.45 s fixed in its bridge as built) |
| *[added after signing, Step 9p; changed in its fix round 1]* **Someone presses `PRIME` or `PURGE` while a reward is running** | **That reward is cut short where the button was pressed, always,** and is unrecorded. The button then does what it always does: `PRIME` pumps on to the pump's home position, `PURGE` runs back. **One `PRIME` re-arms the juicer:** a `PRIME` press is itself that `PRIME`; after a `PURGE`, the `PRIME` the procedure already asks for | New in Step 9p. Before it, the rest of the reward was given after the button, unrecorded, and every later reward went unrecorded until the next `PRIME`. Shown at every point of a reward of one to four turns (spec §9) |
| *[added after signing, Step 9p]* **The juicer is switched on** | Possibly **no rewards until `PRIME` is pressed** | The jam detector may come up tripped. Pressing `PRIME` at the start of every session, as the session procedure already says, clears it (spec §9) |

## What is better

- No electrical path joins the box to the rig through its links. No ground loop, no forged dose
  through a cable, no shock path along a signal cable.
- The status link no longer depends on an isolator chip and its supply.
- A cut fiber always reads as "not ready / fault", never as "healthy", provided the far end's
  pull-up resistor meets the rule the draft gives (§2.2).

## What is worse or new

- **Ambient light into an empty reward port (above).** Copper never had this. The cap is mandatory,
  and it is metal, because no maker publishes how much 820 nm light a plastic or rubber cap lets
  through. The plug Broadcom ships on each part is not a cap: the maker says it is not meant to
  stay on.
- **The far ends' power-up and power-down must keep their light off.** The old input was hard to
  trigger by accident because it needed about 1 mA into an LED; it answered in about 2 µs. The
  fiber receiver answers in about 0.1 µs to a little light. A filter now makes the juicer ignore any
  flash under about 55 µs, but a flash of a millisecond is a reward.
- **The battery lasts about 8 % less** (on the spec's basis), because the witness light is on
  whenever the box is armed and waiting. It also adds about 0.8 W of heat inside the box at full
  battery.
- **The far ends must fit the right pull-up resistor.** The values both peers planned (15 kΩ and
  10 kΩ) would make a dead box or a cut fiber look "ready, idle". This draft tells them so.

## What is not measured yet

None of the following has been tested on a real board. Each is a test row to run before any animal
is connected.

- **How the juicer's receiver behaves in its first instants after power-up.** The maker does not
  publish it. The test: cycle the power 100 times with the reward port capped and dark, and confirm
  that no reward is queued. Then show the test can see a reward at power-up: a flash 200 ms after
  power-up gives one reward when the box arms. A flash inside the power-up reset (about 27–58 ms,
  measured in the same test) gives none.
- **The input filter.** A 50 µs flash must give no reward; a 1 ms command must give one.
- **How long the light stays on between waiting rewards,** with a rotor held still, and when the
  juicer re-arms with rewards waiting. The test measures each against the 60 ms and 350 ms rules
  below.
- **Ambient light.** The test: with a torch at the open reward port, at the capped port, and at the
  loose far end of a reward fiber plugged into the juicer, confirm what is queued. Capped: nothing.
  The open-port result is recorded; it shows what the cap is guarding against.
- **The far ends' power edges.** Each peer must show that its light stays off while its box powers
  up and down.
- **The real light levels at the real fiber lengths,** on the cables the lab will buy.
- **The new battery runtime.**
- **How the board's ground is tied to the metal box now that the coax shells are gone.** A
  conductor is now required, and the layout step fits it.
- **The insulated mount.** The check is made with the juice line dry, or the juicer's union
  disconnected, and no animal present, with a low test voltage. With the line full of juice the box
  is joined to the booth through the juice, so it cannot read open then, and a high test voltage
  would run along the juice to the spout.

## How the kiosk knows the juicer is ready

The kiosk reads "ready" from the witness light: lit for more than 60 ms. That is not proof that
no rewards are still waiting. If the pump's rotor fails to start, the light stays on for up to about
0.2 s while a reward is owed, and "ready" shows during that time. So the kiosk must keep its own
count of rewards it asked for less rewards it saw completed, and must never reset that count
because "ready" showed. Only a light that stays on for more than 0.35 s, counted from the later
of its last dark and the kiosk's last request, means nothing is waiting: a request the kiosk has
just sent starts a new reward, which can take up to about 0.15 s to show if the rotor is slow to
start, and when the juicer re-arms with rewards waiting the light comes on up to about 0.18 s
before it arms and can then stay on about 0.15 s more. (Until fix round 5 the figure was 0.2 s,
which those re-arms beat.) And the kiosk asks for nothing while the light has been off for as long
as a reward could ever take (`T_fault`: 0.5 s at one revolution, 1.4 s at four; the kiosk's bridge
as built uses a fixed 1.45 s): that is a fault. *[changed after signing, Step 9p]* Since Step 9p a jam stops the juicer starting rewards,
but those asked for meanwhile wait and are all given after `PRIME`, so the kiosk still holds back.
If the kiosk got this wrong, the effect would be rewards asked for and dropped (the juicer refuses
more than 15 waiting and records it), not extra juice.

When the light has stayed on that long and the kiosk's count still says rewards are owed, the
kiosk checks for a reason in the recording: a fault, the juicer being switched off or re-arming, or
a reward merged into another. If there is one, it writes the missing rewards off and logs them as
"unrecorded: given or not", since behind a fault they may have been given. If
there is none, the light has been lying, as a stuck witness light would, and **the kiosk stops
sending until someone resets the session.**

## How the chair rig is paced

On the chair rig the task computer sends rewards through the sync box and does not watch the witness
light itself. It paces by time: no closer than 0.052 s + 0.300 s per revolution of the dose (0.352 s
for one revolution), which is never faster than the juicer can give them. It pauses while the status
line says the juicer is not armed, and stops if the juicer reports a dropped request.

*[changed after signing, Step 9p]* **That is now enough on its own** (Step 9p). Until this step a jammed or dead-encoder pump left the
juicer "armed" on the status line, still starting every reward it was asked for. The stall hold
changes that. **Two layers, both decided by the owner on 2026-12-19 ("Both A and B"):**

1. **A: the stall hold in the juicer's hardware** (built in Step 9p). A jam or a dead encoder closes
   the juicer's arming gate, as pressing `PRIME` does, and ends the reward in progress. The juicer
   then starts nothing more, the status line says "not armed" within about 0.15 s, the rewards
   asked for wait in the juicer until someone presses `PRIME`, and the light reads "not armed".
2. **B: the sync box tells the task computer** when the light has been off for as long as a reward
   could ever take (`T_fault`: 0.5 s at one revolution, 1.4 s at four), **and when the sync box
   cannot send rewards**, and the task computer pauses. Software only, outside the path a reward
   takes; for the sync box's and the task computer's teams to build. It is a cross-check on A.

*[added after signing, Step 9p]* The status line cannot say *why* the juicer is not armed in a way that tells a jam from a `PRIME`:
both read the same. The task computer pauses either way; what the operator did tells them apart.

## A jam or a dead encoder: the stall hold (decided 2026-12-19, built in Step 9p)

*[changed after signing, Step 9p]* The heading, the right-hand column (until signing: "With the hold (intended, pending the design's analysis)") and every row below; the "Recommended: fit it" paragraph is replaced by the two that follow the table.

| What happens | Without the hold (until Step 9p) | With the hold (as designed, analysed and tested) |
|---|---|---|
| **The pump jams, chair rig** | No rewards; the motor is driven into the jam once per request for the rest of the session; nobody is alerted | The reward in progress stops at the jam; the motor is not driven again; the status line says "not armed" and the task computer pauses within about 0.15 s. Rewards asked for meanwhile wait, and are given back to back when someone fixes the jam and presses `PRIME` |
| **The pump jams, kiosk** | The up to 15 rewards already asked for run into the jam; then the kiosk stops asking | The reward in progress stops; those already asked for (up to 15, a few seconds of juice) wait, and are given back to back after `PRIME` |
| **The encoder dies or is unplugged, chair rig** | Every reward is given and none is recorded, for the rest of the session, with nobody alerted | The reward in progress runs on until the juicer notices (at most about 1.1 turns past the last good reading), is cut short there, unrecorded; then nothing until someone fixes it and presses `PRIME`. The status line says "not armed" |
| **The encoder dies or is unplugged, kiosk** | The up to 15 rewards already asked for are given unrecorded; then the kiosk stops | The same as the chair rig: the one reward cut short, unrecorded; the rest wait for `PRIME` |
| *[added after signing, Step 9p; changed in its fix round 1]* **`PRIME` or `PURGE` pressed during a reward** | The reward finished after the button, unrecorded, and later rewards went unrecorded until the next `PRIME` | The reward is cut short at the press, always; one `PRIME` re-arms |

**How it was shown** (`tests/test_stall_hold.py`): a jam at three points in a four-revolution reward
leaves the gate closed and the reward ended, never finished; one `PRIME` re-arms it and the next
reward is recorded; a reward start is blocked while the jam detector is tripped, and starts with the
old gate (the check that the test can see the difference). *[added after signing, Step 9p fix round 1]*
A `PRIME` or `PURGE` pressed at every point of a reward of one to four turns cut it short at the press
every time, and one `PRIME` re-armed the juicer; with the wiring of the first Step 9p build, some of those
presses let the rest of the reward run on afterwards. One case remains, and it needs two faults at once: if
the juicer's own computer freezes for between 76.3 and 78 ms exactly while someone presses `PURGE` a short
way into the last turn of a reward, that reward can be recorded as given with one turn less pumped. The juicer's watchdog, chosen to rule
out a related fault, does not rule this one out: it resets a freeze only after about 78 ms. It is
put to the owner (spec §6.1). *[recorded after re-confirmation]* **The owner decided to shorten the
watchdog** ("Shorten the watchdog", 2026-12-19), so that it resets a freeze within about 75 ms, before
this case can happen. That closes it once the juicer's firmware is changed to match; until then it
stands. **The rest of a reward cut short by a jam or a button is never given later.** The analysis found that holding a jammed reward, rather than ending it, is
unsafe: after `PRIME` either the juicer stays locked, or the rest of the reward runs unrecorded. The
design therefore ends it, and the test shows the unsafe form doing both.

**For the owner to confirm:** that a reward cut short by a jam is not finished later; *[changed after
signing, Step 9p fix round 1]* that a button pressed during a reward cuts it short at the press, every
time, and one `PRIME` re-arms (the first Step 9p build usually needed a second `PRIME`, and sometimes ran the rest on); and that the juicer may come up not armed until
the session's first `PRIME`. The bench test (spec §12): jam the head, see "not armed" and no further
steps; `PRIME` re-arms it.

## Uncertain rewards: show them apart, err to safety (decided 2026-12-19)

*[added after signing, Step 9p]*

The owner's ruling, as the task computer's team (wl-xcon) recorded it: a reward that was asked for
and never recorded, such as the one cut short by a dead encoder, is **uncertain**. The computer:

- shows uncertain rewards **as a separate amount**, not as given and not as withheld;
- **counts them as given** when it checks any **upper** limit on juice;
- **counts them as not given** when it checks the animal's **minimum**;
- leaves them for staff to **settle with the reservoir reading in mL**.

So an uncertain reward can never push the animal over a maximum unnoticed, and never stands in for
juice the animal needs. (`docs/fiber-interface-draft.md` §9.)

## Settled for the owner by the controller

The technical questions were settled by the controller (ruling R-L95), not by the owner: the metal
cap and unplugging at the juicer first, with no further guard against light; the bench test of the
receiver's start-up; three fibers; the "ready" rule above; the earth check in the form above; a
required ground conductor from the board to the metal box; and no bond from the box to the booth,
which would undo the insulated mount. They are listed in `docs/fiber-interface-draft.md` §12.

## What the owner decides

1. Sign this review, or return it with changes.
2. *[changed after signing, Step 9p]* **The stall hold: decided** ("Design the hold", 2026-12-19) and built. **To confirm:** the three
   behaviours listed under "A jam or a dead encoder" above. *[recorded after re-confirmation]*
   **Confirmed** ("Confirm", 2026-12-19), with the changes listed under the signature.
3. *[changed after signing, Step 9p]* **The sync box's check on the chair rig** (layer B): **decided** ("Both A and B", 2026-12-19);
   the sync box's and the task computer's teams build it.
4. *[added after signing, Step 9p]* **Uncertain rewards: decided** ("Show apart, err to safety", 2026-12-19).
5. *[changed after signing, Step 9p]* The cost was accepted on 2026-12-16 (`docs/fiber-interface-draft.md` §12). The controller's
   ruling R-L96 the same day replaced the nut kit with three cheaper nuts, which lowers it; Step 9p
   (€641.50 priced) drops a spare part and adds the hold's two.

**Signed by the PI (Jake Westerberg), 2026-12-19: "Sign as written".** Given in wl-xcon's dialog on the
text at `9e935a2`, and confirmed for recording in wl-juicer's dialog the same day. *(Recorded from the
controller's relay; the signed text is `git show 9e935a2:docs/fiber-welfare-review.md`.)*

### Changes since the signature: re-confirmed by the PI, 2026-12-19

**Re-confirmed by the PI (Jake Westerberg), 2026-12-19: "Confirm".** Given in the controller's dialog
on the list below (items 1–10), which includes the changed behaviour of a button pressed during a
reward. *(Recorded from the controller's relay.)*

Step 9p (2026-12-19) changed the review after the text he signed. Each change is marked in place
(*[changed after signing, Step 9p]* or *[added after signing, Step 9p]*); the signed wording is at
`9e935a2`. The marks stay, so the signed text and what changed after it remain readable apart.

1. **The stall hold's analysed behaviour replaces the "intended" column** ("A jam or a dead encoder"): the
   heading, the right-hand column and its four rows, a new row for a button pressed during a reward, and
   the paragraphs after the table (how it was shown; three behaviours to confirm), in place of
   "Recommended: fit it".
2. **The failure table's three jam and dead-encoder rows** ("What the animal experiences") now state the
   hold's behaviour, not today's without it.
3. **Two new failure-table rows:** a button pressed during a reward (cut short at the press, always;
   one `PRIME` re-arms: Step 9p fix round 1, ruling R-L103), and switching on (possibly not armed until
   the first `PRIME`).
4. **"How the chair rig is paced"**: time pacing is now enough on its own; the two layers are decided
   ("Both A and B"), and layer B also reports a sync box that cannot send rewards; a new paragraph that
   the status line cannot tell a jam from a `PRIME`.
5. **"How the kiosk knows the juicer is ready"**: the sentence that a fault does not stop the juicer
   starting rewards is replaced (a jam now holds them, given after `PRIME`).
6. **A new section, "Uncertain rewards: show them apart, err to safety"** (decided 2026-12-19).
7. **A new failure-table row: opaque caps on the far ends' witness receivers** (metal or black, never clear)
   whenever their fiber is out.
8. **"What the owner decides"**: items 2–5 rewritten as decided, with the hold's three behaviours to confirm,
   and the cost line updated to Step 9p's €641.50.
9. **The header**: the signed status and Step 9p's revision note.
10. *[added after signing, Step 9p fix round 1]* **A button pressed during a reward** (ruling R-L103): the
    rows, the "How it was shown" paragraph and the item to confirm above now say the reward is cut short
    at the press every time and one `PRIME` re-arms, in place of "usually" and "a second `PRIME`"; and
    the one remaining double-fault case (a computer freeze over a `PURGE`) is stated.
