"""M9 figures: Nav2 demo tracks.

m9_figs.py nav2 OUT.png [WORLD_DIR ...]   (WORLD_DIR: runs/ese3990/M9/nav2[/channels])
"""

import json
import os
import sys
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
import numpy as np  # noqa: E402

HERE = Path(__file__).resolve().parent


def nav2(out, results):
    """One panel per demo result JSON (its _trajectory.json sibling holds the track)."""
    import importlib

    fig, axes = plt.subplots(
        1, len(results), figsize=(7 * len(results), 4.6), squeeze=False
    )
    for ax, f in zip(axes[0], results, strict=True):
        f = Path(f)
        res = json.loads(f.read_text())
        os.environ["M9_NAV2_WORLD"] = res.get("world_name") or "lake"
        import m9_nav2

        n = importlib.reload(m9_nav2)
        w = json.loads(n.WORLD_JSON.read_text())
        x0, y0, x1, y1 = w["lake"]
        ext = (x0 - n.LAND, x1 + n.LAND, y0 - n.LAND, y1 + n.LAND)
        ax.imshow(
            n.grid(w), origin="lower", extent=ext, cmap="Blues", vmin=-0.6, vmax=1.4
        )
        traj = f.with_name(f.stem + "_trajectory.json")
        log = np.array(json.loads(traj.read_text())["log"])
        sc = ax.scatter(log[:, 1], log[:, 2], c=log[:, 0], s=1.5, cmap="viridis")
        g = np.array(w["goals"], float)
        ax.plot(g[:, 0], g[:, 1], "r*", ms=10)
        for i, q in enumerate(g):
            ax.annotate(
                str(i + 1),
                q,
                xytext=(4, 4),
                textcoords="offset points",
                color="darkred",
            )
        s = w["start"]
        ax.plot(s["x"], s["y"], "ks", ms=6)
        wd = w["wind"]
        pol = Path((res.get("policy") or "?").split()[0]).name
        ax.set_title(
            f"{w['label'].split(':')[0].split('(')[0].strip()} — {pol}\n"
            f"{res['reached']}/{res['n']} goals; "
            f"wind {wd['speed']} m/s from {wd['from_deg']:.0f}° (gusts)",
            fontsize=9,
        )
        ax.set_aspect("equal")
        fig.colorbar(sc, ax=ax, shrink=0.7, label="sim time (s)")
    fig.tight_layout()
    fig.savefig(out, dpi=110)
    print(out)


def replay_xy(ep, actions, env_seed):
    """World (x, y) after every decision, re-stepped from stored actions."""
    from dataclasses import replace

    import m9_path as m9

    vec = m9.PathVec(1, legs=[replace(ep, wind_seed=env_seed)])
    alive, rates, xy = np.ones(1, bool), np.zeros((1, 2)), [vec.world[0, :2].copy()]
    for a in actions:
        rates[0] = a
        _, _, code = vec.step(rates, alive)
        xy.append(vec.world[0, :2].copy())
        if code[0]:
            break
    return np.array(xy), vec


def draw_water(ax, ep, vec):
    """Corridor (sampled margin > 0) and obstacles around the path."""
    pts = ep.pts
    pad = 50.0 if ep.width is None else ep.width * 1.6 + 20.0
    lo, hi = pts.min(0) - pad, pts.max(0) + pad
    xs, ys = np.linspace(lo[0], hi[0], 300), np.linspace(lo[1], hi[1], 300)
    X, Y = np.meshgrid(xs, ys)
    P = np.stack([X.ravel(), Y.ravel()], -1)[None]
    m = vec.margin(np.array([0]), P)[0].reshape(X.shape)
    ax.contourf(X, Y, m > 0, levels=[-0.5, 0.5, 1.5], colors=["#d9d2c3", "#cfe3f3"])
    ax.plot(pts[:, 0], pts[:, 1], "k--", lw=0.8)
    sub, _ = ep.subgoals()
    ax.plot(sub[:, 0], sub[:, 1], "k.", ms=4)
    ax.set_xlim(lo[0], hi[0])
    ax.set_ylim(lo[1], hi[1])


def tracks(out, heldout_json, split, ids):
    import m9_path as m9

    m9.install()
    d = json.loads(Path(heldout_json).read_text())
    acts = np.load(Path(heldout_json).with_suffix(".npz"))
    eps = {e.id: e for e in m9.load_split(split)}
    recs = {r["id"]: r for r in d["splits"][split]["episodes"]}
    n = len(ids)
    cols = min(n, 4)
    rows = (n + cols - 1) // cols
    fig, axes = plt.subplots(
        rows, cols, figsize=(4.2 * cols, 4.2 * rows), squeeze=False
    )
    for ax, i in zip(axes.ravel(), ids, strict=False):
        ep, r = eps[i], recs[i]
        xy, vec = replay_xy(ep, acts[f"{split}/{i}"], r["env_seed"])
        draw_water(ax, ep, vec)
        ax.plot(
            xy[:, 0],
            xy[:, 1],
            "-",
            color="#c0392b" if r["outcome"] != "finished" else "#1f5f99",
            lw=1.2,
        )
        ax.plot(0, 0, "ks", ms=4)
        w = "open" if ep.width is None else f"W {ep.width:.0f} m"
        ax.set_title(
            f"{i} {ep.kind} {w}, {len(ep.obstacles)} obst\n"
            f"wind {ep.wind_speed:.1f} m/s from "
            f"{ep.wind_from_deg:.0f}°: {r['reason'] or r['outcome']} {r['t']:.0f} s",
            fontsize=8,
        )
        ax.set_aspect("equal")
        ax.tick_params(labelsize=7)
    for ax in axes.ravel()[n:]:
        ax.axis("off")
    fig.suptitle(
        f"{d['run']} ckpt {d['ckpt']}, {split} (replayed from stored actions)",
        fontsize=10,
    )
    fig.tight_layout()
    fig.savefig(out, dpi=110)
    print(out)


if __name__ == "__main__":
    if sys.argv[1] == "nav2":
        nav2(sys.argv[2], sys.argv[3:])
    elif sys.argv[1] == "tracks":  # tracks OUT.png HELDOUT.json SPLIT ID...
        tracks(sys.argv[2], sys.argv[3], sys.argv[4], sys.argv[5:])
