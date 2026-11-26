"""M10's Nav2 regression check: M9's frozen Nav2 demo worlds, unchanged,
driven by an M10 policy. M10 policies take three race inputs after M9's
row; on a Nav2 path there is no mark to round, so they read (0, 1, 0): no side,
no turn (the values M10 training shows on a finish leg). Outputs go to
runs/ese3990/M10/nav2[/WORLD].

  m10_nav2.py world | sim RUN [--ckpt N] | goals OUT.json   (as m9_nav2.py)
"""

from pathlib import Path

import m9_nav2
import numpy as np

EXTRAS = np.array([0.0, 1.0, 0.0])


def load_act(run, ckpt=None):
    import m8_leg as m8
    import m10_race as m10

    m10.install()
    run = Path(run)
    ck = m8.select(run)[0] if ckpt is None else ckpt
    act, a = m8.load_policy(run, ck)

    def act9(rows):
        rows = np.asarray(rows)
        ext = np.broadcast_to(EXTRAS, rows.shape[:-1] + (3,))
        return act(np.concatenate([rows, ext], -1))

    return act9, a.get("repeat", 10), ck


m9_nav2.load_act = load_act
m9_nav2.DIR = (
    m9_nav2.REPO
    / "runs/ese3990/M10/nav2"
    / ("" if m9_nav2.WORLD_NAME == "lake" else m9_nav2.WORLD_NAME)
)

if __name__ == "__main__":
    m9_nav2.main()
