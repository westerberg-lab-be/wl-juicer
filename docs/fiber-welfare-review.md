# Welfare review: the juicer's links move to fiber (Step 9o)

> **For the owner to read and sign. It is not signed.** Written 2026-12-14, after the owner's
> decisions of the same day. The technical contract is `docs/fiber-interface-draft.md`, and the
> arithmetic is `hardware/gen/fiber_links.py`. Revised the same day after review 1 (fix round 1):
> the receiver's light threshold, a filter on the reward input, the metal cap, the power-up figures,
> the earth check and the battery figure. Revised again in fix round 2 (re-review 1): the "ready"
> rule, and the controller's rulings on the technical questions. Revised in fix round 4 (the peers'
> reviews): a stuck witness light now stops the kiosk, and who paces the rewards on the chair rig.
> Revised in fix round 5: **a jammed pump does not hold back the waiting rewards**, as the earlier
> text said; the table, the chair rig and a new decision (a proposed stall hold) are corrected.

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
| The status fiber is pulled | Nothing changes for the animal. The computer reports the box as silent after 2.5 s | The status line only reports |
| The sending side's light gets stuck on | **One** extra reward, then nothing more from that line | The juicer counts the start of a command, not how long it lasts |
| The sending box (sync box or kiosk) flickers its light while it powers up or down | A flicker shorter than about 55 µs: **nothing**, because a filter on the juicer's input ignores it. A flash lasting longer: **up to one reward per flash, delivered later.** If the juicer is not armed, they wait and are given when it arms | The juicer holds requests it receives while not armed. The far ends must keep their light off while powering. **This is asked of them, not yet shown** |
| **Room light or sunlight shines into an empty reward port, or into the loose end of a reward fiber still plugged into the juicer** | **Possibly unearned rewards, up to 15 at a time, given when the box arms** | The receiver is only guaranteed to read "no command" below a tenth of a microwatt of light, a level a torch or a bright lamp in view can pass. Between that and its guaranteed "command" level it may flicker. **This is the one new way to give an unearned reward.** The defence is a metal cap on a lanyard on the empty reward port, unplugging the reward fiber at the juicer first, and a test with a torch |
| The juicer's own witness light gets stuck on | Rewards continue for a short while, unrecorded: the kiosk sends **at most 15 more**, and only one if its rewards are more than 0.35 s apart, then stops until someone resets the session. The recording wrongly shows "ready, idle" meanwhile | A part failure. The kiosk sees rewards it asked for never confirmed, with no fault to explain them, and stops. The status line still reports the box |
| **On the chair rig, the pump jams and nobody clears it (today, without the proposed hold)** | **No rewards for the rest of the session, and nobody is alerted.** The task computer goes on asking at its usual pace, and each request drives the motor into the jam again. The recording shows one long fault | After a jam the juicer still starts every reward it is asked for; it only stops recording them. The status line still says "armed" and nothing is dropped, so the task computer sees nothing wrong. See "A jam or a dead encoder" below |
| **On the chair rig, the pump's encoder dies or is unplugged (today, without the proposed hold)** | **Every reward is given, and none is recorded,** for the rest of the session, with nobody alerted | The same: the juicer keeps delivering, the recording shows one long fault, and the status line says "armed" |
| **At the kiosk, the pump jams or the encoder dies** | The rewards the kiosk had already asked for, up to 15, run into the jam (nothing) or are given unrecorded (dead encoder). Then the kiosk stops asking | The kiosk sends nothing once the light has been off for a fixed 1.45 s (its bridge as built, at wl-touchtrain `adfcef9`); its protocol-2 draft lowers that to `T_fault`, 0.5 s at one revolution and 1.4 s at four. Either way the kiosk's cap of 15 bounds it, with or without the proposed hold |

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
as built uses a fixed 1.45 s): that is a fault, and a fault does not stop the juicer starting rewards.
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

**That is not enough today.** A jammed or dead-encoder pump leaves the juicer "armed" on the status
line and still starting every reward it is asked for, so the task computer never pauses (the table
above). Two layers are proposed. **Neither is decided:**

1. **The main one: a stall hold in the juicer's hardware** (proposed by the controller, ruling
   R-L99; to be designed after the current board step). A jam or a dead encoder would close the
   juicer's arming gate, exactly as pressing `PRIME` does. The juicer then starts nothing more, the
   status line says "not armed" at once, the rewards asked for wait in the juicer until someone
   presses `PRIME`, and the light reads "not armed".
2. **A check alongside it: the sync box tells the task computer when the light has been off for as long as a reward could ever take (`T_fault`: 0.5 s at one revolution, 1.4 s at four)**, and the task computer pauses. Software only, outside the path a reward
   takes; for the sync box's and the task computer's teams to build (the task computer's team
   proposed it).

## A jam or a dead encoder: the proposed stall hold (a decision for the owner)

| What happens | Without the hold (today) | With the hold (intended, pending the design's analysis) |
|---|---|---|
| **The pump jams, chair rig** | No rewards; the motor is driven into the jam once per request for the rest of the session; nobody is alerted, unless the sync box's check (layer 2) is built, which pauses the task computer | No rewards; the motor stops trying; the status line says "not armed" and the task computer pauses within about 0.15 s. The one or two rewards asked for meanwhile wait, and are given back to back when someone fixes the jam and presses `PRIME` |
| **The pump jams, kiosk** | The up to 15 rewards already asked for run into the jam; then the kiosk stops asking | No rewards; those already asked for wait, and are given back to back after `PRIME` (up to 15, a few seconds of juice) |
| **The encoder dies or is unplugged, chair rig** | Every reward is given and none is recorded, for the rest of the session, with nobody alerted (unless layer 2 is built) | The first reward runs, partly or wholly, unrecorded; then the juicer gives nothing until someone fixes it. The status line says "not armed" |
| **The encoder dies or is unplugged, kiosk** | The up to 15 rewards already asked for are given unrecorded; then the kiosk stops | The first runs unrecorded; then nothing until it is fixed |

**Recommended: fit it.** It is a small change to the arming gate and needs no new part on the
processor, but it has to be designed and checked first: the stall the juicer latches when it powers
on (the first `PRIME` clears it), a stall in the middle of a reward, and the announcements. The
right-hand column is what the hold is meant to do, not yet shown. In particular, at two to four
revolutions a stall can trip while a reward is still running; holding then could freeze part of a
reward, which would finish, unrecorded, after `PRIME`. The design must settle that case.

## Settled for the owner by the controller

The technical questions were settled by the controller (ruling R-L95), not by the owner: the metal
cap and unplugging at the juicer first, with no further guard against light; the bench test of the
receiver's start-up; three fibers; the "ready" rule above; the earth check in the form above; a
required ground conductor from the board to the metal box; and no bond from the box to the booth,
which would undo the insulated mount. They are listed in `docs/fiber-interface-draft.md` §12.

## What the owner decides

1. Sign this review, or return it with changes.
2. **The stall hold:** fit it (recommended) or not. See "A jam or a dead encoder" above. It is
   designed after the current board step, and nothing is changed until you decide.
3. **The sync box's check on the chair rig** (layer 2): the sync box's and the task computer's teams
   own it; you may ask for it, or leave it to them.
4. The cost was accepted on 2026-12-16 (`docs/fiber-interface-draft.md` §12). The controller's
   ruling R-L96 the same day replaced the nut kit with three cheaper nuts, which lowers it.

Signed: ______________________ (owner)    Date: __________
