"""hardware/gen/push_route.py on a small made-up board, and route_juicer.py's trim(): a net that is walled in gets through by cutting a neighbour,
which is joined again; and nothing that is held is ever cut."""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "hardware" / "gen"))
import juicer_routing as R  # noqa: E402
import push_route as P  # noqa: E402
import route_juicer as J  # noqa: E402

BOX = (0.0, 0.0, 20.0, 12.0)
EDGE = [(0.0, 0.0), (20.0, 0.0), (20.0, 12.0), (0.0, 12.0)]


def pad(net, x, y):
    return {"net": net, "x": x, "y": y, "hole": 0.0, "gap": 0.15, "layers": ["F.Cu"],
            "poly": [[x - 0.4, y - 0.4], [x + 0.4, y - 0.4], [x + 0.4, y + 0.4], [x - 0.4, y + 0.4]]}


def whole(net, tracks, vias, pads):
    its = [P.Item(net, q[1], q[2], tuple(q[3:5]), tuple(q[5:7]), layers=(q[1],)) for q in tracks if q[0] == net]
    its += [P.Item(net, None, q[3], tuple(q[1:3]), tuple(q[1:3]), layers=P.LAYERS, hole=q[4]) for q in vias if q[0] == net]
    its += [P.Item(net, None, 0, (p["x"], p["y"]), (p["x"], p["y"]), poly=[tuple(c) for c in p["poly"]], layers=("F.Cu",),
                   hard=True) for p in pads if p["net"] == net]
    return len(P.Router(its, [], BOX).parts(net)) == 1


def nearest(tracks, vias):
    """The least copper-to-copper gap between A and B on one layer."""
    def rows(net):
        return [((q[1],), q[2], q[3:5], q[5:7]) for q in tracks if q[0] == net] + [
            (P.LAYERS, q[3], q[1:3], q[1:3]) for q in vias if q[0] == net]
    return min((P._seg_gap(a, b, c, d) - (w + v) / 2 for la, w, a, b in rows("A") for lb, v, c, d in rows("B") if set(la) & set(lb)),
               default=9.0)


def test_a_walled_in_net_gets_through_and_the_one_it_cuts_is_joined_again():
    """B stands across the board on F.Cu; B.Cu is closed below y = 6, so one of the two goes round there."""
    pads = [pad("A", 4, 3), pad("A", 16, 3), pad("B", 10, 1), pad("B", 14, 10)]
    copper = [("B", "F.Cu", 0.15, a, b, 0.0, False) for a, b in (
        ((10.0, 1.0), (10.0, 10.0)), ((10.0, 10.0), (14.0, 10.0)), ((10.0, 10.0), (10.0, 11.6)))]
    closed = [([(0, 0), (20, 0), (20, 6), (0, 6)], ("B.Cu",))]
    tracks, vias, left = P.route(copper, pads, ["A"], closed, EDGE, {}, BOX)
    assert left == []
    assert whole("A", tracks, vias, pads) and whole("B", tracks, vias, pads)
    assert nearest(tracks, vias) > P.GAP - 0.005


def test_a_held_track_is_never_cut():
    wall = ("B", "F.Cu", 0.15, (10.0, 0.0), (10.0, 12.0), 0.0, True)
    closed = [([(0, 0), (20, 0), (20, 12), (0, 12)], ("B.Cu",))]
    tracks, _vias, left = P.route([wall], [pad("A", 4, 3), pad("A", 16, 3)], ["A"], closed, EDGE, {}, BOX)
    assert left == ["A"]
    assert [q for q in tracks if q[0] == "B"] == [["B", "F.Cu", 0.15, 10.0, 0.0, 10.0, 12.0]]


def test_a_small_via_grows_where_it_clears_everything_and_stays_where_it_cannot():
    """`enlarge` gives a via the largest size that keeps every other net's copper 0.15 mm and hole 0.25 mm away, moving
    it with a stub if it must. NEGATIVE CONTROL: walled in on all sides, it keeps its size."""
    def item(net, a, b, w=0.15, hole=0.0):
        return P.Item(net, None if hole else "F.Cu", w, a, b, layers=P.LAYERS if hole else ("F.Cu",), hole=hole, gap=0.15)
    v = item("A", (5, 5), (5, 5), 0.5, 0.2)
    lead = item("A", (5, 5), (5, 8))
    beside = item("B", (4.52, 0), (4.52, 10))                       # 0.155 mm from the 0.5 via: 0.6 does not fit there
    (old, new, stubs), = P.enlarge([v, lead, beside], [v], ((0.6, 0.3), (0.55, 0.25)), [])
    assert old is v and (new.w, new.hole) == (0.6, 0.3) and new.a[0] - 4.52 - 0.3 - 0.075 >= 0.15 - 1e-3
    assert [s.a for s in stubs] == [(5, 5)] and stubs[0].b == new.a
    walls = [beside, item("B", (5.48, 0), (5.48, 10))]
    assert P.enlarge([v, lead, *walls], [v], ((0.6, 0.3), (0.55, 0.25)), []) == []


def test_trim_never_takes_or_shortens_a_drawn_track(tmp_path, monkeypatch):
    """With KiCad calling every track and via loose and no net opening when one goes, trim() takes the router's and leaves
    the drawn ones whole, whichever way round they run and also where a joint stands along one (Step 9q: HOLD's lane went so)."""
    net, lay, w, x0, y0, x1, y1 = next(q for q in R.drawn_tracks() if q[0] == "HOLD")
    via = R.drawn_vias()[0]
    mid = ((x0 + x1) / 2, (y0 + y1) / 2)

    def seg(uid, a, b):
        return (f'\t(segment\n\t\t(start {a[0]} {a[1]})\n\t\t(end {b[0]} {b[1]})\n\t\t(width {w})\n\t\t(layer "{lay}")\n'
                f'\t\t(net "{net}")\n\t\t(uuid "{uid}")\n\t)\n')

    def hole(uid, x, y):
        return (f'\t(via\n\t\t(at {x} {y})\n\t\t(size {via[3]})\n\t\t(drill {via[4]})\n\t\t(layers "F.Cu" "B.Cu")\n'
                f'\t\t(net "{via[0]}")\n\t\t(uuid "{uid}")\n\t)\n')
    # The drawn track end for end; the router's pieces on its middle and at one of its ends.
    text = "(kicad_pcb\n" + seg("drawn", (x1, y1), (x0, y0)) + seg("spur", mid, (mid[0], mid[1] + 3)) + seg(
        "tail", (x0, y0), (x0 - 3, y0)) + hole("drawn-via", *via[1:3]) + hole("loose-via", via[1] + 40, via[2]) + ")\n"
    pcb = tmp_path / "b.kicad_pcb"
    pcb.write_text(text)

    def drc(p, _severity="error"):
        return {"violations": [{"type": "track_dangling", "items": [
            {"uuid": u, "description": f"{'Via' if n is None else 'Track'} [{k}]"}]} for u, k, n, *_ in J.items(p.read_text())]}
    monkeypatch.setattr(J, "drc", drc)
    monkeypatch.setattr(J, "still_open", lambda _p: {})
    monkeypatch.setattr(J, "conflicts", lambda _p: set())
    J.trim(pcb)
    left = {u: q for u, *q in J.items(pcb.read_text())}
    assert set(left) == {"drawn", "drawn-via"}
    assert left["drawn"][3:] == [(x1, y1), (x0, y0)]
