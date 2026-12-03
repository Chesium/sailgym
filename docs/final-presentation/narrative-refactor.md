# Narrative refactor: a spine for an RL-theory audience

## Starting notes (as first written)

> conclusions:
>
> PPO & SAC, under appropriate tuning and action setup, it can learn to sail upwind by tacking (going zigzag).
>
> (we should downplay MPC as it is not that important in our course, but we can say that without learning, by simple sampling and simulate ahead, large compute can derive optimal solution within the horizon, which match our intuition)
>
> what tuning? why they works
>
> SAC does have higher sample efficiency than PPO, but it's slower and less consistent.
>
> why? how does it connect to those covered in the lectures (docs/ese3990/slides)

Sections 1–5 answer these notes. Section 6 is the plan for the slides. **The spoken words are fixed in [`narrative-refactor-script.md`](narrative-refactor-script.md):** where this file and the script differ, the script wins, and the slides follow it.

**Course citations** use the notation of [`final-prep-plan.md`](final-prep-plan.md). Each one gives a PDF page, which is the slide number in that deck's viewer:

- **[F p.N]**: [`ESE3990_slides_L1-L13_foundations.pdf`](../ese3990/slides/ESE3990_slides_L1-L13_foundations.pdf)
- **[A p.N]**: [`ESE3990_slides_L14-L19_advanced_topics.pdf`](../ese3990/slides/ESE3990_slides_L14-L19_advanced_topics.pdf)
- **[L20 p.N]**: [`ESE3990_L20_Reward_Design.pdf`](../ese3990/slides/ESE3990_L20_Reward_Design.pdf)
- **[L22 p.N]**: [`ESE3990_L22_RL-Robotics.pdf`](../ese3990/slides/ESE3990_L22_RL-Robotics.pdf)

**Project numbers** come from the reports in `docs/ese3990/` (M4, M4P, M4U, M5, M6 tuning, M7 channel, M8) and the current backup slides B4–B10. Three exceptions are labelled where they appear: the gradient-step counts are arithmetic on the configuration in `experiments/ese3990/m6_tune.py`, the wall-clock ranges and the 64-unit training finish rates are read from the M6 run logs (`runs/ese3990/M6/tune/*/log.jsonl`), and the p-values are computed after the fact.

## 1. The spine

**"The algorithm wasn't the bottleneck; the problem the learner saw was."** This is the talk's closing line. Four changes to the learner's problem, each tied to a lecture idea, made tacking learnable. Once it was learnable, PPO and SAC differed mostly the way on- versus off-policy theory predicts, with one exception (section 4).

The talk sets up one question: **"what made it learnable?"** It replaces the midterm's "should the boat learn or plan?", which put MPC on equal footing with the learners. The grader focuses on algorithms [A p.2].

Fitted to the required 2 minutes (`requirement.txt`), with word counts from the final script:

- **Problem (script page 2: 99 words, about 35 s, 20 s of it over the clip).** Two difficulties are spoken.
  - **The payoff comes late.** The reward is not sparse (B4). Each decision pays −Δt/30 for time plus a shaping term for getting closer to the gate (Φ = −distance/30), with ±10 at the end (upwind contract 2). A tack stalls progress while the time cost keeps running, so it costs reward for seconds before the finish pays it back. The clip shows the speed loss: the boat drops from 1.37 to 0.15 m/s through head-to-wind.
  - **Per-step noise never finds it.** Gaussian noise added to every action is the lecture's default exploration, and it "works OK" [A p.132]. Here independent per-step noise never produced a tack; held noise did in up to 25% of episodes (M4P). The lecture's general form: "a random policy will hit the goal very rarely; that's the only time the gradient is non-zero" [A p.9].
  - **Midterm result:** PPO and SAC both 0/150 on the upwind task.
  - **Not spoken; for Q&A only: the long horizon.** γ = 0.99975 per 20 Hz decision gives 1/(1−γ) = 4,000 decisions, or 200 s, which is the horizon the task needs (the finish is 40–90 s away). The step count is a consequence of acting at 20 Hz, not an intrinsic difficulty: the hold keeps the 200 s objective but makes it 400 bootstrap steps (section 2). No γ sweep was run.
- **Method (script pages 3–4: 152 words, about 55 s).** Say explicitly that **the environment stays fixed and the learner's problem changes.**
  - Fixed: the physics (200 Hz), the 20 Hz rate interface and the reward.
  - Changed, identically for both learners: the decision interval, the input scales, the action head and the network width. The two-tack curriculum is PPO-only and is left to Q&A (B7).
  - The current problem slide says "two rates, 20 times a second". That describes the environment's interface, not what the final policies output.
- **Results (script page 5: 88 words, about 30 s):** section 4, ending on the spine line. MPC gets one sentence, on script page 3 (section 3).

## 2. Conclusion 1: what tuning, and why it works

### Mechanism, lecture hook and evidence for each change

Rows follow the order of the talk.

| Change | Lecture hook | Why it works | Evidence |
|---|---|---|---|
| **0.5 s hold** (the policy decides at 2 Hz; its output is held for 10 decisions, while the simulator and the inner loop still run at 20 Hz) | GAE as TD(λ) in the policy gradient, trading bias for variance [F p.514–516]; Gaussian action noise as exploration [A p.132]; the deadly triad [F p.439], [A p.96]; n-step targets [F p.229–232] | **Exploration:** independent noise at every step averages out. Over 10 steps the rudder moves √10 ≈ 3× less than under one held sample, and the hull filters out the rest. **Credit assignment:** the 200 s objective is 4,000 bootstrap steps at 20 Hz and 400 with the hold. GAE looks about 1/(1−γλ) ≈ 20 steps ahead: 1 s at 20 Hz, shorter than a tack, so the advantage falls back on a poor critic (bias). Raising λ buys reach at the cost of variance. With the hold, λ = 0.95 already looks 10 s ahead. **SAC's critic:** 10× fewer bootstrap steps over the same horizon. A block transition carries Σγⁱrᵢ and γ¹⁰, an n-step target with the action held | No 20 Hz configuration ever learned (0/4 seeds around the final configuration; λ = 0.995 didn't help either). Per-step white noise never produced a tack; held noise did in 11–25% of episodes (M4P). SAC's max \|Q\| fell from thousands to about 11 (B9) |
| **Fixed input scales** (replacing mean/std of random runs, clip ±5) | "PPO implementation matters": observation normalisation and clipping to [−5, 5] [A p.59]; generalising from seen states to unseen ones [A p.128] | **The lecture's trick, and it backfired.** The statistics came from a random policy's states. Clipped at ±5σ, the states that matter (the other tack, the last 12 m before the gate) all became one constant input, so the network couldn't tell them apart | 0/2 vs 3/5 seeds with rate actions; 1/2 vs 9/10 with set-points. A good Q&A point: a lecture trick plus its failure mode |
| **Set-point actions plus a proportional controller** (the policy outputs rudder angle and sheet length; a fixed loop converts them to rates every 0.05 s) | Action space choice: "PD is extremely common", a low-level controller "increases control bandwidth", "faster learning" (Peng & van de Panne 2017) [L22 p.17]; "end-to-end is often a myth" [L22 p.16] | Noise on a set-point perturbs a position. Noise on a rate accumulates into a random walk. This is the robotics idea of a policy over joint targets | 2/5 vs 9/10 seeds, but replaceable by a smaller initial σ (rate actions with log σ −1.5: 5/5). That confirms the mechanism is the noise scale |
| **2×256 width** | Function approximation [F p.398 ff.] (a weak link to the lectures) | Empirical stability. At 64 units the evaluated policy (the mean action) swung between checkpoints while the trained policy kept improving: seed 1 scored 32, 24, 7 and 40 of 40 at 7–10M, while its training finish rate rose 27% → 48% → 81% → 94%. So it isn't catastrophic forgetting: the trained policy never got worse. The logs hold no KL or value loss to say more | 1/5 vs 9/10 seeds held 40/40 |
| **Curriculum** (two tacks between walls; PPO only, Q&A only) | Reward-design tip: start sparse, and if exploration fails add structure [L20 p.49]; automatic curricula [L22 p.14, p.24]; RL "sticks to whatever solution it initially finds" [A p.140]; PPO collapse and entropy regularisation [A p.56] | **Local optimum:** failure (−10) < timeout (≈ −4). PPO learns to hover, σ shrinks, and it never tries a tack again. A 10× entropy bonus didn't help | PPO 0/10 → 9/10 seeds (at 40M decisions). SAC learned without the curriculum (4/10) and failed with it (0/5) |

### Which change mattered most

The M6 study changes one factor at a time around the final configuration, so it isn't a factorial design. Read it as leave-one-out from the final configuration (9/10 seeds learned). The p-values are two-sided Fisher exact tests, computed after the fact.

| Choice removed | Seeds learned | p vs 9/10 |
|---|---|---|
| 0.5 s hold | 0/4 | **0.005** |
| 2×256 width | 4/5 reached the bar, but only 1/5 stayed at 40/40 | 1.0 for reaching it; **0.017** for staying |
| Fixed scales | 1/2 (rate actions at 64 units: 0/2 vs 3/5, p 0.43) | 0.32 |
| Set-point actions | 2/5 at the same initial noise, 5/5 with a smaller initial σ | 0.077 |

**Ranking:** hold > width > scales > set-point. Only first place is solid, and it is the only ranking the talk states ("the most important turns out to be holding each action"). Places 2–4 are better presented as tiers.

- **Hold:** the only clearly necessary choice, but not enough on its own (M5: 0 finishes with the hold alone).
- **Width:** it doesn't decide whether a seed ever learns. It decides whether the seed stays learned.
- **Scales:** the strongest causal story, but only 2 seeds per arm. Hold plus scales is the smallest pair that ever learned from the midterm setup (3/5).
- **Set-point:** replaceable by a smaller initial σ.
- **Interactions exist.** Scaling is necessary with rate actions but only helpful with set-points, so "ranking" overstates what the data show below first place.

## 3. MPC, downplayed

The talk gives it one sentence (script page 3): *"A baseline MPC planner with the true model confirms the task is solvable."* Everything below is for Q&A.

- **The horizon must cover the tack:** a 2 s horizon fails (0/60), 8 s succeeds (60/60) at 147 ms per decision.
- **Don't say "optimal".** CEM is an approximate sampling optimiser [A p.120] and uses the true model. Say "near-optimal within the horizon, given a perfect model".
- **Lecture hooks:**
  - decision-time planning: "don't commit to a plan, but continually re-plan" [A p.199];
  - "the worse the model, the shorter the time between replanning" [A p.200];
  - "isn't replanning expensive?" [A p.201];
  - background vs decision-time planning [A p.202–207].
- **A learned policy is planning paid for at training time:** 0.3 ms vs 147 ms per decision. In the two-tack channel, every learned policy sails the route the planner found (M7).
- **One planner result connects to the algorithms.** Giving the 2 s planner a learned V(s_H) fails (0/60), because the planner maximises over the value's errors (B9). This is the same failure as an actor exploiting critic overestimation [A p.133].

## 4. Conclusion 2: SAC vs PPO

### What the talk claims, and the evidence

| Spoken (script page 5) | Evidence |
|---|---|
| "both PPO and SAC learn to tack" | At 10M decisions: PPO 9/10 seeds (450/500 test), SAC 4/5 (183/250 test) |
| "they differ mostly the way on- versus off-policy theory predicts" | "Mostly" because of the single-tack row below |
| "SAC reuses each sample hundreds of times" | About 256 uses per transition against PPO's 4 (next subsection) |
| "on a harder channel with two tacks it learned where PPO did not" | Same recipe, 10M: SAC 4/10 seeds, PPO 0/10 (M7). That replay keeps rare successes is a hypothesis, not isolated, which is why the talk doesn't say "so" |
| "on the single tack it learned later" | At 4M: PPO 7/10 seeds vs SAC 1/5 (test 293/500 vs 45/250); first 40/40 at 3–9M vs 6–10M |
| (timing note) | SAC's first 40/40 dates are from the M6 run logs: seeds 0 and 3 reach it at the 6M checkpoint, seed 2 at 10M. The M6 report's prose says 7M for seeds 0 and 3 |
| "it takes over a hundred times more gradient steps" | About 1M vs about 7,800 per 10M decisions (128×) |
| "samples are cheap, and PPO trains three times faster" | Per 10M decisions: PPO 13.5–17.9 min (CPU, 16 environments), SAC 46.9–52.8 min (GPU). Different hardware |
| "Overall, the algorithm wasn't the bottleneck; the problem the learner saw was." | Sections 1–2 |

### The wider picture, for Q&A

"SAC has higher sample efficiency" is not true on every task:

| Task | Who used fewer samples |
|---|---|
| Reach, midterm configuration, 1M decisions | **SAC**: 3/3 seeds vs 0/3 (test 117/150 vs 0/150) |
| Upwind, one tack, final configuration | **PPO**: at 4M, 7/10 seeds vs 1/5 (test 293/500 vs 45/250); first 40/40 at 3–9M vs 6–10M |
| Channel, two tacks, same recipe | **SAC**: 4/10 at 10M vs 0/10 (PPO needed the curriculum: 9/10 at 40M) |
| Any leg | SAC 6/10 seeds and 1370/1500 test on 50M; PPO 9/10 and 1425/1500 on 168M. Not a matched comparison: budgets were set differently by design, and SAC's final recipe also differs (2×512, 1 s holds; M8 report). In the frozen-configuration learning curves (`M8_curves.png`) SAC rises faster early and then plateaus: no SAC seed finished a dead-upwind validation leg (0/12 each) |

The reach comparison ran in the midterm configuration, which later proved to block PPO in particular (no hold, scaling from random runs).

### Why SAC uses fewer samples: data reuse

- With one gradient update per transition, batch 256 and a 400k buffer, each transition is sampled about 400k × 256 / 400k = **256 times** over its life in the buffer.
- PPO uses each transition in **4** minibatch steps (4 epochs) and then discards it.
- Lecture hooks: "best sample efficiency is with off-policy methods" [A p.58]; the on-policy bottleneck, "discarding experience after every policy update" [L22 p.25]; the replay buffer [A p.155].
- Replay also keeps rare successes. That is the hypothesis for why SAC learned the two-tack channel without a curriculum (B8), and it isn't isolated.

### Why SAC is slower: compute per sample

- For 10M decisions (1M transitions with the hold), SAC takes about **1M gradient steps** at batch 256, through two critics, the actor and the temperature. PPO takes about **7,800**: 244 updates × (4,096 / 512 minibatches) × 4 epochs. That is roughly 128× more gradient steps, or about 64× more per-sample gradient work given the different batch sizes.
- PPO is limited by the simulator and runs 16 environments in parallel on the CPU. That is the lecture's case for PPO: "parallel environments", "can parallelize data collection easily" [A p.58], and massively parallel PPO [L22 p.24].
- When simulation is cheap, samples are cheap, and wall-clock time matters more: 14–18 min (CPU) vs 47–53 min (GPU) per upwind seed.

### Stability of the update (Q&A only)

The talk makes no consistency claim. At 10M the seed counts are close (9/10 vs 4/5), and the M8 report calls SAC's seeds the more alike (below). If asked about stability:

- **The deadly triad:** off-policy data, bootstrapping and function approximation together [F p.439], [A p.96]. "We can't prove stability or convergence" [A p.105]. At the midterm configuration the critic diverged on every seed: \|Q\| in the thousands against an achievable −22 to +16 (B9).
- **The actor exploits critic errors** [A p.133]. Twin-Q's minimum [A p.134] limits this but doesn't remove it.
- **The learned temperature** [A p.156–157] collapsed to α ≈ 0.001 in the failed runs, which removes the exploration that maximum entropy is meant to keep [A p.148].
- **Run-to-run variance:** a GPU rerun of the failed seed 4 learned by 3M. GPU SAC is not bit-reproducible.
- **PPO, by contrast:** the clipped update keeps the new policy near the old one [A p.48], so improvement stayed steady. All 9 converged seeds held 40/40 at every later checkpoint. The lecture's caveat that the trust region is not strictly enforced [A p.60] is visible only before convergence (the 64-unit seeds, section 2).
- **Transfer:** SAC's weaker transfer upwind (27% vs 90% on shifted conditions) is measured, but the cause isn't isolated. Say exactly that.
- **M8's opposite reading:** on the any-leg task the M8 report says "SAC is very consistent across seeds; PPO is not" for its frozen-configuration runs (validation per seed: SAC 37–42/60, PPO 3–43/60). SAC's seeds are bunched because every one is stuck below the beat. If "consistency" comes up, define it as **the fraction of seeds that reach the task**, not curve spread.

### A unifying line for Q&A

*"PPO keeps its surrogate valid by staying close to the data-collecting policy (state ratio ≈ 1, [A p.42–46]) and pays by throwing data away. SAC avoids the state ratio by learning Q off-policy and pays with bootstrapping instability. Our results show both costs."*

## 5. Conclusions (three bullets)

1. **The algorithm wasn't the bottleneck; the problem the learner saw was.** Holding each action for half a second was decisive; fixed input scales, set-points and a wider network helped.
2. **PPO and SAC differ mostly as on- versus off-policy theory predicts.** SAC reuses each sample hundreds of times and learned the two-tack channel where PPO didn't. On the single tack it learned later, and with cheap samples PPO's hundred-fold fewer gradient steps make it three times faster.
3. **A planner with the true model shows the task is solvable.** For Q&A: it costs about 500× the compute per decision, and a learned policy is that planning paid for once, at training time.

## 6. Plan: adjusting the slides to the final script

### 6.1 Principles

- **The script is fixed** ([`narrative-refactor-script.md`](narrative-refactor-script.md), timed under 2 minutes). Every main-slide element either shows what is being said at that moment or is the evidence for it. Nothing on a main slide needs a sentence of its own.
- **Algorithm comparisons and tuning effects are the results; end-task numbers are the evidence.** Race courses, Nav2 and capsizing stay in the backups.
- **Spoken numbers are rounded; the slide carries the exact ones** ("hundreds of times" next to ≈256 vs 4).
- **Keep the B-labels.** Q&A notes and `final-prep-plan.md` §6 refer to them, so reorder the index instead of renumbering.
- **Each main slide plants a "why?"** that a backup answers with data and a lecture hook (6.6).
- **Keep the deck's conventions:** no internal milestone names on slides, titles written as takeaways, figures from the reports (no re-plotting unless 6.5 says so), and every number traceable in `script.md`'s source table.

### 6.2 Main frames

The script's "Page 2" spans three frames: the title, the clip and the problem slide. Inserting the clip frame shifts every later beamer page by one (21 → 22 pages); the B-labels and `\pageref` numbers update themselves, but prose that says "page 2–5" (`script.md`, `final-prep-plan.md`) needs updating.

| Frame | Spoken over it | Content | Change from now |
|---:|---|---|---|
| 1 Title | "Hi, I'm Shimin. My project asks whether RL can learn to sail upwind." | Unchanged | The intro line moves here (6.9) |
| 2 Clip | "This is the simulator I built … and per-step random noise never produces one." (about 60 words over the 20 s clip) | Google Slides: the video, playing automatically. Beamer: a placeholder with a still from the clip (at 8.6 s, mid-tack: `figs/clip-still.png`) and the caption "Manual sailing in the simulator, 20 s" | New. The placeholder keeps both decks' page numbers identical and is the fallback if the video fails (6.10) |
| 3 Problem | "Three weeks ago, PPO and SAC both scored zero. But now they work. Let's see what made it learnable!" | **Title:** "Tacking costs reward now and pays off later; per-step noise never finds it". **Left:** the no-go diagram with a tack path. **Right:** two bullets, the two difficulties just spoken over the clip (section 1). **Bottom line:** "Midterm, upwind: PPO 0/150, SAC 0/150". **Question box:** "What made it learnable?" | Drops the learn-vs-plan question. The planner's 150/150 and the "two controls, 20 times a second" bullet move to frame 4; the long horizon moves to Q&A (B4) |
| 4 Method: what's fixed | Script page 3 | **Title:** "The environment stays fixed; the learner's problem changes". **Top:** promote B5's pipeline diagram (17 inputs → policy, every 0.5 s → proportional controller, 20 Hz → simulator, 200 Hz). Mark the fixed part (simulator, reward, 20 Hz rates) and the changed part (inputs, decision interval, set-points, width). **Below:** two boxes. PPO: "on-policy, GAE; clipped update; discards data after each update". SAC: "off-policy; replay, twin critics, learned temperature". **One line:** "Both get the same four changes". **Footer:** "Baseline: CEM planner with the true simulator, no learning: 150/150, so the task is solvable" | MPC goes from a third column to the footer. "Same output, two rates at 20 Hz" becomes the fixed interface |
| 5 Method: four changes | Script page 4 | **Title:** "Four changes to the learner's problem; the half-second hold matters most". **Left:** a 4-row table in spoken order (next table). **Right:** the before/after track pictures, stacked, captions beside them. Midterm: a white-background crop made by `figs/whiten.py`. Now: `figs/fleet_poster.png`, the last frame of `figs/fleet.gif` (6.5) | The "Then curricula scale…" line about race courses is dropped |
| 6 Results | Script page 5, up to "…the problem the learner saw was." | **Title:** "Both learn to tack, and differ mostly as on- vs off-policy theory predicts". **Left:** the PPO-vs-SAC table below. **Right:** learning curves on the same axes, cropped from `M6_tune_curves.png` panels 1 (PPO, 10 seeds) and 5 (SAC, 5 seeds); they show "learned later". **Bottom banner:** "The algorithm wasn't the bottleneck; the problem the learner saw was." **Footnote:** "PPO learns the channel with a curriculum: 9/10 at 40M (B7)" | Replaces the end-task results table and the race-course picture. The race-course numbers and the "Open: capsizes" line move to B12 |
| 7 Bonus | "Also as a bonus the policy works well with a nav 2 path planner. Thank you." Then stays up, looping, through Q&A | **No title, no text** (`[plain]` frame). One full-slide picture: top row, the two Nav2 worlds (lake with islands; two basins joined by a channel), the boat sailing goal to goal, each goal turning from red to green when reached; bottom row, four fresh race courses (windward-leeward, triangle, trapezoid, random), each sailed to the finish. Beamer: `figs/bonus_poster.png`; Google Slides: `figs/bonus.gif` | New. Numbers stay on B12 (Nav2 90/100 for the fine-tuned arm); nothing on the slide claims a rate |

Frame 5 table, in spoken order:

| Change | What it does | Without it (seeds learned) |
|---|---|---|
| **Hold each action 0.5 s** | The policy decides at 2 Hz, the simulator stays at 20 Hz; noise no longer averages out | 0/4 |
| **Fixed input scales** | Statistics from random play had clipped the states after a tack | 1/2 |
| **Set-points, not rates** | Target rudder angle and sheet length; a proportional controller tracks them | 2/5 at the same noise |
| **2×256 networks** | Learned policies stay stable | 1/5 stable (4/5 reach the bar at some check) |

Frame 6 table, in spoken order:

| | PPO | SAC |
|---|---:|---:|
| Single tack, 10M: seeds learned | **9/10** | 4/5 |
| Uses of each sample | 4 | **≈256** |
| Two-tack channel, same recipe: seeds learned | 0/10 | **4/10** |
| Single tack, 4M: seeds learned | **7/10** | 1/5 |
| Gradient steps per 10M decisions | **≈7.8k** | ≈1M |
| Wall clock per seed, 10M decisions | **14–18 min** (CPU) | 47–53 min (GPU) |
| Any leg, 2M: check runs of 40 (added later, not spoken) | 0–13 | **19–24** |
| Largest value estimate, midterm (added later, not spoken) | **in range** | >2k |

The last two rows were added after the script was fixed, as the two differences that do not depend on seeds, recipe or budget. Sources:

- **Any leg, 2M:** `runs/ese3990/M8/train/m8_ppo_s0–9` and `m8_sac_s0–4` (`log.jsonl`, the check nearest 2M decisions), both in the configuration of `M8_freeze.json`. Per seed: PPO 3, 1, 1, 0, 13, 1, 0, 0, 1, 3; SAC 24, 23, 19, 22, 24. At 5M: 0–18 against 26–28; at 10M: 0–27 against 27–31.
- **Largest value estimate:** SAC's max |Q| per seed is 4,166 / 2,223 / 5,040 (`M4X_report.md`), against feasible returns of −22.3 to +15.7. PPO's values were not logged; its value loss never exceeded 0.35 on seeds 0–2 (`runs/ese3990/M4U/main/ppo_U_s*/metrics.jsonl`), so "in range" is an inference.

The reach row, test and shifted counts move to B8.

### 6.3 Narration

[`narrative-refactor-script.md`](narrative-refactor-script.md) is the source of truth and is not copied here.

| Script page | Frames | Words | Required slot |
|---|---|---:|---|
| 2 | 1–3 | 99 (about 60 over the clip) | Problem, 30 s |
| 3–4 | 4–5 | 53 + 99 | Method, 1 min |
| 5 | 6 | 88 | Results, 30 s |

- **The clip:** start it on "This is the simulator". "Turn through the wind and lose speed" comes about 11 s in, between the clip's two tacks: the first at 7–10 s (1.37 → 0.15 m/s through head-to-wind), the second at about 13–14 s (1.47 → 0.53 m/s). Either is fine to point at.
- **If a take runs long, cut in this order:** "The thing is,"; "But now they work."; "It's written in Rust, so it's really fast."

### 6.4 Backup slides

**Short backups for the Google deck (G1–G3, PDF pages 8–10, right after the bonus frame).** The Google deck has room for only 1–3 backups, so three condensed frames cover the likely algorithm questions; B1–B14 stay unchanged after them for the full PDF (and an office follow-up). If only one fits, keep G1; if two, G1 and G2 (G3's headline numbers are already on frame 6). G1–G3 carry lecture page references but no "Full: B…" pointers, since those slides are not in the Google deck.

| Frame | Title | Condenses | Questions it answers |
|---|---|---|---|
| G1 | PPO and SAC as implemented: a held action is one transition | B1, B2 pseudo-code side by side; settings in two lines; B4's reward formula in one line | PPO objective, SAC target, how the hold enters the Bellman target (Σγⁱrᵢ, γ¹⁰), time-limit bootstrapping, potential-based shaping |
| G2 | Why the half-second hold matters most | B10 (exploration probe, √10), GAE window, 4,000 → 400 steps, n-step view; B6's leave-one-out table with p-values | Why action repeat helps; is it a different γ; how you know the hold mattered most; forgetting |
| G3 | PPO versus SAC: data reuse, compute and stability | B8's table cut to four rows; reuse and compute; B7's timeout trap in one bullet; B9's critic-scale numbers; the unifying line as a banner | Why off-policy didn't win upwind; SAC instability (deadly triad); why PPO needed a curriculum |

What G1–G3 leave out, to answer aloud: MPC (2 s fails 0/60, 8 s 60/60 at 147 ms; a learned V tail fails), generalisation and race courses (the bonus GIF is on screen; B11, B12), the protocol (B13), limits (B14).

**Full backups (B1–B14, after G1–G3).**

| Backup | Change |
|---|---|
| **Index** | Group the lines without renumbering: **Algorithms** (B1, B2, B8, B9, B10); **Tuning effects** (B5, B6, B7); **Task and protocol** (B4, B13); **Planner** (B3); **End task** (B11, B12, B14) |
| **B4 Reward** | Answers "is the reward sparse?": add one line saying it is shaped, and that a tack costs reward until the finish. Add the horizon note: 200 s, 4,000 steps at 20 Hz, 400 with the hold, γ untested |
| **B5 Interface** | Add the lecture links: scaling → "the lecture's observation-normalisation trick [A p.59], and how it failed"; set-points → [L22 p.17]. Takes the before/after track pictures from the current page 4 if they fit; otherwise they go to B6 |
| **B6 Which changes mattered** | The leave-one-out table in section 2: seeds learned, p-values, the ranking, and two caveats (one factor at a time; scaling interacts with the action head). Width row: the seed-1 numbers (eval 32, 24, 7, 40 while training finishes rose 27% → 94%) to answer "forgetting?" |
| **B7 Curriculum** | Now referenced from frame 6's footnote. Unchanged otherwise |
| **B8 PPO vs SAC** | Drop "as the lecture says" and any "less consistent" claim. Carry the rows removed from frame 6: reach at 1M, test and shifted counts, first-40/40 timing. Keep "transfer: measured, cause not isolated" |
| **B9 Critic scale** | Add the deadly-triad citation [F p.439], [A p.96] and the actor-exploits-critic link [A p.133] to the refnote |
| **B10 Exploration** | Add the √10 argument (held vs per-step noise over one 0.5 s block) and [A p.132] |
| **B3, B11, B12, B14** | Unchanged; they move to the end of the index. B12 picks up the race-course and capsize numbers removed from the results slide |
| **Course references** | Optional: one refnote line per backup citing the lecture page (for example "Lecture: deadly triad, L16") (6.9) |

### 6.5 Figures

- **Frame 2 still:** one frame of the clip, mid-tack (done: `ffmpeg -ss 8.6 -i sailgym-demo-20s.mp4 -frames:v 1 -vf "crop=2775:1545:90:150,scale=1920:-2" figs/clip-still.png`, cropped to the app).
- **Frame 6 learning curves:** crop `M6_tune_curves.png` panels 1 and 5 the way the deck already crops (`\adjincludegraphics` with trim), with the deck's own labels. No re-plotting.
- **Optional, only if time allows:** one overlay figure with PPO and SAC panel finishes against decisions on the same axes for the reach, upwind and any-leg tasks, built from the existing `log.jsonl` files. If made, it gets a source row in `script.md` and its script goes in `experiments/ese3990/`.
- **`M4_learning.png`** (reach, SAC vs PPO against decisions and wall time) is a ready-made B8 figure for "is SAC more sample-efficient?".
- **Animated (GIF), made by `experiments/ese3990/final_gifs.py`** (`.venv/bin/python final_gifs.py fleet bonus`, run from `experiments/ese3990/`, about 20 s). Each GIF loops and has a poster PNG, its last frame, which is what Beamer shows. Only trajectory pictures are animated: curves, tables and diagrams carry numbers that must stay readable.
  - `figs/fleet.gif` (480 × 624, 8 s plus 1.5 s hold, 0.3 MB), frame 5: PPO seed 0 at 10M (M6 `b9_tgt_k10_h256_s0`, checkpoint 10004660) re-run on the 50 upwind test conditions. The script asserts 50/50 finish, the frozen test result. All 50 boats leave together, slow at the tack and reach the gate.
  - `figs/bonus.gif` (1600 × 900, 14 s plus 1.5 s hold, 0.5 MB), frame 7: M11 fine-tuned seed 0. Nav2 tracks are the logged positions (`runs/ese3990/M11/nav2/{,channels/}final_m11_warm_s0_trajectory.json`, every 0.5 s; 10/10 goals in both worlds). A goal turns green when the boat first comes within 5 m of it after the previous goal (closest approaches 0.6–3.9 m). Race tracks are replayed from the stored actions (`runs/ese3990/M11/eval/m11_warm_s0.npz`, fresh courses 027, 051, 093, 121, all finished without fouls); the script asserts each replay reproduces the stored final-state hash.
  - Each panel runs on its own clock, scaled so all panels end together, so relative speeds between panels mean nothing. Nav2's planned paths were not logged, so only the sailed track is shown.

### 6.6 Script (`script.md`)

1. Replace the narration with `narrative-refactor-script.md` and update the timeline table to frames 1–6.
2. **Replace the hooks:**

| Sentence in the talk | Question it invites | Show |
|---|---|---|
| "a tack costs reward now and pays off only later" | Is the reward sparse? What's your discount; isn't 4,000 steps the real problem? | B4 |
| "per-step random noise never produces one" | Why not more noise, or an entropy bonus? | B10, B7 |
| "holding each action for half a second: the policy decides twice a second…" | Is that a semi-Markov problem? What happens to the discount and to GAE? | B5, B10 |
| "the old normalisation came from random play, so states after a tack were clipped" | Why did a standard trick fail? | B5, B6 |
| "a simple proportional controller tracks them" | Is it learned? Part of the agent or the environment? | B5 |
| "a larger network seems to be more stable in training" | Unstable how? Catastrophic forgetting? | B6 |
| "on a harder channel with two tacks it learned where PPO did not" | Why? Can PPO learn it at all? | B8, B7 |
| "on the single tack it learned later" | Isn't SAC the sample-efficient one? | B8 |
| "over a hundred times more gradient steps" | Why does that make it slower? Could SAC run in parallel too? | B8, B2 |

   The capsize hook leaves the talk; B12 still answers it if asked.
3. Reorder the question-to-backup table to follow the new index grouping.
4. Update the source rows for frames 3–6 (M4U, M4P, M6 tuning, M7, B8's sources, the M6 run logs for wall clock). Add `m6_tune.py` as the source of the gradient-step and reuse arithmetic.
5. **Spoken-numbers checklist:** "20-hertz"; "half a second", "twice a second"; "zero" (0/150 each); "three weeks ago" (midterm deck, 14 November); "hundreds of times" (≈256 vs 4); "over a hundred times" (≈1M vs ≈7.8k, 128×); "three times faster" (14–18 vs 47–53 min).

### 6.7 Preparation notes (`final-prep-plan.md`)

- **§2:** replace the old spine with section 1 of this file.
- **§6, answers to revise:** A15 (PPO vs SAC: section 4's tables), B2 (the ranking and its p-values), B4 (add the √10 argument and the n-step link).
- **§6, new questions the final script invites:**
  - "Is the reward sparse?" No: time cost plus distance shaping plus ±10 at the end (B4). A tack costs reward relative to holding course, and the finish pays it back.
  - "Isn't the 4,000-step horizon the real problem? Why not lower γ?" The task needs about 200 s; the hold keeps that objective and cuts the steps to 400. A γ sweep was never run; say so.
  - "Was the 64-unit instability catastrophic forgetting?" No: training finishes kept rising through the evaluation dips (section 2). The course uses the term for on-policy methods discarding data [A p.10, p.82].
  - "Why 'mostly'?" On the single tack PPO learned sooner (7/10 vs 1/5 seeds at 4M). Measured; the cause isn't isolated.
  - "Holding the action makes it a semi-Markov problem; is your Bellman target still right?" Yes: Σγⁱrᵢ plus γ¹⁰V(s′), an n-step target with a fixed action [F p.229–232]. Action repeat isn't in the lectures, so anchor the answer on n-step returns.
  - "Why not just raise λ?" λ = 0.995 at 20 Hz didn't learn. A longer reach costs variance, and it doesn't fix exploration.
  - "Why didn't twin-Q stop the critic blow-up at the midterm?" It limits overestimation from the max, not divergence from the triad over a 4,000-step horizon.
  - "Would PPO be as sample-efficient with more epochs?" More epochs move the policy further from the data, which the clip then cancels [A p.48, p.60]. This wasn't tested; say so.
  - "Why not TD3?" SAC is TD3's successor in the lecture [A p.159]. The project tests only SAC; say so.
  - "Is the inner loop part of the agent or the environment?" Part of the agent, fixed and not learned. To the learner it is part of the dynamics.

### 6.8 Order of work and checks

1. Settle the open decisions in 6.9.
2. Add the clip frame and edit frames 3–6 in `main.tex`, then `make`. Check for 23 pages (the bonus frame added 1) and no new overfull boxes, and render frames 2–6 to check the layout.
3. Edit the backups (index, B4–B10) and rebuild with the same checks.
4. Rewrite `script.md` (6.6) and the `final-prep-plan.md` sections (6.7).
5. Check every number on frames 3–6 against `script.md`'s source table.
6. Export to Google Slides (6.10). On the machine that will present, check that the video plays and that jumping to a backup by number works.
7. Do three timed takes in a row in Google Slides' present mode, clip included, each under 1:55.

### 6.9 Open decisions

- **Settled by the script:** the sample-efficiency wording (script page 5) and the race-course result (off the main slides; B12).
- **Settled in `main.tex` (3 December), easy to reverse:** the intro line goes on the title frame; frame 5 keeps the track pair beside the table; lecture page references are on the B5, B9 and B10 refnotes only.
- **Title frame:** retitled to match the script's opening: "Can RL Learn to Sail Upwind?", subtitle "What made tacking learnable for PPO and SAC in Sailgym" (was "Learning versus Planning for Sailboat Control").
- **Backups in the submitted deck:** if the class collects everyone's pages into one shared deck, with a page limit or presented from the instructor's machine, keep the backups in your own copy (Google deck or PDF) on your laptop for Q&A.

### 6.10 Delivery: from Beamer to Google Slides

- **Beamer stays the single source.** The deck is already 16:9 (`aspectratio=169`), Google Slides' default, so each image fills its slide without bars.
- **Export pages 1–10** (title, clip, problem, two method frames, results, bonus, G1–G3); B1–B14 stay in the PDF only.
- **Two builds:** `make` gives `build/main.pdf` without the grey source notes and without slide 5's table note (the version to export); `make notes` gives `build/main-notes.pdf` with them, for your own reference. G1–G3 use muted colours and grey text (`\mutedstyle` in `main.tex`), so they read as apart from the main slides.
- **Export each page as a PNG:** `pdftoppm -png -scale-to 3840 build/main.pdf build/png/p` gives 3840 × 2160 pixels (8.3 MP; Google Slides accepts images under 50 MB and 25 MP). PNG keeps text sharp, and Google Slides doesn't take SVG or PDF pages.
- **Import:** Google Slides has no "one image per slide" import. Either insert by hand (Insert → Image → Upload, then drag it to the slide corners), or build a PPTX with one full-slide image per page and use File → Import slides. The PPTX route is a short script and pays off if the deck is exported more than once.
- **The clip:** the mp4 is 58.7 MB at 2880 × 1800 with no audio track. Re-encode it before uploading so it streams without buffering on classroom Wi-Fi. `./export-google.sh` does this (same crop as the still, 1920 × 1068, 30 fps, H.264 CRF 28, fast start: about 8 MB) together with the PNGs and GIFs, into `google-slides/`, each file named by the slide it goes on. Upload it to Drive, use Insert → Video → Google Drive, set Format options → Play automatically, and size it to the slide (it is 16:10, so it leaves a thin bar on a 16:9 slide unless cropped). It replaces the placeholder image on frame 2.
- **Sharing:** a Drive video plays only for viewers who can open the file. If the deck is presented from another account, set the video to "Anyone with the link can view" and test it from a signed-out window.
- **What images lose:** beamer's hyperlinks (backup index → B-slides) and searchable text. In present mode, typing a slide number and pressing Enter should jump to that slide (check it once); with the placeholder frame, the index's page numbers match the Google deck. Linking transparent shapes over the index rows is optional.
- **Speaker notes:** paste each frame's script lines into its notes if you present with presenter view.
- **GIFs:** on frames 5 and 7, insert the GIF (Insert → Image → Upload) on top of the pasted page image, at the poster's position and size; Google Slides plays and loops GIFs on its own, in edit and present mode. Frame 7's GIF is the whole slide, so it simply replaces the page image. On frame 5 the poster sits inside the page image; place the GIF over it (same aspect ratio, 480 × 624), or export frame 5 once with the poster area blank. Both GIFs are under 1 MB.
- **Every text fix means re-exporting and replacing images,** so do the Google step last, once.
