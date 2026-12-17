# Overhead-Aware Adaptive IDS & Graduated Mitigation in SDN via Deep Reinforcement Learning

**Program:** BTech in Artificial Intelligence — Final Semester Research Internship (12 Weeks), Kathmandu University  
**Stack:** Ubuntu 22.04 LTS · Mininet 2.3.0 · Open vSwitch 2.17.12 (OpenFlow 1.3) · `os-ken 3.1.1` (Ryu-compatible) · LightGBM · PyTorch · Stable-Baselines3

---

## Repository Structure

```text
.
├── presentations/                      # Proposal deck (HTML/PDF), study guide & Crossref literature matrix
└── intern_progress/
    ├── internship_progress_report.md   # Master formal progress & experimental lab report (authentic results only)
    ├── configs/                        # Locked YAML hyperparameter & testbed configs per experiment
    ├── src/
    │   ├── sdn/                        # 3-switch Mininet tree topology, OpenFlow 1.3 controllers & analysis scripts
    │   ├── ids/                        # Stage-1 OpenFlow-native InSDN benchmark & LightGBM freezing pipeline
    │   └── rl/                         # Stage-2 trace-driven Gymnasium MDP, PPO & true Double DQN benchmarks
    └── results/
        ├── stage2/                     # OpenFlow 1.3 handshake & switch verification logs
        ├── exp01/                      # EXP-01 live Mininet static polling CSVs, iperf3 logs & 300-DPI figures
        ├── exp02/                      # EXP-02 InSDN competitor CSVs, data audit, frozen LightGBM & 300-DPI figures
        └── exp03/                      # EXP-03 5-seed PPO vs Double DQN CSVs, Pareto/Wilcoxon logs, models & 300-DPI figures
```

---

## Quick Links
- **Master Progress & Experimental Report:** [intern_progress/internship_progress_report.md](./intern_progress/internship_progress_report.md)
- **Proposal Slides & Literature Matrix:** [presentations/presentation.pdf](./presentations/presentation.pdf) · [presentations/literature_matrix.md](./presentations/literature_matrix.md)

## Reproducibility Standard
Every experiment locks its hyperparameters and topology controls in `intern_progress/configs/*.yaml`, writes raw measurements directly to `.csv`/`.json` logs, and generates all figures programmatically from those saved logs. Raw third-party datasets (`InSDN`) are excluded from version control and documented with full cleaning audits in `results/exp02/data_audit.json`.
