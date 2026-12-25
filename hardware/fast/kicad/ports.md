# Sheets 7 to 10: everything that leaves the board

Task 7 of [the schematic plan](../../../docs/superpowers/plans/2026-12-24-fast-schematic.md). **On paper only.** [V] read in the maker's sheet, [C] calculated by `../gen/check_ports.py`, [K] our choice, [A] assumed.

Sheets: `7-fibers`, `8-encoder-buttons`, `9-sensors`, `10-speaker`, written by `../gen/gen_sheet7.py` to `gen_sheet10.py`. Sheet 10 counts its parts from 951.

## Fibers
| | Value | Limit |
|---|---|---|
| Current of light and status, 43 Ω 1 %, rail 4.80 to 5.13 V | 62 to 86 mA [C] | light stated from 60 mA, 100 mA at the most [V] |
| Heat in the 43 Ω | 0.31 W | 1 W |
| Gate of the transmitter's transistor, on | at least 4.0 V (light), 2.77 V (status) | 48 mΩ at 2.5 V [V] |
| Launched into 50/125 µm fiber | −19.8 to −10.8 dBm, as in the slow design: same resistor, same parts | receiver: −24 to −10 dBm [V] |
| Request and fourth fiber, light | 0.50 V at the receiver, 0.60 V at the FPGA with its leak | below 0.8 V |
| The same, dark, with the full 250 µA | 2.85 V | 2.38 V |

**Transistor AO3400A, not the BSS138:** 30 V and 4.7 A at 70 °C. The BSS138 bears 0.2 A and its resistance isn't known well enough at 3 V.

### Each 5 V missing alone
| State | Light and status | Requests |
|---|---|---|
| **Chips' 5 V gone, ports' there** | **Dark.** 10 kΩ hold both gates at 11 mV; the transistor needs 0.65 V [C] | Both chips are off |
| Ports' 5 V gone, chips' there | Dark: the transmitters have no supply. Up to 5.13 V at the gate, 12 V allowed [V] | **A receiver without supply isn't described in its sheet.** Taken as dark [A]. To be measured on the first board, also while the rail rises and falls |
| **16.8 V on the ports' rail, chips' 5 V gone** | Dark, 11 mV as above; 16.8 V across the transistor, 30 V allowed | Both chips are off |
| 16.8 V on the ports' rail, chips working | See below | The line stays at 3.4 V or below |

**16.8 V on the ports' rail and the light.** The LED then gets about 0.35 A, three and a half times its limit, and the 43 Ω about 5 W instead of 1 W. **Both break, and the resistor can burn.** The transistor doesn't: it carries that current, bears the voltage, and nothing leads from that rail to its gate. So it still turns the light off when the chips say so. 

**The rule, decided 2026-12-25:** `V5P_SENSE` (47 and 2.2 kΩ, both 0.1 %) at 6 to 20 V on the rail: light and status go dark within 100 ms and stay dark. Above 20 V it can't be true (2.2 kΩ open reads full scale): only the warning `ports`, so a wrong reading doesn't darken a healthy pump. A transmitter's transistor shorted as well would be a second fault.

**What isn't covered:** a transistor that is itself shorted keeps its light on, at healthy 5 V as well. That is the row "light output stuck on" in section 8 of the specification: no dark, so no count.

### The clamp at the request and the fourth fiber
A destroyed receiver may put its supply on its output. **A BSS138 in the line, its gate on the FPGA's 3.3 V, stops it.** It passes a low, but nothing above 3.3 V less its threshold.

| At the receiver's output | Line | FPGA | Microcontroller | Allowed at the FPGA |
|---|---|---|---|---|
| 5.13 V | 3.40 V | 3.40 V | 3.40 V | 3.75 V [V] |
| 16.8 V | 3.40 V | 3.40 V | 3.40 V | 3.75 V |

- **Why no diode to 3.3 V:** with a resistor small enough for a good low, 0.1 A would flow into the FPGA's supply and lift it. Through the transistor no current flows.

### Two pull-ups at the request and at PRIME
**One open joint must not leave a line floating that can give juice.** With a single pull-up open, nothing holds `REQ` high; next to the motor it could wander, and both chips would read the same "requests" (review 14). So **2 × 2 kΩ side by side at `REQ` (R701, R702) and `BTN_PRIME` (R808, R809).** Leaks and limits for all temperatures, 1 % more for heat up to 60 °C [C]:

| | High, FPGA / microcontroller | Low | Current | High again after |
|---|---|---|---|---|
| Wanted | 2.0 / 2.45 V | 0.8 V | 8 mA, the receiver's stated low | the filters: 3 ms |
| `REQ`, both | 2.74 / 2.82 V | 0.64 V | 3.5 mA | 30 µs |
| `REQ`, one open | 2.49 / 2.57 V | 0.62 V | 1.7 mA | 48 µs |
| `PRIME`, both | 2.99 / 2.99 V | 0.45 V | 3.5 mA | 0.2 µs |
| `PRIME`, one open | 2.98 / 2.98 V | 0.28 V | 1.7 mA | 0.5 µs |

- **Nobody notices one open pull-up;** the pump works on with the other.
- With one open **and** a broken FPGA, two faults, the microcontroller still reads 2.47 V at `PRIME`, just enough.
- **For the layout:** the two apart from each other, each with its own copper to the line and to 3.3 V, not in one row on one track.
- The others keep one: an open one gives at worst the lock `stop` (`FOURTH`) or the pump running backwards (`PURGE`).

### Notes
- The series resistors are the 10 and 22 kΩ at the two chips (sheets 5 and 6).
- The link of the fourth fiber stands on the receiver's side. Pulled: dark for both chips.

## Encoder
- **5 V through a MIC2091-1:** it limits at 100 to 250 mA, switches off after 5 to 20 ms and tries again after 30 to 90 ms [V]. A resistor can't do it: small enough for the encoder's 4.5 V, it would let 0.5 A through and overheat the regulator.
- The encoder gets at least 4.78 V at 16 mA [C]; it needs 4.5 V [V]. **Its current at power-on isn't in the sheet.** Above 100 mA the switch would try again and again; to be seen on the first board.
- **If something outside lifts the encoder's 5 V above ours, the switch turns off and stays off** until the power goes off and on [V]. It shows as `encoder`.
- Lines: 1 kΩ and 680 pF, 0.7 µs, then two Schmitt inverters in a row. Plug out: 10 kΩ hold all three low.
- Plug: 1 = 5 V, 2 = ground, 3 = A, 4 = B, 5 = Z. **The encoder's own plug has other numbers:** 6 = +5 V, 4 = ground, 10 = A, 8 = B, 12 = Z [V, AMT112S].

## Buttons and float
Each wire: clamp SM05, 100 Ω, BSS138 as above, pull-up. So a wire at 5 or 16.8 V does nothing **to the chips.** The clamp is another matter: at 16.8 V with real current behind it an SM05 burns, mostly to a short (see the table of wires).

- **Pull-ups:** 1 kΩ for `PURGE` and `PURGE_LATCH`, 2 × 2 kΩ for `PRIME` (see [`chips.md`](chips.md)); 2 kΩ for `CLEAR` and the float.
- **Pressed:** 0.35 V, 3.1 mA; `CLEAR` and float 0.18 V, 1.6 mA [C].

**Plugs of one size can't be mixed up to any effect.** Their contacts close different pins; the check exchanges each pair.

| Plug | Size | Contacts close |
|---|---|---|
| `PRIME` and `PURGE` | XH, 4 | 1-2 and 3-4 |
| `CLEAR` | XH, 4 | 2-3 |
| `PURGE` that stays in | XH, 3 | 2-3 |
| Power button | XH, 3 | 1-3 |
| Float | XH, 2 | 1-2 |
| Knob and sounder | XH, 5 | |

## Temperature
10 kΩ to the microcontroller's 3.3 V, sensor to ground, 2.2 kΩ and 100 nF to the pin, BAT54S at the pin.

| | −20 °C | 25 °C | 60 °C | 90 °C | 125 °C | Open | Shorted |
|---|---|---|---|---|---|---|---|
| Reads | 3.02 V | 1.65 V | 0.65 V | 0.28 V | 0.11 V | 3.3 V | 0 V |

So: above 3.15 V or below 0.08 V the sensor is broken. The leak of the BAT54S isn't in these figures: hot, up to about 35 mV [A, review 12], so the bracket can read about 3 °C too cold at 75 °C.

## Speaker
As in section 3.7 of the specification, with 220 kΩ at the amplifier's input, so that an open wiper is silent.

**A gain of 2.8 at the amplifier, 18 and 10 kΩ, gives the 53 dB the specification asks for** [C, from the sheet's 84 dB]. As a follower it gave 44: 10 kΩ ahead of a 10 kΩ knob halve the voltage, and the microcontroller's output reaches only to 0.2 V from its rails [V].

- **4.1 V peak to peak at the amplifier,** typical; 51 to 54 dB with the spread of knob and supplies. The sounder's own spread comes on top.
- **The firmware sets the tone's size, once per board.** In the worst corner its top would need 4.89 V, and the amplifier has 4.65: it would clip and ring in the recordings.

| Fault | What happens |
|---|---|
| **18 kΩ open** | **A square wave, about 56 dB: 3 dB above the limit of 3.7.** The knob hardly turns it down. Heard by staff; the tone's size in the firmware changes nothing |
| 10 kΩ shorted | The same |
| 10 kΩ open, or 18 kΩ shorted | Follower: 44 dB |

**For section 3.7, by its author:** "op-amp follower" becomes "op-amp with a gain of 2.8"; "53 dB is the electrical limit" holds for a whole board only, and 56 dB with that resistor open; the tone's size is a setting per board. The booth test should allow for the 3 dB.

## Every outside wire shorted
**The worst case is shown: the box taken as 0 V.** It is joined to the board's ground only through 1 MΩ and 10 nF (top sheet), so a single wire that touches the box does nothing. Each plug alone; two faults at once aren't in the table.

| Wire | To 0 V or the box | To 5 V | To 16.8 V, a pack's or the motor's wire | To its neighbour in the plug |
|---|---|---|---|---|
| Encoder 5 V | The switch limits; the chips' 5 V stays. `encoder` | nothing | Clamp and encoder destroyed. **The switch bears 6 V;** if it breaks too, the chips' 5 V may be lifted, as in the table of [`power.md`](power.md) | Ground: as to 0 V |
| Encoder ground | nothing | as 5 V to ground | The pack is shorted through the board's ground: its fuse opens | A: that channel stands still, `encoder` |
| Encoder A, B, Z | The channel stands still, `encoder`. **The encoder's own output isn't rated for a short:** 15 mA at the most [V]; the encoder may break, the board doesn't | the same | Clamp and that output destroyed; if the clamp opens, the Schmitt inverter too, 1.7 mA through 1 kΩ. `encoder` | A to B or B to Z: wrong counts, `encoder` |
| **`PRIME`** | **Counts as pressed: about 14 to 16 mL, once** (section 8) | Reads released; the button does nothing | **The clamp burns, mostly to a short: then as 0 V, one fill of 14 to 16 mL.** If it opens: released | Ground: as to 0 V |
| `PURGE` | Counts as pressed: the pump runs backwards, with the same limit | Released | As `PRIME`, but backwards | Ground: as to 0 V |
| `PURGE` that stays in | The same | Released | The same | Ground: as to 0 V. Pin 1 is open |
| `CLEAR` | Counts as held; more than 10 s don't count (section 8) | Released | Clamp burnt: as held | Ground: as to 0 V. Pins 1 and 4 are open |
| Power button | The box can't be switched off; take the packs off | The box is on | The box goes off, or doesn't switch on | Its neighbour is open |
| Temperature | Reads 0 V: `sensor`, 0.3 mA | At most 3.75 V at the pin, 0.2 mA: `sensor` | At most 3.75 V, 1.3 mA through its 10 kΩ and up to 6 mA through 2.2 kΩ: `sensor` | Its neighbours are open |
| Float | "Juice there": the empty bottle isn't reported | "Empty": a warning only | Clamp burnt: "juice there" | Ground: as to 0 V |
| Knob, loud end | Silent; 0.3 mA from the microcontroller | A loud or no tone; at most 0.2 mA to the pin's clamp | Clamp burnt: silent | Wiper: full volume |
| Knob, wiper | Silent | Silent | Clamp burnt: silent. If it opens, the amplifier too | Ground: silent |
| Knob, ground | nothing | as 5 V to ground, below | as the encoder's ground | Sounder: distorted or no tone |
| Sounder | Silent, at most 5 mA through 1 kΩ | Silent, at most 5 mA | About 12 mA through 1 kΩ: the amplifier may break. Silent | Ground: silent |

**5 V leaves the board only in the encoder's plug,** behind the limiter. So a wire "to 5 V" can take at most 250 mA from us.

**No wire to 0 V, to 5 V or to its neighbour harms a part of the board** [C for the levels, argued for the rest]. **A wire at 16.8 V burns its clamp.** None gives more juice than section 8 allows: one fill. The speaker's plug stands at least 80 mm from the nearest button's plug; `place.py` checks it.

**Wires of two cables touching** weren't calculated one by one. The chips bear 16.8 V on every button wire and the float's, the clamps don't. A speaker wire on `PRIME`'s is in section 8.

### The power button's wire on another button's wire
It hangs on the packs through 4.7 and 120 kΩ and has no clamp of its own. The current is too small to burn anything, but two things happen:

| Power button | The touching wire | Effect |
|---|---|---|
| Off | Held at 6 to 7 V by the SM05: reads released | **The main switch stays on:** 9 V at its gate with full packs, 4.5 V at 12 V [C]. The box can't be switched off; take the packs off |
| On, or switched on again | 0 V: pressed | **The power button works as `PRIME`, `PURGE` or `CLEAR` too.** At `PRIME` one fill, 14 to 16 mL. The rules for two, four and six fills hold |

The float's wire does the first; its 0 V reads "juice there".

**Made less likely without a new part** [proposal, in the placement trial]:
- **The power button's plug stands by itself,** right below its button (board X 116 to 128), at least 40 mm from the nearest plug of a button or the float; `place.py` checks it. The other buttons' cables leave to the left, this one goes straight up: they never cross.
- **The pin order stays:** 1 and 3, with the open pin between. Ground there would only turn a slipped strand into "can't be switched off".
- **For the build:** this cable apart from all others, its two wires twisted, a sleeve on each lug of the button.

## What the script checks
Parts and connections against a list written by hand; current and gate levels; both rails missing; both receivers and all buttons at 5 and 16.8 V; low and high levels; temperature; every wire shorted; plugs exchanged. **Not in it: burning clamps;** those cells are argued. **`--selftest` plants 25 faults; each is found.**

## For the first board
1. What a receiver reads without its 5 V, while it rises and falls, slowly and fast, and while it flickers: no light for 3 ms.
2. The encoder's current at power-on.
3. Received light at the far end: at least −22.5 dBm at the installed length.

## Fiber, for the build
**Only 50/125 µm fiber (OM2 to OM4, ST plugs). At the far end 2.7 dB are left** for the whole length and its plugs: −19.8 dBm launched at worst, −22.5 wanted. 62.5/125 (OM1) takes in more light and can overdrive the receiver (limit −10 dBm).
