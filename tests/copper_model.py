"""The resistance of the juicer board's own copper, for tests/test_routing.py (Step 9q; ruling R-L109).

Two DC models, both at the thinnest copper and the hottest board assumed here:

  Rail    a net of tracks and vias (+5V, +3V3): each track a resistor, joined where the copper touches, solved
          with every load at its worst case at once.
  Sheet   a net of filled pours: the copper on a grid, layer by layer, joined by its vias and through-hole pins.

THE LOADS ARE UPPER BOUNDS, not estimates of the draw: together they come to more than the regulator gives.
"""
from __future__ import annotations

import math
from collections import defaultdict

import numpy as np
import scipy.sparse as sp
import scipy.sparse.csgraph as csgraph
import scipy.sparse.linalg as sl
from scipy.ndimage import label, uniform_filter

from tests.test_placement import Board, _edges, inside, poly_dist, seg_poly

T_CU = 0.028                    # mm: the outer layers' finished 1 oz (35 um) less 20 %
T_PLATE = 0.018                 # mm: a via's barrel, IPC-6012 class 2's thinnest
HOT = 85.0                      # C: the copper
RHO = 1.724e-5 * (1 + 0.00393 * (HOT - 20))        # ohm mm
SHEET = RHO / T_CU              # ohm a square
DRILL = {0.5: 0.2, 0.55: 0.25, 0.6: 0.3, 0.8: 0.4, 1.2: 0.7}


def r_via(drill: float) -> float:
    return RHO * 1.6 / (math.pi * drill * T_PLATE)


def rise(amps: float, area: float) -> float:
    """IPC-2221B external conductors: the temperature rise, C, of `amps` in `area` mm2."""
    mil2 = area / 0.0254 ** 2
    return (amps / (0.048 * mil2 ** 0.725)) ** (1 / 0.44)


def width_for(amps: float, dt: float = 10.0) -> float:
    """The width, mm, of T_CU copper that carries `amps` at `dt`."""
    return (amps / (0.048 * dt ** 0.44)) ** (1 / 0.725) * 0.0254 ** 2 / T_CU


# ---------------------------------------------------------------------------------------------------------------
# Rails.
# ---------------------------------------------------------------------------------------------------------------
def _along(p, a, c) -> tuple[float, float]:
    """(where on a-c is nearest to p, 0 to 1; how far)."""
    n = (c[0] - a[0]) ** 2 + (c[1] - a[1]) ** 2
    t = 0.0 if n == 0 else max(0.0, min(1.0, ((p[0] - a[0]) * (c[0] - a[0]) + (p[1] - a[1]) * (c[1] - a[1])) / n))
    return t, math.dist(p, (a[0] + t * (c[0] - a[0]), a[1] + t * (c[1] - a[1])))


def _crossing(a, b, c, d):
    r, s = (b[0] - a[0], b[1] - a[1]), (d[0] - c[0], d[1] - c[1])
    k = r[0] * s[1] - r[1] * s[0]
    if abs(k) < 1e-12:
        return None
    q = (c[0] - a[0], c[1] - a[1])
    t, u = (q[0] * s[1] - q[1] * s[0]) / k, (q[0] * r[1] - q[1] * r[0]) / k
    return (t, u) if 0 <= t <= 1 and 0 <= u <= 1 else None


class Rail:
    """`net`'s tracks, vias and pads as a network. Its nodes are ("s", track, place on it), ("v", via, layer) and
    ("p", "U1.4")."""
    LINK = 1e6                  # siemens: copper that touches

    def __init__(self, b: Board, net: str):
        self.net, self.segs = net, [s for s in b.segments if s[4] == net]
        self.vias = [v for v in b.vias if v[2] == net]
        self.pads = b.on_net(net)
        self.links: list[tuple] = []
        for i, (a, c, w, lay, _n) in enumerate(self.segs):
            for j in range(i):
                p, q, w2, lay2, _m = self.segs[j]
                if lay != lay2 or min(a[0], c[0]) - max(p[0], q[0]) > w or min(p[0], q[0]) - max(a[0], c[0]) > w:
                    continue
                near = (w + w2) / 2 - 0.005
                if (x := _crossing(a, c, p, q)) is not None:
                    self.links.append((("s", i, x[0]), ("s", j, x[1])))
                for t, e in ((0.0, a), (1.0, c)):
                    u, d = _along(e, p, q)
                    if d < near:
                        self.links.append((("s", i, t), ("s", j, u)))
                for u, e in ((0.0, p), (1.0, q)):
                    t, d = _along(e, a, c)
                    if d < near:
                        self.links.append((("s", i, t), ("s", j, u)))
            for k, (at, size, _m) in enumerate(self.vias):
                t, d = _along(at, a, c)
                if d < (size + w) / 2 - 0.005:
                    self.links.append((("s", i, t), ("v", k, lay)))
            for p in self.pads:
                if lay not in p.layers or poly_dist(seg_poly(a, c, w), p.poly) > 0:
                    continue
                ts = [t for t, e in ((0.0, a), (1.0, c)) if inside(e, p.poly)] or [_along((p.x, p.y), a, c)[0]]
                self.links += [(("s", i, t), ("p", f"{p.ref}.{p.num}")) for t in ts]
        for k, (at, _s, _m) in enumerate(self.vias):
            self.links += [(("v", k, lay), ("p", f"{p.ref}.{p.num}")) for p in self.pads for lay in p.layers
                           if lay in ("F.Cu", "B.Cu") and inside(at, p.poly)]

    def edges(self, without=frozenset()):
        """(node, node, siemens, track or None)."""
        on = defaultdict(lambda: {0.0, 1.0})
        for link in self.links:
            for n in link:
                if n[0] == "s":
                    on[n[1]].add(n[2])
        for i, (a, c, w, _l, _n) in enumerate(self.segs):
            ts = sorted(on[i])
            if i not in without:
                yield from ((("s", i, t), ("s", i, u), w * T_CU / RHO / max(1e-6, (u - t) * math.dist(a, c)), i)
                            for t, u in zip(ts, ts[1:]))
        for k, (_at, size, _n) in enumerate(self.vias):
            yield ("v", k, "F.Cu"), ("v", k, "B.Cu"), 1 / r_via(DRILL[size]), None
        for m, n in self.links:
            if not any(q[0] == "s" and q[1] in without for q in (m, n)):
                yield m, n, self.LINK, None

    def joined_to(self, source: str, without=frozenset()) -> set[str]:
        """The pads still joined to `source` with the tracks `without` gone."""
        nxt = defaultdict(list)
        for m, n, _g, _i in self.edges(without):
            nxt[m].append(n)
            nxt[n].append(m)
        seen, todo = {("p", source)}, [("p", source)]
        while todo:
            for n in nxt[todo.pop()]:
                if n not in seen:
                    seen.add(n)
                    todo.append(n)
        return {n[1] for n in seen if n[0] == "p"}

    def solve(self, source: str, loads: dict[str, float]) -> tuple[dict, dict[int, float]]:
        """(each node's drop below `source`, V; each track's highest current, A)."""
        es = list(self.edges())
        ids = {n: k for k, n in enumerate(dict.fromkeys(n for e in es for n in e[:2]))}
        i, j, g = (np.array(v) for v in zip(*((ids[m], ids[n], s) for m, n, s, _t in es)))
        size = len(ids)
        lap = sp.csr_matrix((np.r_[g, g, -g, -g], (np.r_[i, j, i, j], np.r_[i, j, j, i])), shape=(size, size))
        _n, part = csgraph.connected_components(lap, directed=False)
        src = ids["p", source]
        keep = np.flatnonzero((part == part[src]) & (np.arange(size) != src))
        amps = np.zeros(size)
        for pad, a in loads.items():
            if part[ids["p", pad]] != part[src]:
                raise ValueError(f"{self.net}: {pad} is not joined to {source}")
            amps[ids["p", pad]] += a
        v = np.zeros(size)
        v[keep] = sl.spsolve(lap[keep][:, keep].tocsc(), amps[keep])
        flow: dict[int, float] = {}
        for m, n, s, t in es:
            if t is not None:
                flow[t] = max(flow.get(t, 0.0), abs(v[ids[m]] - v[ids[n]]) * s)
        return {n: v[k] for n, k in ids.items()}, flow

    def stretches(self, under: float) -> list[set[int]]:
        """The tracks narrower than `under`, those that touch each other together."""
        thin = [i for i, s in enumerate(self.segs) if s[2] < under - 1e-6]
        group = {i: {i} for i in thin}
        for m, n in self.links:
            if m[0] == n[0] == "s" and m[1] in group and n[1] in group and group[m[1]] is not group[n[1]]:
                both = group[m[1]] | group[n[1]]
                for i in both:
                    group[i] = both
        return list({id(g): g for g in group.values()}.values())


# ---------------------------------------------------------------------------------------------------------------
# Pours.
# ---------------------------------------------------------------------------------------------------------------
def _raster(poly, xs, ys) -> np.ndarray:
    """The grid points (ys x xs) inside `poly`, by its crossings of each row."""
    p = np.asarray(poly, float)
    q = np.roll(p, -1, axis=0)
    out = np.zeros((len(ys), len(xs)), bool)
    for r in np.flatnonzero((ys >= p[:, 1].min()) & (ys <= p[:, 1].max())):
        up = (p[:, 1] > ys[r]) != (q[:, 1] > ys[r])
        cut = np.sort(p[up, 0] + (ys[r] - p[up, 1]) * (q[up, 0] - p[up, 0]) / (q[up, 1] - p[up, 1]))
        out[r] = np.searchsorted(cut, xs) % 2 == 1
    return out


class Sheet:
    """`net`'s copper inside `box` on a grid of `h` mm."""

    def __init__(self, b: Board, net: str, polys: dict[str, list], box, layers=("F.Cu", "B.Cu"), h: float = 0.1):
        """`polys`: layer -> the filled polygons of `net`."""
        x0, y0, x1, y1 = box
        self.h, self.x0, self.y0, self.layers, self.net, self.b = h, x0, y0, layers, net, b
        self.xs, self.ys = np.arange(x0 + h / 2, x1, h), np.arange(y0 + h / 2, y1, h)
        self.mask, self.idx, n = {}, {}, 0
        for lay in layers:
            m = np.zeros((len(self.ys), len(self.xs)), bool)
            shapes = list(polys.get(lay, [])) + [seg_poly(a, c, w) for a, c, w, sl_, k in b.segments if k == net and sl_ == lay]
            shapes += [p.poly for p in b.on_net(net) if lay in p.layers]
            for q in shapes:
                m |= _raster(q, self.xs, self.ys)
            for (x, y), size, k in b.vias:
                if k == net:
                    m |= (self.xs[None] - x) ** 2 + (self.ys[:, None] - y) ** 2 <= (size / 2) ** 2
            i = np.full(m.shape, -1)
            i[m] = np.arange(n, n + m.sum())
            n += int(m.sum())
            self.mask[lay], self.idx[lay] = m, i
        self.n = n

    def cells(self, ref: str, num: str) -> np.ndarray:
        got = [self.idx[lay][m & (self.idx[lay] >= 0)] for p in self.b.pad(ref, num) for lay in self.layers if lay in p.layers
               for m in [_raster(p.poly, self.xs, self.ys)]]
        return np.unique(np.concatenate(got)) if got else np.array([], int)

    def rim(self, layers) -> np.ndarray:
        """The copper at the box's edge on `layers`."""
        edge = np.ones((len(self.ys), len(self.xs)), bool)
        edge[1:-1, 1:-1] = False
        return np.concatenate([self.idx[lay][edge & (self.idx[lay] >= 0)] for lay in layers])

    def solve(self, src: list[tuple[str, str]], snk, amps: float) -> dict:
        """`amps` from `src`'s pads to `snk`'s (or to the cells `snk`): the resistance, the highest current density over 0.5 mm (A/mm of
        width) with its place, and what each via and through-hole pin carries from layer to layer."""
        rows, cols, vals = [], [], []

        def join(i, j, g):
            g = np.broadcast_to(g, i.shape)
            rows.extend((i, j, i, j)), cols.extend((i, j, j, i)), vals.extend((g, g, -g, -g))
        for lay in self.layers:
            q = self.idx[lay]
            for a, c in ((q[:, :-1], q[:, 1:]), (q[:-1], q[1:])):
                ok = (a >= 0) & (c >= 0)
                join(a[ok], c[ok], 1 / SHEET)
        holes = [(x, y, DRILL[s]) for (x, y), s, k in self.b.vias if k == self.net] + [
            (p.x, p.y, max(p.drill, 0.3)) for p in self.b.on_net(self.net) if p.kind == "thru_hole"]
        barrels = []
        for x, y, d in holes:
            c, r = int((x - self.x0) / self.h), int((y - self.y0) / self.h)
            if 0 <= r < len(self.ys) and 0 <= c < len(self.xs):
                at = [k for lay in self.layers if (k := self.idx[lay][r, c]) >= 0]
                g = (len(self.layers) - 1 or 1) / r_via(d)
                for u, v in zip(at, at[1:]):
                    join(np.array([u]), np.array([v]), g)
                    barrels.append((x, y, u, v, g))
        ends = [side if isinstance(side, np.ndarray) else np.concatenate([self.cells(*p) for p in side]) for side in (src, snk)]
        for k, cells in enumerate(ends):
            join(cells, np.full(len(cells), self.n + k), 1e5)
        size = self.n + 2
        lap = sp.csr_matrix((np.concatenate(vals), (np.concatenate(rows), np.concatenate(cols))), shape=(size, size))
        _n, part = csgraph.connected_components(lap, directed=False)
        if part[self.n] != part[self.n + 1]:
            return {"r": math.inf, "peak": math.inf, "at": None, "vias": {}, "v": None}
        keep = np.flatnonzero((part == part[self.n]) & (np.arange(size) != self.n + 1))
        inj = np.zeros(size)
        inj[self.n] = amps
        v = np.full(size, np.nan)
        v[self.n + 1] = 0.0
        v[keep] = sl.spsolve(lap[keep][:, keep].tocsc(), inj[keep])
        peak, at = 0.0, None
        for lay in self.layers:
            q = self.idx[lay]
            pot = np.where(q >= 0, v[q], np.nan)
            jx, jy = np.zeros(q.shape), np.zeros(q.shape)
            jx[:, :-1] = np.nan_to_num(np.abs(np.diff(pot, axis=1))) / SHEET / self.h
            jy[:-1] = np.nan_to_num(np.abs(np.diff(pot, axis=0))) / SHEET / self.h
            j = uniform_filter(np.hypot(jx, jy), max(1, round(0.5 / self.h)))
            if j.max() > peak:
                r, c = np.unravel_index(j.argmax(), j.shape)
                peak, at = float(j.max()), (lay, round(float(self.xs[c]), 1), round(float(self.ys[r]), 1))
        vias: dict = defaultdict(float)
        for x, y, i, j, g in barrels:
            vias[x, y] = max(vias[x, y], abs(v[i] - v[j]) * g)
        return {"r": v[self.n] / amps, "peak": peak, "at": at, "vias": dict(vias), "v": v}

    def spokes(self, ref: str, num: str, v: np.ndarray, out: float = 0.25) -> list[tuple[str, float]]:
        """The current across a ring `out` mm outside a pin's pads, on each layer, each separate piece of copper there one
        connection: [(layer, A)]."""
        found = []
        for lay in self.layers:
            near = np.full((len(self.ys), len(self.xs)), np.inf)
            for p in (p for p in self.b.pad(ref, num) if lay in p.layers):
                far = max(math.dist((p.x, p.y), c) for c in p.poly) + out + 3 * self.h
                for r in np.flatnonzero(np.abs(self.ys - p.y) < far):
                    for c in np.flatnonzero(np.abs(self.xs - p.x) < far):
                        near[r, c] = min(near[r, c], _out(p.poly, (self.xs[c], self.ys[r])))
            q = self.idx[lay]
            inner = (near <= out) & (q >= 0)
            pieces, n = label((near > out) & (near <= out + 1.5 * self.h) & (q >= 0), np.ones((3, 3)))
            for k in range(1, n + 1):
                amps = 0.0
                for dr, dc in ((0, 1), (0, -1), (1, 0), (-1, 0)):
                    nb = np.roll(q, (-dr, -dc), (0, 1))
                    hit = inner & (np.roll(pieces, (-dr, -dc), (0, 1)) == k)
                    amps += float(np.sum(v[q[hit]] - v[nb[hit]])) / SHEET
                found.append((lay, abs(amps)))
        return found


def _out(poly, p) -> float:
    return 0.0 if inside(p, poly) else min(_along(p, a, c)[1] for a, c in _edges(poly))
