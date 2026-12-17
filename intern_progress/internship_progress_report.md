# Internship Progress Report

**Project:** Overhead-Aware Adaptive IDS & Graduated Mitigation in SDN via DRL  
**Program:** BTech in AI — Final Semester Internship (12 Weeks), Kathmandu University  
**References:** [presentation.pdf](../presentations/presentation.pdf) · [literature_matrix.md](../presentations/literature_matrix.md) · [slide_study_guide.md](../presentations/slide_study_guide.md)  
**Repository:** `https://github.com/devsijanpandey12/dsai_lab.git` *(synced on `main`)*  
**Standard:** Verified commands, real outputs, and authentic measurements only.

---

## Stage Tracker

| Stage | Milestone | Status | Started | Completed |
|---|---|---|---|---|
| **Stage 1** | SDN, OpenFlow 1.3, OVS, Mininet & Ryu Foundations | **In Progress** | 2026-12-11 | — |
| **Stage 2** | Ubuntu 22.04 LTS VM & SDN Testbed Setup (Mininet + OVS + `os-ken`) | **Completed** | 2026-12-14 | 2026-12-17 |
| **Stage 3** | Git Initialization & Sync to `dsai_lab.git` | **Completed** | 2026-12-17 | 2026-12-17 |
| **Stage 4 (`EXP-01`)** | Static Polling Overhead Baseline (`5 s / 2 s / 1 s` in Mininet + OVS) | **Completed** | 2026-12-17 | 2026-12-17 |
| **Stage 5 (`EXP-02`)** | Stage-1 IDS Competitor Benchmark (LightGBM vs. XGBoost, RF & 1D-CNN on OpenFlow-Aligned InSDN) | **Completed** | 2026-12-17 | 2026-12-17 |
| **Stage 6 (`EXP-03`)** | Phase-A Trace-Driven Gym RL Training (PPO vs. Double DQN, 5 Seeds & Pareto Sweeps) | **Completed** | 2026-12-17 | 2026-12-17 |
| **Stage 7 (`EXP-04`)** | Phase-B Live Mininet Multi-Regime Ablations & Paper Figures | Pending | — | — |

---

## System Architecture (SDN 3-Plane Design)

```mermaid
flowchart TD
    subgraph APP["Application Plane — Security & RL Intelligence"]
        IDS["Stage 1: Frozen LightGBM IDS (sub-1 ms)"]
        RL["Stage 2: RL Agent (PPO / Double DQN)"]
        IDS -->|"Attack Risk p_atk"| RL
    end

    subgraph CTRL["Control Plane — Centralized Network Brain"]
        RYU["Ryu SDN Controller (Python Event Loop)"]
    end

    subgraph DATA["Data Plane — Line-Rate Switches (Mininet + OVS)"]
        S1["OVS-Core (s1)"]
        S2["OVS-Edge 1 (s2): Legit Users h1-h6 + Server h7"]
        S3["OVS-Edge 2 (s3): Attacker Bots h8-h12"]
        S1 --- S2
        S1 --- S3
    end

    RL -->|"Northbound API: Poll Stride (5s/2s/1s) + Mitigation Tier"| RYU
    RYU -->|"Normalized Flow Features & Telemetry s_t"| IDS
    RYU -->|"Southbound OpenFlow 1.3: OFPFlowMod / OFPMeterMod"| S1
    S1 -->|"Southbound OpenFlow 1.3: Packet-In / FlowStats"| RYU

    style APP fill:#fff7ed,stroke:#c2410c,stroke-width:1.5px,color:#1e293b
    style CTRL fill:#eff6ff,stroke:#1d4ed8,stroke-width:1.5px,color:#1e293b
    style DATA fill:#f0fdf4,stroke:#15803d,stroke-width:1.5px,color:#1e293b
```

---

## Verified Activity Log

### `2026-12-11` — Pre-Setup Check 1: Host Hardware & Virtualization Audit
- **Environment:** Windows 11 Host (`PowerShell 5.1`, `13:07 +05:45`)
- **Command:**
```powershell
$os = Get-CimInstance Win32_OperatingSystem
$cpu = Get-CimInstance Win32_Processor
Write-Output ("OS: " + $os.Caption + " (" + $os.Version + ")")
Write-Output ("CPU: " + $cpu.Name + " | Cores: " + $cpu.NumberOfCores + " | Logical: " + $cpu.NumberOfLogicalProcessors)
Write-Output ("RAM_GB: " + [math]::Round($os.TotalVisibleMemorySize/1MB, 2))
Write-Output ("WSL: " + ((Get-Command wsl -ErrorAction SilentlyContinue) -ne $null))
wsl --list --verbose
Write-Output ("VBoxManage: " + (Test-Path "C:\Program Files\Oracle\VirtualBox\VBoxManage.exe"))
Write-Output ("VMware: " + ((Test-Path "C:\Program Files (x86)\VMware\VMware Workstation\vmware.exe") -or (Test-Path "C:\Program Files\VMware\VMware Workstation\vmware.exe")))
Write-Output ("Docker: " + ((Get-Command docker -ErrorAction SilentlyContinue) -ne $null))
python --version
```
- **Verified Output:**
```text
OS: Microsoft Windows 11 Home (10.0.26300)
CPU: AMD Ryzen 7 7840HS w/ Radeon 780M Graphics | Cores: 8 | Logical: 16
RAM_GB: 15.19
WSL: True (only docker-desktop, Stopped, v2)
VBoxManage: False | VMware: False | Docker: True | Python 3.11.0
```
- **Outcome:** Host supports a dedicated Ubuntu 22.04 LTS VM (`4 vCPU`, `4–6 GB RAM`); VirtualBox/VMware not yet installed.

### `2026-12-11` — Pre-Setup Check 2: Git & Remote Repository Check
- **Environment:** Windows 11 Host (`PowerShell 5.1`, `13:08 +05:45`, read-only)
- **Command:**
```powershell
git --version
git status
git ls-remote https://github.com/devsijanpandey12/dsai_lab.git
winget --version
```
- **Verified Output:**
```text
git version 2.44.0.windows.1
fatal: not a git repository (.git not initialized)
git ls-remote exit code: 0 (empty — remote exists and has no commits)
winget: v1.30.320
```
- **Outcome:** `dsai_lab.git` confirmed reachable and empty; left uninitialized until Stage 3.

### `2026-12-14` — Stage 2 Check 1: Ubuntu 22.04 LTS VM Initial Boot & Hardware Audit
- **Environment:** Ubuntu VM (`sdn@sdnubuntu`, VirtualBox on Windows 11, `11:52 +05:45`)
- **Command:**
```bash
lsb_release -ds && uname -r && nproc && free -h
```
- **Verified Output:**
```text
Ubuntu 22.04.5 LTS
5.15.0-208-generic
1
              total   used    free   shared  buff/cache  available
Mem:          1.9Gi  190Mi   1.4Gi    1.0Mi       335Mi      1.6Gi
Swap:         2.0Gi     0B   2.0Gi
```
- **Outcome:** Ubuntu `22.04.5 LTS` Server with full Linux kernel `5.15.0-208-generic` booted successfully, but VirtualBox defaulted to `1` vCPU and `1.9 GiB` RAM. Resized VM to `4` vCPUs / `6144 MB` RAM and added NAT SSH port forwarding (`127.0.0.1:2222 → 22`).

### `2026-12-14` — Stage 2 Check 2: Post-Resize VM Hardware, Disk & SSH Verification
- **Environment:** Windows PowerShell SSH → `sdn@127.0.0.1:2222` (`12:04–12:05 +05:45`)
- **Command:**
```bash
nproc && free -h && df -h / && lsblk
```
- **Verified Output:**
```text
4
              total   used    free   shared  buff/cache  available
Mem:          5.8Gi  207Mi   5.3Gi    1.0Mi       316Mi      5.4Gi
Swap:         2.0Gi     0B   2.0Gi
/dev/mapper/ubuntu--vg-ubuntu--lv   12G  5.3G  5.4G  50% /
sda (25G) -> sda3 (23G) -> ubuntu--vg-ubuntu--lv (11.5G mounted on /)
```
- **Outcome:** SSH access (`127.0.0.1:2222 → 22`), `4` vCPUs, and `5.8 GiB` RAM confirmed. Detected `~11.5 GiB` unallocated inside LVM volume group `ubuntu-vg` (Ubuntu Server default); expanding root LV before installing packages.

### `2026-12-17` — Stage 2 Check 3: LVM Root Filesystem Expansion Verified
- **Environment:** Ubuntu VM via PowerShell SSH (`sdn@127.0.0.1:2222`, `09:54 +05:45`)
- **Command:**
```bash
sudo lvextend -l +100%FREE /dev/ubuntu-vg/ubuntu-lv
sudo resize2fs /dev/ubuntu-vg/ubuntu-lv
df -h
```
- **Verified Output:**
```text
/dev/mapper/ubuntu--vg-ubuntu--lv   23G  5.5G   16G  26% /
/dev/sda2                          2.0G  134M  1.7G   8% /boot
```
- **Outcome:** Root filesystem `/` successfully expanded online from `12G` (`5.4G` free) to **`23G` (`16G` free, 26% used)** — ready for Mininet, OVS, and Python ML/RL packages.

### `2026-12-17` — Stage 2 Check 4: Mininet & Open vSwitch Connectivity Verification
- **Environment:** Ubuntu VM via PowerShell SSH (`sdn@127.0.0.1:2222`, `10:00 +05:45`)
- **Command:**
```bash
ovs-vsctl --version
sudo mn --test pingall
```
- **Verified Output:**
```text
ovs-vsctl (Open vSwitch) 2.17.12 | DB Schema 8.3.0
*** No default OpenFlow controller found for default switch!
*** Falling back to OVS Bridge
*** Adding hosts: h1 h2
*** Adding switches: s1
*** Adding links: (h1, s1) (h2, s1)
*** Ping: testing ping reachability
h1 -> h2
h2 -> h1
*** Results: 0% dropped (2/2 received)
*** Done
completed in 0.541 seconds
```
- **Outcome:** Open vSwitch `2.17.12` (DB Schema `8.3.0`) and Mininet `2.3.0` (`s1` bridge + `h1`, `h2` namespaces) verified working (`0% dropped`, `0.541 s`).

### `2026-12-17` — Stage 2 Check 5: Python Environment, `os-ken 3.1.1` & Live OpenFlow 1.3 Handshake *(Stage 2 Complete)*
- **Environment:** Ubuntu `22.04.5 LTS` VM (`sdn@sdnubuntu`, kernel `5.15.0-208-generic`, `4` vCPU, `5.8 GiB` RAM, `23G` disk / `14G` free)
- **Verified Software Stack (`~/sdn_venv`, Python `3.10.12`):**
  - System SDN/Traffic: `mininet 2.3.0`, `Open vSwitch 2.17.12` (`DB Schema 8.3.0`), `iperf 3.9`, `hping3 3.0.0-alpha-2`
  - Python Virtual Env: `os-ken 3.1.1`, `lightgbm 4.7.0`, `xgboost 3.2.0`, `scikit-learn 1.7.2`, `torch 2.14.1+cpu`, `pandas 2.3.3`, `numpy 2.2.6`, `matplotlib 3.10.9`, `seaborn 0.13.2`
- **Command:**
```bash
~/sdn_venv/bin/osken-manager src/sdn/simple_switch_13.py &
printf "pingall\nsh ovs-ofctl dump-flows s1 -O OpenFlow13\nexit\n" | \
  sudo mn --topo single,3 --switch ovsk,protocols=OpenFlow13 --controller remote,ip=127.0.0.1,port=6653
```
- **Verified Output:**
```text
Switch s1 connected — installed Priority 0 table-miss rule
h1 -> h2 h3
h2 -> h1 h3
h3 -> h1 h2
*** Results: 0% dropped (6/6 received)
OFPST_FLOW reply (OF1.3) (xid=0x2):
 priority=200,in_port=2,dl_src=f6:c8:4e:29:e0:96,dl_dst=ee:1e:a2:de:7d:10,idle_timeout=30,n_packets=2,n_bytes=196 actions=output:1
 priority=200,in_port=1,dl_src=ee:1e:a2:de:7d:10,dl_dst=f6:c8:4e:29:e0:96,idle_timeout=30,n_packets=1,n_bytes=98  actions=output:2
 priority=200,in_port=3,dl_src=16:71:ea:17:9e:78,dl_dst=ee:1e:a2:de:7d:10,idle_timeout=30,n_packets=2,n_bytes=196 actions=output:1
 priority=200,in_port=1,dl_src=ee:1e:a2:de:7d:10,dl_dst=16:71:ea:17:9e:78,idle_timeout=30,n_packets=1,n_bytes=98  actions=output:3
 priority=200,in_port=3,dl_src=16:71:ea:17:9e:78,dl_dst=f6:c8:4e:29:e0:96,idle_timeout=30,n_packets=1,n_bytes=98  actions=output:2
 priority=200,in_port=2,dl_src=f6:c8:4e:29:e0:96,dl_dst=16:71:ea:17:9e:78,idle_timeout=30,n_packets=0,n_bytes=0   actions=output:3
 priority=0,n_packets=10,n_bytes=632 actions=CONTROLLER:65535
completed in 0.692 seconds
```
- **Outcome:** Full OpenFlow 1.3 control loop verified (`Packet-In` on `Priority 0` table-miss → `OFPFlowMod` installing 6 `Priority 200` `idle_timeout=30s` TCAM entries → `0% dropped (6/6 received)` in `0.692 s`). **Stage 2 Complete.** Source: [simple_switch_13.py](./src/sdn/simple_switch_13.py).

---

## Supervisor Alignment & Experimental Design Protocol (`2026-12-17`)

Following supervisor review, every experiment (`EXP-01` through `EXP-04`) will follow a locked scientific record before execution:
1. **Design & Architecture:** Exact system/model setup documented before running.
2. **Locked Hyperparameters & Configs:** All parameters, learning rates, epochs, splits, and seeds stored in `configs/*.yaml` (read directly by code).
3. **Expected vs. Observed Results:** Written hypothesis prior to each run, compared truthfully against raw logged outputs (`.csv` / `.log`).
4. **Reproducible Output Graphs:** All figures generated programmatically from authentic `.csv` logs.

### Planned Experiment Matrix *(Pending Execution — No Results Logged Yet)*

| ID | Experiment | Models / Conditions Compared | Key Hyperparameters & Controls | Target Graphs & Metrics |
|---|---|---|---|---|
| **EXP-01** | Static Polling Overhead Baseline | Fixed `5 s` vs. `2 s` vs. `1 s` `FlowStats` polling (no ML/RL) | 3-switch Mininet tree (`s1–s3`, `h1–h12`), `60 s` episodes, `100 Mbps` TC links, benign `iperf3` + `100 pkt/s` spoofed `hping3` SYN flood | **Completed (`2026-12-17`)** — see Section `EXP-01` below |
| **EXP-02** | Stage-1 IDS Competitor Benchmark | **LightGBM** vs. **Random Forest**, **XGBoost**, and **Compact 1D-CNN** | OpenFlow-native InSDN subset (`DoS`, `DDoS`, `Probe`, `BFA`, `BOTNET`; DPI excluded), stratified `70/15/15` split, inverse class weights, locked trees/depth/lr/epochs (`seed=42`, 5-fold CV) | **Completed (`2026-12-17`)** — see Section `EXP-02` below |
| **EXP-03** | Phase-A Trace-Driven RL | **PPO** vs. **Double DQN** vs. `B1`, `B2`, `B3` | 8-D normalized state, 12 discrete actions, `64×64` MLP, `γ=0.95`, `100k` steps, `5` seeds, 3 Pareto reward weight profiles, paired Wilcoxon tests | **Completed (`2026-12-17`)** — see Section `EXP-03` below |
| **EXP-04** | Phase-B Live Mininet Ablations | `B1 (1 s)`, `B2 (5 s)`, `B3 (Heuristic)`, `RL-DDQN`, `RL-PPO` (identical frozen Stage-1 IDS) | All 4 traffic regimes (Flash Crowd, Volumetric DDoS, Slow-HTTP/Probe, Mixed Wave), `5` seeds, paired Wilcoxon test | Table 1 benchmark, 300 s live attack-wave timeline, Recall vs. CPU Pareto frontier |

---

## `EXP-01` — Live Mininet + OVS Static Polling Overhead Baseline *(Completed `2026-12-17`)*

- **Objective:** Empirically measure controller CPU load, southbound `FlowStats` serialization overhead, active TCAM occupancy, and legitimate `iperf3` goodput across fixed `5 s`, `2 s`, and `1 s` OpenFlow 1.3 polling intervals on our Slide 17 3-switch / 12-host testbed — validating the centralized IDS bottleneck (Slide 6 / RQ1) before introducing RL. Also verify native kernel OVS `OFPMeterMod` support (Risk 1, Slide 28).
- **Reproducible Assets:**
  - Config: [exp01_polling.yaml](./configs/exp01_polling.yaml) · Topology & Runner: [sdn_tree_topo.py](./src/sdn/sdn_tree_topo.py) · Controller: [exp01_polling_controller.py](./src/sdn/exp01_polling_controller.py) · Analysis: [analyze_exp01.py](./src/sdn/analyze_exp01.py)
  - Raw Machine Logs: [exp01_polling_summary.csv](./results/exp01/exp01_polling_summary.csv) · [telemetry_poll_5s.csv](./results/exp01/telemetry_poll_5s.csv) · [telemetry_poll_2s.csv](./results/exp01/telemetry_poll_2s.csv) · [telemetry_poll_1s.csv](./results/exp01/telemetry_poll_1s.csv) · [ovs_meter_check.log](./results/exp01/ovs_meter_check.log)

### 1. Pre-Experiment Hardware Verification (`OFPMeterMod` & 12-Host Topology)
- **Native OpenFlow 1.3 Meter Check (`ovs-ofctl -O OpenFlow13 add-meter s1 meter=1,kbps,band=type=drop,rate=10000`):**
  ```text
  OFPST_METER_CONFIG reply (OF1.3) (xid=0x2):
  meter=1 kbps bands=
  type=drop rate=10000
  ```
  Confirmed native kernel OVS `2.17.12` on Linux `5.15.0-208-generic` supports `OFPMeterMod` directly (no TC workaround required for graduated Tier `M1`).
- **Slide 17 3-Switch / 12-Host Connectivity Check (`--topo sdn3 --link tc,bw=100 --test pingall`):** Passed `0% dropped (132/132 received)` in `8.101 s`.

### 2. Locked Experimental Setup (`exp01_polling.yaml`)
- **Topology:** `s1` (Core) — `s2` (`h1–h6` legit + `h7` server) & `s3` (`h8–h12` bots), `100 Mbps` `TCLink`s, OpenFlow 1.3, 5-tuple IPv4 forwarding rules (`Priority 200`, `idle_timeout=15s`), strict `ETH_TYPE_ARP` L2 rule (`Priority 150`).
- **60 s Synchronized Episode Timeline:** `0–20 s` Benign (`h1 → h7` continuous `iperf3` TCP) → `20–45 s` Controlled Spoofed SYN Flood (`h8`: `hping3 -S -p 80 -i u10000 --rand-source 10.0.0.7`, `100 pkt/s`) → `45–60 s` Recovery.

### 3. Verified Live Measurements (`5 s` vs. `2 s` vs. `1 s` Fixed Polling)

| Condition | Benign CPU % (`1.5–19 s`) | Flood CPU % (`21–44.5 s`) | Peak Flood CPU % | Overall CPU % (`0–60 s`) | `FlowStats` Replies | Total Flow Rows Parsed | Peak TCAM (Single / All 3 Sw.) | Peak `Packet-In`/s | Legit Goodput (Flood) |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| **Static `5 s` Poll** | **`0.29%`** | **`30.81%`** | `55.4%` | **`13.78%`** | **`66`** | **`21,131`** | `386 / 1,150` | `392 / s` | `83.68 Mbps` |
| **Static `2 s` Poll** | `0.53%` | `33.16%` | `54.0%` | `16.10%` | `165` | `53,229` | `444 / 1,330` | `378 / s` | `82.73 Mbps` |
| **Static `1 s` Poll** | `0.47%` | **`43.88%`** | **`62.4%`** | **`22.53%`** | **`324`** | **`103,859`** | `501 / 1,495` | `388 / s` | `79.91 Mbps` |

### 4. Expected vs. Observed Analysis
- **Expected Hypothesis:** `1 s` static polling would significantly increase controller CPU and southbound `FlowStats` parsing load compared to `5 s` polling, while `5 s` polling suffers stale visibility during rapid flood shifts.
- **Observed Verification:** **Hypothesis clearly confirmed on live OVS hardware:**
  1. **Severe Controller & Southbound Scaling:** Moving from `5 s` to `1 s` polling drove **`4.91×` more southbound replies** (`66 → 324`), **`4.92×` more serialized TCAM flow rows parsed** (`21,131 → 103,859`), **`+42.4%` higher mean flood CPU** (`30.81% → 43.88%`, peaking at `62.4%`), and **`+63.5%` higher overall episode CPU** (`13.78% → 22.53%`).
  2. **Legitimate Goodput Contention:** Under `1 s` static polling during flood/recovery, legitimate `h1 → h7` `iperf3` throughput dipped sharply to `55–60 Mbps` spikes (`mean 79.91 Mbps`) vs. `83.68 Mbps` under `5 s` polling.
  3. **Stale Visibility Trade-Off under `5 s` Polling:** As visible in Fig 1 (middle panel), `5 s` polling stays completely blind/flat across 5-second windows during the flood ramp (`t = 21–35 s`) and remains stale at `386` rules through `t = 60 s` even after TCAM empties, whereas `1 s` tracks every surge and recovery drop immediately. *(Note: in this single-run sample, the `5 s` timer happened to align phase-wise at `+1.25 s` after flood onset; over random attack start times, static `5 s` expected visibility delay is `2.5 s`, worst-case `5.0 s`, vs. `0.5 s` / `1.0 s` for `1 s` polling.)*
- **Direct Motivation for Stage-2 RL:** Empirically confirms that adaptive RL polling (`5 s` calm → `2 s` suspect → `1 s` active attack → `5 s` recovery) can capture `1 s` responsiveness during attacks while cutting unnecessary polling overhead by up to `~5×` during calm and recovery windows.

### 5. Authentic Output Figures (`300 DPI`, Generated from Saved `.csv` & `iperf3 .json` Logs)

![EXP-01 Live Mininet Static Polling Time-Series](./results/exp01/fig1_exp01_polling_timeseries.png)

![EXP-01 Static Polling Overhead Scaling Summary](./results/exp01/fig2_exp01_polling_summary.png)

---

## `EXP-02` — Stage-1 OpenFlow-Native IDS Competitor Benchmark *(Completed `2026-12-17`)*

- **Objective:** Empirically test whether **LightGBM** outperforms **XGBoost**, **Random Forest**, and a **Compact 1D-CNN** on strict OpenFlow 1.3 `FlowStats`-observable InSDN features across detection quality, false positive rate (FPR), and single-flow live CPU latency (`< 1.0 ms` SDN budget) before freezing Stage 1 for Stage-2 RL.
- **Reproducible Assets:**
  - Config: [exp02_ids_benchmark.yaml](./configs/exp02_ids_benchmark.yaml) · Script: [run_exp02.py](./src/ids/run_exp02.py) · Frozen Model: [frozen_lightgbm_stage1.pkl](./results/exp02/frozen_lightgbm_stage1.pkl)
  - Raw Machine Logs: [data_audit.json](./results/exp02/data_audit.json) · [test_benchmark_summary.csv](./results/exp02/test_benchmark_summary.csv) · [cv_5fold_summary.csv](./results/exp02/cv_5fold_summary.csv) · [per_attack_recall.csv](./results/exp02/per_attack_recall.csv) · [cnn_epoch_log.csv](./results/exp02/cnn_epoch_log.csv) · [lgbm_feature_importance.csv](./results/exp02/lgbm_feature_importance.csv) · [run_exp02.log](./results/exp02/run_exp02.log)

### 1. Authentic Dataset Hygiene & Leak-Free Split Audit
- **Source:** Official InSDN CSVs (`Normal_data.csv` `68,424` + `OVS.csv` `138,722` + `metasploitable-2.csv` `136,743` = **`343,889` raw flows × `84` columns**).
- **Real Upstream Cleaning Catches:**
  1. Stripped trailing whitespace bug in `OVS.csv` (`'DDoS '` `48,413` + `'DDoS'` `73,529` → **`121,942`** unified DDoS rows).
  2. Excluded out-of-scope DPI payload classes (`Web-Attack`: `192`, `U2R`: `17` → **`209`** rows dropped).
  3. Dropped all identifier/leakage columns (`Flow ID`, `Src IP`, `Dst IP`, `Timestamp`, `Src Port`) and retained **12 strict OpenFlow 1.3 `FlowStats` features** (`Dst Port`, `Protocol`, `Flow Duration`, `Tot Fwd Pkts`, `Tot Bwd Pkts`, `TotLen Fwd Pkts`, `TotLen Bwd Pkts`, `Flow Byts/s`, `Flow Pkts/s`, `Fwd Pkts/s`, `Bwd Pkts/s`, `Pkt Size Avg`).
  4. Removed **`142,431` exact duplicate OpenFlow feature+label rows** (preventing train/test duplicate leakage; `0` NaN/Inf rows).
- **Final Clean Dataset:** **`201,249` unique flows** (`Normal`: `63,509`; `Attack`: `137,740` — `Probe`: `93,490`, `DoS`: `41,195`, `DDoS`: `1,520`, `BFA`: `1,371`, `BOTNET`: `164`).
- **Stratified 70 / 15 / 15 Split (`seed=42`, scaler fit strictly on train):** Train `140,874` · Validation `30,187` · Held-out Test `30,188` (`9,527` Normal, `20,661` Attack).

### 2. Locked Hyperparameters & Epochs
| Model | Locked Hyperparameters (`exp02_ids_benchmark.yaml`) | Effective Rounds / Epochs | Train Time (4 vCPU) |
|---|---|---:|---:|
| **LightGBM** | `n_estimators=300`, `max_depth=6`, `num_leaves=31`, `lr=0.05`, `subsample=0.8`, `colsample=0.8`, `class_weight=balanced`, early stop `25` | `300` trees | `1.61 s` |
| **XGBoost** | `n_estimators=300`, `max_depth=6`, `lr=0.05`, `subsample=0.8`, `colsample=0.8`, `tree_method=hist`, `scale_pos_weight` balanced, early stop `25` | `300` trees | `1.79 s` |
| **Random Forest** | `n_estimators=200`, `max_depth=14`, `min_samples_leaf=2`, `class_weight=balanced` | `200` trees | `8.85 s` |
| **Compact 1D-CNN** | `Conv1d(1→16→32, k=3)` + `BatchNorm` + `GAP` + `Dropout(0.15)`, `epochs=25`, `batch_size=512`, `Adam lr=1e-3`, `wd=1e-4`, weighted CrossEntropy, patience `5` | `25` epochs *(best restored at epoch 20)* | `44.80 s` |

### 3. Held-Out Test Set Results (`n = 30,188` Unique Flows; Single-Flow CPU Latency `n = 1,000`)

| Model | Macro-F1 | Attack Recall (TPR) | Benign FPR *(↓)* | ROC-AUC | PR-AUC | Single-Flow CPU `p50` (ms) | `p95` (ms) | `< 1.0 ms` Budget |
|---|---:|---:|---:|---:|---:|---:|---:|:---:|
| **LightGBM** *(Proposed)* | **`0.9992`** | `0.9990` | **`0.00021`** (`2 / 9,527`) | **`0.99999`** | **`1.00000`** | **`0.035 ms`** | **`0.197 ms`** | **PASS** |
| **XGBoost** | `0.9980` | `0.9981` | `0.00116` (`11 / 9,527`) | `0.99998` | `0.99999` | `0.174 ms` | `0.430 ms` | **PASS** |
| **Random Forest** | `0.9991` | **`0.9992`** | `0.00063` (`6 / 9,527`) | `0.99999` | `1.00000` | **`5.158 ms`** | **`7.583 ms`** | **FAIL (`5.2×` over)** |
| **Compact 1D-CNN** | `0.9357` | `0.9751` | **`0.11872`** (`1,131 / 9,527`) | `0.97770` | `0.98753` | `0.083 ms` | `0.212 ms` | **PASS** *(high FPR)* |

### 4. 5-Fold Stratified Cross-Validation Stability (`Train Pool, n = 140,874`)

| Model | CV Macro-F1 (`mean ± std`) | CV Recall (`mean ± std`) | CV FPR (`mean ± std`) | CV ROC-AUC (`mean ± std`) |
|---|---:|---:|---:|---:|
| **LightGBM** | **`0.9988 ± 0.0002`** | `0.9990 ± 0.0003` | **`0.0010 ± 0.0005`** | `0.99999 ± 0.00001` |
| **Random Forest** | `0.9987 ± 0.0003` | `0.9990 ± 0.0004` | `0.0015 ± 0.0005` | `0.99999 ± 0.00000` |
| **XGBoost** | `0.9975 ± 0.0007` | `0.9978 ± 0.0006` | `0.0021 ± 0.0008` | `0.99997 ± 0.00000` |

### 5. Per-Attack-Class Detection Recall on Held-Out Test Set (%)

| Model | `BFA` (`n=205`) | `BOTNET` (`n=24`) | `DDoS` (`n=228`) | `DoS` (`n=6,180`) | `Probe` (`n=14,024`) |
|---|---:|---:|---:|---:|---:|
| **LightGBM** | **100.00%** | **100.00%** | **100.00%** | 99.97% | 99.87% |
| **XGBoost** | 100.00% | 100.00% | 99.12% | **99.98%** | 99.74% |
| **Random Forest** | 100.00% | 100.00% | 99.56% | 99.95% | **99.91%** |
| **Compact 1D-CNN** | 99.51% | 79.17% | 75.00% | 93.48% | 99.65% |

### 6. Expected vs. Observed Conclusion
- **Expected Hypothesis:** LightGBM would match or beat competitors on Macro-F1 while staying below the `1.0 ms` single-flow CPU control budget.
- **Observed Verification:** **Hypothesis strongly confirmed.** LightGBM achieved the **highest held-out Macro-F1 (`0.9992`)**, **lowest benign FPR (`0.021%`, only 2 false alarms out of 9,527 benign flows)**, **100.00% recall on `BFA`, `BOTNET`, and `DDoS`**, **highest 5-fold CV Macro-F1 (`0.9988 ± 0.0002`)**, and the **fastest single-flow CPU inference (`0.035 ms` p50, `0.197 ms` p95 — `5×` faster than XGBoost and `149×` faster than Random Forest)**.
- **Why Competitors Fall Short for Live SDN Stage-1 Deployment:**
  - **Random Forest** matches LightGBM's accuracy (`0.9991` F1) but violates the `1.0 ms` controller latency budget at `5.158 ms` median (`7.583 ms` p95).
  - **XGBoost** meets latency (`0.174 ms`) but incurs `5.5×` higher test FPR (`0.116%` vs. `0.021%`) and lower rare-DDoS recall (`99.12%`).
  - **Compact 1D-CNN** meets latency (`0.083 ms`) but suffers `11.87%` benign FPR (unacceptable collateral damage under flash crowds), weaker deduplicated `DDoS` (`75.00%`) / `BOTNET` (`79.17%`) recall, and BatchNorm validation spikes (epochs 6 and 22) due to heavy-tailed tabular OpenFlow counter scales.
- **Top OpenFlow-Native Features (LightGBM Gain):** `Pkt Size Avg` (`32.4%`), `Dst Port` (`25.1%`), `Tot Bwd Pkts` (`15.3%`), `TotLen Bwd Pkts` (`8.7%`), `Tot Fwd Pkts` (`6.3%`), `Fwd Pkts/s` (`4.4%`).
- **Decision:** Freeze [frozen_lightgbm_stage1.pkl](./results/exp02/frozen_lightgbm_stage1.pkl) as the Stage-1 IDS baseline (to be calibrated on live Mininet flows after `EXP-01` before Stage-2 RL).

### 7. Authentic Output Figures (`300 DPI`, Generated from Saved `.csv` Logs)

![EXP-02 Model Detection Quality & FPR Comparison](./results/exp02/fig1_exp02_model_comparison.png)

![EXP-02 Single-Flow CPU Latency & Accuracy Trade-Off](./results/exp02/fig2_exp02_inference_latency.png)

![EXP-02 ROC, PR Curves & Confusion Matrices](./results/exp02/fig3_exp02_roc_pr_and_cm.png)

![EXP-02 Training Dynamics & OpenFlow Feature Gain](./results/exp02/fig4_exp02_training_and_features.png)

![EXP-02 Per-Attack-Family Recall Heatmap](./results/exp02/fig5_exp02_per_attack_recall.png)

---

## `EXP-03` — Phase-A Trace-Driven Gymnasium RL Optimization (`PPO` vs. `Double DQN`) *(Completed `2026-12-17`)*

- **Objective:** Train and compare **PPO (on-policy)** and **Double DQN (off-policy)** inside a trace-driven 1-second fixed-tick Gymnasium MDP anchored to our real `EXP-01` Mininet CPU/TCAM dynamics and `EXP-02` frozen LightGBM detector — evaluating `RQ1` (adaptive polling overhead), `RQ2` (graduated OpenFlow defense vs. binary hard-blocking), and `RQ3` (PPO vs. Double DQN convergence, Pareto controllability, decision latency, and statistical significance across 5 seeds).
- **Reproducible Assets:**
  - Config: [exp03_rl.yaml](./configs/exp03_rl.yaml) · MDP Env: [sdn_trace_env.py](./src/rl/sdn_trace_env.py) · Training & Eval: [run_exp03.py](./src/rl/run_exp03.py)
  - Saved Models: [results/exp03/models/](./results/exp03/models/) (`ppo_balanced_seed42..46.zip`, `ddqn_balanced_seed42..46.pt`)
  - Raw Machine Logs: [exp03_summary_table.csv](./results/exp03/exp03_summary_table.csv) · [exp03_per_regime_summary.csv](./results/exp03/exp03_per_regime_summary.csv) · [pareto_sweep_summary.csv](./results/exp03/pareto_sweep_summary.csv) · [wilcoxon_tests.csv](./results/exp03/wilcoxon_tests.csv) · [learning_curves_5seeds.csv](./results/exp03/learning_curves_5seeds.csv) · [exp03_metadata.json](./results/exp03/exp03_metadata.json) · [run_exp03.log](./results/exp03/run_exp03.log)

### 1. Locked MDP & Hyperparameters (`exp03_rl.yaml`)
- **MDP:** 8-D normalized state $[\hat{p}_{\text{atk}}, u_{\text{cpu}}, r_{\text{pktin}}, u_{\text{tcam}}, H_{\text{src}}, H_{\text{port}}, \tau_{\text{flow}}, \rho_{\text{prev}}]$, 12 discrete joint actions (`{5s, 2s, 1s} × {M0 Observe, M1 OFPMeterMod, M2 10s Soft-Drop, M3 60s Hard-Block}`), `180 s` episodes, uniform `1 s` tick (`γ = 0.95`), `70%` TCAM hinge (`C_tcam = max(0, u_tcam - 0.70)`).
- **Algorithms (`64×64` MLP, `100,000` steps/seed, `5` Balanced seeds `42..46` + `3` Pareto seeds `42..44`):**
  - **RL-PPO (SB3 `2.9.2`):** `lr=3e-4`, `n_steps=1024`, `batch_size=128`, `n_epochs=10`, `clip_range=0.2`, `gae_lambda=0.95`, `ent_coef=0.01` (`76.3 s` mean train time/seed).
  - **RL-DDQN (PyTorch `2.14.1+cpu`):** True Double DQN (`argmax` via online Q-net, evaluated via target Q-net), `lr=5e-4`, `buffer=50k`, `batch_size=128`, `train_freq=4`, `target_update=1000`, `ε: 1.0 → 0.05` over `50k` steps (`42.1 s` mean train time/seed).
- **Three Pareto Reward Weight Profiles `[w1_tpr, w2_fpr, w3_ctrl, w4_tcam]`:**
  - *Balanced:* `[1.00, 0.80, 0.35, 0.60]` · *Security-First:* `[1.45, 0.50, 0.15, 0.45]` · *Overhead-First:* `[0.80, 1.00, 0.70, 0.85]`.

### 2. Multi-Regime Benchmark Summary *(Balanced Profile · 40 Paired Episodes · `mean ± std` over 5 Seeds for RL)*

| Method | Episode Return (`↑`) | Attack Recall % (`↑`) | Benign FPR % (`↓`) | Mean CPU % (`↓`) | Peak TCAM % (`↓`, `<70%`) | Legit Goodput % (`↑`) | Mean TTD (`↓`) |
|---|---:|---:|---:|---:|---:|---:|---:|
| **`B1` (Fixed 1 s + `M3`)** | `107.23 ± 13.30` | `95.56 ± 0.45` | `9.39 ± 1.98` | `38.95 ± 6.34` | **`87.05 ± 22.46`** | `86.75 ± 4.51` | `1.00 s` |
| **`B2` (Fixed 5 s + `M3`)** | `132.08 ± 15.84` | `81.98 ± 2.28` | `9.52 ± 1.93` | `15.61 ± 4.25` | **`87.45 ± 21.81`** | `85.28 ± 5.24` | `2.82 s` |
| **`B3` (Tuned Heuristic)** | `152.64 ± 7.63` | `91.58 ± 1.03` | `0.83 ± 0.24` | `17.97 ± 3.56` | `43.53 ± 17.04` | `98.35 ± 0.79` | `1.35 s` |
| **`RL-DDQN` (5 seeds)** | `156.98 ± 2.35` | `86.20 ± 2.88` | `2.24 ± 1.39` | **`11.83 ± 0.83`** | `54.35 ± 10.54` | `96.31 ± 1.12` | `0.52 s` |
| **`RL-PPO` (5 seeds)** | **`158.22 ± 1.25`** | **`89.47 ± 0.94`** | **`1.80 ± 0.26`** | **`12.64 ± 0.32`** | **`43.89 ± 0.84`** | **`97.28 ± 0.30`** | **`0.40 s`** |

### 3. Paired Wilcoxon Signed-Rank Significance (`n = 40` Paired Episodes, `RL-PPO` vs. Baselines)

| Comparison (`RL-PPO` vs.) | Return Δ (`p`-value) | Mean CPU % Δ (`p`-value) | Peak TCAM % Δ (`p`-value) | Benign FPR % Δ (`p`-value) |
|---|---:|---:|---:|---:|
| **`B1` (1 s Hard-Block)** | **`+50.99`** (`p = 1.82e-12`) | **`-26.30 pp`** (`p = 1.82e-12`) | **`-43.15 pp`** (`p = 3.56e-08`) | **`-7.59 pp`** (`p = 1.82e-12`) |
| **`B2` (5 s Hard-Block)** | **`+26.14`** (`p = 1.82e-12`) | **`-2.97 pp`** (`p = 1.82e-12`) | **`-43.55 pp`** (`p = 3.56e-08`) | **`-7.72 pp`** (`p = 1.82e-12`) |
| **`B3` (Tuned Heuristic)** | **`+5.58`** (`p = 1.82e-12`) | **`-5.32 pp`** (`p = 1.82e-12`) | `+0.36 pp` (`p = 5.77e-04`) | `+0.97 pp` (`p = 1.82e-12`) |

### 4. Pareto Profile Sweep, Anti-Reward-Hacking Audit & End-to-End Pipeline Latency
- **Pareto Sweep (`RL-PPO` / `RL-DDQN`):**
  - *Overhead-First:* `RL-PPO` `83.4%` recall @ `10.5%` CPU, `1.49%` FPR, `96.8%` goodput | `RL-DDQN` `83.1%` recall @ `11.9%` CPU.
  - *Balanced:* `RL-PPO` `89.5%` recall @ `12.6%` CPU, `1.80%` FPR, `97.3%` goodput | `RL-DDQN` `86.2%` recall @ `11.8%` CPU.
  - *Security-First:* `RL-PPO` **`91.5%` recall @ `18.5%` CPU**, `2.18%` FPR, `97.2%` goodput | `RL-DDQN` `93.9%` recall @ `23.1%` CPU, `5.87%` FPR.
- **Reward Component Audit (`RL-PPO` Balanced, zero reward hacking):** `r_tpr = +173.79`, `r_fpr = -2.59`, `r_ctrl = -12.98`, **`r_tcam = 0.00`** (strictly zero TCAM hinge violations vs. `B1`'s `-12.87`!). Learned action mix: `M0=11.4%`, `M1=54.4%`, `M2=34.2%`, **`M3=0.0%`** (autonomously retired `60 s` hard blocks!).
- **Combined End-to-End CPU Inference Latency (`n = 1,000` single-step calls):**
  - Stage 1 Frozen LightGBM: **`0.035 ms`** p50 (`0.197 ms` p95)
  - Stage 2 `RL-PPO`: **`0.165 ms`** p50 (`0.360 ms` p95) · Stage 2 `RL-DDQN`: **`0.028 ms`** p50 (`0.051 ms` p95)
  - **Total Decoupled Pipeline (`LightGBM + RL-PPO`):** **`0.200 ms` median (`0.557 ms` p95)** — **`10×` faster than our `< 2.0 ms` target** and **`7,115×` faster than monolithic DRL (`[S3]`, `1,423 ms`)**!

### 5. Expected vs. Observed Analysis
- **Expected Hypothesis:** Both PPO and Double DQN would dominate `B1`/`B2` on CPU, TCAM, FPR, and goodput while outperforming `B3` on overall multi-objective return.
- **Observed Verification:** **Hypothesis confirmed with `p < 1e-7` statistical significance.**
  - **`RL-PPO` vs. `B1` / `B2`:** Slashes controller CPU by **`67.5%` relative vs. `B1`** (`38.95% → 12.64%`), eliminates TCAM overflow completely (`87.1% → 43.9%` peak TCAM), reduces benign FPR by **`80.8%`** (`9.39% → 1.80%`), preserves **`+10.5 pp` more legitimate goodput** (`86.8% → 97.3%`), and achieves **`0.40 s` TTD** (`7×` faster than `B2`'s `2.82 s`).
  - **`RL-PPO` vs. `B3` (Tuned Heuristic):** Achieves significantly higher multi-objective return (`158.22` vs. `152.64`, `p = 1.82e-12`), **`29.6%` lower controller CPU** (`12.64%` vs. `17.97%`), and **`3.4×` faster TTD** (`0.40 s` vs. `1.35 s`). Honestly noting one trade-off: `B3`'s hard-coded calm rule keeps benign FPR slightly lower (`0.83%` vs. `1.80%`) because `RL-PPO` keeps `M1` meter as a lightweight low-cost standby guard during uncertain windows.
  - **`RL-PPO` vs. `RL-DDQN`:** Double DQN trains `1.8×` faster (`42.1 s` vs. `76.3 s`) and has faster MLP inference (`0.028 ms` vs. `0.165 ms`), but PPO delivers higher return (`158.22` vs. `156.98`), `2×` tighter cross-seed stability (`±1.25` vs. `±2.35`), better recall (`89.5%` vs. `86.2%`), and strictly zero TCAM hinge violations (`43.9% ± 0.8%` vs. `54.4% ± 10.5%`).

### 6. Authentic Output Figures (`300 DPI`, Generated from Saved `.csv` Logs)

![EXP-03 PPO vs Double DQN Learning Curves & Decision Latency](./results/exp03/fig1_exp03_learning_curves.png)

![EXP-03 Attack Recall vs CPU & Goodput vs FPR Pareto Frontier](./results/exp03/fig2_exp03_pareto_frontier.png)

![EXP-03 5-Method Multi-Regime Benchmark Comparison](./results/exp03/fig3_exp03_regime_benchmark.png)

![EXP-03 180s Mixed Multi-Vector Episode Trace: B1 vs RL-PPO](./results/exp03/fig4_exp03_episode_trace.png)
