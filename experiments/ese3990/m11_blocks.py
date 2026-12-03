"""M11 skill school (post-hoc, exploratory; plan §6 M11).

Training uses only short building blocks (legs <= 250 m, items <= ~300 m), on M10's
interface (carrots, re-anchoring, race inputs, Rust-decoded progress):

  leg_open      a single leg in open water, gate finish +-5 m
  leg_corridor  a single leg in a corridor (half-width 10-40 m, M9's taper and offset)
  obstacle      a single open-water leg past 1-3 discs (radius 2-8 m) near the line
  rounding      one sided mark, then a gate (M10's fragment), legs 40-125 m
  short         two sided marks, then a gate, legs 50-100 m

Endings: Rust for everything it can decide (finish through the route's gate,
capsize, mark cuts, the box, the time limit). Leaving a corridor or hitting
an obstacle disc is M9's declared Python stopgap (no Rust geometry variant).
Budgets are M8's: 30 s + 3 s/m of course length. Evaluation is only on composed
tasks: M10's race courses and M9's paths (and Nav2), with fresh sets of each.

  m11_blocks.py manifests                 the frozen block panel and composed fresh sets
  m11_blocks.py train NAME --seed S [m8 train args; --p-strong --p-obst --noise-scale]
  m11_blocks.py warm M10_RUN OUT.npz      (same layout: copies the selected checkpoint)
  m11_blocks.py evaluate OUT.json RUN [--races SPLIT...] [--paths SPLIT...]
  m11_blocks.py evaluate9 OUT.json M9_RUN [--paths SPLIT...]   M9's own arm on paths
  m11_blocks.py rule OUT.json SPLIT...    RuleSailor (Either) on race splits
"""

from __future__ import annotations

import collections
import json
import math
import sys
import time
from dataclasses import asdict, dataclass, replace
from pathlib import Path

import m8_leg as m8
import m9_path as m9
import m10_race as m10
import numpy as np
from m6_tune import CODE, upwind_angle
from sailing import HERE, REPO, RS

U = m10.U
OUT = REPO / "runs/ese3990/M11"
KINDS11 = ("leg_open", "leg_corridor", "obstacle", "rounding", "short")
MIX = {
    "leg_open": 0.2,
    "leg_corridor": 0.2,
    "obstacle": 0.2,
    "rounding": 0.3,
    "short": 0.1,
}
TRAIN_SEED11 = 11104
PANEL_SEED11 = 11190
PANEL11 = HERE / "configs" / "M11_blocks_panel.json"
FRESH_RACES = HERE / "configs" / "M11_fresh_courses.json"
FRESH_PATHS = HERE / "configs" / "M11_fresh_paths.json"
FRESH_SEEDS11 = {"races": 11109, "paths": 11110}


# ---------------------------------------------------------------------------
# Blocks
# ---------------------------------------------------------------------------


@dataclass(frozen=True)
class BlockEp(m10.RaceEp):
    width: float | None = None
    taper: float = 0.0
    offset: float = 0.0
    hazards: tuple = ()  # ((x, y, r), ...): leaving water here ends the episode
    gate_half: float = 10.0

    @property
    def obstacles(self):
        """What the rays see: the marks and the hazards."""
        return tuple(m10.RaceEp.obstacles.fget(self)) + tuple(self.hazards)

    def route_json(self, either=False):
        doc = json.loads(m10.RaceEp.route_json(self, either))
        f, n = np.array(self.finish, float), m10.left(self.leg_dirs[-1])
        a, b = f + self.gate_half * n, f - self.gate_half * n
        doc["marks"][-1]["radius"] = self.gate_half
        doc["marks"][-1]["rounding"] = {
            "gate": [{"x": a[0], "y": a[1]}, {"x": b[0], "y": b[1]}]
        }
        return json.dumps(doc)

    def to_dict(self):
        return asdict(self)

    @staticmethod
    def from_dict(d):
        d = dict(d)
        for k in ("marks", "hazards"):
            d[k] = tuple(map(tuple, d.get(k, ())))
        d["finish"], d["noise"] = tuple(d["finish"]), tuple(d["noise"])
        return BlockEp(**d)


def _wind(rng, p_strong, band=None):
    if band is not None:
        lo, hi = next((lo, hi) for n, lo, hi in m10.BANDS if n == band)
        return rng.uniform(lo, hi)
    if p_strong is None:
        return rng.uniform(3.0, 10.0)
    return rng.uniform(7.0, 10.0) if rng.random() < p_strong else rng.uniform(3.0, 7.0)


def _hazards(rng, D, first, n):
    """1-3 discs within 20 m of the line, between 20% and 80% of the leg, at
    least radius + 10 m from the start and the finish."""
    d = m9.compass_dir(first)
    nrm = np.array([-d[1], d[0]])
    out = []
    for _ in range(50 * n):
        if len(out) >= n:
            break
        r = rng.uniform(2.0, 8.0)
        c = rng.uniform(0.2, 0.8) * D * d + rng.uniform(-20.0, 20.0) * nrm
        if min(np.hypot(*c), np.hypot(*(c - D * d))) < r + 10.0:
            continue
        out.append((round(float(c[0]), 2), round(float(c[1]), 2), round(float(r), 2)))
    return tuple(out)


def make_block(rng, i, *, kind, wind, shift, noise=(2.0, 5.0, 10.0), beat=None):
    """One block. ``beat``: a signed bearing (deg) of the first leg to the
    wind, or None for uniform."""
    first = rng.uniform(0.0, 360.0)
    b = rng.uniform(-180.0, 180.0) if beat is None else beat
    wind_from = (first + b) % 360
    hd_rel, sp = m8._start(rng)
    sig = tuple(round(float(rng.uniform(0, s)), 3) for s in noise)
    kw = dict(marks=(), width=None, taper=0.0, offset=0.0, hazards=(), gate_half=5.0)
    if kind in ("leg_open", "leg_corridor", "obstacle"):
        D = rng.uniform(80.0, 250.0) if kind == "obstacle" else rng.uniform(20.0, 250.0)
        f = D * m9.compass_dir(first)
        kw["finish"] = (round(float(f[0]), 2), round(float(f[1]), 2))
        if kind == "leg_corridor":
            kw["width"] = round(float(rng.uniform(10.0, 40.0)), 2)
            kw["taper"] = round(float(rng.uniform(-0.5, 0.5)), 3)
            kw["offset"] = (
                round(float(rng.uniform(-0.6, 0.6)), 3) if rng.random() < 0.5 else 0.0
            )
        if kind == "obstacle":
            kw["hazards"] = _hazards(rng, D, first, int(rng.integers(1, 4)))
    else:
        frag = (40.0, 125.0) if kind == "rounding" else (50.0, 100.0)  # items <= ~300 m
        marks, finish = m10.course_marks(rng, kind, 200.0, first, frag)
        kw.update(marks=marks, finish=finish, gate_half=m10.GATE_HALF)
        # the first leg's bearing to the wind is set by rotating the wind
        b0 = math.degrees(math.atan2(*np.array(marks[0][:2])))
        wind_from = (b0 + b) % 360
    ep = BlockEp(
        id=i,
        kind=kind,
        finish=kw.pop("finish"),
        wind_speed=round(float(wind), 2),
        wind_from_deg=round(wind_from, 1),
        shift=shift,
        heading_deg=round((first + hd_rel) % 360, 1),
        speed=round(sp, 2),
        noise=sig,
        wind_seed=int(rng.integers(0, 2**31 - 1)),
        **kw,
    )
    return replace(ep, budget_s=round(30.0 + 3.0 * ep.length, 1))


class BlockGen:
    """Training blocks in the MIX proportions; ``p_up`` of first legs are
    beats (|bearing to wind| < 60); ``p_strong`` = share at 7-10 m/s (None =
    uniform 3-10, which puts 3/7 there)."""

    def __init__(self, seed, widths=None, beta=None, p_up=0.0):
        self.rng = np.random.default_rng([TRAIN_SEED11, seed])
        self.seed, self.p_up, self.k = seed, p_up, 0
        self.noise_scale, self.p_shifty, self.p_strong = 1.0, 0.5, None
        self.mix = dict(MIX)
        self.widths, self.beta, self.p_narrow, self.p_hard = widths, beta, 0.0, 0.0
        self.hard_widths, self.hard_dmin, self.hard_beta, self.d_max = (
            None,
            None,
            None,
            0.0,
        )

    def __call__(self):
        self.k, rng = self.k + 1, self.rng
        kinds, w = list(self.mix), np.array(list(self.mix.values()))
        kind = kinds[int(rng.choice(len(kinds), p=w / w.sum()))]
        beat = None
        if self.p_up and rng.random() < self.p_up:
            beat = rng.uniform(0.0, 60.0) * rng.choice([-1, 1])
        return make_block(
            rng,
            f"train-s{self.seed}-{self.k:07d}",
            kind=kind,
            wind=_wind(rng, self.p_strong),
            shift="shifty" if rng.random() < self.p_shifty else "gust",
            noise=tuple(self.noise_scale * s for s in (2.0, 5.0, 10.0)),
            beat=beat,
        )


def write_manifests():
    """The block panel (selection only) and the two composed fresh sets
    (written now, before any pilot; scored once after the last tuning step)."""
    for p in (PANEL11, FRESH_RACES, FRESH_PATHS):
        if p.exists():
            raise SystemExit(f"{p} is frozen")
    rng = np.random.default_rng(PANEL_SEED11)
    panel = []
    for kind in KINDS11:
        for band, _, _ in m10.BANDS:
            for j in range(4):
                panel.append(
                    make_block(
                        rng,
                        f"panel-{len(panel):03d}",
                        kind=kind,
                        wind=_wind(rng, None, band),
                        shift=("gust", "shifty")[j % 2],
                    )
                )
    PANEL11.write_text(
        json.dumps(
            {
                "created": "2026-11-27",
                "seed": PANEL_SEED11,
                "splits": {"panel": [e.to_dict() for e in panel]},
            },
            indent=1,
        )
    )
    m10.FRESH10["fresh_m11"] = FRESH_SEEDS11["races"]
    races = m10.split_courses("fresh_m11", m10.budget_k())
    FRESH_RACES.write_text(
        json.dumps(
            {
                "created": "2026-11-27",
                "seed": FRESH_SEEDS11["races"],
                "generator": "m10_race.split_courses (fresh composition)",
                "splits": {"fresh_races": [e.to_dict() for e in races]},
            },
            indent=1,
        )
    )
    m9.SEEDS9["fresh_m11"], m9.PER_CELL9["fresh_m11"] = FRESH_SEEDS11["paths"], 10
    m9.N_PATHS9["fresh_m11"] = 50
    paths = m9.split_eps("fresh_m11")
    FRESH_PATHS.write_text(
        json.dumps(
            {
                "created": "2026-11-27",
                "seed": FRESH_SEEDS11["paths"],
                "generator": "m9_path.split_eps (fresh composition)",
                "splits": {"fresh_paths": [e.to_dict() for e in paths]},
            },
            indent=1,
        )
    )
    print(len(panel), len(races), len(paths))


def load_split11(name):
    if name == "panel":
        doc = json.loads(PANEL11.read_text())
        return [BlockEp.from_dict(d) for d in doc["splits"]["panel"]]
    raise KeyError(name)


def load_races(name):
    if name == "fresh_races":
        doc = json.loads(FRESH_RACES.read_text())
        return [m10.RaceEp.from_dict(d) for d in doc["splits"][name]]
    return m10.load_split10(name)


def load_paths(name):
    if name == "fresh_paths":
        doc = json.loads(FRESH_PATHS.read_text())
        return [m9.PathEp.from_dict(d) for d in doc["splits"][name]]
    return m9.load_split(name)


# ---------------------------------------------------------------------------
# The block env: M10's RaceVec plus M9's Python stopgap for water and hazards
# ---------------------------------------------------------------------------


class BlockVec(m10.RaceVec):
    def reset(self, i):
        super().reset(i)
        self.py_code[i], self.py_reason[i] = 0, None

    def end_margin(self, i):
        """> 0 in navigable water: the corridor (single straight leg) and the
        hazard discs; inf when neither exists."""
        ep = self.leg[i]
        p = self.world[i, [RS["x"], RS["y"]]]
        m = math.inf
        w0 = getattr(ep, "width", None)
        if w0 is not None:
            f = np.array(ep.finish, float)
            L = float(np.hypot(*f))
            d = f / L
            s, lat = float(p @ d), float(m10.left(d) @ p)
            w = w0 * (1 + ep.taper * (s / L - 0.5))
            m = min(w * (1 + ep.offset) - lat, w * (1 - ep.offset) + lat)
        for cx, cy, r in getattr(ep, "hazards", ()):
            m = min(m, math.hypot(p[0] - cx, p[1] - cy) - r)
        return m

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
                if self.end_margin(i) <= 0.0:  # M9's declared Python stopgap
                    code[j] = CODE["terminated"]
                    self.py_code[i], self.py_reason[i] = (
                        CODE["terminated"],
                        "out_of_bounds",
                    )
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
        self.gybes[idx] += (
            (np.abs(ang) > np.pi - 1.4) & (np.abs(old) > np.pi - 1.4) & flip
        )
        self.ang[idx] = ang
        return idx, rew, code

    def outcome(self, i):
        if self.py_code[i]:
            return "terminated", self.py_reason[i]
        return super().outcome(i)


def block_summary(recs, eval_widths=None):
    s = m10.race_summary(recs)
    s["general"] = bool(s.get("finished", 0) >= 0.9 * max(len(recs), 1))
    return s


def run_blocks(eps, act, repeat=10, head="target", record=False, task_fn=None):
    vec = BlockVec(len(eps), legs=eps, record=record)
    alive, out = np.ones(len(eps), bool), [None] * len(eps)
    a, step = np.zeros((len(eps), 2)), 0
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


def replay_block(ep, actions, env_seed, task_fn=None):
    vec = BlockVec(1, legs=[replace(ep, wind_seed=env_seed)], record=True)
    alive, rates, oc = np.ones(1, bool), np.zeros((1, 2)), "running"
    for a in actions:
        rates[0] = a
        _, _, code = vec.step(rates, alive)
        if code[0]:
            oc = vec.outcome(0)[0]
            break
    return vec.sha[0].hexdigest(), oc, float(vec.world[0][RS["t"]])


def install():
    m10.install()
    m8.LegVec, m8.run_legs, m8.replay_leg = BlockVec, run_blocks, replay_block
    m8.LegGen, m8.load_split = BlockGen, load_split11
    m8.OUT, m8.leg_summary = OUT, block_summary


# ---------------------------------------------------------------------------
# Composed evaluation
# ---------------------------------------------------------------------------


def _extras(act):
    def act9(rows):
        rows = np.asarray(rows)
        return act(
            np.concatenate(
                [rows, np.broadcast_to([0.0, 1.0, 0.0], rows.shape[:-1] + (3,))], -1
            )
        )

    return act9


def evaluate(out, run, races=(), paths=(), ckpt=None):
    """An M10/M11-layout policy on composed tasks: M10 courses (RaceVec, Rust
    endings) and M9 paths (PathVec, M9's endings; race inputs read (0, 1, 0)).
    Every episode is replayed from its stored actions."""
    run = Path(run)
    sel, panel_fin, final = m8.select(run)
    ck = sel if ckpt is None else ckpt
    act, a = m8.load_policy(run, ck)
    rep, head = a.get("repeat", 10), a.get("head", "target")
    res = dict(
        run=run.name, ckpt=ck, selected=sel, panel=panel_fin, final=final, splits={}
    )
    acts = {}
    for sp in races:
        eps = load_races(sp)
        t0 = time.monotonic()
        recs, vec = m10.run_races(eps, act, rep, head, record=True)
        exact = 0
        for i, (e, r) in enumerate(zip(eps, recs, strict=True)):
            acts[f"races:{sp}/{e.id}"] = np.asarray(vec.rec[i])
            h, oc, t = m10.replay_race(e, acts[f"races:{sp}/{e.id}"], r["env_seed"])
            r["replay_exact"] = (
                h == r["state_sha256"] and oc == r["outcome"] and t == r["t"]
            )
            exact += r["replay_exact"]
        res["splits"][f"races:{sp}"] = dict(
            kind="races",
            summary=m10.race_summary(recs),
            episodes=recs,
            replay_exact=exact,
            wall_s=time.monotonic() - t0,
        )
        print(
            run.name,
            sp,
            f"{res['splits'][f'races:{sp}']['summary'].get('finished', 0)}/{len(eps)}",
            f"exact {exact}",
            flush=True,
        )
    for sp in paths:
        eps = load_paths(sp)
        t0 = time.monotonic()
        recs, vec = m9.run_paths(eps, _extras(act), rep, head, record=True)
        exact = 0
        for i, (e, r) in enumerate(zip(eps, recs, strict=True)):
            acts[f"paths:{sp}/{e.id}"] = np.asarray(vec.rec[i])
            h, oc, t = m9.replay_path(e, acts[f"paths:{sp}/{e.id}"], r["env_seed"])
            r["replay_exact"] = (
                h == r["state_sha256"] and oc == r["outcome"] and t == r["t"]
            )
            exact += r["replay_exact"]
        res["splits"][f"paths:{sp}"] = dict(
            kind="paths",
            summary=m10.m9_subsets(recs, eps),
            episodes=recs,
            replay_exact=exact,
            wall_s=time.monotonic() - t0,
        )
        print(
            run.name,
            sp,
            res["splits"][f"paths:{sp}"]["summary"],
            f"exact {exact}",
            flush=True,
        )
    np.savez_compressed(Path(out).with_suffix(".npz"), **acts)
    Path(out).write_text(json.dumps(res, indent=1))


def evaluate9(out, run, paths=()):
    """M9's own arm (its native observation) on path splits; the reference."""
    m9.install()
    run = Path(run)
    sel, panel_fin, final = m8.select(run)
    act, a = m8.load_policy(run, sel)
    res = dict(run=run.name, ckpt=sel, splits={})
    for sp in paths:
        eps = load_paths(sp)
        recs, _ = m9.run_paths(eps, act, a.get("repeat", 10), a.get("head", "target"))
        res["splits"][f"paths:{sp}"] = dict(
            kind="paths", summary=m10.m9_subsets(recs, eps), episodes=recs
        )
        print(run.name, sp, res["splits"][f"paths:{sp}"]["summary"], flush=True)
    Path(out).write_text(json.dumps(res, indent=1))


def rule(out, splits):
    res = {}
    for sp in splits:
        eps = load_races(sp)
        recs = m8.rule_run(m10.RaceVec(len(eps), legs=eps, either=True))
        res[sp] = dict(summary=m10.race_summary(recs), episodes=recs)
        print(
            "rule", sp, res[sp]["summary"].get("finished", 0), "/", len(eps), flush=True
        )
    Path(out).write_text(json.dumps(res, indent=1))


def _race_stats(eps):
    n = len(eps)
    strong = [r for r in eps if r["band"] == "7-10"]
    fin = [r for r in eps if r["outcome"] == "finished"]
    return dict(
        finished=[len(fin), n],
        clean=sum(r["fouls"] == 0 for r in fin),
        capsized=sum(r["reason"] == "capsized" for r in eps),
        capsized_strong=[sum(r["reason"] == "capsized" for r in strong), len(strong)],
        fouls=[sum(r["fouls"] for r in eps), sum(r["marks"] for r in eps)],
        by_band={
            b: [
                sum(r["outcome"] == "finished" for r in eps if r["band"] == b),
                sum(r["band"] == b for r in eps),
            ]
            for b, _, _ in m10.BANDS
        },
        reasons=dict(collections.Counter(r["reason"] or r["outcome"] for r in eps)),
    )


def results11(out, arm, ref_arm="m10_ppo", seeds=range(10)):
    """Per seed and pooled: race and path metrics on every split, the plan's
    bar on the fresh sets, paired races against M10's main arm (same seed)
    and RuleSailor (Either), and Nav2."""
    E = OUT / "eval"
    rule = (
        json.loads((E / "rule_fresh.json").read_text())
        if (E / "rule_fresh.json").exists()
        else {}
    )
    runs, pooled = {}, collections.defaultdict(list)
    ratios_ref, wins_rule, nav = [], [0, 0], {}
    for s in seeds:
        f = E / f"{arm}_s{s}.json"
        if not f.exists():
            continue
        d = json.loads(f.read_text())
        row = {"ckpt": d["ckpt"]}
        for sp, v in d["splits"].items():
            if v["kind"] == "races":
                row[sp] = dict(_race_stats(v["episodes"]), exact=v["replay_exact"])
            else:
                row[sp] = dict(v["summary"], exact=v["replay_exact"])
            pooled[sp] += v["episodes"]
        ref = E / f"{ref_arm}_s{s}.json"
        if ref.exists() and "races:fresh_races" in d["splits"]:
            o = {
                r["id"]: r
                for r in json.loads(ref.read_text())["splits"]["races:fresh_races"][
                    "episodes"
                ]
            }
            pr = m10.paired(
                d["splits"]["races:fresh_races"]["episodes"], list(o.values())
            )
            row["vs_ref"] = dict(
                wins=pr["wins"],
                n=pr["n"],
                median_ratio=float(np.median(pr["ratios"])) if pr["ratios"] else None,
            )
            ratios_ref += pr["ratios"]
        if "fresh_races" in rule and "races:fresh_races" in d["splits"]:
            pr = m10.paired(
                d["splits"]["races:fresh_races"]["episodes"],
                rule["fresh_races"]["episodes"],
            )
            row["vs_rule"] = dict(
                wins=pr["wins"],
                n=pr["n"],
                median_ratio=float(np.median(pr["ratios"])) if pr["ratios"] else None,
            )
            wins_rule[0] += pr["wins"]
            wins_rule[1] += pr["n"]
        for world in ("lake", "channels"):
            g = (
                OUT
                / "nav2"
                / ("" if world == "lake" else world)
                / f"final_{arm}_s{s}.json"
            )
            if g.exists():
                nav.setdefault(world, []).append(json.loads(g.read_text())["reached"])
        runs[f"{arm}_s{s}"] = row
    summ = {}
    for sp, eps in pooled.items():
        if eps and "band" in eps[0]:
            summ[sp] = _race_stats(eps)
        else:
            summ[sp] = m10.m9_subsets(eps, load_paths(sp.split(":", 1)[1]))
    fr, fp = summ.get("races:fresh_races"), summ.get("paths:fresh_paths")
    bar = {}
    if fr:
        bar["capsized_7_10"] = [
            fr["capsized_strong"],
            fr["capsized_strong"][0] <= 0.05 * fr["capsized_strong"][1],
        ]
        bar["fouls_per_rounding"] = [
            fr["fouls"],
            fr["fouls"][0] <= 0.05 * fr["fouls"][1],
        ]
        bar["races_finished"] = [
            fr["finished"],
            fr["finished"][0] >= 0.85 * fr["finished"][1],
        ]
    if fp:
        bar["m8_like"] = [fp["m8_like"], fp["m8_like"][0] >= 0.85 * fp["m8_like"][1]]
        bar["obstacles"] = [
            fp["obstacles"],
            fp["obstacles"][0] >= 0.60 * fp["obstacles"][1],
        ]
    if nav.get("lake"):
        bar["nav2_lake"] = [nav["lake"], sum(x >= 9 for x in nav["lake"]) >= 8]
    if ratios_ref:
        bar["median_ratio_vs_m10"] = [
            float(np.median(ratios_ref)),
            float(np.median(ratios_ref)) <= 1.0,
        ]
    doc = dict(
        arm=arm,
        pooled=summ,
        bar=bar,
        bar_met=bool(bar) and all(v[1] for v in bar.values()),
        wins_vs_rule=wins_rule,
        nav2=nav,
        runs=runs,
    )
    Path(out).write_text(json.dumps(doc, indent=1, default=float))
    print(
        arm,
        json.dumps(
            {"bar": bar, "bar_met": doc["bar_met"], "wins_vs_rule": wins_rule},
            default=float,
        ),
    )


def final11(out):
    """docs/ese3990/M11_results.json from the saved files under runs/ese3990/M11."""
    E = OUT / "eval"
    res = {
        a: json.loads((E / f"results_{a}.json").read_text())
        for a in ("m11_scratch", "m11_warm", "m10_ppo")
        if (E / f"results_{a}.json").exists()
    }
    eps9 = load_paths("fresh_paths")
    m9ref = collections.defaultdict(lambda: [0, 0])
    for f in sorted(E.glob("m9_ppo_s[0-9].json")):
        rr = json.loads(f.read_text())["splits"]["paths:fresh_paths"]["episodes"]
        for k, v in m10.m9_subsets(rr, eps9).items():
            m9ref[k][0] += v[0]
            m9ref[k][1] += v[1]
    rule = json.loads((E / "rule_fresh.json").read_text())["fresh_races"]["episodes"]
    pilots = {}
    for d in sorted((OUT / "train").glob("b_*_s10[0-2]")):
        rows = [json.loads(x) for x in (d / "log.jsonl").read_text().splitlines()]
        pilots[d.name] = [r["eval"].get("finished", 0) for r in rows]
    p4 = {}
    for f in sorted((OUT / "p4").glob("*.log")):
        p4[f.stem] = [
            x
            for x in f.read_text().splitlines()
            if x.startswith(f.stem.replace("_races", ""))
        ]
    doc = dict(
        label=(
            "M11 skill school (post-hoc, exploratory). Training on short blocks only;"
            " evaluation on composed tasks (M10 races with Rust endings; M9 paths with"
            " M9's Python stopgap). Block-panel-selected checkpoints. The bar is pooled"
            " over 10 seeds on the fresh sets."
        ),
        freeze="experiments/ese3990/configs/M11_freeze.json",
        arms={
            a: {
                k: v[k]
                for k in ("pooled", "bar", "bar_met", "wins_vs_rule", "nav2", "runs")
            }
            for a, v in res.items()
        },
        m9_ppo_fresh_paths=dict(m9ref),
        rule_sailor_fresh_races=dict(
            finished=[sum(r["outcome"] == "finished" for r in rule), len(rule)],
            capsized=sum(r["reason"] == "capsized" for r in rule),
        ),
        feasibility=json.loads((OUT / "feasibility.json").read_text())["summary"],
        pilots_block_panel=pilots,
        p4_logs=p4,
    )
    Path(out).write_text(json.dumps(doc, indent=1, default=float))
    print(out)


def main():
    cmd, rest = sys.argv[1], sys.argv[2:]
    if cmd == "evaluate9":
        import argparse

        p = argparse.ArgumentParser()
        p.add_argument("out")
        p.add_argument("run")
        p.add_argument("--paths", nargs="*", default=[])
        a = p.parse_args(rest)
        return evaluate9(a.out, a.run, a.paths)
    install()
    if cmd == "manifests":
        write_manifests()
    elif cmd == "warm":
        import shutil

        run = Path(rest[0])
        ck = m8.select(run)[0]
        shutil.copy(run / f"ckpt_{ck:09d}.npz", rest[1])
        print(rest[1], "from", run.name, "ckpt", ck)
    elif cmd == "train":
        import argparse

        p = argparse.ArgumentParser(add_help=False)
        p.add_argument("--noise-scale", type=float, default=1.0)
        p.add_argument("--p-strong", type=float, default=None)
        p.add_argument(
            "--p-obst", type=float, default=None, help="share of obstacle blocks"
        )
        a, other = p.parse_known_args(rest)

        class TunedGen(BlockGen):
            def __init__(self, *args, **kw):
                super().__init__(*args, **kw)
                self.noise_scale, self.p_strong = a.noise_scale, a.p_strong
                if a.p_obst is not None:  # rescale the other kinds to fill the rest
                    rest_w = 1.0 - MIX["obstacle"]
                    self.mix = {
                        k: (
                            a.p_obst if k == "obstacle" else v * (1 - a.p_obst) / rest_w
                        )
                        for k, v in MIX.items()
                    }

        m8.LegGen = TunedGen
        name = other[0]
        seed = other[other.index("--seed") + 1] if "--seed" in other else "0"
        m8.train(other)
        (OUT / "train" / f"{name}_s{seed}" / "m11.json").write_text(json.dumps(vars(a)))
    elif cmd == "evaluate":
        import argparse

        p = argparse.ArgumentParser()
        p.add_argument("out")
        p.add_argument("run")
        p.add_argument("--races", nargs="*", default=[])
        p.add_argument("--paths", nargs="*", default=[])
        p.add_argument("--ckpt", type=int)
        a = p.parse_args(rest)
        evaluate(a.out, a.run, a.races, a.paths, a.ckpt)
    elif cmd == "rule":
        rule(rest[0], rest[1:])
    elif cmd == "results":  # results OUT.json ARM [REF_ARM]
        results11(rest[0], rest[1], rest[2] if len(rest) > 2 else "m10_ppo")
    elif cmd == "final":
        final11(rest[0])
    elif cmd == "report":
        m8.report(rest)
    else:
        raise SystemExit(__doc__)
    _ = collections


if __name__ == "__main__":
    main()
