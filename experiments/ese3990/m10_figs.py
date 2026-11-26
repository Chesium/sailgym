"""M10 figures.

m10_figs.py tracks OUT.png HELDOUT.json SPLIT ID...   replayed race tracks
m10_figs.py paired OUT.png RESULTS.json ARM SPLIT     time vs RuleSailor
"""

import json
import sys
from dataclasses import replace
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
import numpy as np  # noqa: E402


def replay_xy(ep, actions, env_seed):
    import m10_race as m10

    vec = m10.RaceVec(1, legs=[replace(ep, wind_seed=env_seed)])
    alive, rates = np.ones(1, bool), np.zeros((1, 2))
    xy = [vec.world[0, :2].copy()]
    for a in actions:
        rates[0] = a
        _, _, code = vec.step(rates, alive)
        xy.append(vec.world[0, :2].copy())
        if code[0]:
            break
    return np.array(xy)


def draw_course(ax, ep):
    import m10_race as m10

    for x, y, side, r in ep.marks:
        c = "#c0392b" if side < 0 else "#27ae60"  # port red, starboard green
        ax.add_patch(plt.Circle((x, y), r, color=c, zorder=3))
    rp = ep.pts
    ax.plot(rp[:, 0], rp[:, 1], "k:", lw=0.7)
    f, n = np.array(ep.finish), m10.left(ep.leg_dirs[-1])
    g = np.array([f + m10.GATE_HALF * n, f - m10.GATE_HALF * n])
    ax.plot(g[:, 0], g[:, 1], "k-", lw=2)
    ax.plot(0, 0, "ks", ms=4)


def tracks(out, heldout_json, split, ids):
    import m10_race as m10

    m10.install()
    d = json.loads(Path(heldout_json).read_text())
    acts = np.load(Path(heldout_json).with_suffix(".npz"))
    eps = {e.id: e for e in m10.load_split10(split)}
    recs = {r["id"]: r for r in d["splits"][split]["episodes"]}
    n = len(ids)
    cols = min(n, 4)
    rows = (n + cols - 1) // cols
    fig, axes = plt.subplots(
        rows, cols, figsize=(4.4 * cols, 4.4 * rows), squeeze=False
    )
    for ax, i in zip(axes.ravel(), ids, strict=False):
        ep, r = eps[i], recs[i]
        xy = replay_xy(ep, acts[f"{split}/{i}"], r["env_seed"])
        draw_course(ax, ep)
        ok = r["outcome"] == "finished"
        ax.plot(xy[:, 0], xy[:, 1], "-", color="#1f5f99" if ok else "#8e44ad", lw=1.0)
        # wind arrow (blowing toward), at the course centre
        c = np.vstack([ep.nodes]).mean(0)
        w = np.radians(ep.wind_from_deg)
        L = 0.15 * np.ptp(ep.nodes, axis=0).max()
        ax.annotate(
            "",
            xy=c - L * np.array([np.sin(w), np.cos(w)]),
            xytext=c,
            arrowprops=dict(arrowstyle="->", color="0.4"),
        )
        ax.set_title(
            f"{i} {ep.kind}, {ep.wind_speed:.1f} m/s {ep.shift}\n"
            f"{r['reason'] or r['outcome']} {r['t']:.0f} s, fouls {r['fouls']}",
            fontsize=8,
        )
        ax.set_aspect("equal")
        ax.tick_params(labelsize=7)
    for ax in axes.ravel()[n:]:
        ax.axis("off")
    fig.suptitle(
        f"{d['run']} ckpt {d['ckpt']}, {split} (replayed; red port, green starboard)",
        fontsize=10,
    )
    fig.tight_layout()
    fig.savefig(out, dpi=110)
    print(out)


def paired_fig(out, heldout_files, rule_json, split):
    """Policy elapsed time against RuleSailor's (Either) on the same courses."""
    rule = {
        r["id"]: r for r in json.loads(Path(rule_json).read_text())[split]["episodes"]
    }
    fig, ax = plt.subplots(figsize=(5, 5))
    for f in heldout_files:
        d = json.loads(Path(f).read_text())
        for r in d["splits"][split]["episodes"]:
            q = rule[r["id"]]
            if r["outcome"] == "finished" and q["outcome"] == "finished":
                ax.plot(q["t"], r["t"], ".", color="#1f5f99", ms=3, alpha=0.5)
    lim = ax.get_xlim()[1]
    ax.plot([0, lim], [0, lim], "k--", lw=0.8)
    ax.set_xlabel("RuleSailor (Either) elapsed time, s")
    ax.set_ylabel("policy elapsed time, s")
    ax.set_title(f"{split}: courses both finished", fontsize=9)
    fig.tight_layout()
    fig.savefig(out, dpi=110)
    print(out)


if __name__ == "__main__":
    if sys.argv[1] == "tracks":
        tracks(sys.argv[2], sys.argv[3], sys.argv[4], sys.argv[5:])
    elif sys.argv[1] == "paired":  # paired OUT.png RULE.json SPLIT HELDOUT...
        paired_fig(sys.argv[2], sys.argv[5:], sys.argv[3], sys.argv[4])
