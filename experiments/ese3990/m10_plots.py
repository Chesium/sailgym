"""M10 result plots (static PNGs for the report), from the saved run files.

  m10_plots.py OUTDIR

Palette: the dataviz reference categorical slots in fixed order (validated
light-mode: adjacent and, for the three-arm charts, all-pairs). Slots below
3:1 contrast carry direct value labels.
"""

import collections
import glob
import json
import sys
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
import numpy as np  # noqa: E402

R = Path(__file__).resolve().parents[2] / "runs/ese3990"
SURF, INK, INK2, GRID = "#fcfcfb", "#0b0b0b", "#52514e", "#e4e3df"
S = ["#2a78d6", "#eb6834", "#1baf7a", "#eda100", "#e87ba4", "#008300"]
ARMS = (
    ("m10_ppo", "M10 (trained)"),
    ("z_m9_zeroshot", "M9 zero-shot"),
    ("rule", "RuleSailor (Either)"),
)
BANDS = ("3-5", "5-7", "7-10")
KINDS = ("wl", "triangle", "trapezoid", "random")
KLAB = {
    "wl": "windward–\nleeward",
    "triangle": "triangle",
    "trapezoid": "trapezoid",
    "random": "random",
}

plt.rcParams.update(
    {
        "figure.facecolor": SURF,
        "axes.facecolor": SURF,
        "savefig.facecolor": SURF,
        "axes.edgecolor": GRID,
        "axes.labelcolor": INK2,
        "xtick.color": INK2,
        "ytick.color": INK2,
        "text.color": INK,
        "font.size": 9,
        "axes.titlesize": 10,
        "axes.titleweight": "bold",
        "axes.spines.top": False,
        "axes.spines.right": False,
        "axes.grid": True,
        "grid.color": GRID,
        "grid.linewidth": 0.6,
        "axes.axisbelow": True,
        "legend.frameon": False,
    }
)


def fresh(arm):
    if arm == "rule":
        return json.loads((R / "M10/rule_either_fresh.json").read_text())["fresh"][
            "episodes"
        ]
    out = []
    for f in sorted(glob.glob(str(R / f"M10/heldout/fresh/{arm}_s?.json"))):
        out += json.loads(Path(f).read_text())["splits"]["fresh"]["episodes"]
    return out


def frac(rr, pred):
    return 100.0 * sum(map(pred, rr)) / max(len(rr), 1)


def label_bars(ax, bars, fmt="{:.0f}%"):
    for b in bars:
        h = b.get_height()
        ax.annotate(
            fmt.format(h),
            (b.get_x() + b.get_width() / 2, h),
            xytext=(0, 2),
            textcoords="offset points",
            ha="center",
            va="bottom",
            fontsize=7.5,
            color=INK2,
        )


def wind(out):
    """Finish and capsize rates by wind band, three arms (fresh)."""
    data = {a: fresh(a) for a, _ in ARMS}
    fig, axes = plt.subplots(1, 2, figsize=(9.6, 3.6))
    x, w = np.arange(len(BANDS)), 0.26
    for ax, (pred, title) in zip(
        axes,
        (
            (lambda r: r["outcome"] == "finished", "Courses finished"),
            (lambda r: r["reason"] == "capsized", "Capsized"),
        ),
        strict=True,
    ):
        for j, (a, lab) in enumerate(ARMS):
            v = [frac([r for r in data[a] if r["band"] == b], pred) for b in BANDS]
            bars = ax.bar(
                x + (j - 1) * w,
                v,
                w,
                color=S[j],
                edgecolor=SURF,
                linewidth=2,
                label=lab,
            )
            label_bars(ax, bars)
        ax.set_xticks(x, [f"{b} m/s" for b in BANDS])
        ax.set_ylim(0, 100)
        ax.set_ylabel("% of fresh courses")
        ax.set_title(title, loc="left")
    axes[0].legend(loc="upper right", fontsize=8)
    fig.suptitle(
        "Fresh set by wind band: strong wind is where the follower fails, by capsizing",
        x=0.01,
        ha="left",
        fontsize=11,
        fontweight="bold",
    )
    fig.text(
        0.01,
        0.005,
        "M10 and M9 zero-shot: 10 seeds × 144 courses; RuleSailor: one run × 144 "
        "(same courses and reset seeds, Rounding::Either).",
        fontsize=7.5,
        color=INK2,
    )
    fig.tight_layout(rect=(0, 0.03, 1, 0.95))
    fig.savefig(out / "M10_fig_wind.png", dpi=140)


ENDS = (
    ("clean finish", lambda r: r["outcome"] == "finished" and r["fouls"] == 0),
    ("finish with foul", lambda r: r["outcome"] == "finished" and r["fouls"] > 0),
    ("capsized", lambda r: r["reason"] == "capsized"),
    ("mark missed", lambda r: r["reason"] == "mark_missed"),
    ("timed out", lambda r: r["outcome"] == "truncated"),
    ("out of bounds", lambda r: r["reason"] == "out_of_bounds"),
)


def endings(out):
    """How every fresh course ended, per arm (100% stacked)."""
    fig, ax = plt.subplots(figsize=(9.6, 2.9))
    for i, (a, _) in enumerate(ARMS):
        rr, left = fresh(a), 0.0
        for k, (name, pred) in enumerate(ENDS):
            v = frac(rr, pred)
            ax.barh(
                i,
                v,
                left=left,
                color=S[k],
                edgecolor=SURF,
                linewidth=2,
                height=0.62,
                label=name if i == 0 else None,
            )
            if v >= 4:
                ax.text(
                    left + v / 2,
                    i,
                    f"{v:.0f}",
                    ha="center",
                    va="center",
                    fontsize=7.5,
                    color="white" if k in (0, 5) else INK,
                )
            left += v
    ax.set_yticks(range(len(ARMS)), [lab for _, lab in ARMS])
    ax.invert_yaxis()
    ax.set_xlim(0, 100)
    ax.set_xlabel("% of fresh courses")
    ax.grid(axis="y", visible=False)
    ax.legend(
        ncol=6,
        loc="lower left",
        bbox_to_anchor=(0, 1.0),
        fontsize=7.5,
        handlelength=1.2,
    )
    ax.set_title("How fresh courses end", loc="left", pad=22)
    fig.text(
        0.01,
        0.01,
        "RuleSailor finishes often but never without touching a mark; a foul (within "
        "radius + 1 m) is recorded, not an ending.",
        fontsize=7.5,
        color=INK2,
    )
    fig.tight_layout(rect=(0, 0.04, 1, 1))
    fig.savefig(out / "M10_fig_endings.png", dpi=140)


def cells(out):
    """Finish rate per course kind × wind band (sequential blue), M10 vs zero-shot."""
    from matplotlib.colors import LinearSegmentedColormap

    cmap = LinearSegmentedColormap.from_list(
        "blue", ["#eef4fc", "#86b6ef", "#2a78d6", "#104281"]
    )
    fig, axes = plt.subplots(1, 2, figsize=(9.6, 3.4))
    for ax, (a, lab) in zip(axes, ARMS[:2], strict=True):
        rr = fresh(a)
        M = np.array(
            [
                [
                    frac(
                        [r for r in rr if r["kind"] == k and r["band"] == b],
                        lambda r: r["outcome"] == "finished",
                    )
                    for b in BANDS
                ]
                for k in KINDS
            ]
        )
        im = ax.imshow(M, cmap=cmap, vmin=0, vmax=100, aspect="auto")
        for i in range(len(KINDS)):
            for j in range(len(BANDS)):
                ax.text(
                    j,
                    i,
                    f"{M[i, j]:.0f}%",
                    ha="center",
                    va="center",
                    fontsize=8.5,
                    color="white" if M[i, j] > 60 else INK,
                )
        ax.set_xticks(range(3), [f"{b} m/s" for b in BANDS])
        ax.set_yticks(range(4), [KLAB[k] for k in KINDS] if ax is axes[0] else [])
        ax.grid(False)
        ax.set_title(lab, loc="left")
        for s in ax.spines.values():
            s.set_visible(False)
    cb = fig.colorbar(im, ax=axes, shrink=0.85, pad=0.02)
    cb.set_label("% finished (fresh)", color=INK2)
    cb.outline.set_visible(False)
    fig.suptitle(
        "Finished by course kind and wind band (bar: ≥ 90% in every cell)",
        x=0.01,
        y=1.04,
        ha="left",
        fontsize=11,
        fontweight="bold",
    )
    fig.savefig(out / "M10_fig_cells.png", dpi=140, bbox_inches="tight")


def logs(pattern):
    runs = {}
    for d in sorted(glob.glob(str(R / "M10/train" / pattern))):
        rows = [json.loads(x) for x in (Path(d) / "log.jsonl").read_text().splitlines()]
        runs[Path(d).name] = rows
    return runs


def training(out):
    """Main runs: panel finishes, capsizes, foul rate over training (median, range)."""
    runs = logs("m10_ppo_s?")
    fig, axes = plt.subplots(1, 3, figsize=(11, 3.3))
    keys = (
        ("finished", "Panel finishes (/48)", 1.0),
        ("capsized_n", "Panel capsizes", 1.0),
        ("fouls", "Fouls per 100 roundings", None),
    )
    for ax, (key, title, _) in zip(axes, keys, strict=True):
        xs = None
        main = []
        for name, rows in runs.items():
            x = np.array([r["decisions"] for r in rows]) / 1e6
            if key == "fouls":
                y = np.array(
                    [100 * r["eval"]["fouls"] / r["eval"]["roundings"] for r in rows]
                )
            else:
                y = np.array([r["eval"].get(key, 0) for r in rows], float)
            if name.endswith("_s9"):
                ax.plot(
                    x,
                    y,
                    color=S[1],
                    lw=1.2,
                    ls="--",
                    label="seed 9 (M9's non-beating parent)",
                )
            else:
                main.append(y)
                xs = x
        Y = np.array(main)
        ax.fill_between(
            xs,
            Y.min(0),
            Y.max(0),
            color=S[0],
            alpha=0.15,
            lw=0,
            label="seeds 0–8, range",
        )
        ax.plot(xs, np.median(Y, 0), color=S[0], lw=2, label="seeds 0–8, median")
        ax.set_title(title, loc="left")
        ax.set_xlabel("training decisions (millions)")
        ax.set_ylim(bottom=0)
    axes[0].legend(fontsize=7.5, loc="center left", bbox_to_anchor=(0.0, 0.42))
    fig.suptitle(
        "Main runs (warm from M9, lr 3e-5, wind curriculum): little change on the"
        " panel",
        x=0.01,
        ha="left",
        fontsize=11,
        fontweight="bold",
    )
    fig.tight_layout(rect=(0, 0, 1, 0.93))
    fig.savefig(out / "M10_fig_training.png", dpi=140)


def pilots(out):
    """Pilot rounds: from scratch never lifts; warm arms by recipe (3-seed mean)."""
    fig, axes = plt.subplots(1, 2, figsize=(10, 3.4), sharey=True)
    r1 = (
        ("p_base_s10?", "from scratch: base"),
        ("p1_fixed_s10?", "from scratch: no curriculum"),
        ("p3_noinputs_s10?", "from scratch: no race inputs"),
        ("p4_gustonly_s10?", "from scratch: gusts only"),
        ("p5_course_s10?", "from scratch: course curriculum"),
        ("p2_warm_s10?", "warm from M9 (initial interface)"),
    )
    r2 = (
        ("w_base_s10?", "warm, lr 1e-4"),
        ("w_lr3e5_s10?", "warm, lr 3e-5 (chosen)"),
        ("w_fixed_s10?", "warm, no curriculum"),
    )
    for ax, arms, title in (
        (axes[0], r1, "Round 1: initial interface"),
        (axes[1], r2, "Round 2: re-anchoring + exit carrots"),
    ):
        scratch_done = False
        for j, (pat, lab) in enumerate(arms):
            runs = logs(pat)
            n = min(len(r) for r in runs.values())
            x = np.array([r["decisions"] for r in next(iter(runs.values()))[:n]]) / 1e6
            y = np.mean(
                [
                    [r["eval"].get("finished", 0) for r in rows[:n]]
                    for rows in runs.values()
                ],
                0,
            )
            if lab.startswith("from scratch"):
                if not scratch_done:
                    ax.plot(
                        x,
                        y,
                        color=S[1],
                        lw=2.5,
                        clip_on=False,
                        zorder=5,
                        label="from scratch (5 arms, 15 runs): all 0",
                    )
                    scratch_done = True
                else:
                    ax.plot(x, y, color=S[1], lw=2.5, clip_on=False, zorder=5)
            else:
                ax.plot(
                    x,
                    y,
                    color=S[0] if ax is axes[0] else S[j],
                    lw=2,
                    marker="o",
                    ms=4,
                    label=lab,
                )
        ax.set_title(title, loc="left")
        ax.set_xlabel("training decisions (millions)")
        ax.legend(fontsize=7.5, loc="lower right", bbox_to_anchor=(1.0, 0.08))
        ax.set_ylim(0, 48)
    axes[0].set_ylabel("panel finishes (/48), mean of 3 seeds")
    fig.suptitle(
        "Pilots: from scratch never lifts off; the warm arm needs the curriculum and"
        " a low lr",
        x=0.01,
        ha="left",
        fontsize=11,
        fontweight="bold",
    )
    fig.tight_layout(rect=(0, 0, 1, 0.93))
    fig.savefig(out / "M10_fig_pilots.png", dpi=140)


def interface(out):
    """Interface changes during round 1, panel (values from the run record, 04:30)."""
    steps = ("initial", "+ re-anchor\nat 50 m", "+ exit carrots,\nclearance 8 m")
    fin = {"M9 policy (step 0)": (29, 36, 39), "warm pilot, 12M": (32, 40, 40)}
    fouls = {"M9 policy (step 0)": (35, 45, 10), "warm pilot, 12M": (25, 33, 7)}
    fig, axes = plt.subplots(1, 2, figsize=(9.6, 3.3))
    x, w = np.arange(3), 0.36
    for ax, data, title in (
        (axes[0], fin, "Panel finishes (/48)"),
        (axes[1], fouls, "Fouls (/141 roundings)"),
    ):
        for j, (lab, v) in enumerate(data.items()):
            bars = ax.bar(
                x + (j - 0.5) * w,
                v,
                w,
                color=S[j],
                edgecolor=SURF,
                linewidth=2,
                label=lab,
            )
            label_bars(ax, bars, "{:.0f}")
        ax.set_xticks(x, steps)
        ax.set_title(title, loc="left")
    axes[0].set_ylim(0, 48)
    fig.legend(
        *axes[0].get_legend_handles_labels(),
        loc="upper right",
        ncol=2,
        fontsize=8,
        bbox_to_anchor=(0.99, 0.99),
    )
    fig.suptitle(
        "The follower interface did most of the work (task and endings unchanged)",
        x=0.01,
        ha="left",
        fontsize=11,
        fontweight="bold",
    )
    fig.tight_layout(rect=(0, 0, 1, 0.93))
    fig.savefig(out / "M10_fig_interface.png", dpi=140)


def paired(out):
    """Elapsed-time ratio on fresh courses both finished."""
    rule = {r["id"]: r for r in fresh("rule")}
    z = {}
    for f in sorted(glob.glob(str(R / "M10/heldout/fresh/z_m9_zeroshot_s?.json"))):
        d = json.loads(Path(f).read_text())
        z[d["run"].rsplit("_s", 1)[1]] = {
            r["id"]: r for r in d["splits"]["fresh"]["episodes"]
        }
    vs_rule, vs_z = [], []
    for f in sorted(glob.glob(str(R / "M10/heldout/fresh/m10_ppo_s?.json"))):
        d = json.loads(Path(f).read_text())
        seed = d["run"].rsplit("_s", 1)[1]
        for r in d["splits"]["fresh"]["episodes"]:
            if r["outcome"] != "finished":
                continue
            q = rule[r["id"]]
            if q["outcome"] == "finished":
                vs_rule.append(r["t"] / q["t"])
            q = z[seed][r["id"]]
            if q["outcome"] == "finished":
                vs_z.append(r["t"] / q["t"])
    fig, ax = plt.subplots(figsize=(8.4, 3.4))
    bins = np.logspace(np.log10(0.1), np.log10(4), 40)
    for j, (v, lab) in enumerate(
        ((vs_rule, "vs RuleSailor (Either)"), (vs_z, "vs M9 zero-shot (same seed)"))
    ):
        ax.hist(
            v,
            bins=bins,
            color=S[j],
            alpha=0.75,
            edgecolor=SURF,
            linewidth=0.8,
            label=f"{lab}: median {np.median(v):.2f} (n={len(v)})",
        )
    ax.axvline(1.0, color=INK2, lw=1, ls="--")
    ax.set_xscale("log")
    ax.set_xticks([0.125, 0.25, 0.5, 1, 2, 4], ["⅛×", "¼×", "½×", "1×", "2×", "4×"])
    ax.set_xlabel(
        "M10 elapsed time ÷ opponent's, courses both finished"
        " (log scale; < 1 = M10 faster)"
    )
    ax.set_ylabel("courses")
    ax.legend(fontsize=8, loc="upper left")
    ax.set_title(
        "Paired races on the fresh set: about twice as fast as RuleSailor, level"
        " with M9",
        loc="left",
    )
    fig.tight_layout()
    fig.savefig(out / "M10_fig_paired_ratio.png", dpi=140)


def regression(out):
    """Navigation kept? Nav2 goals per seed and M9's frozen test slices, M10 vs M9."""

    def nav(base, world, arm):
        d = R / base / "nav2" / ("" if world == "lake" else world)
        return [
            json.loads((d / f"final_{arm}_s{s}.json").read_text())["reached"]
            for s in range(10)
        ]

    res = json.loads((R.parents[1] / "docs/ese3990/M10_results.json").read_text())[
        "regress9"
    ]
    fig, axes = plt.subplots(
        1, 2, figsize=(10.4, 3.4), gridspec_kw={"width_ratios": [1.3, 1]}
    )
    ax = axes[0]
    for j, (base, arm, lab) in enumerate(
        (("M10", "m10_ppo", "M10"), ("M9", "m9_ppo", "M9"))
    ):
        for k, (world, mk) in enumerate((("lake", "o"), ("channels", "s"))):
            v = nav(base, world, arm)
            ax.plot(
                np.arange(10) + (k - 0.5) * 0.18,
                v,
                mk,
                color=S[j],
                ms=7,
                ls="none",
                mec=SURF,
                mew=1.5,
                label=f"{lab}, {world} ({sum(v)}/100)",
            )
    ax.axhline(9, color=INK2, lw=1, ls="--")
    ax.text(9.6, 9.15, "plan: ≥ 9 (seed 0)", ha="right", fontsize=7.5, color=INK2)
    ax.set_xticks(range(10), [f"s{s}" for s in range(10)])
    ax.set_ylim(0, 10.6)
    ax.set_ylabel("Nav2 goals reached (/10)")
    ax.set_title("Nav2 software-in-the-loop, M9's frozen worlds", loc="left")
    ax.legend(fontsize=7, loc="lower left", ncol=2)
    ax = axes[1]
    keys = (
        ("m8_like", "M8-like"),
        ("all", "all items"),
        ("obstacles", "obstacles"),
        ("paths", "paths"),
    )
    x, w = np.arange(len(keys)), 0.36
    for j, (k, lab) in enumerate((("arm", "M10"), ("m9_ppo", "M9"))):
        v = [100 * res[k][key][0] / res[k][key][1] for key, _ in keys]
        bars = ax.bar(
            x + (j - 0.5) * w, v, w, color=S[j], edgecolor=SURF, linewidth=2, label=lab
        )
        label_bars(ax, bars)
    ax.axhline(80, color=INK2, lw=1, ls="--")
    ax.text(3.45, 81.5, "plan: M8-like ≥ 80%", ha="right", fontsize=7.5, color=INK2)
    ax.set_xticks(x, [lab for _, lab in keys])
    ax.set_ylim(0, 100)
    ax.set_ylabel("% finished, M9 test split")
    ax.set_title("M9's frozen test split", loc="left")
    ax.legend(fontsize=7.5, loc="upper right", bbox_to_anchor=(1.0, 0.98), ncol=2)
    fig.suptitle(
        "Regression: race training narrowed M9's path following",
        x=0.01,
        ha="left",
        fontsize=11,
        fontweight="bold",
    )
    fig.tight_layout(rect=(0, 0, 1, 0.93))
    fig.savefig(out / "M10_fig_regression.png", dpi=140)


if __name__ == "__main__":
    out = Path(sys.argv[1])
    out.mkdir(parents=True, exist_ok=True)
    for f in (wind, endings, cells, training, pilots, interface, paired, regression):
        f(out)
        print(f.__name__)
    _ = collections
