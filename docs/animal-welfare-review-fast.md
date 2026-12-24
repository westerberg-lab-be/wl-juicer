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
| One press of PRIME or PURGE | about 20 mL | about 18 mL, 16.6 s | about 20 mL, 18.4 s |

- **Every pump is weighed with water before an animal uses it,** and again after every tube change: rewards of 1, 2, 3, 15 and 137 doses (1.1).
- The limit per minute is kept by the pump's own logic. **The limit per reward is kept by the program that sends the reward,** not by the pump.
- **There is no daily or session limit in the pump.** At 20 mL a minute, ten minutes could give 200 mL.
- PRIME and PURGE are for filling and emptying the tube. **Never with an animal at the spout.** What they pump isn't held by the minute limit. It is counted apart from the rewards (`staff`), so it never appears as juice the animal earned.

## What the animal experiences

| What happens | What the animal experiences | Why |
|---|---|---|
| A normal small reward | About 0.065 mL, all at once | One quarter turn of the pump |
| A normal 1 mL reward | A steady stream for just under a second, **about seven times faster than the slow pump in continuous use** | 1.05 mL/s against 0.144 mL/s [calculated]. Against the slow pump's flow inside one dose, 0.17 mL/s, it is about six times |
| A 10 mL reward | A stream for almost 10 s, with a pause of about 0.05 s each second | The motor rests after every 16 doses |
| **Juice comes faster than the animal swallows** | **Spilling, or choking** | Not known until it is watched. Nothing in the pump can see it |
| A request is seen twice | One extra dose, about 0.065 mL | One pulse is one dose; a doubled pulse is two |
| The program repeats itself by mistake | **Up to 20 mL within a minute,** then nothing | The pump's limit acts, then it locks |
| **One dose is missing** (the motor didn't arrive) | That dose is lost, or partly given. The reward ends there. No juice for about 5 s, then the pump is ready again. **The missing dose is not given later** | One automatic retry; the dose is recorded as "unknown" |
| A second dose is missing within 100 doses | No juice until a person comes | The pump locks |
| An extra dose, the minute limit, or a failed self-check | **No juice until a person holds CLEAR for 2 s.** Switching off and on doesn't help | The pump locks, so a fault can't repeat unseen |
| Power fails within a minute of a dose | No juice for up to 60 s after it returns | The pump can't be sure how much was given in that minute |
| A program or a person stops the reward | Up to 2 doses (about 0.13 mL) may still come, then nothing | At most 2 doses are under way |
| The pump gets ready | At most about 0.003 mL at the spout | The motor finds its position |
| PRIME button or its wire is stuck | About 18 to 20 mL, once | The pump stops after its fixed count |
| Same, and the pump's counter fails too | Up to about 30 mL, once | A separate timer stops the motor after about 25 s. Two faults at once |
| **The tone or the pump can be heard in the booth** | A sound at every reward, which the animal may learn | See "The sound" |

## What the pump can't see

In these cases the record says "given", and only weighing or looking shows the truth.

| Fault | What the animal gets |
|---|---|
| **The drive tongue in the pump head breaks** | Too little, or nothing |
| **The wrong tube is fitted** (3.2 mm instead of 1.6 mm) | 1.6 times the recorded amount |
| **The tube bursts or comes off** | Nothing. If the bottle stands higher than the spout, juice may run by itself |
| Empty bottle or air in the tube, **if no sensors are fitted** | Too little, or nothing |

Weighing at every tube change is the only check for the first three. A wrong tube found late means that every limit above was 1.6 times too high.

## The sound

- **The tone comes from a small speaker at the box, only while the motor turns.** It is meant for staff. It has a volume knob that goes down to silent.
- At full volume it is about 53 dB at 1 m [calculated]. Through the wall of a sound booth about 8 dB would be left, through an ordinary wall or door about 28 dB [assumed walls]. **Behind an ordinary door the animal would hear it.**
- The pump also makes a sound of its own at every reward, and no knob turns that down.
- **Either sound could become a cue the animal wasn't meant to have.**
- **Listening test before the first session (3.7):** a person with good hearing sits in the closed booth, with everything on as in a session. The knob goes up until they hear the tone, then back by a clear margin, and that position is marked as the highest allowed. They listen for the pump itself as well.

## Better than the slow pump

- It counts the volume of the last minute and locks at the limit, instead of running on at its highest rate.
- After an extra dose or a failed check the pump locks by itself. A power cut doesn't clear the lock.
- The software that watches the pump can only stop it. It can't start a dose.
- The amount pumped by PRIME and PURGE is reported, apart from the rewards.

## Worse, or new

- **Juice comes much faster:** spilling and choking have to be watched for.
- **More can come by mistake:** up to 20 mL in a minute, against about 8.6 mL.
- The smallest reward is larger.
- **After a lock an animal can be without juice until a person comes.** If nobody is near, that can be long.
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
- [ ] Doses weighed for this pump and this tube; limits set from the weighing.
- [ ] Light times measured on the real board.
- [ ] Listening test done; highest knob position marked.
- [ ] A person watches the animal at the spout through the first sessions, looks for spilling and choking, and can stop the pump at once.
- [ ] Staff know: CLEAR for 2 s, what each lock means, and that a locked pump gives nothing.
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

**Decided for the slow pump, and carried over by the design, not by the owner:**
- PRIME and PURGE may give about 20 mL a press: "2 minutes is fine. how long will it take to purge the system at the end of a session?" The slow pump takes 120 s for 20.25 mL; the fast one takes about 18 s. Question 2 asks again.
- The PURGE button that stays in: "Add a button that stays in (Recommended)".

## Questions for the owner

1. **Speed.** Is 1 mL in just under a second acceptable for the animals? Should the first sessions start with a slower setting (a stop of 50 ms after each dose is possible)?
2. **PRIME and PURGE:** is about 20 mL a press still right, now that it comes in about 18 s instead of 120 s?
3. **After the weighing** the counts rise to about 306 doses a minute and 153 per reward, which is then really 20 and 10 mL. Is that what you meant, or should they stay at 275 and 137?
4. **Daily or session limit:** the pump has none. Who keeps one, and how large?
5. **A locked pump with nobody near:** who checks, and how soon must someone come? What does the animal get meanwhile?
6. **60 s without juice** after a power cut: acceptable?
7. **Up to about 30 mL once,** if a PRIME button is stuck and the counter fails as well: acceptable with the rule "never with an animal at the spout"?
8. **What the pump can't see:** is weighing at every tube change enough? The maker offers a sensor in the head that sees the rotor turn; it isn't planned. Should air and bottle sensors be required?
9. **A dose with an unknown result:** how should it count toward the animal's daily minimum and maximum?
10. **The sound:** if the animal can hear the pump itself, is that acceptable, or must the box stand elsewhere?
11. **Who watches the first sessions,** for how many, and what makes them stop?

## Signature

**Not signed.** To be filled in by the owner only, after the points above are answered and the measurements are done.

| | |
|---|---|
| Name | |
| Date | |
| Text signed (commit) | |
