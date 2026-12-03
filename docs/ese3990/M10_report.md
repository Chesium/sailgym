# M10 · Race-course follower · marks rounded to a side, the full wind range, speed against RuleSailor

**Post-hoc and exploratory.** On November 26, 2026, from about 02:50 (+08:00), one session:
- built M10's race task on Rust routes and calibrated time limits on RuleSailor;
- froze the course sets;
- ran a strong-wind feasibility check and two pilot rounds;
- froze a configuration and trained ten warm-started PPO seeds;
- scored them and a zero-shot reference arm on the frozen sets and on a fresh set written after training;
- re-ran M9's frozen test split and its Nav2 demo with the M10 policies as regression checks.

Nothing from earlier milestones changed: no task, reward, manifest, freeze or source file. All new code is in new files. [Run record](../handoffs/ese3990-m10.md) · [Results](M10_results.json) · [Freeze](../../experiments/ese3990/configs/M10_freeze.json) · [Courses](../../experiments/ese3990/configs/M10_courses.json) · [Plan section](ESE3990_SailGym_Project_Plan.md#m10--race-course-follower-marks-rounded-to-a-side-the-full-wind-range-speed-against-rulesailor--planning-draft)

## Result

**The follower sails real race courses about twice as fast as RuleSailor, but it does not meet the bar: it capsizes in strong wind and touches marks.**

- **Races are Rust-scored end to end.** Courses are Rust routes: marks rounded to port or starboard, a gate finish. Every episode ends in Rust (finish, capsize, a wrong-side cut as `mark_missed`, the box, the time limit), and Python never decides a passage. The follower learns Rust's current leg exactly from a guidance column plus the true wind; tests show it advances on the exact step each mark's plane is crossed. M9's Python-ending caveat is gone.
- **Speed:** on fresh courses that both finish, the learned follower's median elapsed time is **0.53× RuleSailor's**. RuleSailor sails the same marks with `Rounding::Either` (it cannot round to a side) and tacks heavily.
- **Plan bar, fresh set scored once: missed.**
  - **Race-ready seeds: 0/10.** Finished 889/1440 (61.7%), capsizes 18% of courses, fouls on 14% of roundings. The bar is ≥ 8/10 seeds race-ready.
  - **Paired wins: 46%** (666/1440; bar ≥ 60%). RuleSailor never finishes a course without touching a mark, so a win here is exactly a clean finish by the policy.
  - **Median time ratio: 0.53** (bar ≤ 1.0): met.
  - **Navigation kept: partly.** Nav2 lake, seed 0: 9/10 (bar met). M9's M8-like subset: **74%** (bar ≥ 80%: missed; M9's own policy 82%).
- **What is missing is strong wind.** At 7–10 m/s the follower finishes 28% (132/480), with 236 capsizes. The feasibility check shows neither the planner nor RuleSailor capsizes anywhere from 7.5 to 10 m/s, and RuleSailor finishes 30/48 at 7–10 m/s with one capsize. Easing the sail in strong wind is a skill, not a physical limit, and 40M decisions of warm fine-tuning with a wind curriculum did not teach it. At 3–7 m/s the follower finishes 79% of courses.
- **Training from scratch did not start.** All 15 from-scratch pilot runs were at 0/48 after 8–20M decisions; on 1–2 km courses the time cost makes leaving the area early the better bet for a beginner. The main arm is therefore warm-started from M9. **Its gain over M9's policy through the same interface is small:** fresh 889 against 860/1440, capsizes 260 against 312, fouls 620 against 580.
- **The follower interface did most of the work.** Two changes during the pilots, re-anchoring the leg when the boat is far off it and an exit point after each mark, took M9's policy from 29 to 39 of 48 panel courses and cut fouls by about 70% (35 to 10).

| Arm (panel-selected checkpoints) | Validation | Test | Shift | **Fresh** | Race-ready (any split) | Capsizes (fresh) | Fouls / roundings (fresh) | Exact replays |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| `m10_ppo` (M9 warm, 40M, 10 seeds) | 463/720 | 888/1440 | 0/320 | **889/1440** | 0/10 | 260 | 620/4310 | 3920/3920 |
| zero-shot M9 (M10 interface, 10 seeds) | 445/720 | 872/1440 | 0/320 | 860/1440 | 0/10 | 312 | 580/4310 | 3920/3920 |
| RuleSailor, `either` (one run) | 54/72 | 99/144 | 0/32 | 98/144 | — | 1 | 396 (every finish fouls) | — |

| Paired races, fresh | Wins | Median time ratio (both finished) |
|---|---:|---:|
| `m10_ppo` vs RuleSailor (`either`) | 666/1440 (46%) | 0.53 (670 pairs) |
| zero-shot M9 vs RuleSailor | 649/1440 (45%) | 0.57 (661) |
| `m10_ppo` vs zero-shot M9, same seed | 393/1440 (27%) | 1.00 (769) |

Per seed, the fresh set finishes are 81, 108, 96, 109, 80, 97, 91, **118**, 101 and 8 out of 144 for s0–s9. Seed 9's parent is M9's non-beating seed.

![Race tracks](figs/M10_tracks.png)

*Seed 7 on the fresh set, replayed from stored actions; red marks are left to port, green to starboard. Top row: clean finishes on a windward–leeward course, a triangle, a trapezoid and a 5-mark random course. Bottom row: a windward–leeward finish with 3 fouls, a capsize at 8 m/s, a wrong-side cut of a starboard mark (`mark_missed`), and a finish with 4 fouls in 9.6 m/s.*

## The task

- **Courses.** Each course has 2–5 marks (radius 2–3 m), each with a required side, then a ±10 m gate finish. Kinds:
  - windward–leeward: windward mark, leeward mark 15 m off the axis, windward mark again, finish;
  - triangle;
  - trapezoid (beat, reach, run, reach);
  - random courses of 3–5 marks, with turns of 60–150° and the side on the inside of each turn.

  The windward leg is 150–400 m and the axis is the wind ± 20°.
- **Endings and limits.** All endings are Rust's. The time limit is 60 s + 2 × RuleSailor's calibrated seconds per metre × the course length, calibrated per course kind and wind band.
- **Wind** is 3–10 m/s, in two kinds:
  - `gust`: the default gust field;
  - `shifty`: the gust field with larger scenario scales. Measured direction σ is about 8° and the half-correlation about 55 s, so shifts persist for about a minute.
- **Noise:** M9's sensor noise.
- **Course sets** were frozen before any pilot: validation 72, test 144, shift 32 (2.5 or 12 m/s, double noise), panel 48. The fresh set (144 courses, seed 10109) was written after training.
- **Race-ready:** ≥ 95% of a split's courses finished, ≥ 90% in every course-kind × wind-band cell, ≤ 1% capsizes, and fouls on ≤ 2% of roundings. A **foul** is coming within radius + 1 m of a mark.

**Follower interface.** M9's sub-goal contract, with four additions:
- the sub-goals are carrots around each mark: an entry point (offset 8 m beyond the radius to the required side, advanced only when Rust's passage advances) and an exit point (same offset from the outgoing leg);
- re-anchoring: when the boat is more than 50 m off its leg, the leg restarts at the boat;
- marks appear as obstacles on the rays;
- three race inputs: the side of the current mark, and cos/sin of the turn to the next leg.

The reward is unchanged from U's form.

## Calibration, feasibility and references

| Check | Result |
|---|---|
| RuleSailor, sided mark | aims at the mark centre, so a port rounding ends `mark_missed`; starboard and `either` finish. It cannot round to a side, so its reference uses `Rounding::Either` |
| RuleSailor (`either`), 96 calibration courses | 55 finished, with no capsizes; long beats in gusts time out. Seconds per metre per kind × band; k = max(cell, band pool) |
| Planner (H160_K32) and RuleSailor, 100 m open-water legs at 7.5/9/10 m/s | **0 capsizes** for both. Planner: all bins at 7.5 m/s; beats 0–1/2 at 9–10 m/s (timeouts). RuleSailor: reaches and runs only |
| Shift settings | 4 gust-field settings measured; the chosen one gives direction σ 8°, swings up to ±16.5°, about 55 s persistence |

## Pilots (seeds 100–102, panel only)

| Round | Arm | Panel /48 | Reading |
|---|---|---|---|
| 1 (initial interface) | `p_base`: from scratch, wind curriculum | 0 at 16–20M | training finish 0.00, stage 0: the time-cost trap |
| | `p1_fixed`: no curriculum (P1) | 0 at 16–20M | — |
| | `p3_noinputs`: race inputs zeroed (P3) | 0 at 16–20M | — |
| | `p4_gustonly`: no shifty wind (P4) | 0 at 16M | — |
| | `p5_course`: course-size curriculum (added) | 0 at 8–12M | 0–3% training finish at stage 0 |
| | `p2_warm`: warm from M9 (P2) | 17, 29, 33 → 16, 30, 24 at 16M | warm far ahead of scratch; flat, then degrading |
| 2 (new interface) | `w_base`: lr 1e-4, curriculum | last-3 mean 33.9 | — |
| | **`w_lr3e5`**: lr 3e-5, curriculum | **36.6** | chosen (step 0: 33.7) |
| | `w_fixed`: lr 1e-4, no curriculum | 30.3 | degrades, with fouls up to 55/141 |

P1, P3 and P4 could not be answered, because none of their from-scratch arms lifted off. The round-2 results show the curriculum matters for the warm arm.

**Interface changes made during round 1** (panel, M9's policy unless noted). They change the observation and carrots only; RuleSailor reproduces its frozen reference exactly afterwards, so the task is unchanged.

| Change | Panel finishes | Fouls / 141 roundings |
|---|---|---|
| — (initial interface) | 29 | 35 |
| re-anchor at 50 m (12M checkpoint: 32 → 40) | 36 | 45 |
| + exit carrots, clearance 8 m | **39** | **10** |

Clearance alone (8 or 12 m, no exit point) left fouls at 36–38/141 on the 12M checkpoint. The foul was the carrot line cutting back past the inside of the mark just rounded.

## Where the follower fails (fresh, `m10_ppo`, 10 seeds)

| Slice | Finished | Note |
|---|---:|---|
| 3–5 m/s | 386/480 (80%) | zero-shot 363 |
| 5–7 m/s | 371/480 (77%) | zero-shot 392 |
| **7–10 m/s** | **132/480 (28%)** | **236 capsizes**; zero-shot 105 finished, 276 capsizes; RuleSailor 30/48, 1 capsize |
| windward–leeward | 200/360 | most fouls: the windward mark is rounded twice and the leeward mark sits 15 m off the final run |
| triangle | 254/360 | — |
| trapezoid | 220/360 | — |
| random | 215/360 | — |
| gust / shifty | 450/720 / 439/720 | persistent shifts cost little once re-anchoring is in |
| endings | — | capsized 260, `mark_missed` 130, timeout 115, out of bounds 46 |
| shift split (2.5 or 12 m/s, double noise) | 0/320 | every arm and RuleSailor: outside every trained range |

![Elapsed time against RuleSailor](figs/M10_paired.png)

*Each point is one fresh course both finished (10 seeds). Almost all lie below the diagonal: the follower is faster, often by more than half.*

## Navigation regression (M9's frozen tasks, M10 policies)

| Check | `m10_ppo` | M9's `m9_ppo` |
|---|---:|---:|
| Nav2 lake, seed 0 (plan: ≥ 9/10) | **9/10** | 9/10 |
| Nav2 lake, all seeds | 82/100 (≥ 9 on 5/10 seeds) | 88/100 (8/10) |
| Nav2 channels, all seeds | 85/100 | 94/100 |
| M9 test, M8-like subset (plan: ≥ 80%) | **636/860 (74%)** | 708/860 (82%) |
| M9 test, all items | 1309/2550 | 1421/2550 |
| M9 test, obstacle items | 222/560 | 249/560 |

The race distribution narrowed M9's path-following skill. The plan's reading for this case is to mix M9 paths back into training. Through the M10 adapter, an M9 policy reproduces M9's Nav2 run exactly (identical state hash), so the drop comes from M10 training, not from the adapter. Seeing marks did not teach obstacle avoidance on M9's items (222 against 249/560).

![Nav2 regression tracks](figs/M10_nav2.png)

## The plan's declared readings

| Plan item | Reading |
|---|---|
| P1 wind curriculum | Not answerable from scratch. For the warm arm, the curriculum beats a fixed band (36.6 / 33.9 against 30.3) |
| P2 scratch vs warm | Warm far ahead; scratch never lifted |
| P3 rounding inputs | Not answerable (from scratch). The interface fixes (exit carrots) mattered more than inputs |
| P4 shifts | Not answerable (from scratch); shifty and gust courses finish alike on fresh |
| Race-ready ≥ 8/10 on fresh | **0/10: missed** |
| Paired wins ≥ 60% | **46%: missed** (clean finishes) |
| Median time ratio ≤ 1.0 | **0.53: met** |
| Nav2 lake seed 0 ≥ 9/10 | **9/10: met** |
| M9 M8-like subset ≥ 80% | **74%: missed** |
| Stage 2 tactician | **Not run** (conditional on the bar) |
| Reading table | "Fails only at 7–10 m/s, by capsize → depowering not learned; check the planner": the planner (and RuleSailor) are capsize-free there. "Courses pass, but M9 regressions fail → mix M9 paths back into training" |

## Limitations

- **The main arm is M9's policy fine-tuned for 40M**, at lr 3e-5, warm-started like M9's own arm. The plan's from-scratch main arm was cut after 15 pilot runs failed to lift off. The likely cause is the reward on long courses (time cost against a −10 ending), which M10's frozen reward kept.
- **RuleSailor is a weak and unequal opponent.** It cannot round to a side, so it sails `Rounding::Either`. It tacks heavily, never finishes without touching a mark, and times out on long beats in gusts. The 0.53 time ratio is against that reference. The planner was not raced (its objective has no rounding geometry), and the multi-speed polar reference was cut.
- **Interface choices were made on the panel during pilots**: re-anchoring at 50 m, exit carrots, clearance 8 m. The panel was also used for checkpoint selection, as in M8 and M9. Held-out and fresh courses were not used for any choice.
- **Fouls are measured in Python** (within radius + 1 m of a mark center), as a recorded penalty that does not end the episode; Rust has no contact rule. Rust's passage rule does end a wrong-side crossing (`mark_missed`).
- **The time limits come from RuleSailor's calibration** (2 × its seconds per metre per kind and band). In cells where RuleSailor finished few calibration courses, the band pool sets k.

## Next step (proposal, not run)

- **A reward that does not punish trying on long courses.** For example, time cost scaled by the remaining course, or episode budgets matched to the leg, so a from-scratch arm can lift off.
- **A strong-wind curriculum that targets depowering**, for example oversampling 7–10 m/s reaches and runs with heel feedback. RuleSailor's trim table shows it is learnable.
- **M9 paths mixed into race training** to keep navigation (the plan's own reading).
- Then **stage 2, the tactician**.

## Result figures

From the saved run files (`experiments/ese3990/m10_plots.py`). The colours are one fixed categorical order, validated for colour-vision deficiency; every bar carries its value.

![By wind band](figs/M10_fig_wind.png)
*Fresh set by wind band. Finishes hold at about 80% up to 7 m/s, then collapse at 7–10 m/s, where half the courses end in a capsize. RuleSailor (`either`) capsizes on 2%.*

![Endings](figs/M10_fig_endings.png)
*How every fresh course ends. Training moved courses from capsizes to finishes and mark cuts. RuleSailor touches a mark on every finish.*

![Course kind × wind band](figs/M10_fig_cells.png)
*Finish rate per course kind and wind band. The bar needs ≥ 90% in every cell; no cell reaches it, and windward–leeward at 7–10 m/s is the worst.*

![Paired time ratio](figs/M10_fig_paired_ratio.png)
*Elapsed time against the opponent on the same fresh course and reset seed. Against RuleSailor the median is 0.53; against M9's untrained policy it is 1.00.*

![Training](figs/M10_fig_training.png)
*Main runs over 40M decisions (panel): finishes flat, capsizes down slightly, fouls up slightly.*

![Pilots](figs/M10_fig_pilots.png)
*Pilots. No from-scratch arm leaves zero in 16–20M; warm arms need the curriculum and a low learning rate.*

![Interface](figs/M10_fig_interface.png)
*The interface changes on the panel (task unchanged): re-anchoring recovers lost boats, and exit carrots remove most fouls.*

![Regression](figs/M10_fig_regression.png)
*Regression on M9's frozen tasks. Nav2 lake seed 0 still reaches 9/10, but every slice of M9's test split drops a few points.*

## Reproduce

```
cd experiments/ese3990
python m10_race.py calibrate ../../runs/ese3990/M10/calibration_rule.json && python m10_race.py budget ../../runs/ese3990/M10/calibration_rule.json
python m10_race.py manifests                      # frozen (already written)
RAYON_NUM_THREADS=2 python m10_feasibility.py ../../runs/ese3990/M10/feasibility.json --jobs 4
python m10_race.py rule ../../runs/ese3990/M10/rule_either.json validation test shift panel
python m10_race.py warm ../../runs/ese3990/M9/train/m9_ppo_sS ../../runs/ese3990/M10/warm/ppo_m9_sS.npz
python m10_race.py train m10_ppo --seed S --hidden 256 --geo --p-upwind 0.5 --noise-scale 0 --d-curriculum 0 1 --lr 3e-5 --decisions 40e6 --eval-every 4e6 --init …/ppo_m9_sS.npz
../../runs/ese3990/M10/zeroshot.sh; ../../runs/ese3990/M10/post_train.sh m10_ppo   # held-out, fresh, regressions, Nav2
python m10_race.py final ../../docs/ese3990/M10_results.json m10_ppo
python m10_plots.py ../../docs/ese3990/figs
pytest tests/test_m10_race.py
```
