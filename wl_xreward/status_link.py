"""The status line's codec: format, parse, CRC-8 (plan 2026-11-07 Task 6).

The supervisor sends one line on the isolated, one-way status link at 115200 baud. The link has
no receive path: nothing the host sends, or fails to send, reaches the box, and nothing on the
line is evidence of delivery (only the witness line is). This module is the reference wl-xcon
reads; the interface note (plan Task 17) is written from it.

One line, ASCII:

    JUICER seq=<u32> armed=<0|1> why=<none|names> vbat=<V.VV|none> packs=<A>,<B>
    revs=<u32>[,unsaved] ovf=<u32>[,stuck] gen=<0-7> fw=<version> cfg=<text> *HH\\r\\n

(on one line, single spaces between fields, in this order).

- `HH` is CRC-8 (poly 0x07, init 0x00, no reflection, no final XOR), as two upper-case hex
  digits, over every byte before ` *`. `crc8(b"123456789") == 0xF4`.
- **When.** A line goes out at once when armed, the reasons or cfg change (a reason that comes
  and goes is a change), but never less than 50 ms after the last line began, and on the box
  never before the last line has finished (the core formats it a few bytes a millisecond while
  the UART sends it, and one flash write of the count can stall that), whichever is later: a
  change inside that time goes out on the first tick after it, carrying the state of that tick
  (and, in `why`, every reason since the last line). And a heartbeat about every 1000 ms, by
  the box's clock: on the box, at most about 1096 ms from the end of one line to the end of the
  next (the interface note, §4, has the figures). Treat 2500 ms of silence as unplugged or
  dead.
- `seq` is 0 on the first line after power-up or any MCU reset, +1 for each line, wrapping at
  2**32. A gap is a lost line; a restart at 0 is a reset.
- `armed` is the hardware ARM: the ARM gate (RUN_PERMIT AND PARK_N AND STALL_N; STALL_N since
  Step 9p) open AND ARM_SW asserted, as
  the box read and drove them on the tick that sent the line (plan reading R1).
- `why` lists every reason that withheld ARM on any tick since the previous line, in the order
  air, float, battery, preset, gate, announcing, stall, limit, prime: the reasons that hold now, and any that
  held and cleared in between, so a reason that lasted a single millisecond still reaches the line.
  A reason can therefore be reported up to 50 ms after it cleared (on the box up to about
  96 ms: the interface note, §4). `none` only while armed, and never a reason while armed: a
  reason that held only since the last line before an arm, and was not on that line, is on no
  line. `announcing` means a configuration frame was
  playing, or an arm or an announcement was due on the next tick.
- `stall`, `limit` and `prime` are policy generation 3's (Step 9u); a reader that does not know them
  refuses the line. `stall`, in place of `gate`: the gate has been closed for 10 ms or more
  with no STEP in it, as a latched stall closes it; PRIME clears it. PRIME, PURGE and the park step from their start,
  so they read `gate`. One line can carry both, from different ticks (`gate,stall`). It is a name, not a
  measurement: supervisor.gate_closure_step has the rule and the fiber draft its misreadings.
  `limit`: the doses do not match the requests, so the box stopped itself: a dose nobody asked
  for, one that did not end, none for a request, or a pump that turns while disarmed. The
  motor has no current, `PRIME` and `PURGE` included. It holds until the box is switched off and on; a reset of
  its processor does not clear it. **It is a fault in the box: do not send requests, and do not go on using it.**
  `prime`: `PRIME` or `PURGE` ran for 120 s (supervisor.PRESS_LIMIT_STEPS), so the box stopped the motor. It clears
  about half a second after the button is let go, and the line then reads `gate` until the next `PRIME`. If it stays
  with nobody at the buttons, a button's lead is shorted: switch the box off.
- `vbat` is the battery figure the box decides on, truncated to 10 mV. **It can be stale.** It
  is the mean of the rested readings in the last 1 s window that had enough of them, and it is
  held, unchanged, through windows that did not: a sustained burst of doses (4/s leaves no
  rested tick at all) or a window with too few rested samples. So during a session it may be
  many seconds old, and under a dose the pack is lower than it says. It is `none` before the
  first full window after a reset, and after a window whose rested ticks were mostly unread.
- `packs` (Step 9e, plan 2026-11-07 Task 6 post-completion change; an interface change carried
  by Task 17's note) is pack A's then pack B's voltage, each `V.VV` or `none`, read at that
  pack's fused node upstream of the ideal-diode OR and filtered exactly as `vbat` is (the same
  rested ticks, the same 1 s windows, the same staleness). **Reporting only:** nothing decides
  ARM on them; `battery` and ARM follow `vbat`, the ORed rail. A pack figure below 3.00 V
  means no pack or a blown fuse (1.00 V until Step 9m fix round 1, ruling R-L76); an empty
  slot reads up to about 0.5 V at 25 C and about 1.55 V at 66 C from controller and FET
  leakage, and a pack in operation (>= 6.4 V, the design's empty pack) at least about 6.0 V;
  a pack below that is outside operation, and calling it "no pack" is harmless since ARM
  follows `vbat`. So a reader tests the threshold, never `== 0.00`. The pack not supplying reads its
  open-circuit voltage, the one supplying reads loaded. A figure above 9.00 V is no reading (`none`), by the rule `vbat` follows.
- `revs` is revolutions since the last tube reset (persisted across resets). `,unsaved` (plan
  2026-11-07 Task 15; Task 6 review 1) means the box's last write of the count to its flash
  log failed, so the count a reset would resume from is behind this one (the last count saved,
  or 0). A failed write of the firmware's identity at boot does not set it. It
  clears when a later write of the count succeeds: the next one is at most 100 revolutions
  later (REVS_PERSIST_EVERY) or at a tube reset. A failed write is never retried in a loop; a
  mark that stays through several hundred revolutions is a flash fault. Like `,stuck`, it is
  reported, never a reason to withhold ARM, and its change alone does not send a line: it is on
  the next one (within the 1000 ms heartbeat).
- `ovf` counts reward-queue overflow latch sets this session (from 0 at every reset). A blocked
  reward edge within about 5 ms of a counted one, or inside a flash stall that stretches its
  clear, merges into it, so `ovf` can undercount bursts; it never overcounts. `,stuck` means the
  latch still read set on the tick its clear ended: a hardware fault (OVERFLOW_EVENT_N stuck LOW,
  or the PB13 path stuck HIGH), not further overflows. It is reported, never a reason to
  withhold ARM.
- `gen` is the policy generation (0 = an untagged development build); `fw` the firmware's full
  version and git hash.
- `cfg` is the configuration the DIP word and the bypass link give now:
  `<N>rev,<air|noair>,<float|nofloat>`, or `bad:<steps>` for an illegal preset.
"""
from __future__ import annotations

import re
from dataclasses import dataclass

from wl_xreward.witness import JuicerConfig

STATUS_PREFIX = "JUICER"
# The longest line the box can send is LONGEST_LINE_LEN; REPORT_MAX_LEN is the cap a reader and
# the firmware's buffers are sized to, with room for fields to come (Task 6 review 1: the real
# limit is about 576 bytes, what 115200 8N1 sends in the 50 ms between two lines).
REPORT_MAX_LEN = 256         # 208 until plan 2026-11-07 Task 15; 192 before Step 9e's `packs=`
LONGEST_LINE_LEN = 234       # 216 + Step 9u's `,stall`, `,limit` and `,prime`; 208 + Task 15's `,unsaved` (8)
FW_VERSION_MAX_LEN = 32
WHY_NAMES = ("air", "float", "battery", "preset", "gate", "announcing", "stall", "limit",
             "prime")
U32_MAX = 0xFFFF_FFFF
VBAT_LINE_MAX_MV = 9999      # V.VV: one digit of volts
OVF_STUCK_MARK = "stuck"
REVS_UNSAVED_MARK = "unsaved"

_U32 = r"(0|[1-9][0-9]{0,9})"
_FW = r"[0-9A-Za-z.+_-]{1,%d}" % FW_VERSION_MAX_LEN
# 1 to 4 revolutions (supervisor.MIN_REVOLUTIONS..MAX_REVOLUTIONS), or the 16-bit DIP word.
_CFG = r"[1-4]rev,(?:air|noair),(?:float|nofloat)|bad:(?:0|[1-9][0-9]{0,4})"
DIP_WORD_MAX = 0xFFFF
_WHY = "none|" + "(?:" + "|".join(WHY_NAMES) + ")(?:,(?:" + "|".join(WHY_NAMES) + "))*"
_V = r"(none|[0-9]\.[0-9][0-9])"
_LINE = re.compile(
    (rf"{STATUS_PREFIX} seq={_U32} armed=([01]) why=({_WHY}) vbat={_V} packs={_V},{_V} "
     rf"revs={_U32}(,{REVS_UNSAVED_MARK})? ovf={_U32}(,{OVF_STUCK_MARK})? gen=([0-7]) "
     rf"fw=({_FW}) cfg=({_CFG}) "
     r"\*([0-9A-F]{2})\r\n").encode("ascii"))
_FW_RE = re.compile(_FW)
_CFG_RE = re.compile(_CFG)


def crc8(data: bytes) -> int:
    """CRC-8, polynomial 0x07, initial value 0x00, no reflection, no final XOR."""
    crc = 0
    for byte in data:
        crc ^= byte
        for _ in range(8):
            crc = ((crc << 1) ^ 0x07) & 0xFF if crc & 0x80 else (crc << 1) & 0xFF
    return crc


def _check_int(name: str, value, lo: int, hi: int) -> None:
    if type(value) is not int:
        raise TypeError(f"StatusReport.{name} must be an int, got {value!r}")
    if not lo <= value <= hi:
        raise ValueError(f"StatusReport.{name} must be in [{lo}, {hi}], got {value!r}")


def fw_version_fits(fw) -> bool:
    """Can the line carry this firmware version: 1 to 32 of [0-9A-Za-z.+_-]?"""
    return type(fw) is str and _FW_RE.fullmatch(fw) is not None


@dataclass(frozen=True)
class StatusReport:
    """One line's content. `vbat_mv` None is `none`; a figure is printed truncated to 10 mV, so a
    parsed one is a multiple of 10, and so are `pack_a_mv` / `pack_b_mv` (`packs=`, Step 9e).
    `ovf_stuck` is the `,stuck` mark on `ovf` (Task 4 review 1, H-4), `revs_unsaved` the
    `,unsaved` mark on `revs` (plan 2026-11-07 Task 15). A report with ARM on and a reason is
    refused: the line never says both."""
    seq: int
    armed: bool
    why: int
    vbat_mv: int | None
    revs: int
    ovf: int
    gen: int
    fw: str
    cfg: str
    ovf_stuck: bool = False
    pack_a_mv: int | None = None
    pack_b_mv: int | None = None
    revs_unsaved: bool = False

    def __post_init__(self) -> None:
        for name in ("armed", "ovf_stuck", "revs_unsaved"):
            if type(getattr(self, name)) is not bool:
                raise TypeError(f"StatusReport.{name} must be a bool, got {getattr(self, name)!r}")
        _check_int("seq", self.seq, 0, U32_MAX)
        _check_int("why", self.why, 0, (1 << len(WHY_NAMES)) - 1)
        for name in ("vbat_mv", "pack_a_mv", "pack_b_mv"):
            if getattr(self, name) is not None:
                _check_int(name, getattr(self, name), 0, VBAT_LINE_MAX_MV)
        _check_int("revs", self.revs, 0, U32_MAX)
        _check_int("ovf", self.ovf, 0, U32_MAX)
        _check_int("gen", self.gen, 0, 7)
        if not fw_version_fits(self.fw):
            raise ValueError(f"StatusReport.fw must be 1-{FW_VERSION_MAX_LEN} of "
                             f"[0-9A-Za-z.+_-], got {self.fw!r}")
        if (type(self.cfg) is not str or _CFG_RE.fullmatch(self.cfg) is None
                or (self.cfg.startswith("bad:") and int(self.cfg[4:]) > DIP_WORD_MAX)):
            raise ValueError(f"StatusReport.cfg is not a configuration text: {self.cfg!r}")
        if self.armed and self.why:
            raise ValueError(f"a line never reports a reason while ARM is on: why={self.why}")


def config_text(config: JuicerConfig | None, preset_steps: int) -> str:
    """`<N>rev,<air|noair>,<float|nofloat>` for the configuration the box would announce, or
    `bad:<steps>` when the DIP word is no legal preset (config None)."""
    if config is None:
        return f"bad:{preset_steps}"
    return (f"{config.revolutions_per_dose}rev,"
            f"{'air' if config.air_sensor_fitted else 'noair'},"
            f"{'float' if config.float_switch_fitted else 'nofloat'}")


def why_text(why: int) -> str:
    names = [name for k, name in enumerate(WHY_NAMES) if why >> k & 1]
    return ",".join(names) if names else "none"


def vbat_text(mv: int | None) -> str:
    """Volts to two decimals, truncated (never rounded up: 6699 mV is 6.69, under 6.70)."""
    return "none" if mv is None else f"{mv // 1000}.{(mv % 1000) // 10:02d}"


def _volts_mv(text: str) -> int | None:
    """`V.VV` back to mV (a multiple of 10), or None for `none`."""
    return None if text == "none" else int(text[0]) * 1000 + int(text[2:]) * 10


def format_status_line(r: StatusReport) -> bytes:
    body = (f"{STATUS_PREFIX} seq={r.seq} armed={int(r.armed)} why={why_text(r.why)} "
            f"vbat={vbat_text(r.vbat_mv)} "
            f"packs={vbat_text(r.pack_a_mv)},{vbat_text(r.pack_b_mv)} revs={r.revs}"
            f"{',' + REVS_UNSAVED_MARK if r.revs_unsaved else ''} "
            f"ovf={r.ovf}{',' + OVF_STUCK_MARK if r.ovf_stuck else ''} gen={r.gen} fw={r.fw} "
            f"cfg={r.cfg}").encode("ascii")
    line = body + b" *%02X\r\n" % crc8(body)
    if len(line) > REPORT_MAX_LEN:
        raise ValueError(f"a status line of {len(line)} bytes is over {REPORT_MAX_LEN}")
    return line


def parse_status_line(line: bytes) -> StatusReport:
    """The report a line carries. Raises ValueError on a bad checksum or on anything that is not
    exactly the line format_status_line makes."""
    m = _LINE.fullmatch(line)
    if m is None:
        raise ValueError(f"not a status line: {line!r}")
    body = line[:line.rindex(b" *")]
    if int(m.group(14), 16) != crc8(body):
        raise ValueError(f"bad checksum: {line!r}")
    seq, armed, why, vbat, pack_a, pack_b, revs, unsaved, ovf, stuck, gen, fw, cfg = (
        g.decode("ascii") if g is not None else None for g in m.groups()[:13])
    names = why.split(",") if why != "none" else []
    if names != [n for n in WHY_NAMES if n in names]:      # each once, in the plan's order
        raise ValueError(f"reasons out of order or repeated: {why!r}")
    report = StatusReport(
        seq=int(seq), armed=armed == "1", why=sum(1 << WHY_NAMES.index(n) for n in names),
        vbat_mv=_volts_mv(vbat), revs=int(revs), ovf=int(ovf), gen=int(gen), fw=fw, cfg=cfg,
        ovf_stuck=stuck is not None, pack_a_mv=_volts_mv(pack_a), pack_b_mv=_volts_mv(pack_b),
        revs_unsaved=unsaved is not None)
    if format_status_line(report) != line:
        raise ValueError(f"not in canonical form: {line!r}")
    return report
