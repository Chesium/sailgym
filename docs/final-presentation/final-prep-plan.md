# Final presentation: preparation plan

**Written 2026-12-02 for the Dec 3 final presentation** (2 min talk + 4 min questions; see [`requirement.txt`](requirement.txt)).

**Built 2026-12-03:** the slides are [`main.tex`](main.tex) (`make` writes `build/main.pdf`: title, 4 main slides, a backup index, B1–B14) and the narration with the question-to-slide map is [`script.md`](script.md). Where they differ from §3 and §4 below, they are the current version. The slides use no internal names (M4U, M11, task U, panel, fresh …); `script.md` maps the slide wording to the report names and lists each slide's sources.

Slide references use the same notation as the code comments: **[A p.N]** is a PDF page of [`ESE3990_slides_L14-L19_advanced_topics.pdf`](../ese3990/slides/ESE3990_slides_L14-L19_advanced_topics.pdf), **[F p.N]** of the L1–L13 foundations deck, and **[L20/L21/L22 p.N]** of the three later decks.

## 1. What this presentation is really graded on

The intermediate video was graded on the story. This one is graded on the questions. Three lines from the course material set the strategy:

- "Grade will be based on how confidently you answer my questions." [A p.3]
- "Your code will be inspected to verify that it matches the claims made." [A p.4]
- "The more interesting is your project, the more time I will spend asking questions about it (that's under your control!)" (`requirement.txt`). The questions otherwise focus on "the second part of the class (algorithms)", which is the L14–L19 deck, titled "Part 2: From Abstraction to Algorithms" [A p.2].

What follows from that:

1. **The 2-minute talk is a steering device.** Its job is to make the instructor ask about *your* PPO, SAC and MPC results, where you have eleven milestones of evidence, instead of generic lecture questions. So the talk should plant two or three claims that invite a "why?" you can answer with data.
2. **Spend about a quarter of the time on slides and script, and the rest on answering questions aloud.** Four slides are enough for two minutes. The backup slides matter more, because they are the notes you are allowed to show during the four minutes.
3. **Every number must be exact and traceable**, and every post-hoc result must be called post-hoc. Saying "this missed its own bar, and here is why" reads as confidence. A number that the code does not reproduce reads as the opposite.

## 2. The story: one spine, three hooks

You have far more material than fits: R, U, demonstrations, M4X, M4P, M5, M6, the channel, the leg follower, Nav2, race courses and the skill school. Showing all of it in two minutes would leave nothing memorable. I suggest one spine:

> **A boat that cannot sail straight upwind has to tack. At the midterm, planning could do it and learning could not (0/150). The algorithm was not the problem: four learner-side choices were. With them, from-scratch PPO finishes 450/500 held-out runs, faster and about 500× cheaper per decision than the planner, and the same recipe scales to race courses, where it still capsizes in strong wind.**

The upwind task (U) is the right centre because it has the cleanest evidence: pre-frozen held-out sets, 10 seeds, exact replay, and a direct before/after against your own midterm numbers. M7–M11 appear as one line and one picture ("it scales, and here is what still fails").

Plant these hooks in the talk. Each one has a prepared answer in §6:

| Hook (say it in the talk) | Question it invites | Where the answer is |
|---|---|---|
| "The fix was not the algorithm; it was four learner-side choices." | Which one mattered, and why? | §6 B2–B5, backup B6 |
| "PPO ended up more consistent than SAC, the opposite of my midterm." | Why? Is SAC not more sample-efficient? | §6 A15, B8, B9, backup B8 |
| "It still capsizes in strong wind." | Why, and what would you do? | §6 B14–B16, backup B12 |

Keep out of the two minutes, and put on backup slides instead: the demonstration arms, M4X, M4P, M5, the Nav2 details, and every table with more than four rows.

## 3. Slides

### Main deck: 4 slides, 30 s each

| # | Time | Title (write it as the takeaway) | Content | Source |
|---|---|---|---|---|
| 1 | 0:00–0:30 | A boat cannot sail straight upwind: it has to tack | The no-go-zone diagram. The question. The two controls. | Frame 2 of the intermediate deck ([`main.tex:148`](../intermediate-presentation/main.tex)) |
| 2 | 0:30–1:00 | One simulator, one contract, three controllers | Three columns: PPO, SAC, CEM-MPC, one line of mechanism each, "own implementation". Footer: 17 true-state features → 2 rates at 20 Hz; the reward formula; frozen validation/test/shift sets; exact replay. | Merge frames 3–4 of the intermediate deck |
| 3 | 1:00–1:30 | What made learning work: the learner's interface, then curricula | Left: the before/after picture pair, the midterm tracks (both learners sail off on a reach and never tack) beside the tuned PPO tracks (50/50). Right: the four changes (input scaling, 0.5 s action hold, 2 × 64 → 2 × 256, rate → set-point head). Footer, one line: one tack → channel (width curriculum) → any leg → Nav2 paths → race courses (building blocks). | [`u_tracks.png`](../intermediate-presentation/figs/u_tracks.png), [`M6_tune_tracks.png`](../ese3990/figs/M6_tune_tracks.png); [M6 tuning report](../ese3990/M6_tune_report.md) "What changed" |
| 4 | 1:30–2:00 | Learning now matches the planner upwind, at 1/500 of the cost per decision | Left: the table below. Right: one race-course picture. One red line: "Open: capsizes at 7–10 m/s (20%), obstacles (44%)". | One finished panel cropped from [`M10_tracks.png`](../ese3990/figs/M10_tracks.png) (the triangle, fresh-050), captioned "M10 policy": the red line quotes M11, which is fine-tuned from it |

Table for slide 4 (upwind gate, held-out test set):

| Controller | Midterm | Now | Finish time | Cost per decision |
|---|---:|---:|---:|---:|
| PPO, from scratch | 0/150 | **450/500** (9 of 10 seeds perfect) | 40 s | 0.3 ms |
| SAC, from scratch | 0/150 | 183/250 (4 of 5 seeds) | — | — |
| CEM-MPC, 8 s horizon, true model | 150/150 | 150/150 | 49 s | 147 ms |
| RuleSailor (hand-written) | 38/50 | 38/50 | 73 s | ~0 |

Put "3 seeds × 50" and "10 seeds × 50" in small print under the table so the denominators are not questioned.

### Backup deck: your notes for the four minutes

Number them and learn the numbers, so "let me show you" takes two seconds. P0 slides are reuse and should be built first.

| # | Pri | Slide | Answers |
|---|---|---|---|
| B1 | P0 | PPO pseudo-code and my settings (intermediate frame 5, updated to the M6 configuration) | §6 A1–A5 |
| B2 | P0 | SAC pseudo-code and my settings (frame 6) | A6–A11 |
| B3 | P0 | CEM-MPC pseudo-code, cost K·I·H·C, latency against the 50 ms budget (frame 7; [`M4U_mpc_cost.png`](../ese3990/figs/M4U_mpc_cost.png)) | A12–A14, B13 |
| B6 | P0 | Attribution table for the four changes, and "what did not help" ([`M6_tune_curves.png`](../ese3990/figs/M6_tune_curves.png)) | B2–B5 |
| B8 | P0 | PPO versus SAC scoreboard: seeds passing and shift, for R, U, channel and leg follower | A15, B8, B9 |
| B4 | P1 | Reward, potential shaping, γ, and terminal versus time-limit handling | C1, C2, B6, B7 |
| B5 | P1 | Interface: features, fixed scales, set-point head, action hold | C9, C10, D2 |
| B7 | P1 | Timeout trap and the width curriculum ([`M7_channel_curves.png`](../ese3990/figs/M7_channel_curves.png)) | B6, B8 |
| B12 | P1 | Race scorecard and failure modes by wind band ([`M11_fig_scorecard.png`](../ese3990/figs/M11_fig_scorecard.png), [`M11_fig_wind.png`](../ese3990/figs/M11_fig_wind.png)) | B14–B16 |
| B9 | P2 | SAC critic scale; LayerNorm did not fix it; the value tail was exploited (M4X) | A11, B13 |
| B10 | P2 | Exploration probe ([`M4P_tack_grid.png`](../ese3990/figs/M4P_tack_grid.png)) | B4 |
| B11 | P2 | Generalization: memorized route → leg-frame inputs → fresh held-out sets | B10, B11 |
| B13 | P2 | Evaluation protocol: frozen splits, fresh sets, exact replay, "post-hoc" labels | D1, D4, D5 |
| B14 | P2 | Limits and next steps: privileged state, simulation only, why no BPTT | D2, D3, D7 |

### How to build it

Copy the beamer preamble and `Makefile` from [`docs/intermediate-presentation/`](../intermediate-presentation/) and point `\includegraphics` at `../ese3990/figs/`. All the figures already exist; do not run or plot anything new. The report figures are multi-panel with small text, so on the main slides show one panel each: crop with `\includegraphics[trim=..., clip]` instead of re-plotting (`M10_tracks.png` is eight panels and unreadable whole). The backup figures can stay whole. No video: every saved clip is from the midterm runs, and the before/after track pair on slide 3 carries the same point without a playback risk. The only new content is three small tables (slide 4, B6, B8), typed by hand from the reports with the source file in a footnote. No live demo inside the two minutes; keep the web app open in another window in case you are asked to show the boat.

## 4. Script draft (about 270 words; 1:55 at 140 words a minute)

**0:00 Problem (slide 1)**

> A sailboat cannot sail straight into the wind: within about 45 degrees it stalls. To reach a mark upwind it must zig-zag, and every turn through the wind, a tack, loses speed before it pays off. I control two things only: rudder rate and sail rate. My question: should the boat learn this, or plan it at every step, and what does each cost?

**0:30 Method (slides 2 and 3)**

> Everything runs in my Rust simulator under one contract: the same two actions, the same reward (a time cost, plus or minus ten at the end, and potential shaping), and held-out conditions that replay bit for bit. I implemented three controllers. PPO: on-policy, clipped objective, GAE. SAC: off-policy, twin critics, learned temperature. CEM-MPC learns nothing: at every decision it forks the true simulator, samples thirty-two plans and executes the first action.
>
> At the midterm, neither learner finished the upwind task once. The fix was not the algorithm. It was four learner-side choices: fixed input scaling, holding each action for half a second, wider networks, and commanding rudder angle instead of rudder rate. Curricula then scaled one PPO policy up to race courses.

**1:30 Results (slide 4)**

> Upwind, PPO went from zero of 150 to 450 of 500 held-out runs, on nine of ten seeds. It finishes faster than the planner, 40 seconds against 49, at a third of a millisecond per decision instead of 150. SAC learns too, but on fewer seeds, and it transfers worse. The same policy family now finishes 85 percent of unseen race courses and follows Nav2 paths. It still capsizes in strong wind: that is the open problem. Thank you.

Delivery notes:

- Rehearse with a timer until three takes in a row land under 1:55. If you run long, cut the reward parenthesis first, then the Nav2 clause.
- The numbers you speak must match slide 4 exactly: 0/150, 450/500, 9 of 10, 40 s and 49 s, 0.3 ms and 147 ms, 85% (the slide should show 1219/1440).
- End on "that is the open problem". It is honest, and it is the easiest question for you to answer.

## 5. Algorithm review (Part 2), mapped to your code

**Method.** Do not reread the decks front to back. Open [`ppo.py`](../../experiments/ese3990/ppo.py), [`sac.py`](../../experiments/ese3990/sac.py) and [`mpc.py`](../../experiments/ese3990/mpc.py) next to the slides: their comments already cite the slide pages. For every Tier 1 row, practise four things aloud: (a) write the objective or update from memory; (b) point to the function; (c) state the value you used and why; (d) name one failure you observed. Being able to do (b) and (d) is what separates you from someone who only read the slides.

### Tier 1: what you implemented (expect derivation-level questions)

| Topic | Slides | In your code | Be able to say |
|---|---|---|---|
| Why on-policy data goes stale; importance sampling; per-decision ratios | A p.12–24 | `clipped_surrogate` docstring | After one gradient step both the trajectory distribution and the returns change. The trajectory ratio is a product of action ratios, because the dynamics cancel. |
| Policy gradient as policy iteration; dropping the state ratio | A p.26–46 | — | J(θ′) − J(θ) = E over the *new* policy of the *old* advantage. Dropping the state ratio is valid only if the policies stay close; the error grows like εt, so long horizons are worse. |
| PPO-Clip | A p.47–60 | `ppo.py:200` (objective), `:215` (loss), `:237` (approximate KL, clip fraction) | The four cases of min and clip. ε = 0 gives no update; a large ε gives plain importance-weighted policy gradient. Ratios are *not* guaranteed to stay in [1 − ε, 1 + ε]. Which of the six "implementation tricks" you use (§6 A4). |
| GAE | F p.515–516, A p.7, p.57 | `ppo.py:161` | δ_t and the (γλ) sum. λ = 0 is TD (biased, low variance); λ = 1 is Monte Carlo. The two masks: no bootstrap at a true terminal, bootstrap from the real final state at a time limit. |
| PPO-KL, natural gradient, TRPO | A p.61–78 | not implemented | The chain: total variation → KL (Pinsker) → quadratic form with the Fisher matrix → step F⁻¹g → TRPO adds a hard KL budget and a line search. Why forward KL. Why people use PPO anyway. |
| Q-learning with function approximation; the deadly triad | A p.86–105 | — | The two-state divergence example. Function approximation + bootstrapping + off-policy data. Projection after a Bellman backup is not a contraction. The target depends on the weights. |
| Target networks, maximization bias, double Q | A p.106–118 | `sac.py:196` (`soft_target`), `:260` (`polyak`) | Hard copy versus Polyak (even lag). E[max] ≥ max E. Why the minimum of two critics with only different initializations is "technically wrong" but works. Your τ = 0.005 is the slides' m = 0.995. |
| DDPG → TD3 → SAC | A p.119–159 | `sac.py:148, 228, 244` | The actor as a learned arg-max of Q. TD3's three additions. The maximum-entropy objective, the soft Bellman equation, the reparameterization trick, and the temperature as a dual variable. The four SAC-versus-TD3 differences [A p.159]. |
| Decision-time planning; CEM | A p.120, p.178, p.185, p.199–211 | `mpc.py:39` (`fit_elites`), `:70` (`act`) | Shooting. Sample, rank, refit. Execute the first action and replan. Warm start by shifting the previous plan. The background-versus-decision-time table [A p.205–207], and your numbers for each row of it. |

### Tier 2: covered in class, not built; one sentence each tying it to your project

| Topic | Slides | Your link |
|---|---|---|
| Behavioural cloning, offline RL | L20 p.19–27, A p.162–165 | The M4U demonstration arms. BC alone finished 0/150 (compounding error, O(εT²)). SAC with 50 RuleSailor episodes in the replay tacked far more often (87/213 against 1/213 episodes) but finished only 5/150. |
| Reward design | L20 p.49–50 | "A good reward and reset function outstrip switching algorithms" is your M6/M7/M11 finding. "Keep rewards mostly positive or the terminal state becomes attractive" is your failure-penalty-3 experiment (§6 B7). |
| Model-based RL, model error, uncertainty | A p.173–197 | Your model is exact, so there is no model error. The value tail (M4X) shows the same failure as "planners exploit model errors" [A p.185], with value errors instead. |
| Latent models, Dreamer | A p.212–242 | Not needed: full state and a cheap exact simulator. It would matter with camera or sensor-only observations. |
| BPTT, SHAC, SAPO | A p.243–270, L22 p.27–28 | Planned as a stretch (BPTT through a *learned* model, since the Rust simulator gives no derivatives) and deferred on Nov 14; reasons in §6 D8. Stalls, capsizes and gate events are the discontinuities of [A p.269]. SHAC's "critic at the end of a short window" is the idea your value tail tested for MPC. |
| Sim2real: abstractions, privileged information, domain randomization, parallel PPO | L22 p.5–26 | The set-point head is a control abstraction [L22 p.17]. Your policies use privileged true state [L22 p.19–20]. Wind ranges, gusts and sensor noise are your randomization. You ran 16 environments, not 4096. |
| RL for LLMs | L21 | Lowest priority. Know REINFORCE with a baseline, and that PPO with a KL penalty to a reference model is the same trust-region idea as PPO-KL. |

### Tier 3: Part 1 foundations to refresh in 30 minutes

Bellman expectation and optimality equations; MC versus TD bias and variance; n-step and λ-returns; the policy gradient theorem and why a baseline does not bias it; A2C; SARSA versus Q-learning fixed points.

### Questions the slides themselves ask

These show how the instructor phrases things. Have a one-line answer for each.

- "If the policy and the dynamics are deterministic, what is the expectation over?" [A p.34] Only the initial state distribution.
- "What happens when ε is large? When ε = 0?" [A p.50]
- "Will all ratios remain between 1 − ε and 1 + ε?" [A p.55] No: minibatch steps on other samples move them, and the objective only removes the incentive.
- "Do you see any problem with [a hard target copy every N steps]?" [A p.107] The lag is uneven: zero just after a copy, N steps just before.
- "Why is [using the current and target networks for double Q] technically wrong?" [A p.114] They are not independent estimates.
- "Is ∇E = E∇ here?" [A p.152] No, the sampling distribution depends on θ; hence the reparameterization.
- "A common practice is a separate per-timestep entropy loss. How does MaxEnt RL differ?" [A p.263] PPO's bonus regularizes only the current action distribution. In SAC the entropy is inside the return, so the value of a state includes future entropy. This is exactly the difference between your two learners.
- "Is [training in a simulator] model-based or model-free?" [L22 p.6] Technically model-based: the simulator is a hand-made model.

## 6. Question bank with short answers

**How to answer.** Aim for 20–30 seconds: the direct answer, one number, one caveat. When you do not know the cause, say "I measured X; I did not isolate why" and give your best hypothesis as a hypothesis. Do not bluff: the code will be inspected. Then stop talking, so there is time for the next question.

### A. Algorithms, as implemented

- **A1. Why can PPO take several gradient steps on one batch when A2C cannot?** After the first step the data is off-policy. PPO reweights each sample by r = π_new/π_old on the old policy's advantage and ignores the change in state distribution, which is acceptable only while the new policy stays close. The clip is what keeps it close.
- **A2. Explain the clip and the min.** For a positive advantage the objective stops rewarding r above 1 + ε; for a negative one, below 1 − ε. The min makes it a pessimistic bound: moving the wrong way is still penalized in full. I log the approximate KL and the clipped fraction to check that the assumption holds (`ppo.py:237`).
- **A3. What does λ do in GAE, and what are your values?** It interpolates between one-step TD (λ = 0) and Monte Carlo (λ = 1). I use λ = 0.95 with γ = 0.99975 per 20 Hz decision. With the 0.5 s action hold a learner step is ten decisions, so its discount is γ¹⁰.
- **A4. Which PPO implementation tricks do you use?** [A p.59] Observation normalization and clipping, advantage normalization per minibatch, gradient-norm clipping at 1.0, an entropy bonus of 0.001, a small initial policy head, and later a learning-rate anneal from 3e-4 to 3e-5. Not used: value clipping and reward clipping. One of these tricks, applied with the wrong statistics, is what blocked learning (B3).
- **A5. PPO versus TRPO versus natural gradient?** All three improve the surrogate while limiting KL(π_old ‖ π_new). Natural gradient steps along F⁻¹g. TRPO adds a hard KL budget and a line search, and has an improvement bound under exact expectations. PPO is the first-order heuristic: no conjugate-gradient solve, and it works with minibatches.
- **A6. Why two Q networks and a min?** Bootstrapping from a noisy maximum overestimates, and the error propagates through TD updates. The minimum of two differently initialized critics gives a pessimistic target.
- **A7. Why target networks, and why Polyak averaging?** Without them the regression target moves with the weights being trained. Polyak averaging keeps the lag even. τ = 0.005.
- **A8. What does the temperature do, and how is it set?** The objective is reward plus α times entropy. α is the dual variable of the constraint "entropy ≥ H_min": when the policy's entropy falls below the target, α rises (`sac.py:244`). The target is −2, minus the action dimension. In M8, target entropy 0 was the first SAC setting that learned to beat upwind.
- **A9. Why reparameterization in SAC but the score function in PPO?** SAC needs the gradient of E[Q(s, a)] with respect to the policy, and Q is a differentiable network, so the gradient flows through a = tanh(μ + σε). PPO has no differentiable function of the action, so it uses the likelihood ratio with an advantage.
- **A10. SAC versus TD3 versus DDPG?** DDPG: a deterministic actor trained through ∂Q/∂a, with added noise to explore; it exploits Q overestimation. TD3 adds target-policy smoothing, clipped double Q and delayed actor updates. SAC makes the actor stochastic with an entropy objective, so it needs no target policy, no smoothing and no delay.
- **A11. Did you see the deadly triad?** SAC has all three ingredients. In the original configuration on U (γ = 0.99975, 20 Hz) the critic left the feasible return band, and critic LayerNorm (M4X) did not fix it. In the final configuration the critic of a learning seed stays inside the feasible return band (Q mean 8.7, max 10.1). PPO's critic is on-policy and is less exposed.
- **A12. How does your MPC work, and what does it cost?** At each 20 Hz decision it forks the live Rust episode, samples K = 32 sequences of rates in 0.5 s blocks, rolls them out for H decisions, scores the discounted reward, refits the mean and standard deviation to the best 4, repeats 3 times, executes the first action, and shifts the plan as the next warm start. The work is K·I·H·C physics steps per decision. On the reach, the 2 s horizon took about 15 ms per decision, inside the 50 ms real-time budget. Upwind, the 8 s horizon it needs took 147 ms, three times the budget.
- **A13. Why CEM, not iLQR or MCTS?** The simulator gives no derivatives and has discontinuous events, so a gradient-based shooting method does not apply. The actions are continuous, so tree search does not either. CEM is the sample-and-refit method the slides mention for continuous maximization [A p.120].
- **A14. Is this model-based RL? Is PPO in a simulator model-free?** The MPC is decision-time planning with a known model and no learning. By the lecture's own view, a simulator is a hand-made model, so training in it is background planning. What I compare is where the computation goes: before deployment (habit) or at every decision (improvisation).
- **A15. On-policy versus off-policy: what did you see?** At 1M decisions on the reach, SAC finished 117/150 and PPO 0/150, so off-policy was more sample-efficient, as the lecture says [A p.168]. With a fast simulator and 10M or more decisions, PPO was cheaper in wall-clock time and more consistent across seeds: 9/10 against 4/5 upwind, 9/10 against 4/10 in the channel, 9/10 against 6/10 for the leg follower. The same slide predicts that too.

### B. Results

- **B1. What changed since the midterm?** Same task, reward, dynamics and held-out sets. From-scratch PPO went from 0/150 to 450/500 on test, and SAC from 0/150 to 183/250, with no demonstrations.
- **B2. Which of the four changes mattered most?** It is not a factorial design: I varied one factor at a time around the final configuration on a few seeds. The 0.5 s hold was necessary: no seed learned at 20 Hz. Fixed scaling was necessary for the rate head (0/2 without it) and helped the set-point head (1/2 without it). Width made it reliable: about half the seeds at 64 units, 9 of 10 at 256. The set-point head is replaceable: the original rate head also learns on 5/5 seeds with a smaller initial σ.
- **B3. Why did input normalization block learning?** The statistics came from 10,000 random-action decisions, which stay near the start. For one seed the standard deviation of cos(heading) was 0.14 and of the distance to the gate 6.6 m. So headings on the other tack, and positions within about 12 m of the gate, clipped at ±5. The network could not tell apart exactly the states where it has to tack or finish.
- **B4. Why does holding an action for 0.5 s help?** Two reasons. Exploration: white noise on rates at 20 Hz averages out. In my probe (M4P) per-decision white noise never produced a tack at any scale, while held or correlated noise tacked in 11–25% of episodes. Credit assignment: a tack takes several seconds. GAE's window is about 1/(1 − γλ) = 20 steps, which is 1 s at 20 Hz and 10 s with the hold. Raising λ to 0.995 at 20 Hz did not help, so the exploration part matters. The hold alone was not enough either (M5: 0/6,319).
- **B5. Why does width matter?** Empirically, 2 × 64 learns on about half the seeds and oscillates; 2 × 256 is reliable. One observed mechanism: a 64-unit policy finished 17/40 episodes deterministically but 1/287 under exploration noise, with 30 mark misses at −10 each, and then retreated to timeouts. I do not have a proof of why capacity fixes that.
- **B6. What is the "timeout trap"?** The returns are ordered: failure (−10) < timeout (about −4) < finish. A beginner who approaches the gate or a wall mostly fails, so the gradient pushes it toward hovering safely until the clock runs out. σ shrinks, and it never tries a tack again. A larger entropy bonus and random starts did not help. A curriculum did: learn in open water first, then narrow the channel in 2.5 m steps.
- **B7. Why not make failure cheaper?** I tried −3 for training only. Then failing early beats paying the time cost, and every episode ends in a quick failure. That is the lecture's warning about the terminal state becoming attractive [L20 p.49].
- **B8. Why does PPO need a curriculum in the channel when SAC does not?** Observed: SAC learned the two-tack route directly on 4/10 seeds, PPO on 0/10; with the width curriculum PPO reached 9/10. My hypothesis: the replay buffer keeps rare successes, and the entropy target keeps SAC exploring, whereas PPO's σ collapses onto hovering. The same curriculum hurt SAC (0/5): its replay holds data from an older, wider channel.
- **B9. Why does SAC transfer worse to the shift set?** Upwind at 10M decisions, SAC finished 27/100 on shift against PPO's 180/200. I measured it and did not isolate the cause.
- **B10. Does the policy generalize or memorize?** The channel policy memorized: with the gate moved to 120 m it finished 0/500, because it tacks at positions relative to the gate and never observes the walls. The fix was in what it observes and trains on: leg-relative features, distances to the corridor edges, and random bearing, length and width (M8). That policy is general on 9/10 seeds on a fresh set (1425/1500).
- **B11. How do you know you did not overfit the test set?** Manifests were frozen before training, and checkpoints were selected on a separate panel. In M8 I did iterate while reading held-out numbers, so I froze a fresh set and scored it once. It showed 6/10 general seeds where validation had said 9/10. I report that, fixed the weak cell using only the old splits, and checked again on a second fresh set (9/10).
- **B12. Learned policy versus planner versus rule sailor?** Upwind on held-out conditions: PPO 450/500 at 40 s and 0.3 ms per query; the 8 s planner 150/150 at 49 s and 147 ms per decision, with no training but the exact model; RuleSailor 38/50 at 73 s, and 2/20 on shift. PPO's price is 10M simulator decisions, about 15 minutes of CPU.
- **B13. Why does the 2 s planner never tack, and why did a learned value not fix it?** A tack loses speed for several seconds before it pays off. With no value at the end of the horizon, every 2 s rollout that starts a tack scores worse than carrying on. I added a learned V(s_H) (M4X): 0/60. The planner maximized over the value's errors and sailed toward states the value overrates.
- **B14. What still fails on race courses?** Strong wind, marks and obstacles. At 7–10 m/s the M10 policy capsized on 45% of courses; the M11 warm policy on 20%. It touches marks on 14% of roundings and finishes 44% of obstacle paths. This is not a physical limit: in the feasibility check neither the planner nor RuleSailor capsized in that wind. Easing the sail is a skill the warm-started policy did not learn.
- **B15. Why did from-scratch training fail on long courses but start on short blocks?** On 1–2 km courses the time cost of sailing badly for minutes is worse than leaving early, so all 15 from-scratch pilots stayed at zero. Blocks of at most 300 m make a finish reachable. Then 2 of 10 seeds lifted off, and those two had 0 capsizes in 96 strong-wind courses.
- **B16. Only 2 of 10 seeds?** Lift-off is a rare discovery event, and the outcome is bimodal, so I report per-seed counts next to pooled totals. Pooled, that arm fails its bar. The next step is a lift-off curriculum, or many seeds with early stopping.
- **B17. In the Nav2 demo, what is learned?** Nav2's NavFn planner plans a path on a costmap and knows nothing about wind. My policy serves `follow_path`: the path is cut into sub-goal legs, and the policy sees leg-frame features and ten free-space rays. It decides when to tack inside the navigable water. The M11 warm policy reached 90/100 goals on the lake and 98/100 in the channels.

### C. Why you tuned what you tuned

- **C1. Why γ = 0.999 on the reach and 0.99975 upwind?** The effective horizon 1/(1 − γ) is 1,000 decisions, or 50 s, which matches the reach's 45 s limit. Upwind allows 180 s. With 0.999, a finish 100 s away would be worth 10 × 0.135; with 0.99975 it is worth 10 × 0.61.
- **C2. Why this reward?** A time cost of −Δt/30, ±10 at the end, and potential-based shaping with Φ = −distance/30, which does not change the optimal policy. No heel or smoothness terms, so that reward design did not become a second experiment. Because the per-step reward is negative, the failure penalty has to be worse than any timeout (B7).
- **C3. Why a tanh-squashed Gaussian, and why store the pre-tanh sample?** The rates are bounded. The log-probability needs the Jacobian correction, and inverting a float32 tanh near ±1 does not recover the sample.
- **C4. Why the set-point head? Is it not a change of task?** The simulator still receives the same two rates. The inner loop is part of the agent and converts a rudder-angle and sheet-length target into rates. It is a control abstraction, like PD targets instead of torques [L22 p.17]: exploration noise then perturbs angles instead of accumulating as a random walk. And the result does not depend on it (B2).
- **C5. Why add the true wind angle and the bearing to the gate as inputs (M8)?** They are functions of existing inputs, but they are the quantities sailing decisions depend on: the no-go zone and the layline. With them and a doubled share of upwind legs in training, 8 of 10 seeds lifted off by 6M decisions, against 2–3 of 10 before. Each half alone did much less, so I cannot credit the inputs alone. It is inductive bias traded for sample efficiency.
- **C6. Why the low-learning-rate fine-tunes (M8)?** Once every skill existed, the remaining misses were single legs in narrow-corridor cells: a precision problem. Fine-tuning at 1e-5 turned seeds at 93–97% into general seeds, where more budget at 3e-4 added almost nothing (490 → 494/600).
- **C7. Which SAC changes did you try?** Helped: 256–512 units, 0.5–1 s actions, target entropy 0, a 30–40M budget. Did not help: update-to-data ratio 2, n-step returns (4 and 8 degraded it), LayerNorm critics, pink noise.
- **C8. Why warm starts in M9–M11, and what do they cost?** From-scratch training did not lift off on the long tasks. A warm start inherits skills but also habits: the M10 lineage never learned to ease the sail. So in M11 the from-scratch arm is the clean test, and the warm arm is the best all-round policy.
- **C9. What did not work that you expected to?** Mirror-equivariant networks (0/40, although the task is mirror-symmetric), random starts (they hurt), pink exploration noise, a higher entropy coefficient, and the learned value tail for MPC. I observed these; I did not explain all of them.

### D. Validity and limits

- **D1. Is the comparison fair? The planner has the exact model.** No, and I say so: known dynamics are a capability. I report training decisions, hypothetical physics steps and latency separately. The planner is not an upper bound either: it has a finite horizon and no tail value.
- **D2. What do the learners observe?** True simulator state: 17 features upwind; later leg-frame features and rays, with sensor noise from M9 on. There is no state estimation. For a real boat I would use a privileged critic or a teacher and student [L22 p.19–20].
- **D3. Would it transfer to a real boat?** I make no such claim. The simulator is my own deterministic model of an ILCA dinghy. I randomize wind speed, direction, gusts and sensor noise, but not the boat's parameters.
- **D4. What does "post-hoc and exploratory" mean in your reports?** M0–M4U were frozen before the results were opened. Everything after is tuning informed by earlier outcomes, evaluated on held-out sets, and labelled as such.
- **D5. How many seeds? Is it significant?** Three per learner in the frozen M4 and M4U comparisons; from M6 on, ten for PPO and five to ten for SAC. Outcomes are bimodal, so I report how many seeds pass and the pooled finishes, and I make no claim that rests on a small difference.
- **D6. Did you write this yourself?** Be ready to open `ppo.py`, `sac.py` and `mpc.py` and walk through the loss functions, and to name the tests: the GAE hand calculation, the soft target, the gradient destinations, the Polyak update, and branch-versus-replay for the planner (`experiments/ese3990/tests/`).
- **D7. What would you do with another month?** Make from-scratch lift-off reliable; give marks and obstacles their own signal; then partial observability with a teacher and student.
- **D8. Why no world model or BPTT, as proposed?** I moved it to future work on Nov 14, for three reasons written in the plan. Its 1.6 s horizon is shorter than the 2 s at which even the exact-model planner never tacks, so it would rest on a bootstrapped critic, the part I had seen blow up. The learned model would have to represent stalls and gate events, its worst case. And fitting the model alone was budgeted at two days.

## 7. Numbers to know cold

Re-open each source before a number goes on a slide.

| Claim | Number | Source |
|---|---|---|
| Reach, test, 1M decisions | PPO 0/150, SAC 117/150, MPC 150/150, RuleSailor 50/50 | [M4](../ese3990/M4_report.md) |
| Upwind, original configuration, 4M | PPO 0/150, SAC 0/150, SAC + demonstrations 5/150, BC 0/150 | [M4U](../ese3990/M4U_report.md) |
| Planner latency | 2 s horizon: about 15 ms. 8 s horizon: 147 ms p50 on held-out (193 ms in the validation sweep). Budget: 50 ms | [M3](../ese3990/M3_report.md), M4U |
| Exploration probe | 0/3,700 finishes; white noise at 20 Hz never tacks; held or correlated noise tacks in 11–25% | [M4P](../ese3990/M4P_report.md) |
| Hold and random starts alone | 0/6,319 held-out finishes | [M5](../ese3990/M5_report.md) |
| Upwind PPO, 10M, 10 seeds | validation 180/200, test 450/500, shift 180/200; 9/10 seeds; 40 s; 0.27 ms p95 per query. At 4M: 293/500, 7/10 seeds | [M6 tuning](../ese3990/M6_tune_report.md) |
| Upwind SAC, 10M, 5 seeds | 73/100, 183/250, shift 27/100; 4/5 seeds | M6 tuning |
| Channel (two tacks) | PPO unchanged 0/10; with curriculum, 40M: test 450/500, shift 134/200, 9/10. SAC direct: 200/500, 4/10 | [M7](../ese3990/M7_channel_report.md) |
| Leg follower, fresh set | PPO 1425/1500, 9/10 general; SAC 1370/1500, 6/10 | [M8](../ese3990/M8_report.md) |
| Nav2 path follower | 9/10 goals on the primary run; fresh set 1383/2500; 0/10 general | [M9](../ese3990/M9_report.md) |
| Race courses, M10 | fresh 889/1440; 0.53× RuleSailor's time where both finish; 0/10 race-ready | [M10](../ese3990/M10_report.md) |
| Race courses, M11 warm | fresh 1219/1440 (84.7%); capsizes at 7–10 m/s 94/480; obstacle paths 44%; Nav2 90/100 and 98/100 | [M11](../ese3990/M11_report.md) |
| M11 from scratch | 2/10 seeds lift off; those two: 259/288, 0/96 capsizes | M11 |
| PPO update size (one seed, original configuration, upwind) | approximate KL median 0.0045, clip fraction median 5%. The tuned runs recorded only log σ: −0.5 → about −1.5 at 10M (seed 0). No KL early stopping in the headline runs | `runs/ese3990/M4U/main/ppo_U_s0/metrics.jsonl`, `runs/ese3990/M6/tune/b9_tgt_k10_h256_s0/log.jsonl` |
| SAC temperature and critic (one seed, tuned, upwind) | α 0.2 → about 0.002; entropy held at about −2, the target; Q mean 8.8, max 10.1 at 10M | `runs/ese3990/M6/tune/b5_sac_tgt_h256_s0/log.jsonl` |

Settings to know: PPO clip 0.2, λ 0.95, 4 epochs, lr 3e-4, entropy 0.001, gradient clip 1.0; originally 2,048 decisions per update and 2 × 64, finally 16 environments × 256 policy steps, minibatch 512, 2 × 256. SAC τ 0.005, α₀ 0.2, target entropy −2, batch 256, one update per step, replay 100k (reach) and 400k (upwind). MPC K = 32, I = 3, 4 elites, 0.5 s blocks, σ₀ 0.6 with a floor of 0.1.

## 8. Schedule (about 11 hours, in priority order)

| Block | Hours | Work | Done when |
|---|---:|---|---|
| 1 | 1.0 | Fix the spine and hooks (§2). Check every number in §7 against its source. | The slide 4 table is final. |
| 2 | 2.5 | Build the 4 main slides and the P0 backups (B1–B3, B6, B8) from the intermediate deck. | The PDF builds; every figure is readable from the back of a room. |
| 3 | 1.0 | Record the script three times with a timer. | Three takes under 1:55. |
| 4 | 3.0 | Tier 1 review with the code open (§5). | You can write the PPO objective, GAE, the SAC target, actor loss and α loss, and the CEM loop from memory. |
| 5 | 2.0 | Question drill aloud, §6 B and C first, then A. Record yourself. | Each answer is under 30 s and contains one number. |
| 6 | 1.0 | P1 backup slides; skim Tier 2 and "questions the slides ask". | — |
| 7 | 0.5 | Full run: talk, then six random questions with slide jumps. | — |

If only four hours are available: blocks 2 and 3 with main slides and B1–B3 only (1.5 h), block 4 on PPO and SAC only (1.5 h), block 5 on §6 B2–B6 and A15 (1 h).

## 9. Risks and day-of checklist

- **The talk runs over two minutes.** Cut words, not slides. The results slide must be reached by 1:30.
- **A number on a slide disagrees with the repository.** Use counts copied from the reports, with the source in a footnote. Show 1219/1440, not "85%".
- **The code inspected is not the code that produced the claims.** M11 and its figures are still uncommitted in the working tree. Commit them, and this folder, before the presentation.
- **A question outside the project** (TRPO, Dreamer, RL for LLMs). Answer in two sentences, then link it to the project if a link exists (§5 Tier 2).
- **A question you cannot answer.** Say what you measured and what you did not isolate. B5, B9 and C9 are the known cases.
- Confirm the logistics: your own laptop or a shared one, PDF or another format, and whether slides must be submitted beforehand.
- Bring the PDF on a USB stick, have the reports open in a browser tab, and have the web app running in case you are asked to show the boat.
