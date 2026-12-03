# ESE3990 final presentation — 2-minute talk, then 4 minutes of questions

**When:** Thu 3 Dec 2026, last lecture.
**Requirement** ([`requirement.txt`](requirement.txt)): problem 30 s, methodology
1 min, results 30 s; then questions on anything from class, mostly Part 2
(algorithms). The grade is the answers, so the backup slides matter more than the
talk. Preparation plan and the full question bank: [`final-prep-plan.md`](final-prep-plan.md).

Slides: `build/main.pdf` (21 pages, 16:9). Page 1 title, pages 2–5 the talk,
page 6 the backup index, pages 7–20 backups B1–B14, page 21 references.

The slides are written for the class: they use no internal milestone names
(M4U, M6, M11 …), task letters or run names. Where each slide's numbers come
from is listed at the end of this file instead.

## Timeline at a glance

| Time | Page | Slide | Words (~140/min) |
|---|---|---|---|
| before the clock | 1 | Title | — |
| 0:00–0:30 | 2 | Problem | ~70 |
| 0:30–1:00 | 3 | Method: one contract, three controllers | ~70 |
| 1:00–1:27 | 4 | Method: what made learning work | ~55 |
| 1:27–2:00 | 5 | Results | ~75 |
| questions | 6 | Backup index, then B1–B14 | — |

## Narration

Lines in *italics* are actions, not speech.

*Title on screen while you are introduced. Advance to page 2 as you start.*

### 0:00 — Page 2, problem
> A sailboat cannot sail straight into the wind: within about 45 degrees it stalls. To reach a mark upwind it must zig-zag, and every turn through the wind, a tack, loses speed for seconds before it pays off. I control two things only: the rudder rate and the sail rate. My question: should the boat learn this, or plan it at every step, and what does each cost?

### 0:30 — Page 3, method: one contract, three controllers
> Everything runs in my Rust simulator under one contract: the same two actions, the same reward (a time cost, plus or minus ten at the end, and potential shaping), and held-out conditions that replay bit for bit. I implemented three controllers. PPO: on-policy, clipped objective, GAE. SAC: off-policy, twin critics, learned temperature. CEM-MPC learns nothing: at every decision it forks the true simulator, samples thirty-two plans and executes the first action.

### 1:00 — Page 4, method: what made learning work
*Point at the left picture, then the right one.*

> At the midterm, neither learner finished the upwind task once: here they never tack. The fix was not the algorithm. It was four learner-side choices: fixed input scaling, holding each action for half a second, wider networks, and commanding rudder angle instead of rudder rate. Curricula then scaled one PPO policy up to race courses.

### 1:27 — Page 5, results
> Upwind, PPO went from zero of 150 to 450 of 500 held-out runs, on nine of ten seeds. It finishes faster than the planner, 40 seconds against 49, at a third of a millisecond per decision instead of 150. SAC learns too, but on fewer seeds, and it transfers worse. The same recipe now finishes about 85 percent of unseen race courses. It still capsizes in strong wind: that is the open problem. Thank you.

*Stop talking. Go to page 6 (the backup index) and wait for the first question.*

If a take runs long, cut in this order: the reward parenthesis (page 3), then
"here they never tack" (page 4). The navigation-planner result is on page 5 but
not spoken; say "and it follows a navigation planner's paths" only if you are
ahead of time.

## The three hooks, and where their answers are

Each of these sentences is in the talk on purpose: it invites a question you have
data for.

| Sentence in the talk | Question it invites | Show |
|---|---|---|
| "The fix was not the algorithm. It was four learner-side choices." | Which one mattered, and why? | B6 (page 12), then B5 (11) |
| "SAC learns too, but on fewer seeds, and it transfers worse." | Is SAC not the more sample-efficient one? | B8 (page 14) |
| "It still capsizes in strong wind." | Why, and what would you do? | B12 (page 18), then B14 (20) |

## Question → backup page

The answers are in [`final-prep-plan.md`](final-prep-plan.md) §6 (IDs in the last
column). Answer first, then show the slide; do not read it out.

| If asked about | Show | Page | Plan §6 |
|---|---|---:|---|
| PPO: the clipped objective, GAE, implementation tricks, KL, TRPO | B1 | 7 | A1–A5 |
| SAC: soft target, twin critics, target networks, temperature, reparameterization | B2 | 8 | A6–A10 |
| The planner: CEM, its cost, model-based or model-free | B3 | 9 | A12–A14 |
| Reward, shaping, the discount, time limits | B4 | 10 | C1, C2, B7 |
| What the policy sees and outputs; input scaling; the action hold | B5 | 11 | B3, C3, C4, D2 |
| Which of the four changes mattered | B6 | 12 | B2–B5 |
| The timeout trap; why a curriculum | B7 | 13 | B6, B8 |
| PPO against SAC; on-policy against off-policy | B8 | 14 | A15, B8, B9 |
| The deadly triad; critic blow-up; LayerNorm; a value tail for MPC | B9 | 15 | A11, B13 |
| Exploration: why white noise fails | B10 | 16 | B4 |
| Generalization; did you overfit the test set | B11 | 17 | B10, B11 |
| What fails on race courses; capsizes | B12 | 18 | B14–B16 |
| Seeds, held-out sets, "post-hoc", is the code yours | B13 | 19 | D1, D4–D6 |
| Limits, a real boat, why no world model | B14 | 20 | D2, D3, D7, D8 |

Three numbers that are on no main slide and get asked: the approximate KL and
clip fraction (B1), SAC's temperature (B2), and the planner's work per decision,
K·I·H·10 physics steps (B3).

## Presenting and rebuilding

```bash
cd docs/final-presentation
make                                    # build/main.pdf
evince --presentation build/main.pdf    # or the room's viewer
make clean                              # remove build/
```

Needs TeX Live with beamer, `adjustbox` (`texlive-latex-extra`) and `latexmk`.
Nothing is re-plotted: the figures are the milestone reports' own
(`../ese3990/figs/`) and the midterm deck's `u_tracks.png`. `main.tex` crops
their title strips, which carry internal names, and writes its own labels over
them. If a report figure is regenerated with a different layout, check pages 4,
5, 12, 13, 16 and 18: the crops and labels are positioned by fraction of the image.

To jump during questions, either click a line of the index on page 6 (the orange
code in every backup title links back to it), or type the page number in the
viewer. Test both on the machine you will present from.

## Words the slides use instead of the project's internal names

| On the slides | In the reports and code |
|---|---|
| the upwind task; across the wind | task U; task R (reach) |
| midterm configuration; final configuration | the M4/M4U setup; the M6 tuning setup |
| set-point actions; rate actions | target head; rate head |
| input scales from random runs; fixed scales | calibration normalization; `FIXED` |
| check runs | the training-distribution pilot panel |
| shifted conditions | the shift split |
| a new held-out set, scored once | `fresh`, `fresh2` |
| channel, two tacks | M7 |
| any leg, any wind; seeds passing | M8 leg follower; "general" seeds |
| a navigation planner's paths; navigation goals | M9, Nav2 `follow_path` |
| before fine-tuning; fine-tuned; from scratch | M10 main arm; M11 warm arm; M11 from-scratch arm |
| a value at the planner's horizon; LayerNorm rows | M4X X2; X1 and X1b |
| exploration with random noise | M4P probe |

If the professor asks for the source of a number, name the report from the next
table.

## Where each slide's numbers come from

Reports are in `docs/ese3990/`, runs in `runs/ese3990/`.

| Page | Slide | Source |
|---:|---|---|
| 4 | What made learning work | pictures: midterm deck (`u_tracks.png`), `M6_tune_report.md` |
| 5 | Results | midterm column, planner, RuleSailor: `M4U_report.md`; PPO, SAC, times, compute: `M6_tune_report.md`; race courses and open problems: `M11_report.md`; picture: `M10_report.md` |
| 7 | B1 PPO | `experiments/ese3990/ppo.py`; KL and clip fraction: `M4U/main/ppo_U_s0/metrics.jsonl`; log σ and wall-clock: `M6/tune/b9_tgt_k10_h256_s0/log.jsonl` |
| 8 | B2 SAC | `experiments/ese3990/sac.py`; α, entropy, Q: `M6/tune/b5_sac_tgt_h256_s0/log.jsonl`; midterm Q: `M4X_report.md` |
| 9 | B3 CEM-MPC | `M3_report.md` (cost), `M4_report.md` (across the wind, 14 ms), `M4U_report.md` (upwind) |
| 10 | B4 Reward | `experiments/ese3990/sailing.py`, `configs/tasks.json`; failure −3: `M6_tune_report.md` |
| 11 | B5 Interface | `M6_tune_report.md` "What changed"; `m6_tune.py` (`FIXED`, `to_rates`) |
| 12 | B6 Attribution | `M6_tune_report.md` "Attribution", "What did not help" |
| 13 | B7 Channel | `M7_channel_report.md` |
| 14 | B8 PPO versus SAC | `M4_report.md`, `M6_tune_report.md`, `M7_channel_report.md`, `M8_report.md`; wall-clock: the two logs above |
| 15 | B9 Critic, value tail | `M4X_report.md`, `M6_tune_report.md` |
| 16 | B10 Exploration | `M4P_report.md`, `M5_report.md`; λ row: `M6_tune_report.md` |
| 17 | B11 Generalization | `M7_channel_report.md` "Longer channels", `M8_report.md` |
| 18 | B12 Race courses | `M11_report.md` |
| 19 | B13 Protocol | project plan §5, `experiments/ese3990/configs/*_freeze.json`, `experiments/ese3990/tests/` |
| 20 | B14 Limits | `M6_tune_report.md` (stress test), `M11_report.md`, project plan §6 and §8 |

## Checklist before presenting

- [ ] Three takes in a row under 1:55, with a timer.
- [ ] Every spoken number matches page 5: 0/150, 450/500, nine of ten seeds, 40 s and 49 s, 0.3 ms and 147 ms (spoken as "a third of a millisecond" and "150"), 1219/1440 (spoken as "about 85 percent": it is 84.7%, just under the 85% bar), capsizes on 20%.
- [ ] M11, its figures and this folder are committed: the code is inspected against the claims.
- [ ] Page jumps and index links work in the viewer you will use.
- [ ] The PDF is on a USB stick; the reports are open in a browser tab; the web app is running in case you are asked to show the boat.
