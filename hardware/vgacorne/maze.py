"""A small maze router for the generated boards: two layers and a grid.

Every net is routed by itself, and may cross the others at first. Ground that two of
them want gets dearer from round to round, until one of them goes another way
("negotiated congestion", as PathFinder does it for FPGAs). The ground net has pours on
both layers and only needs a via at each pad; a pad whose pours turn out to be cut off
by the other tracks gets a track of its own to one that is not.

Good enough for boards of a dozen nets that the generator draws itself
(pcb.build_bay_*), so that moving a part means running it again rather than
redrawing tracks. The big boards are routed by hand or by Freerouting.

It only places tracks and vias on the board; KiCad's DRC has the last word.
"""

from __future__ import annotations

import heapq
import math
import random
from collections import Counter

import numpy as np
import pcbnew
import shapely
from shapely.geometry import LineString, Point, Polygon, box
from shapely.ops import unary_union

GRID = 0.1
CLEAR = 0.2
EDGE = 0.35                     # copper to the board's edge
VIA_D, VIA_DRILL = 0.6, 0.3
POUR_GAP, POUR_MIN = 0.25, 0.2    # as pcb.Builder.ground_zones sets them
VIA_COST = 6.0                  # mm of track
_STEPS = [(1, 0, 1.0), (-1, 0, 1.0), (0, 1, 1.0), (0, -1, 1.0),
          (1, 1, math.sqrt(2)), (1, -1, math.sqrt(2)), (-1, 1, math.sqrt(2)), (-1, -1, math.sqrt(2))]
LAYERS = (pcbnew.F_Cu, pcbnew.B_Cu)


class NoWay(RuntimeError):
    pass


def _mm(v) -> float:
    return pcbnew.ToMM(v)


def _shape(pad, layer) -> Polygon:
    poly = pcbnew.SHAPE_POLY_SET()
    pad.TransformShapeToPolygon(poly, layer, 0, pcbnew.FromMM(0.002), pcbnew.ERROR_INSIDE)
    o = poly.Outline(0)
    return Polygon([(_mm(o.CPoint(i).x), _mm(o.CPoint(i).y)) for i in range(o.PointCount())])


class Maze:
    def __init__(self, builder, outline: Polygon, cutouts: list[Polygon] = (), heads: list[tuple[float, float, float]] = (), seed: int = 1,
                 rests_on: Polygon | None = None):
        self.b, self.seed = builder, seed
        self.drawn: list = []
        self.seen: dict = {}
        self.inside = outline.difference(unary_union(list(cutouts))) if cutouts else outline
        x0, y0, x1, y1 = outline.bounds
        # The grid goes through the middle of the finest pads
        fine = [p.GetPosition() for fp in builder.board.GetFootprints() for p in fp.Pads()
                if 0 < min(p.GetSize().x, p.GetSize().y) < pcbnew.FromMM(0.4)]
        off = [Counter(round(_mm(v) % GRID, 3) for v in vs).most_common(1)[0][0] if vs else 0.0
               for vs in ([p.x for p in fine], [p.y for p in fine])]
        x0, y0 = math.floor(x0 / GRID) * GRID + off[0], math.floor(y0 / GRID) * GRID + off[1]
        self.x0, self.y0 = x0, y0
        self.nx, self.ny = int((x1 - x0) / GRID) + 2, int((y1 - y0) / GRID) + 2
        gx, gy = np.meshgrid(x0 + np.arange(self.nx) * GRID, y0 + np.arange(self.ny) * GRID, indexing="ij")
        self.gx, self.gy = gx, gy
        # Copper on each layer, as (net, shape); holes without copper belong to no net. Bare metal the
        # board lies on is grounded: it keeps the signals away, and its own pour may touch it
        self.copper: list[list[tuple[str, Polygon]]] = [[("", Point(x, y).buffer(r, 32)) for x, y, r in heads],
                                                        [("GND", rests_on)] if rests_on else []]
        self.pads: dict[str, list[tuple[Polygon, tuple[int, ...]]]] = {}
        self.holes: list[tuple[str, Polygon]] = []
        self.fine: list[tuple[str, Polygon]] = []       # pads of fine-pitch connectors
        for fp in builder.board.GetFootprints():
            for pad in fp.Pads():
                on = tuple(i for i, layer in enumerate(LAYERS) if pad.IsOnLayer(layer))
                net = pad.GetNetname()
                if pad.GetDrillSize().x:
                    c = pad.GetPosition()
                    self.holes.append((net, Point(_mm(c.x), _mm(c.y)).buffer(_mm(pad.GetDrillSize().x) / 2, 16)))
                if not on or not pad.GetSize().x:
                    continue
                for i in on:
                    self.copper[i].append((net, _shape(pad, LAYERS[i])))
                if min(pad.GetSize().x, pad.GetSize().y) < pcbnew.FromMM(0.4):
                    self.fine.append((net, _shape(pad, LAYERS[on[0]])))
                if net and not net.startswith("unconnected-"):
                    self.pads.setdefault(net, []).append((_shape(pad, LAYERS[on[0]]), on))

    def _mask(self, geom) -> np.ndarray:
        """The grid points inside ``geom``."""
        out = np.zeros((self.nx, self.ny), bool)
        where, part = self._part(geom)
        out[where] = part
        return out

    def _part(self, geom):
        if geom.is_empty:
            return (slice(0, 0), slice(0, 0)), np.zeros((0, 0), bool)
        x0, y0, x1, y1 = geom.bounds
        i0, i1 = max(int((x0 - self.x0) / GRID) - 1, 0), min(int((x1 - self.x0) / GRID) + 2, self.nx)
        j0, j1 = max(int((y0 - self.y0) / GRID) - 1, 0), min(int((y1 - self.y0) / GRID) + 2, self.ny)
        where = slice(i0, max(i0, i1)), slice(j0, max(j0, j1))
        shapely.prepare(geom)
        return where, shapely.contains_xy(geom, self.gx[where], self.gy[where])

    def _round(self, out: np.ndarray, shapes, by: float) -> None:
        """Mark in ``out`` the points closer than ``by`` to any of the shapes."""
        for s in shapes:
            key = id(s), round(by, 4)
            if key not in self.seen:
                self.seen[key] = s, *self._part(s.buffer(by - 1e-6))    # keeps s, so its id stays its own
            _, where, part = self.seen[key]
            out[where] |= part

    def _free(self, net: str, half: float, layer: int, clear: float = CLEAR) -> np.ndarray:
        """Where the middle of something ``half`` mm in radius may go."""
        taken = np.zeros((self.nx, self.ny), bool)
        self._round(taken, [s for n, s in self.copper[layer] if n != net], clear + half)
        self._round(taken, [h for n, h in self.holes if n != net or not n], 0.25 + half)
        key = "inside", half
        if key not in self.seen:
            self.seen[key] = self._mask(self.inside.buffer(-(EDGE + half)))
        return self.seen[key] & ~taken

    def _via_free(self, net: str) -> np.ndarray:
        taken = np.zeros((self.nx, self.ny), bool)
        self._round(taken, [h for _, h in self.holes], 0.3 + VIA_DRILL / 2)     # hole to hole, own net too
        # not in a pad: the solder would run into it
        self._round(taken, [s for s, _ in self.pads.get(net, ())], VIA_D / 2 + 0.05)
        # nor right behind a fine-pitch connector's pins, where it would wall in the ones beside it
        self._round(taken, [s for n, s in self.fine if n != net], 1.1)
        return self._free(net, VIA_D / 2, 0) & self._free(net, VIA_D / 2, 1) & ~taken

    def solve(self, nets: list[tuple[str, float]], ground: str, done, rounds: int = 80) -> None:
        """Route everything, then ask ``done()`` whether the pours reach every ground pad."""
        self.laid: dict[str, list] = {}                     # net: its (path, width)
        self.shapes: dict[str, list] = {}                   # net: its (layer or None for a via, shape)
        self.dear = np.zeros((2, self.nx, self.ny))
        self.bridges: set[tuple[int, int]] = set()          # ground pads joined by a track
        nets = [*nets, (ground, 0.3)]
        dice = random.Random(self.seed)                     # the same board every time
        for n in range(rounds):
            self.now = 0.6 * 1.35 ** min(n, 12)
            if n > 4:
                dice.shuffle(nets)                          # so that no two keep swapping places
            for net, width in nets:
                self.shapes.pop(net, None)
                self.laid[net] = (self.ground if net == ground else self.route)(net, width)
                self.shapes[net] = self._shapes(self.laid[net])
            clash = self._clashes()
            if not clash.any():
                cut = self._cut_off(ground)
                if not cut:
                    self._commit()
                    self.stitch(ground)
                    if done():
                        return
                    raise NoWay("KiCad finds a ground pad the pours leave out: move something")
                self.bridges |= cut
            self.dear += 3.0 * clash
        raise NoWay(f"nets still cross at {self._where(clash)}: move something")

    def _cut_off(self, ground: str) -> set[tuple[int, int]]:
        """Ground pads the pours don't join to the rest, each with the nearest pad of the rest."""
        nodes, on = [], []                                  # every piece of ground copper, and its layers
        for shape, layers in self.pads[ground]:
            nodes.append(shape)
            on.append(set(layers))
        pads = len(nodes)
        for layer, shape in self.shapes[ground]:
            nodes.append(shape)
            on.append({0, 1} if layer is None else {layer})
        for layer in (0, 1):
            others = [s for n, s in self.copper[layer] if n not in (ground, "")]
            others += [s for n, shapes in self.shapes.items() if n != ground for i, s in shapes if i in (None, layer)]
            others += [h for _, h in self.holes]
            pour = self.inside.buffer(-0.32).difference(unary_union([s.buffer(POUR_GAP) for s in others]))
            pour = pour.buffer(-POUR_MIN / 2).buffer(POUR_MIN / 2 - 0.01)
            for part in getattr(pour, "geoms", [pour]):
                nodes.append(part)
                on.append({layer})
        root = list(range(len(nodes)))

        def find(k):
            while root[k] != k:
                k = root[k]
            return k

        tracks = pads + len(self.shapes[ground])
        for a in range(len(nodes)):
            for c in range(a + 1, len(nodes)):
                if on[a] & on[c] and find(a) != find(c) and nodes[a].intersects(nodes[c]):
                    if a < pads and c >= tracks and nodes[a].area <= 2.0:
                        continue                            # small pads don't touch the pour: they have their stubs
                    root[find(a)] = find(c)
        groups = Counter(find(k) for k in range(pads))
        main = max(groups, key=lambda g: (groups[g], -g))
        rest = [k for k in range(pads) if find(k) == main]
        return {(k, min(rest, key=lambda m: nodes[k].distance(nodes[m]))) for k in range(pads) if find(k) != main}

    def _where(self, clash) -> list[tuple[float, float]]:
        return sorted({tuple(round(v) for v in self._xy(i, j)) for _, i, j in zip(*np.nonzero(clash))})

    def _shapes(self, laid) -> list:
        out = []
        for path, width in laid:
            for layer, run in self._runs(path):
                if len(run) > 1:
                    out.append((layer, LineString([self._xy(*p) for p in run]).buffer(width / 2)))
            out += [(None, Point(self._xy(*v)).buffer(VIA_D / 2, 16)) for v in self._vias(path)]
        return out

    def _clashes(self) -> np.ndarray:
        """The grid points round every place where two nets are closer than they may be."""
        out = np.zeros((2, self.nx, self.ny), bool)
        for layer in (0, 1):
            every = [(net, s) for net, shapes in self.shapes.items() for on, s in shapes if on in (None, layer)]
            tree = shapely.STRtree([s for _, s in every])
            for a, c in tree.query([s for _, s in every], "dwithin", CLEAR - 0.002).T:
                if a < c and every[a][0] != every[c][0]:
                    out[layer] |= self._mask(every[a][1].buffer(CLEAR / 2 + 0.08)
                                             .intersection(every[c][1].buffer(CLEAR / 2 + 0.08)))
        return out

    def _toll(self, net: str, half: float, via: bool) -> np.ndarray:
        """What the tracks of the other nets add to a step at each point."""
        out = np.zeros((2, self.nx, self.ny))
        for other, shapes in self.shapes.items():
            if other == net:
                continue
            for layer in (0, 1):
                one = np.zeros((self.nx, self.ny), bool)
                self._round(one, [s for on, s in shapes if on in (None, layer)], CLEAR + half)
                out[layer] += one
        out = out * self.now + self.dear
        return out.sum(axis=0) if via else out

    @staticmethod
    def _runs(path) -> list:
        """A path as its corners, layer by layer."""
        runs, run = [], [path[0]]
        for p, q in zip(path, path[1:]):
            if p[0] != q[0]:
                runs.append(run)
                run = []
            run.append(q)
        runs.append(run)
        out = []
        for run in runs:
            keep = [p[1:3] for k, p in enumerate(run) if not 0 < k < len(run) - 1
                    or (p[1] - run[k - 1][1], p[2] - run[k - 1][2]) != (run[k + 1][1] - p[1], run[k + 1][2] - p[2])]
            out.append((run[0][0], keep))
        return out

    @staticmethod
    def _vias(path) -> list:
        out = [p[1:3] for p, q in zip(path, path[1:]) if p[0] != q[0]]
        return out + ([path[-1][1:3]] if len(path[-1]) == 4 else [])

    def route(self, net: str, width: float) -> list:
        """The paths that join all of a net's pads."""
        pads = self.pads[net]
        free = [self._free(net, width / 2, i) for i in (0, 1)]
        via = self._via_free(net)
        toll, via_toll = self._toll(net, width / 2, False), self._toll(net, VIA_D / 2, True)
        masks = []
        for shape, on in pads:
            m = np.zeros((2, self.nx, self.ny), bool)
            core = shape.buffer(-0.12) if not shape.buffer(-0.12).is_empty else shape
            for i in on:
                m[i] = self._mask(core)
                if not m[i].any():  # smaller than the grid: its middle
                    c = shape.centroid
                    m[i][round((c.x - self.x0) / GRID), round((c.y - self.y0) / GRID)] = True
                near = np.zeros((self.nx, self.ny), bool)
                self._round(near, [s for n, s in self.copper[i] if n != net], CLEAR + width / 2)
                free[i] = free[i] | (m[i] & ~near)
            masks.append(m)
        tree, left, laid = masks[0].copy(), list(range(1, len(masks))), []
        while left:
            goal = np.zeros_like(tree)
            for k in left:
                goal |= masks[k]
            path = self._search(net, tree, goal, free, via, toll, via_toll)
            laid.append((path, width))
            for i, x, y in path:
                tree[i, x, y] = True
            for x, y in self._vias(path):
                via &= np.hypot(self.gx - self.gx[x, y], self.gy - self.gy[x, y]) >= 0.3 + VIA_DRILL
            i, x, y = path[-1]
            hit = next(k for k in left if masks[k][i, x, y])
            tree |= masks[hit]
            left.remove(hit)
        return laid

    def ground(self, net: str, width: float) -> list:
        """A short track and a via for each surface pad of the net that has the pours."""
        laid, via = [], self._via_free(net)
        for shape, on in self.pads[net]:
            if len(on) == 2:
                continue
            start = np.zeros((2, self.nx, self.ny), bool)
            start[on[0]] = self._mask(shape.buffer(-0.12))
            x0, y0, x1, y1 = shape.bounds
            w = min(width, 0.2) if min(x1 - x0, y1 - y0) < 0.4 else width
            free = [self._free(net, w / 2, i) for i in (0, 1)]
            free[on[0]] |= start[on[0]]
            # or a connector's big lug, which the pour reaches
            lugs = [s for s, o in self.pads[net] if o == on and s is not shape and s.area > 2.0]
            lug = self._mask(unary_union(lugs).buffer(-0.3)) if lugs else np.zeros((self.nx, self.ny), bool)
            free[on[0]] |= lug
            goal = np.zeros_like(start)
            goal[on[0]] = (via | lug) & self._mask(shape.buffer(4.0))
            toll = self._toll(net, w / 2, False)
            end = np.where(lug, 0.0, self._toll(net, VIA_D / 2, True))      # the via's own toll, on arrival
            path = self._search(net, start, goal, free, np.zeros_like(via), toll, end, end)
            if not lug[path[-1][1], path[-1][2]]:
                path[-1] = (*path[-1], "via")
                x, y = path[-1][1:3]
                via &= np.hypot(self.gx - self.gx[x, y], self.gy - self.gy[x, y]) >= 0.3 + VIA_DRILL
            laid.append((path, w))
        for a, c in sorted(self.bridges):
            ends = []
            free = [self._free(net, 0.1, i) for i in (0, 1)]
            for k in (a, c):
                shape, on = self.pads[net][k]
                ends.append(np.zeros((2, self.nx, self.ny), bool))
                for i in on:
                    ends[-1][i] = self._mask(shape.buffer(-0.12))
                    free[i] = free[i] | ends[-1][i]
            path = self._search(net, *ends, free, via, self._toll(net, 0.1, False), self._toll(net, VIA_D / 2, True))
            for x, y in self._vias(path):
                via &= np.hypot(self.gx - self.gx[x, y], self.gy - self.gy[x, y]) >= 0.3 + VIA_DRILL
            laid.append((path, 0.2))
        return laid

    def stitch(self, net: str, pitch: float = 5.0) -> None:
        """More vias between the two pours, wherever there is room."""
        ok = self._via_free(net)
        for x in np.arange(self.x0 + 1.0, self.x0 + self.nx * GRID, pitch):
            for y in np.arange(self.y0 + 1.0, self.y0 + self.ny * GRID, pitch):
                d = np.where(ok, np.hypot(self.gx - x, self.gy - y), 1e9)
                if d.min() < pitch / 3:
                    at = self._xy(*np.unravel_index(int(d.argmin()), d.shape))
                    self._via(net, *at)
                    ok &= np.hypot(self.gx - at[0], self.gy - at[1]) > 1.5

    def _xy(self, i: int, j: int) -> tuple[float, float]:
        return round(float(self.x0 + i * GRID), 4), round(float(self.y0 + j * GRID), 4)

    def _search(self, net, start, goal, free, via, toll, via_toll, end=None) -> list[tuple[int, int, int]]:
        """A* over both layers, on plain lists with a rim of blocked points round each layer."""
        ny = self.ny + 2
        size = (self.nx + 2) * ny
        pad = lambda m: np.pad(m, 1).ravel()  # noqa: E731
        ways = np.concatenate([pad(free[i] | goal[i]) for i in (0, 1)]).tolist()
        ends = np.concatenate([pad(goal[i]) for i in (0, 1)])
        if not ends.any():
            raise NoWay(f"no way for {net}")
        gi, gj = np.nonzero(ends.reshape(2, -1, ny).any(axis=0))
        ii, jj = np.meshgrid(np.arange(self.nx + 2), np.arange(ny), indexing="ij")
        dx = np.maximum(np.maximum(gi.min() - ii, ii - gi.max()), 0)        # to the box round every goal:
        dy = np.maximum(np.maximum(gj.min() - jj, jj - gj.max()), 0)        # never more than the way there
        far = (GRID * (np.maximum(dx, dy) + (math.sqrt(2) - 1) * np.minimum(dx, dy))).ravel().tolist() * 2
        ends, down = ends.tolist(), pad(via).tolist() * 2
        toll = np.concatenate([pad(toll[i]) for i in (0, 1)]).tolist()
        via_toll = pad(via_toll).tolist() * 2
        end = pad(end).tolist() * 2 if end is not None else None
        paid = set()
        steps = [(a * ny + c, w * GRID) for a, c, w in _STEPS]
        best, back = [1e9] * (2 * size), [-1] * (2 * size)
        heap = []
        for k in np.nonzero(np.concatenate([pad(start[i]) for i in (0, 1)]))[0].tolist():
            best[k] = 0.0
            heap.append((far[k], 0, k, -1))
        heapq.heapify(heap)
        push, pop, n = heapq.heappush, heapq.heappop, 0
        while heap:
            total, _, k, came = pop(heap)
            cost = best[k]
            if total > cost + far[k] + 1e-9 and came != -2:
                continue
            if ends[k] and end is not None and k not in paid:
                paid.add(k)                                 # the toll for the via that goes here
                if end[k]:
                    n += 1
                    push(heap, (total + 0.5 * end[k], n, k, -2))
                    came = -1
                    ends_here = False
                else:
                    ends_here = True
            else:
                ends_here = ends[k] and (end is None or came == -2)
            if ends_here:
                path = []
                while k >= 0:
                    path.append((k // size, k % size // ny - 1, k % size % ny - 1))
                    k = back[k]
                return path[::-1]
            for d, (off, w) in enumerate(steps):
                q = k + off
                if ways[q]:
                    step = cost + w * (1.0 + toll[q]) + (0.0 if came == d or came < 0 else 0.05)
                    if step < best[q] - 1e-9:
                        best[q], back[q] = step, k
                        n += 1
                        push(heap, (step + far[q], n, q, d))
            if down[k]:
                q = (k + size) % (2 * size)
                step = cost + VIA_COST + via_toll[q]
                if step < best[q] - 1e-9:
                    best[q], back[q] = step, k
                    n += 1
                    push(heap, (step + far[q], n, q, -1))
        raise NoWay(f"no way for {net}")

    def _commit(self) -> None:
        """Put the paths on the board."""
        for net, laid in self.laid.items():
            for path, width in laid:
                for layer, run in self._runs(path):
                    pts = [self._xy(*p) for p in run]
                    for p, q in zip(pts, pts[1:]):
                        t = pcbnew.PCB_TRACK(self.b.board)
                        t.SetStart(pcbnew.VECTOR2I_MM(*p))
                        t.SetEnd(pcbnew.VECTOR2I_MM(*q))
                        t.SetLayer(LAYERS[layer])
                        t.SetWidth(pcbnew.FromMM(width))
                        t.SetNet(self.b.net(net))
                        self.b.board.Add(t)
                        self.drawn.append(t)
                    if len(pts) > 1:
                        self.copper[layer].append((net, LineString(pts).buffer(width / 2)))
                for v in self._vias(path):
                    self._via(net, *self._xy(*v))

    def _via(self, net, x, y) -> None:
        v = pcbnew.PCB_VIA(self.b.board)
        v.SetPosition(pcbnew.VECTOR2I_MM(x, y))
        v.SetWidth(pcbnew.FromMM(VIA_D))
        v.SetDrill(pcbnew.FromMM(VIA_DRILL))
        v.SetNet(self.b.net(net))
        self.b.board.Add(v)
        self.drawn.append(v)
        for side in self.copper:
            side.append((net, Point(x, y).buffer(VIA_D / 2, 16)))
        self.holes.append((net, Point(x, y).buffer(VIA_DRILL / 2, 16)))
