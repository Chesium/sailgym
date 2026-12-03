# M9 · Nav-ready path follower · any path, any navigable water, real wind, a Nav2 interface

**Post-hoc and exploratory.** On November 25, 2026, from about 13:30 (+08:00), one session built M9's path task, froze its evaluation sets, ran the feasibility checks and pilots, froze a configuration, trained ten PPO seeds, scored every arm on the frozen splits and on a fresh set written after training, and connected the follower to Nav2 in software-in-the-loop. Nothing from earlier milestones changed: no task, reward, manifest, freeze or source file. All new code is in new files. [Run record](../handoffs/ese3990-m9.md) · [Results](M9_results.json) · [Freeze](../../experiments/ese3990/configs/M9_freeze.json) · [Manifests](../../experiments/ese3990/configs/M9_paths.json) · [Plan section](ESE3990_SailGym_Project_Plan.md#m9--nav-ready-path-follower-any-path-any-navigable-water-real-wind-a-nav2-interface--planning-draft)

## Result

**The interface works; the learner did not get past M8.**

- **Nav2 acceptance met.** A standard Nav2 stack ran the follower:
  - `NavigateToPose` goes to Nav2's BT navigator, which plans with NavFn on a costmap built from the served map;
  - the BT navigator then sends the path to `follow_path`, which is served by the sailgym physics and the M9 policy.

  Results:
  - The pre-registered primary run (seed 0, lake world) reached **9/10 goals**, against the plan's ≥ 9/10.
  - Over all ten seeds, 8/10 reach ≥ 9/10 goals on the lake (88/100 goals in total; first written as 87, a mis-sum corrected on 2026-11-26). In the exploratory channel world, 9/10 seeds do (94/100 goals).
- **M8's skill transfers through the new interface.** Sub-goal legs plus free-space rays carry it to curved paths, gusts and sensor noise:
  - M8's reference routes: 91–93% finished, including the M7 10 m channels;
  - on the held-out items that resemble M8's task (no obstacles, wind under 7 m/s, half-width ≥ 10 m or open): 82–84%.
- **The plan's held-out bar is missed by a wide margin:**
  - general on **0/10 seeds** on every split, the fresh set included (bar: ≥ 8/10);
  - fresh-set paths **36%** finished (bar: ≥ 90%).

  The rule restricted to the feasible widths (pre-registered as a secondary rule) is also 0/10.
- **M9 training added nothing measurable.** Ten seeds of PPO, warm-started from M8 and fine-tuned for 10M decisions on M9's distribution, finish 1383/2500 on the fresh set. The same M8 policies mapped into M9 *without any training* finish 1369/2500.
- **What was not learned** is what M9 adds to M8's task:
  - **obstacles:** 38–44% finished with obstacles, against 59–61% without;
  - **strong wind:** 41–42% finished at 7–9 m/s, with 115–154 capsizes per split of about 2500 episodes. M8 trained at 4.5–5.5 m/s;
  - **5–10 m water:** 30–33%. The frozen planner beats only 2/12 times at half-width 5 m, so part of this class is below the physical floor.

  A third of all failures happen within 15 s of the start.
- **SAC main runs were cut** (the plan's first cut). Warm-started SAC lost M8's skill within 1–3M decisions, and SAC from scratch would take about 8 h at this env's speed. M8's SAC is reported zero-shot: 48.5% on the fresh set.
- **Episode endings outside Rust.** The plan required the Python-side ending check to be replaced by a Rust geometry variant *before any held-out claim*. That was not done, because it needs the repo's PRD and ownership process. Every number here is for the declared Python-ending task (see Limitations).

| Arm (panel-selected checkpoints) | Validation | Test | Shift | Ref clean | Ref (gusts + noise) | **Fresh** | General, any split | Exact replays |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| `m9_ppo` (M8 f9 warm, 10M, 10 seeds) | 566/1000 | 1421/2550 | 220/1000 | 1297/1400 | 1279/1400 | **1383/2500** | 0/10 | 9850/9850 |
| zero-shot M8 PPO (f9, 10 seeds) | 581/1000 | 1375/2550 | 218/1000 | 1317/1400 | 1281/1400 | 1369/2500 | 0/10 | 9850/9850 |
| zero-shot M8 SAC (s17, 10 seeds) | 506/1000 | 1251/2550 | 186/1000 | 1222/1400 | 1168/1400 | 1212/2500 | 0/10 | 9850/9850 |
| RuleSailor (one deterministic run) | 43/100 | 124/255 | 33/100 | 90/140 | 88/140 | 108/250 | — | — |

In percent, the fresh column is 55.3%, 54.8%, 48.5% and 43.2%. Every held-out episode of every arm, 29,550 in all, was re-stepped from its stored actions, and all reproduce the state hash, outcome and time exactly.

![Nav2 demo tracks](figs/M9_nav2.png)

## The task

A **path** is a polyline from the start through 1–30 vertices. The **navigable water** is either open water or a corridor around the path, minus 0–3 obstacle discs (radius 2–8 m). A corridor's half-width varies along the path (taper ±50%), and the path may sit off-centre in it (offset up to 0.6). Every item has gust wind with its own reset seed (3–9 m/s), and sensor noise on the policy's view only: per-episode σ up to 2 m for position, 5° for heading and 10° for wind direction, held for one policy step.

The policy sees M8's leg frame, built for one **sub-goal** at a time: the path's vertices, plus inserted points so no sub-goal leg exceeds 100 m. M8's two corridor-edge inputs are replaced by **K = 10 free-space rays** (0°, ±30°, ±60°, ±90°, ±135° and 180° from the leg direction, clipped at 50 m). On a straight centred corridor the ±90° rays equal M8's edges exactly (tested), so M8's task is a special case. The reward has U's form, with the potential −(distance to the sub-goal + path length after it)/30.

Splits were frozen before any pilot:
- validation: 100 items;
- test: 255 items, including five 1.5–2.8 km routes;
- shift: 100 items, with wind 2.5 or 10 m/s and doubled noise;
- panel: 50 items;
- reference paths: M8's seven routes × 20 conditions, both clean and with gusts and noise.

Single legs are stratified 5 bearing bins × 4 width classes (open, 20–40, 10–20, 5–10 m), and multi-segment paths are counted separately. The fresh set was written after main training and scored once: 200 legs and 50 paths, sha256 `d5d27f55…`.

**Rules (frozen before the first held-out run):**
- *general*: ≥ 90% of a split's single legs, and ≥ 70% in every bearing × width cell;
- *feasible general* (secondary, citing the planner check): the same rule on the open, 20–40 and 10–20 classes only;
- the plan's bar: PPO ≥ 8/10 general on the fresh set and ≥ 90% of paths.

## Feasibility and references

| Check | Result |
|---|---|
| Frozen M4U planner (CEM-MPC H160_K32), straight corridor, half-width 7.5 m | dead upwind 6/6, close-hauled 6/6 |
| Same, half-width 5 m | dead upwind 1/6, close-hauled 1/6 (9 exits, 1 timeout) |
| RuleSailor, Rust route, every split | 33–49% of items (shift lowest); **0/40** on the 10 m channels; random routes 60/60 |

Beating at half-width 5 m is close to infeasible even with a perfect model. In the 5–10 class, the water on the narrow side drops below 5 m somewhere along the path in 22/62 test items.

## Pilots (seeds 100–102, panel only)

| Question | Arms | Panel finishes /50 | Reading |
|---|---|---|---|
| Learn from scratch (M8 recipe) | `p_base` | 4.9 mean at 20M (best 17, 1, 2) | lifts off on 1/3 seeds by 20M; cut as a main arm |
| P1 rays vs edges | (answered by construction) | — | the warm mapping reproduces M8 f9 within 2.2e-4 in action |
| Warm start, learning rate | `p5_warm_lr1e4`, `_lr3e4` | step 0: 31.3 → 29.6 and 27.6 | no improvement; higher lr hurts |
| P2 sub-goal range | `p2w_sub50`, `p2w_sub150` (100 is the default) | 28.0, 32.4 | indistinguishable; 100 m kept |
| P3 training noise | `p3w_noise0` | **33.1** (top arm) | selected by the stated rule; within noise |
| P3 noise robustness (eval only) | noise ×0 / 1 / 2 / 3 / 4 | 31.7 / 31.3 / 25.3 / 20.0 / 17.3 | the frozen range (×1) costs nothing; ×2 costs 16–28% |
| Exploration, hard sampling | `p6_std1`, `p6_hard`, `p6_std1_hard` | 31.2, 29.0, 30.0 | neither helps at 10M |
| P4 width floor | warm policy at step 0, 5–10 class | 2/12 (3/12 without gusts and noise) | no arm's panel total moved; read with the planner floor |
| SAC warm (lr 3e-4, 3e-5) | `p5_sacwarm*` | 33 → 10–21 within 1–3M | loses M8's skill; SAC cut |

Every warm arm stays within panel noise of its step-0 policy. M8's rule (the arm with the highest mean of its last three panel evaluations) picked `p3w_noise0`, and the main arm `m9_ppo` uses it with M8 f9 seeds 0–9 as parents. Fine-tuning did not move the panel for the main seeds either: step-0 panels 28–35, selected checkpoints 31–35. Seed 9, M8's one seed that never learned to beat, degraded.

## Where the follower fails

`m9_ppo`, all ten seeds:

| Slice | Test | Fresh |
|---|---:|---:|
| open water | 443/650 (68%) | 460/630 (73%) |
| 20–40 m | 404/650 (62%) | 371/630 (59%) |
| 10–20 m | 391/630 (62%) | 348/620 (56%) |
| 5–10 m | 183/620 (30%) | 204/620 (33%) |
| wind < 5 m/s | 557/960 (58%) | 416/770 (54%) |
| wind 5–7 m/s | 499/690 (72%) | 589/840 (70%) |
| wind ≥ 7 m/s | 365/900 (41%) | 378/890 (42%) |
| with obstacles | 249/560 (44%) | 238/620 (38%) |
| without obstacles | 1172/1990 (59%) | 1145/1880 (61%) |
| **M8-like subset** (no obstacles, wind < 7, open or ≥ 10 m) | **708/860 (82%)** | **672/800 (84%)** |
| multi-segment paths | 192/500 (38%) | 182/500 (36%) |
| km routes | 13/50 | — |
| capsizes | 154 | 115 |
| failures within 15 s of the start | 361 of 1129 | 400 of 1117 |

- **Inside the M8-like subset**, reach, broad and run legs finish 92–99% and upwind and close-hauled legs 69%. M8's interface-independent skill survives gusts, noise, off-centre paths and curved sub-goal chains.
- **Outside it**, three requirements new in M9 account for most failures:
  - obstacles: the forward rays start at zero weight because M8 never saw an obstacle, and 10M of fine-tuning did not teach avoidance;
  - wind above M8's 4.5–5.5 m/s range: capsizes, and in light wind, timeouts;
  - very narrow, off-centre water, partly below the planner's floor.

  Many narrow failures are exits within seconds of a start heading at a wall 3–5 m away.
- **Shift** (wind 2.5 or 10 m/s, double noise) is 18.6–22% for the learned arms, with paths at 1–10/200. It is outside every training range.

![Held-out tracks](figs/M9_tracks.png)

*Seed 1 on test, replayed from stored actions.* Top row: two corridor paths with tacks along sub-goal legs (one with obstacles), a 14 m-corridor path in 8.2 m/s wind, and a 1.7 km route. Bottom row: a reach past three discs, then the failure types: hitting an obstacle, an exit 3 s after the start in a 7 m corridor, and a capsize at 6.9 m/s. Outside a bend, the corridor is the strip of the nearest segment; the striped areas are where the figure renders that rule far from the path.

**Reference routes** (with gusts and noise; clean in brackets), finished out of 200 per route over ten seeds (RuleSailor: one run per condition, so out of 20):

| Route | `m9_ppo` | zero-shot PPO | zero-shot SAC | RuleSailor |
|---|---:|---:|---:|---:|
| windward–leeward | 177 (180) | 178 (180) | 189 (193) | 15/20 (15/20) |
| triangle | 180 (180) | 178 (180) | 197 (198) | 13/20 (15/20) |
| channel 80 m, W 10 | 164 (170) | 167 (180) | 94 (120) | 0/20 (0/20) |
| channel 160 m, W 10 | 158 (170) | 161 (180) | 89 (113) | 0/20 (0/20) |
| 3 random 5-leg routes | 600 (597) | 597 (597) | 599 (598) | 60/60 (60/60) |

## Nav2 software-in-the-loop

- **Chain:** `NavigateToPose` → `bt_navigator` (BT: `ComputePathToPose`, then `FollowPath`) → `planner_server` (NavFn; global costmap with a static layer on the served map and a 15 m inflation layer) → the **`follow_path` action, served by the sailgym follower node**.
- **The follower node:**
  - Douglas–Peucker-simplifies the Nav2 path (2 m) into sub-goals;
  - measures the rays on the occupancy grid Nav2 serves;
  - publishes TF and `/odom`;
  - steps the physics (gust wind, sensor noise σ 1 m, 2.5°, 5°);
  - succeeds when the boat crosses the final gate within ±5 m;
  - aborts on grounding (true geometry), capsize, a missed gate or the M9 time budget.

  After a failure the boat restarts at rest where that goal began. It is one continuous episode across ten sequential goals.
- **Worlds**, frozen before their first run:
  - the **lake**: 500 × 360 m with 10 islands; the plan's acceptance test;
  - **channels**: two basins joined by a 30 m-wide channel with a northward reach, a beat in wind from 020°; every hop crosses it; exploratory.
- **Settings:** inflation 15 m, robot radius 2 m and NavFn tolerance 2 m, set once before any run. There was no planner tuning.

| Seed (selected ckpt) | 0 | 1 | 2 | 3 | 4 | 5 | 6 | 7 | 8 | 9 | Total |
|---|---|---|---|---|---|---|---|---|---|---|---|
| Lake, goals reached /10 | **9** | 9 | 9 | 10 | 10 | 8 | 10 | 10 | 10 | 3 | 88/100 |
| Channels, goals reached /10 | 10 | 10 | 10 | 10 | 10 | 9 | 10 | 10 | 10 | 5 | 94/100 |

- Failures other than seed 9's are five missed final gates (mark missed) and one shore contact.
- Seed 9 cannot beat (it is M8 f9's non-beating seed), so it times out on upwind goals.
- In runs without a shore contact, the boat's minimum clearance to land is 7.7–12 m on the lake and 2.8–6.5 m in the channel world.
- A development run with the zero-shot policy (seed 0, before main training) reached 10/10 on both worlds.

**Setting up Nav2 without root:** Jazzy Nav2 1.3.14 .debs (map server, planner, NavFn, costmap, lifecycle manager, BT navigator and BT plugins, and behaviortree_cpp 4.11 for those plugins) are unpacked into `runs/ese3990/M9/nav2_local/prefix`, which `env.sh` sources. The Rust env is a pyo3 `unsendable` class, so the follower node runs a single-threaded executor.

## The plan's declared readings

| Plan item | Reading |
|---|---|
| Rays vs edges (P1) | Equivalent by construction (exact mapping, tested). |
| Carrot range (P2) | 50, 100 and 150 m indistinguishable on the panel; 100 m kept. |
| Noise (P3) | The frozen ranges cost nothing; ×2 costs 16–28%. Latency was cut. |
| Width floor (P4) | The 5–10 class does not lift; the planner shows half-width 5 m is near infeasible for beats. |
| PPO ≥ 8/10 general on fresh | **0/10: missed** (secondary feasible-width rule: 0/10). |
| ≥ 90% of paths | **36% on fresh: missed.** |
| SAC ≥ 4/10 | **Cut** (zero-shot SAC 0/10). |
| Nav2 SIL ≥ 9/10 goals | **Met**: seed 0 9/10; 8/10 seeds on the lake. |
| Rust geometry before held-out claims | **Not done**: Python-side endings (declared). |

## Limitations

- **Python-side endings.** Leaving the navigable water, finishing and missing the final gate are decided in Python at decision resolution (0.05 s) from the true state. Rust keeps physics, capsize, an outer box and the time limit. The plan asked for a Rust `Bounds` variant before held-out claims. That changes `crates/sailgym-env` and the v2 normative surface, so it must go through the repo's PRD and ownership process.
- **The M9 policy is essentially M8's.**
  - Nine of ten main seeds are fine-tuned 1–5M from M8 f9, and seed 9 is M8 f9 itself.
  - From-scratch learning on M9's distribution was tried only as a pilot (17/50 best by 20M on one seed of three). The plan's cost estimate (10 × 150M from scratch) was not spent.
  - The warm start was introduced during the pilots (recorded) and was not in the plan.
- **Panel-selected checkpoints**, as in M8: the panel (50 items) was also used for the pilot choice, so the selected checkpoints are mildly optimistic on panel-like items. Held-out splits were not used for any choice.
- **The generator includes infeasible items.** It follows the plan's ranges (half-width 5–40 m, taper ±50%, offset up to 0.6, M8's start states), with no feasibility filter. A start state heading at a wall 3–5 m away at speed cannot always be saved, and beats in 5 m half-width water are near infeasible. Every arm is scored on the same items, but the absolute rates and the general rule are depressed by this.
- **Corridor geometry.** Each point takes the margin of its nearest segment's strip, so outside a bend the corridor is a strip and not a rounded join. The definition is consistent across training, evaluation and RuleSailor (which drives its own Rust route).
- **The Nav2 demo is software in the loop** in a planar simulator. The follower is a Python action server implementing `nav2_msgs/FollowPath`, not a C++ controller plugin. Both worlds are fairly open: on the lake the boat stayed 7.7 m or more from land in every run without a shore contact. Only the 30 m channel is tight.

## Next step (proposal, not run)

M9's split between interface and skill suggests an **M9b**:
- a feasibility-filtered generator (start clearance at least the boat's turning distance; at least 7.5 m on the narrow side for upwind items);
- a wind curriculum to 9 m/s that teaches depowering;
- obstacle-dense training, so the forward rays get used;
- training from scratch at the plan's budget, or a longer warm fine-tune with M8's low-lr chain;
- the Rust navigable-water `Bounds` through a v2 PRD, so held-out claims stand on Rust endings.

## Reproduce

```
cd experiments/ese3990
python m9_path.py manifests | ref | fresh fresh          # frozen sets (already written)
python m9_feasibility.py ../../runs/ese3990/M9/feasibility_planner.json --jobs 8
python m9_path.py rule ../../runs/ese3990/M9/rule_sailor.json
python m9_path.py warm ../../runs/ese3990/M8/train/f9_ppo_runhard_lr1e5_158to168_sS ../../runs/ese3990/M9/warm/ppo_f9_sS.npz
python m9_path.py train m9_ppo --seed S --hidden 256 --geo --p-upwind 0.5 --lr 1e-4 --noise-scale 0 --decisions 10e6 --init …/ppo_f9_sS.npz
../../runs/ese3990/M9/after9.sh m9_ppo "0 1 2 3 4 5 6 7 8 9"     # held-out + results
../../runs/ese3990/M9/zeroshot.sh ; ../../runs/ese3990/M9/post_train.sh   # reference arms, fresh, Nav2
python m9_path.py final ../../docs/ese3990/M9_results.json
python m9_figs.py nav2 ../../docs/ese3990/figs/M9_nav2.png ../../runs/ese3990/M9/nav2/final_m9_ppo_s0.json ../../runs/ese3990/M9/nav2/channels/final_m9_ppo_s0.json
pytest tests/test_m9_path.py
```

Nav2 demo: `runs/ese3990/M9/nav2/run_demo.sh RUN_DIR OUT.json [CKPT]`, with `M9_NAV2_WORLD=channels` for the stress world. It needs ROS 2 Jazzy, and `runs/ese3990/M9/nav2_local/env.sh` provides the user-local Nav2.
