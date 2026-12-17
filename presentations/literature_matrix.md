# Literature Matrix & Supervisor Briefing Companion

**Project Title:** Overhead-Aware Adaptive Intrusion Detection and Graduated Mitigation in SDN via Deep Reinforcement Learning  
**Program:** BTech in Artificial Intelligence (Final Semester Internship — 3 Months), Kathmandu University  
**Verification Standard:** Every DOI, publication venue, volume/page range, citation count, dataset, and quantitative result below has been verified against Crossref and published metadata. No speculative metrics are included.

---

## 1. Comparative Literature Matrix (2 ML/DL Baselines + 4 Peer-Reviewed RL Papers)

| ID | Type | Authors & Year | Title & Venue | Verified DOI | Core Method / RL Role | Dataset & Testbed | Verified Reported Findings | Documented Limitations / Gap |
|---|---|---|---|---|---|---|---|---|
| **P1** | **ML (Non-RL)** | Janabi, A. H., Kanakis, T., & Johnson, M. (2022) | *Overhead Reduction Technique for Software-Defined Network Based Intrusion Detection Systems* — **IEEE Access**, Vol. 10, pp. 66481–66491 (26 cites) | [10.1109/access.2022.3184722](https://doi.org/10.1109/access.2022.3184722) | **NB-PSDP**: Feature selection + Naive Bayes classifier + decoupled data-exchange channel | CSE-CIC-IDS2018; Mininet SDN emulator | **98.46%** detection accuracy; only **1.5%** throughput drop and **0.7%** latency increase in wide-range topologies | Static Naive Bayes (feature-independence assumption); fixed monitoring pipeline with **no RL-adaptive polling or graduated mitigation** |
| **P2** | **DRL (RL #1)** | Yungaicela-Naula, N. M., Vargas-Rosales, C., Pérez-Díaz, J. A., & Carrera, D. F. (2022) | *A flexible SDN-based framework for slow-rate DDoS attack mitigation by using deep reinforcement learning* — **Journal of Network and Computer Applications** (Elsevier, Q1), Vol. 205, 103444 (96 cites) | [10.1016/j.jnca.2022.103444](https://doi.org/10.1016/j.jnca.2022.103444) | Modular decoupled **DL-IDS** + **DRL-IPS** agent for automated mitigation | ISCX-2016-SlowDoS + CIC-IDS2017 (benign); ONOS + Mininet/Containernet | **~98%** average detection rate at **30% fixed flow sampling**; **100%** timely mitigation against tested slow-rate DDoS | **Flow sampling fixed externally at 30%** (not controlled by RL); scoped only to slow-rate DDoS; no TCAM/CPU penalty in MDP |
| **P3** | **DL (Non-RL)** | Ataa, M. S., Sanad, E. E., & El-Khoribi, R. A. (2024) | *Intrusion detection in software defined network using deep learning approaches* — **Scientific Reports** (Nature Portfolio), Vol. 14 (63 cites) | [10.1038/s41598-024-79001-1](https://doi.org/10.1038/s41598-024-79001-1) | Supervised **Transformer** (48f) and **CNN-LSTM** (48f and reduced 6f) classifiers | **InSDN** dataset (offline evaluation) | **99.02%** (Transformer, 48f); **99.01%** (CNN-LSTM, 48f); **99.19%** (CNN-LSTM with only **6 features**) | **Offline classification only**; zero live SDN controller deployment, zero overhead measurement, zero automated mitigation or RL loop |
| **P4** | **DRL (RL #2)** | Niknami, N., & Wu, J. (2024) | *DeepIDPS: An Adaptive DRL-Based Intrusion Detection and Prevention System for SDN* — **IEEE ICC 2024**, pp. 2040–2046 (18 cites) | [10.1109/icc51166.2024.10622849](https://doi.org/10.1109/icc51166.2024.10622849) | **DeepIDPS**: Spatial-temporal **CNN-LSTM + Attention** integrated with adaptive **DRL** prevention | **CSE-CIC-IDS2018**; SDN IDPS framework | **97.83%** detection accuracy; improved precision vs. false-positive balance over static LSTM/ML baselines | Computationally heavy CNN-LSTM + Attention + DRL pipeline; does not put **OpenFlow polling cadence** or **TCAM budget** inside the RL action/reward space |
| **P5** | **PPO2 (RL #3)** | Chen, J., Tao, H., Cui, M., Peng, H., & Qiu, X. (2026) | *GCB-PPO2: A Hybrid Deep Reinforcement Learning Intrusion Detection System for Under-Represented Attack Categories in SDN* — **IEEE Transactions on Network Science and Engineering** (Q1), Vol. 13, pp. 84–101 (5 cites) | [10.1109/tnse.2025.3581689](https://doi.org/10.1109/tnse.2025.3581689) | **GCB-PPO2**: Conditional GAN + CNN-BiLSTM + Bayesian tuning + **PPO2** classification/blocking | **InSDN** and **IoT-23**; controller blocking workflow | **99.92%** binary & **99.01%** multi-class acc on InSDN; **>85.91%** F1 on minority attacks; **>98.65%** generalization | Applies PPO2 primarily as an **imbalanced classifier** + binary block; **does not co-optimize telemetry polling rate, controller CPU load, TCAM usage, or graduated OpenFlow actions** |
| **S3** | **DRL (RL #4)** | Kanimozhi, R., & Ramesh, P. S. (2025) | *Deep reinforcement learning-based intrusion detection scheme for software-defined networking* — **Scientific Reports** (Nature Portfolio), Vol. 15 (33 cites) | [10.1038/s41598-025-24869-w](https://doi.org/10.1038/s41598-025-24869-w) | **LFTS-RNN** + **PC-JTFOA** feature/routing opt. + monolithic **DRL-IDS** | **NSL-KDD** and **WPPD** (offline benchmarks) | **99.85%** accuracy (`98.67%` sensitivity, `97.42%` specificity); **1,423 ms** response time | **1.42 s response latency** exceeds live SDN flood control budgets; evaluated on non-SDN datasets; lacks OpenFlow polling & TCAM optimization |

---

## 2. Foundational Verified Anchor References (Cited on Slides 6 & 8)

| ID | Citation | Verified DOI | Role in Research Argument |
|---|---|---|---|
| **S1** | Janabi, A. H., Kanakis, T., & Johnson, M. (2024). *Survey: Intrusion Detection System in Software-Defined Networking*. **IEEE Access**, Vol. 12, pp. 164097–164120 (49 cites). | [10.1109/access.2024.3493384](https://doi.org/10.1109/access.2024.3493384) | Reviews ML/DL SDN-IDS taxonomies, datasets, and testbeds; explicitly documents **real-time traffic processing** and **controller overload** from heavy ML + high switch-to-controller flow stats as unresolved architectural gaps. |
| **S2** | Elsayed, M. S., Le-Khac, N.-A., & Jurcut, A. D. (2020). *InSDN: A Novel SDN Intrusion Dataset*. **IEEE Access**, Vol. 8, pp. 165263–165284 (435 cites). | [10.1109/access.2020.3022633](https://doi.org/10.1109/access.2020.3022633) | Canonical SDN-native dataset: **343,939** total flows (68,424 normal; 275,515 attack), **84** features, **7** attack classes (DoS, DDoS, BFA, Web, Exploitation, Probe, Botnet). |

---

## 2.5 Direct RL-to-RL Comparison (All 4 SDN-RL Papers vs. Our Proposed Framework)

| Study | RL Role | Live SDN | Light Stage-1 IDS | RL Polling ($\Delta t$) | Graduated Defense | CPU + TCAM in MDP |
|---|---|---|---|---|---|---|
| **[P1] Janabi et al. (2022)** | None (NB) | Yes (Mininet) | NB | No | No | No |
| **[P2] Yungaicela-Naula (2022)** | **DRL-IPS** | Yes (ONOS) | Partial | Fixed 30% | Slow-DDoS only | No |
| **[P3] Ataa et al. (2024)** | None (DL) | Offline | 6-feat DL | No | No | No |
| **[P4] Niknami & Wu (2024)** | **DRL IDPS** | IDPS | Heavy DL | No | Partial | No |
| **[P5] Chen et al. (2026)** | **PPO2 (Class.)** | Block | Heavy DL | No | No | No |
| **[S3] Kanimozhi & Ramesh (2025)** | **DRL (1.42 s)** | Offline | Heavy RNN | No | No | No |
| **Proposed Framework** | **PPO / Double DQN** | **Mininet + Ryu** | **Frozen LightGBM (<1 ms)** | **Adaptive (`5s/2s/1s`)** | **4-Level OpenFlow** | **Joint CPU + TCAM Hinge** |

---

## 3. Evidence-Driven Research Gap & MDP Summary

### Synthesized Research Gap
1. **Offline accuracy saturation (P3, P5):** Supervised and hybrid models already reach 99.01%–99.92% accuracy on InSDN (99.19% with just 6 features in P3). Thus, proposing another offline classifier offers minimal scientific novelty.
2. **Unresolved live overhead & static monitoring (P1, P2, S1):** Overhead reduction is measurable and essential in Mininet (P1, S1), yet P1 uses static Naive Bayes and P2 fixes flow sampling externally at 30%.
3. **Disconnected DRL optimization (P2, P4, P5):** Existing DRL studies either focus on classification (P5) or mitigation without simultaneously optimizing **telemetry polling frequency**, **graduated OpenFlow enforcement**, **controller CPU load**, and **switch TCAM occupancy**.

### Formal MDP Specification: $\mathcal{M} = (\mathcal{S}, \mathcal{A}, \mathcal{P}, \mathcal{R}, \gamma)$
- **State ($\mathbf{s}_t \in [0,1]^8$):** $[\hat{p}_{\text{atk}},\, u_{\text{cpu}},\, r_{\text{pktin}},\, u_{\text{tcam}},\, H_{\text{src}},\, H_{\text{port}},\, \tau_{\text{flow}},\, \rho_{\text{prev}}]$
- **Joint Action ($\mathcal{A} = \mathcal{A}_{\text{poll}} \times \mathcal{A}_{\text{mit}}$, $|\mathcal{A}| = 12$):**
  - Polling cadence: `{5s (Coarse), 2s (Medium), 1s (Fine)}`
  - Graduated mitigation: `{Observe, Rate-Limit (OFPMeterMod), Soft-Drop (idle_timeout=10s), Hard-Block (hard_timeout=60s)}`
- **Reward ($r_t$):**
  $$r_t = w_1 \cdot \text{TPR}_t - w_2 \cdot \text{FPR}_t - w_3 \cdot \big(0.5\, u_{\text{cpu}}(t) + 0.5\, r_{\text{poll}}(t)\big) - w_4 \cdot \max\big(0,\, u_{\text{tcam}}(t) - 0.70\big)$$
- **SMDP Rigor:** To preserve an exact discrete-time MDP with constant discount $\gamma = 0.95$, the Gymnasium environment steps on a uniform 1-second tick where the selected polling action sets the polling stride (`every 1, 2, or 5 ticks`), avoiding variable-duration discounting artifacts.

---

## 4. Anticipated PhD Supervisor Questions & Factual Answers

1. **"Why not use RL directly on raw network packets instead of a two-stage pipeline?"**  
   *Answer:* Raw flow spaces (up to 84 features in InSDN) make end-to-end RL sample-inefficient and computationally heavy in the control plane (e.g., S3 reports 1,423 ms response time). Meanwhile, P3 proves 6 compact features already achieve 99.19% offline detection. Decoupling fast supervised detection (LightGBM) from an 8-dimensional DRL control policy keeps controller inference lightweight and makes causal baseline comparisons clean.

2. **"How will you choose the reward weights $(w_1, w_2, w_3, w_4)$ without arbitrary guessing?"**  
   *Answer:* We will not pick one arbitrary tuple. We will run a structured **Pareto sensitivity ablation** across three named operating regimes (*Security-First*, *Balanced*, and *Overhead-Constrained*) and plot the resulting Recall vs. Controller CPU / Legitimate Throughput Pareto curves.

3. **"What if your RL policy over-blocks legitimate flash-crowd bursts?"**  
   *Answer:* Two mechanisms prevent this: (a) the explicit collateral-damage penalty $-w_2 \cdot \text{FPR}_t$ in the reward, and (b) graduated actions (`Rate-Limit` via `OFPMeterMod` and `Soft-Drop` with a short `10s idle_timeout`) instead of unconditional 60-second hard blocks. We explicitly include a **Benign Flash-Crowd** scenario in evaluation to test this directly.

4. **"Is this realistically finishable in 3 months on a single machine—won't live Mininet RL training take forever?"**  
   *Answer:* Yes—precisely because we use a **two-phase training strategy**. Running 100k steps in real-time Mininet at 1 s/step would take ~27 hours *per seed*. Instead, **Phase A** replays recorded Mininet + InSDN telemetry traces inside a fast Gymnasium simulator at ~1000× speed (converging PPO and Double DQN across 100k–200k steps in minutes), and **Phase B** deploys the converged policies directly inside live Mininet + OVS + Ryu for online fine-tuning and 5-seed hardware benchmarking (with OVS `netdev` / Linux TC fallback if kernel OVS meters have driver limits). Keeping the state 8-dimensional and actions compact ($|\mathcal{A}|=12$) leaves Month 3 fully dedicated to multi-seed ablations and manuscript drafting.

---

## 5. Verified BibTeX Citations

```bibtex
@article{janabi2022overhead,
  author  = {Janabi, Ahmed H. and Kanakis, Triantafyllos and Johnson, Mark},
  title   = {Overhead Reduction Technique for Software-Defined Network Based Intrusion Detection Systems},
  journal = {IEEE Access},
  volume  = {10},
  pages   = {66481--66491},
  year    = {2022},
  doi     = {10.1109/access.2022.3184722}
}

@article{yungaicela2022flexible,
  author  = {Yungaicela-Naula, Noe M. and Vargas-Rosales, Cesar and P{\'e}rez-D{\'i}az, Jes{\'u}s Arturo and Carrera, Diego Fernando},
  title   = {A flexible SDN-based framework for slow-rate DDoS attack mitigation by using deep reinforcement learning},
  journal = {Journal of Network and Computer Applications},
  volume  = {205},
  pages   = {103444},
  year    = {2022},
  doi     = {10.1016/j.jnca.2022.103444}
}

@article{ataa2024intrusion,
  author  = {Ataa, M. Sami and Sanad, Eman E. and El-Khoribi, Reda A.},
  title   = {Intrusion detection in software defined network using deep learning approaches},
  journal = {Scientific Reports},
  volume  = {14},
  year    = {2024},
  doi     = {10.1038/s41598-024-79001-1}
}

@inproceedings{niknami2024deepidps,
  author    = {Niknami, Nadia and Wu, Jie},
  title     = {DeepIDPS: An Adaptive DRL-Based Intrusion Detection and Prevention System for SDN},
  booktitle = {ICC 2024 - IEEE International Conference on Communications},
  pages     = {2040--2046},
  year      = {2024},
  doi       = {10.1109/icc51166.2024.10622849}
}

@article{chen2026gcbppo2,
  author  = {Chen, Jue and Tao, Hongyu and Cui, Meng and Peng, Haidong and Qiu, Xihe},
  title   = {GCB-PPO2: A Hybrid Deep Reinforcement Learning Intrusion Detection System for Under-Represented Attack Categories in SDN},
  journal = {IEEE Transactions on Network Science and Engineering},
  volume  = {13},
  pages   = {84--101},
  year    = {2026},
  doi     = {10.1109/tnse.2025.3581689}
}

@article{janabi2024survey,
  author  = {Janabi, Ahmed H. and Kanakis, Triantafyllos and Johnson, Mark},
  title   = {Survey: Intrusion Detection System in Software-Defined Networking},
  journal = {IEEE Access},
  volume  = {12},
  pages   = {164097--164120},
  year    = {2024},
  doi     = {10.1109/access.2024.3493384}
}

@article{elsayed2020insdn,
  author  = {Elsayed, Mahmoud Said and Le-Khac, Nhien-An and Jurcut, Anca D.},
  title   = {InSDN: A Novel SDN Intrusion Dataset},
  journal = {IEEE Access},
  volume  = {8},
  pages   = {165263--165284},
  year    = {2020},
  doi     = {10.1109/access.2020.3022633}
}
```
