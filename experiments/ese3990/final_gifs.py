"""Animated figures (GIF) for the final presentation, from saved runs.

.venv/bin/python experiments/ese3990/final_gifs.py [fleet|bonus]...

fleet  PPO seed 0 at 10M on the 50 upwind test conditions (M6 tuning), slide 5.
bonus  Nav2 lake and channel worlds (M11 warm s0, logged trajectories) and four
       fresh race courses (M11 warm s0, replayed from stored actions; each replay
       must reproduce the stored final-state hash), the bonus slide.

Each GIF loops and gets a poster PNG, its last frame, for the Beamer deck.
Every panel runs on its own clock, scaled so that all panels finish together.
"""

import json
import shutil
import subprocess
import sys
import tempfile
from dataclasses import replace
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
import numpy as np  # noqa: E402
from matplotlib.patches import Circle, Polygon, Rectangle  # noqa: E402
from sailing import REPO  # noqa: E402

OUT = REPO / "docs/final-presentation/figs"
RUNS = REPO / "runs/ese3990"
GREEN, INK, INK2 = "#5FAE5F", "#2B3A45", "#52514e"  # deck colours: colPPO, hullline
LAND, SHORE = "#E6E9EC", "#B8C0C8"
# ILCA hull outline (web HULL_OUTLINE, as in main.tex), metres, x forward, y port
HULL = np.array(
    [
        (2.115, 0), (1.777, 0.247), (1.058, 0.521), (0.212, 0.658), (-0.635, 0.685),
        (-1.481, 0.617), (-2.115, 0.493), (-2.115, -0.493), (-1.481, -0.617),
        (-0.635, -0.685), (0.212, -0.658), (1.058, -0.521), (1.777, -0.247),
    ]
)  # fmt: skip
RACES = ["fresh_m11-027", "fresh_m11-051", "fresh_m11-093", "fresh_m11-121"]


def hull_xy(x, y, psi, scale=1.0):
    c, s = np.cos(psi), np.sin(psi)
    return HULL * scale @ np.array([[c, s], [-s, c]]) + (x, y)


class Panel:
    """One track (or several) on an axis: a trail and a hull per boat, played
    back on the panel's own clock (fraction 0..1 of its longest track)."""

    def __init__(self, ax, tracks, scale, lw=1.2, alpha=0.9):
        self.tracks, self.scale = tracks, scale
        n = max(len(t) for t in tracks)
        self.n = n
        self.lines = [
            ax.plot([], [], color=GREEN, lw=lw, alpha=alpha)[0] for _ in tracks
        ]
        self.hulls = [
            ax.add_patch(Polygon(HULL, fc="white", ec=INK, lw=0.6, zorder=5))
            for _ in tracks
        ]

    def show(self, frac):
        k = int(round(frac * (self.n - 1)))
        for t, line, hull in zip(self.tracks, self.lines, self.hulls, strict=True):
            j = min(k, len(t) - 1)
            line.set_data(t[: j + 1, 0], t[: j + 1, 1])
            hull.set_xy(hull_xy(*t[j], self.scale))


def write_gif(fig, panels, name, seconds, fps, hold_s=1.5, width=None):
    """Render frames, then let ffmpeg build a palette GIF that stores only the
    changed rectangle of each frame. The last frame is also the poster PNG."""
    n = int(seconds * fps)
    tmp = Path(tempfile.mkdtemp())
    try:
        for i in range(n):
            for p in panels:
                p.show(i / (n - 1))
            fig.savefig(tmp / f"f{i:04d}.png", facecolor="white")
        for i in range(n, n + int(hold_s * fps)):
            shutil.copy(tmp / f"f{n - 1:04d}.png", tmp / f"f{i:04d}.png")
        shutil.copy(tmp / f"f{n - 1:04d}.png", OUT / f"{name}_poster.png")
        scale = f"scale={width}:-2:flags=lanczos," if width else ""
        graph = (
            f"{scale}split[a][b];[a]palettegen=stats_mode=diff[p];"
            "[b][p]paletteuse=dither=none:diff_mode=rectangle"
        )
        subprocess.run(
            ["ffmpeg", "-v", "error", "-y", "-framerate", str(fps), "-i",
             str(tmp / "f%04d.png"), "-vf", graph, "-loop", "0",
             str(OUT / f"{name}.gif")],
            check=True,
        )  # fmt: skip
    finally:
        shutil.rmtree(tmp)
    size = (OUT / f"{name}.gif").stat().st_size / 1e6
    print(OUT / f"{name}.gif", f"{size:.1f} MB", OUT / f"{name}_poster.png")


# ---------------------------------------------------------------------------
# Slide 5: the PPO fleet on the upwind test set
# ---------------------------------------------------------------------------


def fleet_tracks():
    from m6_tune import FIXED, RS, Task, Vec, to_rates
    from m6_tune import OUT as M6
    from m6_tune_plot import load
    from sailing import features, load_manifest

    args, params, act, _ = load(M6 / "b9_tgt_k10_h256_s0", "10004660")
    task, conds = Task.load("U"), load_manifest("test")
    mean, std = np.asarray(FIXED["mean"]), np.asarray(FIXED["std"])
    cols = [RS["x"], RS["y"], RS["psi"]]
    vec = Vec(task, len(conds), 0, conds=conds)
    alive = np.ones(len(conds), bool)
    xs = [[r[cols].copy()] for r in vec.rs]
    out = [None] * len(conds)
    a, step = None, 0
    while alive.any():  # as m6_tune_plot.tracks, also keeping the heading
        if step % args["repeat"] == 0:
            o = (features(vec.rs, task.target) - mean) / std
            a = np.asarray(act(params, np.clip(o, -10, 10).astype(np.float32)))
        idx, _, code = vec.step(to_rates(a, vec.rs, task.decision_dt), alive)
        for i in idx:
            xs[i].append(vec.rs[i, cols].copy())
        for j in np.flatnonzero(code):
            alive[idx[j]] = False
            out[idx[j]] = vec.record(idx[j], code[j])["outcome"]
        step += 1
    assert out.count("finished") == 50, out  # the frozen test result
    return [np.asarray(x) for x in xs]


def fleet():
    tracks = fleet_tracks()
    fig, ax = plt.subplots(figsize=(4.0, 5.2), dpi=120)
    fig.patch.set_facecolor("white")
    for side in ("top", "right"):
        ax.spines[side].set_visible(False)
    for side in ("left", "bottom"):
        ax.spines[side].set_color(INK2)
    ax.tick_params(colors=INK2, labelsize=8)
    ax.plot([-5, 5], [40, 40], color="#0b0b0b", lw=3, solid_capstyle="round")
    ax.text(6, 40, "gate", color=INK2, fontsize=8, va="center")
    ax.plot(0, 0, "o", color="#0b0b0b", ms=4)
    ax.text(1.5, -2.5, "start", color=INK2, fontsize=8)
    ax.annotate("wind from north", (-6, 30), (-6, 36), color=INK2, fontsize=8,
                ha="center", arrowprops=dict(arrowstyle="->", color=INK2))  # fmt: skip
    ax.set_xlim(-7, 27)
    ax.set_ylim(-4, 43)
    ax.set_aspect("equal")
    ax.set_xlabel("x (m)", color=INK2, fontsize=8)
    ax.set_ylabel("y (m)", color=INK2, fontsize=8)
    fig.tight_layout()
    write_gif(fig, [Panel(ax, tracks, 0.6, lw=0.8, alpha=0.55)], "fleet", 8, 12)


# ---------------------------------------------------------------------------
# Bonus slide: Nav2 and race courses
# ---------------------------------------------------------------------------


def nav2_panel(ax, world_json, traj_json):
    w = json.loads(world_json.read_text())
    x0, y0, x1, y1 = w["lake"]
    water = w.get("water")
    ax.add_patch(Rectangle((x0, y0), x1 - x0, y1 - y0, fc=LAND if water else "white",
                           ec=SHORE, lw=0.8))  # fmt: skip
    if water:
        for bx0, by0, bx1, by1 in water["basins"]:
            ax.add_patch(
                Rectangle((bx0, by0), bx1 - bx0, by1 - by0, fc="white", ec="none")
            )
        for ch in water["channels"]:
            p, hw = np.asarray(ch["points"], float), ch["half_width"]
            for a, b in zip(p[:-1], p[1:], strict=True):
                d = (b - a) / np.linalg.norm(b - a) * hw
                nrm = np.array([-d[1], d[0]])
                ax.add_patch(
                    Polygon([a + nrm, b + nrm, b - nrm, a - nrm], fc="white", ec="none")
                )
            for q in p[1:-1]:
                ax.add_patch(Circle(q, hw, fc="white", ec="none"))
    for x, y, r in w["islands"]:
        ax.add_patch(Circle((x, y), r, fc=LAND, ec=SHORE, lw=0.8))
    log = np.asarray(json.loads(traj_json.read_text())["log"])  # t, x, y, yaw, sub-goal
    goals = np.asarray(w["goals"], float)
    # Goals are sent in order; one counts as reached when the boat first comes
    # within 5 m of it after the previous one (closest approaches: 0.6-3.9 m)
    reach, j = [], 0
    for g in goals:
        near = np.flatnonzero(np.linalg.norm(log[j:, 1:3] - g, axis=1) < 5.0)
        assert near.size, g  # the run reached 10/10
        j += max(int(near[0]), 1)
        reach.append(j)
    stars = ax.scatter(
        goals[:, 0], goals[:, 1], marker="*", s=110, c="#C0392B", zorder=6
    )
    ax.set_xlim(x0 - 5, x1 + 5)
    ax.set_ylim(y0 - 5, y1 + 5)
    return log[:, 1:4], np.asarray(reach), stars


class Nav2Panel(Panel):
    """A Nav2 run: each goal turns from red to green when it is reached."""

    def __init__(self, ax, track, reach, stars, scale):
        super().__init__(ax, [track], scale)
        self.reach, self.stars = reach, stars
        self.colours = np.tile(matplotlib.colors.to_rgba("#C0392B"), (len(reach), 1))

    def show(self, frac):
        super().show(frac)
        k = int(round(frac * (self.n - 1)))
        c = self.colours.copy()
        c[self.reach <= k] = matplotlib.colors.to_rgba("#27AE60")
        self.stars.set_facecolors(c)


def race_tracks():
    import m10_race as m10
    from m10_figs import draw_course
    from m11_blocks import load_races

    m10.install()
    rec = json.loads((RUNS / "M11/eval/m11_warm_s0.json").read_text())
    acts = np.load(RUNS / "M11/eval/m11_warm_s0.npz")
    recs = {r["id"]: r for r in rec["splits"]["races:fresh_races"]["episodes"]}
    eps = {e.id: e for e in load_races("fresh_races")}
    out = []
    for i in RACES:
        ep, r = eps[i], recs[i]
        assert r["outcome"] == "finished", (i, r["outcome"])
        vec = m10.RaceVec(1, legs=[replace(ep, wind_seed=r["env_seed"])], record=True)
        alive, rates = np.ones(1, bool), np.zeros((1, 2))
        xy = [vec.world[0, :3].copy()]  # x, y, psi
        for a in acts[f"races:fresh_races/{i}"]:
            rates[0] = a
            _, _, code = vec.step(rates, alive)
            xy.append(vec.world[0, :3].copy())
            if code[0]:
                break
        assert vec.sha[0].hexdigest() == r["state_sha256"], i  # exact replay
        out.append((ep, np.asarray(xy)))
    return out, draw_course


def bonus():
    fig = plt.figure(figsize=(16, 9), dpi=100)
    fig.patch.set_facecolor("white")
    gs = fig.add_gridspec(2, 4, height_ratios=[1.25, 1], left=0.01, right=0.99,
                          bottom=0.02, top=0.98, wspace=0.04, hspace=0.06)  # fmt: skip
    panels = []
    nav = RUNS / "M11/nav2"
    cfg = REPO / "experiments/ese3990/configs"
    for spec, world, traj in (
        (gs[0, :2], "M9_nav2_world.json", "final_m11_warm_s0_trajectory.json"),
        (gs[0, 2:], "M9_nav2_world_channels.json",
         "channels/final_m11_warm_s0_trajectory.json"),
    ):  # fmt: skip
        ax = fig.add_subplot(spec)
        track, reach, stars = nav2_panel(ax, cfg / world, nav / traj)
        panels.append(Nav2Panel(ax, track, reach, stars, scale=7.0))
    races, draw_course = race_tracks()
    for k, (ep, xy) in enumerate(races):
        ax = fig.add_subplot(gs[1, k])
        draw_course(ax, ep)
        lo, hi = (
            np.minimum(xy[:, :2].min(0), ep.nodes.min(0)),
            np.maximum(xy[:, :2].max(0), ep.nodes.max(0)),
        )
        pad = 0.06 * (hi - lo).max()
        ax.set_xlim(lo[0] - pad, hi[0] + pad)
        ax.set_ylim(lo[1] - pad, hi[1] + pad)
        panels.append(Panel(ax, [xy], scale=0.05 * (hi - lo).max() / 4.23))
    for ax in fig.axes:
        ax.set_aspect("equal")
        ax.axis("off")
    write_gif(fig, panels, "bonus", 14, 10, width=1600)


if __name__ == "__main__":
    jobs = {"fleet": fleet, "bonus": bonus}
    for name in sys.argv[1:] or jobs:
        jobs[name]()
