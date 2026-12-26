# wl-xreward fast pump: interface

> **ON PAPER ONLY, 2026-12-24.** Nothing here is built or measured, and nothing here may be used with an animal.
> It describes the **fast** pump ([specification](superpowers/specs/2026-12-24-wl-xreward-fast-design.md)). The slow
> design has its own contract, [`fiber-interface-draft.md`](fiber-interface-draft.md), which stays as it is; "02098ba" below is that
> contract as agreed on 2026-12-23.
>
> This document joins the three pages worked out with wl-xarcade, wl-xcon and wl-sync on 2026-12-24. Agreed wording and
> figures are taken over; what changed after that is listed in section 11. **A later change goes back to the project it concerns.** Where the pages
> differ, section 10 lists it.
>
> **Only the preset `q250` may be used with the kiosk or the chair rig** (section 1).
>
> **Who reads what:** everyone sections 1 to 5; wl-xcon also 6 and 8; wl-xarcade 7; wl-sync 9. In sections 6 to 9 "you" is the project that reads it.

All times are at the pump's light output. Add your receiver's own error.

## 1. Light

| | Dark | Light after it |
|---|---|---|
| Single dose, or first after more than 30 ms of light | **79-84 ms** | until the next dose |
| First of a run | **69-72 ms** | 22.4-22.6 ms |
| Middle | **36-39 ms** | 22.4-22.6 ms |
| Last of a run | **46-51 ms** | until the next dose |
| Second dose, command late | **46-84 ms** | |
| First after the rest, more doses behind it | **94-99 ms** | 22.4-22.6 ms |
| First after the rest **and** last of the run (a reward of 17) | **105-109 ms** | until the next dose |
| Longest dark of any healthy dose, the safety net included | **120 ms** | |
| Fault, stop, disarm, re-arm, power-up, **PRIME or PURGE** | **at least 3.4 s**, tolerances included | **not a dose** |

**Only `q250` is supported:** 250 rpm, doses run on. Every figure here holds for it alone. **`q200` and `q250s50` must not be used with the kiosk or the chair rig** until each has its own agreed light times, pacing and calibration. At 200 rpm the pump rests after 14 doses, not 16, and the kiosk then reports a false stall in every reward of 17 doses or more. With the 50 ms stop, and in long rewards at 200 rpm, pulses 70.8 ms apart come faster than the pump turns: doses pile up and are refused (simulated: `hardware/fast/sim/kiosk_presets.py`). The preset stands first in `cfg` on every status line; a reader refuses rewards when it isn't `q250`.

The pump accepts a dose late, by its safety net, if the shaft stops slightly short. Then the dark is up to 10 ms longer than in the table; only the last-but-one row includes that.

- **One rise = one dose:** a rise after a dose means the shaft has made its quarter turn. A stalled or unfinished dose never gives a rise.
- **The light that returns after 3.4 s or more of dark is not a dose.**
- **The rest:** 50 ms, after the 16th dose since the motor last stood still for at least 45 ms. The motor stands still at the rise of a run's last dose, within about 3 ms.
- **Idle:** 200 ms of light and nothing outstanding.
- **`T_fault` = 500 ms, one fixed figure for every preset.** Dark for 500 ms or more is never a dose.
- Between 120 ms and 3.4 s a healthy pump is never dark. Such a dark points to the fiber or receiver.
- **After the volume limit or a lock the light is simply dark.** Only the status line tells which.
- **The light carries no configuration message.**

## 2. Requests

- **One pulse = one dose.**
- **Pulse length at the pump's receiver:** the filter is a count of 3.00 ms in the FPGA, from its crystal. An unbroken pulse of
  - **less than 2.9 ms never counts;**
  - **3.1 ms or more always counts;**
  - in between, either can happen.

  Both limits are guaranteed design figures, not measured. They include the crystal, the receiver's distortion, and a clock error of up to 2 %; the pump reports 1 % and more (`clock`), and above 2 % it can't be run anyway (`logic`).
- **Between two pulses** the line must be low for at least 3.1 ms, or the filter takes them for one pulse. The senders keep far more: 50 ms at the kiosk, 70 ms from pulse to pulse on the chair rig.
- **Queue:** 15 requests waiting.
- **Every stop at the pump empties its queue.** Pulses that arrive while it isn't ready are refused and counted, never kept.
- **A line held high gives exactly one dose.** After 1 s the pump goes dark with `armed=0 why=quiet` until the line has been low for 1 s. A staff button on the same fiber doesn't work until then either; PRIME and PURGE at the box are separate and do.
- **After the dark** the request line must be quiet for 1 s before the pump arms.
- **A pulse seen twice by the pump gives one extra dose.**

## 3. Dose and limits

- **One dose is about 0.065 mL** on paper with the chosen tube; the weighed figure decides.
- **Minute limit:** at most **20 mL in any rolling 60 s: 275 doses until the weighing (about 18 mL), then about 306.** The number in force is on the line (`set=`); a person can change it from Xcon, **never above 330 and never below 30** (8.6). At the limit the pump refuses, goes dark, and a person must hold a button for 2 s, then let go. Clearing doesn't empty the count: within the same minute the next request may lock it again. **It counts doses when they are accepted:** with a full queue up to 15 more can come in one 60 s window, about 21 mL in all after the weighing. Rare; accepted by the owner.
- **Largest single reward: 10 mL.** Until the weighing 137 doses (about 8.9 mL), then about 153, never above 165. The sender keeps this limit; the pump stores and shows it (`set=`) but doesn't check it.
- **After a restart there is no wait any more** (the owner, 2026-12-24: "No, start again at once"). The pump is ready about 5 s after the power returns; the dark of at least 3.4 s stays. **The doses of the last minute count as if given at the restart,** so `limit` may be small: go by it. If a request doesn't fit, the pump refuses and goes dark with `why=history`, and is ready again by itself at most about 65 s after the restart, **if the request line is quiet for 1 s; otherwise it stays dark with `why=quiet`,** without a lock. So stop asking when the light stays dark.
- The minute limit is not a daily or session limit, and the pump has none (the owner, 2026-12-24: "No, the minute limit is enough"). **Anything that asks steadily for less than 20 mL a minute isn't stopped by the pump.** The task software or a person must notice it. What the owner wants from wl-xcon: 8.5.
- **A PRIME wire that makes and breaks can start it again and again,** at worst about 60 mL a minute; a press counts only after 1 s of release. **After two fills within 10 minutes (about 28 mL, 31 after the weighing) the next press gets nothing, and PRIME and PURGE wait for CLEAR at the box** (the owner: "Yes, CLEAR after two (Recommended)"). **The same after four fills within an hour and six within 4 hours** (the owner, 2026-12-25: "Yes, add both (Recommended)"): never more than 56 mL in any hour and 85 in any 4 hours (63 and 94 after the weighing). A patient wire can still go on at about 21 mL an hour (23.5) without being caught. **It is no lock:** `lock=0`, `armed=1`, `warn=fill`, and rewards go on. An `UNLOCK` doesn't end it. Fills alone set nothing; only a press for more than is left does. The buttons then do nothing at all, so they neither darken the light nor cancel a dose.
- **PRIME or PURGE, per press:** at most 15.7 mL: 216 quarter turns until the weighing (about 14 mL, 13.0 s), then about 240 (14.4 s); never above 260.
- **The pump can't see** a broken drive tongue in its head, a wrong tube, a burst tube or an empty bottle. The owner chose "Visual inspection only": nothing is weighed at a tube change, so a record can be wrong until somebody looks. The lab stocks only the right pump tube, and staff check its size at every change.

## 4. Status line

Sent on two fibers: to the experiment computer (wl-xcon) and to wl-sync's box. Both get the same line.

**The line begins with `XREWARD`** (decided by the owner, 2026-12-24). The slow pump keeps `JUICER`, with other fields and other meanings. **A reader of both must tell them apart by the first word,** never by the fields.

`XREWARD seq= armed= why= warn= vbat= packs= revs= ovf= gen= fw= cfg= conf= dose= given= refused= cancelled= unknown= queued= limit= set= new= staff= boot= fboot= up= lock= fail= force= rx= *HH`

115200 baud, 8N1, checksum as agreed at 02098ba. **Buffer: 512 bytes** (longest line 500, 43 ms; the old cap was 256). **500 is the ceiling; anything longer needs wl-xcon's word**.

| Changed against 02098ba | Why |
|---|---|
| `why`: `gate` narrowed, 16 new words, `air`, `preset`, `announcing` gone; `battery` and `float` moved to `warn` | New checks, and the owner's rule that no check may make the pump useless. **Full list in 4.3** |
| **`warn`** after `why` | What is wrong while the pump goes on |
| `ovf`: an exact count, kept through a restart, also part of `refused`; `,stuck` gone | It was a latch, now a counter |
| `cfg`: starts with the preset's name (`q250`, `q250s50`, `q200`), not `<N>rev`; then `float` or `nofloat`. `air`/`noair` gone | A dose is now a quarter turn; there is no air sensor |
| `vbat`, `packs`: two digits before the point | 14.4 V packs |
| `revs`: `,unsaved` gone | Nothing is written to flash any more |
| `gen`: 3 | 2 is planned for the present box |
| New after `cfg`: `conf` to `rx` | Below |

`seq`, `armed` and the order of the old fields are unchanged. **`armed` stays 1 from the moment the light returns after arming until the pump stops being ready.** Doses in a run, the 50 ms rests and a full queue don't change it. So the first `armed=0` ends a reward.

### 4.1 Fields

| Field | Meaning |
|---|---|
| `conf` | Configuration number. Starts at a random number in each pump; one higher after any change of limits, setting or firmware and after any restart; never used twice. **If it differs from the last one you saw, check `cfg`, `set` and the calibration before the next reward** |
| `dose` | The preset's **nominal** µL, marked `nom`. The weighed value belongs to wl-xcon; it would go stale at a tube change |
| `given` | Confirmed at the shaft |
| `refused` | Never accepted: not ready, queue full, or volume limit |
| `cancelled` | Accepted, never started (a stop, PRIME or PURGE emptied the queue): not given |
| `unknown` | Started, not confirmed: between nothing and one dose |
| **`queued`** | Doses accepted and not finished, **the running one included**: 0 to 16. Read at the same instant as the four totals, so every dose is in exactly one of the five |
| `limit` | Doses left in this minute. After a restart, doses from before it are taken off as if just given |
| **`set`** | The limits in force: doses a minute, doses per reward, quarter turns per press. **Fixed upper bounds: 330, 165, 260; smallest values: 30, 15, 50.** They are in the pump, not on the line |
| **`new`** | 0, or new limits that wait for their confirmation: three values and a number (8.6) |
| `staff` | PRIME and PURGE volume in µL, nominal. **Only here, in none of the four totals** |
| `boot`, `fboot` | Restart counts: microcontroller, FPGA. Since 2026-12-25 every start of the microcontroller restarts the FPGA too, so both rise then |
| **`up`** | Milliseconds since the FPGA started, taken together with the totals. Shows how old the totals are |
| **`lock`** | 0 = not locked. **Any other number = locked.** Random and new for every lock and every reason added (8.6) |
| **`fail`** | 0 = nothing that a person could run anyway. Otherwise the number of the failed check: random, new for every failure and every word added, and new when "run anyway" begins or ends. **While `short` or `logic` stands it is 0:** they can't be run anyway |
| **`force`** | 0, or the minutes left of "run anyway" (720 at most) and where it was chosen: `x` from Xcon, `b` at the box. The box can't record a name |
| `rx` | `good,bad`: messages on the fourth fiber with a right checksum, and messages refused or damaged (8.6). Each starts at 0 with `boot` and goes on from 9999 to 1, never back to 0 (new, 2026-12-26). 0 only means "nothing since `boot`" |

- The four totals (`given`, `refused`, `cancelled`, `unknown`) are 32 bit and only rise, also through a power cut. **The last doses before a power cut may be missing.**
- **`up`** counts from the **FPGA's** start, from its crystal. It restarts with `fboot`, not with `boot`, and wraps after 49.7 days. If it stands still for 100 ms, the pump stops with `clock`, from 0.5 s with `logic`, and restarts its FPGA.
- **PRIME and PURGE are only in `staff`, in none of the four totals.** Waiting doses become `cancelled` when one is pressed.
- A dose from a staff button on a shared fiber can't be told apart by the pump.

### 4.2 When a line comes

- Within 100 ms of a change (design value), once more 350 ms after the last change, at least every 250 ms during a run, otherwise every 1.0 s (at most 1.1 s). **Silence of more than 2.5 s is a fault.** If the light is dark too, the pump is off, has no power, or its fiber ports alone have no supply; it can't tell you which (8.5). In the last case it says so once the ports work again: `warn=ports`.
- **Before each arming** at least two complete lines with the current `cfg`, `fw` and `conf` arrive while the light is still dark: the pump arms only after such a line has left, and the dark lasts at least 3.4 s.

### 4.3 All words

**All `why` words** (the pump isn't ready), in this order

| Word | Old or new | Meaning now | What ends it |
|---|---|---|---|
| `limit` | New | Volume limit of the minute reached | **Locked. A person: CLEAR for 2 s, or Xcon** |
| `extra` | New | The pump turned one dose or more without a request, or more than requested; or, without an encoder, it may have | **Locked, the same** |
| `stop` | New | A stop from Xcon held for 2 s (8.6) | **Locked, the same** |
| `stuck` | New | The reward line stayed high for 1 s or longer, for the third time in 10 minutes | **Locked: find the cause first** |
| **`short`** | New | Current flows although the motor should be off, or the permission can't stop it, or the motor's supply is shorted | Tries again by itself. **Can't be run anyway:** repair |
| **`logic`** | New | The dose logic stopped, never gets ready, runs far off its speed, or leaves the motor on without a reason; or the number line is broken | The same |
| `current` | New | Too much motor current was read, or more current flows than the two motor phases show, or the motor rail falls too fast or too slowly | Tries again by itself; **or run anyway** |
| `clock` | New | The dose logic runs 1 to 2 % off its speed, or reports late; or the second chip's own clock has stopped | The same |
| `encoder` | New | The encoder shows no movement; or two doses in a row are missing. Or the shaft is blocked, or the phase drive has a fault | The same |
| `memory` | New | The memory can't be written | The same |
| `supply` | New | 9 V, the chips' 5 V or 3.3 V isn't in order. Or the motor's supply doesn't come up at the start. Or the supply of the fiber ports is too low, but not gone; `ports` stands with it | The same |
| `retry` | New | Waiting after a missing dose, one cut off by the supply, or a small movement; `warn` says which | By itself, after 5 to 60 s |
| **`gate`** | Old, **meaning narrowed** | **Only** PRIME or PURGE is being held | By itself, after release; at the latest 30 s after its movement (`button`) |
| `hot` | New | Heat bracket too hot | By itself, when cool; at the latest after 10 minutes without a movement |
| `history` | New | After a restart, the minute is used up by doses from before it | By itself, at most about 65 s after the restart, if the request line is quiet for 1 s |
| `quiet` | New | The request line isn't low, or never stays low for 1 s | By itself, 1 s after it goes low |
| `wait` | New | The normal dark time and self-test before arming | By itself, about 5 s |
| `test` | New | The same dark, because the pump tests its supply while `current` is run anyway (8.6). **No fault** | By itself, about 5 s |
| `air`, `preset`, `stall`, `announcing` | Old or planned, **gone** | - | - |

**All `warn` words** (the pump goes on)

| Word | Meaning | What to do |
|---|---|---|
| `miss` | A dose was missing. Stands until 100 doses in a row were confirmed | **Look at the pump and the animal** |
| `cuts` | The supply cut off a dose. Stands as long as `miss` does | Check plugs and packs |
| `moved` | The shaft moved without a request, less than one dose | Watch it. For 10 minutes |
| `count` | Fewer turns than booked, or shaft and light disagree | Look at the pump. Until CLEAR |
| **`phase`** (was `current`) | A phase current or the rail current reads out of its range at the start. **It says nothing about a dose:** neither "possibly one dose more" nor a wrong dose size | Look at the pump soon: phase fuse and its holder, motor plug. Until it reads right |
| `sensor` | The temperature sensor or a current amplifier reads something that can't be true. **It no longer stops the pump** | Repair it soon |
| `button` | PRIME or PURGE has stayed pressed and is ignored | Press it out, or repair it |
| `fill` | PRIME or PURGE was pressed for more than two fills within 10 minutes, four within an hour or six within 4 hours. Both wait for CLEAR; **rewards go on** | More tube to fill: CLEAR. **Nobody pressed? Switch the pump off: a wire is broken** |
| `watch` | At the start, the dose logic didn't notice missing reports; or the second chip's own count of the motor steps doesn't fit or can't be read; or the restart of the dose logic at the start had no effect | Repair it soon: one of two guards is gone |
| `battery` | Packs low. **It no longer stops the pump** | Change them |
| **`ports`** | New since 2026-12-25, agreed on paper: the supply of the pump's fiber ports reads wrong, or did. If it is really gone or far too high, light and line are dark meanwhile. Too low but not gone: the pump isn't ready, `why=supply`, and gets ready again by itself about 5 s after it is in order; waiting doses are `cancelled`. Alone, without `supply`: the pump works. Compare the totals with your requests. Stands while the reading is wrong, and after that until 100 doses in a row were confirmed, or until CLEAR | Look at the pump soon. If the line falls silent again or `supply` comes back, use the slow pump and have it repaired; if everything works, only the reading is wrong |
| **`input`** | New since 2026-12-25, agreed on paper: three requests came to the pump, and its dose logic heard none of them. **The light says ready, and no juice comes.** No dose was given, and none of the totals moved. Stands until a request is heard | **Use the slow pump and have this one repaired** |
| **`switch`** | New since 2026-12-25: a switch between packs and motor is only half on, and heats. It says nothing about a dose | Switch the pump off after the session and have it repaired. If the box is hot, at once |
| `float` | Bottle low, or the float's wire broken. **It no longer stops the pump** | Fill it |
| `lost` | The memory was empty, or somebody put the standard limits back at the box | Set the limits again. Until CLEAR |
| `current`, `clock`, `encoder`, `memory`, `supply`, **with `force` not 0** | **This check failed, and the pump runs anyway.** `current` in `warn` never means anything else | Repair it before the time is up |
| `encoder`, with `force=0` | Two doses in a row are missing; the pump is trying again | A person may let it run anyway |
- **One rule for staff: any `lock` number other than 0 needs a person before there is juice.** Any `fail` number other than 0: the pump tries again by itself, or a person may let it run anyway. **`short` and `logic` have no `fail` number** and can't be run anyway; while one of them stands, `fail` is 0.
- **An alert belongs to every `warn` word and to every `why` that lasts for more than about 70 s.**
- A line names every reason since the line before. **The locking words and the failed checks come first and always stand complete in one line,** in `why`, or in `warn` while they are run anyway. At least one warning always fits too. Further words follow only while the line stays within 500 bytes; the rest comes in the next line, within 100 ms for `why`, and by turns for the warnings. **So a warning is over only when no line has named it for 15 s.** No word stands in both. `wait` and `test` stand only alone.
- `armed=0` never comes with `why=none`. `armed=1` always comes with `why=none`; `warn` can say something then.
- At 02098ba the present box reports a jam as `gate`, as it does PRIME, PURGE, the index park and power-on. Here a jam reads `retry` with `warn=miss`, power-on reads `wait`, and there is no index park.
- "CLEAR" is the button at the box: hold for 2 s, then let go. It counts at the release; after more than 10 s nothing happens: press again.

## 5. After a missing dose

**The pump alerts and tries again by itself, without end** (decided by the owner, 2026-12-24: "Not useless: alert, keep trying (Recommended)"). This replaces the lock after the second missing dose.

| Time | What happens | Light | Status line |
|---|---|---|---|
| 0 | The dose isn't confirmed: the motor stops, the dose counts as `unknown`, waiting doses as `cancelled` | dark | within 100 ms: `armed=0 why=retry warn=miss` |
| Then | At least 3.4 s of dark, 1 s of quiet request line, motor self-test. Requests are refused and counted | dark | the same |
| **After about 5 s; after the 2nd, 3rd and 4th miss 10, 20 and 40 s; from the 5th on 60 s** | Ready again. **This light is not a dose**, and the missing dose is never given later | on | `armed=1 why=none warn=miss` |

- **The first step comes back after 100 confirmed doses in a row, or when somebody holds CLEAR.** Until then `warn=miss` stands, through every light and restart.
- **A dose cut off by the supply** is treated the same way, with `cuts` beside `miss`. After a first power cut the pump starts at once.
- Only a dose that had started counts as a miss. **A refused request is no miss, and waiting is none.**
- **The reward ends at the missing dose, as "unknown".** Don't send the rest when the light returns.
- An extra dose is never tried again: `extra`, locked at once.
- **A failed check** (`short`, `logic`, `current`, `clock`, `encoder`, `memory`, `supply`) follows the same steps; the check is tested at each step, without juice. **A small movement nobody asked for** (`why=retry warn=moved`) does too.
- **After two missing doses in a row** `encoder` stands as well, with a `fail` number: the encoder may fail only in motion, and a person may let the pump run anyway. A jam looks the same.
- **If every dose misses, about 4 mL an hour are booked as `unknown`** that the animal didn't get (simulated: `hardware/fast/sim/retry_ladder.py`).

## 6. Settling a reward (wl-xcon, both rigs)

*Taken over word for word, except the corrections listed in section 11. The simulations are `hardware/fast/sim/settle_chair.py` and `settle_kiosk.py`.*

**The idea.** Every line carries `up`, the pump's own clock, taken together with the totals. A line is proved new if its `up` shows that it was made after your last pulse. How long it travelled doesn't matter.

#### What you keep (both rigs)
| Name | Meaning |
|---|---|
| `now` | `CLOCK_BOOTTIME`: it runs on during sleep and is never set |
| `base` | The four totals added up, with `boot`, `fboot`, `conf` and `up`, of the last settled line |
| `T` | The four totals added up in this line, minus the same sum in `base` |
| `S` | Doses sent since `base`, staff doses included |
| `P` | The latest moment at which a pulse of yours can have gone out, or a staff count reached you |
| **pair** (`p`, `u`) | `p`: a moment **before** a dose of this interval was given. `u`: `up` of the **first** line that already showed all of the interval's doses. The last three pairs are kept, each for at most 30 minutes |

#### For every line with a good checksum (both rigs)
1. **Chain broken?** `boot`, `fboot` or `conf` changed, or `up` or a total went down: what is open is **unknown**. Forget the pairs. New chain.
2. **Clock check.** `now` - `up` lies more than 100 ms (plus 0.1 % of the time passed) below its lowest value since the pairs began: your clock stood still or jumped. Forget the pairs.
3. **T > S** (at the kiosk during a reward: T > S + N): the pump counted a dose you don't know of. Settle nothing. **If it is still so 3 s later, warn:** what is open is unknown, forget the pairs, new chain. The age of the line doesn't matter here.
4. `queued` isn't 0, or a kiosk reward is running: stop here.
5. **T = S: settled,** however old the line is. It becomes `base`. Keep the pair, if the interval has one.
6. **T < S:** the line is **proved new** if there are three pairs and for all three
   `up` ≥ `u` + 1.001 × (`P` - `p`) + 50 ms.
   Two proved lines with `queued=0` and the same four totals: **settled, the difference is "not given".** The second becomes `base`.
7. **Too long:** 30 s after `P` (3.5 s without three pairs) what is open is **unknown**. New chain. The pairs stay.

When settling, **take the settled number off `S`; don't set `S` to 0.** Otherwise a dose counted in between is lost.

#### New chain (both rigs)
- It begins on a line with `queued=0` that is proved new. **Without three pairs: on the first such line at least 10 s after `P`.** The line becomes `base`, with S = 0. Never while a kiosk reward is running.
- After a start of your program, a restart of the pump or a warning, nothing is "not given" until three intervals have settled with T = S.

#### Staff doses (both rigs)
A person can't announce a dose, so its count may come after the line that shows it.
- **The count must arrive within 3 s of the press.** If yours can take longer, raise the 3 s here and in step 3.
- When it arrives: S + 1, `P` = now, and judge the latest line again.
- **If a line was settled, or a new chain begun, less than 3 s before:** take that back. The settled interval opens again, with its doses, and its pair is dropped. A new chain simply starts again.
- **A staff dose never makes a pair.** You know when its count came, not when it was given.
- If one of a reward's doses and a staff dose share an interval and one is missing, you know *that* one is missing, not which.

#### What you record (both rigs)
- **What the animal got is the difference in `given`** between two lines of the same chain. It stays right when the interval is "unknown" and when a warning came.
- **Also across a lost result:** as long as `conf`, `boot` and `fboot` are the same, take the difference between the last `base` and the new one.
- `why` or `warn` named `extra`, `moved`, `count`, `clock`, `logic` or `short`: "possibly one dose more", as before.
- **An extra and a lost dose in the same interval cancel.** No rule that compares sums can see that. `given` is still right.

#### Limits
- **Delays above 10 s between pump and program are not tested.** A link that slow is a fault: show it.
- If no line is proved new for 60 s although lines arrive, show a link fault.

#### Version for the chair rig (you send each pulse)
For every pulse, in this order:
1. `p` = `now`. Then **S + 1**.
2. **Send.**
3. When the send has **returned**: `P` = `now`.

- While a send is still running, nothing is booked "not given".
- The interval's pair uses the `p` of its last pulse.
- **Until you have shown on the real card that "returned" means "the pulse is out", a missing dose stays "unknown" here,** never "not given". Step 6 then ends in "unknown". In simulation, pulses that left up to 4 s after their stamp were the only single fault that beat this rule.
- To show it: record the card's output and the moment of return for 1,000 pulses, also with the computer under full load. No pulse may start after its return.

#### Version for the kiosk (the board sends the pulses)
You know only bounds. They are enough.

**When you order N doses**
1. `p` = `now`, **before** the `Dose` frame goes out. Keep the reward's number.
2. Until the result is there the reward is **running**. Lines are read, but only steps 1 to 3 apply, with **T > S + N** in step 3. Nothing is settled.

**When the final `Reward` with this number arrives**
1. `S` + `sent`. `P` = `now`.
2. For the pair, `p` becomes `p` + 0.999 × (`last_confirmed_us` - `first_sent_us`), if `confirmed` isn't 0. This makes "not given" come after about 2 s instead of 4 to 10.
3. **Judge the latest line again,** by steps 3 to 5 only. It may already show all doses. For `u` take the `up` of the **first** line with these totals, not of the latest.
4. The normal steps apply from here on.

**No new order while a reward is running.** After a lost result that can mean a wait of up to 90 s. The test assumes this; overlapping orders weren't run.

`Reward` and status line come over two ports. The order in which you read them doesn't matter.

**Other endings**
| What happens | What to do |
|---|---|
| `Nack` for this order, **any reason but `REPEATED`** | No pulse was sent: drop N, S stays. Judge the latest line again |
| **`Nack(REPEATED)`** | **This `Dose` gives nothing new; the number may have been taken before. Keep the reward open.** Perhaps its `Ack` was lost and the doses are being given; perhaps your program lost its count and this order was never given. It is settled by its `Reward`, or by the next `Hello` |
| The port was lost | The reward stays running. The board repeats the last `Reward` after `HelloAck` |
| The repeated `Reward` has another number, or `boot` changed | The result is gone: **S is unknown.** What is open is unknown, `P` = `now`, new chain |
| Neither `Reward` nor `Nack` after **90 s** (`REPEATED` doesn't count as a `Nack` here) | The same |
| A `Reward` whose number isn't running | Ignore it: it has been counted |

**An extra dose**
| When | Noticed? |
|---|---|
| All N were sent | During the reward: T > S + N |
| Fewer were sent (stop, stall) | At the latest on the first line after the `Reward`: T > S |
| Between rewards | T > S |
| **The `Reward` is lost as well** | **Only if more than N came. Otherwise it goes unnoticed as "extra".** Record: "N ordered, number sent unknown, pump gave G", with G from `given`. The amount is right; only the cause is missing. The pump's own `extra` lock is a second chance |

**Tested in simulation only** (2,000 rewards per case): no given dose was booked "not given", except one, in the case where staff counts broke their 3 s.

### 6.1 Added to the rule, 2026-12-24

- **Chair rig, staff doses:** without a promised delay from the sync box, a T > S at the chair rig may be a staff dose: record it as "possibly one dose more", and don't call it a dose nobody sent. (You ask wl-sync for a maximum delay and a running count.)
- **Kiosk:** there are no staff doses. A hand reward from the console is a normal order with its own number.
- **PRIME and PURGE are in none of the four totals, only in `staff`. They never cause T > S.** Also when pressed at a bad moment:

| PRIME or PURGE is pressed | What the totals do |
|---|---|
| While the pump is idle | Nothing |
| While doses are running or waiting | The dose that is turning is finished first (`given`, or `unknown` if it fails). The waiting ones become `cancelled`. Only then does PRIME turn, with `queued=0` |
| Right after a missing dose | That dose is already `unknown`, the waiting ones `cancelled`. PRIME adds nothing |
| You send pulses meanwhile | `refused`, one each: they are in S too |
| PRIME itself jams | Nothing in the totals; `why=retry` |

- **After a lost result** your program sends Stop, then Hello, and otherwise waits 90 s. Only one reward is ever open. (The simulation covered the 90 s, not the earlier end.)

### 6.2 The pump's side of the rule

**`up`**
- Milliseconds since the **FPGA** started, from its crystal (±50 ppm), taken on the same clock edge as the four totals and `queued`, every 10 ms. It says when the totals were true, not when the line was sent. The line's first byte leaves at most 20 ms later (design value).
- 32 bits, at most 10 digits. It wraps to 0 after **49.7 days**. Don't calculate across the wrap: `up` went down, so step 1 starts a new chain.
- It restarts at 0 with **`fboot`**, not with `boot`. When the microcontroller restarts it restarts the FPGA too, so `up` begins again. If that fails once, `up` runs on; `boot` and `conf` still break the chain.
- Until the FPGA's first report after a start, `up=0` and the totals are the stored ones.
- **If the totals freeze, `up` freezes too.** Then no line is proved new, and nothing is booked "not given". After 100 ms the pump stops: `armed=0 why=clock`.

**Possibly one dose more.** If `why` or `warn` named `extra`, `moved`, `count`, `clock`, `logic` or `short` on any line since the last settled one, the pump may have turned up to one dose more than all totals show. Record "possibly one dose more" with the reward, count it as given against the upper limits, never toward the animal's minimum, and warn.

**A gap in `seq` doesn't stop settling:** the totals are absolute. Count gaps as a fault of the link.

## 7. For wl-xarcade only (kiosk bridge)

### 7.1 Sending "N doses" (until the weighing at most 137, then about 153)
1. Start only if: no fault, nothing outstanding, and 200 ms of light. **After a stalled or stopped reward, close it as "unknown" first. Its missing doses no longer count as outstanding.** If another reward is pouring, refuse with "busy".
2. Refuse the whole reward beforehand if it doesn't fit into what is left of the last 60 s: "minute limit". The limit is 20 mL: 275 doses until the weighing, then about 306. Make it a setting. The status line gives the pump's figure; **after a restart of the pump go by that one,** it can be lower than yours.
3. Pulse: 10 ms high, at least 50 ms low. Send pulse 1, then pulse 2 after 60 ms.
4. Then one pulse per confirmation. **Never more than 2 unconfirmed.**
5. **Send 18 to 50 ms after the last rise, your own filter included.** Never send in the first 18 ms of light. Your board does this: 18.0 to 49.9 ms in 60 simulated rewards of 137 doses, and more than 30 ms only while another dose is outstanding. In this range every healthy dark is at least 68 ms, no dose is refused and the reward takes no longer. From 35 ms on, keep both counts (7.2).
6. **Stalled:** 300 ms without a confirmation, counted from the later of the last rise and the sending of the oldest unconfirmed pulse. Send nothing more. Don't retry.
7. **Stop, lost heartbeat or closed port:** drop all unsent doses at once; keep counting by rule 6. Up to 2 doses (about 0.13 mL) may still come.
8. Report with the reward's number: requested, sent, confirmed. Missing doses are "unknown", not zero.

### 7.2 Counting a rise
Count it only while one of your pulses is outstanding, and only if:
- the dark before it lasted **at least 30 ms** and at most 300 ms;
- **at least 60 ms** if the light before that dark lasted more than 30 ms; **at least 55 ms** if you sent the pulse after the last rise;
- **at least 70 ms** for the first dose after the rest;
- the light has lasted **18 ms**.

**Keep both counts when the rest is in doubt.** If your pulse comes 35 to 50 ms after a rise, you can't know whether the motor stood still for 45 ms and the count of 16 began again. Then keep both counts, and ask for the 70 ms only where they agree, until the motor has surely stood still again. (Your own rule, in protocol 4.)

**The short dark.** A pulse sent within about 5 ms after a rise can give a dark of only 50 to 55 ms, if the next pulse follows about 60 ms later: the motor starts while the 22.5 ms of light are still on. It is a healthy dose, but the 55 ms rule refuses it, and your count is then too low, never too high. Only a reply about 60 ms or more after its own rise can land there. Your board never sends then, so the limits stay. (Simulated. A change of the limits would be the lab owner's decision.)

**In simulation** (1,200 rewards of 40 doses per fault): no false stalls, and never more confirmed than given. A false flash or a dark flicker made the count too *low* in 70 and 66 % of the affected rewards with the rules above (30 and 18 ms; the 55 ms rule isn't in that simulation). A pulse seen twice by the pump gives one extra dose. So the pump's totals must be compared after each reward; wl-xcon does that, and waits for a line with `queued=0`.

### 7.3 Showing the reason to staff
- **If you show the status line's reason to staff:** any `lock` number other than 0 means "locked: look for the cause, then hold CLEAR for 2 s, then let go". `retry` and the failed checks mean "trying again by itself, up to 60 s"; if `short` or `logic` stays, "needs repair". `gate` means only that PRIME or PURGE is held, no longer a jam. The full list is in section 4.3.
- **Your rule "300 ms without a confirmation: send nothing more, don't retry" (7.1) stays: it is about the rest of the same reward.** Whether and when a new reward is tried is wl-xcon's program's to say.

### 7.4 Replaced
The 60 ms "ready" rule (now 200 ms, before a reward only), the old dose windows and fault times, and the 35 ms glitch limit.

Your receiver samples every 0.1 ms and separates these times with about 0.2 ms of error (your calculation, 2026-12-24), so 30 and 18 ms stand.

## 8. For wl-xcon only

### 8.1 Volume
- One dose is **about 0.065 mL** on paper with the chosen tube. **Calibration: volume = a + b × N,** a fixed part per reward plus a part per dose, stored with the preset's name. Weigh 1, 2, 3, 15 and 137 doses **through each rig's own reward path, with its own pacing**: about 70.8 ms apart on the chair rig, one waiting ahead at the kiosk. Store the pacing with the figures.
- Largest single reward: **10 mL, as the largest N for which a + b × N is at most 10 mL: about 153. Until then use 137 (about 8.9 mL).** On the wire N is 1-255.
- 3 doses take 0.20 s, 15 doses (1 mL) 0.92 s, 137 doses 8.8 s.
- Two rewards of 137 use 274. **The sender must refuse a reward that doesn't fit, before it starts,** with the reason "minute limit". The pump's own limit should never trip in normal use.

### 8.2 Kiosk
Send "this reward is N doses" once, with a number. The bridge paces and reports requested, sent and confirmed. A reward during another one is refused as "busy".

### 8.3 Chair rig (your engine paces by time)
- One pulse per dose, **at least 70 ms apart, with `q250` only** (70.8 ms = 17 frames at 240 Hz). In simulation over 255 doses at most 2 were unconfirmed and none refused. At 62.5 ms up to 10 pile up.
- **Within a reward the pulses are less than 0.15 s apart.** While `current` is run anyway, a supply test that is due begins in any 90 ms with nothing turning, waiting or asked for (8.6). Above about 0.17 s such a gap comes within a reward, and the test cuts it. At 70.8 ms it never does.
- 15 doses then take about 1.1 s.
- **No pulses preloaded in the card.** After a stop, send nothing. Up to 2 doses (about 0.13 mL) may still come.
- **A line left high gives exactly one dose**, then nothing until it has been low. After 1 s the pump goes dark with `armed=0 why=quiet`. **A staff button on the same fiber doesn't work either until the line is low.** PRIME and PURGE at the box are separate and still work.
- After a stop the pump needs 1 s of quiet line before it arms again.
- **The `quiet` rule stays as it is.** You no longer plan a stop by a held line; for a stop use the fourth fiber (8.6).
  - **The third time within 10 minutes that the line stays high for 1 s or longer locks the pump, `stuck`** (the owner: "Yes, lock after the third (Recommended)"). One long high counts once.
  - A long pulse can itself count as one dose. At 1 s the queue is emptied. When the line is low again, the pump gets ready by itself: about 5 s from the start of the dark, or a little over 1 s after the release.
- **The sync box: at most 8 doses per press of its button,** by a stop of its own (as wl-sync reports: reviewed there, simulated, not built; none of about 69,000 pairs of failures runs on). No breakout board has been made yet; the first will have this stop. Pressing again gives up to 8 more. Its line is high for at most 13.3 ms in health, for about 3 to 4 s after a press with one fault, and for good if its output gate or anything after it fails high.
  - **In an earlier design, never built,** 206 pairs of failures didn't stop by themselves (simulated by its project in two separate sets of runs, not measured): 198 fast ones, at most 208 doses a minute (13.6 mL), another kind up to 135; and 8 slow ones, a dose about every 5 s, up to 44 mL an hour, with nobody pressing. With the new stop the 8 slow ones end after 3 doses at most, also without our lock.
  - **Our lock `stuck` stays:** it also covers the kiosk, a loose plug and a dead task program. wl-sync's simulation of the earlier design confirmed it: it locks at the third long high, about 10 to 15 s after the line's first rise (10.3 to 14.8 s, 624 simulated runs), and no dose follows the lock. That is about 3 doses (the first is not counted separately in 456 of the runs). The line fell 1.94 to 2.96 s after our light went out and was then low for at least about 1.2 s. **Independently reviewed at wl-sync since, as it reports:** 960 simulated runs with our rule. Our lock stays beside your own stop: a third failure, or your output gate failing on, is beyond that stop.
  - **Staff steps, when the reward line stays on or pulses go on.** They stay, because the sync box's stop can't end every fault: not its output gate, or anything after it, failing on. **In this order:** pump off at the front (**if it doesn't go off: take the packs off their plates**); unplug the reward fiber **and put the cap on the pump's open port, before** switching on; no press on that box's reward button, also not while the pump is off or dark; box out of use. In wl-sync's simulation of the earlier design these steps in this order ended every run: 1,672 runs, no dose afterwards.
- Doses from a staff button on a shared fiber (chair rig only) can't be told apart by the pump: the sender counts them.

### 8.4 Status line
- **Comparing after each reward is required** (section 6). The light alone can miss a dose.
- **`conf`:** if it differs from the last one you saw, check `cfg` and the calibration before the next reward.

### 8.5 What the owner wants from wl-xcon
Decided by the owner on 2026-12-24. **None of this is described here as existing; how and when is wl-xcon's to say.**

- **Daily total:** wl-xcon adds up the juice per animal and day and **warns** at the amount the owner sets for each animal ("Warn only"; this replaces "warns and stops" of the same day). **It doesn't stop the rewards;** a person does. The pump has no such limit. So the warning, and a person who reacts, are the whole protection against a slow total that is too high.
- **A dose with an unknown result counts as given** in that total, also toward the daily minimum (asked twice, "Count as given" is final). So: `given` + `unknown`, and after a pump restart at most one dose more, if one of yours is in none of the totals. The record still says "unknown". *Not covered by the owner's answer:* an interval that can't be settled for other reasons and may hold many doses; the question named one dose, about 0.065 mL. "Possibly one dose more" (6.2) also stays as it is.
- **An effect of two answers together:** the pump keeps trying after every missing dose, and each missing dose counts as given, also toward the daily minimum. **If every dose misses, about 4 mL an hour are booked that the animal didn't get; it can look as if it had its juice when it had little.** So: raise the alert at the first `warn=miss` and keep it standing until the word is gone; show `unknown` apart from `given`, always.
- **Alert:** when the pump locks, wl-xcon alerts a named person, who looks at animal and pump within 30 minutes. A lock is any `lock` number other than 0. Every `warn` word needs an alert too. **Silence of the line needs the same alert:** a pump without power sends nothing (our proposal; you agreed on 2026-12-24).
  - **Please let its text name the causes when the light is dark too:** "The pump sends nothing and is dark: it is switched off, has no power, or its fiber ports have failed. At the box: is it on, are the packs on? If so, take the animal away from the spout and press PRIME. If the pump turns, its ports have failed: use the slow pump and have it repaired. If nothing turns, that proves nothing: it may be locked, or waiting for CLEAR." The pump can report it only afterwards, when its ports work again: `warn=ports`.
- **The same alert if the pump isn't ready for more than about 70 s, whatever the reason** (our proposal, not the owner's word; you agreed on 2026-12-24). Example: a sender that never pauses for 1 s keeps the pump dark with `why=quiet`. The animal gets nothing, and no staff word appears.
  - **Not after a stop that you sent yourself;** that is a lock and has its own alert.
  - A PRIME or PURGE needs no exception: one press and the start after it take at most about 25 s. A button that stays pressed is ignored after 30 s, with `warn=button`.
- **An alert for "ready but dark"** (**new, agreed on paper by wl-xcon, wl-sync and wl-xarcade, 2026-12-25;** the owner decided on 2026-12-25 that rewards go on: "Yes, go on with an alert (Recommended)"). If the light has been dark for 3 s without a break, and every complete line that arrived in this time, at least two, says `armed=1`, the light's path is broken. A healthy pump is never dark for more than 120 ms while `armed=1`. The pump can't notice this itself.
  - **Raise the alert and go on by the totals.** The pump works, and its limits, locks and the stop don't need the light. `given` comes from the encoder. An alert that stopped the juice would make a working pump useless.
  - **One reward at a time.** Start it only on a line that is proved new (6), says `armed=1` and `queued=0`, with nothing open. **Start the next only when the last one is settled** (6). Pace the pulses by time, at least 70 ms apart (8.3).
  - **What is lost:** the exact time of each dose, and one of two confirmations. Record that with each reward given this way.
  - **Stop and alert** if the line falls silent too, if a reward doesn't settle, or **while the encoder is run anyway:** then nothing confirms a dose.
  - **Until your programs can do this, they send no requests and alert.** That holds for wl-xcon and for the kiosk. **The alert itself is needed from the first day,** also while rewards stop.
  - **At the kiosk (as wl-xarcade reports):**
    - If the light fails during a reward, that one ends short. After that the board refuses every reward as "pump not ready" and sends no pulse, because it wants 200 ms of light first. **A refusal is no short reward, so the count never reaches three. An alert for "not ready for 70 s" may not come either if it goes by the line, which says `armed=1`.** So only the alert "ready but dark" shows this state.
    - **Who does what:** the kiosk's status line goes to its computer. wl-xcon reads it there (its XC-750, not built when wl-xarcade last heard), finds the state, settles by the totals and alerts. The kiosk's board never sees the line; it only sends pulses.
    - **Going on by the totals needs a new kind of request to the board:** one reward of N doses paced by time, 70 ms or more apart, asked for explicitly each time by wl-xcon, refused while the board sees light, with its own limits and stops unchanged, confirming nothing. **Its design goes to the lab's owner first,** after our bench measurements. Our condition: not while `encoder` is run anyway.
  - As wl-sync reports: **The reward button on the sync box doesn't work until the light is seen again.** Its board passes the task computer's requests on without waiting for the light. Whether the task program waits is for wl-xcon or wl-xarcade. The box reports this state on its own and stops nothing.
  - Text: "The pump is ready, but its light can't be seen. Check the light fiber, its plugs and the receiver. If they are in order, the pump's light has failed: have it repaired. Rewards go on without the exact time of each dose." Until your programs can go on, end it with: "No rewards until then: use the slow pump."
- **An alert for requests without a dose** (**new, our proposal; agreed on paper by wl-xcon, wl-sync and wl-xarcade, 2026-12-25:** the alert is wl-xcon's). If the pump's reward receiver is dead, it hears nothing, so it can't warn: the light says ready, `warn=none`, and no juice comes. `warn=input` covers only the part behind the receiver. **Raise the alert after three requests in a row, each followed by proved new lines (6) with `queued=0`, `armed=1` and the same four totals, whatever is booked.** Not only when they were settled as "not given": at the chair rig a missing dose stays "unknown" at first (6), and the alert could never come. A reward ends there at its first missing dose, so that is three rewards. **Whether rewards then stop too is for the owner;** it stands on wl-xcon's list. At the kiosk your alert after a short reward already covers it; the chair rig has none. Text: "The pump is ready, but it doesn't hear requests. Check the reward fiber and its plugs. If they are in order, use the slow pump and have this one repaired."
  - **What the sync box supplies for it, as wl-sync reports:** every request with its time, whether the light went dark after it, and the status lines. It also reports a request whose light is still on 350 ms later.
- **An alert for repeated supply tests that cut doses** (agreed on paper by wl-xcon, 2026-12-26). While `current` is run anyway, the pump may test its supply within a reward (8.6). Each time it can cut one dose, which is `unknown` and counts as given, with no `miss`. Every minute one, over 12 hours, would be up to about 47 mL on paper that the animal didn't get.
  - **Raise it when more than three times within an hour `why=test` came together with a rise of `unknown`.** Tests in a pause cut nothing and don't count: a healthy pump can reach six an hour.
  - **It blocks nothing.** The hour is counted from your record, so a restart of your program doesn't begin it afresh.
  - **It stays until a named person marks it as seen,** and comes again if it happens again.
  - It shows: "up to N mL recorded today may not have been given", beside the daily minimum.
  - For the chair rig, and for the kiosk too once its reader of the status line exists.
- **A switch that clears a lock** (the owner: "Or a switch in xcon"). **Agreed on paper, not built.** It is a serial message on a fourth fiber, as you proposed, with three changes (8.6). The full text and the reasons: specification, 4.3.1.
  - **Before it unlocks** ("In person or on camera"; this replaces "Look on camera, confirm" of the same day): a person confirms with their name that they looked at the animal and the juicer, there or on camera. This also works on a rig without a camera, if someone has gone to look. The name and the reason for the lock are recorded. The pump can't check any of this.
  - **Which locks:** all of them ("All from Xcon"), also `limit` and `extra`. No exception is left: every lock has a number.
- **At the kiosk your program tries again too.** Decided by the owner on 2026-12-25 in your dialog, as you report, for the kiosk only: after any short reward an alert, then 60 s and until the pump is ready, then on by itself; after three short rewards in a row, across all animals, no juice until a named person presses "Pump checked" (rewards given by hand count toward the three; one fully confirmed reward sets them back to 0); an alert only, when 5 of the last 20 rewards couldn't be confirmed. **Not decided for the chair rig.** **So that the two waits don't add up:** let yours begin at the miss, and ask again when it is over *and* `armed=1` *and* the board is ready. Then the time from try to try is the longer of the two. A `Nack` or a refusal while the pump waits is no short reward. The chair rig has only the pump's own tries.
- **Refuse a session if your largest reward is larger than the second number in `set=`,** or if a reward doesn't fit into the first.

### 8.6 The fourth fiber
**Agreed on paper by wl-xcon and wl-sync on 2026-12-24; the port is on every pump.** The owner said yes to the stop and to its lock after 2 s, as wl-sync reports; that is confirmed with the owner before anything is ordered.

9600 baud, 8N1. Dark is idle, light is a 0 bit. **`RUN`, `SET` and `CONFIRM`: agreed on paper by you the same day,** with name, second confirmation and record.

**The kiosk gets a sender: decided by the owner on 2026-12-26, as wl-xarcade reports.** It is part of its board's revision 2, fed from the kiosk computer's USB; not built. **When the kiosk may stop or unlock is open;** the owner decides it, with you. Until the sender works you can't clear a lock there, let the pump run anyway, change limits or stop PRIME.

**At the kiosk the stop light goes out if its computer falls asleep** (as wl-xarcade reports). After 2 s of light the lock stands and nothing is lost. A shorter stop was only a pause: the pump gets ready again after about 5 s. After waking, look for `why=stop`; if it doesn't stand, a person decides anew.

**The stop fiber's plug also fits the reward port** (new; the rules below are agreed on paper by you, for chair rigs and kiosks, and by wl-xarcade, 2026-12-26). If the two are swapped:
- **No juice from requests:** a reward pulse is far too short for a stop and is no message, and the light in a message, at most 0.94 ms, is too short for a request (2.9 ms). The pump says ready.
- **A stop gives one dose.** The pump then goes dark, `why=quiet`, while your light lasts, and gets ready again after it. It isn't a lock. **During PRIME or PURGE a stop gives no dose, and they go on.** Repeated stops give at most one dose each; the third within 10 minutes locks, `stuck`, not `stop`, but surely only from about 1.1 s of dark between them.
- **So, wherever a stop fiber is used: no reward until this session's own `HELLO` has counted, and again after any plug was pulled and put back.** Counted means: the first number of `rx` is another one than just before the `HELLO`, it isn't 0, and `boot` is the same. A number from before proves nothing.
- **It is no dead end** (your condition): repeat `HELLO` a few times. If it still hasn't counted, a named person who has looked at the fibers may go on for that session, with a standing alert: "The pump can't be stopped from here. Switch it off at the box." What a kiosk with nobody near does is open; you ask the owner.
- **If it didn't count, don't try to stop over the fiber at all:** tell staff to switch the pump off at the box.
- **When you end repeated stops** (new, not answered yet; it replaces the rule by the totals): **If `why=stop` doesn't stand after a stop, send `HELLO` in the dark before the next one,** at least 20 ms after the light. If it counts, the fiber is right: go on with the stops. If two in a row don't count although new lines arrive with the same `boot`, end the stops and tell staff to switch the pump off at the box. A rise of the totals alone ends nothing: when pulses go on by themselves, a right stop also ends a dose as `unknown`.
  - It fits into the dark of at most 3 s: 20 ms, the message, and a line that began at least 100 ms after it; that line has arrived after about 1.3 s at the latest. Judge no earlier line. A line with a new `boot`, or none, counts neither way: go on.
  - Doses that stops gave count as given, toward the upper limits only, not toward the daily minimum.
- **The sync box's reward fiber in the stop port:** its pulses do nothing there. If its light sticks on, the pump locks after 2 s with `why=stop`, though you sent none. Text for that case: "The pump was stopped, but not from here. Look which fiber is in its stop port, and whether its sender is stuck."
- Our ports have their names printed beside them. The stop fiber wears a sleeve in the lab's magenta (`#C9187B`) with the word STOP at both ends (the owner, 2026-12-26).

| You send | The pump |
|---|---|
| `UNLOCK lock=2718281829 why=limit *HH` | Does what CLEAR does, if number, reason and checksum all fit |
| `RUN fail=3141592653 why=memory hours=12 *HH` | Runs although these checks failed, for 1 to 12 hours. Only while `fail` isn't 0. **Refused if the number or the words aren't those of the line at that moment** |
| `RUN fail=3141592653 hours=0 *HH` | Ends it. **Needs the number only, and may be repeated until the line shows `force=0`** |
| `SET new=306,153,240 *HH` | Shows these limits in `new=`, with a number. Nothing changes yet. **Refused while the pump is pumping or doses are queued** |
| `CONFIRM new=306,153,240,1618033988 *HH` | Puts them in force, if values and number are exactly those of the line. Refused in the same cases |
| Steady light (a serial break) for at least 3 s | Stops after 50 ms, PRIME and PURGE included. **After 2 s it is locked,** `why=stop` |
| `HELLO *HH` | Only counts it: the test that the fiber works and sits in the right port. At the start of each session, and after any replugging; no reward before it has counted (below) |

**Changed against your proposal**
1. **The number comes from the pump.** The status line shows `lock=`, a new random number for every lock and for every reason added to it. You copy it. You store nothing, and an old message never fits again.
2. **A stop held for 2 s locks the pump** (the owner's yes, as wl-sync reports). Otherwise a restart of your computer would end the stop, and the pump would get ready with nobody having looked. So you needn't hold the light for minutes. Shorter light is only a pause; the pump gets ready again after about 5 s.
3. **A stop also ends PRIME and PURGE.**

**What you keep to**
- `why` in the message is copied from the locking words of the status line, in the same order; in `RUN` it is every one of the words `current`, `clock`, `encoder`, `memory`, `supply` that the line shows, those in `why` first, then those in `warn`; checks that are run anyway already are named again. **Both always stand complete in one line** (4.3). Checksum as there.
- **One message per confirmation, never repeated by the program,** none after a restart. The program never unlocks by itself.
- At least 20 ms of dark before the message; all of it within 500 ms.
- **The result is only in the status line.** `lock=0` within 100 ms: accepted; `armed=1` follows after about 5 s. No change within 2 s: refused or lost. Then a person looks and confirms again.
- A stop may be repeated and needs no confirmation. **Send it again until `why=stop` stands with a `lock` number,** or until two `HELLO` in between haven't counted (above). Once more isn't enough: a stop that begins and ends while the pump restarts sets no lock, and the second one can meet that too. The pump stands still in that time. **wl-sync sees no conflict with its at most 8 doses per press, as it reports.** **A repeated stop was simulated by wl-sync on 2026-12-25, not independently reviewed:** at most 4 doses from one press in a healthy box, 5 with one fault, 6 with the 206 pairs, and none in the last 20 s of a run. The first stop came within 1.5 s of the press, and our lock was assumed never to act.
  - **Between two stops at least 1 s of dark, never more than 3 s.** With the `HELLO` it is about 1.3 s. The pump takes at least 4.4 s after the light ends to get ready, so it can't get ready in between. 20 ms would be enough for it to tell the two apart; the 1 s is there so that you can see the line first. **Each stop is held for at least 3 s on its own:** two short ones don't add up to the 2 s of the lock. Two stops can't be read as one message or as `UNLOCK`: steady light is a broken letter, and that discards everything before it.
  - **If the line is silent during a stop:** repeat until a line shows `why=stop`, **or until a named person confirms having looked.** Tell staff at once to switch the pump off at the box; if it doesn't go off, to take the packs off their plates.
- With no status line there is no number, so no unlock. A stop still works.

**Run anyway** (the owner: "Yes, up to 12 hours (Recommended)")
- Only a named person, one message per yes. Copy `fail` and the words from the line, as above.
- **A check that fails later draws a new `fail`** and stops the pump, so an older message can't match. The new yes names all checks. **`hours` then holds for all of them, the older ones included: one end time, counted from the newest yes.**
- **It passes over readings only:** `current`, `clock`, `encoder`, `memory`, `supply`. `short` and `logic` are guards against a motor that can't be stopped, a short in its supply, or doses that can't be counted: `fail=0`, no run anyway. **While `current` is run anyway the pump tests its supply again:** when 10 minutes have passed without a new start, it goes dark for about 5 s in the first pause of 10 s without a request. **The same once after a battery pack was taken off or put on, at most once in 10 minutes. After 60 s of waiting for that pause, the next 90 ms with nothing turning, nothing waiting and no new request are enough** (both new, simulated, agreed on paper by you on 2026-12-26). So with requests that never pause, it is dark for 5 s about every 11 minutes, and what you send then is `refused`. Such a test cuts no reward at 70.8 ms from pulse to pulse, but it can cut one whose pulses are more than about 0.17 s apart. **It also tests at once, even within a reward, when that supply seems to fail** (it sags as if shorted, or the current reads far too high). If the sag was a false alarm, no new one for 60 s. **The line says `why=test` each time: no fault, it ends by itself,** unless the supply is shorted (`short`) or the test finds no healthy supply (`supply`). **That `supply` may be run anyway, but the test comes first at every start, and without a good result there is no juice.**
  - **What the totals say if it cuts off a reward:** a dose that was turning is in `unknown`, waiting ones are in `cancelled`, later requests in `refused`. So the totals still add up to the requests, and the reward settles as usual. **`unknown` counts as given in the daily total here too,** although the animal may not have got that dose. **It is not "possibly one dose more":** the cut dose stands in the totals already, and after the cut the shaft can coast by at most 0.02 mL. The dose isn't counted as a missing one: no `miss`, no longer wait.
- **It stands for its hours, also when the check passes in between.**
- `force=` shows the minutes left. **It survives a restart of the pump. Neither a restart nor a repeated message starts the time afresh:** each accepted `RUN` draws a new `fail`. Only a new yes with the number then shown does. If the memory is what failed, it ends at every restart.
- **The pump counts only the time it has power.** If it is switched off in between, the 12 hours last longer on the wall clock. **So please end it yourself 12 hours after the person's yes,** with `hours=0`. A program may do that alone: it only makes things stricter. **While `short` or `logic` stands, `fail` is 0 and this can't work;** the pump gives nothing then. Send it once `fail` is no longer 0, or somebody holds CLEAR at the box.
- At its end, and at its beginning, `fail` gets a new number. So an old message neither starts nor lengthens it, and to go on a person must say yes again.
- **`force=...b`: somebody chose it at the box.** The pump can't know who. Please ask for the name.
- With `encoder` run anyway, every dose is `unknown`: the light only says that the steps were made. **With a blocked shaft the animal gets nothing, and because unknown doses count as given, the daily minimum can look met for 12 hours.** **The owner: "Count them, but mark them".** They count as given, also toward the minimum. So before the person confirms, warn that the minimum can look met without any juice; mark the time as unproven in the record; show `given` and `unknown` apart, and keep the alert standing. An extra turn locks after about 0.04 mL at most, because the second chip counts the motor steps itself. **If that count has failed too** (`watch`), not seen: doses up to a quarter too large, and single doses up to about twice the size.
  - **`watch` together with `encoder` run anyway doesn't stop the pump.** You say so in your confirmation, keep the alert, and raise a new one if `watch` comes later (agreed on paper, as you report).
- It never lets pass the minute limit or a lock.

**New limits** (the owner: "Yes, from Xcon (Recommended)")
1. A named person enters the values. You send `SET`.
2. Within 100 ms the line shows `new=` with the values and a number. **Show the person the pump's own answer, not your input,** and ask again.
3. You send `CONFIRM` with exactly what `new=` says. `set=` shows the new limits, `new=0`, `conf` is one higher.

- It lapses after 60 s, at a restart, a lock, a failed check, **or as soon as a dose is accepted.** While the pump is locked, failed or pumping, or doses are queued, `SET` and `CONFIRM` do nothing. While it runs anyway they work, except with `memory`.
- A value above 330, 165 or 260, or below 30, 15 or 50, is refused: `new` stays 0 and the second number of `rx` rises.
- **At the box somebody can put the standard limits back** (CLEAR held at switch-on), also over a lower limit set for a small animal. You see `set=275,137,216` at once, `warn=lost` and a new `conf`. **You agreed to hold rewards while `set=` isn't what you last put in force:** you tell staff both sets of values, and go on once a named person accepts the pump's values or sends yours again. At the first contact a person confirms the values shown.

**Old, repeated or late messages change nothing** (simulated: `hardware/fast/sim/fourth_fiber.py`). An old `SET` can at most show a waiting value.

## 9. For wl-sync only

### 9.1 Light and pulses, against the slow pump's table 7.2
| | Before (table 7.2) | **Now** |
|---|---|---|
| Dark, single dose | 79-83 ms | **79-84 ms** |
| Dark, first of a run | 69-73 ms | **69-72 ms** |
| Dark, middle | 35-40 ms | **36-39 ms** |
| Dark, last of a run | 45-50 ms | **46-51 ms** |
| Dark, second dose after a late command | 45-63 ms | **46-84 ms** |
| Dark, first after the rest | 145-155 ms | **94-99 ms** |
| Dark, first after the rest and last of the run (a reward of 17) | - | **105-109 ms** |
| Light inside a run | 22.5 ms | **22.4-22.6 ms** |
| Longest dark of any healthy dose | - | **120 ms** |
| **Dark after every fault, stop, disarm, re-arm, power-up, and after PRIME or PURGE** | at least 3.0 s | **at least 3.4 s, tolerances included** |

- **Changed most:** the rest is now 50 ms instead of 100 ms.
- **Idle:** your button's 362-552 ms stays well above the 200 ms.
- **Your button's 5.9-13.3 ms (after your change; simulated in two separate sets of runs, not measured) and the task's 12.5 ms always count.** Its present 2.7-6.2 ms doesn't: a short press could be missed. A glitch must stay below 2.9 ms; 3.1 ms is the longest the filter may still ignore, so well under your 4 ms.
- Your button's 124 doses a minute (about 8 mL) pass the limit.
- **Time-paced trains from the task computer's card:** at least 70 ms apart, with `q250` only. At 70.8 ms at most 2 doses are unconfirmed, also over 255 doses.
- **PRIME and PURGE are dark for as long as they run (up to 13.0 s until the weighing, then about 14.4 s) and at least 3.4 s after.**
- **Your rule "a return after more than 2.96 s of dark is not a dose" holds.** The longest healthy dark is 120 ms, 2.84 s below it. Our shortest fault dark is 3.4 s, 0.44 s above it.

### 9.2 What you record
- **What the animal got is the rise in `given`** between two lines with `queued=0` and the same `conf`, `boot` and `fboot`. Across a change of one of them the volume is unknown.
- **Possibly one dose more.** If `why` or `warn` named `extra`, `moved`, `count`, `clock`, `logic` or `short` on any line since your last recorded volume, the pump may have turned up to one dose more than all totals show. Record that beside the volume.
- **Without the status line you record the volume as unknown.**
- The volume in `dose` is nominal, always marked `nom`. The weighed value belongs to wl-xcon.
- You accepted the status fields and the 512-byte buffer (2026-12-24). You log unknown words and pass them on, so words can be added later.

## 10. Where the three pages differ, and what is open

Listed, not decided here.

| Point | What the pages say |
|---|---|
| Longest dark a reader still counts | wl-xarcade 300 ms; `T_fault` 500 ms; wl-sync 2.96 s. All lie between the longest healthy dark and 3.4 s |
| "Possibly one dose more" | wl-xcon: since the last settled line. wl-sync: since the last recorded volume |
| What the animal got | wl-xcon: the difference in `given` between two lines of one chain. wl-sync: between two lines with `queued=0` |
| A missing dose | wl-xarcade reports "unknown". wl-xcon may book "not given" once it is proved |

These four are real differences in what each project counts or records. The reviewer found none that miscounts, because all "longest dark" limits lie between the longest healthy dark and the shortest fault dark, and `given` is an absolute total.

**Open**
- **Light times, pacing and calibration of `q200` and `q250s50`.** Until they are agreed, both stay unused.
- The limits after the weighing (wl-xcon).
- The fourth fiber (8.6): `UNLOCK`, the stop and `HELLO` agreed on paper, planned as fitted. `RUN`, `SET`, `CONFIRM` and the new fields: agreed on paper by wl-xcon, and so are the words that mean "possibly one dose more" (6). **Agreed on paper by wl-xcon on 2026-12-25, as it reports:** the words `phase`, `fill`, `short`, `logic`, `button`, `watch`, which checks `RUN` names, and one end time for all of them. **wl-sync has nothing against the new words, as it reports on 2026-12-25;** it passes them on unchanged. **wl-xcon has agreed on paper to what was new in this note as of commit 9997985, as it reports,** also to the wider meaning of `watch`; and on 2026-12-26 to `test` and the 1 s between two stops. wl-sync has agreed on 2026-12-25 to what came later the same day too (section 11). **The kiosk gets a sender (decided by the owner on 2026-12-26, as wl-xarcade reports); when it may stop or unlock is open.** The owner's yes to the stop is still to be confirmed. The times 50 ms and 2 s are to be checked against wl-xcon's arrival tests.
- The sync box's own stop, at most 8 pulses per press: reviewed at wl-sync and approved by the owner there, as wl-sync reports; now in its board's design and reviewed there, no board exists; still to be confirmed with the owner. The staff steps of 8.3 stay in any case. Its dose dial is not read back; software compares each press with the number staff enter.
- A maximum delay and a running count for the sync box's staff doses at the chair rig (between wl-xcon and wl-sync).
- The early end of a lost result (Stop, then Hello) hasn't been simulated; only the 90 s wait has.
- All light times are to be measured on the first real board, before any animal.

## 11. Changed since the three pages were agreed

"Agreed on paper" means: as their sessions report. From wl-sync it means for words in the line: nothing against them, it passes them on unchanged. From wl-xarcade, for `ports` and `input`: no objection. They read this note as of commit 9997985. What came later stands in rows of its own.

| Change, 2026-12-24 | Concerns |
|---|---|
| **2026-12-25, new, decided by the owner, agreed on paper by wl-xcon, wl-sync and wl-xarcade, 2026-12-25; the kiosk needs a new kind of request, whose design goes to the owner first:** an alert for "ready but dark": light dark for 3 s while every line says `armed=1`. **Rewards go on by the totals,** one at a time; until your programs can do that they stop and alert (8.5) | wl-xcon, wl-sync, wl-xarcade |
| **2026-12-25, new, agreed on paper by wl-xcon, wl-sync and wl-xarcade, 2026-12-25:** two warnings (4.3). `ports`: the supply of the pump's fiber ports is or was wrong. `input`: three requests came, and the dose logic heard none; no juice, use the slow pump | wl-xcon, wl-sync, wl-xarcade |
| **2026-12-25, new, agreed on paper by wl-xcon and wl-sync, 2026-12-25:** an alert when three requests in a row gave no dose and the totals stood still (8.5): a dead reward receiver, which the pump can't see **(wl-xarcade agrees to this alert too: at the kiosk it is covered)**. `logic` also when the dose logic never gets ready, `clock` also when the second chip's own clock has stopped (4.3) | wl-xcon, wl-sync |
| **2026-12-25, new, agreed on paper by wl-xcon and wl-sync, 2026-12-25:** `short` also when the motor's supply is shorted; while `current` is run anyway, about 5 s of dark at most every 10 minutes, in a pause (4.3, 8.6) | wl-xcon, wl-sync |
| **2026-12-26, agreed on paper by wl-xcon:** an alert when more than three supply tests within an hour have each cut a dose, at the kiosk too once its reader exists (8.5) | wl-xcon |
| **2026-12-26, agreed on paper by wl-xcon, for chair rigs and kiosks, and by wl-xarcade:** what happens when reward and stop fiber are swapped, and no reward before the session's own `HELLO` has counted; a named person may go on without it (8.6) | wl-xcon, wl-xarcade |
| **2026-12-26, decided by the owner, as wl-xarcade reports:** the kiosk gets a sender for the fourth fiber; when it may stop or unlock is open (8.6) | wl-xcon, wl-xarcade |
| **2026-12-26, agreed on paper by wl-xcon and wl-xarcade; wl-sync reports that nothing changes there:** both numbers of `rx` go on from 9999 to 1, never back to 0 (4) | wl-xcon, wl-xarcade, wl-sync |
| **2026-12-26, new, not answered yet:** a `HELLO` in the dark between two stops decides whether they go on; the totals alone end nothing (8.6) | wl-xcon, wl-xarcade |
| **2026-12-26, new:** pulses within a reward less than 0.15 s apart (8.3); what the kiosk does after its computer slept (8.6) | wl-xcon, wl-xarcade |
| **2026-12-26, agreed on paper by wl-xcon:** if the session's `HELLO` didn't count, no stop over the fiber; doses that stops gave count toward the upper limits only (8.6) | wl-xcon |
| **2026-12-26, agreed on paper by wl-xcon; wl-sync reports that nothing changes there:** the supply test also once after a battery pack was taken off or put on, at most once in 10 minutes; every test that is due waits at most 60 s for its pause of 10 s (8.6) | wl-xcon, wl-sync |
| **2026-12-25, later the same day, agreed on paper by wl-sync, and by wl-xcon on 2026-12-26:** the word `test` in `why`, in place of `wait`, while the pump tests its supply with `current` run anyway; that test also at once when the supply sags as if shorted (4.3, 8.6). 1 s of dark between two stops (8.6) | wl-xcon, wl-sync |
| **2026-12-25, later the same day, from wl-xcon's answer, agreed on paper by wl-sync:** what to do when the line is silent during a stop (8.6). The alert for three requests without a dose goes by the totals alone (8.5) | wl-xcon, wl-sync |
| **2026-12-25, new, agreed on paper by wl-xcon and wl-sync, 2026-12-25:** `supply` also when the motor's supply doesn't come up at the start, and when the supply of the fiber ports is too low, but not gone. Handling unchanged (4.3) | wl-xcon, wl-sync |
| **2026-12-25, new, agreed on paper by wl-xcon and wl-sync, 2026-12-25:** `current` also when more current flows than the two motor phases show; the text for `encoder` names the phase drive as a possible cause. Handling unchanged (4.3) | wl-xcon, wl-sync |
| **2026-12-25, new, agreed on paper by wl-xcon and wl-sync, 2026-12-25:** a stop is repeated **until** `why=stop` stands, not once (8.6) | wl-xcon, wl-sync |
| **2026-12-25, new, agreed on paper by wl-xcon and wl-sync, 2026-12-25:** the warning `switch` (5); `watch` also for a restart without effect; both restart counts rise together (4); what a silent line with a dark light can mean, and the text for staff (4, 8.5) | wl-xcon, wl-sync |
| **2026-12-25:** the sync box's own stop, at most 8 pulses per press; its dial is not read back; the 206 pairs belong to an earlier design, never built (8.3) | all |
| **2026-12-25:** rewards held while `set=` isn't what wl-xcon last put in force, agreed; the kiosk's rules after short rewards (8.5, 8.6) | wl-xcon |
| **2026-12-25:** the warning for a phase or rail current at the start is `phase`, no longer `current`. `current` in `warn` only means "run anyway" (4.3) | wl-xcon, wl-sync |
| **2026-12-25, with the pin plan:** the second chip counts the motor steps itself, so with a failed encoder a dose that is too large is found, unless that count has failed too (8.6). `watch` also reports that count (5) | wl-xcon, wl-sync |
| **2026-12-25:** with a failed encoder, single doses up to about twice the size may go unseen, not two thirds too large (8.6). **Since the pin plan only if the step count has failed too** (row above) | wl-xcon |
| **2026-12-25:** one end time for all checks that are run anyway, from the newest yes; `phase` says nothing about a dose (4.3, 8.6) | wl-xcon |
| **2026-12-25:** `RUN` names every failed check that the line shows, in `why` and in `warn` (8.6) | wl-xcon |
| **2026-12-25:** `fill` also after four fills within an hour and six within 4 hours, the owner's answer; a press then no longer darkens the light (3, 4.3) | wl-xcon, wl-sync |
| **2026-12-25:** `fill` comes only when a third press really comes within the 10 minutes, not as soon as two fills are used up (3, 4.3) | wl-xcon, wl-sync |
| **Correction in section 6:** `Nack(REPEATED)` doesn't mean "no pulse was sent", and also not "the doses are being given". Found by wl-xarcade's review and ours | wl-xcon, wl-xarcade |
| **After the third review:** `current` and `clock` split; new `short` and `logic`, which can't be run anyway (`fail=0`); new warnings `button`, `fill` and `watch`; `sensor` only warns; `encoder` also after two missing doses in a row (4.3, 5, 8.6) | all |
| Locks and failed checks always complete in one line; no fixed number of words any more; a warning is over when no line has named it for 15 s; longest line 500; `fw` at most 28 characters, `rx` up to 9999 (4; since 2026-12-26 it goes on to 1) | wl-xcon, wl-sync |
| "Possibly one dose more": `logic` and `short` added, `current` taken out (6, 9.2) | wl-xcon, wl-sync |
| `hours=0` needs the number only and may be repeated; "run anyway" stands even if the check passes; `SET` and `CONFIRM` refused while pumping; smallest limits (8.6) | wl-xcon |
| **Rewrite after the owner's principle** (no safety check may make the pump useless): | |
| Only `limit`, `extra`, `stop` and `stuck` lock. `stall`, `cuts`, `count`, `current`, `clock`, `memory` and `trip` no longer do; `trip`, `stall`, `air` and `preset` are gone (4.3) | all |
| After a missing dose the pump tries again without end, at growing intervals (5) | all |
| New fields `warn`, `set`, `new`, `fail`, `force` (4) | wl-xcon, wl-sync |
| `battery` and `float` only warn | wl-xcon, wl-sync |
| Run anyway, and limits from Xcon (8.6) | wl-xcon |
| **Words in section 6 and 6.2, not its rule:** "possibly one dose more" names words in `why` or `warn`; frozen totals end in `clock` or `logic`, not `count` | wl-xcon, wl-sync |
| No lock without a number any more: `lock=1` is gone (8.6) | wl-xcon |
| A stop by a held reward line is no longer planned; the `quiet` rule stays (8.3) | wl-xcon |
| Staff put the cap on the open reward port; packs off if the pump doesn't go off (8.3) | all |
| The status line begins with `XREWARD`, not `JUICER`; the longest line is 500 bytes, which is the ceiling | wl-xcon, wl-sync |
| The lock `stuck`, and `stop` (4.3) | all |
| `lock=` and `rx=` in the line; lock numbers are random (8.6) | wl-xcon, wl-sync |
| `wait` stands only alone (4.3) | wl-xcon, wl-sync |
| Only `q250` is supported | all |
| No 60 s wait after a restart; `history` has a new meaning; `limit` counts doses from before the restart | all |
| Wanted by the owner: daily total with a warning only, alert, a switch that clears a lock; an unknown dose counts as given (8.5) | wl-xcon |
| Nothing is weighed at a tube change | wl-xcon |
| New row: the dose after the rest that is also the last, 105-109 ms. Longest healthy dark 120 ms, not 110 | all |
| PRIME and PURGE: at most 15.7 mL a press, not about 20 | all |
| The `quiet` rule doesn't change without wl-xcon's yes | wl-xcon |
| Send 18 to 50 ms after the last rise; keep both counts; the short dark. The limits stay | wl-xarcade |
| Settled wording: at least 3.1 ms low between pulses; lines at most 1.1 s apart; at most 137 doses in one reward until the weighing | all |
