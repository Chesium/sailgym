"""M11 no-learning feasibility: are the blocks sailable without capsizing at
9-10 m/s? The frozen planner (H160_K32) on 100 m corridor legs of half-width
10 m (exact Rust Rect, uniform wind; M10 covered open water), and RuleSailor
(Rounding::Either; it cannot round to a side) on rounding and two-mark blocks.

RAYON_NUM_THREADS=2 python m11_feasibility.py OUT.json --jobs 4
"""

import argparse
import json
from concurrent.futures import ProcessPoolExecutor
from multiprocessing import get_context
from pathlib import Path

import m8_leg as m8
import m10_feasibility as f10
import numpy as np


def corridor_legs():
    rng = np.random.default_rng(11201)
    return [
        m8._leg(
            f"feas-{ws}-{name}-{k}",
            ws,
            b * rng.choice([-1, 1]),
            100.0,
            10.0,
            m8._start(rng),
        )
        for ws in (9.0, 10.0)
        for name, b in f10.BEARINGS
        for k in range(2)
    ]


def rule_blocks():
    import m10_race as m10
    import m11_blocks as m11

    m11.install()
    rng = np.random.default_rng(11202)
    eps = [
        m11.make_block(rng, f"rb-{ws}-{kind}-{k}", kind=kind, wind=ws, shift="gust")
        for ws in (9.0, 10.0)
        for kind in ("rounding", "short")
        for k in range(8)
    ]
    recs = m8.rule_run(m10.RaceVec(len(eps), legs=eps, either=True))
    out = {}
    for r in recs:
        k = f"rule|{r['wind']}|{r['kind']}"
        out.setdefault(k, {"finished": 0, "capsized": 0, "n": 0})
        out[k]["finished"] += r["outcome"] == "finished"
        out[k]["capsized"] += r["reason"] == "capsized"
        out[k]["n"] += 1
    return out, recs


def main():
    p = argparse.ArgumentParser()
    p.add_argument("out")
    p.add_argument("--jobs", type=int, default=4)
    a = p.parse_args()
    summ, rule_recs = rule_blocks()
    with ProcessPoolExecutor(a.jobs, mp_context=get_context("spawn")) as ex:
        res = list(ex.map(f10.one, [(leg, "planner") for leg in corridor_legs()]))
    for r in res:
        k = f"planner|W10|{r['wind']}|{r['bin']}"
        summ.setdefault(k, {"finished": 0, "capsized": 0, "n": 0})
        summ[k]["finished"] += r["outcome"] == "finished"
        summ[k]["capsized"] += r["reason"] == "capsized"
        summ[k]["n"] += 1
    Path(a.out).write_text(
        json.dumps(dict(summary=summ, planner=res, rule=rule_recs), indent=1)
    )
    for k, v in summ.items():
        print(k, v)


if __name__ == "__main__":
    main()
