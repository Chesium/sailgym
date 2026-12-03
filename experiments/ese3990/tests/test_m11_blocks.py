import collections

import m8_leg as m8
import m9_path as m9
import m11_blocks as m11
import numpy as np
import pytest
from baselines import RuleSailorController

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
def _m11_installed():
    """install() patches m8_leg's globals; undo it so M8's tests are unaffected."""
    m11.install()
    yield
    for k, v in _M8.items():
        setattr(m8, k, v)


def block(**kw):
    base = dict(
        id="t",
        kind="leg_open",
        marks=(),
        finish=(0.0, 80.0),
        wind_speed=5.0,
        wind_from_deg=90.0,
        shift="gust",
        heading_deg=30.0,
        speed=1.0,
        noise=(0.0, 0.0, 0.0),
        wind_seed=7,
        budget_s=270.0,
        gate_half=5.0,
    )
    base.update(kw)
    return m11.BlockEp(**base)


def path(**kw):
    base = dict(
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
    base.update(kw)
    return m9.PathEp(**base)


def lockstep(a, b, rates_fn, n=20000):
    one = np.ones(1, bool)
    for t in range(n):
        r = rates_fn(t)
        _, ra, ca = a.step(r, one)
        _, rb, cb = b.step(r, one)
        if ca[0] or cb[0]:
            return ca[0], cb[0]
        np.testing.assert_array_equal(a.world, b.world)
        assert abs(ra[0] - rb[0]) < 1e-12
    return 0, 0


def test_an_open_leg_block_steps_like_an_m9_leg():
    a, b = m11.BlockVec(1, legs=[block()]), m9.PathVec(1, legs=[path()])
    c = RuleSailorController()
    c.reset(a.envs[0])
    rates = np.zeros((1, 2))

    def r(_):
        rates[0] = c.act(a.envs[0])[:2]
        return rates

    ca, cb = lockstep(a, b, r)
    assert ca == cb == m8.CODE["finished"]


def test_a_corridor_block_ends_where_m9_does():
    """Sailing straight out of a tapered, off-centre corridor: M9's Python
    stopgap and the block's end on the same decision, as out_of_bounds."""
    kw = dict(width=12.0, taper=0.4, offset=0.3)
    a = m11.BlockVec(1, legs=[block(kind="leg_corridor", heading_deg=300.0, **kw)])
    b = m9.PathVec(1, legs=[path(heading_deg=300.0, **kw)])
    ca, cb = lockstep(a, b, lambda t: np.array([[0.0, 0.3]]))
    assert ca == cb == m8.CODE["terminated"]
    assert a.outcome(0) == ("terminated", "out_of_bounds") == b.outcome(0)


def test_an_obstacle_on_the_line_ends_the_episode():
    """RuleSailor is obstacle-blind: it sails into a disc on its line."""
    e = block(
        kind="obstacle",
        finish=(0.0, 120.0),
        hazards=((0.0, 60.0, 4.0),),
        budget_s=400.0,
    )
    vec = m11.BlockVec(1, legs=[e])
    rec = m8.rule_run(vec)[0]
    assert (rec["outcome"], rec["reason"]) == ("terminated", "out_of_bounds")
    assert 40.0 < vec.world[0, 1] < 64.0


def test_sampled_blocks_follow_the_declared_distribution():
    g = m11.BlockGen(1)
    eps = [g() for _ in range(3000)]
    kinds = collections.Counter(e.kind for e in eps)
    for k, w in m11.MIX.items():
        assert abs(kinds[k] / 3000 - w) < 0.03, (k, kinds[k])
    strong = np.mean([e.wind_speed >= 7.0 for e in eps])
    assert abs(strong - 3 / 7) < 0.03
    g = m11.BlockGen(2)
    g.p_strong = 0.7
    assert abs(np.mean([g().wind_speed >= 7.0 for _ in range(3000)]) - 0.7) < 0.03
    assert max(e.length for e in eps) < 330  # short blocks only (legs <= 250 m)


def test_stored_blocks_replay_exactly():
    rng = np.random.default_rng(5)
    eps = [
        m11.make_block(
            rng,
            f"b{k}",
            kind=k,
            wind=rng.uniform(3, 10),
            shift=("gust", "shifty")[i % 2],
        )
        for i, k in enumerate(m11.KINDS11)
    ]
    w = np.random.default_rng(0).normal(size=(m11.m10.OBS10, 2))
    recs, vec = m11.run_blocks(
        eps, lambda rs: np.tanh(m11.m10.race_obs(rs) @ w), record=True
    )
    for i, (e, r) in enumerate(zip(eps, recs, strict=True)):
        h, oc, t = m11.replay_block(e, np.asarray(vec.rec[i]), r["env_seed"])
        assert (h, oc, t) == (r["state_sha256"], r["outcome"], r["t"])
