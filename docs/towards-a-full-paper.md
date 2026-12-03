# Towards a full paper: project status, novelty, and next steps

**Written 2026-12-02.** This document is self-contained. It is meant to be handed to someone (or an agent) who has not seen the repository, for example to plan the purchase and evaluation of a small physical sailboat.

It has four parts:

1. [Project status](#1-project-status): what exists and what it can do.
2. [Novelty assessment](#2-novelty-assessment): what is new against the literature and what is not.
3. [What blocks publication](#3-what-blocks-publication-now).
4. [Next steps](#4-next-steps): a simulation-only track (A) and a physical-boat track (B). Section [4.3](#43-brief-for-planning-the-boat) is a brief for whoever plans the boat.

Facts that were not verified are marked as such and collected in [section 5](#5-what-was-and-was-not-verified).

---

## 1. Project status

### 1.1 What SailGym is

SailGym is a sailing simulator with a reinforcement-learning (RL) interface, all in this repository.

- **Physics** in Rust (`crates/sailgym-physics`): a single-sail dinghy, the ILCA 7 (formerly Laser Standard), with 5 dynamic degrees of freedom: surge, sway, yaw, roll and the boom angle. Integration is RK2 at 0.005 s. The simulation is deterministic, and every recorded episode replays bit for bit.
- **Boat as modelled:** hull 58 kg, sailor 80 kg fixed amidships **with no hiking**, sail 7.06 m², length 4.23 m. The maximum righting moment is about 406 N·m, so the boat is capsize-prone above roughly 6 m/s of wind unless the sail is eased. A capsize is heel beyond 80° for 1 s.
- **Controls:** rudder (±40°, up to 120°/s) and mainsheet length (0.9–4.5 m; hauling 1.5 m/s, easing 3 m/s). The simulator accepts two normalized rates.
- **Wind:** a gust field with speed and direction variation; "shifty" settings give direction changes of about 8° (σ) that persist for about a minute. No waves or current are used in the experiments.
- **Around the physics:** a Gymnasium environment with vectorized episodes (`crates/sailgym-env`, `crates/sailgym-py`, `python/sailgym`), a course layer with marks rounded to a required side (`crates/sailgym-course`), a hand-written rule-based sailor called RuleSailor (`crates/sailgym-agent/src/pilot`), and a browser front end (`web/`).
- **Speed:** 10 million decisions of training take about 15 minutes of CPU.
- **Validation status:** [`v2/physics-validation.md`](v2/physics-validation.md) states that the model is checked for internal consistency only and is **not validated against a real ILCA**. Most hydrodynamic and stability coefficients are tagged ASSUMED or TUNABLE in [`v1/00-foundations.md`](v1/00-foundations.md) (section F7).

### 1.2 The learning setup

The experiments are a course project (ESE3990) run between Nov 13 and Nov 27, 2026. Code is in `experiments/ese3990/`, reports in [`ese3990/`](ese3990/), run records in [`handoffs/`](handoffs/), and trained policies under `runs/ese3990/`.

| Item | Setting |
|---|---|
| Algorithms | PPO, SAC and a sampling planner (CEM-MPC that rolls out the true simulator), all implemented in the project (`ppo.py`, `sac.py`, `mpc.py`) |
| Decision rate | The simulator takes a decision at 20 Hz. Since milestone M6 the policy is queried every 0.5 s and its output is held |
| Policy output | A rudder-angle target and a sheet-length target. A small inner loop turns them into the two rates the simulator accepts |
| Policy | A 2 × 256 MLP; one query costs about 0.3 ms on a CPU |
| Observations | True simulator state. The original 17 features: offset to the target (2), heading (cos, sin), heel, surge and sway speed, yaw rate, roll rate, boom angle (cos, sin), boom rate, rudder angle, sheet length, a capsize-pending flag, and the true wind vector (2). From M8 they are expressed relative to the current leg, with the true wind angle and the bearing to the gate added. From M9 there are 10 free-space rays (distance to non-navigable water) and sensor noise on position (σ up to 2 m), heading (5°) and wind direction (10°) |
| Reward | A time cost of −Δt/30, +10 for a finish and −10 for a failure, and potential-based shaping on the distance to go |
| Evaluation | Held-out condition sets frozen before training, extra "fresh" sets written after tuning and scored once, 10 seeds from M6 on, and exact replay of every held-out episode |

There is **no state estimation, no randomization of boat parameters, and no model of actuator delay**.

### 1.3 Results so far

Counts are finished held-out episodes. "Seeds" are independent training runs.

| Milestone | Task | Headline result |
|---|---|---|
| M4 | Reach across the wind | At 1M decisions: PPO 0/150, SAC 117/150, planner 150/150 |
| M4U | Upwind gate: 40 m dead upwind, needs one tack, 180 s limit | PPO 0/150 and SAC 0/150 in the original setup. SAC with 50 demonstration episodes 5/150. Planner with an 8 s horizon 150/150 but 147 ms per decision (budget 50 ms). A 2 s horizon never tacks |
| M4X, M4P, M5 | Diagnosis of the upwind failure | A learned value at the end of the planner's horizon did not help (0/60). Independent action noise at 20 Hz never produces a tack; held or correlated noise does in 11–25% of episodes. A 0.5 s hold alone: 0/6,319 |
| M6 | Upwind gate, from scratch | Four learner-side changes (fixed input scaling, 0.5 s action hold, 2 × 256 instead of 2 × 64, set-point outputs). **PPO 450/500 on 9 of 10 seeds**, 40 s mean finish against the planner's 49 s. SAC 183/250 on 4 of 5 seeds |
| M7 | Narrow channel, two tacks | PPO needs a channel-width curriculum to escape a "timeout trap" (hovering until the clock runs out is safer than trying): then 450/500 on 9/10 seeds. SAC learns directly on 4/10 seeds |
| M8 | Any leg: any bearing, length and corridor width | Fresh set: PPO 1425/1500 with 9/10 seeds general; SAC 1370/1500 with 6/10 |
| M9 | Curved paths with obstacles, gusts and sensor noise; the policy serves Nav2's `follow_path` action in software | Nav2 demo 9/10 goals. Fresh set only 55% (1383/2500). Further training added nothing over the M8 policies |
| M10 | Race courses: 2–5 marks each rounded to a required side, wind 3–10 m/s | Fresh set 62% (889/1440). Where both finish, the policy takes 0.53× RuleSailor's time. At 7–10 m/s it finishes 28% and capsizes on about half the courses |
| M11 | Training on short building blocks (≤ 300 m), evaluated on full races and paths | Warm-started arm: **85% of fresh races (1219/1440)**, capsizes at 7–10 m/s down to 20%, Nav2 90/100 and 98/100 goals. From scratch, only 2 of 10 seeds learn, but those two finish 259/288 races with **0 capsizes in 96 strong-wind courses** |

### 1.4 Open problems

- **From-scratch learning is unreliable on the hard tasks:** 2 of 10 seeds in M11, and none on long courses in M10.
- **Strong wind:** the best all-round policy still capsizes on 20% of courses at 7–10 m/s.
- **Marks and obstacles:** it touches a mark on 14% of roundings and finishes 44% of paths with obstacles.
- **The best policy is a chain of warm starts** (M8 → M9 → M10 → M11), not one recipe.
- **Most milestones after M4U are labelled "post-hoc and exploratory"** in their own reports, and most miss the bar they set for themselves.

---

## 2. Novelty assessment

### 2.1 The closest prior work

- **Bink, Weymouth & Duz** (TU Delft / MARIN; MSc thesis 2024, journal version in *Engineering Applications of Artificial Intelligence*, 2026). SAC trained from scratch in simulation on an Optimist dinghy to reach a target about 20 m upwind, acting at 2 Hz on rudder, sheet and ballast. The policy was then run on a robotised Optimist in MARIN's indoor basin: the best agent succeeded in 12 of 12 runs, and an identically trained one in 3 of 6. Actuator latency and model error are named as the main sources of the reality gap. This is the only sim-to-real RL sailing result found.
- **Suda & Nikovski** (MERL, IJCNN 2022). PPO and SAC reach a mark 5 nautical miles upwind in a kinematic model (speed read from a polar diagram, no momentum, 1-minute steps), and beat a certainty-equivalence MPC.
- **Vasconcellos et al.** (E-Boat simulator, NeurIPS 2023 workshop) and **Yara** (2024): PPO follows waypoints in Gazebo-style digital twins. No upwind or tacking result is reported.
- **Rieppi et al.** (CLEI Electronic Journal, 2024): RL combined with imitation learning for sailboat navigation in simulation.
- **Deng et al.** (Measurement Science and Technology, about 2025–26): a difficulty-adaptive curriculum with A*-guided reward shaping for navigation and collision avoidance.
- **Wu et al.** (arXiv 2609.39320, Sep 2026): nonlinear MPC on a 4-degree-of-freedom sailboat model with a stochastic-wind planner above it. Simulation only.
- **Small physical platforms with classical control:** ETH Zurich's Aeolus (a 1 m model boat with dedicated tack controllers, tested on Lake Zurich, 2015), the Las Palmas one-metre platform, and a 2021 Frontiers platform (1 m RC hull, Pixhawk and Arduino).
- **Emirates Team New Zealand / QuantumBlack** trained an RL sailor in a proprietary America's Cup simulator; no method is published.
- **Benchmarks:** `gym-sailing` and `sailboat-gym` exist as open-source environments. Neither publishes baseline tables, and there is no standard sailing RL benchmark.

A longer survey, written before this assessment, is in [`../research_notes/RL methods for sparse upwind sailing/sailing_prior_work.md`](../research_notes/RL%20methods%20for%20sparse%20upwind%20sailing/sailing_prior_work.md).

### 2.2 Result by result

| Result in this repository | Closest prior work | Novel? |
|---|---|---|
| From-scratch PPO and SAC learn the upwind tack (M6) | Bink et al.; Suda & Nikovski | **No.** Both learned upwind sailing without demonstrations, and Bink also has real-boat results |
| Why learning failed before: input scaling, the 0.5 s hold, network width, the output type, the action-noise probe and the timeout trap (M4P–M7) | Each trick is known in general RL. No sailing paper was found that isolates decision rate, reward type or the use of demonstrations | **Partly.** It fills a real gap, but the attribution varies one factor at a time on few seeds and is post-hoc |
| One low-level policy for any leg, corridor beats, marks rounded to a side, and gusty wind of 3–10 m/s (M8–M11) | E-Boat and Yara (waypoints, no tacking result); Rieppi et al.; Deng et al. | **Yes, as scope.** No learned sail-and-rudder controller evaluated on race courses with sided roundings was found |
| Easing the sail in strong wind is learned from scratch (0/96 capsizes), while warm-started policies never learn it (M11) | None found | **Interesting but thin:** two seeds of ten |
| A learned sailing policy as the path follower of a standard Nav2 stack (M9) | None found | **Yes, as a systems contribution.** Software-in-the-loop only |
| PPO against SAC against a planner under one contract, with latency accounting | Suda & Nikovski (RL against MPC, kinematic); Wu et al. (NMPC, simulation) | **Moderate.** The planner here has no terminal cost and no rounding geometry, so reviewers may call it a weak opponent |
| A deterministic simulator with exact replay and frozen and fresh evaluation sets | `gym-sailing`, `sailboat-gym` | **Yes, as a benchmark** |

**Overall:** as it stands the work is a strong course project and a plausible workshop or benchmark paper. The claim "RL learns to tack without demonstrations" is already taken. The novelty is in the task scope, the failure analysis and the infrastructure.

---

## 3. What blocks publication now

- **Simulation only, on an unvalidated simulator.** Policies see true state, boat parameters are never randomized, and nothing has been compared with a real boat. Since Bink et al. already show sim-to-real, a robotics venue will expect it.
- **Exploratory evidence.** Almost everything after M4U was tuned while reading results. The fresh sets limit the damage, but a paper needs one frozen recipe rerun as a confirmatory study.
- **Weak baselines.** RuleSailor cannot round a mark to a required side and touches a mark on every finish, so "0.53× its time" will not survive review. There is no arm using Bink's recipe in this simulator, and no classical controller with a proper upwind strategy.
- **Reliability.** Two of ten seeds is not a method.
- **The warm-start chain** is hard to present as a method.

---

## 4. Next steps

Track A can start now and is a prerequisite for Track B. The boat can be ordered in parallel, because logging data from it needs no policy.

### 4.1 Track A: a simulation-only paper (about 4–6 weeks)

1. **Confirmatory ablation.** Freeze one recipe and run a full 2⁴ factorial of the four M6 factors on the upwind gate at 10 seeds each (160 runs of about 15 CPU-minutes). [`ese3990/M6_tune_report.md`](ese3990/M6_tune_report.md) is the pilot.
2. **A Bink-style arm** on the upwind gate: SAC at 2 Hz with a dense reward that depends on the remaining upwind distance and an explicit timeout penalty. "Does their setup already solve your task?" is the first question a reviewer will ask.
3. **A fair classical baseline:** give RuleSailor side-aware mark rounding.
4. **A perturbed-boat test family:** mass, foil coefficients, righting moment and actuator lag varied by ±20–30%, scored zero-shot and then used for training. The scenario format already carries a `parameter_overrides` field. This is a cheap proxy for sim-to-real, and it is the randomization Track B needs anyway.
5. **Reliable lift-off** for from-scratch training on building blocks (the next step named in [`ese3990/M11_report.md`](ese3990/M11_report.md)). This decides whether the claim is 2/10 or 9/10 seeds.
6. **Plausibility of the simulator:** compare its speed polar and its speed loss in a tack with published ILCA data.

Suitable venues, as a judgement and not checked against current calls: an empirical or benchmark RL venue, or a marine robotics conference such as OCEANS or the International Robotic Sailing Conference.

### 4.2 Track B: a physical mini sailboat (about 4–6 months)

**The idea.** A full-size ILCA is hard to automate and test; Bink et al. needed MARIN's basin and a robotised Optimist. A model boat of about 1 m is cheap, can be carried by one person and is safe to fail with.

**Why it is publishable.** It would differ from Bink et al. in three ways:
- outdoor natural wind with gusts and shifts, instead of fans in an indoor basin;
- courses with several legs and sided mark roundings, instead of a single 20 m upwind target;
- a low-cost platform that others can reproduce.

**Order of work.** Choose the boat first, then fit the simulator to it. A policy trained on the ILCA model will not transfer to a model keelboat.

1. **Buy a boat of about 1 m; do not build one.** The candidate is the RC Laser (section 4.3).
2. **Use ArduPilot Rover's sailboat mode as the firmware.** It gives manual override and failsafes, and it is also the classical baseline: in Auto mode it tacks towards upwind waypoints and trims the sail from a wind vane. The policy runs on a companion computer and sends a rudder-angle target and a sheet target. These are the outputs the policies already produce.
3. **Log manual radio-controlled sailing first.** Fit a new boat parameter set from the logs: speed against wind angle, turning rate against rudder, speed loss in a tack, heel against wind. The comparison of simulated and measured behaviour is a figure for the paper in its own right.
4. **Check the recipe in simulation on the new boat** before any deployment: do the frozen M6 and M8 recipes still learn with the model-boat parameters? Also remove observations one at a time (boom angle, sway speed, roll rate) to see which sensors the policy needs. That decides what hardware to buy.
5. **Retrain for transfer:** randomize boat parameters and actuator delay, and observe only what the boat's sensors provide. One standard route is to train a student on sensor histories to imitate the existing true-state policies.
6. **Run the experiments** in section 4.3.

**What changes from the ILCA model.** These are expectations from physics and from the cited reports, not measurements.

- **A ballasted keel rights the boat.** A capsize is no longer the end of an episode. The failures to expect are knockdowns, rounding up into the wind and stalling head to wind. The capsize problem of M10–M11 will largely not carry over, although easing the sail still matters for speed and control.
- **Faster dynamics.** Time scales with the square root of length. At a quarter of the length, manoeuvres take about half the time, so the 0.5 s action hold probably becomes about 0.25 s.
- **Foil forces do not scale geometrically.** A model keel and rudder work at much lower Reynolds numbers, with earlier stall and more drag. Their coefficients have to be fitted from data.
- **Slow actuators.** The sail servo's travel time and the control-loop delay must be in the simulator. Bink et al. name latency as a main cause of the reality gap.
- **Wind near the water is turbulent** relative to a 1 m boat, so the simulator's gust and shift fields matter more than at dinghy scale.
- **Wind sensing is the weakest sensor.** ArduPilot users report a wind vane sticking during tacks and misreading in light wind.
- **Position accuracy.** The simulated sensor noise (σ up to 2 m) was set for a 4.2 m boat. For a 1 m boat the same GPS error is four times larger in boat lengths, so gates must be wide or the positioning better (for example RTK).

**Repository process.** A new boat is a new parameter set, not a change to `ilca7()`. It has to go through the repository's rules in [`../CLAUDE.md`](../CLAUDE.md): a written requirements document, and every coefficient recorded with its source and assumption.

### 4.3 Brief for planning the boat

**Goal.** Deliver an instrumented model sailboat on which (a) a human can sail by radio while everything is logged, (b) ArduPilot can sail a course on its own, and (c) an external policy can command rudder and sail at 2–4 Hz with a human able to take over at any moment.

**The candidate: RC Laser.** A radio-controlled one-design by Bruce Kirby, the designer of the Laser, with a hull at about one-quarter scale. It has a single sail on an unstayed mast, like the simulated boat.

| Property | What was found | Source quality |
|---|---|---|
| Length | 41.5 in (about 1.05 m) | one retail listing |
| Beam | 13.1 in (about 0.33 m) | one retail listing |
| Weight | 8.97 lb (about 4.1 kg) | one retail listing |
| Keel | a ballasted daggerboard | class description |
| Sails | several interchangeable sails (A to D) for different wind strengths; the areas were not found | class rules mention C and D sails |
| Price, new | USD 800 at BB Model Yachts: hull, mast, boom, B sail, keel, rudder and servos; no receiver, transmitter or batteries. The hull appeared as out of stock. Soch Sails lists a "Recreational Pack" at USD 729 | dealer pages, not opened |
| Price, used | a 2023 boat at USD 400 on the class site | classified listing |

**Alternatives if the RC Laser cannot be bought:** a one-metre class racing boat (the class used by Aeolus and the Frontiers platform) or a DragonFlite 95. Both carry a jib and a mainsail on one sheet, so the simulator would have to treat them as one effective sail or gain a jib. Boats of about 65 cm are cheaper but are expected to have little spare buoyancy for electronics; this was not checked.

**What the boat has to measure.** This follows from the policy's observations in section 1.2.

| Policy input | Possible source on the boat | Note |
|---|---|---|
| Position, offset to the target | GPS | accuracy against gate width is the main question |
| Heading, yaw rate, heel, roll rate | the flight controller's inertial unit and compass | standard |
| Surge and sway speed | GPS velocity rotated by heading | sway is poorly observed |
| Rudder angle, sheet length | the servo commands | or servo feedback, if available |
| Boom angle and rate | not measured by default | check in simulation whether the policy needs it (Track B step 4) |
| True wind direction and speed | an onboard vane and anemometer corrected for boat motion, or a shore station sent by telemetry | the shore station is simpler for a first experiment and must be declared as a limitation |
| Free-space rays | computed from a map and the position | no extra sensor |

**Questions for the planner to settle**

1. Is the RC Laser available new with delivery to where the boat will be sailed, and at what total cost with radio, batteries and spares?
2. What are the areas of the A, B, C and D sails, and the wind range of each? Which one or two will be used? Each needs its own simulator parameters.
3. How much weight can be added before the boat sits visibly low, and where can electronics be mounted and kept dry?
4. What type of sail servo does it use, and what are its travel time and range?
5. Which flight controller and companion computer? The policy needs very little compute; one query is about 0.3 ms on a desktop CPU.
6. Which ArduPilot interface lets an external computer command rudder and sail directly while keeping the manual override?
7. Which wind sensor, where is it mounted on a boat with an unstayed mast, and how is it calibrated?
8. Standard GPS or RTK?
9. Where can the boat be sailed regularly, with what permissions, how is it recovered if it stops responding, and what wind does the site usually have?
10. How will all sensor data and commands be logged and time-stamped, so a real run can be replayed against the simulator?

**Evaluation plan**

*Stage 1: model validation, with no learning.*
- Manual sailing logs in at least two wind strengths.
- Measure speed against true wind angle, turning rate against rudder angle, time and speed lost in a tack, heel against wind speed, and actuator delay.
- Fit the simulator, and report simulated against measured curves on data held out from the fit.

*Stage 2: upwind gate.* This is the direct comparison with Bink et al.
- Task: reach a gate dead upwind. The distance is to be chosen; about 20–40 m keeps GPS error small relative to the leg.
- Controllers: the learned policy, ArduPilot's sailboat mode, and if time allows a policy trained without randomization.
- At least 20 runs per controller. Alternate the controllers within one session so they meet the same wind, and record the wind at a fixed station.
- Report success rate, time to the gate, number of tacks and failure types.

*Stage 3: a course.* This is the new result.
- A windward–leeward or triangular course with marks rounded to a required side, using virtual marks at GPS positions.
- The same paired protocol and metrics, plus mark touches and wrong-side roundings.

*Rules carried over from the simulation work.* Freeze the checkpoints, the course definitions and the success criteria before the trial days. Report every run, including failures. Keep the raw logs.

**Risks**

- The wind sensor is unreliable at this scale.
- A site with regular access and suitable wind cannot be found.
- The fitted simulator still differs from the boat in tacks, where the learned behaviour is most sensitive.
- A boat is lost or damaged; budget for spares and a second hull.

---

## 5. What was and was not verified

- **Read directly in this repository:** the M6, M8, M9, M10 and M11 reports, the physics validation document and the foundations parameter table. The M4, M4U, M4X, M4P, M5 and M7 numbers come from [`final-presentation/final-prep-plan.md`](final-presentation/final-prep-plan.md), which summarises their reports.
- **Bink et al.:** the journal paper and its preprint could not be opened (HTTP 403). Details come from the thesis as summarised in `research_notes/` and from search-result summaries.
- **Wu et al.:** the first four pages were read; the results section was not.
- **RC Laser:** the specifications come from one retail listing and search summaries. The dealer pages were not opened, so price and stock are unconfirmed. Whether the boat is still in production was not confirmed.
- **ArduPilot:** its sailboat behaviour comes from search summaries of its documentation and forum. The interface for external rudder and sail commands was not checked.
- **Literature search:** about 25 web queries on Dec 2, 2026; not a systematic review. Chinese-language literature and the International Robotic Sailing Conference proceedings are likely gaps.
- **Physical expectations** in section 4.2 (time scaling, Reynolds effects, keel behaviour) are reasoning, not measurements.

## 6. Sources

Prior work:
- [Bink, MSc thesis, TU Delft](https://repository.tudelft.nl/record/uuid:1284613a-d9e7-4076-b120-8349acdca4ca)
- [Bink, Weymouth & Duz, journal version](https://www.sciencedirect.com/science/article/pii/S0952197626020889) and [preprint](https://papers.ssrn.com/sol3/papers.cfm?abstract_id=5339032)
- [Suda & Nikovski, MERL TR2022-102](https://merl.com/publications/docs/TR2022-102.pdf)
- [Wu et al., controllability-aware NMPC, arXiv 2609.39320](https://arxiv.org/abs/2609.39320)
- [Vasconcellos et al., E-Boat simulator, arXiv 2402.03337](https://arxiv.org/abs/2402.03337)
- [Yara ocean virtual environment](https://link.springer.com/article/10.1007/s10846-024-02212-1)
- [Rieppi et al., CLEI Electronic Journal 2024](https://doaj.org/article/a37fae6495cb481792b228c167a7547d)
- [Deng et al., DA-PPG](https://iopscience.iop.org/article/10.1088/1361-6501/ae74f0)
- [Emirates Team New Zealand RL sailor (vendor blog)](https://www.anyscale.com/blog/sailing-to-victory-with-reinforcement-learning)
- [gym-sailing](https://pypi.org/project/gym-sailing/) and [sailboat-gym](https://github.com/lucasmrdt/sailboat-gym)

Small platforms and firmware:
- [Tranzatto et al., debut of Aeolus](https://marco-tranzatto.github.io/publications/iee_2015_debut_of_aeolus.pdf)
- [Frontiers 2021, generic unmanned sailboat](https://www.frontiersin.org/journals/robotics-and-ai/articles/10.3389/frobt.2021.630081/full)
- [Las Palmas one-metre platform](https://accedacris.ulpgc.es/bitstream/10553/71709/2/IRSC13_ULPGC_def_camera_ready.pdf)
- [ArduPilot sailboat modes](https://ardupilot.org/rover/docs/sailboat-modes.html), [configuration](https://ardupilot.org/rover/docs/sailboat-configure.html) and [hardware](https://ardupilot.org/rover/docs/sailboat-hardware.html)
- [ArduPilot forum, sailboat support thread](https://discuss.ardupilot.org/t/sailboat-support/32060)

RC Laser:
- [Class site, for-sale page](https://rclaser.org/for-sale/)
- [Class racing rules, 2011](https://www.svensksegling.se/om-oss/dokumentbanken/268-rc-laser-classrule-2011.pdf)
- [AMYA class summary](https://theamya.org/BoatClassDetail.asp?BCID=16)
- [BB Model Yachts listing](https://bbmodelyachts.com/collections/rc-laser)
- [Soch Sails Recreational Pack](https://soch-sails.myshopify.com/products/rc-laser-recreational-pack)
- [Builder's manual](https://manualshive.com/en/manual/sailrc/rc-laser/800797)
