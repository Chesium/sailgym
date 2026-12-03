# From the policy gradient theorem to PPO, and from Q-learning to SAC

Review notes for the final Q&A. Every step reads **Have** A, **But** B, **So** C, **Get** D.

- `[F p.N]` is PDF page N of `docs/ese3990/slides/ESE3990_slides_L1-L13_foundations.pdf`.
- `[A p.N]` is PDF page N of `docs/ese3990/slides/ESE3990_slides_L14-L19_advanced_topics.pdf`.
- **Project** lines point into `experiments/ese3990/` and quote measured values.

## 0. Notation, used for both chains

| Symbol | Meaning |
|---|---|
| $s_t,\ a_t,\ r_t = r(s_t,a_t)$ | state, action and reward at step $t = 0,\dots,T-1$; $s_T$ ends the episode |
| $d_0(s_0)$, $P(s_{t+1}\mid s_t,a_t)$ | start-state distribution and dynamics, both unknown to the learner |
| $\pi_\theta(a\mid s)$ | stochastic policy with parameters $\theta$ |
| $\tau = (s_0,a_0,\dots,s_{T-1},a_{T-1},s_T)$ | trajectory |
| $p_\theta(\tau) = d_0(s_0)\prod_{t=0}^{T-1}\pi_\theta(a_t\mid s_t)\,P(s_{t+1}\mid s_t,a_t)$ | trajectory distribution under $\pi_\theta$ |
| $p_\theta(s_t)$ | distribution of the state at step $t$ under $p_\theta(\tau)$ |
| $R(\tau) = \sum_{t=0}^{T-1}\gamma^{t}r_t$ | return of a trajectory |
| $G_t = \sum_{t'=t}^{T-1}\gamma^{t'-t}r_{t'}$ | reward-to-go from step $t$ |
| $V^{\pi_\theta}(s) = \mathbb{E}_{\tau\sim p_\theta(\tau\mid s_t=s)}[G_t]$ | value: the rest of the trajectory comes from $\pi_\theta$ and $P$, starting at $s_t=s$ |
| $Q^{\pi_\theta}(s,a) = \mathbb{E}_{\tau\sim p_\theta(\tau\mid s_t=s,\,a_t=a)}[G_t]$ | action value |
| $A^{\pi_\theta}(s,a) = Q^{\pi_\theta}(s,a)-V^{\pi_\theta}(s)$ | advantage |
| $\hat V_w,\ \hat Q_w,\ \bar w$ | learned critics, and the slowly updated copy used for targets |
| $\theta,\ \theta'$ | PPO only: the policy that collected the data, and the policy being optimised |
| $\rho_t(\theta') = \pi_{\theta'}(a_t\mid s_t)\,/\,\pi_\theta(a_t\mid s_t)$ | probability ratio of one sampled action |
| $\mathcal{B}_\theta$ | PPO's batch: the $(s_t,a_t)$ pairs of the last rollout, all collected with $\pi_\theta$ |
| $\mathcal{D}$ | SAC's replay buffer: transitions $(s,a,r,s',b)$ from all past policies |
| $b\in\lbrace 0,1\rbrace$ | bootstrap flag: 0 only when $s'$ is a real ending (finish or failure) |
| $\mathcal{H}(\pi(\cdot\mid s)) = \mathbb{E}_{a\sim\pi(\cdot\mid s)}[-\log\pi(a\mid s)]$ | entropy of the policy at $s$ |
| $\eta,\ \alpha,\ m,\ \epsilon,\ \xi$ | learning rate, temperature, target-averaging factor, clip range, reparameterisation noise |

Where this differs from the slides:

- **Reward index:** the foundations deck writes the reward of step $t$ as $r_{t+1}$, the advanced deck as $r_t$. Here it is $r_t$.
- **Discount:** `[F p.471–476]` derive the policy gradient with undiscounted $R(\tau)$ and $G_t$. Here $\gamma$ is explicit; set $\gamma=1$ to get the slides.
- **Ratio:** the slides write the ratio as $r_t$ `[A p.49]`, which clashes with the reward. Here it is $\rho_t(\theta')$; the slides' $\rho_{0:T-1}$ is $\prod_{t=0}^{T-1}\rho_t(\theta')$.
- **Reused letters:** the slides use $\alpha$ for both step size and temperature, and $\epsilon$ for both clip range and Gaussian noise. Here: $\eta$ and $\alpha$, $\epsilon$ and $\xi$.

**Project twist used below: one learner step is one half-second hold.** The policy picks a set-point and it is held for $k_t$ decisions at 20 Hz ($k_t=10$, fewer only if the episode ends inside the hold). The stored transition carries

$$R_t = \sum_{i=0}^{k_t-1}\gamma^{i}\,r_{t,i},\qquad \Gamma_t = \gamma^{k_t}$$

so every formula below holds with $r_t\to R_t$ and $\gamma\to\Gamma_t$. Upwind, $\gamma=0.99975$ per decision, so $\Gamma_t\approx 0.9975$ per hold (`m6_tune.py:249`).

## 1. Policy gradient theorem → PPO

> REINFORCE → *past rewards only add noise* → reward-to-go → *one sampled return is noisy* → baseline and advantage → *the advantage is unknown* → critic and GAE (A2C) → *one gradient step per batch* → importance sampling → *a product of ratios explodes* → surrogate with one ratio → *valid only near $\theta$* → trust region → *hard to enforce* → PPO-Clip.

### P0. The objective and its gradient `[F p.457–477]`

**Have.** The objective `[F p.457]`:

$$J(\theta) = \mathbb{E}_{\tau\sim p_\theta(\tau)}\big[R(\tau)\big] = \mathbb{E}_{s_0\sim d_0(s_0)}\big[V^{\pi_\theta}(s_0)\big]$$

**But.** $\theta$ sits in the sampling distribution, and $p_\theta(\tau)$ contains the unknown dynamics, so the gradient cannot simply be moved inside the expectation.

**So.** Use $\nabla_\theta p_\theta(\tau) = p_\theta(\tau)\,\nabla_\theta\log p_\theta(\tau)$. In $\log p_\theta(\tau)$ only the policy terms depend on $\theta$, so $d_0$ and $P$ drop out `[F p.461–471]`.

**Get.** A gradient that needs only sampled trajectories (REINFORCE, `[F p.477]`):

$$\nabla_\theta J(\theta) = \mathbb{E}_{\tau\sim p_\theta(\tau)}\Big[\Big(\sum_{t=0}^{T-1}\nabla_\theta\log\pi_\theta(a_t\mid s_t)\Big)\,R(\tau)\Big]$$

$$\widehat{\nabla_\theta J}(\theta) = \frac{1}{K}\sum_{k=1}^{K}\Big(\sum_{t=0}^{T-1}\nabla_\theta\log\pi_\theta\big(a_t^{(k)}\mid s_t^{(k)}\big)\Big)\,R\big(\tau^{(k)}\big),\qquad \tau^{(k)}\sim p_\theta(\tau)$$

**Project.** This is why the Rust simulator can stay a black box: nothing differentiates through the physics. The policy is a Gaussian whose mean is a network `[F p.456]`.

### P1. Causality: reward-to-go `[F p.473–476]`

**Have.** The gradient above, where every score term multiplies the whole return $R(\tau)$.

**But.** $a_t$ cannot change rewards earned before $t$. Those products have zero mean and only add variance.

**So.** Drop them, keeping for each $t$ only the rewards from $t$ on.

**Get.** The policy gradient theorem, episodic form `[F p.476]`:

$$\nabla_\theta J(\theta) = \mathbb{E}_{\tau\sim p_\theta(\tau)}\Big[\sum_{t=0}^{T-1}\gamma^{t}\,\nabla_\theta\log\pi_\theta(a_t\mid s_t)\,G_t\Big]$$

The factor $\gamma^{t}$ is exact for $\gamma \lt 1$. The slides derive the case $\gamma=1$, and practical algorithms, ours included, drop it so that late steps are not down-weighted.

### P2. Baseline and advantage `[F p.485–507]`

**Have.** The reward-to-go gradient.

**But.** $G_t$ is one sampled return, so the estimate has high variance and learning is slow and unstable `[F p.485]`.

**So.** Subtract a baseline $b(s_t)$. It changes nothing in expectation `[F p.493–494]`:

$$\mathbb{E}_{a_t\sim\pi_\theta(\cdot\mid s_t)}\big[\nabla_\theta\log\pi_\theta(a_t\mid s_t)\,b(s_t)\big] = b(s_t)\,\nabla_\theta\int_{\mathcal{A}}\pi_\theta(a\mid s_t)\,\mathrm{d}a = 0$$

The near-optimal baseline is $V^{\pi_\theta}(s_t)$ `[F p.505]`, and the expected value of $G_t$ given $(s_t,a_t)$ is $Q^{\pi_\theta}(s_t,a_t)$.

**Get.** The advantage form `[F p.507]`:

$$\nabla_\theta J(\theta) = \mathbb{E}_{\tau\sim p_\theta(\tau)}\Big[\sum_{t=0}^{T-1}\gamma^{t}\,\nabla_\theta\log\pi_\theta(a_t\mid s_t)\,A^{\pi_\theta}(s_t,a_t)\Big]$$

### P3. A learned critic and GAE: A2C `[F p.509–516]`

**Have.** The advantage form, with $A^{\pi_\theta}$ unknown.

**But.** Estimating it by $G_t-\hat V_w(s_t)$ is unbiased but noisy. Estimating it by one bootstrapped step is quiet but biased wherever $\hat V_w$ is wrong `[F p.514]`.

**So.** Learn $\hat V_w$ by regression and blend all $n$-step estimates with weight $\lambda$ `[F p.234, p.515]`.

**Get.** Generalised advantage estimation. $\lambda=0$ gives the one-step error, $\lambda=1$ gives $G_t-\hat V_w(s_t)$:

$$\delta_t = r_t + \gamma\,\hat V_w(s_{t+1}) - \hat V_w(s_t),\qquad \hat A_t = \sum_{t'=t}^{T-1}(\gamma\lambda)^{t'-t}\,\delta_{t'}$$

A2C takes one gradient step per batch, and regresses the critic onto $\hat A_t+\hat V_w(s_t)$ `[F p.513, p.516]`:

$$\hat g = \frac{1}{\lvert\mathcal{B}_\theta\rvert}\sum_{(s_t,a_t)\in\mathcal{B}_\theta}\nabla_\theta\log\pi_\theta(a_t\mid s_t)\,\hat A_t$$

**Project.** `gae` (`ppo.py:161`, hold version `m6_tune.py:380`), $\lambda=0.95$. With holds and episode boundaries:

$$\delta_t = R_t + \Gamma_t\,b_t\,\hat V_w(s_{t+1}) - \hat V_w(s_t),\qquad \hat A_t = \delta_t + \lambda\,\Gamma_t\,c_t\,\hat A_{t+1}$$

$b_t=0$ only at a real ending. At the time limit $b_t=1$ and $s_{t+1}$ is the boat's actual last state, because the boat did not stop. $c_t=0$ at any episode end, so advantages never leak across episodes.

### P4. Reusing a batch: importance sampling `[A p.7–24]`

**Have.** A2C: one gradient step, then the batch is thrown away.

**But.** The expectation is over $p_\theta(\tau)$. After one step to $\theta'$ the batch comes from the wrong distribution, so a second step on it is biased `[A p.7–12]`.

**So.** Reweight by the likelihood ratio. The unknown dynamics cancel `[A p.15–18]`:

$$\frac{p_{\theta'}(\tau)}{p_\theta(\tau)} = \frac{d_0(s_0)\prod_{t=0}^{T-1}\pi_{\theta'}(a_t\mid s_t)\,P(s_{t+1}\mid s_t,a_t)}{d_0(s_0)\prod_{t=0}^{T-1}\pi_\theta(a_t\mid s_t)\,P(s_{t+1}\mid s_t,a_t)} = \prod_{t=0}^{T-1}\rho_t(\theta')$$

**Get.** An unbiased gradient at $\theta'$ from data collected at $\theta$:

$$\nabla_{\theta'}J(\theta') = \mathbb{E}_{\tau\sim p_\theta(\tau)}\Big[\Big(\prod_{t'=0}^{T-1}\rho_{t'}(\theta')\Big)\sum_{t=0}^{T-1}\gamma^{t}\,\nabla_{\theta'}\log\pi_{\theta'}(a_t\mid s_t)\,G_t\Big]$$

Its weakness is the product of $T$ ratios: the variance grows exponentially with the horizon `[A p.19]`. Per-decision weights $\prod_{t'=0}^{t}\rho_{t'}(\theta')$ remove the later ratios but not the problem `[A p.20–21]`. The slides then restrict to data from the current policy, reused for a few epochs `[A p.22–24]`.

**Project.** A batch is 4,096 holds, about 34 simulated minutes. An upwind episode is about 80 holds, so that product would have about 80 factors.

### P5. A surrogate with one ratio per sample `[A p.26–37]`

**Have.** An importance-sampled gradient with a product of ratios.

**But.** Its variance makes it unusable.

**So.** Importance-sample the *improvement* instead of the gradient. First write it with the old policy's advantage `[A p.26–28]`:

$$J(\theta')-J(\theta) = \mathbb{E}_{\tau\sim p_{\theta'}(\tau)}\Big[\sum_{t=0}^{T-1}\gamma^{t}A^{\pi_\theta}(s_t,a_t)\Big]$$

Then split it into per-step marginals and reweight each one `[A p.29–30]`:

$$J(\theta')-J(\theta) = \sum_{t=0}^{T-1}\mathbb{E}_{s_t\sim p_\theta(s_t),\ a_t\sim\pi_\theta(\cdot\mid s_t)}\Big[\frac{p_{\theta'}(s_t)}{p_\theta(s_t)}\,\rho_t(\theta')\,\gamma^{t}A^{\pi_\theta}(s_t,a_t)\Big]$$

The state ratio $p_{\theta'}(s_t)/p_\theta(s_t)$ cannot be computed. Assume the state distribution barely changes and drop it `[A p.31]`.

**Get.** The surrogate objective:

$$L_\theta(\theta') = \sum_{t=0}^{T-1}\mathbb{E}_{s_t\sim p_\theta(s_t),\ a_t\sim\pi_\theta(\cdot\mid s_t)}\Big[\rho_t(\theta')\,\gamma^{t}A^{\pi_\theta}(s_t,a_t)\Big]$$

It has $L_\theta(\theta)=0$ and $\nabla_{\theta'}L_\theta(\theta')$ at $\theta'=\theta$ equals $\nabla_\theta J(\theta)$: it agrees with the true objective to first order `[A p.37]`. The first minibatch step is exactly the A2C step.

**Project.** The ratio is computed in log space from the stored log-probability (`loss`, `ppo.py:215`).

### P6. Trust region `[A p.39–46, p.61–78]`

**Have.** The surrogate $L_\theta(\theta')$.

**But.** It is only valid while $\theta'$ stays near $\theta$. With $\hat A_t$ fixed, repeated steps keep raising $\rho_t$ where $\hat A_t \gt 0$ and push it to 0 where $\hat A_t \lt 0$: the update trusts one sampled advantage too much `[A p.39]`.

**So.** Bound how far the policy may move. If the total variation distance between $\pi_{\theta'}(\cdot\mid s)$ and $\pi_\theta(\cdot\mid s)$ is at most $\epsilon_{TV}$ at every $s$, the state distributions stay close and `[A p.45–46]`

$$J(\theta')-J(\theta)\ \ge\ L_\theta(\theta') - \sum_{t=0}^{T-1}2\,\epsilon_{TV}\,t\,C$$

with $C$ set by the horizon and the reward size.

**Get.** A constrained update: maximise $L_\theta(\theta')$ over $\theta'$ subject to that distance bound. Since $\theta'=\theta$ gives 0, the maximiser has $L_\theta(\theta')\ge 0$, and $J$ can fall by at most the small penalty. With a KL bound this is TRPO, a natural-gradient step plus line search `[A p.67–78]`; with a KL penalty it is PPO-KL `[A p.61–66]`.

### P7. PPO-Clip `[A p.48–60]`

**Have.** A constrained problem.

**But.** A constraint over all states is hard to enforce with minibatch gradient steps `[A p.48]`.

**So.** Move the limit into the objective: clip the ratio, and take the smaller of the clipped and unclipped terms `[A p.49–51]`.

**Get.**

$$L^{\mathrm{CLIP}}_\theta(\theta') = \mathbb{E}_{(s_t,a_t)\sim\mathcal{B}_\theta}\Big[\min\Big(\rho_t(\theta')\,\hat A_t,\ \operatorname{clip}\big(\rho_t(\theta'),\,1-\epsilon,\,1+\epsilon\big)\,\hat A_t\Big)\Big]$$

| | $\rho_t \lt 1-\epsilon$ | inside | $\rho_t \gt 1+\epsilon$ |
|---|---|---|---|
| $\hat A_t \gt 0$ | $\rho_t\hat A_t$: gradient pulls back | $\rho_t\hat A_t$ | $(1+\epsilon)\hat A_t$: flat, no further gain `[A p.52]` |
| $\hat A_t \lt 0$ | $(1-\epsilon)\hat A_t$: flat `[A p.53]` | $\rho_t\hat A_t$ | $\rho_t\hat A_t$: gradient pulls back `[A p.54]` |

It removes the incentive to leave the region but is not a hard constraint: ratios can still drift outside `[A p.55, p.60]`. The loss minimised over $\theta'$ and $w$ adds the critic and an entropy bonus `[A p.56–57]`:

$$\mathcal{L}(\theta',w) = -L^{\mathrm{CLIP}}_\theta(\theta') + c_V\,\mathbb{E}_{s_t\sim\mathcal{B}_\theta}\Big[\Big(\hat V_w(s_t)-\big(\hat A_t+\hat V_{w_{\mathrm{old}}}(s_t)\big)\Big)^2\Big] - c_H\,\mathbb{E}_{s_t\sim\mathcal{B}_\theta}\Big[\mathcal{H}\big(\pi_{\theta'}(\cdot\mid s_t)\big)\Big]$$

**Project.** `clipped_surrogate` (`ppo.py:200`) and `loss` (`ppo.py:215`).

- **Policy:** $a=\tanh(u)$, with $u\sim\mathcal{N}(\mu_\theta(s),\sigma^2)$ and a state-independent $\log\sigma$ (start −0.5, about −1.5 at the end). The ratio is computed on $u$, where the tanh correction cancels.
- **Batch:** 16 environments × 256 holds = 4,096 transitions. 4 epochs × 8 minibatches of 512 = 32 Adam steps, so each sample is used 4 times.
- **Settings:** $\epsilon=0.2$, $c_V=0.5$, $c_H=0.001$, learning rate 3e-4, gradient-norm clip 1, $\hat A_t$ normalised per minibatch, fixed input scales clipped at ±10 `[A p.59]`.
- **Not used:** value clipping and KL early stopping `[A p.56, p.59]`.
- **Measured:** approximate KL median 0.0045 and clip fraction 5% (midterm configuration, seed 0). The clip was rarely active; it was not logged for the tuned runs.
- **Entropy term:** the code uses the entropy of the Gaussian before the tanh, which has a closed form (`entropy`, `ppo.py:121`).

**What is left.** PPO is still on-policy: after 4 epochs the batch is discarded. That is the cost the second chain attacks.

## 2. Q-learning → SAC

> Bellman optimality → *dynamics unknown* → Q-learning → *no table for continuous states* → function approximation with replay → *the deadly triad* → target networks → *the max overestimates* → double Q → *no max over continuous actions* → an actor as maximiser (DDPG) → *the actor exploits critic errors* → twin critics (TD3) → *deterministic, hand-set exploration* → entropy in the objective → SAC, with a reparameterised actor and a learned temperature.

### S0. Q-learning `[F p.105, p.327; A p.86–87]`

**Have.** The Bellman optimality equation `[F p.105]`:

$$Q^{\ast}(s,a) = r(s,a) + \gamma\,\mathbb{E}_{s'\sim P(\cdot\mid s,a)}\Big[\max_{a'\in\mathcal{A}}Q^{\ast}(s',a')\Big]$$

**But.** $P$ is unknown, so the expectation cannot be computed.

**So.** Replace it by one sampled $s'$ and move the estimate a little toward the sampled target `[F p.327]`.

**Get.** For a transition $(s,a,r,s')$ generated by *any* behaviour policy:

$$Q(s,a)\leftarrow Q(s,a) + \eta\Big[r + \gamma\max_{a'\in\mathcal{A}}Q(s',a') - Q(s,a)\Big]$$

It is off-policy with no importance ratio `[A p.86]`, because the only expectation is over $s'\sim P(\cdot\mid s,a)$, which does not depend on who chose $a$. That is what makes a replay buffer legal, in contrast to P4. It converges for tables `[A p.87]`.

### S1. Function approximation and the deadly triad `[A p.88–105; F p.438–439]`

**Have.** Tabular Q-learning.

**But.** A continuous state space has no table, and what is learned in one state must generalise to similar ones `[A p.88]`.

**So.** Fit $\hat Q_w$ with gradient steps on replayed transitions, holding the target fixed in each step `[A p.90; F p.438]`:

$$\Delta w = \eta\,\mathbb{E}_{(s,a,r,s')\sim\mathcal{D}}\Big[\Big(r + \gamma\max_{a'\in\mathcal{A}}\hat Q_w(s',a') - \hat Q_w(s,a)\Big)\,\nabla_w\hat Q_w(s,a)\Big]$$

**Get.** Deep Q-learning from a replay buffer, with no convergence guarantee. Function approximation, bootstrapping and off-policy data together are the deadly triad `[F p.439; A p.96]`. The target moves with $w$, so this is not a regression `[A p.102]`, and errors on actions the data never tried are bootstrapped instead of corrected `[A p.93]`.

**Project.** We saw it. At the midterm configuration SAC's largest $\lvert\hat Q\rvert$ was 2,223–5,040 in the three plain runs and up to 9,062 over all 12, where achievable returns lie between −22.3 and +15.7. PPO's value loss never exceeded 0.35 on the same task.

### S2. Target networks `[A p.106–109; F p.445]`

**Have.** A target computed from the same $w$ that is being updated.

**But.** Every step moves its own target, so errors feed back.

**So.** Compute the target from a lagged copy $\bar w$: a periodic hard copy as in DQN `[F p.445; A p.107]`, or a moving average `[A p.109]`.

**Get.**

$$y = r + \gamma\max_{a'\in\mathcal{A}}\hat Q_{\bar w}(s',a'),\qquad \bar w\leftarrow m\,\bar w + (1-m)\,w$$

**Project.** `polyak` (`sac.py:260`) with $m=0.995$; the code's `tau` is $1-m=0.005$.

### S3. Maximisation bias and double Q `[A p.110–114; F p.392–397]`

**Have.** A target that takes a max over noisy estimates.

**But.** The max of noisy estimates is biased upward, and bootstrapping spreads that error through the state space `[A p.110–111]`. With $\mathbb{E}_{\hat Q}$ the expectation over the estimation noise in $\hat Q$:

$$\mathbb{E}_{\hat Q}\Big[\max_{a'\in\mathcal{A}}\hat Q(s',a')\Big]\ \ge\ \max_{a'\in\mathcal{A}}\mathbb{E}_{\hat Q}\big[\hat Q(s',a')\big]$$

**So.** Select the action with one estimator and evaluate it with another whose noise is independent `[A p.112–114]`.

**Get.**

$$y = r + \gamma\,\hat Q_{\bar w}\Big(s',\ \arg\max_{a'\in\mathcal{A}}\hat Q_w(s',a')\Big)$$

### S4. Continuous actions: an actor as the maximiser, DDPG `[A p.116–130]`

**Have.** Targets that all need a max over $a'\in\mathcal{A}$.

**But.** With continuous actions that max is an optimisation problem inside every update `[A p.119, p.128]`. Sampling methods such as CEM are one answer `[A p.120]`.

**So.** Learn the maximiser: a deterministic actor $\pi_\theta(s)$ trained by gradient ascent on the critic, through the chain rule `[A p.121, p.129]`.

**Get.** DDPG `[A p.123, p.130]`:

$$y = r + \gamma\,\hat Q_{\bar w}\big(s',\pi_{\bar\theta}(s')\big)$$

$$\nabla_\theta\,\mathbb{E}_{s\sim\mathcal{D}}\Big[\hat Q_w\big(s,\pi_\theta(s)\big)\Big] = \mathbb{E}_{s\sim\mathcal{D}}\Big[\nabla_a\hat Q_w(s,a)\big\vert_{a=\pi_\theta(s)}\,\nabla_\theta\pi_\theta(s)\Big]$$

The critic now evaluates the actor, so its fixed point is $Q^{\pi_\theta}$ as in SARSA `[A p.116–118]`, and the actor does the improvement step.

**Project.** Our planner baseline is the sampling answer: CEM, but over simulated action sequences, not over a learned $\hat Q$.

### S5. Critic errors and exploration: TD3 `[A p.132–139]`

**Have.** DDPG.

**But.** The actor climbs wherever the critic is too high, so it seeks out the critic's overestimates `[A p.133]`. And a deterministic policy only explores through added noise with a hand-set schedule `[A p.132]`.

**So.** Train two critics and bootstrap from the smaller `[A p.137]`; add noise $\zeta$ to the target action `[A p.135]`; update the actor less often `[A p.138]`.

**Get.** TD3 `[A p.139]`:

$$y = r + \gamma\min_{k\in\lbrace 1,2\rbrace}\hat Q_{\bar w_k}\big(s',\ \pi_{\bar\theta}(s')+\zeta\big),\qquad \zeta\sim\mathcal{N}(0,\sigma^2 I)$$

### S6. Entropy in the objective `[A p.140–150]`

**Have.** TD3.

**But.** The policy is still deterministic. Exploration is bolted on, and the learner commits to the first solution it finds `[A p.140–142]`.

**So.** Reward randomness itself `[A p.149]`:

$$J_\alpha(\theta) = \mathbb{E}_{\tau\sim p_\theta(\tau)}\Big[\sum_{t=0}^{T-1}\gamma^{t}\Big(r_t + \alpha\,\mathcal{H}\big(\pi_\theta(\cdot\mid s_t)\big)\Big)\Big]$$

**Get.** Soft value functions and their Bellman equation `[A p.150]`:

$$V^{\pi_\theta}_{\alpha}(s) = \mathbb{E}_{a\sim\pi_\theta(\cdot\mid s)}\big[Q^{\pi_\theta}_{\alpha}(s,a) - \alpha\log\pi_\theta(a\mid s)\big]$$

$$Q^{\pi_\theta}_{\alpha}(s,a) = r(s,a) + \gamma\,\mathbb{E}_{s'\sim P(\cdot\mid s,a),\ a'\sim\pi_\theta(\cdot\mid s')}\big[Q^{\pi_\theta}_{\alpha}(s',a') - \alpha\log\pi_\theta(a'\mid s')\big]$$

The optimal policy is proportional to $\exp(Q(s,a)/\alpha)$ `[A p.143–147]`. A small $\alpha$ makes it nearly greedy.

### S7. The SAC critic `[A p.151, p.155, p.159]`

**Have.** The soft Bellman equation, with expectations over the unknown $P$ and over $a'$.

**But.** It inherits every problem of S1–S5.

**So.** Sample $(s,a,r,s',b)$ from the buffer and $a'$ from the *current* policy, then reuse target networks (S2) and the twin minimum (S5). No target actor and no target noise are needed: the stochastic policy already smooths the target `[A p.159]`.

**Get.** For $k\in\lbrace 1,2\rbrace$ `[A p.151, p.155]`:

$$y = r + \gamma\,b\,\Big(\min_{j\in\lbrace 1,2\rbrace}\hat Q_{\bar w_j}(s',a') - \alpha\log\pi_\theta(a'\mid s')\Big),\qquad a'\sim\pi_\theta(\cdot\mid s')$$

$$L_Q(w_k) = \mathbb{E}_{(s,a,r,s',b)\sim\mathcal{D},\ a'\sim\pi_\theta(\cdot\mid s')}\Big[\big(\hat Q_{w_k}(s,a)-y\big)^2\Big]$$

**Project.** `soft_target` (`sac.py:196`) and `critic_loss` (`sac.py:217`). With holds the target is $R+\Gamma\,b\,(\cdots)$. $b=0$ only at a real ending, as in P3.

### S8. The SAC actor: reparameterisation `[A p.152–155]`

**Have.** A critic, and the wish to maximise the soft value at the states in the buffer `[A p.152]`:

$$\max_\theta\ \mathbb{E}_{s\sim\mathcal{D}}\Big[\mathbb{E}_{a\sim\pi_\theta(\cdot\mid s)}\big[\hat Q_w(s,a) - \alpha\log\pi_\theta(a\mid s)\big]\Big]$$

**But.** $\theta$ sits in the sampling distribution again, the same obstacle as in P0 `[A p.153]`. The score-function answer of P0 would work, but it is noisy and ignores that the critic is differentiable.

**So.** Reparameterise. Write the action as a deterministic function of $\theta$ and parameter-free noise, $a=f_\theta(s,\xi)$ with $\xi\sim\mathcal{N}(0,I)$ `[A p.153–154]`.

**Get.** A loss whose gradient flows through the action into the critic `[A p.155]`:

$$L_\pi(\theta) = \mathbb{E}_{s\sim\mathcal{D},\ \xi\sim\mathcal{N}(0,I)}\Big[\alpha\log\pi_\theta\big(f_\theta(s,\xi)\mid s\big) - \min_{k\in\lbrace 1,2\rbrace}\hat Q_{w_k}\big(s,f_\theta(s,\xi)\big)\Big]$$

**Project.** `sample_action` (`sac.py:148`) and `actor_loss` (`sac.py:228`), with $f_\theta(s,\xi)=\tanh\big(\mu_\theta(s)+\sigma_\theta(s)\odot\xi\big)$. The slides use a plain Gaussian. The tanh keeps actions in [−1, 1] and needs a change-of-variables term in the log-probability (`tanh_log_det`, `ppo.py:110`), for $a=\tanh(u)$ with two action dimensions:

$$\log\pi_\theta(a\mid s) = \log\mathcal{N}\big(u;\ \mu_\theta(s),\sigma_\theta(s)^2\big) - \sum_{j=1}^{2}\log\big(1-\tanh^2(u_j)\big)$$

### S9. A learned temperature `[A p.156–158]`

**Have.** SAC with a fixed $\alpha$.

**But.** The right $\alpha$ depends on the reward scale and changes during training, so it is hard to tune `[A p.156]`.

**So.** Fix a minimum entropy instead: require $\mathbb{E}_{s_t\sim p_\theta(s_t),\ a_t\sim\pi_\theta(\cdot\mid s_t)}[-\log\pi_\theta(a_t\mid s_t)]\ge\mathcal{H}_{\min}$, and treat $\alpha$ as the multiplier of that constraint `[A p.156–157]`.

**Get.** A loss for $\alpha$, minimised by gradient descent `[A p.157–158]`. Entropy below $\mathcal{H}_{\min}$ raises $\alpha$; entropy above it lowers $\alpha$:

$$L(\alpha) = \mathbb{E}_{s\sim\mathcal{D},\ a\sim\pi_\theta(\cdot\mid s)}\Big[-\alpha\,\big(\log\pi_\theta(a\mid s)+\mathcal{H}_{\min}\big)\Big]$$

**Project.** `alpha_loss` (`sac.py:244`), $\mathcal{H}_{\min}=-2$, which is minus the action dimension. In the tuned upwind run $\alpha$ fell from 0.2 to about 0.002 while the entropy stayed at −2.

### SAC as run in the project `[A p.158]`

- **Loop:** act with $\pi_\theta$, store the transition, sample 256 from the buffer, then one critic step, one actor step, one $\alpha$ step and one target update (`update`, `sac.py:290`).
- **Reuse:** buffer of 400k transitions, 5,000 random steps first, one update per stored transition. Each transition is drawn about 256 times, against 4 uses in PPO.
- **Networks:** twin critics, an actor with state-dependent $\sigma$, $\log\sigma$ clipped to [−5, 2].
- **Measured (tuned run, seed 0):** $\hat Q$ mean 8.8 and maximum 10.1 at 10M decisions.

**What is left.** Twin critics and target networks were already on at the midterm, and the critic still diverged (S1). What removed it was changing the learner's problem, half-second holds among four changes, not the algorithm. Which change did it was not isolated, so say it as a likely cause.

## 3. The two chains side by side

| | PPO | SAC |
|---|---|---|
| Data under the expectation | $\mathcal{B}_\theta$: the current policy only | $\mathcal{D}$: all past policies |
| Why reuse is allowed | ratio $\rho_t(\theta')$ plus staying close: an approximation (P5–P7) | the target needs only $s'\sim P(\cdot\mid s,a)$: exact (S0) |
| Gradient through the sampling | score function (P0) | reparameterisation through the critic (S8) |
| Critic | $\hat V_w$, on-policy, $\lambda$-weighted targets (P3) | $\hat Q_w$, off-policy, one-step bootstrap (S7) |
| What keeps it stable | clip range $\epsilon$ (P7) | target networks and the twin minimum (S2, S5) |
| Exploration | learned $\sigma$ with a small entropy bonus $c_H$ | entropy in the objective, learned $\alpha$ (S6, S9) |
| Uses of each sample, project | 4 | about 256 |
| Gradient steps per 10M decisions, project | about 7.8k | about 1M |
| What the project saw | value loss at most 0.35; 0–13 of 40 check runs at 2M decisions | largest $\lvert\hat Q\rvert$ in the thousands at the midterm; 19–24 of 40 at 2M decisions |

The last row's check-run counts are from the any-leg task in one shared configuration, 10 PPO seeds and 5 SAC seeds.

The two chains meet: with a Boltzmann policy, an entropy-regularised loss and on-policy data, the Q-learning and policy-gradient updates are the same `[A p.161]`.
