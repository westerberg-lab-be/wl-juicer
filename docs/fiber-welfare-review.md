# Welfare review: the juicer's links move to fiber (Step 9o)

> **Signed by the PI on 2026-12-19 (the signature block at the end), on the text at `9e935a2`. Step 9p's
> changes since then are marked in place and listed under the signature, and the PI re-confirmed them
> the same day ("Confirm").** Two sentences recorded after that re-confirmation, both his own answers,
> are marked *[recorded after re-confirmation]*.
> *[added after signing, Step 9r]* **Step 9r (2026-12-23) changes this review again, from the three peer teams' reviews, and
> the PI re-confirmed those changes the same day ("Confirm"), on the text at `02098ba`.** They are marked in
> place and listed at the end.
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
| *[changed after signing, Step 9r]* The reward fiber is pulled, cut, or the far end is off | No rewards until it is fixed. **On the chair rig, today, nobody is told, and the task computer goes on counting rewards the animal does not get.** At the kiosk, the kiosk stops asking | No light means no command, and the juicer still reads "armed, ready". To be built: the sync box reports a reward that was sent and never seen, and the task computer warns and pauses ("How the chair rig is paced", below) |
| *[changed after signing, Step 9r]* The juicer is switched off or its battery dies | No rewards. The recording shows a fault. On the chair rig the task computer warns and pauses once the status line has been silent for 2.5 s (decided, not built); the few rewards sent in that time are uncertain | No light on the witness reads as a fault, and a silent status line counts as "not armed" |
| *[changed after signing, Step 9r]* The witness fiber is pulled or cut | The rewards already sent are given, unrecorded. The recording shows a fault. The kiosk stops asking once the light has been off for `T_fault`. On the chair rig rewards continue until the sync box reports the dark light and the task computer pauses (to be built) | The kiosk paces on the witness; the chair rig's task computer does not see it |
| *[added after signing, Step 9p]* *[changed after signing, Step 9r]* **The witness fiber is unplugged at the kiosk or sync box, and its receiver there is left uncapped** | **Room light into the open receiver can read as "ready", even with the juicer off or jammed.** The kiosk then sends one reward (1 to 15 doses) that may never be given, and stops (rule 4). The chair rig does not pace on this light, so only the status line, or the sync box's report of a reward it never saw, stops it | Added in Step 9p. The receiver reads "no light" for certain only below a tenth of a microwatt. The defence: an opaque cap (metal or black, never clear) on that receiver whenever its fiber is out. The draft asks both teams for it (§2.2, §12) |
| *[changed after signing, Step 9r]* The status fiber is pulled | **On the chair rig, rewards pause after 2.5 s and staff are warned,** until the line is back and says "armed" (decided 2026-12-23, not built). The juicer itself is unaffected, and the rewards sent in those 2.5 s are given. The task computer's team plans the same at the kiosk | With the line silent the computer cannot tell a pulled fiber from a juicer that is off, so it treats both as "not armed" (the owner, "Warn and pause rewards") |
| The sending side's light gets stuck on | **One** extra reward, then nothing more from that line | The juicer counts the start of a command, not how long it lasts |
| The sending box (sync box or kiosk) flickers its light while it powers up or down | A flicker shorter than about 55 µs: **nothing**, because a filter on the juicer's input ignores it. A flash lasting longer: **up to one reward per flash, delivered later.** If the juicer is not armed, they wait and are given when it arms | The juicer holds requests it receives while not armed. The far ends must keep their light off while powering. **This is asked of them, not yet shown** |
| *[added after signing, Step 9r]* **The sync box's power dips while it is sending a reward** (chair rig) | **Possibly one extra reward per dip.** If the juicer is not armed, it waits and is given when it arms | The sync box's light comes back on with its power if the command is still on, and the juicer counts that as a new command. This is today's limit. **Decided 2026-12-23, not built:** a hardware lockout in the sync box, so that a dip may cut a command short but must not send a second one |
| *[added after signing, Step 9r]* **Someone presses the manual reward button on the sync box** (chair rig) | **One dose (about 50 µL a turn), even while the task computer has paused rewards,** and the task computer does not count it. **Until the sync box reports these doses, they are missing from the animal's total and staff must add them.** If the juicer is not armed, the reward waits and is given when it arms. A press during a commanded reward's signal can merge with it, and one of the two is then not given | The button goes straight to the reward light in hardware. This is today's limit. **Decided 2026-12-23, not built:** (1) The button works only after the juicer's light has been on without a break for at least 0.2 s; any other press is ignored, not saved. (2) **One press will give several doses,** set by a dial on the sync box from 1 to 8, **shipped at 4** (the owner: "programmable, four doses as base"). That is about 200 µL at one turn and 800 µL at four; the largest setting is about 1.6 mL. They are given one at a time, each only after the last was seen on the witness light. If the light stays off too long, the rest are dropped and never given later. A second press meanwhile is ignored. (3) The sync box's team plans to report each of these doses to the task computer; once reported and seen on the witness light, they count toward the animal's upper limit. **What it will not stop: a press while the task computer has paused rewards but the juicer is still armed** (a status fiber out, a silent sync box, a wrong dose size, a dropped request, a session limit). **The button still gives its doses then.** The owner decided to keep it so (2026-12-23, "Yes, keep it working"): staff are responsible for the animal's limit when they press it, and add the doses themselves until the software counts them. **A press can also give fewer doses than the dial says:** one that falls inside a reward signal from the task computer is lost, and nothing shows it. Other cases that remain: a press just as the juicer re-arms with rewards waiting, a press within about 0.15 s of a reward being asked for, a witness light stuck on, and an uncapped witness receiver |
| *[added after signing, Step 9r]* **A chair session ends after a jam with rewards still waiting in the juicer** | **The next `PRIME` gives them, perhaps to another animal,** unless the juicer is switched off and on first | Only switching it off empties it. The task computer is to warn staff at the session's end and at the next start until it is done ("Rewards left in the juicer when a session ends", below). Decided, not built |
| *[added after signing, Step 9r]* **The juicer is set to a different dose size from the session's calibration** | **Every reward is the wrong size:** set to four turns when the calibration says one, the animal gets four times the water counted | The juicer reports its setting on the status line. The task computer is to compare it with the calibration before the first reward and on every line, and send nothing while they differ. To be built |
| **Room light or sunlight shines into an empty reward port, or into the loose end of a reward fiber still plugged into the juicer** | **Possibly unearned rewards, up to 15 at a time, given when the box arms** | The receiver is only guaranteed to read "no command" below a tenth of a microwatt of light, a level a torch or a bright lamp in view can pass. Between that and its guaranteed "command" level it may flicker. *[changed after signing, Step 9r]* **This is one of two new ways to give an unearned reward; the other is a power dip at the sync box, above.** The defence is a metal cap on a lanyard on the empty reward port, unplugging the reward fiber at the juicer first, and a test with a torch |
| *[changed after signing, Step 9r]* The juicer's own witness light gets stuck on | Rewards continue for a short while, unrecorded: the kiosk gives **at most the one reward in progress (1 to 15 doses)**, then asks for nothing more until those rewards are accounted for or its bridge is restarted; resetting the session alone does not restart it. **On the chair rig rewards continue unrecorded** until the sync box reports rewards sent and never seen, and the task computer pauses (to be built). The recording wrongly shows "ready, idle" meanwhile | A part failure. The kiosk sees rewards it asked for never confirmed, with no fault to explain them, and stops. The status line still reports the box |
| *[changed after signing, Step 9p]* *[changed after signing, Step 9r]* **On the chair rig, the pump jams** | **The reward in progress stops at the jam; nothing more is given until someone clears it and presses `PRIME`.** The motor is not driven into the jam again. The status line reaches the sync box within about 0.15 s; the task computer pauses when the sync box passes it on, a further delay nobody has measured | The stall hold (Step 9p) closes the juicer's arming gate: the status line says "not armed", which the task computer is to pause on (to be built). If the hold failed, or the status line were lost, the sync box's report of the dark light is the second layer (the owner's "Both A and B"). See "A jam or a dead encoder" below |
| *[changed after signing, Step 9p]* **On the chair rig, the pump's encoder dies or is unplugged** | **The reward in progress is cut short where the juicer notices** (at most about 1.1 turns after the last good reading), **then nothing until someone fixes it and presses `PRIME`.** That reward is unrecorded | The same hold. The part of that reward that was pumped cannot be known from the recording, so it is shown as uncertain (below) |
| *[changed after signing, Step 9p]* *[changed after signing, Step 9r]* **At the kiosk, the pump jams or the encoder dies** | The same as on the chair rig: the dose in progress stops, and nothing more is given until `PRIME`. The doses the kiosk had already sent, at most the rest of that one reward (up to 14), wait in the juicer and are **given back to back after `PRIME`** | The kiosk gives one reward at a time, and stops sending once the light has been off for `T_fault` (0.5 s at one revolution, 1.4 s at four; 1.45 s only before its first session after a restart) |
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
  *[added after signing, Step 9r]* Both have since changed to values that meet the rule. Neither board is built.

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
  up and down. *[added after signing, Step 9r]* On the sync box this includes a dip while a reward command is on.
- *[added after signing, Step 9r]* **How long the juicer must be off to empty it.** At least 10 s is a cautious figure, not a
  measured one. The test: leave rewards waiting, switch off for different times, press `PRIME`, and see
  that none is given; without switching off, all of them must be given.
- *[added after signing, Step 9r]* **A receiver without power.** Both far ends count on it reading "no light". Its maker does not
  publish that, so each measures it.
- *[added after signing, Step 9r]* **How long the sync box takes to pass a "not armed" on to the task computer.**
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
as built uses a fixed 1.45 s): that is a fault. *[changed after signing, Step 9r]* (Its bridge now uses `T_fault` itself, and the fixed 1.45 s only before its first session after a
restart.) *[changed after signing, Step 9p]* Since Step 9p a jam stops the juicer starting rewards,
but those asked for meanwhile wait and are all given after `PRIME`, so the kiosk still holds back.
If the kiosk got this wrong, the effect would be rewards asked for and dropped (the juicer refuses
more than 15 waiting and records it), not extra juice.

When the light has stayed on that long and the kiosk's count still says rewards are owed, the
kiosk checks for a reason in the recording: a fault, the juicer being switched off or re-arming, or
a reward merged into another. If there is one, it writes the missing rewards off and logs them as
"unrecorded: given or not", since behind a fault they may have been given. If
there is none, the light has been lying, as a stuck witness light would, and **the kiosk stops
sending until someone resets the session.**
*[added after signing, Step 9r]* The reset does not wipe the count. The kiosk gives nothing more until those rewards are
accounted for, or until its bridge is itself restarted. After a restart of its bridge, the kiosk asks for
nothing until the light has been on for 0.35 s, because the juicer may still hold rewards from before. A
reward that merged into another dark is not counted as given.

## How the chair rig is paced

On the chair rig the task computer sends rewards through the sync box and does not watch the witness
light itself. It paces by time: no closer than 0.052 s + 0.300 s per revolution of the dose (0.352 s
for one revolution), which is never faster than the juicer can give them. It pauses while the status
line says the juicer is not armed, and stops if the juicer reports a dropped request.

*[changed after signing, Step 9r]* **That is not enough on its own.** Step 9p said it was, and the PI re-confirmed that
wording on 2026-12-19; the peer teams' reviews of 2026-12-23 show it is wrong. Pausing on "not armed"
covers a jam and a dead encoder, because the stall hold (Step 9p) puts them on the status line. It does
not cover a status line that has gone silent, a dead reward fiber, or a witness light stuck on: in the last two
the juicer still says "armed".

*[added after signing, Step 9r]* **So the task computer also warns staff and pauses rewards** (the owner, 2026-12-23, "Warn and
pause rewards"; to be built):

- when the status line has said nothing valid for 2.5 s;
- when the sync box's own report stops, since everything the task computer knows of the juicer comes
  through it.

After either of these it starts again when the line says "armed" and the sync box is reporting. In those 2.5 s
up to about 8 one-turn rewards can be sent to a juicer that may be off; they are shown as uncertain. While
paused, the task computer's timer stops too, so that it does not send more on top of rewards still waiting.

*[added after signing, Step 9r]* **"Armed" does not end every pause.** With a dead reward fiber or a stuck witness light the
juicer says "armed" all the time. So:

- after a reward that was sent and never seen, a count of rewards seen that does not match the count sent
  (including one seen that nobody asked for), or a request the juicer reports as dropped, **rewards stay
  paused until staff have checked and say so;**
- after a light that was off too long, they start again when the light is back and the line says "armed";
- after "the sync box cannot send rewards", when it reports that it can;
- after a wrong dose size, when the setting matches the calibration.

A dropped request is counted as uncertain, never as "not given": it may have been a press of the sync box's
button, or a power dip there, and not one of the task computer's rewards.

*[added after signing, Step 9r]* **Matching counts do not prove that nothing went wrong.** One reward lost and one extra
reward cancel out. So the sync box is to report both counts, and every reward it writes off as uncertain, and
not only a difference. The check for a reward never seen can also miss one, when the light goes off for
another reason just then; only the counts can catch it later. If the sync box restarts, or one of its
reports is missing, rewards also stay paused until staff have checked. To be built.

*[changed after signing, Step 9p]* **Two layers, both decided by the owner on 2026-12-19 ("Both A and B"):**

1. **A: the stall hold in the juicer's hardware** (built in Step 9p). A jam or a dead encoder closes
   the juicer's arming gate, as pressing `PRIME` does, and ends the reward in progress. The juicer
   then starts nothing more, the status line says "not armed" within about 0.15 s, the rewards
   asked for wait in the juicer until someone presses `PRIME`, and the light reads "not armed".
2. **B: the sync box tells the task computer** when the light has been off for as long as a reward
   could ever take (`T_fault`: 0.5 s at one revolution, 1.4 s at four), **and when the sync box
   cannot send rewards**, and the task computer pauses. Software only, outside the path a reward
   takes; for the sync box's and the task computer's teams to build. *[changed after signing, Step 9r]* It is a
   cross-check on A while the status line works, and it must also work when the status line is lost. **A
   third report is added: a reward that was sent and never seen on the witness light.** Only the
   sync box can see that. Until it is built, a dead reward fiber on the chair rig goes unnoticed.

*[added after signing, Step 9p]* The status line cannot say *why* the juicer is not armed in a way that tells a jam from a `PRIME`:
both read the same. The task computer pauses either way; what the operator did tells them apart.

### Rewards left in the juicer when a session ends

*[added after signing, Step 9r]* If a session ends after a jam, and nobody presses `PRIME`, the rewards asked for
meanwhile stay in the juicer. The next session's first `PRIME` would give them, perhaps to another animal.
**The owner decided on 2026-12-23, as the task computer's team relayed it: "Clear by off/on, with a
warning".** To be built by that team:

- Staff switch the juicer off, wait at least 10 s (a cautious figure, not measured), and switch it on,
  **before** the next `PRIME`. Nothing else empties it.
- The task computer warns at the session's end and at the next start, until it is done.
- It takes it as done only when the status line went silent while the sync box was still reporting, the
  line's counter then started again near zero, **and** staff confirm it. The counter alone is not proof: it also
  restarts when the juicer's own computer resets, which does not empty it.
- Once that is confirmed, the first animal's record shows as not given **only the rewards that cannot have
  started before the juicer stopped, and only if the juicer has not been armed again since.** Any that may have been given stay "uncertain".

### The size of a reward

*[added after signing, Step 9r]* The juicer's own switches set how many turns one reward is. Before the first reward, and
on every status line, the task computer compares that setting with the session's calibration, and gives
nothing while they differ. To be built.

## A jam or a dead encoder: the stall hold (decided 2026-12-19, built in Step 9p)

*[changed after signing, Step 9p]* The heading, the right-hand column (until signing: "With the hold (intended, pending the design's analysis)") and every row below; the "Recommended: fit it" paragraph is replaced by the two that follow the table.

| What happens | Without the hold (until Step 9p) | With the hold (as designed, analysed and tested) |
|---|---|---|
| *[changed after signing, Step 9r]* **The pump jams, chair rig** | No rewards; the motor is driven into the jam once per request for the rest of the session; nobody is alerted | The reward in progress stops at the jam; the motor is not driven again; the status line says "not armed" at the sync box within about 0.15 s, and the task computer pauses when that is passed on (unmeasured). Rewards asked for meanwhile wait, and are given back to back when someone fixes the jam and presses `PRIME` |
| *[changed after signing, Step 9r]* **The pump jams, kiosk** | The up to 15 rewards already asked for run into the jam; then the kiosk stops asking | The dose in progress stops; those already sent (at most the rest of that one reward, up to 14 doses) wait, and are given back to back after `PRIME` |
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
this case can happen. The juicer's firmware has been changed to match, so this case is closed. **The rest of a reward cut short by a jam or a button is never given later.** The analysis found that holding a jammed reward, rather than ending it, is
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

*[added after signing, Step 9r]* **On the chair rig,** the "not armed" message does not say which reward was cut
short, or how many are waiting. So until the sync box reports the rewards it saw, **every reward that was
sent and was not yet due to have finished when the juicer stopped is uncertain.** Some of them may be
given late, after `PRIME`. The computer knows only roughly when the juicer stopped, so it takes the earliest
time it can have. **If the juicer is then switched off and on, a reward is recorded as not given only if it
cannot have started before the juicer stopped, and the juicer has not been armed again since.** (A `PRIME`
before the off/on would have given it.) Every other one stays uncertain, and so counts as given for
the upper limit: several may in fact have been given. A reward sent and never seen on the witness light is
uncertain too. The recording settles them afterwards.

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
6. *[added after signing, Step 9r]* **Decided 2026-12-23,** and described above: a silent status line or a silent
   sync box pauses rewards ("Warn and pause rewards"); rewards left at a session's end ("Clear by off/on,
   with a warning"); the sync box's button ("Block it when not armed"; doses a press, "programmable, four
   doses as base") and its power dips (a hardware lockout), both decided, not built. The button's block
   follows the juicer's light, not the task computer's pause; the owner decided to keep it working during a
   pause ("Yes, keep it working"). **Re-confirmed** ("Confirm", 2026-12-23): the Step 9r list at the end.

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

### Changes since that re-confirmation, Step 9r: re-confirmed by the PI, 2026-12-23

**Re-confirmed by the PI (Jake Westerberg), 2026-12-23: "Confirm".** Given in the controller's dialog on the
text at `02098ba`. The dialog summarised the changes and pointed to the full list below (items 1–16).
*(Recorded from the controller's relay; the confirmed text is `git show 02098ba:docs/fiber-welfare-review.md`.)*

The three peer teams reviewed the documents on 2026-12-23, and their
findings changed the review. Each change is marked in place (*[changed after signing, Step 9r]* or *[added
after signing, Step 9r]*). The text as he had re-confirmed it before is at `d0b9144`.

1. **Pacing by time is not enough on its own on the chair rig.** This corrects item 4 of the list above, which
   said it was. The task computer also warns and pauses when the status line is silent for 2.5 s or the
   sync box stops reporting.
2. **A pulled status fiber now pauses rewards on the chair rig.** The signed row said nothing changes for the
   animal. The row for a juicer switched off says the same.
3. **A dead reward fiber on the chair rig goes unnoticed today,** with rewards counted and not given. A third
   report from the sync box is added to layer B to catch it, and a witness light stuck on.
4. **Which rewards are uncertain on the chair rig:** every one sent and not yet due to have finished when the
   juicer stopped, taken at the earliest it can have stopped. Waiting ones may be given late. Up to about 8
   one-turn rewards sent to a juicer that has gone silent are among them, and so is a reward sent and never
   seen on the light. **After an off/on, a reward is "not given" only if it cannot have started,
   and the juicer has not been armed again since.**
5. **Rewards left in the juicer when a session ends** are cleared by switching it off and on before the next
   `PRIME`, with a warning. The 10 s is not measured.
6. **The dose size is checked** against the calibration before the first reward and on every status line.
7. **The sync box's manual button.** Today a press gives one dose, during a pause too, or later if the juicer is
   not armed. Decided, not built:
   - it will work only while the juicer's light has been on for at least 0.2 s. **It will still give its doses
     when the task computer has paused rewards but the juicer is armed;** the owner decided this on 2026-12-23
     ("Yes, keep it working"). Staff are responsible for the animal's limit when they press it;
   - **one press will give 4 doses as shipped, 1 to 8 by a dial:** about 200 µL at one turn, 800 µL at four,
     about 1.6 mL at the largest setting;
   - **until the sync box reports these doses, they are missing from the animal's total and staff must add
     them.** Once reported and seen on the light, they count toward the upper limit;
   - a press can give fewer doses than the dial says, unseen, when it falls inside a reward signal from the
     task computer.
8. **A power dip at the sync box** can give one extra reward. That is today's limit; the lockout is decided, not
   built.
9. **"Within about 0.15 s"** is the time to the sync box. The time on to the task computer is not measured.
10. **The kiosk gives one reward at a time,** so at most that reward's doses are left waiting or go unrecorded,
    not 15 rewards. It stops at `T_fault`. A session reset does not wipe its count, and a restarted bridge
    waits for 0.35 s of light. The rows for a pulled witness fiber, an uncapped witness receiver and a
    stuck witness light say so.
11. **Four things are added to "What is not measured yet":** the time off that empties the juicer, a receiver
    without power, a power dip during a command, and the sync box's delay.
12. **What ends a pause.** "Armed" alone does not end one caused by a reward never seen, a
    count of rewards seen that does not match the count sent, or a dropped request: staff check and say so.
    The same holds after the sync box restarts or one of its reports is missing. While paused, the task
    computer's timer stops.
13. **A dropped request counts as uncertain,** never as "not given".
14. **There are now two new ways to give an unearned reward,** not one: light into an open reward port, and a
    power dip at the sync box.
15. **Both peer teams have changed their pull-up resistors** to values that meet the rule. Neither board is built.
16. **Matching counts do not prove that nothing went wrong:** one reward lost and one extra cancel out. The sync
    box is to report both counts and every reward it writes off.
