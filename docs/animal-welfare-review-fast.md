# Welfare review of the fast reward pump: DRAFT

> **NOT SIGNED. A draft for the owner, Jake Westerberg, written 2026-12-24.** Nothing here is approved unless
> it stands under "What the owner has decided", with the owner's own words.
>
> The pump exists **on paper only**. Nothing has been built or measured. **It may not be used with an animal** until it
> is built, tested and weighed, and this review is finished and signed.
>
> The signed review of the slow pump, [`fiber-welfare-review.md`](fiber-welfare-review.md), is unchanged and **doesn't cover this pump**.
> Technical source: [the specification](superpowers/specs/2026-12-24-wl-xreward-fast-design.md), section numbers in brackets.

## What changes, in plain words

- A new, stronger pump gives 1 mL in about 0.92 s. The slow pump needs about 7 s [calculated: 20 doses at 2.88 a second].
- The smallest reward becomes about 0.065 mL instead of 0.05 mL. Larger rewards are made of many such doses, run together.
- The pump itself stops at 20 mL in any 60 s. The slow pump has no such count, but its highest rate is 2.88 doses a second, so it can't give more than about 8.6 mL in a minute [calculated]. **By mistake, the fast pump can give more than twice as much.**
- **It locks only when the animal may have had too much juice.** After any other fault it alerts and tries again by itself. The owner's rule for this, typed: "I don't want to encounter a safety check that causes the device to be useless".
- **Fewer parts guard the motor:** both of its chips must agree before it turns, but nothing else in the hardware stops a pump that runs on. (A fuse in each motor phase stops a dangerous current, not a pump that turns.)
- It makes a tone while it pumps, for the staff at the box.

## The amounts

All volumes are calculated from the maker's figure for the pump head. **None has been weighed.**

| | The owner's limit | What the pump gives until it is weighed | After weighing (expected) |
|---|---|---|---|
| One dose, the smallest reward | - | about 0.065 mL | the weighed value |
| Largest single reward | 10 mL | 137 doses, about 8.9 mL | 153 doses |
| Any 60 seconds | 20 mL | 275 doses, about 17.9 mL | 306 doses |
| One press of PRIME or PURGE | what 5 m of 2 mm tube hold: 15.7 mL | 216 quarter turns, about 14 mL, 13.0 s | 240 quarter turns, about 15.7 mL, 14.4 s |

- **Every pump is weighed with water once, before the first animal:** rewards of 1, 2, 3, 15 and 137 doses (1.1). Raising the counts to the limits rests on it.
- **At a tube change nothing is weighed, it is only looked at.** This is our reading of the owner's "Visual inspection only", not the owner's own words.
- The limit per minute is kept by the pump's own logic. **A named person can change the limits from Xcon,** by entering a value and confirming it. A fixed upper bound stays in the pump: 330 doses a minute, about 24 mL at the largest likely dose. **The limit per reward is kept by the program that sends the reward,** not by the pump.
- **In one minute slightly more than 20 mL can come: up to about 21 mL after the weighing** [calculated]. The pump counts a dose when it accepts it, and up to 15 accepted doses, about 1 mL, can still be waiting. Until the weighing it is about 19 mL. Rare; accepted by the owner.
- **There is no daily or session limit in the pump,** by the owner's decision. **Anything that asks steadily for less than 20 mL a minute isn't stopped by the pump.** In ten minutes that could be almost 200 mL. The owner wants Xcon, the program that runs the sessions, to add up the juice per animal and day and to **warn only** (see "What Xcon is to do"). **So against a total that slowly gets too high there is one protection: the warning, and a person who reacts. Nothing stops by itself.**
- **One press of PRIME fills 5 m of 2 mm tube exactly, with nothing in reserve.** Until the weighing it doesn't quite fill it. A longer or wider line needs a second press. The tube chosen for the pump has a 2.4 mm bore: 5 m of it hold 22.6 mL, so two presses.
- PRIME and PURGE are for filling and emptying the tube. **Never with an animal at the spout.** What they pump isn't held by the minute limit. It is counted apart from the rewards (`staff`), so it never appears as juice the animal earned.

## What the animal experiences

| What happens | What the animal experiences | Why |
|---|---|---|
| A normal small reward | About 0.065 mL, all at once | One quarter turn of the pump |
| A normal 1 mL reward | A steady stream for just under a second, **about seven times faster than the slow pump in continuous use** | 1.05 mL/s against 0.144 mL/s [calculated]. Against the slow pump's flow inside one dose, 0.17 mL/s, it is about six times |
| A 10 mL reward | A stream for almost 10 s, with a pause of about 0.05 s each second | The motor rests after every 16 doses |
| **Juice comes faster than the animal swallows** | **Spilling, or choking** | Not known until it is watched. Nothing in the pump can see it. **Full speed from the first session, and a person watching in each animal's first session only** (the owner). A problem that begins later could be missed |
| A request is seen twice | One extra dose, about 0.065 mL | One pulse is one dose; a doubled pulse is two |
| The program repeats itself by mistake | **Up to 20 mL within a minute,** then nothing | The pump's limit acts, then it locks |
| **The reward line sticks on, or pulses go on,** with nobody asking: a fault at the kiosk, a loose plug, a dead task program, or an output of the sync box that fails on | **Sticks on:** one dose, then nothing. Sticks again and again: about 3 doses, 0.2 mL, then the pump locks. **Pulses that go on, below 20 mL a minute: juice until a person stops it** | The pump can't tell such pulses from real requests, and the owner wants no limit on a longer-term total in it (2026-12-24). **A person or the task software has to notice it.** How to stop it: "For staff" below |
| **Another fault inside the sync box** (chair rig) | At most 8 doses, about 0.5 mL, per press of its reward button; up to 8 more with each further press | The sync box gets a stop of its own that counts the pulses. Its project reports it as reviewed and as approved by the owner there; simulated with about 69,000 pairs of failures, **not built.** It can't stop an output that fails on: the row above |
| **The supply cuts out in the middle of doses,** for example a loose battery contact | The dose under way may be missing and counts as given. The pump tries again after 5, 10, 20, 40, then every 60 s | An alert, no lock (the owner) |
| **One dose is missing** (the motor didn't arrive) | That dose is lost, or partly given. The reward ends there. No juice for about 5 s, then the pump is ready again. **The missing dose is not given later** | An alert, and a new try by itself; the dose is recorded as "unknown" and counts as given in the daily juice. The animal may have had slightly less |
| The kiosk counts too few on a healthy pump: it answered late, or saw a false flash or a flicker of the pump's light | The reward ends early, 1 or 2 doses more than it counted were given | The pump's own totals show the true amount. In simulation after late answers, after a false flash or flicker of the pump's light, or with a pump setting that isn't allowed |
| **Dose after dose is missing** (a jam, a weak battery) | **Little or no juice, for as long as nobody comes.** The pump goes on trying, in the end once a minute, without locking | **Each missing dose counts as given, also toward the daily minimum: about 4 mL an hour that the animal didn't get** [simulated]. See the next section |
| An extra dose, the minute limit, or a stuck reward line | **No juice until a person holds CLEAR for 2 s, then lets go,** or unlocks from Xcon (agreed on paper, not built). Switching off and on doesn't help | The pump locks, so a fault can't give too much unseen |
| **A self-test, the encoder or the memory fails** | No juice until the test passes, or until a named person lets the pump **run anyway,** for up to 12 hours. **Three failures can't be passed over, and need a repair if they don't go away by themselves:** a motor that can't be switched off safely, a short circuit in the motor's supply, and dose logic that has stopped, never gets ready or runs far wrong. A wrong temperature reading only warns. **These readings of current and supplies stop the pump,** and the same rule holds: a supply of the chips (9, 5 or 3.3 V) out of its range; more than 6 A in one phase; more current than the motor's phases show; more than 10 A in the motor's supply just after it is switched on; a motor supply that falls too fast or too slowly after it is switched off, or doesn't come up. Any other wrong current reading only warns | The pump tests again by itself, at growing intervals. The limit per minute stays on. See "Run anyway" |
| **The supply of the pump's fiber ports fails or sags** (new) | No juice while it is gone, too low or far too high. When it is in order, the pump gets ready again by itself after about 5 s, or later each time if doses are cut off again and again, up to 60 s. A dose that was turning counts as given, and the rest of that reward is lost. **Left: doses that nobody asked for, if the reward receiver reads false light while that supply hangs just below its range** (between about 4.4 and 4.75 V), **falls slowly through that range, dips for less than about 1 ms, or has been back for more than 0.05 s.** One such light gives one dose, about 0.065 mL. If it flickers, or the supply dips again and again, dose after dose, up to about 20 mL within a minute; then the pump locks. **Below that limit nothing locks, and the doses go on until somebody stops them.** **False light that lasts can also lock the pump until a person unlocks it:** 2 s on the stop fiber, or 1 s on the reward fiber three times within 10 minutes | The pump reads that supply. If it is clearly too low but not gone, the pump goes dark before a false light can become a dose [calculated, not built]. If it reads as gone, the pump only warns, because then the reading alone may be broken. **A bad joint at the reading can stop a healthy pump** until a person lets it run anyway; while it runs anyway, this protection is off. **What the receivers really read is measured before any animal. If they read false light where the pump can't notice it, no animal gets juice from the pump before that is cured** |
| **The pump doesn't hear requests:** one bad joint or part inside it (new) | **No juice, although the pump looks ready.** After three requests it warns (`input`). **But if its reward receiver itself, or the line right behind it, is broken, the pump doesn't notice and gives no warning. Only the sender's count shows it:** the kiosk alerts after a short reward; for the chair rig Xcon alerts after three requests in a row without a dose: agreed on paper, not built. Whether the rewards then stop too is still for the owner. **A bad joint can also give one dose that nobody asked for,** about 0.065 mL; then the pump locks (`extra`) until a person unlocks it. **If both resistors that hold the request line break, two faults at once,** doses can come that nobody asked for, up to 20 mL within a minute, then the pump locks. Below that limit nothing locks, and the doses go on until somebody stops them | It can't cure this. It goes on, because the warning could be wrong. **Use the slow pump and have this one repaired** |
| **The reward fiber and the stop fiber are swapped** (their plugs fit both ports) (new) | **No juice from requests, although the pump looks ready. A stop from Xcon then gives one dose instead of stopping,** about 0.065 mL; repeated stops at most about 0.2 mL; the pump then usually locks. **PRIME and PURGE don't stop** | The pump can't tell the two fibers apart. **So Xcon and the kiosk first send a test message and see that the pump has counted it,** in each session and after any plug was pulled. If it isn't counted, no juice is given until a named person has looked at the fibers and chooses to go on for that session. An alert then stands: the pump can't be stopped from Xcon, only at the box. Agreed on paper, not built. What a kiosk with nobody near does is open. The ports have their names beside them, and the stop fiber has a coloured sleeve |
| **The sync box's reward fiber is in the stop port** (new) | **No juice, although the pump looks ready.** If that fiber's light sticks on, the pump locks after 2 s as if somebody had stopped it (`stop`) | The pump can't tell the two fibers apart. **For staff, if the pump says `stop` and nobody stopped it:** look which fiber is in the stop port, and whether its sender is stuck |
| **The pump is ready, but its light can't be seen** (a broken light fiber, plug or lamp). **Decided by the owner on 2026-12-25; agreed on paper with Xcon's project and the sync box's. The kiosk needs a new kind of request for it, whose design the owner sees first** | **Juice goes on, one reward at a time,** and an alert stands. What the animal got is known from the pump's own count. Lost: the exact time of each dose, and one of two confirmations. Not while the pump runs anyway with a failed encoder: then nothing confirms a dose. **Until Xcon and the kiosk can do this, they stop and alert: no juice until a person comes. The reward button on the sync box doesn't work until the light is seen again** | The pump works, and its limits and locks don't need the light. It can't notice this fault itself; the program that asks for the juice has to |
| Power fails, then returns | **No wait:** the pump is ready again after about 5 s. What it gave in the last minute still counts, so the limit per minute holds, also with several power cuts [simulated, not built] | The dose that was turning may be lost, or given and not counted; it counts as given |
| Same, and the minute was nearly used up | The pump gives what is left, then nothing until at most about 65 s after the power returned. It gets ready by itself, **if no request comes for 1 s** | It can't know how long the power was off, so it takes the strictest case |
| **After a power cut or a stop, a program keeps asking without a pause of 1 s** | **No juice for as long as it asks.** The pump doesn't lock, so there is no lock to alert to. Xcon is asked for an alert here too | The pump waits for a quiet request line before it starts |
| A program or a person stops the reward | Up to 2 doses (about 0.13 mL) may still come, then nothing | At most 2 doses are under way |
| The pump gets ready | At most about 0.003 mL at the spout | The motor finds its position |
| **The motor makes small movements that nobody asked for** | Up to about 0.4 mL an hour, a little at a time | Below one dose in 10 minutes the pump only warns; from one dose on it locks |
| PRIME button or its wire is stuck, and stays so; **also if a battery or motor wire touches it, because that can burn a small part to a short** | About 14 to 16 mL, once | The pump stops after its fixed count. 30 s later it ignores the button and gets ready again, with a warning |
| **PRIME's wire is broken so that it makes and breaks** (one fault) | **Up to two fills, about 28 mL (31 after the weighing), at up to 60 mL a minute.** At the next contact PRIME and PURGE stop working until CLEAR; rewards go on. The same after four fills within an hour and six within 4 hours, so **never more than 56 mL in any hour and 85 mL in any 4 hours (63 and 94 after the weighing).** **A wire that makes contact only rarely isn't caught: about 21 mL an hour (23.5),** without end. An animal may be at the spout, because nobody pressed | A press counts only after the button was released for 1 s without a break. So a wire that flickers gives nothing, but one that opens for a second or more each time does [simulated]. What PRIME gives isn't held by the limit per minute, but by the owner's rules: CLEAR before a third fill within 10 minutes, a fifth within an hour, a seventh within 4 hours |
| **The power button's wire touches the wire of PRIME, PURGE or CLEAR** (new) | **PRIME: about 14 to 16 mL, once for each time somebody switches the power button off and on again,** or when the wires first touch. Not more than the rules in the row above allow. **PURGE: the same, but the pump runs backwards.** **CLEAR: switching the button on for 2 to 10 s and off again can clear a lock,** so the pump gives juice again although nobody has looked at the animal | The pump can't be switched off then, and its power button also works as that other button. **Take the packs off their plates.** At the build the two cables are laid apart |
| Same, and the pump's counter fails too | About 16 mL, once | The second chip counts the turns as well. Two faults at once |
| **Same, and the second chip fails too** | **Juice until somebody switches off or the bottle is empty** | Three faults at once. Until the owner's last decision a separate timer ended it after about 30 mL. No animal may be at the spout when staff press PRIME; with a broken wire nobody has pressed |
| **Both chips fail in the wrong way:** the one that turns the pump, and the one that watches it | **About 65 mL a minute, until somebody switches off or the bottle is empty** | Nothing else stops the motor. **A risk the owner accepted against the recommendation.** With a separate timer it would have been about 2.5 mL, once |
| **The tone or the pump can be heard in the booth** | A sound at every reward, which the animal may learn | See "The sound" |

## When doses are missing: what the record hides

**Two answers of the owner work together here.** The pump keeps trying after every missing dose. And a dose with an unknown result counts as given, also toward the daily minimum.

- **So an animal can look as if it had its juice when it had little.** If every dose misses, the pump tries about 64 times in the first hour and 60 times in each hour after it: **about 4 mL an hour are booked that the animal didn't get** [simulated; 4.6 mL at the largest likely dose]. Over a session of three hours that is about 12 mL.
- **The alert is the protection.** It begins with the first missing dose and stands until 100 doses in a row have come. It never goes quiet in between.
- `given` and `unknown` are always shown apart. **Whoever checks the daily minimum should look at `given` alone, when the alert has stood that day.** This is our advice, not the owner's decision.
- At the kiosk Xcon's program waits as well, side by side with the pump, so the figure doesn't double. After three short rewards in a row it gives no more until a named person presses "Pump checked" (the owner, as Xcon's project reports). **At the chair rig nothing like that is decided.**

## Run anyway

The owner's choice: after a failed self-test, sensor or memory **a named person can let the pump run for up to 12 hours,** at the box or in Xcon. The limit per minute stays on, and it is recorded.

- **At the box:** hold CLEAR three times in a row, 2 s each; the next press must begin within 2 s after letting go. The pump needs about 5 s to show whether one CLEAR has helped, so somebody who waits for that and presses again doesn't start it. A broken wire could, by chance. **The box can't record a name,** only that it happened there; Xcon is asked to find out who it was.
- **The 12 hours count only while the pump has power.** A power cut doesn't start them afresh; only a new yes by a named person does, and then for all failed tests together. But if the pump is switched off in between, they last longer by the clock on the wall, even for days. So Xcon is asked to end it after 12 hours by its own clock.
- **If the encoder is what failed, the pump can't see whether it turns at all.** If the shaft is blocked as well, **the animal gets no juice, but every dose is booked as "unknown", counts as given and fills the daily minimum. It can look met for up to 12 hours.** **The owner accepts this: "Count them, but mark them".** Xcon is to warn before the confirmation and to mark the time as unproven. So look at the spout, and see juice come, when you choose this and again during the session. For the daily minimum look at `given` alone.
- **Too much juice in that state:** the second chip counts the steps that the first one gives the motor. If the pump turns with nobody asking, or a dose is too long or doesn't end, it locks after about 0.04 mL at most, once [simulated]. **In one rare fault of the first chip it takes up to about 0.07 mL,** about one dose, once [simulated]. **What it can't see:** a missing turn (above), and about 0.003 mL in 10 minutes. **If that count has failed as well,** the pump warns at the next dose (`watch`) and goes on. Then doses up to a quarter too large, and single doses up to about twice the size, would go unseen. That takes three faults at once.
- If the memory is what failed, a lock is forgotten when the power goes, and each start begins with a minute without juice.
- It never lets the pump pass a lock. **It passes over readings, never over the guards that end a movement.**
- It stands for its hours even if the test passes in between, so that a fault that comes and goes doesn't stop the pump again.
- **A short circuit in the motor's supply can't be run anyway.** The pump tells it from a wrong current reading by how fast that supply falls when it is switched off. **Left, two faults at once:** if the current reading is broken and run anyway, and that supply then gets a partial short, a part in the box can heat with about 90 to 260 W. **A new check in software compares the battery voltage with itself and should end a sudden short of this size, but only once the motor has rested for about 5 s in all.** Until then it heats on. In the simulation that was about 5 s with single doses, up to 22 s with long rewards, and up to 35 s with PRIME and PURGE one after the other [assumed noise and motor power, not measured]. **If long rewards, PRIME and PURGE follow each other without a rest, it can be about a minute and a quarter** [calculated]. **If the short cuts off one of two batteries,** a test that the pump makes by itself finds it: within 78 s in the simulation, by calculation within about two minutes. **What the check doesn't find:** a small short, one that grows slowly, one that comes just after a change of battery or after a test, or any short while a battery's contact is loose. **Those heat on until the pump's regular test, at most about 12 minutes.** A fire can't be excluded. The amount of juice doesn't change. While the pump runs anyway with a wrong current reading, it is dark for about 5 s for this test, at most every 10 minutes, and also after a battery was taken off or put on. It waits for a pause, but no longer than about two minutes. **But if the reading is far too high, or the new check sees a short, the test comes at once and can cut off a reward; the rest of that reward is lost.** The dose that was cut counts as given, although the animal may not have got it. If the new check was wrong, it keeps still for 60 s; then it can come again. **With a broken current reading and a battery contact that never rests, two faults at once, running anyway gives no juice** until the contact is repaired or the pump runs on the other battery alone.

## For staff: juice that nobody asked for

**When:** the reward line stays on, or pulses go on. The sync box's own stop, once built, ends most such faults, but not all: not an output that fails on, nor a fault after it, nor one at the kiosk or in the task program. These steps end them. **The order matters.**

1. **Switch the pump off** at its front. That stops the doses. **If it doesn't go off, take the battery packs off their plates.**
2. **Unplug the reward fiber and put the cap on the pump's open port, BEFORE you switch it on again.** The cap is kept at the box. It stops the task's rewards too.
3. **Don't press the reward button on that sync box,** also not while the pump is off or dark.
4. **Take the box out of use** until it is repaired.

**Why step 1 has a second half:** the power switch itself can fail. Then the button does nothing.

**Why step 2:** the fault is still there, and juice could start again about 5 s after switching on. **An open port can take room light for a request;** hence the cap.

**Why step 3:** a press while the pump is off or still dark can start the juice again. The fault stays in the box in any case. The steps have been simulated by the sync box's project, not measured.

Unplugging that fiber alone also stops it, but the doses already accepted still come: up to 16, about 1 mL. **If juice comes on with that fiber unplugged, the pump itself is broken: only step 1 helps.**

**After a lock:** find the cause first, then hold CLEAR for 2 s, then let go. Held for more than 10 s it does nothing: press again. If no light comes, wait at least 5 s before the next press. After the minute limit, wait a minute as well: clearing doesn't empty the count, and the next request could lock the pump again.
- **After `stuck`** (the reward line stuck three times): do the four steps above first. If the fault is still there, each unlock lets about 3 more doses through.

**After an alert about missing doses:** look at the animal, the spout, the tube, the plugs and the packs. The pump goes on trying meanwhile. The animal may have had much less than recorded.

**Changing the only pack:** switch the pump off first, change the pack, switch it on again. With both packs on, one can be changed while the pump runs.

**The pump is dark and sends nothing, but it is switched on and has its packs:** take the animal away from the spout, then press PRIME. If the pump turns, only its fiber ports have failed. If it doesn't turn, that proves nothing: it may also be locked, or waiting for CLEAR, or the supply of its fiber ports is too low or far too high; then it stays dark on purpose. It can't report the failure while its ports are dead; the alert comes from Xcon (agreed, not built), because the line is silent. Once the ports work again, the pump says so (`ports`). No juice comes on request, and the stop from Xcon doesn't work either. Use the slow pump and have it repaired.

**After `input`, or if the pump says ready, gives no warning and no juice comes on request:** the pump doesn't hear requests, so the animal gets no juice from it. Check the reward fiber first. Use the slow pump and have this one repaired.

**After `switch`:** a part in the pump gets hot. Switch the pump off after the session and have it repaired; if the box is hot, switch it off at once.

**After `short` or `logic`:** the pump tries again by itself. If the word still stands after two minutes, or comes back, switch the pump off and have it repaired; use the slow pump meanwhile. **After `button`:** PRIME or PURGE is stuck, or the PURGE that stays in is still in. Press it out; if that doesn't help, switch off before an animal is at the spout.

**A third fill within 10 minutes needs CLEAR, and so does a fifth within an hour and a seventh within 4 hours.** A purge counts as a fill.
- **Press PRIME or PURGE first and wait for the warning `fill`. Then hold CLEAR for 2 s, let go, and press again.** Not CLEAR first: without `fill` it ends "run anyway", if that is on. With `fill` it does only this.
- That press may give the rest that is left, or nothing. Until CLEAR both buttons do nothing; rewards go on.
- **Four animals one after the other,** each with a fill and a purge, need one CLEAR more. So does a tube change if every fill takes two presses, as with a 5 m line of 2.4 mm bore. A single tube change, or three animals, need none.
- The count goes down by itself with time. Time with the pump switched off doesn't count.

**After any PRIME that nobody pressed,** or `fill` when nobody filled a tube: switch the pump off at once, and don't use it until the wire is repaired. A wire that flickers all the time also stops CLEAR from working.

**At every change of the pump tube:** take it only from the lab's stock, which holds this one type: Pumpsil 913.A024.016, bore 2.4 mm, wall 1.6 mm. Check the size printed on it. If it can't be read or is another, don't fit it. Then look for wear, leaks and air, and see that juice comes at the spout.

**Unlocking from Xcon, once that exists:** find out why the pump locked. Look at the animal and the juicer, in person or on camera, and confirm it with your name. On a rig without a camera, someone has to go and look. After the minute limit or an extra dose, think of the animal first: it may have had too much.

*Planned, not built:* a stop from Xcon on a fiber of its own, which also locks the pump if held for 2 s, and a stop inside the sync box (at most 8 doses per press). The owner said yes to both in the sync box's project, as that project reports; to be confirmed with the owner. **The four steps above stay also when both are built.**

## What the pump can't see

In these cases the record says "given", and **only looking shows the truth.**

| Fault | What the animal gets |
|---|---|
| **The drive tongue in the pump head breaks** | Too little, or nothing |
| **The wrong tube is fitted.** Right is a 2.4 mm bore | Bore 3.2 mm: 1.6 times the recorded amount. Bore 1.6 mm: about half |
| **The tube bursts or comes off** | Nothing. If the bottle stands higher than the spout, juice may run by itself |
| Empty bottle or air in the tube | Too little, or nothing |

**The owner chose:** "Visual inspection only. Weigh sensor as a revision down the road". The recommendation was to weigh at every tube change and to fit sensors. A weight sensor may come with a later version; nothing is designed for it now.

| Looking can find | Looking can't find |
|---|---|
| The size printed on the tube (if it is printed, see below), and its bore | A wrong tube, if nobody checks the size |
| Wear, cracks, a loose end, a leak | A dose that is somewhat too small or too large |
| Air in the tube, the level in the bottle | Anything that happens between two looks |
| Whether juice comes at the spout | How much comes |

**What follows from this:**
- **A broken tongue isn't found by weighing any more.** It shows only when somebody sees that no juice comes. Until then the record says the animal got it.
- **A tube with the wrong bore isn't found by weighing any more.** With 3.2 mm instead of 2.4 mm every limit above is up to 1.6 times too high, for as long as nobody notices: 32 mL a minute instead of 20. (With a wrong limit entered from Xcon as well: about 38 mL.) The owner accepts this, with one protection: **the lab stocks only the right pump tube, and staff check the size printed on it at every change.**
- **Not verified: that the size is printed on this tube.** None of our sources says so. It is looked at when the first tube arrives. If it isn't there, staff need another sure sign, such as the label on the bag or the outside diameter: 5.6 mm for the right tube, 6.4 mm for a 3.2 mm bore with the same wall [calculated].

## The sound

- **The tone comes from a small speaker at the box, only while the motor turns.** It is meant for staff. It has a volume knob that goes down to silent.
- At full volume it is about 53 dB at 1 m [calculated]. If one small part breaks, about 56 dB, and the knob hardly turns it down. Through the wall of a sound booth about 8 dB would be left, through an ordinary wall or door about 28 dB [assumed walls]. **Behind an ordinary door the animal would hear it.**
- The pump also makes a sound of its own at every reward, and no knob turns that down.
- **Either sound could become a cue the animal wasn't meant to have.**
- **Listening test before the first session (3.7):** a person with good hearing sits in the closed booth, with everything on as in a session. The knob goes up until they hear the tone, then back by a clear margin, and that position is marked as the highest allowed. They listen for the pump itself as well.
- **If the pump can be heard inside, the owner accepts it.** It is then noted as part of the setup. It could still tell the animal that a reward is coming, or disturb a hearing experiment.

## What Xcon is to do

Xcon is the program that runs the sessions. **This is what the owner wants from it.** Nothing here says that it exists or is agreed; that is for Xcon's project to say. The pump alone does none of it.

- **Daily juice:** it adds up the juice per animal and day and **warns** at the amount the owner sets for that animal. **It doesn't stop:** rewards go on past the amount until a person stops them. If nobody reacts, only the pump's limit of 20 mL a minute remains.
- **A dose with an unknown result counts as given** in that total, also toward the daily minimum.
- **Missing doses:** it alerts at the first one and keeps the alert standing until the pump says that doses come again. It shows given and unknown doses apart.
- **Doses cut off by the pump's own supply test** (only while it runs anyway with a broken current reading): after more than three within an hour it alerts and shows "up to N mL recorded today may not have been given". **It stops nothing.** The alert stays until a named person marks it as seen, and can come again. Agreed on paper with Xcon's project, for the kiosk too; not built.
- **Run anyway and new limits:** only a named person, who confirms a second time; both are recorded. It ends "run anyway" after 12 hours by its own clock. **With a failed encoder** it warns before the confirmation that the daily minimum can look met without any juice, and marks that time as unproven.
- **Limits put back at the box:** Xcon's project has agreed that it holds rewards while the pump's limits aren't those it last put in force. It tells staff both sets of values, and goes on once a named person accepts the pump's values or sends its own again. At the first contact a person confirms the values shown.
- **Locked pump, nobody near:** it alerts a named person, who looks at the animal and the pump within 30 minutes. If the session can't go on, staff give fluid another way that day.
- **Our proposal, not the owner's word; Xcon's project agrees to it:** the same alert if the pump sends nothing, or isn't ready for more than about 70 s for any reason, except after a stop that somebody made on purpose.
- **A switch that clears a lock,** besides the button at the box. The signal reaches the pump on a fiber of its own; agreed on paper with Xcon's project, not built (4.3.1). It must be a person's deliberate act; no fault and no program may clear a lock.
  - **Before it unlocks:** a person looks at the animal and the juicer, in person or on camera, and confirms it with their name. The name and the reason for the lock are recorded.
  - **It may clear every lock,** also after the minute limit or an extra dose. There is no exception any more.
  - Xcon never unlocks by itself, nor after a restart. One confirmation clears one lock, once.

## Better than the slow pump

- It counts the volume of the last minute and locks at the limit, instead of running on at its highest rate.
- After an extra dose the pump locks by itself. A power cut doesn't clear the lock, and it doesn't empty the count of the last minute.
- After a missing dose or a failed check the animal doesn't have to wait for a person: the pump tries again.
- The software that watches the pump can only stop it. It can't start a dose. After a power cut it also tells the pump how much the last minute held; without a valid number the pump gives nothing for a minute.
- The amount pumped by PRIME and PURGE is reported, apart from the rewards.

## Worse, or new

- **Juice comes much faster:** spilling and choking have to be watched for.
- **More can come by mistake:** up to 20 mL in a minute, against about 8.6 mL. And a steady fault below 20 mL a minute isn't stopped at all.
- The smallest reward is larger.
- **If both chips fail, nothing stops the motor** but the power switch: about 65 mL a minute.
- **Many missing doses look like juice in the daily total** (above).
- **With "run anyway" the pump can work with a broken sensor,** for 12 hours or, by the clock on the wall, longer.
- A wrong limit can be entered from another room, and at the box somebody can put the standard limits back, also over a lower limit set for a small animal. The pump warns then (`lost`) and shows the limits at once. Xcon is to hold rewards until a named person has settled it (agreed, not built). **Without Xcon a small animal's lower limit isn't safe against this.**
- **One broken PRIME wire can give up to two fills, about 30 mL, or a little again and again** (above).
- **After a lock an animal can be without juice until a person comes:** up to 30 minutes and more, once the alert exists; without it, longer.
- **A wrong tube, a broken tongue or an empty bottle can go unnoticed,** because nothing is weighed after the first time.
- A tone that the animal may hear.
- The head, the tube and the drive are new to the lab.

## Not measured yet

1. The dose by weight, alone and in long rewards.
2. How an animal takes juice at this speed.
3. The force the pump needs to start, also after a night with the tube clamped.
4. **The times of the light signal.** They are measured on the first real board, **before any animal**. The kiosk and the sync box count doses from them.
5. What is heard in the closed booth.
6. Electrical noise in the recordings. **The spout at the animal's mouth will be stainless steel, not plastic** (the owner on 2026-12-25, as the project that designs it, wl-xspectator, reports). It is a separate piece with a welfare point of its own. **Before any animal** its noise is measured with a dummy, the dose is weighed with the finished piece, and a qualified person judges the electrical safety, also the path through the juice to the grounded wall of the booth.
7. Whether every fault in section 8 of the specification really stops the pump.
8. **What the pump's light receivers read when their supply is gone, too low, or just back.** Light for 3 ms would be a dose that nobody asked for. Most important is the range just below the specified one, 4.4 to 4.75 V: there the pump can't notice it. **If they read false light there, without supply or just after its return, no animal gets juice from the pump before that is cured.**

## Before the first animal

- [ ] The pump is built, and every fault that can be provoked has been provoked.
- [ ] Doses weighed once for this pump with its tube; limits set from the weighing.
- [ ] What is looked at, how often and by whom is written down: size printed on the tube, bore, wear, air, bottle, juice at the spout.
- [ ] **Only the right pump tube is in the lab's stock** (bore 2.4 mm, wall 1.6 mm); every other size that fits the pump head is gone.
- [ ] The size is printed on the tube and can be read. If not, another sure sign is agreed and written down.
- [ ] Staff know: check the tube's size at every change.
- [ ] If the switch in Xcon is used: it asks whether the person has looked at the animal and the juicer, records the name and the lock's reason, and never unlocks by itself.
- [ ] It is written down who may choose "run anyway" and who may change the limits. "Run anyway" ends after 12 hours by the clock.
- [ ] "Run anyway" with the encoder unplugged: staff know that they must see juice at the spout themselves.
- [ ] **The check that shortens the heating** when "run anyway" is on with a broken current reading and the motor's supply gets a partial short: simulated on 2026-12-25; still to be built, and measured on the real pump together with what the simulation assumes: the noise, also while the motor turns; the power of a dose, of long rewards and of PRIME; the batteries' recovery. Tried with a battery taken off and put on, and with a loose contact. Written down: how long the heating lasts, date, name.
- [ ] **The alert about doses cut off by the supply test** was provoked and seen, with the amount it shows. Written down: place, date, name.
- [ ] **The alert "ready but dark"** was seen to work at every place where the pump is used, with the light fiber pulled out. Written down: place, date, name.
- [ ] **Wherever a stop fiber is used:** tried with swapped fibers: the alert comes, and staff know what to do. The names stand beside the ports, and the stop fiber has its sleeve at both ends. Written down: place, date, name.
- [ ] PRIME's cable has been pulled, bent and shaken with the pump on: no juice comes.
- [ ] The alert about missing doses has been provoked, and it stands until doses come again.
- [ ] Switching off works, and taking the packs off works too (at build and once a year).
- [ ] Xcon's daily total, its warning and its alert work, and the amount for this animal is entered.
- [ ] It is settled who gets the warning about the daily amount, and that they can stop the rewards.
- [ ] The person who answers the alert is named, and somebody stands in for them.
- [ ] Light times measured on the real board.
- [ ] **Both light receivers of this pump were measured with no light in the fiber,** cold and warm: without supply, at every 0.1 V up to 4.75 V, and for 1 s after the supply came back quickly and slowly. Between 0 and 0.6 V, between 4.4 and 4.75 V and after a return, neither read light for 1 ms or longer. If one did, it was cured and measured again. Written down: values, date, name.
- [ ] Listening test done; highest knob position marked.
- [ ] A person watches the animal at the spout through its first session, looks for spilling, coughing and choking, and can stop the pump at once. **Any coughing or choking stops the session.**
- [ ] Staff know: how to stop juice that nobody asked for (in this order: off at the front, or the packs off if it doesn't go off; unplug the reward fiber and cap the port before switching on; no press on that sync box's reward button, also not while the pump is off or dark; box out of use), CLEAR (hold for 2 s, then let go; before a further fill: press first, wait for `fill`, then CLEAR), what each lock and each alert means, and that a locked pump gives nothing.
- [ ] This review finished and signed.

## What the owner has decided

On 2026-12-24, unless another date stands with the answer. "Typed" are the owner's own words; "chosen" is the answer picked in a question dialog.

| Point | The owner's words | What was said with the question |
|---|---|---|
| A faster pump | Typed: "i want a faster pump, even if it requires a different board design. now is the time to get this right, not later." | - |
| This pump | Chosen: "Yes, Watson-Marlow only" | Nothing drawn or bought until seen |
| Limit per minute | Chosen: "20 mL a minute" | Up to 20 mL could come by mistake |
| Largest reward | Typed: "the limit should go up - 10 ml" | - |
| Clearing the limit | Chosen: "A person holds a button for 2 seconds (Recommended)" | - |
| Doses run together | Chosen: "Run on, stop as a setting (Recommended)" | - |
| No bench test before the board is designed | Chosen: "Skip the test and design the board" | This was not the recommended answer. If the pump, noise or motor circuit fails, the board has to be redone |
| Missing dose | Chosen: "Try once more, then lock (Recommended)". **Replaced the same day,** see "When the pump locks" | Ready again after about 5 s; a second one within 100 doses locks; the dose isn't given again |
| Speaker | Typed: "can we make it so that there is a volume controlled speaker to indicate when the juicer is on?" Chosen: "While juice is being pumped (Recommended)" and "Staff, at the box (Recommended)" | - |
| PRIME and PURGE, per press | Typed: "However much 5m of 2mm tubing is" | The fast pump gives the slow pump's 20 mL in about 18 s, so there is less time to notice a mistake; the buttons are never used with an animal at the spout. "2 mm" is read as the bore, 15.7 mL. **That reading isn't the owner's own word** |
| After the weighing | Chosen: "Raise the counts to your limits (Recommended)" | Until then the counts give about 9 and 18 mL. The owner sees the weighed figures first |
| Limit on a longer-term total | Chosen: "No, the minute limit is enough" | The recommended answer was to add one. If two particular circuits in the sync box fail together, one press keeps juice coming at about 13 mL a minute until a person stops it; the pump wouldn't notice. Stopping it then depends on a person or on the task software. This was a decision about the pump, not about the sync box. **Since then:** that fault belongs to an earlier design of the sync box, never built; the first one made gets a stop of its own |
| First word of the status line | Chosen: "Change it to XREWARD" | This is the easiest moment, because no pump has been built |
| How the first sessions start | Chosen: "Full speed from the start" | **Not the recommended answer** (small rewards first). Rewards of 1 mL and more from the first session, with a person watching at the spout; an animal could spill or choke |
| Clearing every lock with the button | Typed: "Or a switch in xcon" | The recommended answer was the button for every lock |
| 60 s wait after a power cut | Chosen: "No, start again at once" | **Not the recommended answer.** Told: in the worst case up to about twice the limit around a power cut. The design found since then keeps the 20 mL (5.3) |
| Faults the pump can't see | Typed: "Visual inspection only. Weigh sensor as a revision down the road" | **Not the recommended answer** (weighing at every tube change, and sensors). **Our reading, not the owner's words:** no weighing at a tube change, but the one weighing before the first animal stays. The owner has been told this reading. Not told with this question: the wide tube; asked again below |
| Total per animal and day | Chosen: "Warn only". **Final;** replaces "Xcon warns and stops (Recommended)" of the same day | **Not the recommended answer.** Rewards go on past the amount until a person stops them; if nobody reacts, only the 20 mL per minute limit remains |
| Locked, with nobody near | Chosen: "Alert, check in 30 min (Recommended)" | A named person looks at animal and juicer within 30 minutes; if the session can't go on, staff give fluid another way that day |
| A dose with an unknown result | Chosen: "Count it as given". Asked again the same day, chosen: "Count as given". **Final** | **Not the recommended answer** (toward every upper limit, never toward the daily minimum, shown apart). The animal may have had slightly less than recorded |
| Who watches | Chosen: "First session only" | **Not the recommended answer** (the first 3). Any coughing or choking stops the session; a later problem could be missed |
| Stuck PRIME and a failed counter | Chosen: "Accept 30 mL" | **Not the recommended answer.** Asked while a 25 s timer still ended it. The later decision "Drop the timer too" changes the case: about 16 mL with these two faults, without end if the second chip fails as well. **The owner hasn't been told this change yet** |
| The pump is heard in the booth | Chosen: "Accept the sound" | **Not the recommended answer.** Noted as part of the setup. The listening test stays |
| A wrong tube, checked only by eye | Chosen: "Eye check, one tube type (Recommended)" | A 3.2 mm tube instead of 2.4 mm gives up to 1.6 times the limits, about 16 mL per reward and 32 mL per minute, until someone notices. The lab stocks only the right pump tube, and staff check the size printed on it at every change. No weighing |
| Slightly more than 20 mL in a minute | Chosen: "Accept 21 mL" | **Not the recommended answer** (15 doses lower, exactly 20 mL). The count stays at the full limit; about 1 mL more can come within a minute in rare cases |
| Before unlocking from Xcon | Chosen: "In person or on camera (Recommended)". **Final;** replaces "Look on camera, confirm (Recommended)" of the same day | The person confirms with their name that they looked at the animal and the juicer, either there or on camera. This also works on a rig without a camera, if someone has gone to look |
| Which locks Xcon may clear | Chosen: "All from Xcon" | **Not the recommended answer** (only at the box after the minute limit or an extra dose). Told with one exception, a hardware cut-off; that no longer exists |
| The reward line sticks again and again | Chosen: "Yes, lock after the third (Recommended)" | A second rare double fault of the sync box gives one dose about every 5 s, up to about 44 mL an hour, with nobody pressing. The pump locks after the third time within 10 minutes that the reward line stays on for a second or longer. The fault then gives about 3 doses, 0.2 mL; a person is alerted; normal rewards never look like this. **Since then:** that fault belongs to an earlier design of the sync box, never built. The lock stays: it also covers the kiosk, a loose plug or a dead task program |
| The supply cuts out again and again | Chosen: "Yes, lock the second time (Recommended)". **Replaced the same day,** see "When the pump locks" | Every cut can swallow a dose that counts as given, so the animal could get less than recorded |
| **The principle for all safeguards** | Typed: "I want as many safeguards built into software, not hardware, as possible. I don't want to encounter a safety check that causes the device to be useless does that make sense?" | - |
| **When the pump locks** | Asked whether it should lock only when the animal may have had too much juice; typed: "See prev". Asked again what that meant, chosen: "Not useless: alert, keep trying (Recommended)" | The minute limit, a stuck reward line, extra movement of the pump and a deliberate stop still lock. A second missing dose and a second power loss only alert, and the pump tries again by itself. Up to about 4 mL an hour can be recorded that the animal didn't get. **Not said with the question:** that these doses also fill the daily minimum |
| **Run anyway** | Chosen: "Yes, up to 12 hours (Recommended)" | If a self-test, a sensor or the memory fails, a named person may choose it, at the box or in Xcon, for at most 12 hours at a time. The 20 mL per minute limit stays on, and the choice is recorded. **Not said:** with a failed encoder and a blocked shaft the daily minimum can look met for 12 hours without any juice; the box can't record the name; the pump counts the 12 hours only while it has power; with a failed encoder it can't see an extra turn |
| **Run anyway while `switch` stands** (2026-12-25) | Chosen: "Yes, with the warning (Recommended)" | `switch` warns that a power switch in the pump is half on and heats with 8 to 18 W. A person may still let the pump run anyway for another fault. More heat damage in the box is possible; the amount of juice doesn't change. The other choice was "No, repair it first" |
| **Limits from Xcon** | Chosen: "Yes, from Xcon (Recommended)" | A named person enters and then confirms the new value; a fixed upper bound stays in the pump. A wrong confirmed value could give up to about 24 mL a minute |
| **PRIME and PURGE again and again** | Chosen: "Yes, CLEAR after two (Recommended)" | Without it one broken wire could give up to about 47 mL a minute; with it at most two fills, about 30 mL. Staff who need a third fill within 10 minutes hold CLEAR first. Rewards keep working meanwhile. **Corrected since:** without the rule it is about 60, not 47. **Not said:** a slower wire isn't caught by this; next row |
| **PRIME and PURGE: slower wires** (2026-12-25) | Chosen: "Yes, add both (Recommended)" | CLEAR also after four runs within an hour or six within 4 hours. Without it a broken wire that presses more slowly could pump about 170 to 190 mL an hour; with it about 20. In the simulation such a wire was stopped after at most 95 mL. About one CLEAR more on busy days, mostly if the pump is switched off after each session. Rewards keep working. A software setting that can be changed later. **To be put right:** "at most 95 mL" holds for the regular wires tried. What always holds is at most 56 mL (63 after the weighing) in any hour and 85 (94) in any 4 hours; a patient wire can go on at about 21 mL an hour (23.5) without being caught |
| **The pump is ready, but its light can't be seen: may rewards go on?** (2026-12-25) | Chosen: "Yes, go on with an alert (Recommended)" | One reward at a time, counted by the pump itself. Lost: the exact time of each dose, and one of two confirmations. Not while the pump runs anyway with a failed encoder. Until Xcon and the kiosk have built it, they stop and alert |
| **Run anyway with a broken current reading** (2026-12-25) | Chosen: "Yes, and shorten the heating (Recommended)" | If the motor's supply then gets a partial short as well, a part in the box can heat with about 90 to 260 W until the pump tests again. A fire can't be excluded. A further check in software that should shorten the heating a lot is planned. **It still has to be simulated, and measured before the first animal** |
| **Publishing this draft** with its 12 new or changed points (2026-12-25) | Chosen: "Yes, publish it (Recommended)" | **Not a signature.** The draft stays unsigned |
| **Publishing six more changed points** (2026-12-25): what the check that shortens the heating finds and what it doesn't, the light that can't be seen, requests that aren't heard, one more condition before the first animal | Chosen: "Yes, publish it (Recommended)" | **Not a signature.** The draft stays unsigned. Simulated or agreed on paper only |
| **Publishing nine more changed points** (2026-12-26). **One corrects a sentence that was too kind:** how long a short circuit heats while the pump runs anyway with a broken current reading | Chosen: "Yes, publish it (Recommended)" | **Not a signature.** The draft stays unsigned. Simulated, calculated or agreed on paper only |
| **The colour of the sleeve on the stop fiber** (2026-12-26) | Chosen: "Lab magenta" | **Not the recommended answer** (red). The word STOP stands on it at both ends, so nobody depends on the colour |
| **Unknown doses while the encoder is run anyway** | Chosen: "Count them, but mark them" | **Not the recommended answer.** The daily minimum can look met without any juice for up to 12 hours. Xcon warns before the confirmation and marks the time as unproven |
| **Safeguards in hardware** | Chosen: "Drop the timer too" | **Not the recommended answer** (keep one timer). What stays: fuses, the motor's own current limit, both chips must agree, the power switch. Without the timer about 65 mL a minute could come if both chips fail, until someone switches off or the bottle is empty; with it about 2.5 mL once. **Not said:** without any hardware cut-off a shorted motor transistor can also heat the box. Three faults are needed for it (up to about 85 W). A fuse in each motor phase, one of the "fuses", was added since; below about 12.5 V of battery voltage it may not act |

**Answered in the sync box's project, as that project reports; to be confirmed with the owner before anything is ordered. The owner's exact words aren't here:**
- The stop from Xcon on its own fiber: yes, and a stop held for 2 s locks the pump.
- The sync box gets a stop of its own: at most 8 pulses, about 0.5 mL, per press of its button. Reviewed there; simulated, not built.
- The sync box's dose dial is **not** read back; the owner prefers to keep the spare fibers. Software compares each press with the number that staff enter.

**Decided by the owner on 2026-12-25 in Xcon's project, as that project reports, for the kiosk only:**
- After any short reward: an alert, then 60 s and until the pump is ready, then it goes on by itself.
- After three short rewards in a row, across all animals: no juice until a named person presses "Pump checked". Rewards given by hand count toward the three; one fully confirmed reward sets them back to 0.
- An alert only, when 5 of the last 20 rewards couldn't be confirmed.
- **Not decided for the chair rig.** There the pump goes on trying.

**Decided for the slow pump, and carried over by the design, not by the owner:** the PURGE button that stays in, "Add a button that stays in (Recommended)".

## Risks the owner has accepted against the recommendation

All these on 2026-12-24; the owner's words are in the table above. The answer of 2026-12-25 on PRIME and PURGE followed the recommendation, and so did number 13, of the same day.

1. Full speed from the first session: an animal could spill or choke.
2. A watcher in the first session only: a problem that begins later could be missed.
3. Looking only: a broken tongue, a wrong tube or an empty bottle can go unnoticed. With a wide tube every limit is up to 1.6 times too high: about 16 mL per reward and 32 mL a minute. The protection, as recommended: only one tube type in stock, and its size checked at every change.
4. No limit on a longer-term total in the pump: a steady fault below 20 mL a minute runs on until a person stops it. This covers the pump only. **The sync box gets a stop of its own (at most 8 doses per press), as its project reports; not built. It doesn't cover the kiosk, the task program, or an output that fails on.**
5. Up to about 30 mL once, if PRIME is stuck and the counter fails too. (In the present design about 16 mL; without end if the second chip fails as well.)
6. The pump's own sound in the booth: a possible cue.
7. A dose with an unknown result counts as given: the animal may have had slightly less.
8. Up to about 21 mL in one minute, in rare cases, instead of exactly 20.
9. Xcon only warns at the daily amount: if nobody reacts, the animal gets more than its amount. Together with number 4, **the warning and a person who reacts are the whole protection against a slow total that is too high.**
10. Every lock may be cleared from Xcon, also after the minute limit or an extra dose, when the animal may have had too much.
11. **No hardware timer: about 65 mL a minute if both chips fail, until somebody switches off or the bottle is empty.** Each chip has its own 3.3 V supply, so one failed regulator no longer takes both. A failure of the chips' common 5 V supply still might.
12. **With a failed encoder and "run anyway", unknown doses count toward the daily minimum:** it can look met for up to 12 hours although the animal got no juice. Xcon warns before the confirmation and marks the time as unproven.
13. **"Run anyway" with a broken current reading:** if the motor's supply then gets a partial short as well, a part in the box can heat with about 90 to 260 W until the motor has rested for about 5 s in all: up to 35 s in the longest case simulated, 78 s if the short cuts off one of two batteries; by calculation up to about a minute and a quarter, or about two minutes [not measured]. **If the check doesn't see it** (a small or slowly growing short, one just after a change of battery or after a test, or a loose battery contact), **it heats until the pump's regular test, at most about 12 minutes.** **A fire can't be excluded.** It takes two faults at once. The check that shortens the heating must be built and measured before the first animal.

The start without a wait after a power cut was also chosen against the recommendation. In the present design it doesn't raise the limit.

## Still open for the owner

1. **The amount of juice per day** for each animal at which Xcon warns.
2. **Who answers the alert,** and who stands in for them.
3. **To confirm:** the answers that the sync box's project reports (above).
4. **To be told, because it is worse than what was said with the questions:**
   - doses that were missing also fill the daily **minimum**, up to about 4 mL an hour;
   - the 12 hours of "run anyway" can last for days if the pump is switched off in between, unless Xcon ends them;
   - with a failed encoder and "run anyway", an extra turn is noticed only after about 0.04 mL, in one rare fault of the first chip after about 0.07 mL, one dose. **Better since 2026-12-25:** doses up to a quarter too large, and single doses up to about twice the size, go unseen only if the second chip's count of the motor steps has failed too;
   - a broken PRIME wire gives up to 60 mL a minute, not 47, until the two fills are used up; **a patient one isn't caught at all: about 21 mL an hour (23.5 after the weighing), at most 56 (63) in any hour and 85 (94) in any 4 hours.** "At most 95 mL" was too good;
   - small movements below one dose in 10 minutes only warn: up to about 0.4 mL an hour;
   - at the box somebody can put the standard limits back; without Xcon a small animal's lower limit isn't safe against that;
   - PRIME stuck and both counters failed no longer ends by itself;
   - a shorted motor transistor with two more faults can heat the box up to burning a part on the board; the new phase fuses end it within 50 s with a full battery (about 14.8 V and more), within 10 minutes above about 12.5 V, and perhaps never below that; no thermal switch is left. **A fire can't be excluded in that case.**
5. **Who may choose "run anyway" and who may change the limits.**
6. **When the kiosk may stop or unlock the pump,** and what it does if the test message isn't counted and nobody is near. The kiosk gets a sender: decided by the owner on 2026-12-26, as the kiosk's project reports; not built. Until it works Xcon can't stop PRIME, clear a lock, choose "run anyway" or change limits there.

## Signature

**Not signed.** To be filled in by the owner only, after the open points above are answered and the measurements are done.

| | |
|---|---|
| Name | |
| Date | |
| Text signed (commit) | |
