# Complete Slide-by-Slide Study Guide & Concept Dictionary

**Companion to:** `presentation.html` (29 Interactive Slides) · `presentation.pdf` (34 Printable Pages) · `literature_matrix.md`  
**Goal:** Understand **every single concept, term, code line, equation, numerical check, and paper** in the deck from first principles—nothing skipped, nothing left vague—so you can walk your Kathmandu University PhD supervisor ("Sir") through every slide naturally and answer any deep technical question with total clarity.

---

## Part A: Plain-English Glossary (Every Term in the 29-Slide Deck)

Read this once before practicing. If Sir asks *"What exactly do you mean by X?"*, the clean, accurate answer is right here.

### 1. Networking, Packets & SDN Internals
- **Control Plane (The Brain):** Software layer that makes global routing and security decisions (*"Where should this flow go?"*, *"Should this source be rate-limited or dropped?"*).
- **Data Plane (The Muscle):** Switches that forward, rate-limit, or drop packets at hardware speed (**line rate** = wire speed with negligible delay).
- **Application Plane:** High-level programs sitting above the SDN controller—our LightGBM IDS + RL control policy lives here.
- **Northbound API (Python / REST):** Interface between the **Application Plane** (our AI app) and the **Control Plane** (the Ryu controller).
- **Southbound API (OpenFlow 1.3):** Standardized protocol used by the **SDN Controller** to query statistics from switches and install match-action rules down into them.
- **Ryu vs. ONOS:** **Ryu** is a lightweight, Python-native OpenFlow 1.3 controller (ideal for direct LightGBM + PyTorch/Stable-Baselines3 integration in a 3-month internship); **ONOS** is a heavier Java-based carrier controller (used in Paper P2).
- **Open vSwitch (OVS) & Mininet:** **OVS** is a production-grade virtual OpenFlow 1.3 switch; **Mininet** emulates a realistic multi-switch, multi-host Linux network inside a single Ubuntu machine (**Containernet** extends Mininet with Docker containers).
- **5-Tuple Flow Key:** The five packet header fields that uniquely identify a network flow in OpenFlow switches—without ever reading encrypted packet payload:
  1. **Source IP (`Src IP`)** — e.g., `10.0.0.5`
  2. **Destination IP (`Dst IP`)** — e.g., `10.0.0.9`
  3. **Protocol** — e.g., `TCP (6)` or `UDP (17)`
  4. **Source Port (`Src Port`)** — e.g., `51422`
  5. **Destination Port (`Dst Port`)** — e.g., `443` (HTTPS)
- **TCAM (Ternary Content-Addressable Memory) & Priority Lookup:** Ultra-fast hardware memory inside switches that checks **all** flow rules in parallel in a single clock cycle. Rules carry numeric **priorities** (e.g., `300`, `200`, `100`, `0`); the **highest-priority matching rule wins**.
  - **Why TCAM matters:** TCAM is expensive, power-hungry, and strictly limited (often only a few thousand entries). If a naive IDS writes long 60-second block rules for spoofed flood sources, TCAM fills up and **evicts legitimate rules**—forcing normal packets to miss the table and hammer the controller!
- **Table-Hit vs. Table-Miss:**
  - **Table-Hit:** Packet matches an existing TCAM row → forwarded/metered/dropped in hardware at line rate (controller CPU untouched).
  - **Table-Miss (Priority 0):** No rule matches → switch wraps the packet header in a **`Packet-In`** event and asks the controller what to do.
- **OpenFlow 1.3 Primitives Used in Our System:**
  - `Packet-In`: Switch → Controller reactive alert when a new flow misses TCAM.
  - `OFPFlowStatsRequest` / `OFPFlowStatsReply` (`FlowStats`): Controller → Switch periodic poll asking for per-flow `packet_count`, `byte_count`, and `duration` counters.
  - `OFPFlowMod`: Controller → Switch command to install/update/delete a match-action rule (forward or drop).
  - `OFPMeterMod`: Controller → Switch command attaching a **bandwidth rate-limiter** (throttles suspect bursts safely without disconnecting users).
  - **OVS `netdev` / Linux TC Fallback:** Some Linux kernel OVS versions restrict kernel-space OpenFlow meters; our engineering fallback uses OVS user-space datapath (`netdev`) or Linux Traffic Control (`tc`) policing so rate-limiting works reliably on any Ubuntu VM.
- **`idle_timeout` vs. `hard_timeout`:**
  - `idle_timeout = 10s`: Switch auto-deletes the rule if no matching packets arrive for 10 seconds → frees TCAM fast and lets falsely flagged users recover quickly.
  - `hard_timeout = 60s`: Switch deletes the rule unconditionally after 60 seconds, even if attack traffic keeps arriving.

### 2. Cybersecurity, Traffic Regimes & Features
- **IDS / IPS / IDPS:** **IDS** detects passively; **IPS** blocks/mitigates actively; **IDPS** combines both.
- **DPI (Deep Packet Inspection) & Scope Boundary:** Reading application-layer payload bytes (needed to spot SQL injection or XSS strings). OpenFlow switches do *not* inspect encrypted payloads; therefore our work cleanly scopes to **flow-visible attacks** (`DoS`, `DDoS`, `Slow-HTTP`, `Port Probes`) and keeps payload exploits (`SQLi`, `XSS`, `U2R`) explicitly out of scope.
- **Four Controlled Traffic Regimes in Our Testbed:**
  1. **Benign + Flash Crowd:** Sudden legitimate `iperf3` / HTTP spike (e.g., exam results day) — tests whether our policy avoids false-positive drops.
  2. **Volumetric DDoS (`hping3` SYN/UDP flood):** Short duration (~0.4 s), huge packet rate (~480 pkt/s), tiny packets (~64 B), collapsing source entropy — stresses `Packet-In` queues and TCAM.
  3. **Slow-Rate HTTP & Port Probe (`Scapy`):** Slow-HTTP keeps connections open long (~42 s) at tiny packet rates (~0.3 pkt/s); Port Probes hit many destination ports so $H_{\text{port}}$ jumps toward ~0.92.
  4. **Mixed Multi-Vector Wave:** Concurrent normal users plus shifting attack types within a single 5-minute episode.
- **Shannon Entropy ($H_{\text{src}}$, $H_{\text{port}}$):** Measures spread/randomness of active IPs or ports, normalized to $[0, 1]$:
  $$H(X) = -\sum_{i} p_i \log_2 p_i$$
  - **$H_{\text{src}}$:** Normal diverse users → high (~0.85); concentrated flood from a few bots → drops sharply (~0.14).
  - **$H_{\text{port}}$:** Normal web traffic (ports 80/443) → low (~0.12); port scan across hundreds of ports → spikes sharply (~0.92).
- **Goodput (Legitimate Throughput):** Useful throughput (Mbps) actually delivered to **legitimate** hosts (`h1–h6` → `h7`), excluding attack packets and retransmissions.

### 3. Machine Learning, Feature Alignment & Statistics
- **OpenFlow-Native Feature Alignment (InSDN 84 Features ↔ Ryu):** Offline datasets like InSDN compute 84 flow features (including deep packet flags and bidirectional inter-arrival stats) using PCAP tools like CICFlowMeter. A live Ryu controller only sees OpenFlow `FlowStats` counters (`packet_count`, `byte_count`, `duration`, ports, IPs). Training LightGBM strictly on the **shared OpenFlow-native subset** eliminates train–deploy feature mismatch!
- **LightGBM (Gradient-Boosted Decision Trees):** Fast tree ensemble that evaluates tabular flow features on CPU in **< 1 ms** (no GPU required). Each tree asks simple threshold questions (e.g., `pkt_rate > 120?`), sums leaf log-odds scores, and applies a sigmoid $\sigma(\sum \text{leaf})$ to output attack probability $\hat{p}_{\text{atk}} \in [0,1]$.
- **Data-Leakage Hygiene & Class Imbalance:** Drop `NaN`/`Inf`, use a **stratified 70/15/15 split**, fit any scalers strictly on training folds (never on validation/test), apply **inverse class weights** so rare slow-DoS/probe flows aren't drowned out, calibrate probabilities on Mininet flows, and **freeze LightGBM** before training RL.
- **Metrics & Significance Testing:**
  - **TPR (Recall):** Fraction of true attacks caught: $\text{TP} / (\text{TP} + \text{FN})$.
  - **FPR (False Positive Rate):** Fraction of benign flows wrongly flagged/penalized: $\text{FP} / (\text{FP} + \text{TN})$.
  - **Macro F1:** Unweighted average of F1 across classes (cannot be gamed by class imbalance).
  - **TTD (Time-to-Detect):** Seconds from attack onset until detection.
  - **Paired Wilcoxon Signed-Rank Test:** Non-parametric statistical test used across $\ge 5$ random seeds to prove RL's gains over baselines are statistically significant without assuming Gaussian distributions.

### 4. Reinforcement Learning, MDP Math & Two-Phase Training
- **i.i.d. Classification vs. Sequential Control:** Supervised ML treats every flow as independent and identically distributed (**i.i.d.**) and outputs a one-shot label. It cannot reason about **delayed hardware consequences** (e.g., installing a 60 s drop rule now fills TCAM and evicts legitimate flows 15 seconds later). RL optimizes **cumulative discounted return** $\mathbb{E}[\sum_{k \ge 0} \gamma^k r_{t+k+1}]$ across time.
- **Markov Decision Process $\mathcal{M} = (\mathcal{S}, \mathcal{A}, \mathcal{P}, \mathcal{R}, \gamma)$:**
  - $\mathcal{S}$: 8-D normalized state vector in $[0,1]^8$.
  - $\mathcal{A}$: 12 discrete joint actions (`3` polling strides × `4` mitigation levels).
  - $\mathcal{P}(s_{t+1} \mid s_t, a_t)$: Unknown stochastic transition kernel (flash crowds, attack timing, OpenFlow queueing delays) → mathematically requires **model-free DRL** instead of tabular Dynamic Programming.
  - $\mathcal{R}$: Multi-objective step reward balancing security vs. collateral, CPU, and TCAM.
  - $\gamma = 0.95$: Discount factor (~20-step planning horizon).
- **Markov Property & $\rho_{\text{prev}}$:** Future state must depend only on $(s_t, a_t)$. Including the prior enforcement/polling state $\rho_{\text{prev}}$ inside $s_t$ tells the agent what rules are currently active.
- **Polling Stride Optimization (Dynamic Polling Interval):** Choosing *how often* Ryu sends `OFPFlowStatsRequest` to the switches instead of using one rigid timer—polling every **5 seconds** (stride = 5 ticks) during calm traffic to save controller CPU, every **2 seconds** (stride = 2) during suspicious surges, and every **1 second** (stride = 1) during confirmed attacks for fast detection and mitigation.
- **Exact Discrete-Time MDP vs. Semi-MDP (SMDP):** Variable polling intervals (5 s / 2 s / 1 s) would normally create variable step durations and irregular discounting ($\gamma^{\Delta t}$). Stepping on a **uniform 1-second control tick** where the action sets the **polling stride** (`poll every 5, 2, or 1 ticks`) keeps discounting mathematically exact at $\gamma = 0.95$.
- **TCAM Hinge Penalty $\max(0, u_{\text{tcam}} - 0.70)$:** Zero penalty whenever TCAM usage is below 70% (healthy headroom); linearly increasing penalty above 70% so the agent avoids table overflow before hitting 100%.
- **PPO vs. Double DQN:**
  - **PPO (On-Policy Actor-Critic):** Clipped policy updates keep learning stable during sudden noisy traffic bursts.
  - **Double DQN (Off-Policy Value-Based):** Uses an experience replay buffer (very sample-efficient on 12 discrete actions) and separates action selection from target evaluation to prevent Q-value overestimation.
- **Two-Phase Training (Trace-Driven Gym → Live Mininet):** Running 100,000 steps in real-time Mininet at 1 step/s would take **~27 hours per seed**. Phase A replays real Mininet + InSDN traces in a fast Gymnasium simulator at **1000× speed** (100k–200k steps in minutes); Phase B deploys the converged policy inside live Ryu + Mininet for online fine-tuning and hardware measurement.
- **Reward Hacking:** When an RL agent exploits a poorly balanced reward (e.g., blocking everyone to get 100% TPR, or ignoring attacks to keep CPU at 0%). We prevent it by logging every reward term separately, enforcing a recall floor, and sweeping 3 Pareto profiles (*Security-First*, *Balanced*, *Overhead-First*).

---

## Part B: Complete Slide-by-Slide Walkthrough (Slides 1–29 / PDF Pages 1–34)

---

### Slide 1 (PDF p. 1) — Title & Proposal Narrative
- **Purpose:** Opens cleanly with your Kathmandu University BTech AI identity, 3-month (12-week) scope, Mininet + Ryu deliverables, 5 Crossref-verified papers, and the 5-section narrative roadmap on the right.
- **What to say (20s):** *"Good morning Sir. Today I'm presenting my 3-month internship proposal on Overhead-Aware Adaptive IDS and Graduated Mitigation in SDN using Deep Reinforcement Learning. I've structured it in five logical parts: SDN fundamentals, five Crossref-verified papers isolating our gap, our stage-by-stage architecture, the formal MDP and training strategy, and our controlled 12-week evaluation plan."*

---

### Section 01 · SDN Mechanics & The IDS Bottleneck

### Slide 2 (PDF p. 2) — Section 01 Opener
- **Purpose:** Clean breath before Section 01—sets expectations for the next four slides (decoupled planes, 5-tuple + TCAM lookup, `Packet-In`/`FlowStats` paths, and the centralized IDS paradox).

### Slide 3 (PDF p. 3) — Why Software-Defined Networking Changes Security
- **Visual:** Side-by-side comparison of a **Legacy Network** (local control + switch hardware fused inside every box → blind to distributed floods, manual vendor CLI) vs. **SDN** (three decoupled layers: Application Plane running our LightGBM + RL, Control Plane running Ryu with global view, Data Plane OVS-1/2/3 switches linked via Southbound OpenFlow 1.3).
- **Key message:** SDN already hands an AI defender built-in **sensors** (global flow counters) and **actuators** (`OFPFlowMod`, `OFPMeterMod`) in pure Python software—what's missing is resource-aware control intelligence connecting them.

### Slide 4 (PDF p. 4) — Inside an OpenFlow Switch: 5-Tuple Header, TCAM Lookup & Core OpenFlow Primitives
- **Top Strip — 5-Tuple Flow Key:** Shows an actual incoming packet broken into the exact 5 header fields an OpenFlow switch matches at hardware speed (`Src IP: 10.0.0.5`, `Dst IP: 10.0.0.9`, `Protocol: TCP (6)`, `Src Port: 51422`, `Dst Port: 443`)—while the encrypted payload is explicitly ignored.
- **Middle — Concrete 4-Row TCAM Priority Table (Scanned Highest Priority First):**
  - **Priority `300`:** `src=10.0.0.66 → DROP (hard=60s)` → skipped (`src ≠ .66`).
  - **Priority `200`:** `dst=10.0.0.9, TCP 443 → OUT:port 3 (idle=30s)` → **✓ First match wins! (Table-Hit)** — packet leaves switch at line rate; controller CPU is never touched.
  - **Priority `100`:** `dst=10.0.0.0/24 → METER 1 (rate cap)` → not reached because Priority 200 already matched.
  - **Priority `0`:** `* (table-miss) → Send Packet-In` → fallback catch-all rule when *no* higher rule matches.
- **Concrete Table-Miss Example (to say aloud to Sir):** Imagine a brand-new spoofed bot packet arrives from `10.0.0.77` heading to port `80` (HTTP). It fails Priorities `300`, `200`, and `100`, hits Priority `0` (**Table-Miss**), and triggers a **`Packet-In`** message up to Ryu!
- **Bottom 4-Card Strip — Core OpenFlow Primitives Explained Clearly:**
  1. **`Packet-In` (Table-Miss Alert, Switch → Ryu):** Triggered whenever an unknown packet hits Priority `0`. The switch sends the packet header (or buffered ID) up to Ryu asking *"What rule should I apply?"* During a spoofed-IP DDoS flood, thousands of fake flows miss TCAM at once—creating a **`Packet-In` flood** that hammers controller CPU!
  2. **`OFPFlowMod` (Rule Writer, Ryu → Switch):** The command Ryu sends back down to install, update, or delete a TCAM row (e.g., `OUT:port 3` or `DROP`) with an explicit priority and timeout.
  3. **`OFPMeterMod` (Rate-Limiter, Ryu → Switch):** Installs a hardware/OVS bandwidth meter (e.g., `METER 1`) that throttles suspicious bursts to a safe ceiling instead of abruptly killing legitimate sessions—essential for surviving flash crowds!
  4. **`idle_timeout` vs. `hard_timeout` & `FlowStats`:**
     - `idle_timeout` (e.g., `10s` or `30s`): Switch deletes the rule automatically after $N$ seconds with **no matching packets** → great for quick recovery from false positives and freeing scarce TCAM slots.
     - `hard_timeout` (e.g., `60s`): Switch deletes the rule strictly after $N$ seconds **no matter what**, even if attack packets are still arriving.
     - `FlowStats` (`OFPFlowStatsRequest` / `Reply`): Periodic telemetry query Ryu sends every $\Delta t$ seconds to read `packet_count`, `byte_count`, and `duration` counters for every active TCAM rule.
- **Why this impresses Sir:** You don't just name-drop OpenFlow—you explain the exact packet-level hardware lookup and every control message that powers both the bottleneck (Slides 5–6) and our RL action space (Slides 16 & 21).

### Slide 5 (PDF p. 5) — Two Paths That Load the Controller: `Packet-In` & `FlowStats`
- **Visual:** 3-swimlane sequence diagram (`Hosts` ↔ `OVS Switch` ↔ `Ryu Controller`):
  - **Path A (Reactive Flow Setup):** First packet misses TCAM → switch sends `Packet-In` → Ryu installs `OFPFlowMod` → subsequent packets hit TCAM at line rate (CPU free).
  - **Path B (Proactive IDS Polling):** Every $\Delta t$ seconds (`5s / 2s / 1s`), Ryu sends `OFPFlowStatsRequest` and receives `OFPFlowStatsReply` counters.
- **Systems insight:** Both paths hit the **exact same controller CPU queue and southbound TCP link**—setting up Slide 6!

### Slide 6 (PDF p. 6) — Aggressive Static IDS Can Exhaust the Controller It Protects *(Interactive!)*
- **Live Demo (Click all 3 pills in front of Sir):**
  1. **DDoS + Static 1s IDS (Bottleneck):** Unconditional 1 s polling + `Packet-In` floods drive CPU/southbound load up while 60 s hard blocks fill TCAM and drop legitimate flash-crowd users.
  2. **Benign Traffic (5s Polling):** Calm baseline—coarse 5 s polling keeps CPU low and throughput optimal.
  3. **DDoS + Proposed RL Policy:** Tightens polling only during threats and applies graduated mitigation (`OFPMeterMod` / 10 s Soft-Drop) to bound CPU and TCAM while preserving legitimate users.
- **Epistemic honesty & Verified Survey Anchor (Bottom-Right Card):** Point to the top-right label (`illustrative queueing dynamics`)—these gauges illustrate the queueing mechanism rather than fabricated measurements. Then point directly to **Janabi, Kanakis & Johnson (*IEEE Access*, Vol. 12, pp. 164097–164120, Nov. 2024 · 49 cites · DOI `10.1109/access.2024.3493384`)**:
  - *What the survey covers:* A comprehensive review of ML, DL, and non-DL SDN-IDS architectures, public datasets, and emulation setups.
  - *What it proves for our pitch:* Coupling heavy ML/DL inspection onto the centralized controller while forwarding large volumes of flow statistics over the southbound channel degrades throughput and triggers **controller overload**.
  - *Its explicit open challenge:* Sustainable **real-time traffic processing** and **adaptive, low-overhead IDS design** remain unresolved architectural gaps—directly motivating our lightweight LightGBM + RL adaptive polling system.

---

### Section 02 · Verified Literature Matrix & Earned Gap

### Slide 7 (PDF p. 7) — Section 02 Opener
- **Purpose:** Signals transition from first-principles SDN mechanics to peer-reviewed empirical evidence.

### Slide 8 (PDF p. 8) — Before Designing a Model: Two Hard Facts from Literature
- **Left Panel — InSDN Dataset (`[S2]`, Elsayed et al., IEEE Access 2020 · 435 cites · `10.1109/access.2020.3022633`):**
  - **343,939 flows** (`68,424` normal · `275,515` attack), **84 features**, **7 attack classes**.
  - Explicitly contrasts **In-Scope OpenFlow-Visible attacks** (`DoS`, `DDoS`, `Slow-HTTP`, `Probes`) vs. **Out-of-Scope DPI attacks** (`SQLi`, `XSS`, `Payload U2R`).
- **Right Panel — Two Hard Empirical Facts:**
  1. **Fact 1 (Offline accuracy is saturated — `[P3]`):** **99.19%** on InSDN using only **6 features** (Ataa et al., 2024) → chasing +0.1% offline accuracy is *not* novel.
  2. **Fact 2 (Heavy monolithic DRL is too slow — `[S3]`):** **99.85%** accuracy via LFTS-RNN + PC-JTFOA + DRL on NSL-KDD/WPPD, **but 1,423 ms response time** (Kanimozhi & Ramesh, *Scientific Reports* 2025, 33 cites, `10.1038/s41598-025-24869-w`) → breaks live sub-second SDN control budgets.

### Slide 9 (PDF p. 9) — Six Peer-Reviewed Papers: Findings & Limitations Across ML, DL & DRL
- **Purpose:** Complete side-by-side verified **Literature Matrix** clearly badged with **2 ML/DL baselines (`[P1]`, `[P3]`)** and **4 Peer-Reviewed RL papers (`[P2]`, `[P4]`, `[P5]`, `[S3]`)**, all Crossref-verified with DOIs.
- **How to read it cleanly in front of Sir:** Point out the shaded amber **`DRL` / `PPO2`** rows right away so Sir sees we directly reviewed and compared against four state-of-the-art SDN-RL papers—not just classical ML!

### Slide 10 (PDF pp. 10–15, labeled `10a`–`10f`) — Paper-by-Paper Breakdown: 2 ML/DL Baselines & 4 RL Papers *(Interactive Tabs / 6 Full PDF Pages!)*
- **How to present:** Click tabs **`P1` → `P2` → `P3` → `P4` → `P5` → `S3`** (or flip PDF pages `10a`–`10f`). Each card gives concise, scannable **Verified Findings**, **Documented Limitations**, a 1-line **Takeaway**, and a bottom 3-box strip explicitly showing **`RL Role`** | **`Dataset & Testbed`** | **`How Our RL Differs`**.
- **For deep background on EVERY paper (including `[S1]` & `[S2]`), study Part D below before entering Sir's office!**

### Slide 11 (PDF p. 16) — Why Existing SDN-RL Papers Still Leave One Unsolved Gap
- **Visual:** 7-column comparison table (`Study`, **`RL Role`**, `Live SDN`, `Light IDS`, `RL Polling`, `Graduated Defense`, `CPU + TCAM`) directly comparing both ML/DL anchors (`[P1]`, `[P3]`) and **all four SDN-RL papers (`[P2]`, `[P4]`, `[P5]`, `[S3]`)** against our **Proposed Framework**.
- **Two-part RL-to-RL comparison strip at the bottom:**
  - **Prior SDN-RL Papers (`P2`, `P4`, `P5`, `S3`):** Either run heavy DL/RNN stacks (up to 1.42 s latency), use PPO2 mainly as an imbalanced classifier (`P5`), or fix sampling externally at 30% (`P2`) while leaving controller CPU & TCAM limits outside the MDP.
  - **Our Distinct RL Contribution:** Freezes an OpenFlow-native `<1 ms` LightGBM detector and uses compact PPO / Double DQN strictly to co-optimize **telemetry polling stride (`5s/2s/1s`) + 4-tier graduated OpenFlow mitigation** under explicit CPU, TCAM hinge, and false-positive limits.

---

### Section 03 · Proposed Two-Stage Architecture (Stage by Stage)

### Slide 12 (PDF p. 17) — Section 03 Opener
- **Purpose:** Promises Sir we won't just flash one big block diagram—we will unpack every stage with exact Ryu Python code, numerical flow fingerprints, LightGBM tree scoring, and topology details.

### Slide 13 (PDF p. 18) — Decoupled Closed-Loop Blueprint: Detection Eyes + RL Control Brain
- **Visual:** Clean 4-module horizontal loop (`Mininet + OVS` → `Ryu Telemetry` → `LightGBM IDS (Stage 1)` → `RL Control Agent (Stage 2)`), bottom OpenFlow actuator return loop, and top dashed next-tick state/reward loop ($s_{t+1}, r_{t+1}$).
- **Three core reasons to decouple:** (1) Clean division of labor (ML classifies flows, RL allocates resources), (2) Sub-2 ms total latency (`LightGBM <1 ms + 64×64 MLP <0.5 ms`), and (3) Fair causal ablations (Stage 1 stays frozen across every baseline).

### Slide 14 (PDF p. 19) — Module 1 Zoom-In: From Live OpenFlow Counters to Numerical Flow Features
- **Left:** Exact 5-line Python snippet inside Ryu's `FlowStatsReply` handler computing `pkt_rate`, `byte_pkt`, `H_src`, `H_port`, and `u_tcam`, plus the **InSDN ↔ Ryu feature-alignment** guarantee.
- **Right:** Concrete numerical fingerprint table comparing **Normal HTTPS** (`4.8 s`, `18 pkt/s`, `940 B`, `H_src=0.85`), **Slow-HTTP** (`42.0 s`, `0.3 pkt/s`, `78 B`), and **SYN Flood** (`0.4 s`, `480 pkt/s`, `64 B`, `H_src=0.14`; plus `H_port=0.92` for port scans).
- **Why this lands well:** Sir immediately sees *how* raw switch integers mathematically separate slow stealthy DoS from fast volumetric floods!

### Slide 15 (PDF p. 20) — Stage 1 Zoom-In: How Frozen LightGBM Scores Incoming Flows in < 1 ms
- **Visual:** Two concrete input vectors (`Flow A: Normal HTTPS` vs. `Flow B: SYN Flood Bot`) passing through a visual boosted tree split (`pkt_rate > 120?` → `-2.1` vs `+2.6`, summed across `Trees 2…K` via sigmoid) outputting $\hat{p}_{\text{atk}} = 0.04$ (benign) vs. $\hat{p}_{\text{atk}} = 0.94$ (attack).
- **Bottom rigor bar:** Zero data leakage (70/15/15 stratified split, train-only scalers), inverse class weights for rare attacks, benchmarked vs. Random Forest & compact 1D-CNN, calibrated on Mininet flows, then **frozen**.

### Slide 16 (PDF p. 21) — Stage 2 Zoom-In: Turning One RL Integer Action into Live OpenFlow Commands
- **Left:** Formula $a_t = \pi_\phi(s_t) \in \{0,\dots,11\} \Rightarrow (\Delta t_{\text{poll}}, m_{\text{level}})$ and the 4-tier OpenFlow enforcement table (`M0 Observe`, `M1 OFPMeterMod`, `M2 idle=10s drop`, `M3 hard=60s block`).
- **Right:** Exact Ryu Python decoding snippet (`poll_sec = [5, 2, 1][a_t // 4]`, `mit_lvl = a_t % 4`) with `install_meter_rule` / `install_drop`, plus the proactive engineering note on **OVS `netdev` / Linux TC fallback** if kernel OVS meters have driver limits.

### Slide 17 (PDF p. 22) — Testbed & Threat Scope: Mininet Emulation Topology & Four Traffic Regimes
- **Left:** Clean tree topology diagram: `Ryu Controller` → `OVS-Core (s1)` → `OVS-Edge 1 (s2)` (`Users h1–h6` + `Server h7`) and `OVS-Edge 2 (s3)` (`Attacker Bots h8–h12`).
- **Right:** The 4 controlled regimes (`Benign + Flash Crowd`, `Volumetric DDoS`, `Slow-Rate HTTP & Port Probe`, `Mixed Multi-Vector Wave`) plus explicit **trust boundary** (controller trusted; attackers control only `h8–h12`).

---

### Section 04 · Mathematical MDP & Two-Phase RL Training

### Slide 18 (PDF p. 23) — Section 04 Opener
- **Purpose:** Introduces the mathematical heart of the paper: why RL is mathematically necessary, the exact MDP tuple, the worked episode trace, and how we solve training speed.

### Slide 19 (PDF p. 24) — Why Static Thresholds Fail — And Why Sequential RL Is Required
- **Purpose:** Directly answers Sir's #1 PhD question (*"Why not just write an if-else threshold on top of LightGBM?"*).
- **Side-by-side proof:**
  - **Left (One-Shot / Static Rules):** Assumes i.i.d. flows, ignores delayed TCAM eviction 15 s later, brittle across volumetric vs. slow-DoS vs. flash crowds.
  - **Right (Sequential Closed-Loop DRL):** Couples risk $\hat{p}_{\text{atk}}$ with live CPU/`Packet-In`/TCAM, prices delayed hardware consequences via $\gamma = 0.95$, and maximizes $\mathbb{E}[\sum_{k \ge 0} \gamma^k r_{t+k+1}]$.

### Slide 20 (PDF p. 25) — Normalized 8-D State Vector & Fixed-Tick Control Clock
- **Top 4 cards:** Breaks down all 8 normalized $[0,1]$ state components cleanly by role:
  - **Detection (1):** $\hat{p}_{\text{atk}}$
  - **SDN Hardware Health (3):** $u_{\text{cpu}}, r_{\text{pktin}}, u_{\text{tcam}}$
  - **Traffic Shape (3):** $H_{\text{src}}, H_{\text{port}}, \tau_{\text{flow}}$
  - **Memory (1):** $\rho_{\text{prev}}$ (preserves the Markov property)
- **Bottom SVG Timeline (`t=0` to `t=10`):** Visually shows how a **uniform 1-second tick** changes its **polling stride** (`5s → 2s → 1s`) without turning the problem into an irregular Semi-MDP ($\gamma^{\Delta t}$).

### Slide 21 (PDF p. 26) — 12 Joint Discrete Actions & Unknown Transition Kernel
- **Left:** $3 \times 4$ joint action matrix $\mathcal{A} = \mathcal{A}_{\text{poll}} \times \mathcal{A}_{\text{mit}}$ highlighting representative actions (`a_0 calm`, `a_5 surge`, `a_10 flood`, `a_11 crisis`).
- **Right:** Formal stochastic transition kernel $\mathcal{P}(s_{t+1} \mid s_t, a_t) = \Pr(S_{t+1}=s' \mid S_t=s, A_t=a)$, explaining why unknown burst/queue dynamics rule out tabular Dynamic Programming and require model-free DRL from sampled transitions $(s_t, a_t, r_{t+1}, s_{t+1})$.

### Slide 22 (PDF p. 27) — Reward Tug-of-War: Security Gain vs. Three Resource Guardrails
- **Equation (Eq. 2):**
  $$r_{t+1} = + w_1\,\text{TPR}_t - w_2\,\text{FPR}_t - w_3\,(0.5u_{\text{cpu}} + 0.5r_{\text{poll}}) - w_4\,\max(0, u_{\text{tcam}} - 0.70)$$
- **Tug-of-war:** Left green panel pulls toward attack containment ($+w_1\text{TPR}_t$); right red panel enforces three survivability guardrails preventing reward hacking ($-w_2\text{FPR}_t$, $-w_3 C_{\text{ctrl}}$, $-w_4 C_{\text{tcam}}$).
- **Worked Numeric Check:** Plugging balanced weights `w = [1.0, 0.8, 0.3, 0.5]` with `TPR=0.95`, `FPR=0.02`, `C_ctrl=0.45`, and `TCAM=0.63 (<0.70 ⇒ 0)` yields **`+0.95 − 0.016 − 0.135 − 0 = +0.799 ≈ +0.80`**.

### Slide 23 (PDF p. 28) — How One 5-Minute Episode Unfolds Step by Step *(Illustrative)*
- **Walk left-to-right across four timestamps:**
  1. **`T = 10 s` (Normal):** $\hat{p}_{\text{atk}}=0.05$, CPU 18%, TCAM 20% → **`a_0` (5s Poll + Observe)** → saves CPU (`r = +0.90`).
  2. **`T = 24 s` (Surge):** $\hat{p}_{\text{atk}}=0.62$, CPU 42%, TCAM 44% → **`a_5` (2s Poll + `OFPMeterMod`)** → throttles safely with zero legit drops while gathering evidence (`r = +0.74`).
  3. **`T = 27 s` (Confirmed Flood):** $\hat{p}_{\text{atk}}=0.94$, CPU 61%, TCAM 68% → **`a_10` (1s Poll + 10s Soft-Drop)** → stops flood while keeping TCAM below the 70% hinge (`r = +0.66`).
  4. **`T = 45 s` (Recovery):** $\hat{p}_{\text{atk}}=0.04$, CPU 21%, TCAM 22% → **`a_0` (5s Poll + Observe)** → 10 s rules expire cleanly on their own (`r = +0.91`).

### Slide 24 (PDF p. 29) — Two-Phase Training: Fast Trace Simulator → Live Mininet
- **Why this slide wins huge credibility with PhD faculty:** Admits the exact systems bottleneck upfront—**100,000 steps in real-time Mininet at 1 s/step takes ~27 hours per seed!**
- **3-stage execution pipeline:**
  - **Stage 1 (Supervised):** 5-fold CV LightGBM on aligned InSDN → calibrate on Mininet → freeze weights (`<1 ms`).
  - **Phase A (Fast Gym, 1000×):** Replay real Mininet + InSDN telemetry traces in Gymnasium for 100k–200k steps in minutes → converge PPO & Double DQN (`64×64` MLP, $\gamma=0.95$).
  - **Phase B (Live SDN Testbed):** Load converged weights into live Ryu + Mininet → online fine-tuning & hardware measurements across 5 seeds.

---

### Section 05 · Evaluation, Paper Figures & 12-Week Plan

### Slide 25 (PDF p. 30) — Section 05 Opener
- **Purpose:** Transitions into how we will scientifically prove our results and finish cleanly within 12 weeks.

### Slide 26 (PDF p. 31) — Controlled Baseline Ladder & Three Research Questions
- **Left (Shared-Foundation Baseline Ladder):** All 5 methods (`B1 Fixed 1s + Binary Block`, `B2 Fixed 5s + Binary Block`, `B3 Tuned Heuristic Threshold`, `Proposed RL-DDQN`, `Proposed RL-PPO`) share the **exact same frozen LightGBM IDS and 4 traffic regimes**—guaranteeing pure causal attribution.
- **Right (Sharp Research Questions):**
  - **RQ1 (Adaptive Telemetry):** Cuts calm-period CPU/channel overhead while matching B1 recall under attack?
  - **RQ2 (Graduated Defense):** Preserves more legitimate throughput and TCAM headroom than binary blocking?
  - **RQ3 (Algorithm & Pareto Trade-Off):** How do PPO and Double DQN compare on convergence, latency, and Recall-vs-CPU Pareto curves across $\ge 5$ seeds (Wilcoxon test)?

### Slide 27 (PDF p. 32) — Exact Four Figures & Tables Planned for the Research Paper
- **2×2 Manuscript Blueprint:** Shows Sir the exact empirical outputs our Month-3 paper will produce:
  - **Table 1:** Multi-regime 5-seed benchmark (`mean ± std` + Wilcoxon markers across `F1, FPR, TTD, CPU%, TCAM%, Goodput`).
  - **Fig 1:** Live 0–300 s attack wave time-series comparing Static 1s vs. Proposed RL CPU/TCAM/goodput.
  - **Fig 2:** Recall vs. Controller CPU **Pareto frontier** across 3 reward profiles (`Overhead-1st`, `Balanced RL`, `Sec-1st`) dominating B1/B2.
  - **Fig 3:** PPO vs. Double DQN learning curves (`±1 std` over 5 seeds) + decision latency.

### Slide 28 (PDF p. 33) — Three-Month Timeline & Proactive Risk Mitigations
- **Visual:** Clean 12-week Gantt chart across 6 work packages (`W1–W2` Lit matrix & proposal → `W2–W4` Mininet + Ryu testbed → `W4–W5` Freeze Stage-1 LightGBM → `W6–W8` 2-phase Gym + PPO/DDQN → `W9–W10` Live ablations & plots → `W10–W12` Paper draft & defense).
- **Two upfront engineering risks + concrete fallbacks:**
  - **Risk 1 (Live RL Speed & OVS Meters):** Mitigated by 1000× trace-driven Gym warm-start + OVS `netdev` / Linux TC policing fallback.
  - **Risk 2 (Reward Hacking):** Mitigated by logging every reward component separately, enforcing a recall floor, and sweeping 3 Pareto profiles.

### Slide 29 (PDF p. 34) — Decisions to Finalize Today & Crossref-Verified References
- **Left (Four Sign-Off Questions for Sir):**
  1. **Gap & Claim:** Approve joint adaptive polling + graduated OpenFlow mitigation as core paper claim?
  2. **Attack Scope:** Confirm Volumetric DDoS + Slow-HTTP + Probe + Flash Crowd for 12 weeks?
  3. **Training Design:** Approve fast trace-driven Gym warm-start + live Mininet/Ryu validation?
  4. **Cadence:** Confirm IEEE/Elsevier target format and biweekly checkpoints?
- **Right:** Complete numbered list of all **8 Crossref-verified references (`[P1]`–`[P5]` + `[S1]`–`[S3]`)** with clickable DOIs (full BibTeX ready in `literature_matrix.md`).

---

## Part C: Detailed Study Companion for ALL 8 Verified Papers (Including All 4 RL Papers!)

Read this section carefully so that if Sir picks *any* single paper from Slides 6, 8, 9, 10, or 11 and says *"Explain this paper to me in detail and compare it with your RL approach"*, you have every exact fact at your fingertips.

### Foundational SDN Anchors (Cited on Slides 6 & 8)

#### `[S1]` Janabi, Kanakis & Johnson (2024) — *Survey: Intrusion Detection System in Software-Defined Networking*
- **Venue & DOI:** *IEEE Access*, Vol. 12, pp. 164097–164120 (Nov. 2024, 49 cites) · `10.1109/access.2024.3493384`
- **What it covers:** Exhaustive taxonomy of ML, DL, and non-DL IDS approaches in SDN, alongside public datasets and emulation frameworks.
- **Core findings:** Centralizing control gives global visibility, *but* running heavy ML/DL inspection on the controller while pulling large volumes of flow stats over the southbound OpenFlow link degrades throughput, increases delay, and causes **controller overload**.
- **Open gap it identifies:** Explicitly flags **real-time traffic processing** and **adaptive, low-overhead IDS design** as unsolved challenges in SDN.
- **How to explain in 20s:** *"Sir, before designing anything, I checked the 2024 IEEE Access SDN-IDS survey by Janabi et al. It explicitly confirms that controller overload and real-time processing overhead remain open architectural bottlenecks—which anchors our entire problem."*

#### `[S2]` Elsayed, Le-Khac & Jurcut (2020) — *InSDN: A Novel SDN Intrusion Dataset*
- **Venue & DOI:** *IEEE Access*, Vol. 8, pp. 165263–165284 (2020, 435 cites) · `10.1109/access.2020.3022633`
- **What it covers:** Created the first widely adopted SDN-native intrusion dataset generated inside an actual Mininet + ONOS SDN topology (unlike legacy KDD99/NSL-KDD from 1999).
- **Exact verified numbers:** **343,939 flows** (`68,424` normal + `275,515` attack), **84 flow features**, **7 attack categories** (DoS, DDoS, Brute Force, Web Attacks, Exploitation/U2R, Probe, Botnet).
- **Why we filter its features & classes:** Some of the 84 CICFlowMeter features and Web/SQLi payloads require deep packet inspection (not available in OpenFlow `FlowStats`), so we align strictly to the **OpenFlow-native feature subset** and flow-visible attacks (`DoS`, `DDoS`, `Slow-HTTP`, `Probes`).

---

### Core ML & DL Benchmarks (Non-RL — Why Offline Classification Alone Isn't Enough)

#### `[P1]` Janabi, Kanakis & Johnson (2022) — *Overhead Reduction Technique for SDN-Based IDS* `[ML · Non-RL]`
- **Venue & DOI:** *IEEE Access*, Vol. 10, pp. 66481–66491 (2022, 26 cites) · `10.1109/access.2022.3184722`
- **Problem tackled:** How to run an SDN IDS inside Mininet without crushing data-plane throughput and latency.
- **Method:** **NB-PSDP** — feature selection + lightweight **Naive Bayes** classifier + an independent data-exchange channel separating IDS data from regular control traffic, evaluated on **CSE-CIC-IDS2018** inside **Mininet** wide-range topologies.
- **Verified findings:** **98.46%** detection accuracy while keeping throughput drop to just **1.5%** and latency increase to **0.7%**.
- **Documented limitations:** (1) Naive Bayes assumes features are statistically independent (fragile against correlated multi-stage attacks); (2) Monitoring cadence is static—zero RL adaptation and zero graduated OpenFlow mitigation.
- **Comparison with our RL:** P1 proves live Mininet throughput/latency overhead is measurable and vital; we upgrade Naive Bayes to `<1 ms` LightGBM and replace the static pipeline with closed-loop RL polling + 4-tier OpenFlow mitigation.

#### `[P3]` Ataa, Sanad & El-Khoribi (2024) — *Intrusion Detection in SDN Using Deep Learning Approaches* `[DL · Non-RL]`
- **Venue & DOI:** *Scientific Reports* (Nature Portfolio), Vol. 14 (2024, 63 cites) · `10.1038/s41598-024-79001-1`
- **Problem tackled:** Can deep learning detect SDN attacks accurately on InSDN even with aggressively reduced flow features?
- **Method:** Supervised **Transformer** (48 features) and hybrid **CNN-LSTM** (evaluated with 48 features and reduced **6 features**) trained/tested offline on **InSDN**.
- **Verified findings:** **99.02%** (Transformer, 48f), **99.01%** (CNN-LSTM, 48f), and **99.19%** (CNN-LSTM using **only 6 features**!).
- **Documented limitations:** 100% offline CSV classification—no Mininet/Ryu deployment, no measurement of controller CPU, `Packet-In` load, TCAM slots, or automated mitigation.
- **Comparison with our RL:** P3 proves offline classification on InSDN is already saturated (~99% with just 6 features!). That directly justifies keeping our Stage-1 detector ultra-lightweight (`LightGBM`) so our real scientific contribution lives in **live RL resource and mitigation control**.

---

### All Four Verified SDN-RL Papers (Direct RL-to-RL Comparison!)

#### `[P2]` Yungaicela-Naula et al. (2022) — *A Flexible SDN-Based Framework for Slow-Rate DDoS Mitigation Using DRL* `[DRL · RL Paper #1]`
- **Venue & DOI:** *Journal of Network and Computer Applications (Elsevier, Q1)*, Vol. 205, 103444 (2022, 96 cites) · `10.1016/j.jnca.2022.103444`
- **Problem tackled:** Detecting and mitigating stealthy **slow-rate DDoS** attacks in SDN without breaking normal users.
- **Method & RL role:** Decoupled modular architecture on **ONOS + Mininet/Containernet**: a **DL-IDS** detects suspicious flows, and a **DRL-IPS agent** chooses mitigation counter-measures in real time. Tested on **ISCX-2016-SlowDoS** + **CIC-IDS2017** normal traffic.
- **Verified findings:** **~98%** average detection rate (at **30% flow sampling**) and **100%** timely mitigation of tested slow-rate DDoS attacks.
- **Documented limitations:**
  1. **Sampling rate was fixed externally at 30%** — the RL agent had *no* control over polling/sampling overhead.
  2. Scoped narrowly to slow-rate DDoS (no volumetric DDoS floods, port scans, or flash-crowd stress regimes).
  3. Notes single-controller DRL computational latency bounds; no explicit switch **TCAM occupancy** penalty in the MDP reward.
- **How our RL differs:** `[P2]` is our closest architectural ancestor! We preserve its proven decoupled IDS + DRL-IPS insight, **replace the fixed 30% sampling with RL-controlled adaptive polling (`5s / 2s / 1s`)**, add explicit **CPU + TCAM hinge penalties**, and evaluate across **4 mixed attack + flash-crowd regimes**.

#### `[P4]` Niknami & Wu (2024) — *DeepIDPS: An Adaptive DRL-Based IDPS for SDN* `[DRL · RL Paper #2]`
- **Venue & DOI:** *IEEE ICC 2024* (Flagship IEEE ComSoc Conference), pp. 2040–2046 (2024, 18 cites) · `10.1109/icc51166.2024.10622849`
- **Problem tackled:** Improving precision vs. false-positive balance in SDN IDPS through dynamic feature weighting and self-learning DRL.
- **Method & RL role:** **DeepIDPS** combines a spatial-temporal **CNN + LSTM + Attention** network with an adaptive **DRL** prevention loop on **CSE-CIC-IDS2018**.
- **Verified findings:** **97.83%** detection accuracy with continuous self-learning adaptation and stronger precision/FPR trade-offs than static ML/LSTM baselines.
- **Documented limitations:**
  1. Stacking **CNN + LSTM + Attention** directly inside the DRL loop imposes heavy compute overhead on the SDN controller under flood bursts.
  2. Does **not** model OpenFlow `FlowStats` polling intervals ($\Delta t$) or switch **TCAM flow-table saturation** inside the RL action or reward space.
- **How our RL differs:** Instead of a heavy Attention CNN-LSTM stack inside RL, we decouple a `<1 ms` frozen LightGBM detector from a compact `64×64` MLP RL policy whose reward explicitly guards controller CPU and switch TCAM.

#### `[P5]` Chen et al. (2026) — *GCB-PPO2: Hybrid DRL IDS for Under-Represented Attacks in SDN* `[PPO2 · RL Paper #3]`
- **Venue & DOI:** *IEEE Transactions on Network Science and Engineering (Q1)*, Vol. 13, pp. 84–101 (2026, 5 cites) · `10.1109/tnse.2025.3581689`
- **Problem tackled:** Solving extreme class imbalance so rare/under-represented attack categories in SDN are not missed.
- **Method & RL role:** **GCB-PPO2** pairs a **Conditional GAN** (synthesizing minority-class samples) + **CNN-BiLSTM** feature extractor + Bayesian hyperparameter tuning + **PPO2** for classification and remote controller blocking on **InSDN** and **IoT-23**.
- **Verified findings:** **99.92%** binary accuracy, **99.01%** multi-class accuracy, **>85.91%** rare-class F1, and **>98.65%** generalization accuracy.
- **Documented limitations:**
  1. Uses **PPO2 primarily as an imbalanced-class classifier** triggering binary blocking—*not* as a sequential control-plane resource optimizer.
  2. Heavy multi-stage deep stack (`C-GAN + CNN-BiLSTM + PPO2`); does not control polling frequency, TCAM headroom, or graduated rate-limiting (`OFPMeterMod`) vs. short-timeout soft-drops.
- **How our RL differs:** `[P5]` proves **PPO** is well-respected in flagship Q1 IEEE journals, while making the contrast crystal clear: `[P5]` is **RL-as-classifier**, whereas our framework is **RL-as-control-plane-resource-optimizer**.

#### `[S3]` Kanimozhi & Ramesh (2025) — *Deep Reinforcement Learning-Based Intrusion Detection Scheme for SDN* `[DRL · RL Paper #4]`
- **Venue & DOI:** *Scientific Reports* (Nature Portfolio), Vol. 15 (Nov. 2025, 33 cites) · `10.1038/s41598-025-24869-w`
- **Problem tackled:** Detecting DDoS and misbehavior in SDN using a hybrid recurrent deep RL pipeline with joint feature/routing optimization.
- **Method & RL role:** Combines a **Long-Short Term Sequence RNN (LFTS-RNN)** + **PC-JTFOA** (Particle Cloud-Integrated Joint Time- and Feature-Optimization) + **DRL-IDS**, evaluated on **NSL-KDD** and **WPPD**.
- **Verified findings:** **99.85%** overall accuracy (`98.67%` sensitivity, `97.42%` specificity), with a reported response time of **1,423 ms** (1.42 seconds).
- **Documented limitations:**
  1. **1,423 ms response latency** exceeds sub-second live OpenFlow flood-response budgets (thousands of flood packets hit a switch during 1.4 seconds!).
  2. Evaluated on legacy/non-SDN benchmark datasets (`NSL-KDD`, `WPPD`) rather than live OpenFlow polling/TCAM emulation.
- **How our RL differs:** `[S3]` gives us hard published proof that monolithic RNN+DRL stacks are too slow for live SDN—directly motivating our **< 2 ms decoupled design** (`LightGBM <1 ms + 64×64 MLP <0.5 ms`) evaluated on SDN-native InSDN + live Mininet/Ryu!

---

## Part D: 2-Minute Rehearsal & Live Presentation Controls

1. **Keyboard shortcuts in `presentation.html`:**
   - `←` / `→` (or `Space`): navigate slides
   - `N`: toggle speaker notes drawer (tailored phrasing for every slide)
   - `G`: open 29-slide overview grid to jump instantly when Sir asks to go back to an equation or paper
   - `PDF` button: browser print preview (or hand Sir the pre-generated **34-page `presentation.pdf`**)
2. **Two Live Interactive Slides to Click During Your Talk:**
   - **Slide 6:** Click through the 3 bottleneck scenarios (`Static 1s` → `Benign 5s` → `Proposed RL`).
   - **Slide 10:** Click through all **6 papers** (`P1` ML, `P2` DRL, `P3` DL, `P4` DRL, `P5` PPO2, `S3` DRL) one by one.
3. **Whiteboard Check (Memorize These 4 Lines):**
   - **MDP:** $\mathcal{M} = (\mathcal{S}, \mathcal{A}, \mathcal{P}, \mathcal{R}, \gamma)$, uniform 1 s tick, $\gamma = 0.95$.
   - **State:** $s_t = [\hat{p}_{\text{atk}}, u_{\text{cpu}}, r_{\text{pktin}}, u_{\text{tcam}}, H_{\text{src}}, H_{\text{port}}, \tau_{\text{flow}}, \rho_{\text{prev}}] \in [0,1]^8$.
   - **Actions:** $|\mathcal{A}| = 3 \times 4 = 12$ (`{5s, 2s, 1s}` × `{Observe, MeterMod, 10s Soft-Drop, 60s Block}`).
   - **Reward:** $r_{t+1} = +w_1\text{TPR}_t - w_2\text{FPR}_t - w_3(0.5u_{\text{cpu}}+0.5r_{\text{poll}}) - w_4\max(0, u_{\text{tcam}}-0.70)$.
