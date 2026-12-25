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
- It checks itself more often, and after most faults it stays off until a person comes.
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
- The limit per minute is kept by the pump's own logic. **The limit per reward is kept by the program that sends the reward,** not by the pump.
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
| **The sync box fails twice at once,** the fast kind: the circuit that counts the commands sent, and the timer that says "pump ready", which sticks at ready (chair rig) | One press of the reward button keeps juice coming, at most 13.6 mL a minute, **until a person stops it**. With another pair of failures up to about 9 mL a minute | It stays below 20 mL a minute, so the pump doesn't notice. The owner wants no limit on a longer-term total in the pump (2026-12-24). **A person or the task software has to notice it.** No software reports either failure today. How to stop it: next section. The sync box is to get a stop of its own (see "Still open"); not designed yet. Simulated by the sync box's project for 198 pairs of failures, corrected by its review, being repeated |
| **Same, the slow kind** (8 pairs of failures, only with this pump) | A dose about every 5 s **with nobody pressing,** then nothing: **about 3 doses, 0.2 mL, until the pump locks.** Without the lock it would be up to 44 mL an hour | The reward line sticks each time, and the third time within 10 minutes locks the pump (the owner). Simulated with our own rules; the sync box's project has yet to confirm one point |
| **The supply cuts out in the middle of doses,** for example a loose battery contact | At most 2 doses may be missing and count as given. **Then no juice until a person comes** | The second dose cut off within a minute locks the pump (the owner). A single power cut never locks. The pump can't know how long it was without power, so it counts only running time: two such cuts with a long time off between them can lock as well |
| **One dose is missing** (the motor didn't arrive) | That dose is lost, or partly given. The reward ends there. No juice for about 5 s, then the pump is ready again. **The missing dose is not given later** | One automatic retry; the dose is recorded as "unknown" and counts as given in the daily juice. The animal may have had slightly less |
| The kiosk counts too few on a healthy pump: it answered late, or saw a false flash or a flicker of the pump's light | The reward ends early, 1 or 2 doses more than it counted were given | The pump's own totals show the true amount. In simulation after late answers, after a false flash or flicker of the pump's light, or with a pump setting that isn't allowed |
| A second dose is missing within 100 doses | No juice until a person comes | The pump locks |
| An extra dose, the minute limit, or a failed self-check | **No juice until a person holds CLEAR for 2 s, then lets go.** Switching off and on doesn't help. The owner also wants a switch in Xcon; agreed on paper, not built | The pump locks, so a fault can't repeat unseen |
| Power fails, then returns | **No wait:** the pump is ready again after about 5 s. What it gave in the last minute still counts, so the limit per minute holds, also with several power cuts [simulated, not built] | The dose that was turning may be lost, or given and not counted; it counts as given |
| Same, and the minute was nearly used up | The pump gives what is left, then nothing until at most about 65 s after the power returned. It gets ready by itself, **if no request comes for 1 s** | It can't know how long the power was off, so it takes the strictest case |
| **After a power cut or a stop, a program keeps asking without a pause of 1 s** | **No juice for as long as it asks.** The pump doesn't lock, so there is no lock to alert to. Xcon is asked for an alert here too | The pump waits for a quiet request line before it starts |
| A program or a person stops the reward | Up to 2 doses (about 0.13 mL) may still come, then nothing | At most 2 doses are under way |
| The pump gets ready | At most about 0.003 mL at the spout | The motor finds its position |
| PRIME button or its wire is stuck | About 14 to 16 mL, once | The pump stops after its fixed count |
| Same, and the pump's counter fails too | Up to about 30 mL, once | A separate timer stops the motor after about 25 s. Two faults at once. Accepted by the owner, with the rule that no animal is ever at the spout |
| The pump's logic runs away and the chip that watches it has failed too | About 2.5 mL, once | A separate timer stops the motor after about 2.2 s. Two faults at once |
| **The tone or the pump can be heard in the booth** | A sound at every reward, which the animal may learn | See "The sound" |

## For staff: juice that nobody asked for

**The order matters.**

1. **Switch the pump off** at its front. That stops the doses.
2. **Unplug the reward fiber BEFORE you switch it on again.** It stops the task's rewards too.
3. **Don't press the reward button on that sync box,** also not while the pump is off or dark.
4. **Take the box out of use** until it is repaired.

**Why step 2:** the slow kind of the fault goes on after switching off and on; only unplugging ends it (or, now, the pump's own lock after about 3 doses). With other faults, such as a broken output stage in the sync box, juice could start again about 5 s after switching on.

**Why step 3:** switching off and on ends the fast kind only if nobody presses meanwhile. A press while the pump is off or still dark can start the juice again. In simulation of the held line below, a press shortly before its release did so in 42 of 198 cases. The faults stay in the box in any case (wl-sync, corrected by its own review of 2026-12-24, being repeated).

Unplugging that fiber alone also stops it, but the doses already accepted still come: up to 16, about 1 mL.

*Not approved yet:* the task computer could stop the fast kind by holding its reward line on, until a person has looked. **It works only if nobody presses the reward button meanwhile:** a press from about 1.6 s before the release on started the juice again in 42 of 198 cases. It doesn't end the slow kind, and it can't help if the sync box's output or power has failed. The third hold within 10 minutes locks the pump.

**After any lock:** find the cause first, then hold CLEAR for 2 s, then let go. Held for more than 10 s it does nothing: press again. After the minute limit, wait a minute as well: clearing doesn't empty the count, and the next request could lock the pump again.
- **After `stuck`** (the reward line stuck three times): do the four steps above first. If the fault is still there, each unlock lets about 3 more doses through.
- **After `cuts`** (the supply cut off two doses): check the plugs and the packs. The animal may have had up to 2 doses less than recorded.

**At every change of the pump tube:** take it only from the lab's stock, which holds this one type: Pumpsil 913.A024.016, bore 2.4 mm, wall 1.6 mm. Check the size printed on it. If it can't be read or is another, don't fit it. Then look for wear, leaks and air, and see that juice comes at the spout.

**Unlocking from Xcon, once that exists:** find out why the pump locked. Look at the animal and the juicer, in person or on camera, and confirm it with your name. On a rig without a camera, someone has to go and look. **After `trip`, the power must be off for 10 s at the box first.** After the minute limit or an extra dose, think of the animal first: it may have had too much.

*Planned, not built:* a stop from Xcon on a fiber of its own, which also locks the pump if held for 2 s, and a stop inside the sync box. The owner said yes to both in the sync box's project, as that project reports; to be confirmed with the owner. **Until both are built, the four steps above are what there is.**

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
- **A tube with the wrong bore isn't found by weighing any more.** With 3.2 mm instead of 2.4 mm every limit above is up to 1.6 times too high, for as long as nobody notices: 32 mL a minute instead of 20. The owner accepts this, with one protection: **the lab stocks only the right pump tube, and staff check the size printed on it at every change.**
- **Not verified: that the size is printed on this tube.** None of our sources says so. It is looked at when the first tube arrives. If it isn't there, staff need another sure sign, such as the label on the bag or the outside diameter: 5.6 mm for the right tube, 6.4 mm for a 3.2 mm bore with the same wall [calculated].

## The sound

- **The tone comes from a small speaker at the box, only while the motor turns.** It is meant for staff. It has a volume knob that goes down to silent.
- At full volume it is about 53 dB at 1 m [calculated]. Through the wall of a sound booth about 8 dB would be left, through an ordinary wall or door about 28 dB [assumed walls]. **Behind an ordinary door the animal would hear it.**
- The pump also makes a sound of its own at every reward, and no knob turns that down.
- **Either sound could become a cue the animal wasn't meant to have.**
- **Listening test before the first session (3.7):** a person with good hearing sits in the closed booth, with everything on as in a session. The knob goes up until they hear the tone, then back by a clear margin, and that position is marked as the highest allowed. They listen for the pump itself as well.
- **If the pump can be heard inside, the owner accepts it.** It is then noted as part of the setup. It could still tell the animal that a reward is coming, or disturb a hearing experiment.

## What Xcon is to do

Xcon is the program that runs the sessions. **This is what the owner wants from it.** Nothing here says that it exists or is agreed; that is for Xcon's project to say. The pump alone does none of it.

- **Daily juice:** it adds up the juice per animal and day and **warns** at the amount the owner sets for that animal. **It doesn't stop:** rewards go on past the amount until a person stops them. If nobody reacts, only the pump's limit of 20 mL a minute remains.
- **A dose with an unknown result counts as given** in that total, also toward the daily minimum.
- **Locked pump, nobody near:** it alerts a named person, who looks at the animal and the pump within 30 minutes. If the session can't go on, staff give fluid another way that day.
- **Our proposal, not the owner's word; Xcon's project agrees to it:** the same alert if the pump sends nothing, or isn't ready for more than about 70 s for any reason, except while someone holds it stopped on purpose.
- **A switch that clears a lock,** besides the button at the box. The signal reaches the pump on a fiber of its own; agreed on paper with Xcon's project, not built (4.3.1). It must be a person's deliberate act; no fault and no program may clear a lock.
  - **Before it unlocks:** a person looks at the animal and the juicer, in person or on camera, and confirms it with their name. The name and the reason for the lock are recorded.
  - **It may clear every lock,** also after the minute limit or an extra dose. Only after a hardware cut-off (`trip`) must the power be off at the box first. **One more exception, which the owner hasn't been told yet:** if the pump's memory or its random generator fails, the lock can only be cleared at the box.
  - Xcon never unlocks by itself, nor after a restart. One confirmation clears one lock, once.

## Better than the slow pump

- It counts the volume of the last minute and locks at the limit, instead of running on at its highest rate.
- After an extra dose or a failed check the pump locks by itself. A power cut doesn't clear the lock, and it doesn't empty the count of the last minute.
- The software that watches the pump can only stop it. It can't start a dose. After a power cut it also tells the pump how much the last minute held; without a valid number the pump gives nothing for a minute.
- The amount pumped by PRIME and PURGE is reported, apart from the rewards.

## Worse, or new

- **Juice comes much faster:** spilling and choking have to be watched for.
- **More can come by mistake:** up to 20 mL in a minute, against about 8.6 mL. And a steady fault below 20 mL a minute isn't stopped at all.
- The smallest reward is larger.
- **Two more locks** (the reward line stuck three times, two doses cut off by the supply): less juice by mistake, but also more ways for an animal to wait for a person.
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
6. Electrical noise in the recordings.
7. Whether every fault in section 8 of the specification really stops the pump.

## Before the first animal

- [ ] The pump is built, and every fault that can be provoked has been provoked.
- [ ] Doses weighed once for this pump with its tube; limits set from the weighing.
- [ ] What is looked at, how often and by whom is written down: size printed on the tube, bore, wear, air, bottle, juice at the spout.
- [ ] **Only the right pump tube is in the lab's stock** (bore 2.4 mm, wall 1.6 mm); every other size that fits the pump head is gone.
- [ ] The size is printed on the tube and can be read. If not, another sure sign is agreed and written down.
- [ ] Staff know: check the tube's size at every change.
- [ ] If the switch in Xcon is used: it asks whether the person has looked at the animal and the juicer, records the name and the lock's reason, and never unlocks by itself.
- [ ] Xcon's daily total, its warning and its alert work, and the amount for this animal is entered.
- [ ] It is settled who gets the warning about the daily amount, and that they can stop the rewards.
- [ ] The person who answers the alert is named, and somebody stands in for them.
- [ ] Light times measured on the real board.
- [ ] Listening test done; highest knob position marked.
- [ ] A person watches the animal at the spout through its first session, looks for spilling, coughing and choking, and can stop the pump at once. **Any coughing or choking stops the session.**
- [ ] Staff know: how to stop juice that nobody asked for (in this order: off at the front; unplug the reward fiber before switching on; no press on that sync box's reward button, also not while the pump is off or dark; box out of use), CLEAR (hold for 2 s, then let go), what each lock means, and that a locked pump gives nothing.
- [ ] This review finished and signed.

## What the owner has decided

All on 2026-12-24. "Typed" are the owner's own words; "chosen" is the answer picked in a question dialog.

| Point | The owner's words | What was said with the question |
|---|---|---|
| A faster pump | Typed: "i want a faster pump, even if it requires a different board design. now is the time to get this right, not later." | - |
| This pump | Chosen: "Yes, Watson-Marlow only" | Nothing drawn or bought until seen |
| Limit per minute | Chosen: "20 mL a minute" | Up to 20 mL could come by mistake |
| Largest reward | Typed: "the limit should go up - 10 ml" | - |
| Clearing the limit | Chosen: "A person holds a button for 2 seconds (Recommended)" | - |
| Doses run together | Chosen: "Run on, stop as a setting (Recommended)" | - |
| No bench test before the board is designed | Chosen: "Skip the test and design the board" | This was not the recommended answer. If the pump, noise or motor circuit fails, the board has to be redone |
| Missing dose | Chosen: "Try once more, then lock (Recommended)" | Ready again after about 5 s; a second one within 100 doses locks; the dose isn't given again |
| Speaker | Typed: "can we make it so that there is a volume controlled speaker to indicate when the juicer is on?" Chosen: "While juice is being pumped (Recommended)" and "Staff, at the box (Recommended)" | - |
| PRIME and PURGE, per press | Typed: "However much 5m of 2mm tubing is" | The fast pump gives the slow pump's 20 mL in about 18 s, so there is less time to notice a mistake; the buttons are never used with an animal at the spout. "2 mm" is read as the bore, 15.7 mL. **That reading isn't the owner's own word** |
| After the weighing | Chosen: "Raise the counts to your limits (Recommended)" | Until then the counts give about 9 and 18 mL. The owner sees the weighed figures first |
| Limit on a longer-term total | Chosen: "No, the minute limit is enough" | The recommended answer was to add one. If two particular circuits in the sync box fail together, one press keeps juice coming at about 13 mL a minute until a person stops it; the pump wouldn't notice. Stopping it then depends on a person or on the task software. This was a decision about the pump, not about the sync box |
| First word of the status line | Chosen: "Change it to XREWARD" | This is the easiest moment, because no pump has been built |
| How the first sessions start | Chosen: "Full speed from the start" | **Not the recommended answer** (small rewards first). Rewards of 1 mL and more from the first session, with a person watching at the spout; an animal could spill or choke |
| Clearing every lock with the button | Typed: "Or a switch in xcon" | The recommended answer was the button for every lock |
| 60 s wait after a power cut | Chosen: "No, start again at once" | **Not the recommended answer.** Told: in the worst case up to about twice the limit around a power cut. The design found since then keeps the 20 mL (5.3) |
| Faults the pump can't see | Typed: "Visual inspection only. Weigh sensor as a revision down the road" | **Not the recommended answer** (weighing at every tube change, and sensors). **Our reading, not the owner's words:** no weighing at a tube change, but the one weighing before the first animal stays. The owner has been told this reading. Not told with this question: the wide tube; asked again below |
| Total per animal and day | Chosen: "Warn only". **Final;** replaces "Xcon warns and stops (Recommended)" of the same day | **Not the recommended answer.** Rewards go on past the amount until a person stops them; if nobody reacts, only the 20 mL per minute limit remains |
| Locked, with nobody near | Chosen: "Alert, check in 30 min (Recommended)" | A named person looks at animal and juicer within 30 minutes; if the session can't go on, staff give fluid another way that day |
| A dose with an unknown result | Chosen: "Count it as given". Asked again the same day, chosen: "Count as given". **Final** | **Not the recommended answer** (toward every upper limit, never toward the daily minimum, shown apart). The animal may have had slightly less than recorded |
| Who watches | Chosen: "First session only" | **Not the recommended answer** (the first 3). Any coughing or choking stops the session; a later problem could be missed |
| Stuck PRIME and a failed counter | Chosen: "Accept 30 mL" | **Not the recommended answer.** The 25 s timer stays; never with an animal at the spout |
| The pump is heard in the booth | Chosen: "Accept the sound" | **Not the recommended answer.** Noted as part of the setup. The listening test stays |
| A wrong tube, checked only by eye | Chosen: "Eye check, one tube type (Recommended)" | A 3.2 mm tube instead of 2.4 mm gives up to 1.6 times the limits, about 16 mL per reward and 32 mL per minute, until someone notices. The lab stocks only the right pump tube, and staff check the size printed on it at every change. No weighing |
| Slightly more than 20 mL in a minute | Chosen: "Accept 21 mL" | **Not the recommended answer** (15 doses lower, exactly 20 mL). The count stays at the full limit; about 1 mL more can come within a minute in rare cases |
| Before unlocking from Xcon | Chosen: "In person or on camera (Recommended)". **Final;** replaces "Look on camera, confirm (Recommended)" of the same day | The person confirms with their name that they looked at the animal and the juicer, either there or on camera. This also works on a rig without a camera, if someone has gone to look |
| Which locks Xcon may clear | Chosen: "All from Xcon" | **Not the recommended answer** (only at the box after the minute limit or an extra dose). Every lock, except after a hardware cut-off (`trip`), which always needs the power off at the box first |
| The reward line sticks again and again | Chosen: "Yes, lock after the third (Recommended)" | A second rare double fault of the sync box gives one dose about every 5 s, up to about 44 mL an hour, with nobody pressing. The pump locks after the third time within 10 minutes that the reward line stays on for a second or longer. The fault then gives about 3 doses, 0.2 mL; a person is alerted; normal rewards never look like this |
| The supply cuts out again and again | Chosen: "Yes, lock the second time (Recommended)" | Every cut can swallow a dose that counts as given, so the animal could get less than recorded. The pump locks when the power cuts off a dose for the second time within a minute. **Not said with the question:** the pump can't measure the time without power, so two cuts far apart can also lock |

**Answered in the sync box's project, as that project reports; to be confirmed with the owner before anything is ordered. The owner's exact words aren't here:**
- The stop from Xcon on its own fiber: yes, and a stop held for 2 s locks the pump.
- The sync box gets a stop of its own: no pulse without an open sequence, none longer than about 6 s. Not designed yet.
- The sync box reads its dose dial back and compares it with the number that staff enter.

**Decided for the slow pump, and carried over by the design, not by the owner:** the PURGE button that stays in, "Add a button that stays in (Recommended)".

## Risks the owner has accepted against the recommendation

All on 2026-12-24; the owner's words are in the table above.

1. Full speed from the first session: an animal could spill or choke.
2. A watcher in the first session only: a problem that begins later could be missed.
3. Looking only: a broken tongue, a wrong tube or an empty bottle can go unnoticed. With a wide tube every limit is up to 1.6 times too high: about 16 mL per reward and 32 mL a minute. The protection, as recommended: only one tube type in stock, and its size checked at every change.
4. No limit on a longer-term total in the pump: a steady fault below 20 mL a minute runs on until a person stops it. This covers the pump only. **The sync box's side, where such a fault can arise, is to get a stop of its own; not designed yet.**
5. Up to about 30 mL once, if PRIME is stuck and the counter fails too.
6. The pump's own sound in the booth: a possible cue.
7. A dose with an unknown result counts as given: the animal may have had slightly less.
8. Up to about 21 mL in one minute, in rare cases, instead of exactly 20.
9. Xcon only warns at the daily amount: if nobody reacts, the animal gets more than its amount. Together with number 4, **the warning and a person who reacts are the whole protection against a slow total that is too high.**
10. Every lock may be cleared from Xcon, also after the minute limit or an extra dose, when the animal may have had too much. `trip` still needs somebody at the box.

The start without a wait after a power cut was also chosen against the recommendation. In the present design it doesn't raise the limit.

## Still open for the owner

1. **The amount of juice per day** for each animal at which Xcon warns.
2. **Who answers the alert,** and who stands in for them.
3. **To confirm:** the three answers that the sync box's project reports (above).
4. **To be told:** a lock after a failure of the pump's memory or random generator can only be cleared at the box, not from Xcon.

## Signature

**Not signed.** To be filled in by the owner only, after the open points above are answered and the measurements are done.

| | |
|---|---|
| Name | |
| Date | |
| Text signed (commit) | |
