"""M10 race-course follower (post-hoc, exploratory; plan §6 M10).

A course is a Rust route: marks rounded to a required side (``port`` or
``starboard``) and a gate finish. Every episode ends in Rust: finish (the
route passed in order), capsize, ``mark_missed`` (a mark's plane crossed on
the wrong side, F15.3), the outer box, or the time limit.

The policy uses M9's interface. Each sub-goal leg runs to the next mark's
**rounding point**, the mark offset by its radius + ``CLEAR`` to the
required side. Long legs are split at ``SUB_MAX``. Intermediate sub-goals
advance when their line is crossed (observation only). A rounding sub-goal
advances only when Rust's passage advances; Rust's current leg is decoded
exactly from the privileged ``guidance.leg_bearing_vs_wind`` column plus the
true wind, so Python never decides a passage. Marks are discs for M9's rays.
Three extra inputs follow M9's: the current mark's side and cos/sin of the
turn to the following leg. Mark contact (within radius + ``FOUL``) is a
recorded foul, not an ending.

Wind: the gust field per episode (reset seed); ``shifty`` items use larger
gust-field scenario inputs (measured: direction sigma ~8 deg, half-correlation
~55 s). The trainer, evaluator and replay are M8's, as in M9.

  m10_race.py calibrate OUT.json          RuleSailor (Either), calibration split
  m10_race.py budget CAL.json             write configs/M10_budget.json (frozen)
  m10_race.py manifests                   write configs/M10_courses.json (frozen)
  m10_race.py train NAME --seed S [m8 train args; --noise-scale --no-race-inputs
                                          --shift-p]
  m10_race.py warm M9_RUN OUT.npz
  m10_race.py heldout OUT.json RUN [--splits ...]
  m10_race.py rule OUT.json [SPLITS ...]  RuleSailor (Either), same reset seeds
  m10_race.py results OUT.json FILES...   per run and arm, with paired races
  m10_race.py report [PREFIX ...]
"""

from __future__ import annotations

import collections
import hashlib
import json
import math
import sys
from dataclasses import asdict, dataclass, fields, replace
from pathlib import Path

import m8_leg as m8
import m9_path as m9
import numpy as np
from m6_tune import CODE, upwind_angle
from sailing import HERE, REPO, RS, Condition, Task, TaskEnv, scenario_json

import sailgym_core

U, NRS, COL_D, COL_W = m9.U, m9.NRS, m9.COL_D, m9.COL_W
COL_REM, COL_RAY, K = m9.COL_REM, m9.COL_RAY, m9.K
COL_SIDE = m9.NA9
COL_TC, COL_TS = COL_SIDE + 1, COL_SIDE + 2
NA10 = m9.NA9 + 3
OBS10 = m9.OBS9 + 3
CLEAR = 8.0  # carrots: this far beyond the mark radius, on the required side
TASK_CLEAR = 5.0  # the frozen task geometry (box, course length, budgets) uses this
FOUL = 1.0  # hull contact: within the mark radius + this
GATE_HALF = 10.0  # finish gate half-width
SUB_MAX = 100.0
BOX_PAD = 150.0
BANDS = (("3-5", 3.0, 5.0), ("5-7", 5.0, 7.0), ("7-10", 7.0, 10.0))
SHIFT = {
    "gust": {},
    "shifty": {"variation": 0.3, "length_scale": 1500.0, "time_scale": 600.0},
}
KINDS = ("wl", "triangle", "trapezoid", "random")
STAGES = ((4.5, 5.5), (4.0, 6.5), (3.5, 8.0), (3.0, 10.0))  # wind curriculum
SEEDS10 = {
    "calibration": 10050,
    "validation": 10101,
    "test": 10102,
    "shift": 10103,
    "panel": 10190,
}
PER_CELL10 = {"calibration": 4, "validation": 3, "test": 6, "panel": 2, "shift": 2}
FRESH10 = {"fresh": 10109}
TRAIN_SEED10 = 10104
MANIFEST10 = HERE / "configs" / "M10_courses.json"
BUDGET10 = HERE / "configs" / "M10_budget.json"
OUT = REPO / "runs/ese3990/M10"
LEG_TOL = 0.02  # rad; decoded Rust leg direction vs a known leg
RACE_INPUTS = True  # False zeroes the three race inputs (pilot P3)
REANCHOR = 50.0  # m: re-anchor the sub-goal leg at the boat when |leg x| exceeds it


def compass_dir(b):
    return m9.compass_dir(b)


def left(d):
    return np.array([-d[1], d[0]])


# ---------------------------------------------------------------------------
# Courses
# ---------------------------------------------------------------------------


@dataclass(frozen=True)
class RaceEp:
    id: str
    kind: str  # wl | triangle | trapezoid | random | rounding | short
    marks: tuple  # ((x, y, side, radius), ...); side -1 port, +1 starboard
    finish: tuple  # (x, y): gate centre, posts across the last leg, +-GATE_HALF
    wind_speed: float
    wind_from_deg: float
    shift: str  # gust | shifty
    heading_deg: float
    speed: float
    noise: tuple
    wind_seed: int
    budget_s: float = 0.0
    sub_max: float = SUB_MAX

    # -- geometry (world frame, start at the origin) -------------------------

    @property
    def mark_xy(self):
        return np.array([m[:2] for m in self.marks], float).reshape(-1, 2)

    @property
    def nodes(self):
        """Start, marks, finish: the Rust legs run between consecutive nodes."""
        return np.vstack([[0.0, 0.0], self.mark_xy, [self.finish]])

    @property
    def leg_dirs(self):
        d = np.diff(self.nodes, axis=0)
        return d / np.linalg.norm(d, axis=1, keepdims=True)

    @property
    def leg_angles(self):
        d = self.leg_dirs
        return np.arctan2(d[:, 1], d[:, 0])

    @property
    def entry_pts(self):
        """Start, each mark's entry rounding point, finish: the course length
        that budgets are computed on (as calibrated)."""
        out = [np.zeros(2)]
        for k, (x, y, side, r) in enumerate(self.marks):
            out.append(
                np.array([x, y]) + side * (r + TASK_CLEAR) * left(self.leg_dirs[k])
            )
        out.append(np.array(self.finish, float))
        return np.array(out)

    def carrots(self):
        """(point, Rust leg, Rust-driven) in order: each mark's entry point
        (offset from the incoming leg; advances on Rust's passage), its exit
        point (offset from the outgoing leg, so the boat goes round the mark;
        advances on its own line), then the finish."""
        out = []
        for k, (x, y, side, r) in enumerate(self.marks):
            m = np.array([x, y])
            out.append((m + side * (r + CLEAR) * left(self.leg_dirs[k]), k, True))
            out.append(
                (m + side * (r + CLEAR) * left(self.leg_dirs[k + 1]), k + 1, False)
            )
        out.append((np.array(self.finish, float), len(self.marks), True))
        return out

    @property
    def pts(self):
        """The carrot polyline from the start (M9 geometry compatibility)."""
        return np.vstack([[0.0, 0.0], [c[0] for c in self.carrots()]])

    @property
    def length(self):
        return float(np.hypot(*np.diff(self.entry_pts, axis=0).T).sum())

    @property
    def band(self):
        return next(n for n, lo, hi in BANDS if self.wind_speed < hi or n == "7-10")

    @property
    def cell(self):
        return f"{self.kind}|{self.band}"

    # M9 PathVec compatibility (open water; marks are the obstacles)
    width, taper, offset, gust = None, 0.0, 0.0, True

    @property
    def obstacles(self):
        seen, out = set(), []
        for x, y, _, r in self.marks:
            if (x, y) not in seen:
                seen.add((x, y))
                out.append((x, y, r))
        return tuple(out)

    def subgoals(self):
        """Sub-goal points, remaining length after each, the Rust leg each
        belongs to, and whether Rust's passage advances it."""
        out, leg, rnd, a = [], [], [], np.zeros(2)
        for b, k, rust in self.carrots():
            n = max(1, math.ceil(np.hypot(*(b - a)) / self.sub_max - 1e-9))
            for j in range(1, n + 1):
                out.append(a + (b - a) * (j / n))
                leg.append(k)
                rnd.append(rust and j == n)
            a = b
        out = np.array(out)
        seg = np.hypot(*np.diff(np.vstack([[0.0, 0.0], out]), axis=0).T)
        rem = seg[::-1].cumsum()[::-1] - seg
        return out, rem, np.array(leg), np.array(rnd)

    def route_json(self, either=False):
        marks = []
        for x, y, side, r in self.marks:
            rnd = "either" if either else ("port" if side < 0 else "starboard")
            marks.append({"position": {"x": x, "y": y}, "radius": r, "rounding": rnd})
        f, n = np.array(self.finish, float), left(self.leg_dirs[-1])
        a, b = f + GATE_HALF * n, f - GATE_HALF * n
        marks.append(
            {
                "position": {"x": f[0], "y": f[1]},
                "radius": GATE_HALF,
                "rounding": {"gate": [{"x": a[0], "y": a[1]}, {"x": b[0], "y": b[1]}]},
            }
        )
        return json.dumps({"marks": marks, "laps": 1, "start": {"x": 0.0, "y": 0.0}})

    def to_dict(self):
        return asdict(self)

    @staticmethod
    def from_dict(d):
        d = dict(d)
        d["marks"] = tuple(map(tuple, d["marks"]))
        d["finish"] = tuple(d["finish"])
        d["noise"] = tuple(d["noise"])
        return RaceEp(**d)


def _r2(p):
    return (round(float(p[0]), 2), round(float(p[1]), 2))


def course_marks(rng, kind, L, axis, frag=(60.0, 250.0)):
    """(marks, finish) for a course kind; ``axis`` = compass bearing from the
    start to the windward mark; port roundings turn left."""
    S, D = np.zeros(2), compass_dir
    P, ST = -1, 1
    r = lambda: round(float(rng.uniform(2.0, 3.0)), 2)  # noqa: E731
    if kind == "wl":
        W = S + L * D(axis)
        Lw = S + 0.1 * L * D(axis) + 15.0 * D(axis - 90)
        rw, rl = r(), r()
        return ((*_r2(W), P, rw), (*_r2(Lw), P, rl), (*_r2(W), P, rw)), _r2(S)
    if kind == "triangle":
        W, Wing = S + L * D(axis), S + L * D(axis - 60)
        return ((*_r2(W), P, r()), (*_r2(Wing), P, r())), _r2(S)
    if kind == "trapezoid":
        M1 = S + L * D(axis)
        M2 = M1 + 0.5 * L * D(axis - 120)
        M3 = M2 + 0.9 * L * D(axis + 180)
        F = M3 + 0.4 * L * D(axis + 60)
        return ((*_r2(M1), P, r()), (*_r2(M2), P, r()), (*_r2(M3), P, r())), _r2(F)
    # random: 3-5 marks (rounding: 1, short: 2); turns 60-150 deg, side = turn side
    n = {"random": int(rng.integers(3, 6)), "rounding": 1, "short": 2}[kind]
    b, p, marks = axis, S, []
    lo, hi = (0.4 * L, L) if kind == "random" else frag
    for _ in range(n):
        p = p + rng.uniform(lo, hi) * D(b)
        turn = rng.uniform(60.0, 150.0) * rng.choice([-1, 1])
        marks.append((*_r2(p), P if turn < 0 else ST, r()))
        b += turn
    F = p + rng.uniform(lo, hi) * D(b)
    return tuple(marks), _r2(F)


def budget_k():
    """Seconds per metre of RuleSailor (Either), per kind and band (frozen)."""
    if not BUDGET10.exists():
        return None
    return json.loads(BUDGET10.read_text())["k"]


def budget_s(kind, band, length, k=None):
    if k is None:
        return round(60.0 + 3.0 * length, 1)  # M8's 3 s/m, before calibration
    kk = k.get(f"{kind}|{band}") or k[f"random|{band}"]
    return round(60.0 + 2.0 * kk * length, 1)


def make_course(
    rng,
    i,
    *,
    kind,
    wind=None,
    band=None,
    shift="gust",
    L=None,
    noise=(2.0, 5.0, 10.0),
    k=None,
    noise_mult=1.0,
    frag=(60.0, 250.0),
):
    if wind is None:
        lo, hi = next((lo, hi) for n, lo, hi in BANDS if n == band)
        wind = rng.uniform(lo, hi)
    wind_from = rng.uniform(0.0, 360.0)
    axis = wind_from + rng.uniform(-20.0, 20.0)
    L = rng.uniform(150.0, 400.0) if L is None else L
    marks, finish = course_marks(rng, kind, L, axis, frag)
    hd_rel, sp = m8._start(rng)
    first = np.array(marks[0][:2]) if marks else np.array(finish)
    first_b = math.degrees(math.atan2(first[0], first[1]))
    sig = tuple(round(float(rng.uniform(0, s)) * noise_mult, 3) for s in noise)
    ep = RaceEp(
        id=i,
        kind=kind,
        marks=marks,
        finish=finish,
        wind_speed=round(float(wind), 2),
        wind_from_deg=round(wind_from % 360, 1),
        shift=shift,
        heading_deg=round((first_b + hd_rel) % 360, 1),
        speed=round(sp, 2),
        noise=sig,
        wind_seed=int(rng.integers(0, 2**31 - 1)),
    )
    return replace(ep, budget_s=budget_s(ep.kind, ep.band, ep.length, k))


class RaceGen:
    """Training items: 40% single roundings, 30% two-mark courses, 30% full
    courses. ``d_max`` (M8's d-curriculum counter) is the wind stage."""

    def __init__(self, seed, widths=None, beta=None, p_up=0.0):
        self.rng = np.random.default_rng([TRAIN_SEED10, seed])
        self.seed, self.p_up, self.k = seed, p_up, 0
        self.noise_scale, self.p_shifty = 1.0, 0.5
        self.budget = budget_k()
        self.widths, self.beta, self.p_narrow, self.p_hard = widths, beta, 0.0, 0.0
        self.hard_widths, self.hard_dmin, self.hard_beta = None, None, None
        self.d_max = float(len(STAGES) - 1)
        self.course_cur = False  # tie course size to the wind stage (pilot p5)

    @property
    def stage(self):
        return min(int(self.d_max), len(STAGES) - 1)

    def __call__(self):
        self.k, rng = self.k + 1, self.rng
        u = rng.random()
        kind = (
            "rounding"
            if u < 0.4
            else ("short" if u < 0.7 else KINDS[int(rng.integers(4))])
        )
        lo, hi = STAGES[self.stage]
        shift = "shifty" if rng.random() < self.p_shifty else "gust"
        noise = tuple(self.noise_scale * s for s in (2.0, 5.0, 10.0))
        kw = {}
        if self.course_cur and self.stage < 3:
            # stage 0: single roundings, 40-120 m legs; 1: + two-mark courses,
            # 60-200 m; 2: + full courses with a 150-250 m windward leg
            if self.stage == 0:
                kind, kw = "rounding", {"frag": (40.0, 120.0)}
            elif self.stage == 1:
                kind = "rounding" if u < 0.6 else "short"
                kw = {"frag": (60.0, 200.0)}
            else:
                kw = {"L": rng.uniform(150.0, 250.0)}
        ep = make_course(
            rng,
            f"train-s{self.seed}-{self.k:07d}",
            kind=kind,
            wind=rng.uniform(lo, hi),
            shift=shift,
            noise=noise,
            k=self.budget,
            **kw,
        )
        if kind in ("rounding", "short") and self.p_up and rng.random() < self.p_up:
            # rotate the course so its first leg is a beat (|bearing to wind| < 60)
            b0 = math.degrees(math.atan2(*ep.mark_xy[0]))
            beta = rng.uniform(0.0, 60.0) * rng.choice([-1, 1])
            ep = replace(ep, wind_from_deg=round((b0 + beta) % 360, 1))
        return ep


def split_courses(name, k=None):
    rng = np.random.default_rng(SEEDS10.get(name) or FRESH10[name])
    out = []
    if name == "shift":
        for kind in KINDS:
            for wind in (2.5, 12.0):
                for shift in ("gust", "shifty"):
                    for _ in range(PER_CELL10["shift"]):
                        out.append(
                            make_course(
                                rng,
                                f"shift-{len(out):03d}",
                                kind=kind,
                                wind=wind,
                                shift=shift,
                                k=k,
                                noise_mult=2.0,
                            )
                        )
        return out
    per = PER_CELL10.get(name, 6)
    for kind in KINDS:
        for band, _, _ in BANDS:
            for shift in ("gust", "shifty"):
                for _ in range(per):
                    out.append(
                        make_course(
                            rng,
                            f"{name}-{len(out):03d}",
                            kind=kind,
                            band=band,
                            shift=shift,
                            k=k,
                        )
                    )
    return out


def write_calibration_split():
    return split_courses("calibration", None)


def write_manifests():
    if MANIFEST10.exists():
        raise SystemExit(f"{MANIFEST10} is frozen")
    k = budget_k()
    assert k is not None, "calibrate and write the budget table first"
    splits = {
        s: [e.to_dict() for e in split_courses(s, k)]
        for s in ("validation", "test", "shift", "panel")
    }
    doc = {
        "generator_version": 1,
        "created": "2026-11-26",
        "label": "M10 race courses (post-hoc, exploratory)",
        "seeds": SEEDS10,
        "training_generator_seed": TRAIN_SEED10,
        "shift_settings": SHIFT,
        "clear_m": CLEAR,
        "foul_m": FOUL,
        "budget": str(BUDGET10.relative_to(REPO)),
        "splits": splits,
    }
    MANIFEST10.write_text(json.dumps(doc, indent=1))
    print(MANIFEST10, {s: len(v) for s, v in splits.items()})


def write_fresh(name="fresh"):
    path = HERE / "configs" / f"M10_courses_{name}.json"
    if path.exists():
        raise SystemExit(f"{path} is frozen")
    eps = split_courses(name, budget_k())
    path.write_text(
        json.dumps(
            {
                "created": "2026-11-26",
                "seed": FRESH10[name],
                "splits": {name: [e.to_dict() for e in eps]},
            },
            indent=1,
        )
    )
    print(path, len(eps))


def load_split10(name):
    if name == "calibration":
        return split_courses("calibration", None)
    if name in FRESH10:
        path = HERE / "configs" / f"M10_courses_{name}.json"
        return [
            RaceEp.from_dict(d) for d in json.loads(path.read_text())["splits"][name]
        ]
    return [
        RaceEp.from_dict(d) for d in json.loads(MANIFEST10.read_text())["splits"][name]
    ]


# ---------------------------------------------------------------------------
# Task and the vectorized race env
# ---------------------------------------------------------------------------


@dataclass
class RaceTask(Task):
    ep: RaceEp | None = None
    either: bool = False

    def spec(self, cond=None) -> sailgym_core.Spec:
        e = self.ep
        doc = json.loads(
            scenario_json(Condition(e.id, e.wind_speed, e.wind_from_deg, e.heading_deg))
        )
        doc["initial_state"]["speed"] = e.speed
        doc["wind"]["mode"] = "gust"
        doc["wind"].update(SHIFT[e.shift])
        return sailgym_core.Spec(
            json.dumps(doc, sort_keys=True),
            max_steps=self.max_steps,
            autoreset="Disabled",
            cadence=self.cadence,
            bounds=self.bounds,
            log_decisions=False,
            route_json=e.route_json(self.either),
        )


def race_task(ep: RaceEp, either=False) -> RaceTask:
    n = round(ep.budget_s / U.decision_dt)
    allp = np.vstack([ep.nodes, ep.entry_pts])  # the task box (unchanged by carrots)
    lo, hi = allp.min(0) - BOX_PAD, allp.max(0) + BOX_PAD
    t = replace(
        U,
        name="M10race",
        target=tuple(ep.finish),
        budget_s=n * U.decision_dt,
        max_steps=n * U.cadence,
        bounds=(float(lo[0]), float(lo[1]), float(hi[0]), float(hi[1])),
        route_json="",
    )
    return RaceTask(
        **{f.name: getattr(t, f.name) for f in fields(Task)}, ep=ep, either=either
    )


class RaceVec(m9.PathVec):
    """M9's PathVec with Rust endings, Rust-driven rounding sub-goals, marks as
    ray obstacles, three race inputs and foul counting. ``either`` builds
    every route with ``Rounding::Either`` (RuleSailor's reference)."""

    def __init__(
        self,
        n,
        next_leg=None,
        legs=None,
        record=False,
        task_fn=None,
        with_route=False,
        either=False,
    ):
        self.n, self.next_leg, self.legs = n, next_leg, legs
        self.either, self.with_route = either, True
        self.count, self.beta = 0, 0.0
        self.envs, self.leg = [None] * n, [None] * n
        self.rs, self.true = np.zeros((n, NA10)), np.zeros((n, NA10))
        self.world = np.zeros((n, NRS))
        self.orig = np.ones(n, bool)
        z = lambda dt=float: np.zeros(n, dt)  # noqa: E731
        self.maxy, self.ang, self.maxax, self.sumax = z(), z(), z(), z()
        self.tacks, self.gybes, self.xrev, self.k = z(int), z(int), z(int), z(int)
        self.xdir, self.xext, self.minclear = z(), z(), z()
        self.kgoal, self.ngoal, self.rleg = z(int), z(int), z(int)
        self.fouls, self.mismatch = z(int), z(int)
        self.anchor = np.full((n, 2), np.nan)  # leg start when re-anchored
        self.contact = [None] * n
        self.py_code, self.py_reason = z(int), [None] * n
        self.sub = [None] * n
        self.noise = np.zeros((n, 4))
        self.rngs = [None] * n
        self.reward = m9.PathReward(U)
        self.a3 = np.array([0.0, 0.0, -1.0])
        self.o32 = self.f32 = None
        self.jleg = None
        self.buf = np.zeros(NRS)
        self.record_on = record
        self.rec = [[] for _ in range(n)]
        self.sha = [None] * n
        S = 32
        self.seg = np.zeros((n, S, 4))
        self.cum, self.slen = np.zeros((n, S)), np.ones((n, S))
        self.total, self.width = np.ones(n), np.full(n, np.inf)
        self.taper, self.offset = z(), z()
        self.obst = np.zeros((n, 6, 3))
        self.box = np.zeros((n, 4))
        self.nseg = np.ones(n, int)
        for i in range(n):
            self.reset(i)

    def reset(self, i):
        ep = self.legs[i] if self.legs is not None else self.next_leg()
        self.leg[i] = ep
        seed = ep.wind_seed if self.legs is not None else self.count
        self.envs[i] = TaskEnv(race_task(ep, self.either), None, seed)
        self.count += 1
        self.world[i] = self.envs[i].reset()
        pts, rem, legof, rnd = ep.subgoals()
        self.sub[i] = (pts, rem, legof, rnd, ep.leg_angles, ep.marks)
        self.kgoal[i], self.ngoal[i], self.rleg[i] = 0, len(pts), 0
        self.anchor[i] = np.nan
        self.fouls[i], self.mismatch[i] = 0, 0
        self.contact[i] = np.zeros(len(ep.marks), bool)
        self.py_code[i], self.py_reason[i] = 0, None
        self.rngs[i] = np.random.default_rng([ep.wind_seed, 7])
        self._set_geometry(i, ep)
        if self.o32 is None:
            sp = self.envs[i].spec
            self.o32 = np.empty(sp.obs_len, np.float32)
            self.f32 = np.empty_like(self.o32)
            self.jleg = sp.obs_names.index("guidance.leg_bearing_vs_wind")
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

    def _set_geometry(self, i, ep):
        if len(ep.obstacles) > self.obst.shape[1]:
            pad = len(ep.obstacles) - self.obst.shape[1]
            self.obst = np.concatenate([self.obst, np.zeros((self.n, pad, 3))], 1)
        super()._set_geometry(i, ep)

    def _row(self, i, buf):
        k = self.kgoal[i]
        pts, rem, legof, _, angles, marks = self.sub[i]
        a = (
            self.anchor[i]
            if not np.isnan(self.anchor[i, 0])
            else (pts[k - 1] if k else np.zeros(2))
        )
        b = pts[k]
        row = np.zeros(NA10)
        row[:NRS] = m8.to_leg_frame(buf, a, b)
        row[COL_D] = math.hypot(*(b - a))
        row[COL_W] = np.inf
        row[COL_REM] = rem[k]
        if RACE_INPUTS:
            leg = legof[k]
            row[COL_SIDE] = marks[leg][2] if leg < len(marks) else 0.0
            turn = angles[leg + 1] - angles[leg] if leg + 1 < len(angles) else 0.0
            row[COL_TC], row[COL_TS] = math.cos(turn), math.sin(turn)
        else:
            row[COL_TC] = 1.0
        return row

    def _view(self, i):
        b = self.world[i].copy()
        b[RS["x"]] += self.noise[i, 0]
        b[RS["y"]] += self.noise[i, 1]
        b[RS["psi"]] += self.noise[i, 2]
        c, s = math.cos(self.noise[i, 3]), math.sin(self.noise[i, 3])
        wx, wy = b[RS["wind_x"]], b[RS["wind_y"]]
        b[RS["wind_x"]], b[RS["wind_y"]] = c * wx - s * wy, s * wx + c * wy
        rays = self.rs[i, COL_RAY : COL_RAY + K].copy()
        self.rs[i] = self._row(i, b)
        self.rs[i, COL_RAY : COL_RAY + K] = rays

    def refresh(self, idx=None):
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
        self.rs[idx, COL_RAY : COL_RAY + K] = self.rays(idx, pos, th)

    def _leg_ends(self, idx):
        A, B = super()._leg_ends(idx)
        for j, i in enumerate(idx):
            if not np.isnan(self.anchor[i, 0]):
                A[j] = self.anchor[i]
        return A, B

    def _rust_leg(self, i):
        """Advance to Rust's current leg, decoded from the guidance column."""
        angles = self.sub[i][4]
        w = self.world[i]
        ang = float(self.o32[self.jleg]) + math.atan2(
            -w[RS["wind_y"]], -w[RS["wind_x"]]
        )
        r = self.rleg[i]
        if (
            r + 1 < len(angles)
            and abs(math.remainder(ang - angles[r + 1], 2 * math.pi)) < LEG_TOL
        ):
            self.rleg[i] = r = r + 1
            legof = self.sub[i][2]
            self.kgoal[i] = int(np.flatnonzero(legof == r)[0])
            self.anchor[i] = np.nan
        elif abs(math.remainder(ang - angles[r], 2 * math.pi)) > LEG_TOL:
            self.mismatch[i] += 1

    def _advance(self, i):
        """Intermediate sub-goals advance on their line (observation only)."""
        _, _, legof, rnd, _, _ = self.sub[i]
        row = self._row(i, self.world[i])
        while not rnd[self.kgoal[i]] and row[RS["y"]] >= row[COL_D]:
            self.kgoal[i] += 1
            self.anchor[i] = np.nan
            row = self._row(i, self.world[i])
        if REANCHOR is not None and abs(row[RS["x"]]) > REANCHOR:
            # far off the leg: the leg restarts at the boat (observation only)
            self.anchor[i] = self.world[i, [RS["x"], RS["y"]]]
            row = self._row(i, self.world[i])
        return row

    def _fouls(self, i):
        marks = self.sub[i][5]
        if not marks:
            return
        x, y = self.world[i, RS["x"]], self.world[i, RS["y"]]
        for m, (mx, my, _, r) in enumerate(marks):
            d = math.hypot(x - mx, y - my) - r
            self.minclear[i] = min(self.minclear[i], d)
            if d < FOUL and not self.contact[i][m]:
                self.fouls[i] += 1
                self.contact[i][m] = True
            elif d > FOUL + 2.0:
                self.contact[i][m] = False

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
            self._fouls(i)
            if term or trunc:
                code[j] = CODE[env.outcome]
                self.true[i] = self._row(i, self.buf)
            else:
                self._rust_leg(i)
                self.true[i] = self._advance(i)
            self._view(i)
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

    def outcome(self, i):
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
            bin=ep.kind,
            band=ep.band,
            shift=ep.shift,
            wind=ep.wind_speed,
            W=None,
            D=ep.length,
            at_rest=ep.speed == 0.0,
            outcome=oc,
            reason=why,
            marks=len(ep.marks),
            marks_passed=int(self.rleg[i]) if oc != "finished" else len(ep.marks),
            fouls=int(self.fouls[i]),
            leg_mismatch=int(self.mismatch[i]),
            tacks=int(self.tacks[i]),
            gybes=int(self.gybes[i]),
            min_clearance=float(self.minclear[i]),
            t=float(w[RS["t"]]),
            budget_s=ep.budget_s,
            dist=float(-m9.PathReward(U).potential(self.true[i]) * 30.0),
            maxy=float(self.maxy[i]),
        )
        if self.record_on:
            r["env_seed"] = self.envs[i]._seed
            r["state_sha256"] = self.sha[i].hexdigest()
        return r


def race_obs(rsa, twa=False, geo=False, dy_clip=None):
    """M9's observation, then the three race inputs."""
    rsa = np.asarray(rsa, dtype=np.float64)
    z = m9.path_obs(rsa[..., : m9.NA9], twa, geo, dy_clip)
    return np.concatenate([z, rsa[..., COL_SIDE:NA10].astype(np.float32)], -1)


def run_races(
    eps, act, repeat=10, head="target", record=False, task_fn=None, either=False
):
    vec = RaceVec(len(eps), legs=eps, record=record, either=either)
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


def replay_race(ep, actions, env_seed, task_fn=None):
    vec = RaceVec(1, legs=[replace(ep, wind_seed=env_seed)], record=True)
    alive, rates = np.ones(1, bool), np.zeros((1, 2))
    oc = "running"
    for a in actions:
        rates[0] = a
        _, _, code = vec.step(rates, alive)
        if code[0]:
            oc = vec.outcome(0)[0]
            break
    return vec.sha[0].hexdigest(), oc, float(vec.world[0][RS["t"]])


def race_summary(recs, eval_widths=None):
    """Totals, cells (kind x band) and the race-ready rule: >= 95% finished,
    >= 90% in every cell, <= 1% capsizes, fouls on <= 2% of roundings."""
    s = m8.summarize(recs)
    cells = collections.defaultdict(lambda: [0, 0])
    bins = collections.defaultdict(lambda: [0, 0])
    for r in recs:
        for tab, key in ((cells, r["cell"]), (bins, r["kind"])):
            tab[key][0] += r["outcome"] == "finished"
            tab[key][1] += 1
    s["cells"], s["bins"] = dict(cells), dict(bins)
    n = max(len(recs), 1)
    rounds = max(sum(r["marks"] for r in recs), 1)
    s["capsized_n"] = sum(r["reason"] == "capsized" for r in recs)
    s["fouls"] = sum(r["fouls"] for r in recs)
    s["roundings"] = rounds
    s["leg_mismatch"] = sum(r.get("leg_mismatch", 0) for r in recs)
    s["general"] = bool(
        s.get("finished", 0) >= 0.95 * n
        and all(f >= 0.9 * m for f, m in cells.values())
        and s["capsized_n"] <= 0.01 * n
        and s["fouls"] <= 0.02 * rounds
    )
    return s


def install():
    """Run M8's trainer/evaluator on M10 races (over M9's install)."""
    m9.install()
    m8.LegVec, m8.run_legs, m8.replay_leg = RaceVec, run_races, replay_race
    m8.LegGen, m8.load_split = RaceGen, load_split10
    m8.OBS, m8.OUT = OBS10, OUT
    m8.leg_obs = race_obs
    m8.leg_summary = race_summary


# ---------------------------------------------------------------------------
# References, warm start, results
# ---------------------------------------------------------------------------


def rule_reference(out_path, splits, either=True):
    res = {}
    for s in splits:
        eps = load_split10(s)
        recs = m8.rule_run(RaceVec(len(eps), legs=eps, either=either))
        res[s] = dict(summary=race_summary(recs), episodes=recs)
        print(
            "rule", s, res[s]["summary"].get("finished", 0), "/", len(eps), flush=True
        )
    Path(out_path).write_text(json.dumps(res, indent=1))


def calibrate(cal_json):
    """k[kind|band] = mean RuleSailor seconds per metre over finished
    calibration courses (rounding Either)."""
    d = json.loads(Path(cal_json).read_text())["calibration"]["episodes"]
    eps = {e.id: e for e in split_courses("calibration", None)}
    acc = collections.defaultdict(list)
    for r in d:
        if r["outcome"] == "finished":
            e = eps[r["id"]]
            acc[e.cell].append(r["t"] / e.length)
    # k = max(cell mean, band pool): cells with few RuleSailor finishes are not
    # allowed to set a budget faster than the band as a whole
    k = {}
    for kind in KINDS:
        for band, _, _ in BANDS:
            c = f"{kind}|{band}"
            pool = float(
                np.mean([x for cc, v in acc.items() if cc.endswith(band) for x in v])
            )
            k[c] = round(max(float(np.mean(acc[c])) if acc.get(c) else 0.0, pool), 4)
    fin = {
        c: [
            sum(r["outcome"] == "finished" for r in d if eps[r["id"]].cell == c),
            sum(eps[r["id"]].cell == c for r in d),
        ]
        for c in k
    }
    doc = {
        "created": "2026-11-26",
        "rule": (
            "budget_s = 60 + 2 * k[kind|band] * length; k = max(cell mean, band"
            " pool) of RuleSailor s/m over finished calibration courses"
        ),
        "source": str(Path(cal_json).resolve().relative_to(REPO)),
        "k": k,
        "rulesailor_finished": fin,
    }
    if BUDGET10.exists():
        raise SystemExit(f"{BUDGET10} is frozen")
    BUDGET10.write_text(json.dumps(doc, indent=1))
    print(BUDGET10, k)


def warm10(m9_run, out):
    """M10 weights = an M9 run's selected checkpoint with three zero input rows
    for the race inputs (SAC critics keep their action rows last)."""
    run = Path(m9_run)
    a = json.loads((run / "args.json").read_text())
    n9 = (
        m9.OBS9
        + 2 * (a.get("twa", False) or a.get("geo", False))
        + 2 * a.get("geo", False)
    )
    ck, _, _ = m8.select(run)
    z = np.load(run / f"ckpt_{ck:09d}.npz")
    leaves = []
    for j in range(len(z.files)):
        w = z[f"arr_{j}"]
        if w.ndim == 2 and w.shape[0] in (n9, n9 + 2):
            w = np.concatenate([w[:n9], np.zeros((3, w.shape[1]), w.dtype), w[n9:]], 0)
        leaves.append(w)
    np.savez(out, *leaves)
    print(out, "from", run.name, "ckpt", ck)


def paired(eps, opp):
    """Paired races on identical reset seeds: a win is finishing with no foul
    and before the opponent (who may not finish). Also the time ratios on
    courses both finished."""
    o = {r["id"]: r for r in opp}
    wins, n, ratios = 0, 0, []
    for r in eps:
        q = o.get(r["id"])
        if q is None:
            continue
        n += 1
        ok = r["outcome"] == "finished" and r["fouls"] == 0
        if ok and (
            q["outcome"] != "finished" or q.get("fouls", 0) > 0 or r["t"] < q["t"]
        ):
            wins += 1
        if r["outcome"] == "finished" and q["outcome"] == "finished":
            ratios.append(r["t"] / q["t"])
    return dict(wins=wins, n=n, ratios=ratios)


def results10(out, files, rule_json=None, opp_prefix=None):
    """Per run and per arm (the name before _s): finishes, race-ready, capsizes,
    fouls, exact replays; paired races against RuleSailor (``rule_json``) and
    against the same seed of another arm (``opp_prefix``, held-out files
    beside these)."""
    rule = json.loads(Path(rule_json).read_text()) if rule_json else {}
    runs, arms = {}, collections.defaultdict(list)
    for f in map(Path, files):
        d = json.loads(f.read_text())
        seed = d["run"].rsplit("_s", 1)[1]
        opp = None
        if opp_prefix:
            g = f.with_name(f"{opp_prefix}_s{seed}.json")
            opp = json.loads(g.read_text()) if g.exists() else None
        row = {k: d.get(k) for k in ("ckpt", "selected", "panel", "final")}
        for sp, v in d["splits"].items():
            sm, eps = v["summary"], v["episodes"]
            x = dict(
                finished=sm.get("finished", 0),
                n=len(eps),
                race_ready=sm["general"],
                capsized=sm["capsized_n"],
                fouls=sm["fouls"],
                roundings=sm["roundings"],
                cells=sm["cells"],
                replay_exact=v.get("replay_exact"),
                reasons=dict(
                    collections.Counter(r["reason"] or r["outcome"] for r in eps)
                ),
            )
            if sp in rule:
                x["vs_rule"] = paired(eps, rule[sp]["episodes"])
            if opp and sp in opp["splits"]:
                x["vs_opp"] = paired(eps, opp["splits"][sp]["episodes"])
            row[sp] = x
        runs[d["run"]] = row
        arms[d["run"].rsplit("_s", 1)[0]].append(d["run"])
    summ = {}
    for arm, names in arms.items():
        rows = [runs[n] for n in names]
        a = {"seeds": len(rows)}
        for sp in dict.fromkeys(
            k for r in rows for k, v in r.items() if isinstance(v, dict)
        ):
            rr = [r[sp] for r in rows if sp in r]
            if len(rr) < len(rows):
                continue
            a[sp] = dict(
                finished=[sum(x["finished"] for x in rr), sum(x["n"] for x in rr)],
                race_ready=sum(x["race_ready"] for x in rr),
                capsized=sum(x["capsized"] for x in rr),
                fouls=[sum(x["fouls"] for x in rr), sum(x["roundings"] for x in rr)],
                exact=sum(x["replay_exact"] or 0 for x in rr),
            )
            for key in ("vs_rule", "vs_opp"):
                if all(key in x for x in rr):
                    rat = [q for x in rr for q in x[key]["ratios"]]
                    a[sp][key] = dict(
                        wins=[
                            sum(x[key]["wins"] for x in rr),
                            sum(x[key]["n"] for x in rr),
                        ],
                        median_time_ratio=float(np.median(rat)) if rat else None,
                        both_finished=len(rat),
                    )
        summ[arm] = a
        print(arm, json.dumps(a))
    Path(out).write_text(
        json.dumps(dict(arms=summ, runs=runs), indent=1, default=float)
    )


def m9_subsets(recs, eps):
    """M9's diagnostic slices: the M8-like subset (no obstacles, wind < 7 m/s,
    open or >= 10 m half-width) and items with obstacles."""
    e = {x.id: x for x in eps}

    def frac(rr):
        return [sum(r["outcome"] == "finished" for r in rr), len(rr)]

    like = [
        r
        for r in recs
        if not e[r["id"]].obstacles
        and e[r["id"]].wind_speed < 7
        and e[r["id"]].wclass != "5-10"
    ]
    return dict(
        all=frac(recs),
        m8_like=frac(like),
        obstacles=frac([r for r in recs if e[r["id"]].obstacles]),
        paths=frac([r for r in recs if e[r["id"]].kind == "path"]),
    )


def regress9(out, run, splits=("test",)):
    """M9's frozen splits (M9's PathVec and endings) driven by an M10 policy,
    with the race inputs read as (0, 1, 0): no mark, no turn."""
    run = Path(run)
    ck = m8.select(run)[0]
    act, a = m8.load_policy(run, ck)

    def act9(rows):
        rows = np.asarray(rows)
        return act(
            np.concatenate(
                [rows, np.broadcast_to([0.0, 1.0, 0.0], rows.shape[:-1] + (3,))], -1
            )
        )

    res = {"run": run.name, "ckpt": ck}
    for sp in splits:
        eps = m9.load_split(sp)
        recs, _ = m9.run_paths(eps, act9, a.get("repeat", 10), a.get("head", "target"))
        res[sp] = dict(m9_subsets(recs, eps), episodes=recs)
        print(
            run.name,
            ck,
            sp,
            {k: v for k, v in res[sp].items() if k != "episodes"},
            flush=True,
        )
    Path(out).write_text(json.dumps(res, indent=1))


def final10(out, arm):
    """docs/ese3990/M10_results.json from the saved files under runs/ese3990/M10."""
    M = OUT
    heldout = {}
    for f in [
        *sorted((M / "heldout").glob("results_*.json")),
        *sorted((M / "heldout/fresh").glob("results_*.json")),
    ]:
        d = json.loads(f.read_text())
        for name, v in d["arms"].items():
            heldout.setdefault(name, {"files": []}).update(v)
            heldout[name]["files"].append(str(f.relative_to(REPO)))
    rule = {}
    for f in ("rule_either.json", "rule_either_fresh.json"):
        if (M / f).exists():
            for sp, v in json.loads((M / f).read_text()).items():
                sm = v["summary"]
                rule[sp] = dict(
                    finished=[sm.get("finished", 0), sm.get("n", 0)],
                    cells=sm["cells"],
                    capsized=sm["capsized_n"],
                    reasons=dict(
                        collections.Counter(
                            r["reason"] or r["outcome"] for r in v["episodes"]
                        )
                    ),
                )
    # regression on M9's frozen test split: this arm against M9's own main arm
    reg, base = (
        collections.defaultdict(lambda: [0, 0]),
        collections.defaultdict(lambda: [0, 0]),
    )
    eps9 = m9.load_split("test")
    for f in sorted((M / "regress9").glob(f"{arm}_s[0-9].json")):
        for k, v in json.loads(f.read_text())["test"].items():
            if k != "episodes":
                reg[k][0] += v[0]
                reg[k][1] += v[1]
    for f in sorted((REPO / "runs/ese3990/M9/heldout").glob("m9_ppo_s[0-9].json")):
        recs = json.loads(f.read_text())["splits"]["test"]["episodes"]
        for k, v in m9_subsets(recs, eps9).items():
            base[k][0] += v[0]
            base[k][1] += v[1]
    nav2 = {}
    for f in sorted((M / "nav2").rglob(f"final_{arm}_s[0-9].json")):
        d = json.loads(f.read_text())
        nav2[str(f.relative_to(M / "nav2"))] = [d["reached"], d["n"]]
    pilots = {}
    for d in sorted((M / "train").glob("*_s10[0-2]")):
        rows = [json.loads(x) for x in (d / "log.jsonl").open()]
        pilots[d.name] = dict(
            decisions=rows[-1]["decisions"],
            stage=rows[-1].get("d_max"),
            panel=[r["eval"].get("finished", 0) for r in rows],
            fouls=[r["eval"].get("fouls", 0) for r in rows],
        )
    feas = M / "feasibility.json"
    doc = dict(
        label=(
            "M10 race-course follower (post-hoc, exploratory). Held-out rows use"
            " panel-selected checkpoints; race-ready = >= 95% of a split's courses"
            " finished, >= 90% in every kind x wind-band cell, <= 1% capsizes, fouls"
            " on <= 2% of roundings. Paired races: a win is finishing with no foul"
            " before the opponent on the same reset seed. Rust endings throughout."
        ),
        freeze="experiments/ese3990/configs/M10_freeze.json",
        manifest="experiments/ese3990/configs/M10_courses.json",
        budget=json.loads(BUDGET10.read_text()),
        heldout=heldout,
        rule_sailor_either=rule,
        regress9={"arm": dict(reg), "m9_ppo": dict(base)},
        nav2=nav2,
        pilots=pilots,
        feasibility=json.loads(feas.read_text())["summary"] if feas.exists() else None,
    )
    Path(out).write_text(json.dumps(doc, indent=1, default=float))
    print(out)


def main():
    cmd, rest = sys.argv[1], sys.argv[2:]
    install()
    global RACE_INPUTS
    if cmd == "calibrate":
        rule_reference(rest[0], ("calibration",))
    elif cmd == "budget":
        calibrate(rest[0])
    elif cmd == "manifests":
        write_manifests()
    elif cmd == "fresh":
        write_fresh(rest[0] if rest else "fresh")
    elif cmd == "warm":
        warm10(rest[0], rest[1])
    elif cmd == "train":
        import argparse

        p = argparse.ArgumentParser(add_help=False)
        p.add_argument("--noise-scale", type=float, default=1.0)
        p.add_argument("--shift-p", type=float, default=0.5)
        p.add_argument("--no-race-inputs", action="store_true")
        p.add_argument("--course-curriculum", action="store_true")
        a, other = p.parse_known_args(rest)
        RACE_INPUTS = not a.no_race_inputs

        class TunedGen(RaceGen):
            def __init__(self, *args, **kw):
                super().__init__(*args, **kw)
                self.noise_scale, self.p_shifty = a.noise_scale, a.shift_p
                self.course_cur = a.course_curriculum

        m8.LegGen = TunedGen
        name = other[0]
        seed = other[other.index("--seed") + 1] if "--seed" in other else "0"
        m8.train(other)
        (OUT / "train" / f"{name}_s{seed}" / "m10.json").write_text(json.dumps(vars(a)))
    elif cmd == "heldout":
        run = Path(rest[1])
        if (run / "m10.json").exists():
            RACE_INPUTS = not json.loads((run / "m10.json").read_text()).get(
                "no_race_inputs"
            )
        m8.heldout(rest)
    elif cmd == "rule":
        rule_reference(rest[0], rest[1:] or ("validation", "test", "shift", "panel"))
    elif cmd == "results":  # results OUT.json [--rule R.json] [--opp PREFIX] FILES...
        import argparse

        p = argparse.ArgumentParser()
        p.add_argument("out")
        p.add_argument("--rule")
        p.add_argument("--opp")
        p.add_argument("files", nargs="+")
        a = p.parse_args(rest)
        results10(a.out, a.files, a.rule, a.opp)
    elif cmd == "regress9":  # regress9 OUT.json RUN [SPLITS...]
        regress9(rest[0], rest[1], tuple(rest[2:]) or ("test",))
    elif cmd == "final":  # final OUT.json ARM
        final10(rest[0], rest[1])
    elif cmd == "report":
        m8.report(rest)
    else:
        raise SystemExit(__doc__)


if __name__ == "__main__":
    main()
