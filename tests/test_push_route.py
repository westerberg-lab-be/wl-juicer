"""hardware/gen/push_route.py on a small made-up board: a net that is walled in gets through by cutting a neighbour,
which is joined again; and nothing that is held is ever cut."""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "hardware" / "gen"))
import push_route as P  # noqa: E402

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
