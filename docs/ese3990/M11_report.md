# M11 · Skill school · short building blocks in the full wind range, composed into races and Nav2 routes

**Post-hoc and exploratory.** On November 27, 2026, from about 02:40 (+08:00), one session:
- built M11's building-block task on M10's interface and froze a block panel and two composed fresh sets;
- checked feasibility at 9–10 m/s and ran four pilots plus a composition check;
- froze a configuration and trained a from-scratch arm (10 × 100M) and a warm arm (10 × 40M from M10);
- evaluated both on composed tasks only (M10's race courses, M9's paths, both Nav2 worlds), with the M10, M9 and RuleSailor references on the same fresh sets.

Nothing from earlier milestones changed: no task, reward, manifest, freeze or source file. All new code is in new files. [Run record](../handoffs/ese3990-m11.md) · [Results](M11_results.json) · [Freeze](../../experiments/ese3990/configs/M11_freeze.json) · [Plan section](ESE3990_SailGym_Project_Plan.md#m11--skill-school-one-from-scratch-policy-for-short-building-blocks-in-the-full-wind-range-composed-into-races-and-nav2-routes--planning-draft)

## Result

**Training on short blocks fixed the two things M9 and M10 could not, but not on every seed, and neither arm meets the bar.**

- **Learning from scratch now starts, on 2 of 10 seeds; those two are the safest racers in the project.** In M10, 15 from-scratch runs on long courses never left zero. On short blocks, seeds 6 and 8 lifted off:
  - **90% of fresh race courses** finished (259/288), against M10's best seed at 82%;
  - **zero capsizes in 96 strong-wind (7–10 m/s) courses**, with 83% finished there;
  - easing the sail in strong wind, which no earlier policy learned, is learned from scratch once strong wind is in training;
  - but they are **slower** than M10 where both finish (median 1.51× and 1.12×), weaker on M9's paths (67% of the M8-like slice), and the other eight seeds finish nothing.

  As an arm, pooled over all ten seeds, it fails the bar.
- **The warm arm (M10 → blocks) is the best all-round policy so far.** On the same fresh sets as M10:

  | Measure | M11 warm | M10 |
  |---|---:|---:|
  | race courses finished | **85%** | 65% |
  | capsizes at 7–10 m/s | **20%** | 45% |
  | courses finished at 7–10 m/s | **66%** | 32% |
  | M8-like path slice | **86%** (bar met) | 79% |
  | multi-segment paths | 52% | 39% |
  | wins vs RuleSailor | **68%** | 48% |
  | median time vs M10 | **0.96×** (bar met) | — |
  | Nav2 lake / channels | 90 / **98** out of 100 goals (the best of any milestone) | 82 / 85 |

  It misses the bar on capsizes (20% against ≤ 5%), fouls (14% of roundings against ≤ 5%), obstacle paths (44% against ≥ 60%), race finishes (84.7%, just under 85%) and Nav2 (7 seeds at ≥ 9/10 against 8).
- **Block skill transfers to composed tasks only once it is broad.** From-scratch pilots that learned some blocks (22–37 of 60) finished only 8–31 of 48 panel races. The two seeds that mastered blocks (44–53/60) compose into the best racers.
- **Obstacles remain the weakest skill for every arm** (37–44% of obstacle path items). Marks as ray obstacles and 40% obstacle blocks did not teach avoidance.

| Fresh sets (scored once) | Races finished | Capsized at 7–10 m/s | Fouls / roundings | M8-like paths | Obstacle paths | All path items | Nav2 lake | Exact replays |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| **M11 warm** (10 seeds) | **1219/1440** | 94/480 | 604/4300 | **828/960** | 235/540 | 1558/2500 | 90/100 | all |
| M11 from scratch (10 seeds) | 259/1440 | 5/480 | 183/4300 | 201/960 | 66/540 | 379/2500 | 16/100 | all |
| — of which s6 + s8 | 259/288 | **0/96** | 166/860 | 128/192 | 48/108 | 255/500 | 16/20 | all |
| M10 main arm | 940/1440 | 214/480 | 709/4300 | 762/960 | 198/540 | 1359/2500 | 82/100 | all |
| M9 main arm | — | — | — | 811/960 | 216/540 | 1454/2500 | 88/100 | — |
| RuleSailor (`either`) | 100/144 | 0/48 | (touches on every finish) | — | — | — | — | — |

"All" replays: every M11 and M10 episode on every split re-stepped from stored actions with identical state hash, outcome and time.

![Scorecard](figs/M11_fig_scorecard.png)
*The bar, pooled over 10 seeds on the fresh sets. The from-scratch arm "meets" capsizes and fouls only because eight of its seeds barely sail.*

![By wind band](figs/M11_fig_wind.png)
*Fresh races by wind band. The lifted from-scratch seeds and the warm arm both cut strong-wind capsizes: to 0% and 20%, against M10's 45%.*

![Per seed](figs/M11_fig_seeds.png)

## The task

- **Training items are building blocks**, at most about 300 m (legs ≤ 250 m), with budgets of 30 s + 3 s/m (M8's):

  | Kind | Share | What it is |
  |---|---:|---|
  | open legs | 20% | a single leg in open water, ±5 m gate |
  | corridor legs | 20% | half-width 10–40 m, with M9's taper and offset |
  | obstacle legs | 20% (40% in the chosen main recipe) | an open leg past 1–3 discs |
  | sided single roundings | 30% | one mark then a gate |
  | two-mark blocks | 10% | two marks then a gate |

- **Wind** is 3–10 m/s from the start, half gusty and half shifty.
- **Interface:** M10's (carrots, re-anchoring, race inputs, Rust-decoded progress).
- **Reward** unchanged.
- **Endings:** races end in Rust. Corridor and obstacle exits use M9's declared Python stopgap; the optional Rust `Bounds` PRD was not done.
- **Evaluation is only on composed tasks:**
  - races: M10's frozen splits, plus a fresh set of 144 courses (seed 11109);
  - paths: M9's frozen splits, plus a fresh set of 200 legs and 50 paths (seed 11110);
  - Nav2: M9's two worlds.

  Checkpoints were selected on a 60-block panel.

## Feasibility, pilots and the freeze

| Check | Result |
|---|---|
| Planner, 100 m corridor legs (half-width 10 m) at 9 and 10 m/s | 0 capsizes; reaches and runs 2/2; beats 0/2 (timeouts) |
| RuleSailor (`either`), roundings and two-mark blocks at 9–10 m/s | 0 capsizes; 4–7 of 8 finished |
| RuleSailor's heel guard | eases at 35° of heel or an outward roll of 0.8 rad/s; releases at 55°; holds 2 s. The policy observes heel, roll rate and `capsize_pending` |

| Pilot (24M, seeds 100–102) | Block panel /60, last-3 mean per seed | Lifted off | Race panel /48 (P4) |
|---|---|---:|---|
| `b_base` (uniform wind) | 0.3, 0.7, 0.3 | 0/3 | 0 |
| `b_strong` (70% strong wind; P1) | 0.0, 0.7, 37.3 | 1/3 | 0, 0, 31 |
| `b_obst` (obstacle share 0.4; P2) | 34.3, 0.7, 22.3 | 2/3 | 8, 0, 11 |
| `b_warm` (from M10, lr 3e-5; P3) | 44.0, 48.3, 48.0 | 3/3 | 41, 40, 41 |

- **Choices** (M8's rule: highest last-3 mean):
  - main arm `m11_scratch` = `b_obst`'s recipe plus the plan's lr anneal (3e-4 → 3e-5), 100M;
  - warm arm `m11_warm` = `b_warm`, 40M.
- **The fallback arm (imitating RuleSailor's sheet handling) was not triggered:** the lifted pilots capsized on 0–5 of 16 strong-wind panel races.
- **Main-run outcome, from scratch:** seeds 6 and 8 lifted off, reaching 44–53/60 on the block panel. Seed 3 partly lifted (11–13), and the rest stayed at 0–2. The warm arm rose from 30–46 to 38–54.

![Training](figs/M11_fig_training.png)

## Composed tasks in detail

![Paths](figs/M11_fig_paths.png)
*M11 fresh path set. The warm arm passes the M8-like bar (86%) and leads on multi-segment paths (52%). Every arm stays far below the 60% obstacle bar.*

![Nav2](figs/M11_fig_nav2.png)
*Nav2 on M9's frozen worlds. The warm arm reaches 90/100 lake goals and 98/100 channel goals, the best of any milestone. The two lifted from-scratch seeds reach 7 and 9 on the lake and 5 and 5 in the channels.*

| Race split | M11 warm | M11 from scratch (pooled) |
|---|---:|---:|
| validation | 595/720 | 125/720 |
| test | 1207/1440 | 245/1440 |
| shift (2.5 or 12 m/s, double noise) | 1/320 | 21/320 |
| **fresh** | **1219/1440** | 259/1440 |

Shift is outside every trained range. At 12 m/s the warm arm capsizes on 81 of 160 courses and the from-scratch arm on 25; at 2.5 m/s almost nothing finishes in the budget.

## The plan's declared readings

| Plan item | Reading |
|---|---|
| P1 strong-wind share | 70% at 7–10 m/s lifted 1/3 seeds against 0/3 for uniform; the lifted seed was the strongest racer. Not separable from seed luck at 3 seeds |
| P2 obstacle density | 0.4 lifted 2/3 seeds, but its obstacle items stayed low; composition 8–11/48 |
| P3 scratch vs warm | warm lifts on every seed and composes well; scratch is all-or-nothing |
| P4 composition | block skill composes only when broad (≥ 44/60 on the panel) |
| Capsizes ≤ 5% at 7–10 m/s | **missed** by the warm arm (20%). The lifted from-scratch seeds have 0% |
| Fouls ≤ 5% | **missed** by the warm arm (14%) |
| Races ≥ 85% | **missed**, narrowly (warm 84.7%) |
| M8-like ≥ 85% | **met** by the warm arm (86.3%) |
| Obstacles ≥ 60% | **missed** by every arm (44% best) |
| Nav2 lake ≥ 9/10 on ≥ 8 seeds | **missed** by the warm arm (7 seeds; 90/100 goals) |
| Time ≤ 1.0× M10 | **met** by the warm arm (0.96×) |
| Reading table | "From scratch still capsizes → fallback": not the case; when it lifts off it does not capsize. "From scratch never lifts off even on blocks → curriculum on wind": partly the case (8/10 seeds), so a lift-off curriculum is next |

## Limitations

- **The bar is pooled over ten seeds**, so the from-scratch arm's two excellent seeds count for little. Read per seed, s6 and s8 meet the capsize bar and come close on races, and miss fouls and paths.
- **Path tasks keep M9's Python stopgap** (the optional Rust `Bounds` PRD was not done). Races end in Rust.
- **The warm arm descends from M8 → M9 → M10 → M11.** Its gains are fine-tuning gains on short blocks; the from-scratch arm is the clean test.
- **Interface and selection.** Block-panel selection may not pick the best composed checkpoint. The fresh sets were written before any pilot and scored once after training.
- **Two deviations from the plan text:** items are capped at about 300 m rather than 250, and P1 used 70% strong wind against uniform (which already has 43%). Both are recorded in the run record.
- **Nav2 for the warm arm was run after the pipeline.** It was not in the plan, which named only the main arm; the main arm's Nav2 ran as planned.

## Next step (proposal, not run)

- **Make from-scratch lift-off reliable, then train long.** For example: a lift-off curriculum (calm, open legs first, as M7's width curriculum did), more seeds with early stopping of non-lifting runs, or block-panel-gated resets. The lifted seeds show the skill ceiling is higher than any warm-start lineage.
- **Fouls and obstacles need their own signal.** For example, a mark/hazard flag on each ray (the plan's last reading row), or obstacle-dense blocks with clearance shaping.
- **Then M12 (tactics) on the best inner loop.**

## Reproduce

```
cd experiments/ese3990
python m11_blocks.py manifests                                   # frozen (already written)
RAYON_NUM_THREADS=2 python m11_feasibility.py ../../runs/ese3990/M11/feasibility.json --jobs 4
python m11_blocks.py train m11_scratch --seed S --hidden 256 --geo --p-upwind 0.5 --noise-scale 0 --p-obst 0.4 --anneal 0.1 --decisions 100e6 --eval-every 4e6
python m11_blocks.py train m11_warm --seed S --hidden 256 --geo --p-upwind 0.5 --noise-scale 0 --lr 3e-5 --decisions 40e6 --eval-every 4e6 --init ../../runs/ese3990/M11/warm/ppo_m10_sS.npz
../../runs/ese3990/M11/post_train.sh m11_scratch m11_warm        # composed evaluation, references, Nav2, results
python m11_blocks.py final ../../docs/ese3990/M11_results.json
python m11_plots.py ../../docs/ese3990/figs
pytest tests/test_m11_blocks.py
```
