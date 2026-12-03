"""M11's Nav2 check: M10's adapter (M9's frozen worlds, race inputs read as
(0, 1, 0)) with outputs under runs/ese3990/M11/nav2[/WORLD]."""

import m9_nav2
import m10_nav2  # noqa: F401  (installs the M10-layout policy loader)

m9_nav2.DIR = (
    m9_nav2.REPO
    / "runs/ese3990/M11/nav2"
    / ("" if m9_nav2.WORLD_NAME == "lake" else m9_nav2.WORLD_NAME)
)

if __name__ == "__main__":
    m9_nav2.main()
