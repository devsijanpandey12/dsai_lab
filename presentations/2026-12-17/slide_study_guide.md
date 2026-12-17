# Slide-by-Slide Study Guide — Progress Review (2026-12-17)

**Companion to:** `presentations/2026-12-17/presentation.html` (11 Interactive Slides) · `presentation.pdf` (11 Pages)  
**Purpose:** Give you a clear, plain-English understanding of **every slide, graph, metric, and concept** in today's progress presentation so you can explain it naturally and confidently to Sir — without getting mixed up with the older proposal deck in `presentations/`.

---

## 1. The 60-Second Big Picture (How Everything Connects)

Your 11 slides tell one simple, logical story in **3 experiments**:

1. **EXP-01 (Live Mininet/OVS Proof — Slides 3–4):** Proves the **problem** on real virtual switches. Polling switches every `1 s` hammers controller CPU (`+42.4%` flood CPU) and parses `4.92×` more flow rows than `5 s` polling, while polling every `5 s` stays blind during sudden traffic spikes. → *So fixed polling fails; we need adaptive control.*
2. **EXP-02 (IDS Competitor Benchmark — Slides 5–7):** Proves our **Stage-1 detector choice**. Instead of blindly assuming LightGBM is best, we benchmarked it on clean, deduplicated InSDN data against XGBoost, Random Forest, and a 25-epoch PyTorch 1D-CNN using only 12 OpenFlow-visible features. LightGBM wins on accuracy (`0.9992` Macro-F1), false alarms (`0.021%` FPR), and CPU speed (`0.035 ms`). → *So we freeze LightGBM as Stage 1.*
3. **EXP-03 (RL Controller Benchmark — Slides 8–10):** Proves our **Stage-2 RL brain**. Using a fast Gymnasium simulator grounded in EXP-01 and EXP-02's real measurements, our `RL-PPO` agent learns to dynamically adjust polling speed and graduated mitigation (`Observe → Meter → 10 s Drop → 60 s Block`). It beats static hard-blocking, tuned heuristics, and Double DQN across 5 seeds (`p = 1.82e-12`), cutting CPU by `67.5%` and preventing TCAM overflow completely.

---

## 2. Plain-English Cheat Sheet (Key Terms in This Deck)

- **`os-ken 3.1.1`:** OpenStack's maintained drop-in fork of Ryu for Python 3.10+. Exact same OpenFlow 1.3 code/API, just compatible with modern Ubuntu 22.04.
- **`OFPMeterMod` (Proposal Risk 1 Retired):** An OpenFlow 1.3 command that throttles (rate-limits) suspicious traffic on the switch instead of hard-blocking it. Some older Linux kernels don't support it, so we tested it directly on our VM (`meter=1, 10,000 kbps`) and confirmed it works natively on OVS 2.17.12.
- **`FlowStats` (`OFPFlowStatsRequest` / `Reply`):** Periodic messages where the controller asks every switch for active flow counters (`packet_count`, `byte_count`, `duration`). Polling faster (`1 s`) gives fresher data but spikes controller CPU.
- **TCAM (Switch Flow Table Memory):** Limited fast memory inside switches that stores active forwarding/drop rules. If a spoofed DDoS flood or 60-second hard-block (`M3`) fills TCAM to `100%`, legitimate rules get evicted and normal traffic collapses.
- **Goodput:** Useful throughput (Mbps) actually delivered to **legitimate** users (`h1–h6 → h7`), ignoring attack packets.
- **Macro-F1 vs. Benign FPR:**
  - **Macro-F1** averages F1 equally across Benign and Attack classes (harder to game than plain accuracy).
  - **Benign FPR** is the % of *normal* user flows mistakenly flagged as attacks. Lower is critical — even `1%` FPR on a busy network drops hundreds of real users.
- **`p50` / `p95` Latency:** `p50` is the median (typical) inference time per flow; `p95` is the 95th-percentile tail latency (worst 5% of calls). Both must stay under `1.0 ms` for Stage 1 so the SDN controller doesn't choke.
- **PPO vs. Double DQN:**
  - **PPO (Proximal Policy Optimization):** On-policy actor-critic algorithm that makes small, clipped policy updates — very stable across random seeds.
  - **Double DQN:** Off-policy value-based algorithm using a replay buffer and two Q-networks to reduce overestimation — fast to train, slightly higher seed variance here.
- **Pareto Frontier (Slide 9, Fig 2):** Shows the trade-off curve between **higher attack recall** and **lower controller CPU** across three reward priority settings (*Overhead-First*, *Balanced*, *Security-First*). Being up-and-left on this graph means better security at lower cost.
- **Paired Wilcoxon Signed-Rank Test (`p = 1.82e-12`):** A non-parametric statistical test comparing two methods on the *exact same* 40 traffic episodes. `p < 0.05` is statistically significant; `p = 1.82e-12` means the improvement is virtually impossible by chance.
- **Reward Hacking:** When an RL agent finds a "lazy cheat" in the reward formula (e.g., ignoring attacks to keep CPU near 0%, or blocking everything to get 100% recall). We explicitly audit each reward term separately ($r_{\text{tcam}} = 0.00$, recall ~90%, goodput `97.28%`) to prove no cheating happened.

---

## 3. Slide-by-Slide Walkthrough (Slides 01–11)

### Slide 01 — Progress Review Cover
- **What is on this slide:** Title, date (`December 17, 2026`), GitHub repo (`github.com/devsijanpandey12/dsai_lab`), and the 4 completed deliverables (`Testbed`, `EXP-01`, `EXP-02`, `EXP-03`).
- **What to say (~20 s):**
  > *"Good morning/afternoon Sir. Following your guidance to run structured experiments with locked hyperparameters, authentic logs, competitor benchmarks, and output graphs, today I'm sharing our verified results from Stages 2 through 6. All configs, scripts, raw CSVs, and figures are also pushed to GitHub."*

---

### Slide 02 — Verified SDN Testbed & Reproducibility (Stages 2–3)
- **What is on this slide:**
  - Top 4 KPI boxes: `132/132` 3-switch/12-host pingall (`0%` dropped), native `OFPMeterMod` verified, `4 vCPU / 5.8 GiB / 23 GB` Ubuntu 22.04.5 LTS VM, and `100% Real` YAML → CSV → PNG pipeline on GitHub.
  - **Left Panel (`Verified Software Stack — 3 SDN Layers`):** Stacked visually in actual SDN plane order:
    - *Application Plane (Ochre):* `LightGBM 4.7.0`, `XGBoost 3.2.0`, `scikit-learn 1.7.2`, `PyTorch 2.14.1+cpu`, `Gymnasium 1.4.0`, `SB3 2.9.2`.
    - *Control Plane (Indigo):* `os-ken 3.1.1` (OpenStack's Python 3.10 drop-in fork of Ryu with identical OpenFlow 1.3 API).
    - *Data Plane (Sage):* `Mininet 2.3.0`, `Open vSwitch 2.17.12 (OF 1.3)`, `iperf3 3.9`, `hping3`.
    - *3 Setup Fixes Verified:* Resized VM (`1→4 vCPU`, `1.9→5.8G` RAM), expanded Ubuntu LVM disk (`12→23G`), and pinned `os-ken 3.1.1` after `5.0` dropped `osken-manager`.
  - **Right Panel (`Authenticity & Research Hygiene Protocol`):** Clean `01 → 04` pipeline (Locked YAML Configs → Machine-Written Raw Logs → Programmatic 300-DPI Figures → Proposal Risk 1 Retired via native `OFPMeterMod`).
- **Why it matters:** Shows Sir that everything runs on a real, reproducible SDN testbed — not hand-waved simulations — and that we fixed real environment issues (`os-ken 5.0` CLI removal, VM sizing, LVM expansion).
- **What to say (~25 s):**
  > *"First, we built and verified our Ubuntu 22.04 SDN testbed with Mininet 2.3, OVS 2.17.12, and os-ken 3.1.1 — the Python 3.10 drop-in fork of Ryu. Two important milestones here: our 3-switch, 12-host topology passed 132 out of 132 pings cleanly, and native kernel OFPMeterMod works directly on OVS 2.17.12, which retires Risk 1 from our proposal. Every experiment below reads a locked YAML file and generates all graphs straight from raw CSV logs."*

---

### Slide 03 — EXP-01 Design: Live Static Polling Overhead Baseline
- **What is on this slide (3 clean visual blocks):**
  1. **Top-Left Topology Diagram (SVG):** Visual tree of our live Mininet network — `os-ken 3.1.1` controller polling `Core Switch s1` (5 s / 2 s / 1 s), branching down to green `Edge Switch s2` (normal users `h1–h6` + goodput target `Server h7`) and red `Edge Switch s3` (attacker bots `h8–h12`, where `h8` sends the `100 pkt/s` spoofed SYN flood), plus the 3 OpenFlow priorities (`Priority 200` 5-tuple IPv4, `Priority 150` ARP-only, `Priority 0` Table-Miss).
  2. **Top-Right Spec Grid + Hypothesis:** Four quick tiles from `exp01_polling.yaml` (`5 s · 2 s · 1 s` static poll rates, `60 s` episode, `~385 Packet-In/s` flood load, logged telemetry) above the short Expected vs. Verified box (`4.92×` FlowStats rows and `+42.4%` flood CPU confirmed).
  3. **Middle 60-Second Timeline Bar:** Three color-coded blocks showing the exact live run: green **`0–20 s` Benign** (`iperf3 h1 → h7`), red **`20–45 s` Controlled SYN Flood** (`h8 → h7`, `100 pkt/s` spoofed), and blue **`45–60 s` Recovery** (TCAM expiry & CPU cooldown).
  4. **Bottom Ochre Bar (Engineering Catch Fixed):** On our very first run, `peak_tcam` was only `5` because `Priority 150` lacked `eth_type=0x0806` and shadowed IPv4 flood packets in hardware; scoping it strictly to ARP produced authentic `1,150–1,495` TCAM rules.
- **Why it matters:** Point straight at the topology diagram and timeline bar while talking — Sir understands the whole experiment in 10 seconds, and the ARP catch proves the testbed was genuinely debugged on live switches.
- **What to say (~25 s):**
  > *"In EXP-01, before adding any AI, we tested our core systems premise live on this 3-switch, 12-host Mininet topology. Across the 60-second timeline at the bottom — 20 seconds of benign iperf3 traffic, 25 seconds of controlled spoofed SYN flooding from h8 at 100 packets per second, and 15 seconds of recovery — we ran fixed 5-second, 2-second, and 1-second polling runs. We also caught and fixed a real OpenFlow ARP rule-shadowing bug on the first trial so the flood genuinely reached the controller."*

---

### Slide 04 — EXP-01 Live Results & Figures
- **What is on this slide:**
  - Top 4 KPIs: `4.92×` more FlowStats rows parsed (`21,131 → 103,859`), `+42.4%` higher flood CPU (`30.81% → 43.88%`, peak `62.4%`), `+63.5%` overall mean CPU (`13.78% → 22.53%`), and `1,150–1,495` total peak TCAM rules.
  - **How to read Fig 1 (Left, 3 stacked time-series plots):**
    - *Top panel (CPU %):* Red line (`1 s` poll) shoots up to `62.4%` during the red-shaded flood window (`20–45 s`), clearly higher than orange (`2 s`) and green (`5 s`).
    - *Middle panel (Active TCAM on max switch):* Notice how the green (`5 s`) line stays completely flat in wide 5-second staircases — proving it is **blind/stale** during fast flood changes and recovery.
    - *Bottom panel (Legitimate Goodput):* Under `1 s` polling (red), legitimate `iperf3` throughput dips sharply down to `55–60 Mbps` during peak flood load.
  - **How to read Fig 2 (Right, 3 bar charts):** Clean **monotonic** (strictly increasing step-by-step, *not* "monolithic") staircase from `5 s → 2 s → 1 s` in FlowStats rows parsed, phase CPU (Benign vs. Flood separated), and overall 60 s episode mean CPU (`66 → 165 → 324` switch-to-controller replies).
- **What to say (~30 s):**
  > *"Here are the live measurements from Mininet. Moving from 5-second to 1-second polling forces the controller to parse 4.92 times more FlowStats entries and raises flood-phase CPU by 42.4%, peaking at 62.4% while dipping legitimate goodput to 55–60 Mbps. Conversely, in the middle panel of Figure 1, 5-second polling stays flat and blind for full five-second blocks. Neither fixed extreme works — directly motivating adaptive RL polling."*

---

### Slide 05 — EXP-02 Design: Stage-1 IDS Competitor Benchmark
- **What is on this slide:**
  - Top 4 KPIs: InSDN cleaned from `343,889` raw rows down to `201,249` unique flows (`142,431` exact duplicates removed), `12` strict OpenFlow-native features (no IP/Timestamp/DPI), `70/15/15` stratified split + 5-fold CV, and `< 1.0 ms` CPU inference budget.
  - Main table: Exact locked hyperparameters, rounds/epochs, and 4-vCPU training times for all 4 competitors (`LightGBM`, `XGBoost`, `Random Forest`, and `Compact 1D-CNN` trained for `25` epochs).
  - Bottom callouts: Real upstream InSDN cleaning catches — fixing a trailing space typo (`'DDoS '` in `OVS.csv`) and excluding `209` DPI-only rows (`Web-Attack`, `U2R`) that OpenFlow counters cannot see — followed by the **12 OpenFlow-Native Features** strip listed explicitly at the bottom of the slide:
    - *Header & Timing (Blue):* **1. `Dst Port`** (target service port, e.g., 80/443), **2. `Protocol`** (TCP/UDP/ICMP), **3. `Flow Duration`** (how long the flow lasted).
    - *Packet & Byte Counters (Green):* **4. `Tot Fwd Pkts`**, **5. `Tot Bwd Pkts`** (packets forward vs. backward), **6. `TotLen Fwd Pkts`**, **7. `TotLen Bwd Pkts`** (total bytes forward vs. backward).
    - *Derived Rates & Size (Ochre):* **8. `Flow Byts/s`**, **9. `Flow Pkts/s`**, **10. `Fwd Pkts/s`**, **11. `Bwd Pkts/s`** (traffic speed counters), **12. `Pkt Size Avg`** (average packet bytes — tiny ~64 B during SYN floods).
- **Why it matters:** Directly answers Sir's question *"Don't just pick LightGBM — compare it fairly against strong competitors with locked hyperparameters and clean, leak-free data."*
- **What to say (~25 s):**
  > *"Next, in EXP-02, we tested whether LightGBM really beats strong competitors on InSDN. For strict scientific hygiene, we fixed an upstream trailing-space label bug, excluded 209 DPI-only rows, dropped all IP and timestamp identifiers, restricted all models to the exact 12 features observable via OpenFlow FlowStats, and removed 142,431 exact duplicates so no duplicate could leak across train and test. All four models were trained with locked hyperparameters and timed on CPU against our 1-millisecond SDN budget."*

---

### Slide 06 — EXP-02 Benchmark Results: LightGBM Wins Every Axis
- **What is on this slide:**
  - Main benchmark table (`n = 30,188` unique held-out test flows; `n = 1,000` single-flow CPU timings):
    - **LightGBM:** `0.9992` Macro-F1, `0.9990` recall, **`0.021%` FPR** (`2` false alarms out of `9,527` benign flows), **`0.035 ms` p50** (`29×` under the 1 ms budget) → **PASS & Frozen Winner**.
    - **XGBoost:** `0.9980` F1, `0.116%` FPR, `0.174 ms` p50 (`5×` slower than LightGBM).
    - **Random Forest:** `0.9991` F1, `0.063%` FPR, but **`5.158 ms` p50** (**FAILS** the 1 ms budget by `5.2×`!).
    - **Compact 1D-CNN (25 epochs):** `0.9357` F1, **`11.87%` FPR** (`1,131` benign flows wrongly flagged — `565×` worse than LightGBM!).
  - **How to read Fig 1 (Bottom Left):** Grouped bars showing Macro-F1, Recall, PR-AUC, plus the rightmost FPR bar where the red 1D-CNN bar towers way above the three tree models.
  - **How to read Fig 2 (Bottom Right):** Left panel shows log-scale latency boxplots against the red dashed `1.0 ms` budget line (Random Forest sits far above it!). Right panel is the accuracy-vs-latency trade-off scatter where LightGBM sits cleanly in the top-left sweet spot.
- **What to say (~30 s):**
  > *"The benchmark confirms LightGBM as the clear winner on every axis. It achieves the highest Macro-F1 at 0.9992, the lowest benign false positive rate at just 0.021% — only two false alarms out of 9,527 normal flows — and the fastest single-flow CPU inference at 0.035 milliseconds. Random Forest matches accuracy but violates our 1-millisecond live SDN latency budget by 5.2x, while the compact 1D-CNN suffers an unusable 11.87% false positive rate."*

---

### Slide 07 — EXP-02 Overfitting Audit & Per-Attack Recall
- **What is on this slide:**
  - **How to read Fig 4 (Top, 3 subplots):**
    1. *Left (`1D-CNN Training Dynamics`):* Validation loss (pink dashed) spikes wildly at epochs 6 and 22 because heavy-tailed packet rates destabilize BatchNorm — explaining why CNN struggles on raw tabular flow counters.
    2. *Middle (`GBDT Convergence`):* LightGBM's train and validation log-loss sit right on top of each other and drop smoothly together — zero overfitting gap!
    3. *Right (`LightGBM Feature Gain`):* Shows which OpenFlow counters drove decisions: `Pkt Size Avg` (`32.4%`), `Dst Port` (`25.1%`), `Tot Bwd Pkts` (`15.3%`), `TotLen Bwd Pkts` (`8.7%`).
  - **How to read Fig 5 (Bottom Left Heatmap):** Per-attack recall across the 5 OpenFlow-visible attack families. LightGBM hits **`100.00%`** on `BFA`, `BOTNET`, and `DDoS`, `99.97%` on `DoS`, and `99.87%` on `Probe`; 1D-CNN drops to `75.00%` on DDoS and `79.17%` on BOTNET.
  - **Right card (`Overfitting Audit & Scientific Honesty`):** Directly pre-empts the *"Is 0.9992 overfitting?"* question.
- **Likely question from Sir & clean answer:**
  - *Sir: "0.9992 looks very high — are you sure it's not overfitting or memorizing IPs?"*
  - *You:* *"We specifically audited that, Sir. All IPs, Flow IDs, and timestamps were dropped, 142,431 exact duplicates were removed before splitting, train and validation log-loss overlap cleanly, and 5-fold CV is 0.9988 ± 0.0002. Published papers on InSDN (P3 and P5) report 99.19% to 99.92% as well because InSDN flows separate sharply on packet size and port. Crucially, we acknowledge that offline InSDN accuracy does not guarantee live Mininet accuracy due to domain shift — so we freeze LightGBM as Stage 1, calibrate its threshold live in EXP-04, and place our core novelty in Stage-2 RL control."*

---

### Slide 08 — EXP-03 Design: Trace-Driven MDP & Locked RL Hyperparameters
- **What is on this slide (clean 4-block left MDP card + 2 right tables):**
  - **Left Panel (`Trace-Driven MDP`, visually organized top-to-bottom):**
    1. **Empirical Anchor (Blue bar):** "Anchored to EXP-01/02" simply means our fast Gymnasium simulator is calibrated to our **own real measurements** from EXP-01 (`30.8% / 33.2% / 43.9%` CPU & `79.1 Mbps` goodput) and EXP-02 (LightGBM rates), rather than made-up numbers.
    2. **Visual $s_t \rightarrow a_t$ Flow (`8-D State` → `12 Joint Actions`):**
       - **Left box ($s_t \in [0, 1]^8$):** 8 normalized metrics — $\hat{p}_{\text{atk}}$ (attack score), $u_{\text{cpu}}$ (CPU), $r_{\text{pktin}}$ (Packet-In rate), $u_{\text{tcam}}$ (TCAM usage), $H_{\text{src}}$ & $H_{\text{port}}$ (source/port entropy), $\tau_{\text{flow}}$ (mean flow duration), $\rho_{\text{prev}}$ (previous poll/mitigation action). FlowStats only refresh when the chosen poll stride fires.
       - **Right box (`12 Actions = 3 × 4`):** Pick 1 of 3 polling strides (`5 s`, `2 s`, `1 s`) AND 1 of 4 graduated mitigations (`M0 Obs`, `M1 Meter`, `M2 10s Drop`, `M3 60s Blk`) on a uniform `1 s` tick ($\gamma = 0.95$, `180 s` episode).
    3. **Color-Coded Reward Formula (Eq. 2):**
       $$r_t = +w_1 \cdot \text{TPR} - w_2 \cdot \text{FPR} - w_3\left(0.5\,u_{\text{cpu}} + 0.5\,r_{\text{poll}}\right) - w_4 \cdot \max\left(0,\; u_{\text{tcam}} - 0.70\right)$$
       Green = catch attacks, Red = penalize false alarms, Ochre = save CPU & polling cost, Blue = penalize TCAM overflow above 70%.
    4. **4 Evaluation Regimes Grid (40 paired episodes):** `1. Flash Crowd`, `2. Volumetric DDoS`, `3. Slow-HTTP & Port Probe`, `4. Mixed Multi-Vector Wave`.
  - **Right Panels:** Locked `exp03_rl.yaml` hyperparameters (`64×64` MLP, `100k` steps, `5` seeds for both `RL-PPO` and true `RL-DDQN`) + the **3 Pareto Reward Profiles** (*Overhead-First*, *Balanced*, *Security-First* — weight sets $w_1 \dots w_4$ used to train RL) + the **3 Non-RL Baselines** (do *not* mix these up with the Pareto profiles!):
    - **`B1` (Fixed 1 s + M3 Hard):** Static 1-second polling + immediate 60-second hard blocks (`M3`).
    - **`B2` (Fixed 5 s + M3 Hard):** Static 5-second polling + immediate 60-second hard blocks (`M3`).
    - **`B3` (Tuned Heuristic Ladder):** Hand-crafted threshold rules (`M0 → M1 → M2`, no RL).
- **What to say (~30 s):**
  > *"In EXP-03, we trained our Stage-2 RL controller in a fast Gymnasium environment grounded in our real EXP-01 CPU curves and EXP-02 detector rates. At every 1-second tick, the agent sees an 8-dimensional SDN state and picks one of 12 joint actions combining polling stride and graduated mitigation, trained over 100,000 steps across 5 random seeds for both PPO and true Double DQN, plus a 3-profile Pareto sweep against three strong baselines."*

---

### Slide 09 — EXP-03 Results: 5-Seed Benchmark, Wilcoxon Tests & Pareto Frontier
- **What is on this slide:**
  - Main comparison table (Balanced profile, 40 paired episodes):
    - **`B1` (1 s + M3 Hard):** Highest raw recall (`95.56%`) ONLY because it blasts `M3` hard blocks everywhere — paying `38.95%` CPU, `87.05%` peak TCAM (overflow!), `9.39%` FPR, and only `86.75%` goodput.
    - **`B2` (5 s + M3 Hard):** Low CPU (`15.61%`), but slow detection (`2.82 s` TTD), weak recall (`81.98%`), and still overflows TCAM (`87.45%`).
    - **`B3` (Tuned Heuristic):** Strong hand-tuned competitor (`152.64` return), still uses `17.97%` CPU and `1.35 s` TTD.
    - **`RL-DDQN` (5 seeds):** Strong return (`156.98 ± 2.4`) and lowest CPU (`11.83%`), but lower recall (`86.20%`) and wider TCAM variance (`54.35%`).
    - **`RL-PPO` (5 seeds — Winner):** Highest return (**`158.22 ± 1.25`** — `2×` tighter stability than DDQN), **`12.64%` CPU** (`-67.5%` vs `B1`, `-29.7%` vs `B3`), **`43.89%` peak TCAM** (zero overflow!), **`97.28%` goodput**, **`0.40 s` TTD**, and paired Wilcoxon **`p = 1.82e-12`** against every baseline!
  - **How to read Fig 1 (Bottom Left):** Learning curve shows PPO (green) rising cleanly above `B3` (dashed) with a narrow `±1 std` band; right boxplot shows `RL-PPO` inference takes `0.165 ms` p50 (so **Stage 1 `0.035 ms` + Stage 2 `0.165 ms` = `0.200 ms` total** — `7,115×` faster than monolithic DRL paper `[S3]` at `1,423 ms`!).
  - **How to read Fig 2 (Bottom Right):** Clean Pareto frontier showing operators can tune `RL-PPO` smoothly from *Overhead-First* (`83.4%` recall @ `10.5%` CPU) → *Balanced* (`89.5%` @ `12.6%` CPU) → *Security-First* (`91.5%` @ `18.5%` CPU, `97.2%` goodput), dominating static `B1` and `B2`.
- **Likely questions from Sir & clean answers:**
  - *Sir: "Why is PPO's recall 89.47% when B1 has 95.56%?"*
    - *You:* *"Because B1 achieves 95.56% by firing permanent 60-second hard blocks at every suspicious surge — causing 9.39% collateral FPR, 87% TCAM saturation, and 38.95% CPU. Under the Balanced profile, PPO deliberately uses gentle M1 metering during ambiguous flash crowds to preserve 97.28% goodput and cut CPU by 67.5%. And under our Security-First weights, PPO climbs to 91.5% recall while still preserving 97.2% goodput and half of B1's CPU."*
  - *Sir: "Why is RL-PPO's FPR 1.80% here when LightGBM had 0.021% on Slide 6?"*
    - *You:* *"Slide 6 tested LightGBM on clean offline InSDN flows. Slide 9 includes aggressive flash-crowd surges that deliberately look like DDoS bursts; static B1 suffers 9.39% FPR there, and RL-PPO cuts that collateral damage by 80.8% down to 1.80%."*
  - *Sir: "Double DQN is faster than PPO in latency and training — why choose PPO?"*
    - *You:* *"Both DDQN (0.028 ms) and PPO (0.165 ms) sit far below the 0.50 ms Stage-2 latency budget, so speed is already solved by both. We choose PPO because it delivers higher return (158.22 vs 156.98), higher recall (89.47% vs 86.20%), zero TCAM overflow (43.89% vs 54.35%), and 2× tighter stability across seeds."*

---

### Slide 10 — 180 s Multi-Vector Wave: Behavioral Proof & Anti-Reward-Hacking Audit
- **What is on this slide:**
  - **How to read the 4-panel trace (`B1` red vs. `RL-PPO` green across a single 180 s episode with 3 consecutive events):**
    - *Panel 1 (Mitigation Tier):* `B1` (red dashed) jumps straight to `M3 (60 s Block)` during the yellow Flash Crowd! `RL-PPO` (green) stays calmly on `M1 (Meter)` during Flash Crowd, steps up to `M2 (10 s Soft-Drop)` during the red Volumetric DDoS and blue Slow-HTTP attack, and never needs `M3` (`0.0%` usage).
    - *Panel 2 (Controller CPU %):* `RL-PPO` cuts CPU roughly in half throughout the entire 180 seconds.
    - *Panel 3 (Switch TCAM %):* The dashed red line is the `70%` overflow hinge. During DDoS (`t = 61–95 s`), `B1` pins TCAM at **`100%` for 75 full seconds**! `RL-PPO` caps TCAM at **`56%`** and auto-clears back to `6%` within 10 seconds once the attack ends.
    - *Panel 4 (Legitimate Goodput %):* During the Flash Crowd (`t = 26–47 s`), `B1` crashes normal user goodput to **`70%`**, whereas `RL-PPO` preserves **`99%`** goodput!
  - Bottom 3 cards summarize Flash Crowd, DDoS TCAM protection, and our anti-reward-hacking audit ($r_{\text{tcam}} = 0.00$ across all 40 episodes; `M3` usage autonomously converged to `0.0%`).
- **Why does `B1`'s curve move up and down if it's a "static" baseline?**
  - `B1` is **static in its policy** (it *never* adapts — always polling every `1 s` and firing `M3` hard blocks), NOT a flat constant number. Its CPU, TCAM, and Goodput move because the **incoming network traffic changes** over the 180 seconds (benign → Flash Crowd → Volumetric DDoS → Slow-HTTP). When the Flash Crowd hits (`t = 26–47 s`), `B1` panics with `M3` blocks so goodput drops to `70%`; when DDoS hits (`t = 61–95 s`), `B1` fills TCAM to `100%` for 75 seconds!
- **What to say (~30 s):**
  > *"Slide 10 visually proves our entire thesis in one 180-second episode. During the yellow Flash Crowd, static B1 panics with 60-second hard blocks and crashes legitimate goodput to 70%, while RL-PPO stays on M1 rate-limiting and preserves 99% goodput. Then during the red Volumetric DDoS, B1 slams switch TCAM to 100% for 75 seconds, whereas RL-PPO escalates to M2 10-second soft-drops, caps TCAM at 56%, halves controller CPU, and auto-clears cleanly. Across all 40 episodes, PPO logged zero TCAM overflow penalty and autonomously avoided destructive 60-second blocks."*

---

### Slide 11 — Progress Tracker & Stage 7 (`EXP-04`) Next Step
- **What is on this slide:**
  - Left table: Status tracker (`Stages 2, 3, 4, 5, 6` all **DONE** and on GitHub; `Stage 7 / EXP-04` is **NEXT**).
  - Top right: Exact plan for **Stage 7 (`EXP-04`)** — plug `frozen_lightgbm_stage1.pkl` (`0.035 ms`) + trained `ppo_balanced` weights (`0.165 ms`) directly inside live `os-ken 3.1.1` on Mininet + OVS, calibrate the Stage-1 threshold for live Mininet traffic, and run live `B1`, `B2`, `B3`, and `RL-PPO` across all 4 traffic regimes with native `OFPMeterMod`.
  - Bottom right: Two focused feedback questions to invite Sir's input:
    1. Are our `EXP-01 / EXP-02 / EXP-03` controls, hyperparameters, and statistical rigor solid for Section IV of the paper?
    2. Should we also include a **port-agnostic ablation** (dropping `Dst Port` in `EXP-02`) alongside live `EXP-04` Mininet benchmarks?
- **What to say (~20 s):**
  > *"To wrap up, Stages 2 through 6 are complete and pushed to GitHub. Our immediate next milestone is Stage 7 — EXP-04 — where we deploy our frozen LightGBM and trained PPO policy directly inside live os-ken and Mininet with native OFPMeterMod. Before launching EXP-04, I'd love your feedback on two quick questions: whether our experimental controls and statistics look solid for Section IV, and whether you'd like us to add a port-agnostic ablation dropping Destination Port alongside the live Mininet run."*

---

## 4. One-Glance Number Cheat Sheet (For Q&A)

| Experiment | Key Verified Metric | Exact Number |
|---|---|---|
| **Testbed** | 3-switch / 12-host pingall · Native `OFPMeterMod` | `132/132` (`0%` drop) · `meter=1` (`10,000 kbps`) |
| **EXP-01** | `1 s` vs `5 s` FlowStats rows parsed | `103,859` vs `21,131` (**`4.92×`**) |
| **EXP-01** | `1 s` vs `5 s` Flood Mean CPU (Peak) | `43.88%` (`62.4%` peak) vs `30.81%` (**`+42.4%`**) |
| **EXP-02** | Deduplicated InSDN dataset (`12` OpenFlow features) | `343,889 → 201,249` unique (`142,431` dups dropped) |
| **EXP-02** | **LightGBM** Test Macro-F1 / FPR / 5-Fold CV / CPU | `0.9992` / `0.021%` (`2/9,527`) / `0.9988±0.0002` / **`0.035 ms`** |
| **EXP-02** | Random Forest CPU · 1D-CNN Benign FPR | `5.158 ms` (**FAIL** `5.2×` over) · `11.87%` (`565×` worse) |
| **EXP-03** | **RL-PPO** Return (5 seeds) · Paired Wilcoxon vs all | **`158.22 ± 1.25`** · **`p = 1.82e-12`** |
| **EXP-03** | **RL-PPO** CPU · Peak TCAM · Goodput · TTD | `12.64%` (`-67.5%` vs B1) · `43.89%` ($r_{\text{tcam}} = 0$) · `97.28%` · `0.40 s` |
| **EXP-03** | **Combined Stage 1 + Stage 2 CPU Latency** | **`0.200 ms`** p50 (`0.035 + 0.165 ms`, **`7,115×`** faster than `[S3]`) |
