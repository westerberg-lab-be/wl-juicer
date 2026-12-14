# Welfare review: the juicer's links move to fiber (Step 9o)

> **For the owner to read and sign. It is not signed.** Written 2026-12-14, after the owner's
> decisions of the same day. The technical contract is `docs/fiber-interface-draft.md`, and the
> arithmetic is `hardware/gen/fiber_links.py`.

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
| The sending box (sync box or kiosk) flickers its light while it powers up or down | **Up to one reward per flicker, delivered later.** If the juicer is not armed, they wait and are given when it arms | The juicer holds requests it receives while not armed. The far ends must keep their light off while powering. **This is asked of them, not yet shown** |
| **Room light or sunlight shines into an empty reward port, or into the loose end of an unplugged reward fiber** | **Possibly unearned rewards, up to 15 at a time, given when the box arms** | The receiver needs very little light. **This is the one new way to give an unearned reward.** The defence is an opaque cap on every empty port and loose fiber end, always, plus a test under the lab's lights |
| The juicer's own witness light gets stuck on | Rewards continue. The recording wrongly shows "ready, idle" and misses doses and faults; pacing stops the kiosk at 15 | A part failure. The status line still reports the box |

## What is better

- No electrical path joins the box to the rig through its links. No ground loop, no forged dose
  through a cable, no shock path along a signal cable.
- The status link no longer depends on an isolator chip and its supply.
- A cut fiber always reads as "not ready / fault", never as "healthy".

## What is worse or new

- **Ambient light into an empty reward port (above).** Copper never had this. Caps are mandatory.
- **The far ends' power-up and power-down must keep their light off.** With copper, the old input
  needed about 1 mA for several milliseconds and was hard to trigger by accident. With fiber, a
  brief flash is enough.
- **The battery lasts about 8–10 % less,** because the witness light is on whenever the box is armed
  and waiting.
- **The far ends must fit the right pull-up resistor.** The values both peers planned (15 kΩ and
  10 kΩ) would make a dead box or a cut fiber look "ready, idle". This draft tells them so.

## What is not measured yet

None of the following has been tested on a real board. Each is a test row to run before any animal
is connected.

- **How the juicer's receiver behaves in its first instants after power-up.** The maker does not
  publish it. The test: cycle the power 100 times with the reward port capped and dark, and confirm
  that no reward is queued.
- **Ambient light.** The test: with the reward port open, under the lab's lights and with a torch
  shone in, confirm that nothing is queued. Also confirm that the chosen caps block 820 nm light.
- **The far ends' power edges.** Each peer must show that its light stays off while its box powers
  up and down.
- **The real light levels at the real fiber lengths,** on the cables the lab will buy.
- **The new battery runtime.**
- **How the board's ground is tied to the metal box now that the coax shells are gone.** This is an
  open question for the owner and for the layout step.

## Decisions for the owner

These are listed in full in `docs/fiber-interface-draft.md` §12. The welfare-relevant ones are:

1. Mandatory opaque caps on every empty port and loose fiber end. Should a hardware guard against
   ambient light also be added?
2. Accept the receiver's unpublished start-up behaviour on the strength of the bench test?
3. Three fibers, or two (losing the status report, including the count of rewards dropped at a full
   queue)?
4. Which "ready" signal the kiosk uses.

Signed: ______________________ (owner)    Date: __________
