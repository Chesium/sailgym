import math

import m8_leg as m8
import m9_path as m9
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
def _m9_installed():
    """install() patches m8_leg's globals; undo it so M8's tests are unaffected."""
    m9.install()
    yield
    for k, v in _M8.items():
        setattr(m8, k, v)


def ep(points=((0.0, 80.0),), width=10.0, **kw):
    base = dict(
        id="t",
        points=points,
        width=width,
        taper=0.0,
        offset=0.0,
        obstacles=(),
        wind_speed=5.0,
        wind_from_deg=40.0,
        heading_deg=100.0,
        speed=1.0,
        noise=(0.0, 0.0, 0.0),
        wind_seed=3,
        gust=False,
    )
    base.update(kw)
    return m9.PathEp(**base)


def det_policy(seed=0):
    w = np.random.default_rng(seed).normal(size=(m9.OBS9, 2))
    return lambda rs: np.tanh(m9.path_obs(rs) @ w)


def test_rays_match_m8_edges_on_a_straight_centred_corridor():
    vec = m9.PathVec(1, legs=[ep()])
    for x in (-6.0, -2.0, 0.0, 3.5, 8.0):
        r = vec.rays(np.array([0]), np.array([[x, 30.0]]), np.array([math.pi / 2]))[0]
        left, right = r[m9.RAY_DEG.index(90.0)], r[m9.RAY_DEG.index(-90.0)]
        assert abs(left - (10.0 + x)) < 0.02 and abs(right - (10.0 - x)) < 0.02
    open_vec = m9.PathVec(1, legs=[ep(width=None)])
    r = open_vec.rays(np.array([0]), np.array([[0.0, 30.0]]), np.array([math.pi / 2]))[
        0
    ]
    assert np.all(r == m9.RAY_MAX)


def test_obstacle_ray_and_clearance():
    vec = m9.PathVec(1, legs=[ep(width=None, obstacles=((0.0, 50.0, 4.0),))])
    r = vec.rays(np.array([0]), np.array([[0.0, 30.0]]), np.array([math.pi / 2]))[0]
    assert abs(r[0] - 16.0) < 0.02  # 20 m to the centre, radius 4


def test_subgoals_split_long_legs():
    sub, rem = ep(points=((0.0, 250.0), (100.0, 250.0)), sub_max=100.0).subgoals()
    assert len(sub) == 4  # 250 m -> 3 pieces, then 100 m -> 1
    np.testing.assert_allclose(sub[0], (0.0, 250.0 / 3))
    np.testing.assert_allclose(rem, (100 + 500 / 3, 100 + 250 / 3, 100.0, 0.0))


def test_single_centred_leg_steps_like_m8():
    """Same states and rewards as M8's LegVec until the terminal decision."""
    e = ep()
    leg = m8.Leg("t", e.wind_speed, e.wind_from_deg, 80.0, 10.0, e.heading_deg, e.speed)
    a, b = m9.PathVec(1, legs=[e]), m9.M8LegVec(1, legs=[leg], task_fn=m8.leg_task)
    rng, one = np.random.default_rng(1), np.ones(1, bool)
    for t in range(4000):
        if t % 10 == 0:
            u = rng.uniform(-1, 1, (1, 2))
        _, ra, ca = a.step(u, one)
        _, rb, cb = b.step(u, one)
        if ca[0] or cb[0]:
            assert ca[0] == cb[0]
            break
        np.testing.assert_array_equal(a.world[0], b.rs[0, : m9.NRS])
        assert abs(ra[0] - rb[0]) < 1e-12
    assert ca[0]


def test_noise_changes_the_view_not_the_physics():
    clean, noisy = ep(noise=(0.0, 0.0, 0.0)), ep(noise=(2.0, 5.0, 10.0))
    a, b = m9.PathVec(1, legs=[clean]), m9.PathVec(1, legs=[noisy])
    one, rates = np.ones(1, bool), np.full((1, 2), 0.3)
    for t in range(200):
        if t % 10 == 0:
            a.refresh(), b.refresh()
        a.step(rates, one), b.step(rates, one)
    np.testing.assert_array_equal(a.world, b.world)
    assert not np.allclose(a.rs[0, : m9.NRS], b.rs[0, : m9.NRS])


def test_view_invariant_when_path_and_wind_rotate_together():
    e = ep(
        points=((0.0, 60.0), (40.0, 100.0)),
        width=12.0,
        taper=0.3,
        offset=0.2,
        obstacles=((5.0, 30.0, 3.0),),
    )
    act = det_policy()
    for th in (37.0, -120.0):
        c, s = math.cos(math.radians(th)), math.sin(math.radians(th))

        def rot(p, c=c, s=s):
            return (c * p[0] - s * p[1], s * p[0] + c * p[1])

        er = m9.PathEp(
            **{
                **e.__dict__,
                "points": tuple(map(rot, e.points)),
                "obstacles": tuple((*rot(o[:2]), o[2]) for o in e.obstacles),
                "wind_from_deg": (e.wind_from_deg - th) % 360,
                "heading_deg": (e.heading_deg - th) % 360,
            }
        )
        va, vb = m9.PathVec(1, legs=[e]), m9.PathVec(1, legs=[er])
        one = np.ones(1, bool)
        for t in range(200):  # rounding grows chaotically, as in M8's test
            if t % 10 == 0:
                va.refresh(), vb.refresh()
                np.testing.assert_allclose(
                    m9.path_obs(vb.rs), m9.path_obs(va.rs), atol=1e-4
                )
            ra = m8.to_rates(act(va.rs), va.rs, m9.U.decision_dt)
            rb = m8.to_rates(act(vb.rs), vb.rs, m9.U.decision_dt)
            va.step(ra, one), vb.step(rb, one)


def test_stored_paths_replay_exactly():
    eps = [
        ep(),
        ep(points=((30.0, 40.0), (0.0, 90.0)), width=None, noise=(1.0, 3.0, 5.0)),
        ep(width=8.0, obstacles=(), gust=True, wind_seed=11),
    ]
    recs, vec = m9.run_paths(eps, det_policy(2), record=True)
    for i, (e, r) in enumerate(zip(eps, recs, strict=True)):
        h, oc, t = m9.replay_path(e, np.asarray(vec.rec[i]), r["env_seed"])
        assert (h, oc, t) == (r["state_sha256"], r["outcome"], r["t"])
    assert {r["outcome"] for r in recs} <= {"finished", "terminated", "truncated"}


def test_wind_seed_changes_gusts_and_replays():
    one, rates = np.ones(1, bool), np.full((1, 2), 0.2)

    def wind_after(seed):
        vec = m9.PathVec(1, legs=[ep(width=None, gust=True, wind_seed=seed)])
        for _ in range(400):
            vec.step(rates, one)
        return vec.world[0, [RS["wind_x"], RS["wind_y"]]].copy()

    a, b, a2 = wind_after(5), wind_after(6), wind_after(5)
    assert not np.allclose(a, b)
    np.testing.assert_array_equal(a, a2)
