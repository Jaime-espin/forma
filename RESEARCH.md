# Research — The Science Behind FORMA

As a self-trained athlete who tries to perform and compete, I try to learn as much as I can about the science behind training. As a software engineering student, I am also interested in how to apply these algorithms to measure performance. That is the aim of this project: to understand the science of training well enough to build software that interprets the data meaningfully.

Training cannot be fully captured in numbers, perception of effort matters, context matters, and the same workout affects two athletes very differently. But there are models that get surprisingly close, and understanding them is the foundation of this project.

---

## The Core Problem

How do you know if you are ready to perform tomorrow?

Your body is always balancing two opposing forces:

- **Training makes you fitter** — through adaptation: muscle repair, cardiovascular improvement, efficiency gains.
- **Training makes you tired** — through accumulated stress: cellular damage, glycogen depletion, central nervous system fatigue.

The key insight is that **fatigue accumulates faster than fitness, but also dissipates faster**. This is why tapering before a race works: you reduce load, fatigue drops quickly, and fitness — which decays more slowly — stays near its peak. The brief window where fitness is high and fatigue is low is when you perform best.

The question is: can we model this mathematically?

---

## The Banister Fitness-Fatigue Model (1975)

Eric Banister, a Canadian exercise physiologist, was the first to formalise this into a mathematical model. His paper *"Modeling Elite Athletic Performance"* (1991) proposed what is now called the **Two-Component Model** or **Fitness-Fatigue Model**:

$$P(t) = p_0 + k_1 \cdot g(t) - k_2 \cdot h(t)$$

Where:

| Symbol | Meaning |
|---|---|
| $P(t)$ | Predicted performance at time $t$ |
| $p_0$ | Baseline performance |
| $g(t)$ | Fitness component (positive response to training) |
| $h(t)$ | Fatigue component (negative response to training) |
| $k_1, k_2$ | Individual gain constants (calibrated from real performance data) |

Both $g(t)$ and $h(t)$ are computed as **exponentially weighted sums** of past training loads. The model says: performance equals your fitness minus your fatigue, weighted by how strongly each affects you personally.

This is the theoretical foundation. In practice, calibrating $k_1$ and $k_2$ requires repeated performance tests over months, which makes it more of a research tool than an everyday training aid.

---

## CTL / ATL / TSB — The Practical Implementation

Andrew Coggan  (the same physiologist who defined FTP) popularised a simplified version of Banister's model that became the standard in endurance sports. It is used by TrainingPeaks, Garmin, Wahoo, and many others.

The simplification: instead of calibrating individual constants, it uses fixed time windows derived from physiological research.

| Variable | Full Name | What it represents | Time window |
|---|---|---|---|
| **CTL** | Chronic Training Load | Long-term fitness | ~42 days |
| **ATL** | Acute Training Load | Short-term fatigue | ~7 days |
| **TSB** | Training Stress Balance | Form = CTL − ATL | — |

The 42-day and 7-day windows are not arbitrary, they approximate the timescales at which aerobic adaptations build and acute fatigue resolves, respectively, based on empirical observation across many athletes.

### The Mathematics — Exponential Moving Average

Both CTL and ATL are calculated as **exponentially weighted moving averages (EMA)** of daily training load. The update rule for each day is:

$$CTL_t = CTL_{t-1} \cdot e^{-1/42} + TSS_t \cdot \left(1 - e^{-1/42}\right)$$

$$ATL_t = ATL_{t-1} \cdot e^{-1/7} + TSS_t \cdot \left(1 - e^{-1/7}\right)$$

On rest days, $TSS_t = 0$, so both values decay naturally. CTL decays slowly (fitness is hard to lose), ATL decays quickly (fatigue resolves within days).

**TSB (Form):**

$$TSB = CTL - ATL$$

| TSB range | Interpretation |
|---|---|
| Very negative (< −20) | High fatigue — risk of overtraining or injury |
| Slightly negative | Building phase — normal during hard training blocks |
| Zero | Equilibrium |
| Slightly positive (+5 to +25) | Peak form window — ideal for racing |
| Very positive (> +25) | Detraining — too much rest, fitness declining |

The "sweet spot" before a target race is a TSB between roughly +5 and +20. Too much taper and fitness starts to drop; too little and fatigue masks it.

---

## Training Stress Score (TSS) — The Input

CTL and ATL are only as good as the daily training load input that feeds them. This input is called **TSS (Training Stress Score)**, originally defined by Coggan for cycling with a power meter:

$$TSS = \frac{t \times NP \times IF}{FTP \times 3600} \times 100$$

Where $NP$ is Normalised Power, $IF$ is Intensity Factor ($NP / FTP$), and $t$ is duration in seconds. A one-hour ride exactly at FTP scores 100 TSS.

The challenge: **TSS requires a power meter**. For running and multi-sport athletes, several proxies exist:

| Method | Based on | Requires |
|---|---|---|
| **rTSS** (running TSS) | Pace and lactate threshold pace | GPS + known threshold pace |
| **hrTSS** (heart rate TSS) | Time in heart rate zones | Heart rate monitor + threshold HR |
| **Relative Effort** | Strava's proprietary formula | Heart rate data (Strava-specific) |

For FORMA, **hrTSS** is the most practical approach because heart rate data is available for almost all activities regardless of sport type, and it does not require sport-specific calibration.

The hrTSS formula approximates TSS using the ratio of average heart rate to threshold heart rate and time spent at effort:

$$hrTSS \approx \frac{t \times \left(\frac{HR_{avg}}{HR_{threshold}}\right)^2 \times 100}{3600}$$

This is a simplification, but it is consistent and sport-agnostic — which matters when your dataset includes running, cycling, trail running, hiking, kayaking, and ski touring.

---

## Supercompensation — The Biological Basis

The CTL/ATL model is a mathematical abstraction of a well-established physiological phenomenon: **supercompensation**.

The cycle works as follows:

1. **Training stimulus** — workout applies stress, temporarily reducing performance capacity
2. **Fatigue phase** — body is in recovery; performance is below baseline
3. **Supercompensation** — if recovery is adequate, the body adapts *beyond* its previous baseline
4. **Detraining** — if no new stimulus is applied, fitness returns to baseline

The timing of the next training session within this cycle determines whether training leads to adaptation or accumulating fatigue. Too early = overtraining. Too late = no adaptation. This is the biological reality that CTL/ATL/TSB tries to track.

---

## Limitations of the Model

It is important to be honest about what these models cannot capture:

- **Individual variation** is large. The 42/7 day windows are averages; some athletes recover faster, some slower.
- **Sleep, nutrition, life stress** are invisible to the model. An athlete with a perfect TSB can still perform poorly if they slept four hours.
- **Sport specificity is ignored.** Running/trail fatigue and cycling fatigue stress completely different tissues. Cardiovascular `hrTSS` captures metabolic stress across all sports, but summing cycling and running load in a single `ACWR` creates both *false positives* (high cycling volume raising risk alarms even with zero impact) and *false negatives* (sudden running/downhill spikes masked by a large cycling CTL base).
- **Injury risk & lack of variation.** Acute load spikes and repetitive, non-varied training days require dedicated models: **EWMA ACWR** isolated to impact sports, **Monotony & Strain** (Foster), plus subjective/objective recovery tracking.

These limitations are why more sophisticated tools exist (HRV monitoring, lactate testing, performance testing) and why platforms like Intervals.icu allow users to customise the time constants.

---

## Mechanical Impact Load & ACWR (Standard 7 / 28-Day EWMA)

To separate metabolic fitness from musculoskeletal tissue stress, FORMA models **mechanical impact load** exclusively on impact disciplines (`Carrera`, `Trail Running`), excluding non-impact cross-training (`Ciclismo`, `Gravel`, `MTB`, swimming, strength, hiking/walking).

### Equivalent Impact Load (Downhill Eccentric Weighting)
Running uphill is mainly concentric and metabolically expensive, whereas running downhill forces quadriceps and calves into **eccentric braking contractions**, driving structural muscle damage, tendon strain, and delayed-onset muscle soreness disproportionate to heart rate. We model daily mechanical stress using equivalent impact kilometers:

$$\text{ImpactLoad} = \frac{\text{Distance (m)}}{1000} + k_{\text{descent}} \cdot \frac{\text{Elevation Loss (m)}}{100}$$

FORMA uses a conservative default of $k_{\text{descent}} = 0.5$ (falling back to `elevation_gain` only when `elevation_loss` is missing in legacy exports).

### Why 7 / 28-Day EWMA is the Standard for ACWR
While Coggan's metabolic **CTL/ATL** uses `42` and `7` days to track slow aerobic adaptations, the established sports-science standard for injury-risk **ACWR** (Gabbett, 2016; Williams et al., 2017) compares a **7-day acute window** against a **28-day chronic window** (4 microcycles):

- **Tissue tolerance decays faster than aerobic fitness** after a layoff, so a 28-day chronic baseline detects return-to-running overload spikes better than 42 days.
- **Why EWMA over simple rolling averages:** Williams et al. (2017) demonstrated that simple 7d/28d rolling averages treat a workout 27 days ago equally to yesterday and suffer from mathematical *coupling* artifacts. FORMA implements the Williams et al. (2017) daily decay factor $\lambda = \frac{2}{N+1}$ ($N=7$ acute, $N=28$ chronic, with a minimum chronic threshold of `2.0` impact-km/day to prevent post-layoff spikes):
  - `0.80 – 1.30`: Sweet Spot (progressive adaptation, low injury risk)
  - `1.30 – 1.50`: Caution zone (rapid spike)
  - `> 1.50`: High overload / injury-risk zone

---

## Training Monotony & Strain (Foster, 1998)

Even when weekly volume stays moderate, doing the same load every single day without easy/rest variation drives overtraining and illness. Carl Foster (1998) quantified this across each 7-day rolling window (including rest days as `0.0`):

$$\text{Monotony} = \frac{\mu_{\text{7d}}}{\sigma_{\text{7d}}} \qquad \text{Strain} = \left(\sum_{i=1}^{7} L_i\right) \times \text{Monotony}$$

Where $\mu_{\text{7d}}$ is the 7-day mean systemic daily load (`hrTSS`) and $\sigma_{\text{7d}}$ is the 7-day sample standard deviation ($n - 1$, capped at `10.0` when variation approaches zero). A **Monotony > 2.0** indicates insufficient day-to-day load polarization and flags increased illness/overuse risk.

---

## Benchmark Efficiency & Readiness (Phases 2–4 Foundation)

Inspired by Andreas Almgren's block-testing methodology (isolating a single variable over 4–6 week blocks), per-second streams and daily wellness bridge the gap between external load and internal response:

### Grade Adjusted Pace (GAP — Minetti et al., 2002)
Running on flat ground has a nearly speed-independent energy cost of $C(0) = 3.6\text{ J}\cdot\text{kg}^{-1}\cdot\text{m}^{-1}$. Minetti et al. (2002) measured oxygen consumption on a treadmill across slopes from `-45%` to `+45%` and modeled metabolic cost $C(g)$ as a 5th-degree polynomial of grade $g$:

$$C(g) = 155.4 g^5 - 30.4 g^4 - 43.3 g^3 + 46.3 g^2 + 19.5 g + 3.6$$

Equating metabolic power between sloped and flat running ($C(0) \cdot v_{\text{GAP}} = C(g) \cdot v_{\text{real}}$) yields the flat-equivalent speed:

$$v_{\text{GAP}} = v_{\text{real}} \cdot \frac{C(g)}{3.6}$$

- **Uphill ($g > 0$):** Concentric muscle contractions (~25% mechanical efficiency) lift body mass against gravity, causing energy cost to climb sharply (`1.66x` at `+10%`, `3.49x` at `+30%`).
- **Downhill ($g < 0$):** Gravity assists forward motion down to a metabolic minimum near `-18%`, before steep slopes require heavy **eccentric braking** (lower oxygen cost than concentric work, but high mechanical strain).
- **FORMA practical safeguards:** Slope is smoothed over `~40 m` active distance chunks (eliminating `1 m` barometric altitude staircase spikes and resetting across pauses), strictly clamped to `[-0.30, +0.30]` (preventing degree-5 polynomial blowup and hike transitions), and floored at `0.85` on descents so technical trail running does not artificially depress `EF`.

### Efficiency Factor (`EF`) & Cardiac Decoupling (`Pa:Hr`)
- **Efficiency Factor (EF):** $(v_{\text{GAP\_avg}} \times 60) / HR_{\text{avg}}$ (in `(m/min) / bpm`) across repeatable `#bench_<slug>` running/trail sessions, evaluated after discarding an adaptive warmup (`10 min` for sessions $\ge 30$ min, `5 min` for $15\text{–}30$ min, `0` below $15$ min; configurable).
- **Cardiac Decoupling (`Pa:Hr`):** percentage drift $(\text{EF}_1 - \text{EF}_2) / \text{EF}_1 \times 100$ splitting the post-warmup block strictly by cumulative moving time (`< 5%` indicates solid aerobic durability).
- **Subjective + Objective Readiness:** combining next-day HRV/RHR/sleep with 10-second post-run RPE (`1–10`) and localized soreness (`0–3`) to catch hidden fatigue before tissue pain turns into injury.

---

## Alternatives and Extensions

| Model | Description | Use case |
|---|---|---|
| **Banister (full)** | Calibrated $k_1$, $k_2$ constants; predicts actual performance | Research, elite coaching |
| **CTL/ATL/TSB (Coggan)** | Fixed time constants; tracks fitness/fatigue balance | General endurance training |
| **ACWR** (Acute:Chronic Workload Ratio) | ATL/CTL ratio; focus on injury risk | Running load management |
| **HRV-based load** | Uses heart rate variability as fatigue proxy | Daily readiness monitoring |
| **PMC with custom τ** | Same model, user-tuned time constants | Advanced self-coaching |

---

## Why This Matters for FORMA

FORMA uses hrTSS as the input signal and implements the CTL/ATL/TSB model to generate a **Performance Management Chart** — the same visualisation used by TrainingPeaks and Garmin Connect — but driven entirely by personal data, with full transparency into how every number is calculated.

The goal is not just to replicate what commercial platforms do. It is to understand *why* the model works, where it breaks down, and eventually extend it — starting with an AI layer that interprets the numbers in context rather than just displaying them.

---

## Key References

- Banister, E.W. (1991). *Modeling elite athletic performance*. In H. Green, J. McDougal, & H. Wenger (Eds.), *Physiological Testing of Elite Athletes*. Human Kinetics.
- Coggan, A. (2003). *The Science of the Performance Manager*. TrainingPeaks. → [Article](https://www.trainingpeaks.com/learn/articles/the-science-of-the-performance-manager/)
- Foster, C. (1998). *Monitoring training in athletes with reference to overtraining syndrome*. Medicine & Science in Sports & Exercise, 30(7), 1164–1168.
- Gabbett, T.J. (2016). *The training—injury prevention paradox: should athletes be training smarter and harder?* British Journal of Sports Medicine, 50(5), 273–280.
- Minetti, A.E., Moia, C., Roi, G.S., Susta, D., & Ferretti, G. (2002). *Energy cost of walking and running at extreme uphill and downhill slopes*. Journal of Applied Physiology, 93(3), 1039–1046.
- Williams, S., West, S., Cross, M.J., & Stokes, K.A. (2017). *Better way to determine the acute:chronic workload ratio?* British Journal of Sports Medicine, 51(3), 209–210.
- Bourdon, P.C. et al. (2017). *Monitoring Athlete Training Loads: Consensus Statement*. International Journal of Sports Physiology and Performance.
- Busso, T. (2003). *Variable dose-response relationship between exercise training and performance*. Medicine & Science in Sports & Exercise.
- [Intervals.icu — Fitness/Fatigue documentation](https://forum.intervals.icu/t/fitness-fatigue-and-form/63)