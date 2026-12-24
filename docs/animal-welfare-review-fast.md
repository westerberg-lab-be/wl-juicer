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
- **There is no daily or session limit in the pump,** by the owner's decision. **Anything that asks steadily for less than 20 mL a minute isn't stopped by the pump.** In ten minutes that could be almost 200 mL. The owner wants Xcon, the program that runs the sessions, to keep the total per animal and day (see "What Xcon is to do").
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
| **The sync box fails twice at once:** the circuit that counts the commands sent, and the timer that says "pump ready", which sticks at ready (chair rig) | One press of the reward button keeps juice coming, about 13 mL a minute, **until a person stops it**. With another pair of failures about 6 to 9 mL a minute | A known gap, accepted by the owner. It stays below 20 mL a minute, so the pump doesn't notice. **A person or the task software has to notice it.** No software reports either failure today: the timer's reaches an alarm line that nothing reads yet, the counter's reaches none. How to stop it: next section. Simulated by the sync box's project, not yet reviewed there |
| **One dose is missing** (the motor didn't arrive) | That dose is lost, or partly given. The reward ends there. No juice for about 5 s, then the pump is ready again. **The missing dose is not given later** | One automatic retry; the dose is recorded as "unknown" and counts as given in the daily juice. The animal may have had slightly less |
| The kiosk counts too few on a healthy pump: it answered late, or saw a false flash or a flicker of the pump's light | The reward ends early, 1 or 2 doses more than it counted were given | The pump's own totals show the true amount. In simulation after late answers, after a false flash or flicker of the pump's light, or with a pump setting that isn't allowed |
| A second dose is missing within 100 doses | No juice until a person comes | The pump locks |
| An extra dose, the minute limit, or a failed self-check | **No juice until a person holds CLEAR for 2 s.** Switching off and on doesn't help. The owner also wants a switch in Xcon; the pump has no way in for it yet | The pump locks, so a fault can't repeat unseen |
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

1. **Switch the pump off** at its front.
2. **Unplug the reward fiber before you switch it on again,** or it can start again. **It is ready about 5 s after switching on.**

Unplugging that fiber alone also stops it, but the doses already accepted still come: up to 16, about 1 mL.

*Not approved yet:* the task computer could stop it by holding its reward line on, until a person has looked. In simulation at most 1 more dose came, and holding it for 0.75 s or longer ended every one of 198 runaways (wl-sync, its own quick run of 2026-12-24, not reviewed). It can't help if the sync box's output or power has failed.

**After any lock:** find the cause first, then hold CLEAR for 2 s. After the minute limit, wait a minute as well: clearing doesn't empty the count, and the next request could lock the pump again.

**At every change of the pump tube:** take it only from the lab's stock, which holds this one type: Pumpsil 913.A024.016, bore 2.4 mm, wall 1.6 mm. Check the size printed on it. If it can't be read or is another, don't fit it. Then look for wear, leaks and air, and see that juice comes at the spout.

**Unlocking from Xcon, once that exists:** read why the pump locked, look at the animal and the spout on camera, and confirm it. Your name is recorded. **Without a camera, only the button at the box works.**

*Open:* a stop from the sync box, or a separate stop input at the pump, is being discussed. The sync box's project will ask the owner.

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

- **Daily juice:** it adds up the juice per animal and day, warns, and stops at the amount the owner sets for that animal. **It can't stop juice caused by a fault behind it:** then a person must switch the pump off.
- **A dose with an unknown result counts as given** in that total.
- **Locked pump, nobody near:** it alerts a named person, who looks at the animal and the pump within 30 minutes. If the session can't go on, staff give fluid another way that day.
- **Our addition, not the owner's word:** the same alert if the pump sends nothing, or isn't ready for more than about 70 s for any reason, except while someone holds it stopped on purpose.
- **A switch that clears a lock,** besides the button at the box. How the signal reaches the pump isn't settled (4.3.1). It must be a person's deliberate act; no fault and no program may clear a lock.
  - **Before it unlocks:** Xcon shows why the pump locked. The person looks at the animal and the spout on camera and confirms it, and their name is recorded. **Without a camera, only the button at the box works.**

## Better than the slow pump

- It counts the volume of the last minute and locks at the limit, instead of running on at its highest rate.
- After an extra dose or a failed check the pump locks by itself. A power cut doesn't clear the lock, and it doesn't empty the count of the last minute.
- The software that watches the pump can only stop it. It can't start a dose. After a power cut it also tells the pump how much the last minute held; without a valid number the pump gives nothing for a minute.
- The amount pumped by PRIME and PURGE is reported, apart from the rewards.

## Worse, or new

- **Juice comes much faster:** spilling and choking have to be watched for.
- **More can come by mistake:** up to 20 mL in a minute, against about 8.6 mL. And a steady fault below 20 mL a minute isn't stopped at all.
- The smallest reward is larger.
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
- [ ] If the switch in Xcon is used: it asks for the look on camera and the confirmation, records the name, and doesn't unlock without a camera.
- [ ] Xcon's daily total, its alert and its stop work, and the amount for this animal is entered.
- [ ] The person who answers the alert is named, and somebody stands in for them.
- [ ] Light times measured on the real board.
- [ ] Listening test done; highest knob position marked.
- [ ] A person watches the animal at the spout through its first session, looks for spilling, coughing and choking, and can stop the pump at once. **Any coughing or choking stops the session.**
- [ ] Staff know: how to stop juice that nobody asked for (off at the front, then unplug the reward fiber), CLEAR for 2 s, what each lock means, and that a locked pump gives nothing.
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
| Limit on a longer-term total | Chosen: "No, the minute limit is enough" | The recommended answer was to add one. If two particular circuits in the sync box fail together, one press keeps juice coming at about 13 mL a minute until a person stops it; the pump wouldn't notice. Stopping it then depends on a person or on the task software |
| First word of the status line | Chosen: "Change it to XREWARD" | This is the easiest moment, because no pump has been built |
| How the first sessions start | Chosen: "Full speed from the start" | **Not the recommended answer** (small rewards first). Rewards of 1 mL and more from the first session, with a person watching at the spout; an animal could spill or choke |
| Clearing every lock with the button | Typed: "Or a switch in xcon" | The recommended answer was the button for every lock |
| 60 s wait after a power cut | Chosen: "No, start again at once" | **Not the recommended answer.** Told: in the worst case up to about twice the limit around a power cut. The design found since then keeps the 20 mL (5.3) |
| Faults the pump can't see | Typed: "Visual inspection only. Weigh sensor as a revision down the road" | **Not the recommended answer** (weighing at every tube change, and sensors). **Our reading, not the owner's words:** no weighing at a tube change, but the one weighing before the first animal stays. The owner has been told this reading. Not told with this question: the wide tube; asked again below |
| Total per animal and day | Chosen: "Xcon warns and stops (Recommended)" | The owner sets the amount per animal. Xcon can't stop juice caused by a fault behind it; a person must switch off |
| Locked, with nobody near | Chosen: "Alert, check in 30 min (Recommended)" | A named person looks at animal and juicer within 30 minutes; if the session can't go on, staff give fluid another way that day |
| A dose with an unknown result | Chosen: "Count it as given" | **Not the recommended answer.** The animal may have had slightly less than recorded |
| Who watches | Chosen: "First session only" | **Not the recommended answer** (the first 3). Any coughing or choking stops the session; a later problem could be missed |
| Stuck PRIME and a failed counter | Chosen: "Accept 30 mL" | **Not the recommended answer.** The 25 s timer stays; never with an animal at the spout |
| The pump is heard in the booth | Chosen: "Accept the sound" | **Not the recommended answer.** Noted as part of the setup. The listening test stays |
| A wrong tube, checked only by eye | Chosen: "Eye check, one tube type (Recommended)" | A 3.2 mm tube instead of 2.4 mm gives up to 1.6 times the limits, about 16 mL per reward and 32 mL per minute, until someone notices. The lab stocks only the right pump tube, and staff check the size printed on it at every change. No weighing |
| Slightly more than 20 mL in a minute | Chosen: "Accept 21 mL" | **Not the recommended answer** (15 doses lower, exactly 20 mL). The count stays at the full limit; about 1 mL more can come within a minute in rare cases |
| Before unlocking from Xcon | Chosen: "Look on camera, confirm (Recommended)" | Xcon shows why the juicer locked; the person looks at the animal and the spout on camera and confirms it; their name is recorded. Without a camera, only the button on the box works |

**Decided for the slow pump, and carried over by the design, not by the owner:** the PURGE button that stays in, "Add a button that stays in (Recommended)".

## Risks the owner has accepted against the recommendation

All on 2026-12-24; the owner's words are in the table above.

1. Full speed from the first session: an animal could spill or choke.
2. A watcher in the first session only: a problem that begins later could be missed.
3. Looking only: a broken tongue, a wrong tube or an empty bottle can go unnoticed. With a wide tube every limit is up to 1.6 times too high: about 16 mL per reward and 32 mL a minute. The protection, as recommended: only one tube type in stock, and its size checked at every change.
4. No limit on a longer-term total in the pump: a steady fault below 20 mL a minute runs on until a person or the task software stops it.
5. Up to about 30 mL once, if PRIME is stuck and the counter fails too.
6. The pump's own sound in the booth: a possible cue.
7. A dose with an unknown result counts as given: the animal may have had slightly less.
8. Up to about 21 mL in one minute, in rare cases, instead of exactly 20.

The start without a wait after a power cut was also chosen against the recommendation. In the present design it doesn't raise the limit.

## Still open for the owner

1. **The amount of juice per day** for each animal, at which Xcon warns and stops.
2. **Who answers the alert,** and who stands in for them.
3. **A stop for juice nobody asked for:** the sync box's project will ask.

## Signature

**Not signed.** To be filled in by the owner only, after the open points above are answered and the measurements are done.

| | |
|---|---|
| Name | |
| Date | |
| Text signed (commit) | |
