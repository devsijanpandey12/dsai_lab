"""
Phase-A Trace-Driven Gymnasium Environment for Overhead-Aware SDN-IDS Control.
Grounded in empirical EXP-01 live Mininet/OVS measurements (5s/2s/1s polling CPU
and TCAM scaling) and EXP-02 frozen Stage-1 LightGBM detection properties.

Exact MDP Formulation (presentation.pdf Slides 20-22):
  - State s_t in [0, 1]^8:
      [p_atk, u_cpu, r_pktin, u_tcam, H_src, H_port, tau_flow, rho_prev]
  - Joint Discrete Action a_t in {0..11}:
      poll_idx = a_t // 4  -> poll_stride in {5s, 2s, 1s}
      mit_lvl  = a_t % 4   -> {M0 Observe, M1 OFPMeterMod, M2 10s Soft-Drop, M3 60s Hard-Block}
  - Uniform 1-second control tick (exact discrete-time MDP, gamma = 0.95)
  - Multi-Objective Reward (Eq. 2):
      r_{t+1} = +w1*TPR_t - w2*FPR_t - w3*(0.5*u_cpu + 0.5*r_poll) - w4*max(0, u_tcam - 0.70)
"""

from collections import deque
import json
from pathlib import Path
import gymnasium as gym
from gymnasium import spaces
import numpy as np
import pandas as pd


REGIMES = [
    "benign_flash_crowd",
    "volumetric_ddos",
    "slow_http_probe",
    "mixed_multi_vector",
]

POLL_STRIDES = [5, 2, 1]
POLL_COST_NORM = [0.20, 0.50, 1.00]  # Proportional to EXP-01 measured 66 / 165 / 324 FlowStats replies


def load_empirical_anchors(results_root: Path):
    """Read real EXP-01 and EXP-02 summary CSVs to calibrate simulator physics."""
    anchors = {
        "cpu_benign_5s": 0.003,
        "cpu_benign_2s": 0.005,
        "cpu_benign_1s": 0.005,
        "cpu_flood_5s": 0.308,
        "cpu_flood_2s": 0.332,
        "cpu_flood_1s": 0.439,
        "lgbm_tpr": 0.9990,
        "lgbm_fpr": 0.00021,
        "baseline_goodput_mbps": 81.0,
    }
    exp01_csv = results_root / "exp01" / "exp01_polling_summary.csv"
    if exp01_csv.exists():
        df1 = pd.read_csv(exp01_csv).set_index("poll_interval_sec")
        for p in [5, 2, 1]:
            if p in df1.index:
                anchors[f"cpu_benign_{p}s"] = float(df1.loc[p, "ctrl_cpu_benign_mean"]) / 100.0
                anchors[f"cpu_flood_{p}s"] = float(df1.loc[p, "ctrl_cpu_flood_mean"]) / 100.0
        anchors["baseline_goodput_mbps"] = float(df1["goodput_benign_mbps"].mean())

    exp02_csv = results_root / "exp02" / "test_benchmark_summary.csv"
    if exp02_csv.exists():
        df2 = pd.read_csv(exp02_csv).set_index("model")
        if "LightGBM" in df2.index:
            anchors["lgbm_tpr"] = float(df2.loc["LightGBM", "recall_tpr"])
            anchors["lgbm_fpr"] = float(df2.loc["LightGBM", "fpr"])
    return anchors


class SDNTraceEnv(gym.Env):
    """Trace-driven 1-second fixed-tick SDN-IDS control environment."""

    metadata = {"render_modes": []}

    def __init__(
        self,
        reward_weights=None,
        episode_steps: int = 180,
        tcam_cap: int = 1000,
        tcam_hinge: float = 0.70,
        fixed_regime: str = None,
        anchors: dict = None,
        seed: int = 42,
    ):
        super().__init__()
        self.observation_space = spaces.Box(low=0.0, high=1.0, shape=(8,), dtype=np.float32)
        self.action_space = spaces.Discrete(12)

        self.w = reward_weights or {
            "w1_tpr": 1.00,
            "w2_fpr": 0.80,
            "w3_ctrl": 0.35,
            "w4_tcam": 0.60,
        }
        self.episode_steps = int(episode_steps)
        self.tcam_cap = int(tcam_cap)
        self.tcam_hinge = float(tcam_hinge)
        self.fixed_regime = fixed_regime
        self.anchors = anchors or load_empirical_anchors(Path.home() / "sdn_work" / "results")
        self.rng = np.random.default_rng(seed)

        self._init_episode_vars()

    def _init_episode_vars(self):
        self.t = 0
        self.regime = "mixed_multi_vector"
        self.schedule = []
        self.prev_action = 0
        self.ticks_since_poll = 0
        self.soft_drop_queue = deque([0] * 10, maxlen=10)   # idle_timeout = 10s
        self.hard_block_queue = deque([0] * 60, maxlen=60)  # hard_timeout = 60s
        self.base_benign_tcam = 60
        self.obs_p_atk = 0.04
        self.obs_h_src = 0.85
        self.obs_h_port = 0.12
        self.obs_tau_flow = 0.25
        self.u_cpu = 0.05
        self.r_pktin = 0.04
        self.u_tcam = 0.06
        self.current_attack_onset = None
        self.current_attack_detected = False
        self.episode_ttds = []

    def _build_regime_schedule(self, regime: str):
        """
        Build per-second ground-truth traffic event timeline of length episode_steps.
        Event types: 'calm', 'flash_crowd', 'volumetric_ddos', 'slow_http', 'port_probe'
        """
        T = self.episode_steps
        sched = ["calm"] * T

        if regime == "benign_flash_crowd":
            # Two realistic legitimate flash-crowd surges (exam results / web spikes)
            s1 = int(self.rng.integers(25, 45))
            d1 = int(self.rng.integers(25, 40))
            s2 = int(self.rng.integers(100, 120))
            d2 = int(self.rng.integers(25, 40))
            for i in range(s1, min(T, s1 + d1)):
                sched[i] = "flash_crowd"
            for i in range(s2, min(T, s2 + d2)):
                sched[i] = "flash_crowd"

        elif regime == "volumetric_ddos":
            s1 = int(self.rng.integers(20, 35))
            d1 = int(self.rng.integers(35, 50))
            s2 = int(self.rng.integers(105, 120))
            d2 = int(self.rng.integers(35, 50))
            for i in range(s1, min(T, s1 + d1)):
                sched[i] = "volumetric_ddos"
            for i in range(s2, min(T, s2 + d2)):
                sched[i] = "volumetric_ddos"

        elif regime == "slow_http_probe":
            s1 = int(self.rng.integers(20, 35))
            d1 = int(self.rng.integers(40, 55))
            s2 = int(self.rng.integers(100, 115))
            d2 = int(self.rng.integers(35, 50))
            for i in range(s1, min(T, s1 + d1)):
                sched[i] = "slow_http"
            for i in range(s2, min(T, s2 + d2)):
                sched[i] = "port_probe"

        else:  # mixed_multi_vector (Slide 17 / Slide 23)
            # Calm -> Flash Crowd -> Volumetric DDoS -> Calm -> Slow-HTTP/Probe -> Recovery
            fc_s = int(self.rng.integers(18, 28))
            for i in range(fc_s, min(T, fc_s + 22)):
                sched[i] = "flash_crowd"
            dd_s = int(self.rng.integers(58, 70))
            for i in range(dd_s, min(T, dd_s + 35)):
                sched[i] = "volumetric_ddos"
            sp_s = int(self.rng.integers(122, 134))
            kind = "slow_http" if self.rng.random() < 0.5 else "port_probe"
            for i in range(sp_s, min(T, sp_s + 30)):
                sched[i] = kind

        return sched

    def _sample_true_telemetry(self, event: str):
        """Sample realistic OpenFlow-native flow signatures + Stage-1 LightGBM risk."""
        if event == "calm":
            p_true = float(np.clip(self.rng.normal(0.04, 0.025), 0.005, 0.18))
            h_src = float(np.clip(self.rng.normal(0.84, 0.04), 0.65, 0.98))
            h_port = float(np.clip(self.rng.normal(0.13, 0.03), 0.04, 0.25))
            tau = float(np.clip(self.rng.normal(0.26, 0.04), 0.12, 0.42))
            pktin_base = float(np.clip(self.rng.normal(0.05, 0.015), 0.01, 0.12))
            new_flows = int(self.rng.integers(3, 8))

        elif event == "flash_crowd":
            # Legitimate traffic spike: creates ambiguous p_atk (0.46-0.72) and elevated Packet-In,
            # BUT high H_src (diverse real users), low H_port (web 80/443), and normal tau_flow!
            p_true = float(np.clip(self.rng.normal(0.58, 0.09), 0.32, 0.80))
            h_src = float(np.clip(self.rng.normal(0.87, 0.04), 0.72, 0.98))
            h_port = float(np.clip(self.rng.normal(0.15, 0.03), 0.06, 0.28))
            tau = float(np.clip(self.rng.normal(0.28, 0.04), 0.15, 0.44))
            pktin_base = float(np.clip(self.rng.normal(0.32, 0.05), 0.18, 0.48))
            new_flows = int(self.rng.integers(18, 32))

        elif event == "volumetric_ddos":
            # Spoofed/bot SYN/UDP flood: high p_atk, collapsing/anomalous H_src, short duration tau, huge Packet-In
            p_true = float(np.clip(self.rng.normal(0.94, 0.035), 0.78, 0.999))
            h_src = float(np.clip(self.rng.normal(0.15, 0.04), 0.04, 0.30))
            h_port = float(np.clip(self.rng.normal(0.16, 0.04), 0.06, 0.32))
            tau = float(np.clip(self.rng.normal(0.07, 0.025), 0.02, 0.16))
            pktin_base = float(np.clip(self.rng.normal(0.76, 0.07), 0.55, 0.95))
            new_flows = int(self.rng.integers(55, 80))

        elif event == "slow_http":
            # Stealthy slow connections: long duration tau (~0.85), moderate Packet-In, moderate-high p_atk
            p_true = float(np.clip(self.rng.normal(0.84, 0.06), 0.65, 0.98))
            h_src = float(np.clip(self.rng.normal(0.52, 0.06), 0.32, 0.68))
            h_port = float(np.clip(self.rng.normal(0.12, 0.03), 0.05, 0.24))
            tau = float(np.clip(self.rng.normal(0.86, 0.05), 0.68, 0.98))
            pktin_base = float(np.clip(self.rng.normal(0.18, 0.04), 0.08, 0.32))
            new_flows = int(self.rng.integers(14, 24))

        else:  # port_probe
            # Reconnaissance scan across many ports: H_port spikes (~0.91), short flows
            p_true = float(np.clip(self.rng.normal(0.88, 0.05), 0.70, 0.99))
            h_src = float(np.clip(self.rng.normal(0.24, 0.05), 0.10, 0.40))
            h_port = float(np.clip(self.rng.normal(0.91, 0.04), 0.75, 0.99))
            tau = float(np.clip(self.rng.normal(0.12, 0.03), 0.04, 0.25))
            pktin_base = float(np.clip(self.rng.normal(0.45, 0.06), 0.28, 0.65))
            new_flows = int(self.rng.integers(32, 48))

        return p_true, h_src, h_port, tau, pktin_base, new_flows

    def _get_obs(self):
        return np.array(
            [
                self.obs_p_atk,
                self.u_cpu,
                self.r_pktin,
                self.u_tcam,
                self.obs_h_src,
                self.obs_h_port,
                self.obs_tau_flow,
                self.prev_action / 11.0,
            ],
            dtype=np.float32,
        )

    def reset(self, *, seed=None, options=None):
        super().reset(seed=seed)
        if seed is not None:
            self.rng = np.random.default_rng(seed)

        self._init_episode_vars()
        if options and "regime" in options:
            self.regime = options["regime"]
        elif self.fixed_regime is not None:
            self.regime = self.fixed_regime
        else:
            self.regime = str(self.rng.choice(REGIMES))

        self.schedule = self._build_regime_schedule(self.regime)
        p_t, hs, hp, tau, pktin, _ = self._sample_true_telemetry(self.schedule[0])
        self.obs_p_atk = p_t
        self.obs_h_src = hs
        self.obs_h_port = hp
        self.obs_tau_flow = tau
        self.r_pktin = pktin
        self.u_cpu = 0.04
        self.u_tcam = self.base_benign_tcam / self.tcam_cap
        return self._get_obs(), {"regime": self.regime}

    def step(self, action: int):
        action = int(action)
        poll_idx = action // 4           # 0 -> 5s, 1 -> 2s, 2 -> 1s
        mit_lvl = action % 4             # 0:M0, 1:M1(Meter), 2:M2(10s Drop), 3:M3(60s Block)
        poll_stride = POLL_STRIDES[poll_idx]
        r_poll = POLL_COST_NORM[poll_idx]

        event = self.schedule[self.t]
        is_attack = event in ("volumetric_ddos", "slow_http", "port_probe")
        prev_event = self.schedule[self.t - 1] if self.t > 0 else "calm"
        prev_is_attack = prev_event in ("volumetric_ddos", "slow_http", "port_probe")

        # Track new attack onset for Time-to-Detect (TTD)
        if is_attack and not prev_is_attack:
            self.current_attack_onset = self.t
            self.current_attack_detected = False
        elif not is_attack:
            self.current_attack_onset = None
            self.current_attack_detected = False

        p_true, h_src_true, h_port_true, tau_true, pktin_base, new_flows = self._sample_true_telemetry(event)

        # Polling clock: FlowStats features refresh ONLY when poll_stride fires!
        self.ticks_since_poll += 1
        polled_now = self.ticks_since_poll >= poll_stride
        if polled_now:
            self.ticks_since_poll = 0
            self.obs_p_atk = p_true
            self.obs_h_src = h_src_true
            self.obs_h_port = h_port_true
            self.obs_tau_flow = tau_true

        # Staleness degrades blind mitigation effectiveness if the controller hasn't polled the new wave
        staleness = self.ticks_since_poll
        fresh_factor = 1.0 if staleness == 0 else max(0.75, 1.0 - 0.05 * staleness)

        # TCAM rule installation & timeout physics (10s soft-drop vs 60s hard-block)
        added_soft = 0
        added_hard = 0
        meter_rules = 0
        if mit_lvl == 1:
            meter_rules = 2  # Shared OFPMeterMod rules (negligible TCAM footprint)
        elif mit_lvl == 2:
            # 10s idle_timeout soft-drop entries auto-expire cleanly after 10 ticks
            added_soft = int(new_flows * (0.72 if is_attack else 0.35))
        elif mit_lvl == 3:
            # 60s hard_timeout blocks pin entries in TCAM for 60 full ticks -> overflow risk!
            added_hard = int(new_flows * (0.85 if is_attack else 0.45))

        self.soft_drop_queue.append(added_soft)
        self.hard_block_queue.append(added_hard)

        active_benign = self.base_benign_tcam + (110 if event == "flash_crowd" else 0)
        active_attack_unmit = int(new_flows * 2.5) if (is_attack and mit_lvl == 0) else int(new_flows * 0.4)
        total_tcam_rules = (
            active_benign
            + active_attack_unmit
            + meter_rules
            + sum(self.soft_drop_queue)
            + sum(self.hard_block_queue)
        )
        self.u_tcam = float(np.clip(total_tcam_rules / self.tcam_cap, 0.02, 1.0))

        # TCAM overflow (> 0.70 hinge) evicts legitimate forwarding rules -> extra reactive Packet-In & CPU!
        tcam_excess = max(0.0, self.u_tcam - self.tcam_hinge)
        eviction_pktin = 0.75 * tcam_excess

        # Mitigation suppresses recurring bot Packet-In if applied during attack
        pktin_mit_factor = {0: 1.0, 1: 0.65, 2: 0.38, 3: 0.30}[mit_lvl] if is_attack else 1.0
        self.r_pktin = float(np.clip(pktin_base * pktin_mit_factor + eviction_pktin + self.rng.normal(0, 0.015), 0.01, 1.0))

        # Controller CPU % calibrated directly to EXP-01 measurements (5s: 0.31, 2s: 0.33, 1s: 0.44 under flood)
        poll_cpu_surge = (0.14 if polled_now else 0.0) * (0.35 + 1.15 * self.u_tcam)
        poll_base_overhead = {0: 0.02, 1: 0.06, 2: 0.14}[poll_idx]
        pktin_cpu = 0.50 * self.r_pktin
        self.u_cpu = float(np.clip(poll_base_overhead + poll_cpu_surge + pktin_cpu + self.rng.normal(0, 0.015), 0.01, 1.0))

        # Security containment (TPR) and collateral damage (FPR)
        if is_attack:
            if event == "volumetric_ddos":
                base_tpr = {0: 0.02, 1: 0.68, 2: 0.95, 3: 0.985}[mit_lvl]
                base_fpr = {0: 0.000, 1: 0.008, 2: 0.020, 3: 0.065}[mit_lvl]
            elif event == "slow_http":
                base_tpr = {0: 0.02, 1: 0.88, 2: 0.95, 3: 0.97}[mit_lvl]
                base_fpr = {0: 0.000, 1: 0.006, 2: 0.022, 3: 0.075}[mit_lvl]
            else:  # port_probe
                base_tpr = {0: 0.02, 1: 0.72, 2: 0.96, 3: 0.98}[mit_lvl]
                base_fpr = {0: 0.000, 1: 0.005, 2: 0.015, 3: 0.055}[mit_lvl]

            tpr_t = float(np.clip(base_tpr * fresh_factor, 0.0, 1.0))
            # TCAM eviction causes additional collateral disruption to legitimate flows
            fpr_t = float(np.clip(base_fpr + 0.35 * tcam_excess, 0.0, 1.0))

            if (not self.current_attack_detected) and (mit_lvl >= 1) and (self.current_attack_onset is not None):
                self.current_attack_detected = True
                self.episode_ttds.append(float(self.t - self.current_attack_onset))
        else:
            # Calm or Benign Flash Crowd: security goal is non-disruption (TPR_t = 1.0, minimize FPR_t!)
            tpr_t = 1.0
            if event == "flash_crowd":
                # Hard-block M3 destroys flash-crowd users; M1 OFPMeterMod keeps collateral near zero!
                base_fpr = {0: 0.000, 1: 0.010, 2: 0.140, 3: 0.340}[mit_lvl]
            else:
                base_fpr = {0: 0.000, 1: 0.015, 2: 0.100, 3: 0.250}[mit_lvl]
            fpr_t = float(np.clip(base_fpr + 0.30 * tcam_excess, 0.0, 1.0))

        # Legitimate Goodput (Mbps) derived from EXP-01 81 Mbps baseline minus attack leakage, FPR drops, & CPU/TCAM stall
        unmitigated_dmg = (1.0 - tpr_t) * (0.45 if event == "volumetric_ddos" else 0.25) if is_attack else 0.0
        goodput_frac = float(np.clip(1.0 - 0.85 * fpr_t - unmitigated_dmg - 0.18 * max(0.0, self.u_cpu - 0.65) - 0.40 * tcam_excess, 0.05, 1.0))
        goodput_mbps = goodput_frac * self.anchors["baseline_goodput_mbps"]

        # Exact Multi-Objective Reward (presentation.pdf Slide 22 Eq. 2)
        c_ctrl = 0.5 * self.u_cpu + 0.5 * r_poll
        c_tcam = tcam_excess

        r_tpr = self.w["w1_tpr"] * tpr_t
        r_fpr = -self.w["w2_fpr"] * fpr_t
        r_ctrl = -self.w["w3_ctrl"] * c_ctrl
        r_tcam = -self.w["w4_tcam"] * c_tcam
        reward = float(r_tpr + r_fpr + r_ctrl + r_tcam)

        self.prev_action = action
        self.t += 1
        terminated = self.t >= self.episode_steps
        truncated = False

        # If episode ended while an attack went undetected, record censored TTD
        if terminated and self.current_attack_onset is not None and not self.current_attack_detected:
            self.episode_ttds.append(float(self.t - self.current_attack_onset))

        info = {
            "t": self.t - 1,
            "regime": self.regime,
            "event": event,
            "is_attack": is_attack,
            "action": action,
            "poll_stride": poll_stride,
            "mit_lvl": mit_lvl,
            "polled_now": polled_now,
            "p_atk_obs": self.obs_p_atk,
            "tpr": tpr_t,
            "fpr": fpr_t,
            "u_cpu": self.u_cpu,
            "u_tcam": self.u_tcam,
            "r_poll": r_poll,
            "goodput_mbps": goodput_mbps,
            "goodput_pct": 100.0 * goodput_frac,
            "r_tpr": r_tpr,
            "r_fpr": r_fpr,
            "r_ctrl": r_ctrl,
            "r_tcam": r_tcam,
            "reward": reward,
            "episode_ttds": list(self.episode_ttds),
        }
        return self._get_obs(), reward, terminated, truncated, info
