# Welfare review: the juicer's links move to fiber (Step 9o)

> **For the owner to read and sign. It is not signed.** Written 2026-12-14, after the owner's
> decisions of the same day. The technical contract is `docs/fiber-interface-draft.md`, and the
> arithmetic is `hardware/gen/fiber_links.py`. Revised the same day after review 1 (fix round 1):
> the receiver's light threshold, a filter on the reward input, the metal cap, the power-up figures,
> the earth check and the battery figure.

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
| The juicer's own witness light gets stuck on | Rewards continue. The recording wrongly shows "ready, idle" and misses doses and faults; pacing stops the kiosk at 15 | A part failure. The status line still reports the box |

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

## Decisions for the owner

These are listed in full in `docs/fiber-interface-draft.md` §12. The welfare-relevant ones are:

1. A metal cap on a lanyard on the reward port, and the reward fiber unplugged at the juicer first.
   Is a further guard against ambient light wanted beyond the input filter?
2. Accept the receiver's unpublished start-up behaviour on the strength of the bench test?
3. Three fibers, or two (losing the status report, including the count of rewards dropped at a full
   queue)?
4. Which "ready" signal the kiosk uses. The recommended one is "the witness lit for more than
   55 ms", which also means no rewards are still waiting.
5. The earth check in the form above (dry line or union off, no animal, low test voltage).

Signed: ______________________ (owner)    Date: __________
