import json
import math

import m8_leg as m8
import m9_path as m9
import m10_race as m10
import numpy as np
import pytest
from sailing import RS

_M8 = {
    k: getattr(m8, k)
    for k in (
        "LegVec",
        "run_legs",
        "replay_leg",
        "LegGen",
        "load_split",
        "OBS",
        "OUT",
        "leg_obs",
        "leg_summary",
    )
}


@pytest.fixture(autouse=True, scope="module")
def _m10_installed():
    """install() patches m8_leg's globals; undo it so M8's tests are unaffected."""
    m10.install()
    yield
    for k, v in _M8.items():
        setattr(m8, k, v)


def course(marks=((0.0, 120.0, -1, 2.5),), finish=(0.0, -5.0), shift="gust", **kw):
    base = dict(
        id="t",
        kind="rounding",
        marks=marks,
        finish=finish,
        wind_speed=5.0,
        wind_from_deg=0.0,
        shift=shift,
        heading_deg=30.0,
        speed=1.0,
        noise=(0.0, 0.0, 0.0),
        wind_seed=7,
        budget_s=1500.0,
    )
    base.update(kw)
    return m10.RaceEp(**base)


def det_policy(seed=0, n=m10.OBS10):
    w = np.random.default_rng(seed).normal(size=(n, 2))
    return lambda rs: np.tanh(m10.race_obs(rs) @ w)


def test_a_sided_route_is_accepted_and_ends_in_rust():
    """RuleSailor aims at the mark itself: with a port rounding it crosses the
    plane on the wrong side and Rust ends the episode as mark_missed; the same
    marks with Rounding::Either finish."""
    e = course()
    sided = m8.rule_run(m10.RaceVec(1, legs=[e]))[0]
    either = m8.rule_run(m10.RaceVec(1, legs=[e], either=True))[0]
    assert (sided["outcome"], sided["reason"]) == ("terminated", "mark_missed")
    assert either["outcome"] == "finished" and either["marks_passed"] == 1


@pytest.mark.parametrize("shift", ["gust", "shifty"])
def test_decoded_rust_leg_advances_exactly_at_each_mark(shift):
    e = course(
        marks=((0.0, 100.0, -1, 2.5), (-80.0, 40.0, -1, 2.5)),
        finish=(0.0, 0.0),
        kind="short",
        shift=shift,
        budget_s=3000.0,
    )
    vec = m10.RaceVec(1, legs=[e], either=True)
    from baselines import RuleSailorController

    c = RuleSailorController()
    c.reset(vec.envs[0])
    rates, one, seen = np.zeros((1, 2)), np.ones(1, bool), []
    nodes, dirs = e.nodes, e.leg_dirs
    while True:
        prev = vec.world[0, [RS["x"], RS["y"]]].copy()
        rates[0] = c.act(vec.envs[0])[:2]
        k0 = vec.rleg[0]
        _, _, code = vec.step(rates, one)
        if code[0]:
            break
        if vec.rleg[0] != k0:  # passage: the step crossed mark k0's plane
            m, d = nodes[k0 + 1], dirs[k0]
            cur = vec.world[0, [RS["x"], RS["y"]]]
            assert (prev - m) @ d <= 0.0 < (cur - m) @ d
            seen.append(int(vec.rleg[0]))
    rec = vec.record(0, code[0])
    assert rec["outcome"] == "finished" and seen == [1, 2]
    assert rec["leg_mismatch"] == 0


def test_a_finish_only_course_steps_like_an_m9_leg(monkeypatch):
    """No marks, a +-5 m gate at (0, 80), RuleSailor's rates sent to both: same
    states, rewards and finish as M9's open-water single leg (Rust's gate vs
    M9's Python gate) on the same decision. Two differences are by design:
    Rust ends at the crossing physics step (M9 at the decision's end), and a
    crossing outside the posts ends M9's episode (mark_missed) but not Rust's."""
    from baselines import RuleSailorController

    monkeypatch.setattr(m10, "GATE_HALF", 5.0)
    # a beam reach, and M9's budget (30 s + 3 s/m) on both
    e = course(marks=(), finish=(0.0, 80.0), wind_from_deg=90.0, budget_s=270.0)
    p = m9.PathEp(
        id="t",
        points=((0.0, 80.0),),
        width=None,
        taper=0.0,
        offset=0.0,
        obstacles=(),
        wind_speed=5.0,
        wind_from_deg=90.0,
        heading_deg=30.0,
        speed=1.0,
        noise=(0.0, 0.0, 0.0),
        wind_seed=7,
        gust=True,
    )
    a, b = m10.RaceVec(1, legs=[e]), m9.PathVec(1, legs=[p])
    assert a.envs[0].task.max_steps == b.envs[0].task.max_steps
    c = RuleSailorController()
    c.reset(a.envs[0])
    rates, one = np.zeros((1, 2)), np.ones(1, bool)
    for _ in range(20000):
        rates[0] = c.act(a.envs[0])[:2]
        _, ra, ca = a.step(rates, one)
        _, rb, cb = b.step(rates, one)
        if (
            ca[0] or cb[0]
        ):  # Rust stops at the crossing physics step, M9 at the decision
            break
        np.testing.assert_array_equal(a.world, b.world)
        assert abs(ra[0] - rb[0]) < 1e-12
    assert ca[0] == cb[0] == m8.CODE["finished"]


def test_stored_races_replay_exactly():
    eps = [
        course(),
        course(shift="shifty", noise=(1.0, 3.0, 5.0), wind_seed=11),
        course(
            marks=((60.0, 60.0, 1, 2.0), (0.0, 120.0, -1, 2.0)),
            finish=(0.0, 0.0),
            kind="short",
            budget_s=400.0,
        ),
    ]
    recs, vec = m10.run_races(eps, det_policy(1), record=True)
    for i, (e, r) in enumerate(zip(eps, recs, strict=True)):
        h, oc, t = m10.replay_race(e, np.asarray(vec.rec[i]), r["env_seed"])
        assert (h, oc, t) == (r["state_sha256"], r["outcome"], r["t"])


def test_warm_start_equals_the_m9_policy(tmp_path):
    import jax
    import ppo

    n9 = m9.OBS9 + 4  # --geo
    params = m8.ppo_init(jax.random.PRNGKey(3), 64, 2, OBS=n9)
    leaves = jax.tree.leaves(params)
    leaves = [
        np.asarray(x) + np.random.default_rng(i).normal(0, 0.1, np.shape(x))
        for i, x in enumerate(leaves)
    ]
    np.savez(tmp_path / "ckpt_000000000.npz", *leaves)
    (tmp_path / "args.json").write_text(json.dumps({"learner": "ppo", "geo": True}))
    (tmp_path / "log.jsonl").write_text(
        json.dumps({"decisions": 0, "eval": {"finished": 1}}) + "\n"
    )
    m10.warm10(tmp_path, tmp_path / "w.npz")
    z = np.load(tmp_path / "w.npz")
    p9 = jax.tree.unflatten(jax.tree.structure(params), leaves)
    t10 = m8.ppo_init(jax.random.PRNGKey(0), 64, 2, OBS=m10.OBS10 + 4)
    p10 = jax.tree.unflatten(
        jax.tree.structure(t10), [z[f"arr_{i}"] for i in range(len(z.files))]
    )
    vec = m10.RaceVec(
        1, legs=[course(marks=((50.0, 90.0, 1, 2.0),), finish=(0.0, 0.0))]
    )
    rs = vec.rs.copy()
    a9 = ppo.mean_action(p9, m9.path_obs(rs[:, : m9.NA9], False, True))
    a10 = ppo.mean_action(p10, m10.race_obs(rs, False, True))
    assert abs(rs[0, m10.COL_SIDE]) == 1.0 and not math.isclose(rs[0, m10.COL_TS], 0.0)
    np.testing.assert_allclose(np.asarray(a10), np.asarray(a9), atol=1e-6)
