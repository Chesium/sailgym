"""M10 no-learning feasibility: does the model allow capsize-free sailing at
the top of M10's wind range? The frozen M4U planner (H160_K32, search seed 0)
and RuleSailor on open-water 100 m single legs (M8 leg frame, uniform wind)
at five bearings to the wind and 7.5, 9 and 10 m/s.

RAYON_NUM_THREADS=2 python m10_feasibility.py OUT.json --jobs 4
"""

import argparse
import json
from concurrent.futures import ProcessPoolExecutor
from multiprocessing import get_context
from pathlib import Path

import m8_leg as m8
import numpy as np
from baselines import RuleSailorController
from evaluate import run_episode
from mpc import CEMMPC, CEMConfig
from sailing import REPO, Condition

FREEZE = json.loads(
    (REPO / "experiments/ese3990/configs/M4U_mpc_freeze.json").read_text()
)
BEARINGS = (
    ("upwind", 10.0),
    ("close", 40.0),
    ("reach", 90.0),
    ("broad", 135.0),
    ("run", 175.0),
)


def legs():
    rng = np.random.default_rng(10201)
    out = []
    for ws in (7.5, 9.0, 10.0):
        for name, b in BEARINGS:
            for k in range(2):
                beta = b * rng.choice([-1, 1])
                out.append(
                    m8._leg(
                        f"feas-{ws}-{name}-{k}", ws, beta, 100.0, None, m8._start(rng)
                    )
                )
    return out


def one(job):
    leg, who = job
    task = m8.leg_task(leg)
    cond = Condition(leg.id, leg.wind_speed, leg.wind_from_deg, leg.heading_deg)
    ctl = (
        CEMMPC(0, CEMConfig(**FREEZE["config"]))
        if who == "planner"
        else RuleSailorController()
    )
    ep = run_episode(task, cond, ctl, 0, False)
    return dict(
        id=leg.id,
        who=who,
        wind=leg.wind_speed,
        bin=leg.bin,
        outcome=ep["outcome"],
        reason=ep["reason"],
        t=ep["finish_time_s"],
        peak_heel_deg=ep["peak_heel_deg"],
    )


def main():
    p = argparse.ArgumentParser()
    p.add_argument("out")
    p.add_argument("--jobs", type=int, default=4)
    a = p.parse_args()
    jobs = [(leg, who) for leg in legs() for who in ("rule", "planner")]
    with ProcessPoolExecutor(a.jobs, mp_context=get_context("spawn")) as ex:
        res = list(ex.map(one, jobs))
    summ = {}
    for r in res:
        k = f"{r['who']}|{r['wind']}|{r['bin']}"
        summ.setdefault(k, {"finished": 0, "capsized": 0, "n": 0})
        summ[k]["finished"] += r["outcome"] == "finished"
        summ[k]["capsized"] += r["reason"] == "capsized"
        summ[k]["n"] += 1
    Path(a.out).write_text(json.dumps(dict(summary=summ, episodes=res), indent=1))
    for k, v in summ.items():
        print(k, v)


if __name__ == "__main__":
    main()
