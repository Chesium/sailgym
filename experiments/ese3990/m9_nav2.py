"""M9 Nav2 software-in-the-loop demo (plan §6 M9, "Nav2 interface").

A lake with islands is served as a static map by nav2_map_server. Nav2's
bt_navigator receives standard ``NavigateToPose`` goals. Its behaviour tree
asks planner_server (NavFn on a costmap with static and inflation layers) for a
path, then sends that path to the ``follow_path`` action, the interface
Nav2's controller_server provides. Here that action is served by this module's
sailing follower: the sailgym physics plus the frozen M9 policy, following the
Nav2 path one sub-goal at a time, with rays measured on the occupancy grid Nav2
serves.

The boat is one continuous episode across all goals. A goal succeeds when the
boat crosses the final gate (±5 m) of the path Nav2 planned. Grounding (the
true geometry, not the grid), capsize, a missed gate and the M9 time budget
fail it. After a failure the boat is put back, at rest, at the pose where that
goal started.

  m9_nav2.py world               write the frozen world, map, Nav2 params, BT
  m9_nav2.py sim RUN [--ckpt N]  the ROS 2 node: physics, TF, /odom, follow_path
  m9_nav2.py goals OUT.json      send the goals to bt_navigator, record outcomes
  runs/ese3990/M9/nav2/run_demo.sh RUN OUT.json   all of the above
"""

from __future__ import annotations

import dataclasses
import hashlib
import json
import math
import os
import sys
import threading
import time
from pathlib import Path

import numpy as np

HERE = Path(__file__).resolve().parent
REPO = HERE.parents[1]
WORLD_NAME = os.environ.get("M9_NAV2_WORLD", "lake")
_SUFFIX = "" if WORLD_NAME == "lake" else f"_{WORLD_NAME}"
WORLD_JSON = HERE / "configs" / f"M9_nav2_world{_SUFFIX}.json"
DIR = REPO / "runs/ese3990/M9/nav2" / ("" if WORLD_NAME == "lake" else WORLD_NAME)
RES = 0.5  # map resolution, m
LAND = 20.0  # land border drawn around the lake, m

WORLD = {
    "label": "M9 Nav2 SIL demo world (frozen before the demo runs)",
    "lake": [0.0, 0.0, 500.0, 360.0],  # x0 y0 x1 y1, m (map frame: x east, y north)
    "islands": [  # x, y, r (m)
        [120, 90, 30],
        [250, 60, 22],
        [380, 110, 35],
        [180, 200, 25],
        [300, 190, 18],
        [430, 250, 28],
        [90, 280, 30],
        [230, 300, 20],
        [340, 300, 15],
        [250, 130, 12],
    ],
    "wind": {"speed": 5.0, "from_deg": 20.0, "mode": "gust", "reset_seed": 9301},
    "noise": [1.0, 2.5, 5.0],  # sigma: position m, heading deg, wind direction deg
    "start": {"x": 30.0, "y": 30.0, "heading_deg": 45.0, "speed": 0.0},
    "goals": [
        [200, 140],
        [470, 40],
        [470, 330],
        [280, 240],
        [40, 340],
        [150, 20],
        [320, 340],
        [60, 170],
        [400, 190],
        [30, 30],
    ],
    "nav2": {
        "planner": "nav2_navfn_planner::NavfnPlanner",
        "robot_radius": 2.0,
        "inflation_radius": 15.0,
        "cost_scaling_factor": 0.3,
        "simplify_tolerance_m": 2.0,
    },
    "acceptance": ">= 9/10 goals reached",
}

# Exploratory stress world (not the plan's acceptance test): two basins joined
# by a 30 m wide channel with a northward middle reach; every hop crosses it.
WORLD_CHANNELS = {
    "label": "M9 Nav2 SIL stress world: two basins and a 30 m channel (exploratory)",
    "lake": [
        0.0,
        0.0,
        800.0,
        450.0,
    ],  # bounding box; water = basins + channels - islands
    "water": {
        "basins": [[0.0, 0.0, 300.0, 250.0], [500.0, 150.0, 800.0, 450.0]],
        "channels": [
            {
                "points": [[290, 200], [400, 180], [420, 310], [510, 320]],
                "half_width": 15.0,
            }
        ],
    },
    "islands": [[120, 150, 20], [220, 80, 18], [620, 250, 25], [720, 350, 18]],
    "wind": {"speed": 5.0, "from_deg": 20.0, "mode": "gust", "reset_seed": 9302},
    "noise": [1.0, 2.5, 5.0],
    "start": {"x": 30.0, "y": 30.0, "heading_deg": 45.0, "speed": 0.0},
    "goals": [
        [650, 330],
        [100, 60],
        [720, 420],
        [250, 40],
        [560, 200],
        [40, 220],
        [760, 180],
        [200, 200],
        [600, 400],
        [60, 40],
    ],
    "nav2": WORLD["nav2"],
    "acceptance": "exploratory; reported, no bar",
}
WORLDS = {"lake": WORLD, "channels": WORLD_CHANNELS}


# ---------------------------------------------------------------------------
# World files (no ROS needed)
# ---------------------------------------------------------------------------


def _seg_dist(P, pts):
    """Distance from points P (..., 2) to a polyline pts (K, 2)."""
    pts = np.asarray(pts, float)
    d = np.full(P.shape[:-1], np.inf)
    for a, b in zip(pts[:-1], pts[1:], strict=True):
        ab = b - a
        t = np.clip(((P - a) @ ab) / (ab @ ab), 0.0, 1.0)
        d = np.minimum(d, np.linalg.norm(P - a - t[..., None] * ab, axis=-1))
    return d


def _margin(w, P):
    """Distance-like margin to the true shore or an island (> 0 = in water)."""
    x, y = P[..., 0], P[..., 1]
    x0, y0, x1, y1 = w["lake"]
    m = np.minimum.reduce([x - x0, x1 - x, y - y0, y1 - y])
    if "water" in w:
        parts = [
            np.minimum.reduce([x - a, c - x, y - b, d - y])
            for a, b, c, d in w["water"]["basins"]
        ]
        parts += [
            ch["half_width"] - _seg_dist(P, ch["points"])
            for ch in w["water"]["channels"]
        ]
        m = np.minimum(m, np.maximum.reduce(parts))
    for cx, cy, r in w["islands"]:
        m = np.minimum(m, np.hypot(x - cx, y - cy) - r)
    return m


def true_margin(w, x, y):
    return float(_margin(w, np.array([x, y], float)))


def grid(w):
    """Occupancy (True = water) at RES, origin (x0 - LAND, y0 - LAND), row 0 = south."""
    x0, y0, x1, y1 = w["lake"]
    nx, ny = int((x1 - x0 + 2 * LAND) / RES), int((y1 - y0 + 2 * LAND) / RES)
    xs = x0 - LAND + (np.arange(nx) + 0.5) * RES
    ys = y0 - LAND + (np.arange(ny) + 0.5) * RES
    X, Y = np.meshgrid(xs, ys)
    return _margin(w, np.stack([X, Y], -1)) > 0


def write_world():
    if WORLD_JSON.exists():
        raise SystemExit(f"{WORLD_JSON} is frozen")
    w = WORLDS[WORLD_NAME]
    for g in w["goals"]:
        assert true_margin(w, *g) > w["nav2"]["inflation_radius"], g
    WORLD_JSON.write_text(json.dumps(w, indent=1))
    print(WORLD_JSON)


def write_nav2_files():
    w = json.loads(WORLD_JSON.read_text())
    DIR.mkdir(parents=True, exist_ok=True)
    water = grid(w)
    img = np.where(water, 254, 0).astype(np.uint8)[::-1]  # PGM row 0 = north
    h, wd = img.shape
    (DIR / "lake.pgm").write_bytes(f"P5\n{wd} {h}\n255\n".encode() + img.tobytes())
    x0, y0 = w["lake"][:2]
    (DIR / "lake.yaml").write_text(
        f"image: lake.pgm\nmode: trinary\nresolution: {RES}\n"
        f"origin: [{x0 - LAND}, {y0 - LAND}, 0.0]\nnegate: 0\n"
        "occupied_thresh: 0.65\nfree_thresh: 0.25\n"
    )
    n = w["nav2"]
    (DIR / "bt_plan_then_follow.xml").write_text(
        """<root BTCPP_format="4" main_tree_to_execute="MainTree">
  <BehaviorTree ID="MainTree">
    <Sequence name="PlanThenFollow">
      <ComputePathToPose goal="{goal}" path="{path}" planner_id="GridBased"
                         error_code_id="{compute_path_error_code}"/>
      <FollowPath path="{path}" controller_id="FollowPath"
                  error_code_id="{follow_path_error_code}"/>
    </Sequence>
  </BehaviorTree>
</root>
"""
    )
    (DIR / "nav2_params.yaml").write_text(
        f"""map_server:
  ros__parameters:
    yaml_filename: {DIR / "lake.yaml"}
planner_server:
  ros__parameters:
    expected_planner_frequency: 1.0
    planner_plugins: ["GridBased"]
    GridBased:
      plugin: "{n["planner"]}"
      tolerance: 2.0
      use_astar: false
      allow_unknown: false
global_costmap:
  global_costmap:
    ros__parameters:
      update_frequency: 1.0
      publish_frequency: 1.0
      global_frame: map
      robot_base_frame: base_link
      transform_tolerance: 1.0
      robot_radius: {n["robot_radius"]}
      resolution: {RES}
      track_unknown_space: true
      always_send_full_costmap: true
      plugins: ["static_layer", "inflation_layer"]
      static_layer:
        plugin: "nav2_costmap_2d::StaticLayer"
        map_subscribe_transient_local: true
      inflation_layer:
        plugin: "nav2_costmap_2d::InflationLayer"
        cost_scaling_factor: {n["cost_scaling_factor"]}
        inflation_radius: {n["inflation_radius"]}
bt_navigator:
  ros__parameters:
    global_frame: map
    robot_base_frame: base_link
    odom_topic: /odom
    transform_tolerance: 1.0
    bt_loop_duration: 10
    default_server_timeout: 1000
    navigators: ["navigate_to_pose"]
    navigate_to_pose:
      plugin: "nav2_bt_navigator::NavigateToPoseNavigator"
    default_nav_to_pose_bt_xml: {DIR / "bt_plan_then_follow.xml"}
    error_code_names: ["compute_path_error_code", "follow_path_error_code"]
lifecycle_manager:
  ros__parameters:
    autostart: true
    bond_timeout: 0.0
    node_names: ["map_server", "planner_server", "bt_navigator"]
"""
    )
    print(DIR)


def simplify(pts, tol):
    """Douglas-Peucker on an (N, 2) polyline."""
    if len(pts) < 3:
        return pts
    a, b = pts[0], pts[-1]
    d = b - a
    L = math.hypot(*d) or 1e-9
    dist = np.abs(d[0] * (pts[:, 1] - a[1]) - d[1] * (pts[:, 0] - a[0])) / L
    k = int(dist.argmax())
    if dist[k] <= tol:
        return np.array([a, b])
    return np.vstack([simplify(pts[: k + 1], tol)[:-1], simplify(pts[k:], tol)])


# ---------------------------------------------------------------------------
# The sailing follower (physics + policy), independent of ROS for testing
# ---------------------------------------------------------------------------


class Follower:
    """One continuous sailgym episode; ``follow(path)`` sails one Nav2 path."""

    def __init__(self, w, act, repeat, water=None):
        import m8_leg as m8
        import m9_path as m9

        self.m8, self.m9, self.w = m8, m9, w
        self.act, self.repeat = act, repeat
        self.water = grid(w) if water is None else water  # ray source: the served grid
        self.origin = np.array(w["lake"][:2]) - LAND
        self.rng = np.random.default_rng([w["wind"]["reset_seed"], 7])
        self.noise = np.zeros(4)
        self.buf = np.zeros(m9.NRS)
        self.sha = hashlib.sha256()
        self.log = []
        self.lock = threading.Lock()
        self.restarts = 0
        s = w["start"]
        self.restart(s["x"], s["y"], s["heading_deg"], s["speed"])

    def restart(self, x, y, heading_deg, speed):
        """A fresh Rust episode at a pose (start, or after a failed goal)."""
        from sailing import Condition, Task, TaskEnv, scenario_json

        import sailgym_core

        m8, w = self.m8, self.w
        doc = json.loads(
            scenario_json(
                Condition(
                    "nav2", w["wind"]["speed"], w["wind"]["from_deg"], heading_deg
                )
            )
        )
        doc["initial_state"].update(x=float(x), y=float(y), speed=float(speed))
        doc["wind"]["mode"] = w["wind"]["mode"]
        U, n = (
            m8.U,
            4 * 3600 * 20,
        )  # four hours of decisions; goals carry their own budgets

        class NavTask(Task):
            def spec(self, cond=None):
                return sailgym_core.Spec(
                    json.dumps(doc, sort_keys=True),
                    max_steps=self.max_steps,
                    autoreset="Disabled",
                    cadence=self.cadence,
                    bounds=self.bounds,
                    log_decisions=False,
                )

        t = dataclasses.replace(
            U,
            name="M9nav2",
            max_steps=n * U.cadence,
            budget_s=n * U.decision_dt,
            bounds=tuple(map(float, w["lake"])),
            route_json="",
        )
        task = NavTask(**{f.name: getattr(t, f.name) for f in dataclasses.fields(Task)})
        self.env = TaskEnv(task, None, w["wind"]["reset_seed"] + self.restarts)
        self.restarts += 1
        self.state = self.env.reset()
        self.o32 = np.empty(self.env.spec.obs_len, np.float32)
        self.f32 = np.empty_like(self.o32)

    def pose(self):
        from sailing import RS

        s = self.state
        return (
            float(s[RS["x"]]),
            float(s[RS["y"]]),
            float(s[RS["psi"]]),
            float(s[RS["u"]]),
        )

    def rays(self, pos, theta):
        m9 = self.m9
        ang = theta + np.radians(m9.RAY_DEG)
        r = np.arange(0.25, m9.RAY_MAX + 1e-9, 0.25)
        P = (
            pos[None, None]
            + np.stack([np.cos(ang), np.sin(ang)], -1)[:, None] * r[None, :, None]
        )
        ij = np.floor((P - self.origin) / RES).astype(int)
        ny, nx = self.water.shape
        ok = (
            (ij[..., 0] >= 0)
            & (ij[..., 0] < nx)
            & (ij[..., 1] >= 0)
            & (ij[..., 1] < ny)
        )
        wet = np.zeros(ok.shape, bool)
        wet[ok] = self.water[ij[ok][:, 1], ij[ok][:, 0]]
        first = np.where(wet.all(1), len(r), np.argmin(wet, 1))
        return np.where(
            first >= len(r),
            m9.RAY_MAX,
            np.where(first == 0, 0.0, r[np.maximum(first - 1, 0)]),
        )

    def view(self, sub, rem, k):
        """The policy's row for sub-goal k, from the noisy pose."""
        from sailing import RS

        m8, m9 = self.m8, self.m9
        b = self.state.copy()
        b[RS["x"]] += self.noise[0]
        b[RS["y"]] += self.noise[1]
        b[RS["psi"]] += self.noise[2]
        c, s = math.cos(self.noise[3]), math.sin(self.noise[3])
        wx, wy = b[RS["wind_x"]], b[RS["wind_y"]]
        b[RS["wind_x"]], b[RS["wind_y"]] = c * wx - s * wy, s * wx + c * wy
        a = sub[k - 1] if k else self.start_xy
        row = np.empty(m9.NA9)
        row[: m9.NRS] = m8.to_leg_frame(b, a, sub[k])
        row[m9.COL_D] = math.hypot(*(sub[k] - a))
        row[m9.COL_W] = np.inf
        row[m9.COL_REM] = rem[k]
        th = math.atan2(sub[k][1] - a[1], sub[k][0] - a[0])
        row[m9.COL_RAY :] = self.rays(np.array([b[RS["x"]], b[RS["y"]]]), th)
        return row

    def follow(self, path_xy, feedback=None, cancelled=lambda: False):
        """Sail an (N, 2) map-frame path. Returns (outcome, reason, info)."""
        from sailing import RS

        m8, m9, w = self.m8, self.m9, self.w
        x, y, psi, u = self.pose()
        self.start_xy = np.array([x, y])
        start_pose = (x, y, 90.0 - math.degrees(psi), 0.0)
        pts = simplify(np.asarray(path_xy, float), w["nav2"]["simplify_tolerance_m"])
        pts[0] = self.start_xy
        ep = m9.PathEp(
            id="nav2",
            points=tuple(map(tuple, pts[1:] - self.start_xy)),
            width=None,
            taper=0.0,
            offset=0.0,
            obstacles=(),
            wind_speed=0.0,
            wind_from_deg=0.0,
            heading_deg=0.0,
            speed=0.0,
            noise=(0.0, 0.0, 0.0),
            wind_seed=0,
        )
        rel, rem = ep.subgoals()
        sub = rel + self.start_xy
        budget = m8.budget_decisions(ep.length)
        k, a3, outcome, reason, rates = (
            0,
            np.array([0.0, 0.0, -1.0]),
            None,
            None,
            np.zeros((1, 2)),
        )
        t0, min_margin = float(self.state[RS["t"]]), np.inf
        for step in range(budget):
            if cancelled():
                outcome, reason = "cancelled", None
                break
            if step % self.repeat == 0:
                sp, sh, sw = w["noise"]
                g = self.rng
                self.noise[:] = (
                    g.normal(0, sp),
                    g.normal(0, sp),
                    math.radians(g.normal(0, sh)),
                    math.radians(g.normal(0, sw)),
                )
                row = self.view(sub, rem, k)[None]
                a = np.asarray(self.act(row))
                if feedback is not None:
                    feedback(
                        self,
                        float(
                            -m9.PathReward(m8.U).potential(self._true_row(sub, rem, k))
                            * 30
                        ),
                        u,
                    )
            # the target head reads the boat's own rudder and sheet (no sensor noise)
            rates[:] = m8.to_rates(
                a, self._true_row(sub, rem, k)[None], m8.U.decision_dt
            )
            a3[0], a3[1] = np.clip(rates[0], -1.0, 1.0)
            with self.lock:
                _, term, trunc, _, _, _ = self.env.raw.step(a3, self.o32, self.f32)
                self.env.raw.research_state(self.buf)
                self.state = self.buf.copy()
            self.sha.update(self.buf.tobytes())
            x, y, psi, u = self.pose()
            if step % self.repeat == 0:
                self.log.append((float(self.state[RS["t"]]), x, y, psi, k))
            if term or trunc:
                outcome, reason = self.env.outcome, self.env.raw.termination_reason
                break
            # sub-goal passage and the final gate, from the true state (as in PathVec)
            tr = self._true_row(sub, rem, k)
            while tr[RS["y"]] >= tr[m9.COL_D]:
                if k == len(sub) - 1:
                    outcome = (
                        "finished" if abs(tr[RS["x"]]) <= m9.GATE else "terminated"
                    )
                    reason = None if outcome == "finished" else "mark_missed"
                    break
                k += 1
                tr = self._true_row(sub, rem, k)
            if outcome:
                break
            mg = true_margin(w, x, y)
            min_margin = min(min_margin, mg)
            if mg <= 0:
                outcome, reason = "terminated", "grounded"
                break
        else:
            outcome, reason = "truncated", "goal_budget"
        info = dict(
            t=float(self.state[RS["t"]]) - t0,
            path_len=ep.length,
            subgoals=len(sub),
            subgoals_passed=k + (outcome == "finished"),
            min_margin=float(min_margin),
            vertices=len(pts),
            budget_s=budget * m8.U.decision_dt,
        )
        if outcome != "finished":
            self.restart(*start_pose)
        return outcome, reason, info

    def _true_row(self, sub, rem, k):
        m8, m9 = self.m8, self.m9
        a = sub[k - 1] if k else self.start_xy
        row = np.empty(m9.NA9)
        row[: m9.NRS] = m8.to_leg_frame(self.state, a, sub[k])
        row[m9.COL_D] = math.hypot(*(sub[k] - a))
        row[m9.COL_W], row[m9.COL_REM], row[m9.COL_RAY :] = np.inf, rem[k], 0.0
        return row


def load_act(run, ckpt=None):
    import m8_leg as m8
    import m9_path as m9

    m9.install()
    run = Path(run)
    ck = m8.select(run)[0] if ckpt is None else ckpt
    act, a = m8.load_policy(run, ck)
    return act, a.get("repeat", 10), ck


# ---------------------------------------------------------------------------
# ROS 2 nodes
# ---------------------------------------------------------------------------


def sim_node(run, ckpt=None):
    import rclpy
    from geometry_msgs.msg import TransformStamped
    from nav2_msgs.action import FollowPath
    from nav_msgs.msg import OccupancyGrid, Odometry
    from rclpy.action import ActionServer, CancelResponse
    from rclpy.executors import SingleThreadedExecutor
    from rclpy.node import Node
    from rclpy.qos import DurabilityPolicy, QoSProfile
    from tf2_ros import TransformBroadcaster

    w = json.loads(WORLD_JSON.read_text())
    act, repeat, ck = load_act(run, ckpt)

    class Sim(Node):
        def __init__(self):
            super().__init__("sailgym_follower")
            self.tf = TransformBroadcaster(self)
            self.odom = self.create_publisher(Odometry, "/odom", 10)
            self.fol = None
            qos = QoSProfile(depth=1, durability=DurabilityPolicy.TRANSIENT_LOCAL)
            self.create_subscription(OccupancyGrid, "/map", self.on_map, qos)
            self.create_timer(0.05, self.publish_pose)
            self.results = []
            ActionServer(
                self,
                FollowPath,
                "follow_path",
                execute_callback=self.execute,
                cancel_callback=lambda _: CancelResponse.ACCEPT,
            )
            self.get_logger().info(f"policy {run} ckpt {ck} repeat {repeat}")

        def on_map(self, msg):
            g = np.asarray(msg.data, np.int16).reshape(msg.info.height, msg.info.width)
            water = g == 0  # free cells; occupied (100) and unknown (-1) are not water
            assert abs(msg.info.resolution - RES) < 1e-6
            if self.fol is None:
                self.fol = Follower(w, act, repeat, water)
                self.get_logger().info(
                    f"map {g.shape}, water {water.mean():.3f}; boat ready"
                )

        def publish_pose(self):
            if self.fol is None:
                return
            with self.fol.lock:
                x, y, psi, u = self.fol.pose()
            now = self.get_clock().now().to_msg()
            t = TransformStamped()
            t.header.stamp, t.header.frame_id, t.child_frame_id = (
                now,
                "map",
                "base_link",
            )
            t.transform.translation.x, t.transform.translation.y = x, y
            t.transform.rotation.z, t.transform.rotation.w = (
                math.sin(psi / 2),
                math.cos(psi / 2),
            )
            self.tf.sendTransform(t)
            o = Odometry()
            o.header.stamp, o.header.frame_id, o.child_frame_id = (
                now,
                "map",
                "base_link",
            )
            o.pose.pose.position.x, o.pose.pose.position.y = x, y
            o.pose.pose.orientation = t.transform.rotation
            o.twist.twist.linear.x = u
            self.odom.publish(o)

        def execute(self, handle):
            while self.fol is None:
                time.sleep(0.1)
            path = np.array(
                [
                    (p.pose.position.x, p.pose.position.y)
                    for p in handle.request.path.poses
                ]
            )
            fb = FollowPath.Feedback()

            def feedback(f, dist, speed):
                fb.distance_to_goal, fb.speed = dist, speed
                handle.publish_feedback(fb)
                self.publish_pose()

            res = FollowPath.Result()
            if len(path) < 2:
                handle.abort()
                res.error_code = FollowPath.Result.INVALID_PATH
                return res
            oc, why, info = self.fol.follow(
                path, feedback, lambda: handle.is_cancel_requested
            )
            self.publish_pose()
            info.update(outcome=oc, reason=why, goal=path[-1].tolist())
            self.results.append(info)
            DIR.joinpath("follower_log.jsonl").open("a").write(json.dumps(info) + "\n")
            self.get_logger().info(f"follow_path: {oc} {why} {info}")
            if oc == "finished":
                handle.succeed()
            elif oc == "cancelled":
                handle.canceled()
            else:
                handle.abort()
                res.error_code = (
                    FollowPath.Result.CONTROLLER_TIMED_OUT
                    if oc == "truncated"
                    else FollowPath.Result.FAILED_TO_MAKE_PROGRESS
                )
                res.error_msg = f"{oc}:{why}"
            return res

    rclpy.init()
    node = Sim()
    ex = (
        SingleThreadedExecutor()
    )  # RawEnv is unsendable: every env call stays on this thread
    ex.add_node(node)
    try:
        ex.spin()
    finally:
        if node.fol is not None:
            DIR.joinpath("trajectory.json").write_text(
                json.dumps(
                    dict(state_sha256=node.fol.sha.hexdigest(), log=node.fol.log)
                )
            )


def goals_client(out):
    import rclpy
    from geometry_msgs.msg import PoseStamped
    from nav2_msgs.action import NavigateToPose
    from rclpy.action import ActionClient
    from rclpy.node import Node
    from std_srvs.srv import Trigger

    w = json.loads(WORLD_JSON.read_text())
    rclpy.init()
    node = Node("m9_goal_sender")
    cli = ActionClient(node, NavigateToPose, "navigate_to_pose")
    assert cli.wait_for_server(timeout_sec=60), "bt_navigator not up"
    act = node.create_client(Trigger, "lifecycle_manager/is_active")
    assert act.wait_for_service(timeout_sec=60), "lifecycle_manager not up"
    for _ in range(
        240
    ):  # Nav2 is active once the costmap has the map and the boat's TF
        f = act.call_async(Trigger.Request())
        rclpy.spin_until_future_complete(node, f)
        if f.result().success:
            break
        time.sleep(0.5)
    else:
        raise SystemExit("Nav2 did not become active")
    res = []
    for i, (gx, gy) in enumerate(w["goals"]):
        g = NavigateToPose.Goal()
        g.pose = PoseStamped()
        g.pose.header.frame_id = "map"
        g.pose.header.stamp = node.get_clock().now().to_msg()
        g.pose.pose.position.x, g.pose.pose.position.y = float(gx), float(gy)
        g.pose.pose.orientation.w = 1.0
        t0 = time.monotonic()
        fut = cli.send_goal_async(g)
        rclpy.spin_until_future_complete(node, fut)
        h = fut.result()
        if not h.accepted:
            res.append(dict(goal=i, xy=[gx, gy], accepted=False, success=False))
            continue
        rf = h.get_result_async()
        rclpy.spin_until_future_complete(node, rf)
        r = rf.result()
        ok = r.status == 4  # GoalStatus.STATUS_SUCCEEDED
        res.append(
            dict(
                goal=i,
                xy=[gx, gy],
                accepted=True,
                success=ok,
                status=int(r.status),
                error_code=int(r.result.error_code),
                error_msg=r.result.error_msg,
                wall_s=time.monotonic() - t0,
            )
        )
        print(res[-1], flush=True)
    doc = dict(
        world=str(WORLD_JSON.relative_to(REPO)),
        world_name=WORLD_NAME,
        policy=os.environ.get("M9_POLICY"),
        goals=res,
        reached=sum(r["success"] for r in res),
        n=len(res),
    )
    Path(out).write_text(json.dumps(doc, indent=1))
    print("reached", doc["reached"], "/", doc["n"])
    node.destroy_node()
    rclpy.shutdown()


def main():
    cmd, rest = sys.argv[1], sys.argv[2:]
    if cmd == "world":
        if not WORLD_JSON.exists():
            write_world()
        write_nav2_files()
    elif cmd == "sim":
        sim_node(
            rest[0], int(rest[2]) if len(rest) > 2 and rest[1] == "--ckpt" else None
        )
    elif cmd == "goals":
        goals_client(rest[0])
    else:
        raise SystemExit(__doc__)


if __name__ == "__main__":
    main()
