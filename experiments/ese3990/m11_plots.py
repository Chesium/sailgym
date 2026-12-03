"""M11 result plots (static PNGs for the report), from the saved run files.

  m11_plots.py OUTDIR

Same palette and conventions as m10_plots (validated categorical slots in
fixed order; value labels on every bar).
"""

import glob
import json
import sys
from pathlib import Path

import m10_plots as p10
import matplotlib.pyplot as plt
import numpy as np

R = p10.R
S, SURF, INK2 = p10.S, p10.SURF, p10.INK2
E = R / "M11/eval"
ARMS = (
    ("m11_scratch", "M11 from scratch"),
    ("m11_warm", "M11 warm (from M10)"),
    ("m10_ppo", "M10 main arm"),
)
LIFTED = (
    6,
    8,
)  # the from-scratch seeds that lifted off; the other eight finish nothing
SCRATCH_LAB = "M11 from scratch, s6 + s8 (the 2 of 10 that lift off)"


def eps(arm, key, seeds=None):
    out = []
    for f in sorted(glob.glob(str(E / f"{arm}_s?.json"))):
        if seeds is not None and int(Path(f).stem.rsplit("_s", 1)[1]) not in seeds:
            continue
        d = json.loads(Path(f).read_text())
        if key in d["splits"]:
            out += d["splits"][key]["episodes"]
    return out


def rule_eps():
    return json.loads((E / "rule_fresh.json").read_text())["fresh_races"]["episodes"]


def wind(out):
    data = {
        a: eps(a, "races:fresh_races", LIFTED if a == "m11_scratch" else None)
        for a, _ in ARMS
    }
    data["rule"] = rule_eps()
    arms = (("m11_scratch", SCRATCH_LAB), *ARMS[1:], ("rule", "RuleSailor (Either)"))
    fig, axes = plt.subplots(1, 2, figsize=(10.4, 3.7))
    x, w = np.arange(3), 0.2
    for ax, (pred, title) in zip(
        axes,
        (
            (lambda r: r["outcome"] == "finished", "Courses finished"),
            (lambda r: r["reason"] == "capsized", "Capsized"),
        ),
        strict=True,
    ):
        for j, (a, lab) in enumerate(arms):
            v = [
                p10.frac([r for r in data[a] if r["band"] == b], pred)
                for b in p10.BANDS
            ]
            bars = ax.bar(
                x + (j - 1.5) * w,
                v,
                w,
                color=S[j],
                edgecolor=SURF,
                linewidth=2,
                label=lab,
            )
            p10.label_bars(ax, bars)
        ax.set_xticks(x, [f"{b} m/s" for b in p10.BANDS])
        ax.set_ylim(0, 105)
        ax.set_ylabel("% of fresh race courses")
        ax.set_title(title, loc="left")
    axes[1].axhline(5, color=INK2, lw=1, ls="--")
    axes[1].text(-0.45, 14, "bar at 7–10 m/s: ≤ 5% (dashed)", fontsize=7.5, color=INK2)
    fig.legend(
        *axes[0].get_legend_handles_labels(),
        loc="upper right",
        ncol=2,
        fontsize=8,
        bbox_to_anchor=(0.99, 1.0),
    )
    fig.suptitle(
        "M11 fresh race set by wind band",
        x=0.01,
        ha="left",
        fontsize=11,
        fontweight="bold",
    )
    fig.text(
        0.01,
        0.005,
        "M11 warm and M10: 10 seeds × 144 fresh courses (seed 11109); from scratch:"
        " the "
        "2 seeds that lift off; RuleSailor: one run, same courses and reset seeds.",
        fontsize=7.5,
        color=INK2,
    )
    fig.tight_layout(rect=(0, 0.03, 1, 0.88))
    fig.savefig(out / "M11_fig_wind.png", dpi=140)


def paths(out):
    keys = (
        ("m8_like", "M8-like"),
        ("all", "all items"),
        ("obstacles", "obstacles"),
        ("paths", "paths"),
    )
    arms = (("m11_scratch", SCRATCH_LAB), *ARMS[1:], ("m9_ppo", "M9 main arm"))
    import m10_race as m10
    import m11_blocks as m11

    eps9 = m11.load_paths("fresh_paths")
    fig, ax = plt.subplots(figsize=(9.6, 3.6))
    x, w = np.arange(len(keys)), 0.2
    for j, (a, lab) in enumerate(arms):
        rr = eps(a, "paths:fresh_paths", LIFTED if a == "m11_scratch" else None)
        sub = m10.m9_subsets(rr, eps9)
        v = [100 * sub[k][0] / max(sub[k][1], 1) for k, _ in keys]
        bars = ax.bar(
            x + (j - 1.5) * w, v, w, color=S[j], edgecolor=SURF, linewidth=2, label=lab
        )
        p10.label_bars(ax, bars)
    ax.axhline(85, color=INK2, lw=1, ls="--")
    ax.text(3.45, 86.5, "bar: M8-like ≥ 85%", ha="right", fontsize=7.5, color=INK2)
    ax.axhline(60, color=INK2, lw=1, ls=":")
    ax.text(2.6, 61.5, "bar: obstacles ≥ 60%", fontsize=7.5, color=INK2)
    ax.set_xticks(x, [lab for _, lab in keys])
    ax.set_ylim(0, 105)
    ax.set_ylabel("% finished, M11 fresh path set")
    ax.legend(fontsize=7.5, loc="upper right", ncol=2, bbox_to_anchor=(1.0, 1.32))
    ax.set_title(
        "Navigation tasks (M9's generator, fresh seed 11110)", loc="left", pad=48
    )
    fig.tight_layout()
    fig.savefig(out / "M11_fig_paths.png", dpi=140)


def scorecard(out):
    """Each bar item: both arms' values against the threshold."""
    rows = []
    for arm, lab in ARMS[:2]:
        f = E / f"results_{arm}.json"
        if f.exists():
            rows.append((lab, json.loads(f.read_text())["bar"]))
    items = (
        ("capsized_7_10", "capsized at 7–10 m/s", "≤ 5%", lambda v: 100 * v[0] / v[1]),
        (
            "fouls_per_rounding",
            "fouls per rounding",
            "≤ 5%",
            lambda v: 100 * v[0] / v[1],
        ),
        (
            "races_finished",
            "race courses finished",
            "≥ 85%",
            lambda v: 100 * v[0] / v[1],
        ),
        ("m8_like", "M9 M8-like slice", "≥ 85%", lambda v: 100 * v[0] / v[1]),
        ("obstacles", "M9 obstacle items", "≥ 60%", lambda v: 100 * v[0] / v[1]),
        (
            "nav2_lake",
            "Nav2 lake seeds ≥ 9/10",
            "≥ 8 seeds",
            lambda v: sum(x >= 9 for x in v),
        ),
        ("median_ratio_vs_m10", "time vs M10 (median)", "≤ 1.0", lambda v: v),
    )
    fig, axes = plt.subplots(1, len(items), figsize=(13, 3.0))
    for ax, (key, title, thr, fn) in zip(axes, items, strict=True):
        vals, cols, ok = [], [], []
        for j, (_, bar) in enumerate(rows):
            if key in bar:
                vals.append(fn(bar[key][0]))
                ok.append(bar[key][1])
                cols.append(S[j])
        bars = ax.bar(
            range(len(vals)), vals, 0.6, color=cols, edgecolor=SURF, linewidth=2
        )
        for b, v, k in zip(bars, vals, ok, strict=True):
            ax.annotate(
                f"{v:.2f}"
                if key.startswith("median")
                else f"{v:.0f}" + ("" if key == "nav2_lake" else "%"),
                (b.get_x() + b.get_width() / 2, b.get_height()),
                xytext=(0, 2),
                textcoords="offset points",
                ha="center",
                fontsize=7.5,
                color=INK2,
            )
            ax.annotate(
                "met" if k else "missed",
                (b.get_x() + b.get_width() / 2, 0),
                xytext=(0, -14),
                textcoords="offset points",
                ha="center",
                fontsize=7.5,
                color="#006300" if k else "#d03b3b",
            )
        ax.set_xticks([])
        ax.set_title(f"{title}\nbar {thr}", fontsize=8, loc="left")
        ax.set_ylim(0, max(vals + [1]) * 1.25)
    handles = [plt.Rectangle((0, 0), 1, 1, color=S[j]) for j in range(len(rows))]
    fig.legend(handles, [lab for lab, _ in rows], loc="upper right", ncol=2, fontsize=8)
    fig.suptitle(
        "M11 bar on the fresh sets (status words carry met/missed; colour is the arm)",
        x=0.01,
        ha="left",
        fontsize=11,
        fontweight="bold",
    )
    fig.tight_layout(rect=(0, 0.04, 1, 0.9))
    fig.savefig(out / "M11_fig_scorecard.png", dpi=140)


def training(out):
    fig, axes = plt.subplots(1, 2, figsize=(10.4, 3.4), sharey=True)
    for ax, (pat, title) in zip(
        axes,
        (
            ("m11_scratch_s?", "From scratch (10 × 100M)"),
            ("m11_warm_s?", "Warm from M10 (10 × 40M)"),
        ),
        strict=True,
    ):
        for d in sorted(glob.glob(str(R / "M11/train" / pat))):
            rows = [
                json.loads(x) for x in Path(d, "log.jsonl").read_text().splitlines()
            ]
            x = np.array([r["decisions"] for r in rows]) / 1e6
            y = [r["eval"].get("finished", 0) for r in rows]
            ax.plot(x, y, color=S[0] if "scratch" in pat else S[1], lw=1.2, alpha=0.75)
        ax.set_title(title, loc="left")
        ax.set_xlabel("training decisions (millions)")
        ax.set_ylim(0, 60)
    axes[0].set_ylabel("block panel finishes (/60), one line per seed")
    fig.suptitle(
        "M11 training on blocks", x=0.01, ha="left", fontsize=11, fontweight="bold"
    )
    fig.tight_layout(rect=(0, 0, 1, 0.92))
    fig.savefig(out / "M11_fig_training.png", dpi=140)


def nav2(out):
    def get(base, arm, world):
        d = R / base / "nav2" / ("" if world == "lake" else world)
        return [
            json.loads((d / f"final_{arm}_s{s}.json").read_text())["reached"]
            for s in range(10)
        ]

    arms = (
        ("M11", "m11_scratch", "M11 from scratch"),
        ("M11", "m11_warm", "M11 warm"),
        ("M10", "m10_ppo", "M10 main arm"),
    )
    fig, axes = plt.subplots(1, 2, figsize=(10.4, 3.3), sharey=True)
    for ax, world in zip(axes, ("lake", "channels"), strict=True):
        for j, (base, arm, lab) in enumerate(arms):
            try:
                v = get(base, arm, world)
            except FileNotFoundError:
                continue
            ax.plot(
                np.arange(10) + (j - 1) * 0.2,
                v,
                "o",
                color=S[j],
                ms=7,
                mec=SURF,
                mew=1.5,
                ls="none",
                label=f"{lab} ({sum(v)}/100)",
            )
        ax.axhline(9, color=INK2, lw=1, ls="--")
        ax.set_xticks(range(10), [f"s{s}" for s in range(10)])
        ax.set_ylim(0, 10.6)
        ax.set_title(f"Nav2, {world}", loc="left")
        ax.legend(fontsize=7.5, loc="lower left")
    axes[0].set_ylabel("goals reached (/10)")
    fig.suptitle(
        "Nav2 software-in-the-loop on M9's frozen worlds",
        x=0.01,
        ha="left",
        fontsize=11,
        fontweight="bold",
    )
    fig.tight_layout(rect=(0, 0, 1, 0.92))
    fig.savefig(out / "M11_fig_nav2.png", dpi=140)


def seeds(out):
    """Fresh race finishes per seed: the from-scratch arm lifts off on 2/10 seeds."""
    arms = (
        ("m11_scratch", "M11 from scratch"),
        ("m11_warm", "M11 warm"),
        ("m10_ppo", "M10 main arm"),
    )
    fig, ax = plt.subplots(figsize=(9.6, 3.4))
    for j, (a, lab) in enumerate(arms):
        v = []
        for s in range(10):
            d = json.loads((E / f"{a}_s{s}.json").read_text())["splits"][
                "races:fresh_races"
            ]["episodes"]
            v.append(sum(r["outcome"] == "finished" for r in d))
        ax.plot(
            np.arange(10) + (j - 1) * 0.2,
            v,
            "o",
            color=S[j],
            ms=8,
            mec=SURF,
            mew=1.5,
            ls="none",
            label=f"{lab} ({sum(v)}/1440)",
        )
    ax.axhline(0.85 * 144, color=INK2, lw=1, ls="--")
    ax.text(9.5, 0.85 * 144 + 2, "85% of 144", ha="right", fontsize=7.5, color=INK2)
    ax.set_xticks(range(10), [f"s{s}" for s in range(10)])
    ax.set_ylim(0, 150)
    ax.set_ylabel("fresh race courses finished (/144)")
    ax.legend(fontsize=7.5, loc="center left", bbox_to_anchor=(0.0, 0.45))
    ax.set_title(
        "Per seed: from scratch is all-or-nothing; the two that lift off finish"
        " the most races",
        loc="left",
    )
    fig.tight_layout()
    fig.savefig(out / "M11_fig_seeds.png", dpi=140)


if __name__ == "__main__":
    o = Path(sys.argv[1])
    for f in (wind, paths, scorecard, training, nav2, seeds):
        f(o)
        print(f.__name__)
