#!/usr/bin/env python3
"""The last nets of a crowded board (Step 9q Part B), by negotiated maze routing. route_juicer.py runs it.

KiCadRoutingTools joins all but a handful of nets. For those it either leaves a routed neighbour alone (over 30
tracks) or may take up all of it, and then one stuck net became 28 open ones. Here a stuck net may pass through
another signal's track at a price, so that it takes the way that cuts the least; each track it cuts is taken out
where it was cut and nowhere else, and that net is joined again in its turn. A net's price rises each time it is
cut, and so does the price of the place, for every net: those with another way leave the crowded places to those
without (the PathFinder scheme).

It never touches: a locked track or via, a pad, GND, a rail or any net outside the Default class, or a closed area.
KiCad's DRC judges the result, as for every other stage.

    route(copper, pads, nets, closed, edge, gaps, box) -> (tracks, vias, what is still open)
"""
from __future__ import annotations

import heapq
import json
import math
import sys
from collections import defaultdict

LAYERS = ("F.Cu", "B.Cu")
STEP = 0.1                              # mm
WIDTH, GAP, VIA, DRILL = 0.15, 0.15, 0.5, 0.2       # juicer_routing.NET_CLASSES' Default
SLACK = 0.008                           # between two points of the grid a track is nearer to a round thing by this
HOLE_GAP, EDGE_GAP = 0.25, 0.3
VIA_COST = 1.5                          # mm of track
AGAINST = 1.3                           # B.Cu runs across the board and F.Cu along it, as in route_juicer.LAYERS
CUT = 0.6                               # mm of track for each 0.1 mm through another signal's room, at first
RAISE = 1.1                             # times that, each time a net has been cut
DEAR = 5.0
CROWDED = 0.08                          # mm of track more for each 0.1 mm at a place, each time a net was cut there
ROUNDS = 2000


def pads_json(pcb: str, out: str) -> None:
    """With KiCad's Python: every pad's net, layers, outline, hole and clearance."""
    import pcbnew
    b = pcbnew.LoadBoard(pcb)
    rows = []
    for f in b.GetFootprints():
        for p in f.Pads():
            poly = pcbnew.SHAPE_POLY_SET()
            p.TransformShapeToPolygon(poly, pcbnew.F_Cu if p.IsOnLayer(pcbnew.F_Cu) else pcbnew.B_Cu, 0, 5000, pcbnew.ERROR_OUTSIDE)
            line = poly.Outline(0) if poly.OutlineCount() else None
            pts = [[line.CPoint(i).x / 1e6, line.CPoint(i).y / 1e6] for i in range(line.PointCount())] if line else []
            d = p.GetDrillSize()
            rows.append({"net": p.GetNetname(), "x": p.GetPosition().x / 1e6, "y": p.GetPosition().y / 1e6, "poly": pts,
                         "layers": [n for n, i in (("F.Cu", pcbnew.F_Cu), ("B.Cu", pcbnew.B_Cu)) if p.IsOnLayer(i)],
                         "hole": max(d.x, d.y) / 1e6, "gap": p.GetOwnClearance(pcbnew.F_Cu) / 1e6})
    json.dump(rows, open(out, "w"))


class Grid:
    """What stands where: for a track's and for a via's centre, counts of hard things and the price of soft ones."""

    def __init__(self, box):
        import numpy as np
        self.np = np
        self.x0, self.y0, x1, y1 = box
        self.nx, self.ny = round((x1 - self.x0) / STEP) + 1, round((y1 - self.y0) / STEP) + 1
        self.hard = np.zeros((2, 2, self.ny, self.nx), np.int16)        # [track or via][layer]
        self.soft = np.zeros((2, 2, self.ny, self.nx), np.float32)
        self.past = np.zeros((2, self.ny, self.nx), np.float32)         # [layer]: how often it was fought over

    def window(self, x0, y0, x1, y1):
        i0, i1 = max(0, math.floor((x0 - self.x0) / STEP)), min(self.nx, math.ceil((x1 - self.x0) / STEP) + 1)
        j0, j1 = max(0, math.floor((y0 - self.y0) / STEP)), min(self.ny, math.ceil((y1 - self.y0) / STEP) + 1)
        if i0 >= i1 or j0 >= j1:
            return None
        xs, ys = self.x0 + STEP * self.np.arange(i0, i1), self.y0 + STEP * self.np.arange(j0, j1)
        return (slice(j0, j1), slice(i0, i1)), xs[None], ys[:, None]

    def near_line(self, a, b, r):
        """The points within r of the line a-b."""
        got = self.window(min(a[0], b[0]) - r, min(a[1], b[1]) - r, max(a[0], b[0]) + r, max(a[1], b[1]) + r)
        if got is None:
            return None
        at, xs, ys = got
        return at, self._line2(a, b, xs, ys) < (r - 1e-4) ** 2

    def _line2(self, a, b, xs, ys):
        dx, dy = b[0] - a[0], b[1] - a[1]
        n = dx * dx + dy * dy
        t = 0.0 if n == 0 else self.np.clip(((xs - a[0]) * dx + (ys - a[1]) * dy) / n, 0, 1)
        return (xs - a[0] - t * dx) ** 2 + (ys - a[1] - t * dy) ** 2

    def near_poly(self, poly, r):
        """The points inside `poly` or within r of it."""
        px, py = [p[0] for p in poly], [p[1] for p in poly]
        got = self.window(min(px) - r, min(py) - r, max(px) + r, max(py) + r)
        if got is None:
            return None
        at, xs, ys = got
        hit = self.np.zeros((ys.shape[0], xs.shape[1]), bool)
        d2 = self.np.full(hit.shape, self.np.inf)
        for (ax, ay), (bx, by) in zip(poly, poly[1:] + poly[:1]):
            if ay != by:
                hit ^= ((ay > ys) != (by > ys)) & (xs < ax + (ys - ay) * (bx - ax) / (by - ay))
            d2 = self.np.minimum(d2, self._line2((ax, ay), (bx, by), xs, ys))
        return at, hit | (d2 < max(0.0, r - 1e-4) ** 2)


class Item:
    __slots__ = ("net", "lay", "w", "a", "b", "poly", "layers", "hole", "gap", "hard", "new", "uid")

    def __init__(self, net, lay, w, a, b, *, poly=None, layers=(), hole=0.0, gap=GAP, hard=False, new=False, uid=""):
        self.net, self.lay, self.w, self.a, self.b = net, lay, w, a, b
        self.poly, self.layers, self.hole, self.gap, self.hard, self.new, self.uid = poly, layers, hole, gap, hard, new, uid


def _seg_gap(a, b, c, d) -> float:
    def side(p, q, s):
        return (q[0] - p[0]) * (s[1] - p[1]) - (q[1] - p[1]) * (s[0] - p[0])

    def to(p, q, s):
        n = math.dist(q, s) ** 2
        u = 0 if n == 0 else max(0, min(1, ((p[0] - q[0]) * (s[0] - q[0]) + (p[1] - q[1]) * (s[1] - q[1])) / n))
        return math.dist(p, (q[0] + u * (s[0] - q[0]), q[1] + u * (s[1] - q[1])))
    if side(a, b, c) * side(a, b, d) < 0 and side(c, d, a) * side(c, d, b) < 0:
        return 0.0
    return min(to(a, c, d), to(b, c, d), to(c, a, b), to(d, a, b))


def _inside(p, poly) -> bool:
    hit = False
    for (ax, ay), (bx, by) in zip(poly, poly[1:] + poly[:1]):
        if (ay > p[1]) != (by > p[1]) and p[0] < ax + (p[1] - ay) * (bx - ax) / (by - ay):
            hit = not hit
    return hit


class Router:
    def __init__(self, items: list[Item], closed, box):
        self.apart = ((), (), 0.0)
        self.g = Grid(box)
        self.np = self.g.np
        self.by_net: dict[str, list[Item]] = defaultdict(list)
        self.price: dict[str, float] = defaultdict(lambda: CUT)
        for it in items:
            self.put(it)
        for poly, layers in closed:
            for lay in layers:
                for kind, r in ((0, WIDTH / 2), (1, VIA / 2)):
                    if lay in LAYERS and (m := self.g.near_poly(poly, r)):
                        self.g.hard[kind, LAYERS.index(lay)][m[0]] += m[1]

    def marks(self, it: Item):
        """(track or via, layer, where): the centres `it` keeps clear of another net's track or via."""
        gap = max(GAP, it.gap)
        for kind, half in ((0, WIDTH / 2), (1, VIA / 2)):
            for lay in it.layers:
                r = half + gap + SLACK
                m = self.g.near_poly(it.poly, r) if it.poly else self.g.near_line(it.a, it.b, r + it.w / 2)
                if m:
                    yield kind, LAYERS.index(lay), m
        if it.hole:
            for lay in (0, 1):
                m = self.g.near_line(it.a, it.b, DRILL / 2 + HOLE_GAP + it.hole / 2 + SLACK)
                if m:
                    yield 1, lay, m

    def _add(self, it: Item, sign: int):
        for kind, lay, (at, hit) in self.marks(it):
            if it.hard:
                self.g.hard[kind, lay][at] += (sign * hit).astype(self.np.int16)
            else:
                self.g.soft[kind, lay][at] += (sign * self.price[it.net] * hit).astype(self.np.float32)

    def put(self, it: Item):
        self.by_net[it.net].append(it)
        self._add(it, 1)

    def take(self, it: Item):
        self.by_net[it.net].remove(it)
        self._add(it, -1)

    # -- one net's own copper ------------------------------------------------------------------------------------
    @staticmethod
    def touch(p: Item, q: Item) -> bool:
        if not set(p.layers) & set(q.layers):
            return False
        if p.poly and q.poly:
            return p is q
        if p.poly or q.poly:
            pad, t = (p, q) if p.poly else (q, p)
            return _inside(t.a, pad.poly) or _inside(t.b, pad.poly) or any(
                _seg_gap(t.a, t.b, c, d) < t.w / 2 - 0.005 for c, d in zip(pad.poly, pad.poly[1:] + pad.poly[:1]))
        # Not where only their round ends graze each other: that is a joint to KiCad, and thinner than a track.
        return _seg_gap(p.a, p.b, q.a, q.b) < max(p.w, q.w) / 2 - 0.02

    def parts(self, net: str) -> list[list[Item]]:
        """`net`'s copper, the pieces that touch each other together; a piece with no pad counts for nothing."""
        items = self.by_net[net]
        par = list(range(len(items)))

        def root(i):
            while par[i] != i:
                par[i] = par[par[i]]
                i = par[i]
            return i
        for i, p in enumerate(items):
            for j in range(i):
                if root(i) != root(j) and self.touch(p, items[j]):
                    par[root(i)] = root(j)
        out = defaultdict(list)
        for i, it in enumerate(items):
            out[root(i)].append(it)
        return sorted((c for c in out.values() if any(it.poly for it in c)), key=len)

    def prune(self, net: str):
        """The pieces of a net that no pad is on: gone, or they stand in the way for nothing and KiCad calls them open."""
        kept = {id(i) for c in self.parts(net) for i in c}
        for it in [i for i in self.by_net[net] if id(i) not in kept and not i.hard]:
            self.take(it)

    def cells(self, group: list[Item]):
        """[(layer, row, column)] a track may start from inside `group`'s copper."""
        out = set()
        for it in group:
            m = self.g.near_poly(it.poly, 0) if it.poly else self.g.near_line(it.a, it.b, max(0.06, it.w / 2 - 0.02))
            if m is None:
                continue
            (rows, cols), hit = m
            for j, i in zip(*self.np.nonzero(hit)):
                out.update((LAYERS.index(lay), rows.start + int(j), cols.start + int(i)) for lay in it.layers)
        return {c for c in out if self.g.hard[(0, *c)] <= 0}        # not where a pad's edge is too near its neighbour

    # -- the search ----------------------------------------------------------------------------------------------
    def join(self, net: str) -> bool | None:
        """One more joint between two pieces of `net`; None when it is whole, False when there is no way."""
        parts = self.parts(net)
        if len(parts) < 2:
            return None
        mine = self.by_net[net]
        shades = self.shades(net)
        for it in mine:                                             # its own copper is no obstacle to it
            self._add(it, -1)
        for it in shades:
            self._add(it, 1)
        try:
            start = self.cells(parts[0])
            goal = set().union(*(self.cells(p) for p in parts[1:]))
            path = None
            for grow in (12.0, 40.0, 400.0) if start and goal else ():
                path = self.search(start, goal, grow, mine)
                if path:
                    break
        finally:
            for it in mine:
                self._add(it, 1)
            for it in shades:
                self._add(it, -1)
        if not path:
            return False
        for lay, x, y in path:
            i, j = round((x - self.g.x0) / STEP), round((y - self.g.y0) / STEP)
            if self.g.soft[0, lay, j, i] > 0.01:
                self.g.past[lay, max(0, j - 2):j + 3, max(0, i - 2):i + 3] += CROWDED
        for it in self.ends(path, parts) + self.lay(net, path):
            for other in [o for n, its in self.by_net.items() if n != net for o in its if not o.hard and self.hits(it, o)]:
                self.cut.add(other.net)
                self.take(other)
            self.put(it)
        return True

    def shades(self, net: str) -> list[Item]:
        """The tracks `net` must keep `self.apart`'s distance from, that much wider, for the length of its search."""
        quiet, loud, gap = self.apart
        others = loud if net in quiet else quiet if net in loud else ()
        return [Item(n, i.lay, i.w + 2 * (gap - i.gap), i.a, i.b, layers=(i.lay,), gap=i.gap, hard=True)
                for n in others for i in self.by_net[n] if i.lay and not i.poly]

    def ends(self, path, parts) -> list[Item]:
        """From each end of `path`, which is on the grid, to the middle of the track or via it starts from."""
        out = []
        for lay, x, y in (path[0], path[-1]):
            on = [i for c in parts for i in c if LAYERS[lay] in i.layers]
            if any(i.poly and _inside((x, y), i.poly) for i in on):
                continue
            it = min((i for i in on if not i.poly), key=lambda i: _seg_gap((x, y), (x, y), i.a, i.b) - i.w / 2, default=None)
            if it is None:
                continue
            (ax, ay), (bx, by) = it.a, it.b
            n = (bx - ax) ** 2 + (by - ay) ** 2
            u = 0 if n == 0 else max(0, min(1, ((x - ax) * (bx - ax) + (y - ay) * (by - ay)) / n))
            at, to = (round(x, 4), round(y, 4)), (round(ax + u * (bx - ax), 4), round(ay + u * (by - ay), 4))
            if math.dist(at, to) > 0.001:
                out.append(Item(parts[0][0].net, LAYERS[lay], WIDTH, at, to, layers=(LAYERS[lay],), new=True))
        return out

    @staticmethod
    def hits(p: Item, q: Item) -> bool:
        gap = max(GAP, p.gap, q.gap)
        far = (p.w + q.w) / 2 + gap + HOLE_GAP
        if any(min(p.a[k], p.b[k]) - far > max(q.a[k], q.b[k]) or min(q.a[k], q.b[k]) - far > max(p.a[k], p.b[k]) for k in (0, 1)):
            return False
        d = _seg_gap(p.a, p.b, q.a, q.b)
        return bool(set(p.layers) & set(q.layers)) and d < (p.w + q.w) / 2 + gap - 1e-3 or bool(
            p.hole and q.hole) and d < (p.hole + q.hole) / 2 + HOLE_GAP - 1e-3

    def search(self, start, goal, grow, mine):
        g, np = self.g, self.np
        rows, cols = [c[1] for c in start | goal], [c[2] for c in start | goal]
        k = round(grow / STEP)
        j0, j1, i0, i1 = max(0, min(rows) - k), min(g.ny, max(rows) + k + 1), max(0, min(cols) - k), min(g.nx, max(cols) + k + 1)
        nj, ni = j1 - j0, i1 - i0
        win = (slice(None), slice(None), slice(j0, j1), slice(i0, i1))
        hard, soft = g.hard[win] > 0, np.maximum(g.soft[win], 0)
        no_via = hard[1, 0] | hard[1, 1]
        for it in mine:                                             # nor a via in or by its own pads and vias
            m = g.near_poly(it.poly, VIA / 2 + 0.1) if it.poly else g.near_line(
                it.a, it.a, (DRILL + it.hole) / 2 + HOLE_GAP) if it.hole else None
            if m:
                full = np.zeros((g.ny, g.nx), bool)
                full[m[0]] = m[1]
                no_via |= full[j0:j1, i0:i1]
        block = [memoryview(bytes(hard[0, lay].ravel().astype(np.uint8))) for lay in (0, 1)]
        price = [(soft[0, lay] + g.past[lay, j0:j1, i0:i1]).ravel().tolist() for lay in (0, 1)]
        via_no = memoryview(bytes(no_via.ravel().astype(np.uint8)))
        via_price = (soft[1, 0] + soft[1, 1] + g.past[:, j0:j1, i0:i1].sum(0)).ravel().tolist()
        goals = {(lay, (j - j0) * ni + i - i0) for lay, j, i in goal}
        gj0, gj1 = min(c[1] for c in goal) - j0, max(c[1] for c in goal) - j0
        gi0, gi1 = min(c[2] for c in goal) - i0, max(c[2] for c in goal) - i0

        def far(n):
            j, i = divmod(n, ni)
            dj, di = max(gj0 - j, 0, j - gj1), max(gi0 - i, 0, i - gi1)
            return STEP * (max(di, dj) + 0.41421 * min(di, dj))
        moves = [(dj * ni + di, dj, di, STEP * math.hypot(di, dj)) for dj in (-1, 0, 1) for di in (-1, 0, 1) if dj or di]
        rate = [[m[3] * (AGAINST if (abs(m[2]) > abs(m[1]) if lay == 0 else abs(m[1]) > abs(m[2])) else 1.0) for m in moves]
                for lay in (0, 1)]
        best, came, heap = [{}, {}], [{}, {}], []
        for lay, j, i in start:
            n = (j - j0) * ni + i - i0
            best[lay][n] = 0.0
            heap.append((far(n), 0.0, lay, n))
        heapq.heapify(heap)
        while heap:
            _f, d, lay, n = heapq.heappop(heap)
            if d > best[lay][n]:
                continue
            if (lay, n) in goals:
                path = [(lay, n)]
                while path[-1] in came[path[-1][0]]:
                    path.append(came[path[-1][0]][path[-1]])
                return [(la, g.x0 + STEP * (q % ni + i0), g.y0 + STEP * (q // ni + j0)) for la, q in reversed(path)]
            j, i = divmod(n, ni)
            blk, pr, bst = block[lay], price[lay], best[lay]
            for (off, dj, di, _l), cost in zip(moves, rate[lay]):
                if not (0 <= j + dj < nj and 0 <= i + di < ni):
                    continue
                m = n + off
                if blk[m]:
                    continue
                e = d + cost + pr[m]
                if e < bst.get(m, math.inf):
                    bst[m] = e
                    came[lay][lay, m] = (lay, n)
                    heapq.heappush(heap, (e + far(m), e, lay, m))
            if not via_no[n]:
                e = d + VIA_COST + 5 * via_price[n]
                if e < best[1 - lay].get(n, math.inf):
                    best[1 - lay][n] = e
                    came[1 - lay][1 - lay, n] = (lay, n)
                    heapq.heappush(heap, (e + far(n), e, 1 - lay, n))
        return None

    @staticmethod
    def lay(net, path) -> list[Item]:
        """The path as straight tracks and vias."""
        out, k = [], 0
        while k < len(path) - 1:
            (la, x, y), (lb, x2, y2) = path[k], path[k + 1]
            if la != lb:
                out.append(Item(net, None, VIA, (x, y), (x, y), layers=LAYERS, hole=DRILL, new=True))
                k += 1
                continue
            d = (round((x2 - x) / STEP), round((y2 - y) / STEP))
            m = k + 1
            while m + 1 < len(path) and path[m + 1][0] == la and d == (
                    round((path[m + 1][1] - path[m][1]) / STEP), round((path[m + 1][2] - path[m][2]) / STEP)):
                m += 1
            out.append(Item(net, LAYERS[la], WIDTH, (round(x, 4), round(y, 4)), (round(path[m][1], 4), round(path[m][2], 4)),
                            layers=(LAYERS[la],), new=True))
            k = m
        for it in out:
            it.a, it.b = tuple(round(v, 4) for v in it.a), tuple(round(v, 4) for v in it.b)
        return out

    def run(self, nets: list[str]) -> list[str]:
        todo, stuck = list(dict.fromkeys(nets)), []
        for turn in range(ROUNDS):
            if not todo:
                break
            net = todo.pop(0)
            self.prune(net)
            self.cut = set()
            laid = 0
            while (got := self.join(net)):
                laid += 1
            if got is False:
                stuck.append(net)
            for n in sorted(self.cut):
                its = [i for i in self.by_net[n] if not i.hard]
                for i in its:
                    self._add(i, -1)
                self.price[n] *= RAISE
                for i in its:
                    self._add(i, 1)
                self.prune(n)
                if n not in todo:
                    todo.append(n)
            if got is None and not laid:                       # whole as it was
                continue
            print(f"  push {turn}: {net} {'joined' if got is None else 'STUCK'}, through {sorted(self.cut)}; {len(todo)} to go", flush=True)
        return stuck + todo


def as_items(copper, pads, edge, gaps) -> list[Item]:
    """route()'s first arguments as one list."""
    its = []
    for net, lay, w, a, b, drill, fixed in copper:
        its.append(Item(net, lay, w, a, b, layers=(lay,) if lay else LAYERS, hole=drill, gap=gaps.get(net, GAP), hard=fixed))
    for i, p in enumerate(pads):
        at = (p["x"], p["y"])
        if p["layers"] and p["poly"]:
            its.append(Item(p["net"] or f"no net {i}", None, 0, at, at, poly=[tuple(q) for q in p["poly"]],
                            layers=tuple(p["layers"]), hole=p["hole"], gap=p["gap"], hard=True))
        elif p["poly"]:                                             # a bare hole
            its.append(Item(f"hole {i}", None, 0, at, at, poly=[tuple(q) for q in p["poly"]], layers=LAYERS,
                            hole=p["hole"], gap=HOLE_GAP, hard=True))
    for a, b in zip(edge, edge[1:] + edge[:1]):
        its.append(Item("edge", None, 0, a, b, layers=LAYERS, gap=EDGE_GAP, hard=True))
    return its


def route(copper, pads, nets, closed, edge, gaps, box, dear=(), apart=((), (), 0.0)):
    """`copper` is [(net, layer or None for a via, width, one end, other end, drill, fixed)], `pads` pads_json's
    rows, `closed` [(outline, layers)], `edge` the board's outline, `gaps` each net's class clearance,
    `dear` the nets that cost DEAR times as much to cut from the start, `apart`
    (some nets, some others, the least gap between the two sorts' tracks)."""
    its = as_items(copper, pads, edge, gaps)
    r = Router(its, closed, box)
    for n in dear:
        r.price[n] = DEAR
    r.apart = apart
    left = r.run(nets)
    new = [i for n in r.by_net.values() for i in n if not i.poly and i.net != "edge"]
    return ([[i.net, i.lay, i.w, *i.a, *i.b] for i in new if i.lay], [[i.net, *i.a, i.w, i.hole] for i in new if not i.lay], left)


def _apart(p: Item, q: Item) -> float:
    """Edge to edge, a pad by its outline; `p` is a track or via."""
    if not q.poly:
        return _seg_gap(p.a, p.b, q.a, q.b) - (p.w + q.w) / 2
    if _inside(p.a, q.poly) or _inside(p.b, q.poly):
        return 0.0
    return min(_seg_gap(p.a, p.b, c, d) for c, d in zip(q.poly, q.poly[1:] + q.poly[:1])) - p.w / 2


def enlarge(its: list[Item], small: list[Item], sizes, closed, reach=0.5):
    """Each via of `small` (all in `its`) at the largest of `sizes` ((size, hole), ...) that clears every other item, where
    it stands or up to `reach` mm away with a stub to it from each track it joined. Gives [(old via, new via, stubs)]."""
    cell, near = 2.0, defaultdict(set)

    def cells(i, more=0.0):
        pts = i.poly or (i.a, i.b)
        r = more + (0 if i.poly else i.w / 2)
        return [(x, y) for x in range(int((min(p[0] for p in pts) - r) // cell), int((max(p[0] for p in pts) + r) // cell) + 1)
                for y in range(int((min(p[1] for p in pts) - r) // cell), int((max(p[1] for p in pts) + r) // cell) + 1)]

    def put(i, on=True):
        for c in cells(i):
            (near[c].add if on else near[c].discard)(i)
    for i in its:
        put(i)
    steps = sorted((math.hypot(x, y), x * 0.05, y * 0.05) for x in range(-10, 11) for y in range(-10, 11)
                   if math.hypot(x, y) * 0.05 <= reach + 1e-9)

    def free(p, others, by):
        for q in others:
            if q.net != p.net:
                if set(p.layers) & set(q.layers) and _apart(p, q) < max(GAP, p.gap, q.gap) - 1e-4:
                    return False
            elif p.hole and q.poly and _apart(p, q) < by:           # its own net's pad: no closer than it stood
                return False
            if p.hole and q.hole and _seg_gap(p.a, p.b, q.a, q.b) < (p.hole + q.hole) / 2 + HOLE_GAP - 1e-4 and not q.poly \
                    or p.hole and q.hole and q.poly and _apart(p, q) + p.w / 2 - p.hole / 2 < HOLE_GAP - 1e-4:
                return False
        return True
    out = []
    for v in small:
        put(v, False)
        others = set().union(*(near[c] for c in cells(v, reach + 0.8)))
        mine = [q for q in others if q.net == v.net and q.lay and _apart(v, q) < 0 and set(v.layers) & set(q.layers)]
        own = min([_apart(v, q) for q in others if q.net == v.net and q.poly] + [0.1])
        got = None
        for size, hole in sizes:
            for d, dx, dy in steps:
                at = (round(v.a[0] + dx, 3), round(v.a[1] + dy, 3))
                if d and any(_inside(at, poly) for poly, _l in closed):
                    continue
                n = Item(v.net, None, size, at, at, layers=v.layers, hole=hole, gap=v.gap)
                if not free(n, others, min(own, 0.1) - (0.05 if not d else 0.0)):
                    continue
                stubs = []
                for q in mine if d else ():
                    e = min((q.a, q.b), key=lambda p: math.dist(p, v.a))
                    if math.dist(e, v.a) >= v.w / 2:                    # it passes: its nearest point
                        u = ((v.a[0] - q.a[0]) * (q.b[0] - q.a[0]) + (v.a[1] - q.a[1]) * (q.b[1] - q.a[1])) / math.dist(q.a, q.b) ** 2
                        e = (round(q.a[0] + u * (q.b[0] - q.a[0]), 4), round(q.a[1] + u * (q.b[1] - q.a[1]), 4))
                    if math.dist(e, at) > 1e-3:
                        stubs.append(Item(v.net, q.lay, q.w, e, at, layers=(q.lay,), gap=v.gap))
                if own <= 0 and d or not all(free(s, others, 0.0) for s in stubs):
                    continue
                got = (n, stubs)
                break
            if got:
                break
        if got:
            out.append((v, *got))
        for i in (got[0], *got[1]) if got else (v,):
            put(i)
    return out


if __name__ == "__main__" and sys.argv[1:2] == ["--pads"]:
    pads_json(*sys.argv[2:4])
