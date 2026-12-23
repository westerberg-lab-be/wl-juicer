"""Join GND's outer pours and pads to the two GND planes. Run by route_juicer.py in KiCad's own Python:

    KICAD_PYTHON stitch_gnd.py [--every-pad] IN.kicad_pcb OUT.kicad_pcb

A router lays GND as if it were any net. Here every piece of the outer pours that has no via or
through-hole pad of its own gets one via, and every surface pad KiCad still reports open gets one beside
it with a short track. A via goes only where it clears every other net on all four layers, stands off
every pad (none in a pad), and keeps out of the rule areas and of the other nets' pours, so that it
cuts no power copper. Then KiCad fills the zones. --every-pad, run before the rest is routed, gives each
surface GND pad that has no GND via within 1.5 mm its own while there is room for it.
"""
import json
import math
import os
import subprocess
import sys
import tempfile

import pcbnew

MM = pcbnew.FromMM
VIA, DRILL, TRACK = 0.5, 0.2, 0.25                      # juicer_routing.VIA_SMALL
CLEAR, PAD_OFF, HOLE, EDGE = 0.2, 0.1, 0.25, 0.5       # mm: to another net (or its class's, if more), to any pad, hole to hole, to the edge
REACH = 3.0                                             # mm, the farthest via from its pad
CLI = "kicad-cli"


def clear(item, layer):
    return max(MM(CLEAR), item.GetOwnClearance(layer))


class Stitch:
    def __init__(self, board):
        self.b = board
        self.gnd = board.FindNet("GND").GetNetCode()
        self.layers = [pcbnew.F_Cu, pcbnew.In1_Cu, pcbnew.In2_Cu, pcbnew.B_Cu]
        self.plane = next(z for z in board.Zones() if z.GetZoneName() == "GND plane")
        self.pads = [p for f in board.GetFootprints() for p in f.Pads()]
        self.shut = [z for z in board.Zones() if (z.GetIsRuleArea() and z.GetDoNotAllowVias())
                     or (not z.GetIsRuleArea() and z.GetNetCode() != self.gnd)]
        edge = pcbnew.SHAPE_POLY_SET()
        board.GetBoardPolygonOutlines(edge, True)
        edge.Deflate(MM(EDGE) + MM(VIA) // 2, pcbnew.CORNER_STRATEGY_CHAMFER_ALL_CORNERS, MM(0.01))
        self.inside = edge

    def near(self, x, y, r):
        box = pcbnew.BOX2I(pcbnew.VECTOR2I(int(x - r), int(y - r)), pcbnew.VECTOR2I(int(2 * r), int(2 * r)))
        return ([t for t in self.b.GetTracks() if t.GetBoundingBox().Intersects(box)],
                [p for p in self.pads if p.GetBoundingBox().Intersects(box)])

    def via_ok(self, at, tracks, pads):
        r = MM(VIA) // 2
        disc = pcbnew.SHAPE_CIRCLE(at, r)
        for z in self.shut:
            if z.Outline().Collide(at, r + MM(CLEAR)):
                return False
        if not self.inside.Contains(at):
            return False
        for t in tracks:
            if t.Type() == pcbnew.PCB_VIA_T:
                d = math.dist((t.GetPosition().x, t.GetPosition().y), (at.x, at.y))
                if d < t.GetDrillValue() / 2 + MM(DRILL) / 2 + MM(HOLE):
                    return False
            if t.GetNetCode() != self.gnd and any(
                    t.IsOnLayer(la) and t.GetEffectiveShape(la).Collide(disc, clear(t, la)) for la in self.layers):
                return False
        for p in pads:
            off = MM(PAD_OFF) if p.GetNetCode() == self.gnd else clear(p, p.GetPrincipalLayer())
            if p.HasHole():
                off = max(off, MM(HOLE))
            if any(p.IsOnLayer(la) and p.GetEffectiveShape(la).Collide(disc, off) for la in self.layers):
                return False
            if p.HasHole() and p.GetEffectiveHoleShape().Collide(disc, MM(HOLE)):
                return False
        return True

    def track_ok(self, a, c, layer, tracks, pads):
        seg = pcbnew.SHAPE_SEGMENT(a, c, MM(TRACK))
        for z in self.shut:
            if z.IsOnLayer(layer) and z.Outline().Collide(pcbnew.SEG(a, c), MM(TRACK) // 2 + MM(CLEAR)):
                return False
        return not any(i.GetNetCode() != self.gnd and i.IsOnLayer(layer) and i.GetEffectiveShape(layer).Collide(seg, clear(i, layer))
                       for i in [*tracks, *pads])

    def add_via(self, at):
        v = pcbnew.PCB_VIA(self.b)
        v.SetPosition(at)
        v.SetWidth(MM(VIA))
        v.SetDrill(MM(DRILL))
        v.SetNetCode(self.gnd)
        self.b.Add(v)

    def add_track(self, a, c, layer):
        t = pcbnew.PCB_TRACK(self.b)
        t.SetStart(a)
        t.SetEnd(c)
        t.SetWidth(MM(TRACK))
        t.SetLayer(layer)
        t.SetNetCode(self.gnd)
        self.b.Add(t)

    def islands(self):
        """One via in every piece of an outer pour that has no way to the planes of its own."""
        done = 0
        for layer in (pcbnew.F_Cu, pcbnew.B_Cu):
            polys = self.plane.GetFilledPolysList(layer)
            for i in range(polys.OutlineCount()):
                piece = pcbnew.SHAPE_POLY_SET(polys.COutline(i))
                box = piece.BBox()
                ways = [t.GetPosition() for t in self.b.GetTracks()
                        if t.Type() == pcbnew.PCB_VIA_T and t.GetNetCode() == self.gnd]
                ways += [p.GetPosition() for p in self.pads if p.GetNetCode() == self.gnd and p.HasHole()]
                if any(piece.Collide(w, MM(0.3)) for w in ways):
                    continue
                tracks, pads = self.near(box.Centre().x, box.Centre().y, max(box.GetWidth(), box.GetHeight()) / 2 + MM(1))
                best = None
                x = box.GetLeft()
                while x <= box.GetRight() and best is None:
                    y = box.GetTop()
                    while y <= box.GetBottom():
                        at = pcbnew.VECTOR2I(int(x), int(y))
                        if piece.Contains(at) and self.via_ok(at, tracks, pads):
                            best = at
                            break
                        y += MM(0.2)
                    x += MM(0.2)
                if best:
                    self.add_via(best)
                    done += 1
        return done

    def pad(self, ref, num, pos):
        """A via beside one open pad, the nearest that has a clear straight track to it; or, failing that, a
        clear straight track to the nearest GND via there is."""
        p = min((q for q in self.pads if q.GetParentFootprint().GetReference() == ref and q.GetNumber() == num),
                key=lambda q: math.dist((q.GetPosition().x, q.GetPosition().y), pos))
        c, layer = p.GetPosition(), p.GetPrincipalLayer()
        tracks, pads = self.near(c.x, c.y, MM(REACH + 1.0))
        for t in sorted((t for t in tracks if t.Type() == pcbnew.PCB_VIA_T and t.GetNetCode() == self.gnd),
                        key=lambda t: math.dist((t.GetPosition().x, t.GetPosition().y), (c.x, c.y))):
            if math.dist((t.GetPosition().x, t.GetPosition().y), (c.x, c.y)) < MM(1.5) and \
                    self.track_ok(c, t.GetPosition(), layer, tracks, pads):
                self.add_track(c, t.GetPosition(), layer)
                return True
        r = 0.5
        while r <= REACH:
            for k in range(32):
                at = pcbnew.VECTOR2I(int(c.x + MM(r) * math.cos(math.pi * k / 16)), int(c.y + MM(r) * math.sin(math.pi * k / 16)))
                if self.via_ok(at, tracks, pads) and self.track_ok(c, at, layer, tracks, pads):
                    self.add_via(at)
                    self.add_track(c, at, layer)
                    return True
            r += 0.1
        return False


def opens(path):
    """GND's open pads, as KiCad's DRC reports them."""
    with tempfile.TemporaryDirectory() as d:
        out = os.path.join(d, "drc.json")
        subprocess.run([CLI, "pcb", "drc", "--severity-error", "--format", "json", "-o", out, path], check=True, capture_output=True)
        with open(out) as f:
            found = json.load(f)["unconnected_items"]
    got = set()
    for u in found:
        for i in u["items"]:
            words = i["description"].split()
            if "[GND]" in words and "of" in words and words[0] == "Pad":
                got.add((words[words.index("of") + 1], words[1], (MM(i["pos"]["x"]), MM(i["pos"]["y"]))))
    return got, len([u for u in found if "[GND]" in str(u)])


def every_pad(src, dst):
    board = pcbnew.LoadBoard(src)
    s, left, n = Stitch(board), [], 0
    for p in s.pads:
        if p.GetNetCode() != s.gnd or p.HasHole():
            continue
        c, ref = p.GetPosition(), p.GetParentFootprint().GetReference()
        if any(t.Type() == pcbnew.PCB_VIA_T and t.GetNetCode() == s.gnd and (
                p.HitTest(t.GetPosition()) or math.dist((t.GetPosition().x, t.GetPosition().y), (c.x, c.y)) < MM(1.5))
                for t in board.GetTracks()):
            continue
        n += 1
        if not s.pad(ref, p.GetNumber(), (c.x, c.y)):
            left.append(f"{ref}.{p.GetNumber()}")
    print(f"every pad: {n - len(left)} vias, no room at {left}", flush=True)
    pcbnew.SaveBoard(dst, board, True)


def main(src, dst):
    board = pcbnew.LoadBoard(src)
    pcbnew.ZONE_FILLER(board).Fill(board.Zones())
    print("islands:", Stitch(board).islands())
    for turn in range(4):
        pcbnew.ZONE_FILLER(board).Fill(board.Zones())
        pcbnew.SaveBoard(dst, board, True)
        pads, n = opens(dst)
        s = Stitch(board)
        left = [f"{r}.{num}" for r, num, pos in sorted(pads) if not s.pad(r, num, pos)]
        print(f"turn {turn}: {n} open, {len(pads)} pads, no room at {left}", flush=True)
        if not pads or len(left) == len(pads):
            break


if __name__ == "__main__":
    every_pad(*sys.argv[2:]) if sys.argv[1] == "--every-pad" else main(*sys.argv[1:])
