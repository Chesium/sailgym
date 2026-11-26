"""M9 Nav-ready path follower (post-hoc, exploratory; plan §6 M9).

A path is a polyline from (0, 0) through ``points`` in the world frame. The
navigable water is an optional corridor around it (half-width varying along
the path, the path offset inside it) minus obstacle discs, inside an outer box.
The policy follows the path one **sub-goal** at a time: path vertices plus
points inserted so no sub-goal leg is longer than ``sub_max``. Each sub-goal
leg is an M8 leg (leg frame along +y, gate line at the sub-goal), so M8's
features carry over; the two corridor-edge features are replaced by K
free-space rays (distance to non-navigable water, clipped at 50 m).

Episode boundaries: Rust keeps physics, capsize, the outer box and the time
limit. Leaving the navigable water (corridor or obstacle), passing the final
gate (finish) and crossing the final gate line outside ±5 m (mark missed) are
decided here, from the true state at decision resolution (0.05 s) — the M9
plan's declared stopgap for a Rust geometry variant.

Wind is the gust field with a per-episode reset seed (``wind_seed``). Sensor
noise (position, heading, wind direction) is applied to the policy's view
only, held for one policy step; physics, reward and termination use the true
state.

The trainer, evaluator and exact replay are M8's (``m8_leg``), run with this
module's vec, observation, generator and splits substituted.

  m9_path.py manifests                     write configs/M9_paths.json (frozen)
  m9_path.py train NAME --seed S [m8 train args, --sub-max --noise-scale]
  m9_path.py heldout OUT.json RUN [--splits ...]
  m9_path.py rule OUT.json                 RuleSailor on every split
  m9_path.py results OUT.json FILES...
  m9_path.py report [PREFIX ...]
"""

from __future__ import annotations

import collections
import hashlib
import json
import math
import sys
from dataclasses import asdict, dataclass, fields, replace

import m8_leg as m8
import numpy as np
from m6_tune import CODE, upwind_angle
from sailing import (
    HERE,
    REPO,
    RS,
    Condition,
    Task,
    TaskEnv,
    TransitionReward,
    scenario_json,
    wrap_deg,
)

import sailgym_core

U, NRS, COL_D, COL_W = m8.U, m8.NRS, m8.COL_D, m8.COL_W
M8LegVec = m8.LegVec  # M8's own env, kept before install() substitutes PathVec
RAY_DEG = (0.0, 30.0, -30.0, 60.0, -60.0, 90.0, -90.0, 135.0, -135.0, 180.0)
K = len(RAY_DEG)
RAY_MAX = 50.0
COL_REM = NRS + 2  # path length remaining after the current sub-goal
COL_RAY = NRS + 3
NA9 = NRS + 3 + K
OBS9 = 17 + K  # M8's 19 features with 2 edges replaced by K rays
GATE = m8.GATE_HALF
WCLASS = (("5-10", 5.0, 10.0), ("10-20", 10.0, 20.0), ("20-40", 20.0, 40.0))
MANIFEST9 = HERE / "configs" / "M9_paths.json"
OUT = REPO / "runs/ese3990/M9"
SEEDS9 = {"validation": 9101, "test": 9102, "shift": 9103, "panel": 9190}
TRAIN_SEED9 = 9104
PER_CELL9 = {"validation": 4, "test": 10, "shift": 4, "panel": 2}
N_PATHS9 = {"validation": 20, "test": 50, "shift": 20, "panel": 10}
N_ROUTES9 = {"test": 5}  # km-scale routes (test only)


# ---------------------------------------------------------------------------
# Paths, geometry and the generator
# ---------------------------------------------------------------------------


@dataclass(frozen=True)
class PathEp:
    id: str
    points: tuple  # ((x, y), ...) after the start (0, 0), world frame (x east, y north)
    width: float | None  # mean corridor half-width, m; None = open water
    taper: float  # relative change of the half-width from start to end
    offset: float  # path offset in the corridor (+ = more water to the left)
    obstacles: tuple  # ((x, y, r), ...)
    wind_speed: float
    wind_from_deg: float  # world compass FROM
    heading_deg: float  # initial compass heading
    speed: float  # initial surge speed
    noise: tuple  # (sigma position m, sigma heading deg, sigma wind direction deg)
    wind_seed: int
    gust: bool = True
    sub_max: float = 100.0
    kind: str = "leg"  # leg | path | route

    @property
    def pts(self) -> np.ndarray:
        return np.array([(0.0, 0.0), *self.points], float)

    @property
    def length(self) -> float:
        return float(np.hypot(*np.diff(self.pts, axis=0).T).sum())

    @property
    def D(self) -> float:  # first sub-goal leg length (M8 compatibility)
        return float(np.hypot(*self.subgoals()[0][0]))

    @property
    def W(self):
        return self.width

    @property
    def beta(self) -> float:
        """|bearing of the first segment to the wind|, deg (0 = dead upwind)."""
        (x, y) = self.points[0]
        seg = math.degrees(math.atan2(x, y))  # compass bearing of the first segment
        return abs(wrap_deg(self.wind_from_deg - seg))

    @property
    def wclass(self) -> str:
        if self.width is None:
            return "open"
        return next(n for n, lo, hi in WCLASS if self.width < hi or n == "20-40")

    @property
    def bin(self) -> str:
        if self.kind != "leg":
            return self.kind
        return next(n for n, _, hi in m8.BINS if self.beta < hi or n == "run")

    @property
    def cell(self) -> str:
        return f"{self.bin}|{self.wclass}"

    def subgoals(self):
        """Sub-goal points and the path length remaining after each."""
        pts, out = self.pts, []
        for a, b in zip(pts[:-1], pts[1:], strict=True):
            n = max(1, math.ceil(np.hypot(*(b - a)) / self.sub_max - 1e-9))
            out += [a + (b - a) * (k / n) for k in range(1, n + 1)]
        out = np.array(out)
        seg = np.hypot(*np.diff(np.vstack([[0.0, 0.0], out]), axis=0).T)
        rem = seg[::-1].cumsum()[::-1] - seg  # remaining after sub-goal k
        return out, rem

    def to_dict(self):
        return asdict(self)

    @staticmethod
    def from_dict(d):
        d = dict(d)
        d["points"] = tuple(map(tuple, d["points"]))
        d["obstacles"] = tuple(map(tuple, d["obstacles"]))
        d["noise"] = tuple(d["noise"])
        return PathEp(**d)


def compass_dir(bearing_deg):
    b = math.radians(bearing_deg)
    return np.array([math.sin(b), math.cos(b)])


@dataclass
class PathTask(Task):
    ep: PathEp | None = None
    with_route: bool = False

    def spec(self, cond=None) -> sailgym_core.Spec:
        e = self.ep
        doc = json.loads(
            scenario_json(Condition(e.id, e.wind_speed, e.wind_from_deg, e.heading_deg))
        )
        doc["initial_state"]["speed"] = e.speed
        doc["wind"]["mode"] = "gust" if e.gust else "uniform"
        kw = {}
        if self.with_route:  # RuleSailor's guidance sensor needs the route
            pts = e.pts
            kw["route_json"] = sailgym_core.route_waypoints(
                (0.0, 0.0), [tuple(p) for p in pts[1:].tolist()], GATE
            )
        return sailgym_core.Spec(
            json.dumps(doc, sort_keys=True),
            max_steps=self.max_steps,
            autoreset="Disabled",
            cadence=self.cadence,
            bounds=self.bounds,
            log_decisions=False,
            **kw,
        )


def path_task(ep: PathEp, with_route=False) -> PathTask:
    n = m8.budget_decisions(ep.length)
    pts = ep.pts
    pad = 80.0 if ep.width is None else ep.width * 2.6 + 40.0
    lo, hi = pts.min(0) - pad, pts.max(0) + pad
    t = replace(
        U,
        name="M9path",
        target=tuple(pts[-1]),
        budget_s=n * U.decision_dt,
        max_steps=n * U.cadence,
        bounds=(float(lo[0]), float(lo[1]), float(hi[0]), float(hi[1])),
        route_json="",
    )
    return PathTask(
        **{f.name: getattr(t, f.name) for f in fields(Task)},
        ep=ep,
        with_route=with_route,
    )


def _start(rng, shift=False):
    """M8's starts, as a heading relative to the first segment."""
    return m8._start(rng, shift)


def _polyline(rng, n_seg, first_bearing, lens=(20.0, 150.0), turn=150.0):
    p, b, pts = np.zeros(2), first_bearing, []
    for k in range(n_seg):
        if k:
            b += rng.uniform(-turn, turn)
        p = p + rng.uniform(*lens) * compass_dir(b)
        pts.append(tuple(np.round(p, 2)))
    return tuple(pts)


def _corridor(rng, wclass):
    """(width, taper, offset) for a width class; None width = open water."""
    if wclass == "open":
        return None, 0.0, 0.0
    lo, hi = next((lo, hi) for n, lo, hi in WCLASS if n == wclass)
    w = rng.uniform(lo, hi)
    taper = rng.uniform(-0.5, 0.5)
    offset = rng.uniform(-0.6, 0.6) if rng.random() < 0.5 else 0.0
    return round(w, 2), round(taper, 3), round(offset, 3)


def _obstacles(rng, pts, width, taper, offset, n):
    """Up to n discs near the path that leave >= 8 m of water on one side and
    keep >= 10 m clear of the start and the goal."""
    out, segs = [], np.diff(pts, axis=0)
    lens = np.hypot(*segs.T)
    total = lens.sum()
    for _ in range(20 * n):
        if len(out) >= n:
            break
        s = rng.uniform(0.15, 0.85) * total
        j = int(np.searchsorted(lens.cumsum(), s))
        t = (s - (lens.cumsum()[j] - lens[j])) / lens[j]
        c = pts[j] + segs[j] * t
        nrm = np.array([-segs[j][1], segs[j][0]]) / lens[j]  # left normal
        r = rng.uniform(2.0, 8.0)
        if width is None:
            lat = rng.uniform(-20.0, 20.0)
        else:
            w = width * (1 + taper * (s / total - 0.5))
            wl, wr = w * (1 + offset), w * (1 - offset)
            room = max(wl, wr) - 8.0 - 2 * r  # leave >= 8 m on the wider side
            if room <= 0:
                continue
            side = 1 if wl >= wr else -1  # put the disc toward the narrower side
            lat = -side * rng.uniform(0.0, min(room, wr if side > 0 else wl))
        pos = c + nrm * lat
        if min(np.hypot(*(pos - pts[0])), np.hypot(*(pos - pts[-1]))) < r + 10.0:
            continue
        out.append((round(float(pos[0]), 2), round(float(pos[1]), 2), round(r, 2)))
    return tuple(out)


def make_ep(
    rng,
    i,
    *,
    kind="leg",
    beta=None,
    wclass=None,
    D=None,
    shift=False,
    noise=(2.0, 5.0, 10.0),
    speed=(3.0, 9.0),
    sub_max=100.0,
    p_obst=1 / 3,
    wcum=(0.25, 0.5, 0.75),
):
    """One item. ``beta`` = signed bearing to the wind of the first segment."""
    first = rng.uniform(0.0, 360.0)
    b = rng.uniform(-180, 180) if beta is None else beta
    if wclass is None:
        u = rng.random()
        a, b, c = wcum  # cumulative shares of open, 5-10, 10-20 (rest 20-40)
        wclass = (
            "open" if u < a else ("5-10" if u < b else ("10-20" if u < c else "20-40"))
        )
    if kind == "leg":
        pts = ((tuple(np.round((D or rng.uniform(20, 150)) * compass_dir(first), 2))),)
    elif kind == "path":
        pts = _polyline(rng, int(rng.integers(2, 7)), first)
    else:  # km-scale route
        pts = _polyline(rng, int(rng.integers(15, 31)), first, (40.0, 150.0), 120.0)
    width, taper, offset = _corridor(rng, wclass)
    obst = ()
    if rng.random() < p_obst:
        obst = _obstacles(
            rng,
            np.array([(0.0, 0.0), *pts]),
            width,
            taper,
            offset,
            int(rng.integers(1, 4)),
        )
    hd_rel, sp = _start(rng, shift)
    ws = (2.5, 10.0)[int(rng.integers(2))] if shift else rng.uniform(*speed)
    sig = tuple(round(float(rng.uniform(0, s)), 3) for s in noise)
    if shift:
        sig = tuple(2 * s for s in sig)
    return PathEp(
        id=i,
        points=pts,
        width=width,
        taper=taper,
        offset=offset,
        obstacles=obst,
        wind_speed=round(ws, 2),
        wind_from_deg=round((first + b) % 360, 1),
        heading_deg=round((first + hd_rel) % 360, 1),
        speed=round(sp, 2),
        noise=sig,
        wind_seed=int(rng.integers(0, 2**31 - 1)),
        sub_max=sub_max,
        kind=kind,
    )


class PathGen:
    """Training items for one seed: half single legs, half 2–6-segment paths.
    ``p_up`` redraws that share of first segments as beats (|β| < 60°)."""

    def __init__(self, seed, widths=None, beta=None, p_up=0.0):
        self.rng = np.random.default_rng([TRAIN_SEED9, seed])
        self.seed, self.p_up, self.k = seed, p_up, 0
        self.noise_scale, self.sub_max, self.mode = 1.0, 100.0, "full"
        self.p_obst, self.wcum = 1 / 3, (0.25, 0.5, 0.75)
        # attributes M8's trainer sets; unused by paths
        self.widths, self.beta, self.p_narrow, self.p_hard = widths, beta, 0.0, 0.0
        self.hard_widths, self.hard_dmin, self.hard_beta, self.d_max = (
            None,
            None,
            None,
            150.0,
        )

    def __call__(self) -> PathEp:
        self.k, rng = self.k + 1, self.rng
        beta = None
        if self.p_up and rng.random() < self.p_up:
            beta = rng.uniform(0.0, 60.0) * rng.choice([-1, 1])
        if self.mode == "straight":  # P1: M8's task (centred, constant, uniform wind)
            leg = m8.training_leg(
                rng, f"train-s{self.seed}-{self.k:07d}", p_up=self.p_up
            )
            return from_m8_leg(leg, int(rng.integers(0, 2**31 - 1)))
        kind = "leg" if rng.random() < 0.5 else "path"
        sm = self.sub_max if np.isscalar(self.sub_max) else rng.uniform(*self.sub_max)
        noise = tuple(self.noise_scale * s for s in (2.0, 5.0, 10.0))
        return make_ep(
            rng,
            f"train-s{self.seed}-{self.k:07d}",
            kind=kind,
            beta=beta,
            noise=noise,
            sub_max=round(float(sm), 1),
            p_obst=self.p_obst,
            wcum=self.wcum,
        )


def from_m8_leg(leg, wind_seed=0):
    """An M8 leg as an M9 path: straight, centred, constant width, uniform wind."""
    return PathEp(
        id=leg.id,
        points=((0.0, float(leg.D)),),
        width=leg.W,
        taper=0.0,
        offset=0.0,
        obstacles=(),
        wind_speed=leg.wind_speed,
        wind_from_deg=leg.wind_from_deg,
        heading_deg=leg.heading_deg,
        speed=leg.speed,
        noise=(0.0, 0.0, 0.0),
        wind_seed=wind_seed,
        gust=False,
        sub_max=1e9,
    )


def split_eps(name):
    rng = np.random.default_rng(SEEDS9[name])
    shift = name == "shift"
    out = []
    for bi, (_, lo, hi) in enumerate(m8.BINS):
        for wi, wc in enumerate(("open", "20-40", "10-20", "5-10")):
            for j in range(PER_CELL9[name]):
                b = rng.uniform(lo, hi) * rng.choice([-1, 1])
                D = m8.EVAL_D[(j + bi + wi) % 3]
                out.append(
                    make_ep(
                        rng,
                        f"{name}-{len(out):03d}",
                        beta=b,
                        wclass=wc,
                        D=D,
                        shift=shift,
                    )
                )
    for j in range(N_PATHS9[name]):
        wc = ("open", "20-40", "10-20", "5-10")[j % 4]
        out.append(
            make_ep(rng, f"{name}-p{j:03d}", kind="path", wclass=wc, shift=shift)
        )
    for j in range(N_ROUTES9.get(name, 0)):
        wc = ("open", "20-40", "10-20", "20-40", "open")[j % 5]
        out.append(make_ep(rng, f"{name}-r{j:03d}", kind="route", wclass=wc))
    return out


def write_manifests():
    if MANIFEST9.exists():
        raise SystemExit(f"{MANIFEST9} is frozen")
    doc = {
        "generator_version": 1,
        "created": "2026-11-25",
        "label": "M9 path follower (post-hoc, exploratory)",
        "seeds": SEEDS9,
        "training_generator_seed": TRAIN_SEED9,
        "ray_deg": RAY_DEG,
        "splits": {s: [e.to_dict() for e in split_eps(s)] for s in SEEDS9},
    }
    MANIFEST9.write_text(json.dumps(doc, indent=1))
    print(MANIFEST9, {s: len(v) for s, v in doc["splits"].items()})


def write_ref():
    """The plan's reference paths: M8's routes (windward-leeward, triangle, the
    M7 10 m channels of 80 and 160 m, three random 5-leg routes) under the
    first 20 M-series test conditions; ``ref_clean`` uniform wind and no noise
    (M8-comparable), ``ref`` gusts and noise drawn as in validation."""
    from sailing import load_manifest

    path = HERE / "configs" / "M9_paths_ref.json"
    if path.exists():
        raise SystemExit(f"{path} is frozen")
    rts = json.loads(m8.MANIFEST.read_text())["routes"]
    conds = load_manifest("test")[:20]
    rng = np.random.default_rng(9105)
    splits = {"ref_clean": [], "ref": []}
    for name, r in rts.items():
        for c in conds:
            base = dict(
                points=tuple(map(tuple, r["waypoints"])),
                width=r["W"],
                taper=0.0,
                offset=0.0,
                obstacles=(),
                wind_speed=c.wind_speed,
                wind_from_deg=c.wind_bearing_deg,
                heading_deg=c.heading_deg,
                speed=0.0,
                kind="route",
            )
            splits["ref_clean"].append(
                PathEp(
                    id=f"{name}@{c.id}",
                    noise=(0.0, 0.0, 0.0),
                    wind_seed=0,
                    gust=False,
                    **base,
                )
            )
            sig = tuple(round(float(rng.uniform(0, x)), 3) for x in (2.0, 5.0, 10.0))
            splits["ref"].append(
                PathEp(
                    id=f"{name}@{c.id}~g",
                    noise=sig,
                    wind_seed=int(rng.integers(0, 2**31 - 1)),
                    **base,
                )
            )
    doc = {
        "created": "2026-11-25",
        "source": "configs/M8_legs.json routes x M-series test[:20]",
        "splits": {k: [e.to_dict() for e in v] for k, v in splits.items()},
    }
    path.write_text(json.dumps(doc, indent=1))
    print(path, {k: len(v) for k, v in splits.items()})


FRESH9 = {"fresh": 9109}


def write_fresh(name):
    """A fresh held-out set (test composition without routes: 10 legs per
    bearing x width cell + 50 paths), written after the last tuning step and
    scored once."""
    path = HERE / "configs" / f"M9_paths_{name}.json"
    if path.exists():
        raise SystemExit(f"{path} is frozen")
    SEEDS9[name], PER_CELL9[name], N_PATHS9[name] = FRESH9[name], 10, 50
    eps = split_eps(name)
    doc = {
        "created": "2026-11-25",
        "seed": FRESH9[name],
        "generator_version": 1,
        "splits": {name: [e.to_dict() for e in eps]},
    }
    path.write_text(json.dumps(doc, indent=1))
    print(path, len(eps))


def load_split(name):
    if name.startswith("ref"):
        doc = json.loads((HERE / "configs" / "M9_paths_ref.json").read_text())
        return [PathEp.from_dict(d) for d in doc["splits"][name]]
    if name in m8.FRESH_SEEDS or name.startswith("fresh"):
        path = HERE / "configs" / f"M9_paths_{name}.json"
        return [
            PathEp.from_dict(d) for d in json.loads(path.read_text())["splits"][name]
        ]
    return [
        PathEp.from_dict(d) for d in json.loads(MANIFEST9.read_text())["splits"][name]
    ]


# ---------------------------------------------------------------------------
# The vectorized path env
# ---------------------------------------------------------------------------


class PathReward(TransitionReward):
    """Φ = -(distance to the current sub-goal + path length after it) / 30."""

    def potential(self, rs):
        rs = np.asarray(rs, dtype=np.float64)
        d = np.hypot(rs[..., RS["x"]], rs[..., RS["y"]] - rs[..., COL_D])
        return -(d + rs[..., COL_REM]) / self.dist_scale


class PathVec(M8LegVec):
    """``rs`` is the policy's (noisy) view in the current sub-goal's leg frame;
    ``true`` is the same row from the true state, used for reward and endings."""

    def __init__(
        self, n, next_leg=None, legs=None, record=False, task_fn=None, with_route=False
    ):
        self.n, self.next_leg, self.legs = n, next_leg, legs
        self.with_route = with_route
        self.count, self.beta = 0, 0.0
        self.envs, self.leg = [None] * n, [None] * n
        self.rs, self.true = np.zeros((n, NA9)), np.zeros((n, NA9))
        self.world = np.zeros((n, NRS))
        self.orig = np.ones(n, bool)
        z = lambda dt=float: np.zeros(n, dt)  # noqa: E731
        self.maxy, self.ang, self.maxax, self.sumax = z(), z(), z(), z()
        self.tacks, self.gybes, self.xrev, self.k = z(int), z(int), z(int), z(int)
        self.xdir, self.xext, self.minclear = z(), z(), z()
        self.kgoal, self.ngoal = z(int), z(int)
        self.py_code, self.py_reason = z(int), [None] * n
        self.sub = [None] * n
        self.noise = np.zeros((n, 4))  # held: dx, dy, dpsi, dwind
        self.rngs = [None] * n
        self.reward = PathReward(U)
        self.a3 = np.array([0.0, 0.0, -1.0])
        self.o32 = self.f32 = None
        self.buf = np.zeros(NRS)
        self.record_on = record
        self.rec = [[] for _ in range(n)]
        self.sha = [None] * n
        S = 32
        n_ob = max([3] + [len(e.obstacles) for e in legs]) if legs else 3
        self.seg = np.zeros((n, S, 4))
        self.cum, self.slen = np.zeros((n, S)), np.ones((n, S))
        self.total, self.width = np.ones(n), np.full(n, np.inf)
        self.taper, self.offset = z(), z()
        self.obst = np.zeros((n, n_ob, 3))
        self.box = np.zeros((n, 4))
        self.nseg = np.ones(n, int)
        for i in range(n):
            self.reset(i)

    # -- geometry -----------------------------------------------------------

    def _set_geometry(self, i, ep):
        pts = ep.pts
        a, b = pts[:-1], pts[1:]
        ns, S = len(a), self.seg.shape[1]
        if ns > S:
            raise ValueError(f"{ep.id}: {ns} segments > {S}")
        seg = np.concatenate([a, b], 1)
        self.seg[i] = np.vstack([seg, np.repeat(seg[-1:], S - ns, 0)])
        lens = np.hypot(*(b - a).T)
        self.slen[i] = np.concatenate([lens, np.repeat(lens[-1:], S - ns)])
        cum = np.concatenate([[0.0], lens.cumsum()[:-1]])
        self.cum[i] = np.concatenate([cum, np.repeat(cum[-1:], S - ns)])
        self.total[i] = lens.sum()
        self.nseg[i] = ns
        self.width[i] = np.inf if ep.width is None else ep.width
        self.taper[i], self.offset[i] = ep.taper, ep.offset
        ob = np.zeros((self.obst.shape[1], 3))
        ob[:, :2] = 1e9
        for k, o in enumerate(ep.obstacles):
            ob[k] = o
        self.obst[i] = ob
        self.box[i] = self.envs[i].task.bounds

    def margin(self, idx, P):
        """Signed distance-like margin to non-navigable water at points
        P (len(idx), M, 2); > 0 inside the navigable water."""
        S = int(self.nseg[idx].max())  # padding repeats each env's last segment
        seg = self.seg[idx, :S]  # (B,S,4)
        A, d = seg[:, None, :, :2], (seg[..., 2:] - seg[..., :2])[:, None]
        L = self.slen[idx, :S][:, None]  # (B,1,S)
        Q = P[:, :, None, :] - A  # (B,M,S,2)
        t = np.clip((Q * d).sum(-1) / (L * L), 0.0, 1.0)
        dist2 = ((Q - t[..., None] * d) ** 2).sum(-1)
        j = dist2.argmin(-1)[..., None]  # (B,M,1)
        tj = np.take_along_axis(t, j, -1)[..., 0]
        dj = np.take_along_axis(np.broadcast_to(d, Q.shape), j[..., None], -2)[
            ..., 0, :
        ]
        Qj = np.take_along_axis(Q, j[..., None], -2)[..., 0, :]
        Lj = np.take_along_axis(np.broadcast_to(L, t.shape), j, -1)[..., 0]
        lat = (dj[..., 0] * Qj[..., 1] - dj[..., 1] * Qj[..., 0]) / Lj  # + = left
        s = np.take_along_axis(
            np.broadcast_to(self.cum[idx, :S][:, None], t.shape), j, -1
        )[..., 0]
        s = s + tj * Lj
        w = self.width[idx][:, None] * (
            1 + self.taper[idx][:, None] * (s / self.total[idx][:, None] - 0.5)
        )
        off = self.offset[idx][:, None]
        corr = np.minimum(w * (1 + off) - lat, w * (1 - off) + lat)
        corr = np.where(np.isfinite(w), corr, np.inf)
        ob = self.obst[idx][:, None]  # (B,1,O,3)
        obs = (
            np.hypot(P[..., None, 0] - ob[..., 0], P[..., None, 1] - ob[..., 1])
            - ob[..., 2]
        ).min(-1)
        bx = self.box[idx][:, None]
        box = np.minimum.reduce(
            [
                P[..., 0] - bx[..., 0],
                bx[..., 2] - P[..., 0],
                P[..., 1] - bx[..., 1],
                bx[..., 3] - P[..., 1],
            ]
        )
        return np.minimum(np.minimum(corr, obs), box)

    def rays(self, idx, origin, heading):
        """K ray lengths (len(idx), K) from ``origin`` at ``heading`` (math
        angle of the leg direction) + RAY_DEG, to non-navigable water."""
        ang = heading[:, None] + np.radians(RAY_DEG)[None]  # (B,K)
        dirs = np.stack([np.cos(ang), np.sin(ang)], -1)  # (B,K,2)
        r = np.arange(2.0, RAY_MAX + 1.0, 2.0)  # 25 samples, then bisection
        P = origin[:, None, None] + dirs[:, :, None] * r[None, None, :, None]
        inside = (
            self.margin(idx, P.reshape(len(idx), -1, 2)).reshape(len(idx), K, len(r))
            > 0
        )
        here = self.margin(idx, origin[:, None])[:, 0] > 0
        first_out = np.where(inside.all(-1), len(r), np.argmin(inside, -1))  # (B,K)
        lo = np.where(first_out == 0, 0.0, r[np.maximum(first_out - 1, 0)])
        hi = np.where(
            first_out >= len(r), RAY_MAX, r[np.minimum(first_out, len(r) - 1)]
        )
        for _ in range(7):  # bisect the crossing to ~1.6 cm
            mid = 0.5 * (lo + hi)
            ins = self.margin(idx, (origin[:, None] + dirs * mid[..., None])) > 0
            lo, hi = np.where(ins, mid, lo), np.where(ins, hi, mid)
        out = np.where(first_out >= len(r), RAY_MAX, lo)
        return np.where(here[:, None], out, 0.0)

    def refresh(self, idx=None):
        """New held sensor noise and rays for the policy's view."""
        idx = np.arange(self.n) if idx is None else np.asarray(idx)
        if len(idx) == 0:
            return
        for i in idx:
            sp, sh, sw = self.leg[i].noise
            g = self.rngs[i]
            self.noise[i] = (
                g.normal(0, sp),
                g.normal(0, sp),
                math.radians(g.normal(0, sh)),
                math.radians(g.normal(0, sw)),
            )
            self._view(i)
        pos = self.world[idx][:, [RS["x"], RS["y"]]] + self.noise[idx, :2]
        A, B = self._leg_ends(idx)
        th = np.arctan2(B[:, 1] - A[:, 1], B[:, 0] - A[:, 0])
        self.rs[idx, COL_RAY:] = self.rays(idx, pos, th)

    def _leg_ends(self, idx):
        A = np.array(
            [
                self.sub[i][0][self.kgoal[i] - 1] if self.kgoal[i] else (0.0, 0.0)
                for i in idx
            ]
        )
        B = np.array([self.sub[i][0][self.kgoal[i]] for i in idx])
        return A, B

    def _row(self, i, buf):
        k = self.kgoal[i]
        pts, rem = self.sub[i]
        a = pts[k - 1] if k else np.zeros(2)
        b = pts[k]
        row = np.empty(NA9)
        row[:NRS] = m8.to_leg_frame(buf, a, b)
        row[COL_D] = math.hypot(*(b - a))
        row[COL_W] = np.inf
        row[COL_REM] = rem[k]
        return row

    def _view(self, i):
        """The policy's row: true world state plus held noise, in the leg frame."""
        b = self.world[i].copy()
        b[RS["x"]] += self.noise[i, 0]
        b[RS["y"]] += self.noise[i, 1]
        b[RS["psi"]] += self.noise[i, 2]
        c, s = math.cos(self.noise[i, 3]), math.sin(self.noise[i, 3])
        wx, wy = b[RS["wind_x"]], b[RS["wind_y"]]
        b[RS["wind_x"]], b[RS["wind_y"]] = c * wx - s * wy, s * wx + c * wy
        rays = self.rs[i, COL_RAY:].copy()
        self.rs[i] = self._row(i, b)
        self.rs[i, COL_RAY:] = rays

    # -- episode ------------------------------------------------------------

    def reset(self, i):
        ep = self.legs[i] if self.legs is not None else self.next_leg()
        self.leg[i] = ep
        seed = ep.wind_seed if self.legs is not None else self.count
        self.envs[i] = TaskEnv(path_task(ep, self.with_route), None, seed)
        self.count += 1
        self.world[i] = self.envs[i].reset()
        self.sub[i] = ep.subgoals()
        self.kgoal[i], self.ngoal[i] = 0, len(self.sub[i][0])
        self.py_code[i], self.py_reason[i] = 0, None
        self.rngs[i] = np.random.default_rng([ep.wind_seed, 7])
        self._set_geometry(i, ep)
        if self.o32 is None:
            self.o32 = np.empty(self.envs[i].spec.obs_len, np.float32)
            self.f32 = np.empty_like(self.o32)
        self.true[i] = self._row(i, self.world[i])
        self.refresh([i])
        self.maxy[i], self.tacks[i], self.gybes[i], self.xrev[i] = 0.0, 0, 0, 0
        self.maxax[i], self.sumax[i], self.k[i] = 0.0, 0.0, 0
        self.xdir[i], self.xext[i] = 0.0, self.true[i, RS["x"]]
        self.ang[i] = upwind_angle(self.true[i])
        self.minclear[i] = np.inf
        if self.record_on:
            self.rec[i] = []
            self.sha[i] = hashlib.sha256(self.world[i].tobytes())

    def _advance(self, i):
        """Sub-goal passage, finish and mark-missed, from the true state."""
        row = self._row(i, self.world[i])
        while row[RS["y"]] >= row[COL_D]:
            if self.kgoal[i] == self.ngoal[i] - 1:
                if abs(row[RS["x"]]) <= GATE:
                    return row, CODE["finished"], None
                return row, CODE["terminated"], "mark_missed"
            self.kgoal[i] += 1
            row = self._row(i, self.world[i])
        return row, 0, None

    def step(self, rates, alive):
        idx = np.flatnonzero(alive)
        prev = self.true[idx].copy()
        steps = np.zeros(len(idx))
        code = np.zeros(len(idx), int)
        a3 = self.a3
        for j, i in enumerate(idx):
            env = self.envs[i]
            a3[0] = min(max(rates[i, 0], -1.0), 1.0)
            a3[1] = min(max(rates[i, 1], -1.0), 1.0)
            _, term, trunc, _, st, _ = env.raw.step(a3, self.o32, self.f32)
            env.raw.research_state(self.buf)
            self.world[i] = self.buf
            if self.record_on:
                self.rec[i].append(a3[:2].copy())
                self.sha[i].update(self.buf.tobytes())
            steps[j] = st
            if term or trunc:
                code[j] = CODE[env.outcome]
                self.true[i] = self._row(i, self.buf)
            else:
                self.true[i], c, why = self._advance(i)
                if c:
                    code[j], self.py_code[i], self.py_reason[i] = c, c, why
            self._view(i)
        pos = self.world[idx][:, [RS["x"], RS["y"]]]
        mg = self.margin(idx, pos[:, None])[:, 0]
        self.minclear[idx] = np.minimum(self.minclear[idx], mg)
        out = (code == 0) & (mg <= 0)
        for j in np.flatnonzero(out):
            i = idx[j]
            code[j], self.py_code[i], self.py_reason[i] = (
                CODE["terminated"],
                CODE["terminated"],
                "out_of_bounds",
            )
        nxt = self.true[idx]
        rew = self.reward.batch(prev, nxt, code, steps)
        x = nxt[:, RS["x"]]
        self.maxy[idx] = np.maximum(self.maxy[idx], nxt[:, RS["y"]])
        self.maxax[idx] = np.maximum(self.maxax[idx], np.abs(x))
        self.sumax[idx] += np.abs(x)
        self.k[idx] += 1
        ang, old = upwind_angle(nxt), self.ang[idx]
        flip = ang * old < 0
        self.tacks[idx] += (np.abs(ang) < 1.4) & (np.abs(old) < 1.4) & flip
        lee = np.pi - 1.4
        self.gybes[idx] += (np.abs(ang) > lee) & (np.abs(old) > lee) & flip
        self.ang[idx] = ang
        return idx, rew, code

    def block(self, a, k, head, gamma, dec_dt):
        out = super().block(a, k, head, gamma, dec_dt)
        self.refresh()
        nrs = out[4]
        live = np.flatnonzero(out[3] > 0)  # continuing envs see the refreshed view
        nrs[live] = self.rs[live]
        return out

    def outcome(self, i):
        c = self.py_code[i]
        if c == CODE["finished"]:
            return "finished", None
        if c == CODE["terminated"]:
            return "terminated", self.py_reason[i]
        env = self.envs[i]
        return env.outcome, env.raw.termination_reason

    def record(self, i, code):
        ep, w = self.leg[i], self.world[i]
        oc, why = self.outcome(i)
        r = dict(
            orig=True,
            id=ep.id,
            kind=ep.kind,
            cell=ep.cell,
            bin=ep.bin,
            W=ep.width,
            D=ep.length,
            at_rest=ep.speed == 0.0,
            obstacles=len(ep.obstacles),
            outcome=oc,
            reason=why,
            subgoals_passed=int(self.kgoal[i]) + (oc == "finished"),
            subgoals=int(self.ngoal[i]),
            tacks=int(self.tacks[i]),
            gybes=int(self.gybes[i]),
            mean_abs_x=float(self.sumax[i] / max(self.k[i], 1)),
            min_clearance=float(self.minclear[i]),
            t=float(w[RS["t"]]),
            dist=float(-PathReward(U).potential(self.true[i]) * 30.0),
            maxy=float(self.maxy[i]),
        )
        if self.record_on:
            r["env_seed"] = self.envs[i]._seed
            r["state_sha256"] = self.sha[i].hexdigest()
        return r


def path_obs(rsa, twa=False, geo=False, dy_clip=None):
    """M8's observation with the two edge features replaced by K rays."""
    rsa = np.asarray(rsa, dtype=np.float64)
    base = rsa[..., : NRS + 2]
    z = m8.leg_obs_base(base, twa, geo, dy_clip)
    rays = np.clip(
        (np.minimum(rsa[..., COL_RAY:], RAY_MAX) - 25.0) / 25.0, -m8.CLIP, m8.CLIP
    )
    return np.concatenate([z[..., :2], rays.astype(np.float32), z[..., 4:]], -1).astype(
        np.float32
    )


def run_paths(
    eps, act, repeat=10, head="target", record=False, task_fn=None, with_route=False
):
    vec = PathVec(len(eps), legs=eps, record=record, with_route=with_route)
    alive = np.ones(len(eps), bool)
    out = [None] * len(eps)
    a = np.zeros((len(eps), 2))
    step = 0
    while alive.any():
        if step % repeat == 0:
            vec.refresh(np.flatnonzero(alive))
            a = np.asarray(act(vec.rs))
        rates = m8.to_rates(a, vec.rs, U.decision_dt) if head == "target" else a
        idx, _, code = vec.step(rates, alive)
        for j in np.flatnonzero(code):
            alive[idx[j]] = False
            out[idx[j]] = vec.record(idx[j], code[j])
        step += 1
    return out, vec


def replay_path(ep, actions, env_seed, task_fn=None):
    """Re-step recorded actions through a fresh PathVec; (sha, outcome, t)."""
    vec = PathVec(1, legs=[replace(ep, wind_seed=env_seed)], record=True)
    alive, rates = np.ones(1, bool), np.zeros((1, 2))
    oc = "running"
    for a in actions:
        rates[0] = a
        _, _, code = vec.step(rates, alive)
        if code[0]:
            oc = vec.outcome(0)[0]
            break
    return vec.sha[0].hexdigest(), oc, float(vec.world[0][RS["t"]])


_leg_summary = m8.leg_summary


def path_summary(recs, eval_widths=None):
    """M8's summary over every item, with ``general`` re-scoped to the single
    legs (>= 90% of legs and >= 70% in every bearing x width cell); paths and
    routes are counted separately."""
    s = _leg_summary(recs)
    legs = [r for r in recs if r.get("kind", "leg") == "leg"]
    ls = _leg_summary(legs) if legs else {"general": False, "finished": 0, "n": 0}
    s["general"] = ls["general"]
    s["legs"] = [ls["finished"], ls["n"]]
    for kind in ("path", "route"):
        rr = [r for r in recs if r.get("kind") == kind]
        s[f"{kind}s"] = [sum(r["outcome"] == "finished" for r in rr), len(rr)]
    return s


def install():
    """Run M8's trainer/evaluator on M9 paths."""
    m8.LegVec, m8.run_legs, m8.replay_leg = PathVec, run_paths, replay_path
    m8.LegGen, m8.load_split = PathGen, load_split
    m8.OBS, m8.OUT = OBS9, OUT
    m8.leg_summary = path_summary
    if not hasattr(m8, "leg_obs_base"):
        m8.leg_obs_base = m8.leg_obs
    m8.leg_obs = path_obs


def rule_reference(out_path, splits=("validation", "test", "shift", "panel")):
    res = {}
    for s in splits:
        eps = load_split(s)
        recs = m8.rule_run(PathVec(len(eps), legs=eps, with_route=True))
        res[s] = dict(summary=m8.leg_summary(recs), episodes=recs)
        print("rule", s, res[s]["summary"]["finished"], "/", len(eps), flush=True)
    with open(out_path, "w") as f:
        json.dump(res, f, indent=1)


def warm_start(m8_run, out, log_std=None):
    """M9 weights equal to an M8 run's selected checkpoint on a straight centred
    corridor: M8's left/right edge inputs become the +90/-90 degree rays (same
    scaling, (min(d, 50) - 25) / 25), other rays start at zero weight."""
    from pathlib import Path

    run = Path(m8_run)
    a = json.loads((run / "args.json").read_text())
    n8 = 19 + 2 * (a.get("twa", False) or a.get("geo", False)) + 2 * a.get("geo", False)
    rows = [0, 1, *([None] * K), *range(4, n8)]  # M9 input row -> M8 input row
    rows[2 + RAY_DEG.index(90.0)], rows[2 + RAY_DEG.index(-90.0)] = 2, 3
    ck, _, _ = m8.select(run)
    z = np.load(run / f"ckpt_{ck:09d}.npz")
    leaves = []
    for k in range(len(z.files)):
        w = z[f"arr_{k}"]
        if w.ndim == 2 and w.shape[0] in (
            n8,
            n8 + 2,
        ):  # first layer (SAC critics: obs + action)
            new = np.zeros((len(rows) + w.shape[0] - n8, w.shape[1]), w.dtype)
            for i, r in enumerate(rows):
                if r is not None:
                    new[i] = w[r]
            new[len(rows) :] = w[n8:]
            w = new
        leaves.append(w)
    if (
        log_std is not None
    ):  # PPO: the last leaf is log_std (keys sort actor, critic, log_std)
        assert a["learner"] == "ppo" and leaves[-1].shape == (2,)
        leaves[-1] = np.full(2, log_std, leaves[-1].dtype)
    np.savez(out, *leaves)
    print(
        out,
        "from",
        run.name,
        "ckpt",
        ck,
        "log_std",
        leaves[-1] if log_std is not None else "kept",
    )


def noise_sweep(out, runs, scales=(0.0, 1.0, 2.0, 3.0), split="panel"):
    """P3: finishes of fixed policies with each item's sensor noise scaled."""
    from pathlib import Path

    eps, res = load_split(split), {}
    for run in runs:
        run = Path(run)
        ck = m8.select(run)[0]
        act, a = m8.load_policy(run, ck)
        for sc in scales:
            e2 = [replace(e, noise=tuple(sc * x for x in e.noise)) for e in eps]
            recs, _ = run_paths(e2, act, a.get("repeat", 10), a.get("head", "target"))
            fin = sum(r["outcome"] == "finished" for r in recs)
            res.setdefault(run.name, {"ckpt": ck})[str(sc)] = fin
            print(run.name, ck, sc, fin, "/", len(eps), flush=True)
    Path(out).write_text(json.dumps(res, indent=1))


def results9(out, files):
    """Per run and per arm (the name before _s): finishes, legs, paths, routes,
    the M9 general rule, exact replays, and the reference routes by name."""
    from pathlib import Path

    runs, arms = {}, collections.defaultdict(list)
    for f in map(Path, files):
        d = json.loads(f.read_text())
        row = {k: d.get(k) for k in ("ckpt", "selected", "panel", "final")}
        for sp, v in d["splits"].items():
            sm, eps = v["summary"], v["episodes"]
            byname = collections.defaultdict(lambda: [0, 0])
            for r in eps:
                if sp.startswith("ref"):
                    k = r["id"].split("@")[0]
                    byname[k][0] += r["outcome"] == "finished"
                    byname[k][1] += 1
            row[sp] = dict(
                finished=sm["finished"],
                n=sm["n"],
                legs=sm["legs"],
                paths=sm["paths"],
                routes=sm["routes"],
                general=sm["general"],
                replay_exact=v.get("replay_exact"),
                cells=sm["cells"],
                reasons=dict(
                    collections.Counter(r["reason"] or r["outcome"] for r in eps)
                ),
                **({"by_route": dict(byname)} if byname else {}),
            )
        name = d.get("run", f.stem)
        runs[name] = row
        arms[name.rsplit("_s", 1)[0]].append(name)
    summ = {}
    for arm, names in arms.items():
        rows = [runs[n] for n in names]
        a = {"seeds": len(rows)}
        for sp in dict.fromkeys(k for r in rows for k in r if isinstance(r[k], dict)):
            rr = [r[sp] for r in rows if sp in r]
            if len(rr) < len(rows):
                continue

            def add(k, rr=rr):
                return [sum(x[k][0] for x in rr), sum(x[k][1] for x in rr)]

            a[sp] = dict(
                items=[sum(x["finished"] for x in rr), sum(x["n"] for x in rr)],
                legs=add("legs"),
                paths=add("paths"),
                routes=add("routes"),
                general=sum(x["general"] for x in rr),
                exact=sum(x["replay_exact"] or 0 for x in rr),
            )
            if "by_route" in rr[0]:
                a[sp]["by_route"] = {
                    k: [
                        sum(x["by_route"][k][0] for x in rr),
                        sum(x["by_route"][k][1] for x in rr),
                    ]
                    for k in rr[0]["by_route"]
                }
        summ[arm] = a
        print(
            arm,
            json.dumps(
                {
                    k: (
                        v
                        if not isinstance(v, dict)
                        else {kk: vv for kk, vv in v.items() if kk != "by_route"}
                    )
                    for k, v in a.items()
                }
            ),
        )
    label = (
        "M9 Nav-ready path follower (post-hoc, exploratory); general = >= 90% of a"
        " split's"
        " single legs and >= 70% in every bearing x width cell of single legs"
    )
    Path(out).write_text(json.dumps(dict(label=label, arms=summ, runs=runs), indent=1))


def feasible_general(recs):
    """The pre-registered secondary rule: M9's general rule on single legs in
    the open, 20-40 and 10-20 m classes only."""
    legs = [
        r
        for r in recs
        if r.get("kind", "leg") == "leg" and not r["cell"].endswith("5-10")
    ]
    if not legs:
        return False
    s = _leg_summary(legs)
    return bool(s["general"])


def diagnostics(recs, eps):
    """Finishes by wind band and width class, and failures within 15 s."""
    e = {x.id: x for x in eps}
    out = {"wind": {}, "width": {}, "early_fail_15s": 0, "capsized_wind_min": None}
    for lo, hi in ((0, 5), (5, 7), (7, 99)):
        rr = [r for r in recs if lo <= e[r["id"]].wind_speed < hi]
        out["wind"][f"{lo}-{hi if hi < 99 else ''}"] = [
            sum(r["outcome"] == "finished" for r in rr),
            len(rr),
        ]
    for wc in ("open", "20-40", "10-20", "5-10"):
        rr = [r for r in recs if e[r["id"]].wclass == wc]
        out["width"][wc] = [sum(r["outcome"] == "finished" for r in rr), len(rr)]
    out["early_fail_15s"] = sum(
        r["outcome"] != "finished" and r["t"] < 15 for r in recs
    )
    cap = [e[r["id"]].wind_speed for r in recs if r["reason"] == "capsized"]
    out["capsized"] = len(cap)
    out["capsized_wind_min"] = min(cap) if cap else None
    return out


def final9(out):
    """docs/ese3990/M9_results.json from the saved files under runs/ese3990/M9."""
    from pathlib import Path

    M, docs = OUT, {}
    for f in [
        *sorted((M / "heldout").glob("results_*.json")),
        *sorted((M / "heldout/fresh").glob("results_*.json")),
    ]:
        d = json.loads(f.read_text())
        for arm, v in d["arms"].items():
            docs.setdefault(arm, {"files": []}).update(v)
            docs[arm]["files"].append(str(f.relative_to(REPO)))
    # per-run secondary rule and diagnostics from the held-out episode files
    split_eps_cache = {}
    per_run = collections.defaultdict(dict)
    for f in [
        *sorted((M / "heldout").glob("*_s[0-9].json")),
        *sorted((M / "heldout/fresh").glob("*_s[0-9].json")),
    ]:
        d = json.loads(f.read_text())
        for sp, v in d["splits"].items():
            if sp not in split_eps_cache:
                split_eps_cache[sp] = load_split(sp)
            per_run[d["run"]][sp] = dict(
                general=v["summary"]["general"],
                feasible_general=feasible_general(v["episodes"]),
                **diagnostics(v["episodes"], split_eps_cache[sp]),
            )
    for arm, v in docs.items():
        runs = [r for r in per_run if r.rsplit("_s", 1)[0] == arm]
        for sp in list(v):
            if isinstance(v[sp], dict) and all(sp in per_run[r] for r in runs) and runs:
                v[sp]["feasible_general"] = sum(
                    per_run[r][sp]["feasible_general"] for r in runs
                )
    rule = {}
    for f in ("rule_sailor.json", "rule_sailor_ref.json", "rule_sailor_fresh.json"):
        if (M / f).exists():
            for sp, v in json.loads((M / f).read_text()).items():
                if sp not in split_eps_cache:
                    split_eps_cache[sp] = load_split(sp)
                sm = path_summary(v["episodes"])
                rule[sp] = dict(
                    items=[sm["finished"], sm["n"]],
                    legs=sm["legs"],
                    paths=sm["paths"],
                    routes=sm["routes"],
                    general=sm["general"],
                    feasible_general=feasible_general(v["episodes"]),
                    **diagnostics(v["episodes"], split_eps_cache[sp]),
                )
    nav2 = {}
    for f in sorted((M / "nav2").rglob("final_m9_ppo_s[0-9].json")):
        d = json.loads(f.read_text())
        nav2[str(f.relative_to(M / "nav2"))] = dict(
            reached=d["reached"], n=d["n"], policy=d.get("policy")
        )
    doc = dict(
        label=(
            "M9 Nav-ready path follower (post-hoc, exploratory). Held-out rows use"
            " panel-selected checkpoints; general = >= 90% of a split's single legs"
            " and >= 70% in every bearing x width cell; feasible_general = the same"
            " on the open, 20-40 and 10-20 m classes (pre-registered secondary)."
            " Python-side endings (declared stopgap)."
        ),
        freeze="experiments/ese3990/configs/M9_freeze.json",
        heldout=docs,
        per_run=per_run,
        rule_sailor=rule,
        planner_feasibility=json.loads((M / "feasibility_planner.json").read_text())[
            "summary"
        ],
        noise_sweep=json.loads((M / "p3_noise_sweep.json").read_text()),
        nav2=nav2,
    )
    Path(out).write_text(json.dumps(doc, indent=1))
    print(out)


def main():
    cmd, rest = sys.argv[1], sys.argv[2:]
    install()
    if cmd == "manifests":
        write_manifests()
    elif cmd == "ref":
        write_ref()
    elif cmd == "fresh":
        write_fresh(rest[0] if rest else "fresh")
    elif cmd == "train":
        import argparse

        p = argparse.ArgumentParser(add_help=False)
        p.add_argument("--sub-max", type=float, nargs="+", default=[100.0])
        p.add_argument("--noise-scale", type=float, default=1.0)
        p.add_argument("--gen-mode", choices=["full", "straight"], default="full")
        p.add_argument("--p-obst", type=float, default=1 / 3)
        p.add_argument(
            "--wshares",
            type=float,
            nargs=4,
            default=[0.25, 0.25, 0.25, 0.25],
            help="training shares of open, 5-10, 10-20, 20-40 m half-widths",
        )
        a, other = p.parse_known_args(rest)
        Gen = PathGen

        class TunedGen(Gen):
            def __init__(self, *args, **kw):
                super().__init__(*args, **kw)
                self.noise_scale, self.mode = a.noise_scale, a.gen_mode
                self.p_obst = a.p_obst
                self.wcum = tuple(np.cumsum(a.wshares)[:3] / sum(a.wshares))
                self.sub_max = a.sub_max[0] if len(a.sub_max) == 1 else tuple(a.sub_max)

        m8.LegGen = TunedGen
        m8.train(other)
        name = other[0]
        seed = other[other.index("--seed") + 1] if "--seed" in other else "0"
        (OUT / "train" / f"{name}_s{seed}" / "m9.json").write_text(json.dumps(vars(a)))
    elif cmd == "warm":  # warm M8_RUN OUT.npz
        warm_start(rest[0], rest[1], float(rest[2]) if len(rest) > 2 else None)
    elif cmd == "noise":  # noise OUT.json RUN...
        noise_sweep(rest[0], rest[1:])
    elif cmd == "heldout":
        m8.heldout(rest)
    elif cmd == "rule":
        rule_reference(rest[0])
    elif cmd == "results":
        results9(rest[0], rest[1:])
    elif cmd == "report":
        m8.report(rest)
    elif cmd == "final":
        final9(rest[0])
    else:
        raise SystemExit(__doc__)


if __name__ == "__main__":
    main()
