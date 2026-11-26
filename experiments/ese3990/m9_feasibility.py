"""M9 no-learning feasibility: can the frozen M4U planner (H160_K32, search
seed 0) beat to windward in straight corridors narrower than any M8 training
width? Legs are M8 leg-frame legs (exact Rust Rect corridors), uniform wind.

RAYON_NUM_THREADS=3 python m9_feasibility.py OUT.json --jobs 8
"""

import argparse
import json
from concurrent.futures import ProcessPoolExecutor
from multiprocessing import get_context
from pathlib import Path

import m8_leg as m8
import numpy as np
from evaluate import run_episode
from mpc import CEMMPC, CEMConfig
from sailing import REPO, Condition

FREEZE = json.loads(
    (REPO / "experiments/ese3990/configs/M4U_mpc_freeze.json").read_text()
)


def legs():
    rng = np.random.default_rng(9201)
    out = []
    for W in (5.0, 7.5):
        for name, lo, hi in (("upwind", 0.0, 15.0), ("close", 15.0, 60.0)):
            for D in (30.0, 80.0):
                for k in range(3):
                    b = rng.uniform(lo, hi) * rng.choice([-1, 1])
                    out.append(
                        m8._leg(
                            f"feas-{W}-{name}-{int(D)}-{k}",
                            rng.uniform(4.5, 5.5),
                            b,
                            D,
                            W,
                            m8._start(rng),
                        )
                    )
    return out


def one(leg):
    task = m8.leg_task(leg)
    cond = Condition(leg.id, leg.wind_speed, leg.wind_from_deg, leg.heading_deg)
    ep = run_episode(task, cond, CEMMPC(0, CEMConfig(**FREEZE["config"])), 0, False)
    return dict(
        id=leg.id,
        W=leg.W,
        bin=leg.bin,
        D=leg.D,
        outcome=ep["outcome"],
        reason=ep["reason"],
        t=ep["finish_time_s"],
        wall_s=ep["wall_s"],
    )


def main():
    p = argparse.ArgumentParser()
    p.add_argument("out")
    p.add_argument("--jobs", type=int, default=8)
    a = p.parse_args()
    with ProcessPoolExecutor(a.jobs, mp_context=get_context("spawn")) as ex:
        res = list(ex.map(one, legs()))
    summ = {}
    for r in res:
        k = f"{r['bin']}|{r['W']}"
        summ.setdefault(k, [0, 0])
        summ[k][0] += r["outcome"] == "finished"
        summ[k][1] += 1
    Path(a.out).write_text(json.dumps(dict(summary=summ, episodes=res), indent=1))
    print(summ)


if __name__ == "__main__":
    main()
