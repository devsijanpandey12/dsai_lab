"""
EXP-03: Phase-A Trace-Driven RL Training, Baselines, Pareto Sweeps & Wilcoxon Tests
Compares 5 Shared-Foundation Control Policies (presentation.pdf Slides 24-27):
  - B1: Fixed 1 s Poll + Binary Hard-Block (M3)
  - B2: Fixed 5 s Poll + Binary Hard-Block (M3)
  - B3: Tuned Heuristic Threshold Ladder (non-RL baseline)
  - RL-DDQN: True Double DQN (PyTorch 64x64 MLP, gamma=0.95, 5 seeds)
  - RL-PPO:  Stable-Baselines3 PPO (64x64 MLP, gamma=0.95, 5 seeds)

Plus 3 Pareto Reward Profiles (Overhead-First, Balanced, Security-First),
paired Wilcoxon signed-rank tests, single-step CPU latency benchmarks,
raw CSV logs, saved models, and 4 publication-grade 300-DPI figures.
"""

from collections import deque
import json
import os
from pathlib import Path
import time

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
from scipy.stats import wilcoxon
import seaborn as sns
from stable_baselines3 import PPO
from stable_baselines3.common.callbacks import BaseCallback
from stable_baselines3.common.monitor import Monitor
import torch
import torch.nn as nn
import yaml

from sdn_trace_env import REGIMES, SDNTraceEnv, load_empirical_anchors


# =====================================================================
# 1. Shared-Foundation Baselines (B1, B2, B3) — presentation.pdf Slide 26
# =====================================================================
class StaticBinaryPolicy:
    """B1 (Fixed 1 s + M3 Hard-Block) and B2 (Fixed 5 s + M3 Hard-Block)."""

    def __init__(self, poll_idx: int, threshold: float = 0.50):
        self.poll_idx = poll_idx  # 0=5s, 1=2s, 2=1s
        self.threshold = threshold

    def predict(self, obs):
        p_atk = float(obs[0])
        mit = 3 if p_atk >= self.threshold else 0
        return self.poll_idx * 4 + mit


class HeuristicPolicy:
    """B3: Strong hand-tuned non-RL threshold ladder (Slide 26)."""

    def predict(self, obs):
        p_atk, u_cpu, r_pktin, u_tcam, h_src, h_port, tau_flow, _ = obs
        if p_atk < 0.40 and r_pktin < 0.25:
            return 0 * 4 + 0  # 5s + M0 Observe
        if p_atk < 0.72:
            # Ambiguous surge -> 2s + M1 Rate-Limit
            return 1 * 4 + 1
        # High risk -> 1s + M2 Soft-Drop (fallback to M1 if TCAM near hinge)
        if u_tcam > 0.72:
            return 2 * 4 + 1
        return 2 * 4 + 2


# =====================================================================
# 2. True Double DQN (PyTorch 64x64 MLP, Replay Buffer, Target Network)
# =====================================================================
class QNet(nn.Module):
    def __init__(self, state_dim=8, action_dim=12, hidden=(64, 64)):
        super().__init__()
        self.net = nn.Sequential(
            nn.Linear(state_dim, hidden[0]),
            nn.ReLU(),
            nn.Linear(hidden[0], hidden[1]),
            nn.ReLU(),
            nn.Linear(hidden[1], action_dim),
        )

    def forward(self, x):
        return self.net(x)


class ReplayBuffer:
    def __init__(self, capacity: int, state_dim: int):
        self.capacity = capacity
        self.s = np.zeros((capacity, state_dim), dtype=np.float32)
        self.a = np.zeros(capacity, dtype=np.int64)
        self.r = np.zeros(capacity, dtype=np.float32)
        self.ns = np.zeros((capacity, state_dim), dtype=np.float32)
        self.d = np.zeros(capacity, dtype=np.float32)
        self.ptr = 0
        self.size = 0

    def add(self, s, a, r, ns, d):
        self.s[self.ptr] = s
        self.a[self.ptr] = a
        self.r[self.ptr] = r
        self.ns[self.ptr] = ns
        self.d[self.ptr] = float(d)
        self.ptr = (self.ptr + 1) % self.capacity
        self.size = min(self.size + 1, self.capacity)

    def sample(self, batch_size: int, rng: np.random.Generator):
        idx = rng.integers(0, self.size, size=batch_size)
        return self.s[idx], self.a[idx], self.r[idx], self.ns[idx], self.d[idx]


class DoubleDQNPolicy:
    def __init__(self, qnet: QNet):
        self.qnet = qnet
        self.qnet.eval()

    def predict(self, obs):
        with torch.no_grad():
            x = torch.as_tensor(obs, dtype=torch.float32).unsqueeze(0)
            return int(torch.argmax(self.qnet(x), dim=1).item())


class SB3Wrapper:
    def __init__(self, model: PPO):
        self.model = model

    def predict(self, obs):
        act, _ = self.model.predict(obs, deterministic=True)
        return int(act)


def evaluate_policy(policy, reward_weights, anchors, n_per_regime=10, eval_seed_base=10000):
    """Evaluate any policy deterministically across identical paired episodes for all 4 regimes."""
    ep_rows = []
    for r_idx, reg in enumerate(REGIMES):
        for k in range(n_per_regime):
            ep_seed = eval_seed_base + r_idx * 1000 + k
            env = SDNTraceEnv(
                reward_weights=reward_weights,
                fixed_regime=reg,
                anchors=anchors,
                seed=ep_seed,
            )
            obs, _ = env.reset(seed=ep_seed)
            done = False
            ep_ret = 0.0
            r_tpr_sum = r_fpr_sum = r_ctrl_sum = r_tcam_sum = 0.0
            atk_tprs = []
            fprs = []
            cpus = []
            tcams = []
            goodputs = []
            polls = []
            mits = []

            while not done:
                act = policy.predict(obs)
                obs, rew, term, trunc, info = env.step(act)
                done = term or trunc
                ep_ret += rew
                r_tpr_sum += info["r_tpr"]
                r_fpr_sum += info["r_fpr"]
                r_ctrl_sum += info["r_ctrl"]
                r_tcam_sum += info["r_tcam"]
                if info["is_attack"]:
                    atk_tprs.append(info["tpr"])
                fprs.append(info["fpr"])
                cpus.append(info["u_cpu"] * 100.0)
                tcams.append(info["u_tcam"] * 100.0)
                goodputs.append(info["goodput_pct"])
                polls.append(info["poll_stride"])
                mits.append(info["mit_lvl"])

            ttds = info["episode_ttds"]
            ep_rows.append(
                {
                    "regime": reg,
                    "ep_idx": k,
                    "ep_seed": ep_seed,
                    "episode_return": ep_ret,
                    "attack_recall": float(np.mean(atk_tprs)) if atk_tprs else np.nan,
                    "benign_fpr": float(np.mean(fprs)),
                    "mean_cpu_pct": float(np.mean(cpus)),
                    "peak_cpu_pct": float(np.max(cpus)),
                    "mean_tcam_pct": float(np.mean(tcams)),
                    "peak_tcam_pct": float(np.max(tcams)),
                    "tcam_overflow_steps": int(sum(1 for x in tcams if x > 70.0)),
                    "mean_goodput_pct": float(np.mean(goodputs)),
                    "mean_ttd_sec": float(np.mean(ttds)) if ttds else np.nan,
                    "mean_poll_stride_sec": float(np.mean(polls)),
                    "pct_m0": float(np.mean([m == 0 for m in mits]) * 100.0),
                    "pct_m1": float(np.mean([m == 1 for m in mits]) * 100.0),
                    "pct_m2": float(np.mean([m == 2 for m in mits]) * 100.0),
                    "pct_m3": float(np.mean([m == 3 for m in mits]) * 100.0),
                    "r_tpr_sum": r_tpr_sum,
                    "r_fpr_sum": r_fpr_sum,
                    "r_ctrl_sum": r_ctrl_sum,
                    "r_tcam_sum": r_tcam_sum,
                }
            )
    return pd.DataFrame(ep_rows)


def record_single_trace(policy, reward_weights, anchors, regime="mixed_multi_vector", seed=2026):
    env = SDNTraceEnv(reward_weights=reward_weights, fixed_regime=regime, anchors=anchors, seed=seed)
    obs, _ = env.reset(seed=seed)
    done = False
    rows = []
    while not done:
        act = policy.predict(obs)
        obs, rew, term, trunc, info = env.step(act)
        done = term or trunc
        rows.append(
            {
                "t": info["t"],
                "event": info["event"],
                "p_atk_obs": info["p_atk_obs"],
                "poll_stride": info["poll_stride"],
                "mit_lvl": info["mit_lvl"],
                "u_cpu_pct": info["u_cpu"] * 100.0,
                "u_tcam_pct": info["u_tcam"] * 100.0,
                "goodput_pct": info["goodput_pct"],
                "tpr": info["tpr"],
                "fpr": info["fpr"],
                "reward": info["reward"],
            }
        )
    return pd.DataFrame(rows)


class PeriodicEvalCallback(BaseCallback):
    def __init__(self, eval_freq, reward_weights, anchors, seed, curve_rows, algo_label):
        super().__init__()
        self.eval_freq = eval_freq
        self.reward_weights = reward_weights
        self.anchors = anchors
        self.seed = seed
        self.curve_rows = curve_rows
        self.algo_label = algo_label
        self.next_eval = eval_freq

    def _on_step(self) -> bool:
        if self.num_timesteps >= self.next_eval:
            df_ev = evaluate_policy(
                SB3Wrapper(self.model), self.reward_weights, self.anchors, n_per_regime=3, eval_seed_base=50000
            )
            self.curve_rows.append(
                {
                    "algo": self.algo_label,
                    "seed": self.seed,
                    "step": int(self.next_eval),
                    "mean_return": float(df_ev["episode_return"].mean()),
                    "mean_recall": float(df_ev["attack_recall"].mean()),
                    "mean_fpr": float(df_ev["benign_fpr"].mean()),
                    "mean_cpu_pct": float(df_ev["mean_cpu_pct"].mean()),
                }
            )
            self.next_eval += self.eval_freq
        return True


def train_ppo_seed(cfg, profile_name, reward_weights, anchors, seed, curve_rows=None):
    torch.set_num_threads(2)
    env = Monitor(SDNTraceEnv(reward_weights=reward_weights, anchors=anchors, seed=seed))
    ppo_cfg = cfg["ppo"]
    hidden = cfg["training"]["policy_hidden_dims"]

    model = PPO(
        "MlpPolicy",
        env,
        learning_rate=ppo_cfg["learning_rate"],
        n_steps=ppo_cfg["n_steps"],
        batch_size=ppo_cfg["batch_size"],
        n_epochs=ppo_cfg["n_epochs"],
        gamma=cfg["mdp"]["gamma"],
        gae_lambda=ppo_cfg["gae_lambda"],
        clip_range=ppo_cfg["clip_range"],
        ent_coef=ppo_cfg["ent_coef"],
        policy_kwargs={"net_arch": hidden},
        seed=seed,
        device="cpu",
        verbose=0,
    )
    cb = None
    if curve_rows is not None:
        cb = PeriodicEvalCallback(
            eval_freq=cfg["training"]["eval_interval_steps"],
            reward_weights=reward_weights,
            anchors=anchors,
            seed=seed,
            curve_rows=curve_rows,
            algo_label="RL-PPO",
        )
    t0 = time.perf_counter()
    model.learn(total_timesteps=int(cfg["training"]["total_timesteps"]), callback=cb)
    elapsed = time.perf_counter() - t0
    return model, elapsed


def train_ddqn_seed(cfg, profile_name, reward_weights, anchors, seed, curve_rows=None):
    torch.set_num_threads(1)
    torch.manual_seed(seed)
    rng = np.random.default_rng(seed)

    dq_cfg = cfg["double_dqn"]
    gamma = float(cfg["mdp"]["gamma"])
    total_steps = int(cfg["training"]["total_timesteps"])
    eval_freq = int(cfg["training"]["eval_interval_steps"])
    hidden = tuple(cfg["training"]["policy_hidden_dims"])

    env = SDNTraceEnv(reward_weights=reward_weights, anchors=anchors, seed=seed)
    q_online = QNet(8, 12, hidden=hidden)
    q_target = QNet(8, 12, hidden=hidden)
    q_target.load_state_dict(q_online.state_dict())
    q_target.eval()

    optimizer = torch.optim.Adam(q_online.parameters(), lr=dq_cfg["learning_rate"])
    loss_fn = nn.SmoothL1Loss()
    buf = ReplayBuffer(dq_cfg["buffer_size"], state_dim=8)

    obs, _ = env.reset(seed=seed)
    t0 = time.perf_counter()
    next_eval = eval_freq

    for step in range(1, total_steps + 1):
        frac = min(1.0, step / float(dq_cfg["eps_decay_steps"]))
        eps = dq_cfg["eps_start"] + frac * (dq_cfg["eps_end"] - dq_cfg["eps_start"])
        if rng.random() < eps:
            act = int(rng.integers(0, 12))
        else:
            with torch.no_grad():
                act = int(torch.argmax(q_online(torch.from_numpy(obs).unsqueeze(0)), dim=1).item())

        nobs, rew, term, trunc, _ = env.step(act)
        done = term or trunc
        buf.add(obs, act, rew, nobs, done)
        obs = nobs
        if done:
            obs, _ = env.reset()

        if step >= dq_cfg["learning_starts"] and step % dq_cfg["train_freq"] == 0:
            bs, ba, br, bns, bd = buf.sample(dq_cfg["batch_size"], rng)
            bs_t = torch.from_numpy(bs)
            ba_t = torch.from_numpy(ba).unsqueeze(1)
            br_t = torch.from_numpy(br)
            bns_t = torch.from_numpy(bns)
            bd_t = torch.from_numpy(bd)

            q_vals = q_online(bs_t).gather(1, ba_t).squeeze(1)
            with torch.no_grad():
                # True Double DQN: online network selects best next action, target network evaluates it!
                best_next_a = torch.argmax(q_online(bns_t), dim=1, keepdim=True)
                next_q = q_target(bns_t).gather(1, best_next_a).squeeze(1)
                target = br_t + gamma * (1.0 - bd_t) * next_q

            loss = loss_fn(q_vals, target)
            optimizer.zero_grad()
            loss.backward()
            nn.utils.clip_grad_norm_(q_online.parameters(), 10.0)
            optimizer.step()

        if step % dq_cfg["target_update_steps"] == 0:
            q_target.load_state_dict(q_online.state_dict())

        if curve_rows is not None and step >= next_eval:
            df_ev = evaluate_policy(
                DoubleDQNPolicy(q_online), reward_weights, anchors, n_per_regime=3, eval_seed_base=50000
            )
            curve_rows.append(
                {
                    "algo": "RL-DDQN",
                    "seed": seed,
                    "step": int(next_eval),
                    "mean_return": float(df_ev["episode_return"].mean()),
                    "mean_recall": float(df_ev["attack_recall"].mean()),
                    "mean_fpr": float(df_ev["benign_fpr"].mean()),
                    "mean_cpu_pct": float(df_ev["mean_cpu_pct"].mean()),
                }
            )
            next_eval += eval_freq

    elapsed = time.perf_counter() - t0
    q_online.eval()
    return q_online, elapsed


def benchmark_policy_latency(policy, n_warmup=100, n_calls=1000):
    torch.set_num_threads(1)
    rng = np.random.default_rng(7)
    samples = rng.random((200, 8), dtype=np.float32)
    for i in range(n_warmup):
        _ = policy.predict(samples[i % len(samples)])
    times = np.empty(n_calls, dtype=np.float64)
    for i in range(n_calls):
        obs = samples[i % len(samples)]
        t0 = time.perf_counter()
        _ = policy.predict(obs)
        times[i] = (time.perf_counter() - t0) * 1000.0
    return {
        "mean_ms": float(np.mean(times)),
        "p50_ms": float(np.percentile(times, 50)),
        "p95_ms": float(np.percentile(times, 95)),
        "p99_ms": float(np.percentile(times, 99)),
    }, times


def generate_figures(out_dir: Path, curves_df, lat_df, pareto_df, bench_ep_df, trace_b1, trace_ppo):
    sns.set_theme(style="whitegrid", context="paper", font_scale=1.12)
    palette = {
        "B1 (1s Hard)": "#dc2626",
        "B2 (5s Hard)": "#ea580c",
        "B3 (Heuristic)": "#64748b",
        "RL-DDQN": "#d97706",
        "RL-PPO": "#15803d",
    }

    # --- Fig 1: PPO vs Double DQN Learning Curves (mean +- 1 std over 5 seeds) + Latency ---
    fig, axes = plt.subplots(1, 2, figsize=(13.2, 4.7), gridspec_kw={"width_ratios": [1.65, 1.0]})
    for algo, col in [("RL-PPO", "#15803d"), ("RL-DDQN", "#d97706")]:
        sub = curves_df[curves_df["algo"] == algo].groupby("step")["mean_return"].agg(["mean", "std"]).reset_index()
        axes[0].plot(sub["step"] / 1000.0, sub["mean"], color=col, linewidth=2.3, label=f"{algo} (mean ± 1 std, 5 seeds)")
        axes[0].fill_between(sub["step"] / 1000.0, sub["mean"] - sub["std"], sub["mean"] + sub["std"], color=col, alpha=0.18)

    # Reference horizontal lines for B1, B2, B3 on Balanced profile
    for b_name, ls, col in [("B3 (Heuristic)", "--", "#475569"), ("B1 (1s Hard)", ":", "#dc2626")]:
        val = bench_ep_df[bench_ep_df["method"] == b_name]["episode_return"].mean()
        axes[0].axhline(val, linestyle=ls, color=col, linewidth=1.4, label=f"{b_name} ({val:.1f})")

    axes[0].set_title("PPO vs. Double DQN Convergence (Balanced Profile, 5 Seeds)", fontweight="bold")
    axes[0].set_xlabel("Training Steps (Thousands, Trace-Driven Gym)")
    axes[0].set_ylabel("Mean Episode Return (180 s)")
    axes[0].legend(loc="lower right", fontsize=8.5, frameon=True, framealpha=0.95)

    # Right panel: Single-Step CPU Decision Latency (ms)
    sns.boxplot(
        data=lat_df,
        x="algo",
        y="latency_ms",
        hue="algo",
        legend=False,
        palette={"RL-PPO": "#15803d", "RL-DDQN": "#d97706"},
        showfliers=False,
        ax=axes[1],
        linewidth=1.2,
    )
    axes[1].axhline(0.5, color="#dc2626", linestyle="--", linewidth=1.5, label="Stage-2 Budget (0.50 ms)")
    axes[1].set_title("Stage-2 RL Policy Decision Latency (CPU, n=1,000)", fontweight="bold")
    axes[1].set_ylabel("Single-Step Inference Latency (ms)")
    axes[1].set_xlabel("")
    axes[1].set_ylim(0, max(0.58, lat_df["latency_ms"].quantile(0.95) * 1.35))
    axes[1].legend(loc="upper right", fontsize=8.5, frameon=True)

    plt.tight_layout()
    fig.savefig(out_dir / "fig1_exp03_learning_curves.png", dpi=300, bbox_inches="tight")
    plt.close(fig)

    # --- Fig 2: Recall vs Controller CPU Pareto Frontier (Slide 27 Fig 2!) ---
    fig, axes = plt.subplots(1, 2, figsize=(13.2, 4.9))
    p_order = ["overhead_first", "balanced", "security_first"]
    p_lbls = {"overhead_first": "Overhead-1st", "balanced": "Balanced", "security_first": "Security-1st"}

    for algo, col, mk in [("RL-PPO", "#15803d", "o"), ("RL-DDQN", "#d97706", "s")]:
        sub = pareto_df[pareto_df["method"] == algo].set_index("profile").loc[p_order].reset_index()
        axes[0].plot(sub["mean_cpu_pct"], sub["attack_recall"] * 100.0, marker=mk, markersize=9, linewidth=2.2, color=col, label=f"{algo} Pareto Sweep")
        for _, r in sub.iterrows():
            dy = 7 if algo == "RL-PPO" else -13
            axes[0].annotate(p_lbls[r["profile"]], (r["mean_cpu_pct"], r["attack_recall"] * 100.0), textcoords="offset points", xytext=(4, dy), fontsize=8, color=col, fontweight="bold")

    # Plot static baselines B1, B2, B3
    for b_name, mk, col in [("B1 (1s Hard)", "X", "#dc2626"), ("B2 (5s Hard)", "D", "#ea580c"), ("B3 (Heuristic)", "^", "#475569")]:
        row = pareto_df[pareto_df["method"] == b_name].iloc[0]
        axes[0].scatter(row["mean_cpu_pct"], row["attack_recall"] * 100.0, marker=mk, s=130, color=col, edgecolor="#0f172a", zorder=6, label=b_name)
        ox, oy = (8, -14) if b_name == "B3 (Heuristic)" else (-6, -14)
        axes[0].annotate(b_name, (row["mean_cpu_pct"], row["attack_recall"] * 100.0), textcoords="offset points", xytext=(ox, oy), ha="center", fontsize=8, color=col, fontweight="bold")

    axes[0].set_title("Attack Recall vs. Controller CPU Pareto Frontier", fontweight="bold")
    axes[0].set_xlabel("Mean Controller CPU Overhead (%) — Lower is Better")
    axes[0].set_ylabel("Attack Containment Recall (%) — Higher is Better")
    axes[0].legend(loc="lower right", fontsize=8, frameon=True, framealpha=0.95)

    # Right panel: Goodput % vs Benign FPR % across same operating points
    for algo, col, mk in [("RL-PPO", "#15803d", "o"), ("RL-DDQN", "#d97706", "s")]:
        sub = pareto_df[pareto_df["method"] == algo].set_index("profile").loc[p_order].reset_index()
        axes[1].plot(sub["benign_fpr"] * 100.0, sub["mean_goodput_pct"], marker=mk, markersize=9, linewidth=2.2, color=col, label=f"{algo} Pareto Sweep")
    for b_name, mk, col in [("B1 (1s Hard)", "X", "#dc2626"), ("B2 (5s Hard)", "D", "#ea580c"), ("B3 (Heuristic)", "^", "#475569")]:
        row = pareto_df[pareto_df["method"] == b_name].iloc[0]
        axes[1].scatter(row["benign_fpr"] * 100.0, row["mean_goodput_pct"], marker=mk, s=130, color=col, edgecolor="#0f172a", zorder=6, label=b_name)
        ox, oy = (38, -2) if b_name == "B3 (Heuristic)" else (0, 8)
        axes[1].annotate(b_name, (row["benign_fpr"] * 100.0, row["mean_goodput_pct"]), textcoords="offset points", xytext=(ox, oy), ha="center", fontsize=8, color=col, fontweight="bold")

    axes[1].set_ylim(84.0, 99.8)
    axes[1].set_title("Legitimate Goodput vs. Benign Collateral FPR", fontweight="bold")
    axes[1].set_xlabel("Benign False Positive Rate (%) — Lower is Better")
    axes[1].set_ylabel("Legitimate Goodput Preserved (%) — Higher is Better")
    axes[1].legend(loc="lower left", fontsize=8, frameon=True, framealpha=0.95)

    plt.tight_layout()
    fig.savefig(out_dir / "fig2_exp03_pareto_frontier.png", dpi=300, bbox_inches="tight")
    plt.close(fig)

    # --- Fig 3: 5-Method Multi-Metric Benchmark (Balanced Profile, 40 Episodes / 5 Seeds) ---
    m_order = ["B1 (1s Hard)", "B2 (5s Hard)", "B3 (Heuristic)", "RL-DDQN", "RL-PPO"]
    agg = bench_ep_df.groupby("method").agg(
        attack_recall=("attack_recall", lambda s: s.mean() * 100.0),
        benign_fpr=("benign_fpr", lambda s: s.mean() * 100.0),
        mean_cpu_pct=("mean_cpu_pct", "mean"),
        peak_tcam_pct=("peak_tcam_pct", "mean"),
        mean_goodput_pct=("mean_goodput_pct", "mean"),
    ).reindex(m_order).reset_index()

    fig, axes = plt.subplots(1, 4, figsize=(15.5, 4.3))
    specs = [
        ("mean_cpu_pct", "Mean Controller CPU (%)", "↓ Lower is Better", "%.1f%%"),
        ("peak_tcam_pct", "Peak Switch TCAM (%)", "↓ Stay Below 70% Hinge", "%.1f%%"),
        ("benign_fpr", "Benign Collateral FPR (%)", "↓ Flash-Crowd Safety", "%.2f%%"),
        ("mean_goodput_pct", "Legitimate Goodput (%)", "↑ Higher is Better", "%.1f%%"),
    ]
    for idx, (col_k, title, sub_t, fmt) in enumerate(specs):
        bars = axes[idx].bar(
            agg["method"],
            agg[col_k],
            color=[palette[m] for m in agg["method"]],
            edgecolor="#1e293b",
            linewidth=0.7,
        )
        axes[idx].set_title(f"{title}\n({sub_t})", fontweight="bold", fontsize=10)
        axes[idx].tick_params(axis="x", rotation=22, labelsize=8.5)
        axes[idx].bar_label(bars, fmt=fmt, padding=2, fontsize=8.2)
        if col_k == "peak_tcam_pct":
            axes[idx].axhline(70.0, color="#dc2626", linestyle="--", linewidth=1.3, label="70% Hinge")
            axes[idx].legend(loc="upper right", fontsize=8)
        axes[idx].set_ylim(0, agg[col_k].max() * 1.24)

    plt.tight_layout()
    fig.savefig(out_dir / "fig3_exp03_regime_benchmark.png", dpi=300, bbox_inches="tight")
    plt.close(fig)

    # --- Fig 4: Synchronized 180 s Mixed Multi-Vector Episode Trace (B1 vs RL-PPO) ---
    fig, axes = plt.subplots(4, 1, figsize=(12.5, 10.0), sharex=True)
    ev_colors = {"flash_crowd": "#fef3c7", "volumetric_ddos": "#fee2e2", "slow_http": "#e0e7ff", "port_probe": "#ede9fe"}
    ev_pretty = {"flash_crowd": "Flash Crowd", "volumetric_ddos": "Volumetric DDoS", "slow_http": "Slow-HTTP", "port_probe": "Port Probe"}
    ev_labels_done = set()
    t_arr = trace_ppo["t"].to_numpy()
    ev_arr = trace_ppo["event"].to_numpy()

    # Shade contiguous event windows on all 4 panels
    start = 0
    while start < len(ev_arr):
        ev = ev_arr[start]
        end = start
        while end < len(ev_arr) and ev_arr[end] == ev:
            end += 1
        if ev in ev_colors:
            for ax_i, ax in enumerate(axes):
                lbl = ev_pretty.get(ev, ev) if (ax_i == 0 and ev not in ev_labels_done) else "_nolegend_"
                ax.axvspan(t_arr[start], t_arr[end - 1], color=ev_colors[ev], alpha=0.65, label=lbl)
            ev_labels_done.add(ev)
        start = end

    # Panel 1: RL-PPO Chosen Polling Stride & Mitigation Tier
    axes[0].step(trace_ppo["t"], trace_ppo["mit_lvl"], where="post", color="#15803d", linewidth=2.0, label="RL-PPO Mitigation (0=Obs, 1=Meter, 2=10sDrop, 3=60sBlk)")
    axes[0].step(trace_b1["t"], trace_b1["mit_lvl"], where="post", color="#dc2626", linestyle="--", alpha=0.75, linewidth=1.5, label="B1 Static Hard-Block (M3)")
    axes[0].set_yticks([0, 1, 2, 3])
    axes[0].set_yticklabels(["M0 Obs", "M1 Meter", "M2 10sDrop", "M3 60sBlk"])
    axes[0].set_title("180 s Mixed Multi-Vector Episode: B1 (Static 1 s Hard-Block) vs. Proposed RL-PPO", fontweight="bold")
    axes[0].legend(loc="upper right", fontsize=7.8, ncol=2, frameon=True, framealpha=0.92)

    # Panel 2: Controller CPU %
    axes[1].plot(trace_b1["t"], trace_b1["u_cpu_pct"], color="#dc2626", linewidth=1.8, alpha=0.85, label="B1 (Static 1 s + M3)")
    axes[1].plot(trace_ppo["t"], trace_ppo["u_cpu_pct"], color="#15803d", linewidth=2.0, label="Proposed RL-PPO (Adaptive Poll + Graduated)")
    axes[1].set_ylabel("Controller CPU (%)")
    axes[1].legend(loc="upper right", fontsize=8.5, frameon=True)

    # Panel 3: Switch TCAM Occupancy % with 70% Hinge
    axes[2].plot(trace_b1["t"], trace_b1["u_tcam_pct"], color="#dc2626", linewidth=1.8, alpha=0.85, label="B1 (Static 1 s + 60 s Hard-Block)")
    axes[2].plot(trace_ppo["t"], trace_ppo["u_tcam_pct"], color="#15803d", linewidth=2.0, label="Proposed RL-PPO")
    axes[2].axhline(70.0, color="#991b1b", linestyle="--", linewidth=1.4, label="70% TCAM Overflow Hinge")
    axes[2].set_ylabel("Switch TCAM (%)")
    axes[2].set_ylim(0, 108)
    axes[2].legend(loc="upper right", fontsize=8.5, frameon=True)

    # Panel 4: Legitimate Goodput %
    axes[3].plot(trace_b1["t"], trace_b1["goodput_pct"], color="#dc2626", linewidth=1.8, alpha=0.85, label="B1 (Static 1 s + M3)")
    axes[3].plot(trace_ppo["t"], trace_ppo["goodput_pct"], color="#15803d", linewidth=2.0, label="Proposed RL-PPO")
    axes[3].set_ylabel("Legit Goodput (%)")
    axes[3].set_xlabel("Episode Time (seconds)")
    axes[3].set_ylim(30, 106)
    axes[3].legend(loc="lower right", fontsize=8.5, frameon=True)

    plt.tight_layout()
    fig.savefig(out_dir / "fig4_exp03_episode_trace.png", dpi=300, bbox_inches="tight")
    plt.close(fig)


def main():
    root = Path(os.path.expanduser("~/sdn_work"))
    cfg_path = root / "configs" / "exp03_rl.yaml"
    out_dir = root / "results" / "exp03"
    models_dir = out_dir / "models"
    models_dir.mkdir(parents=True, exist_ok=True)

    with open(cfg_path, "r") as f:
        cfg = yaml.safe_load(f)

    anchors = load_empirical_anchors(root / "results")
    bal_w = cfg["reward_profiles"]["balanced"]
    seeds = list(cfg["training"]["seeds"])
    n_eval = int(cfg["training"]["eval_episodes_per_regime"])

    print("=== EXP-03: Phase-A Trace-Driven RL (PPO vs. Double DQN, 5 Seeds) ===", flush=True)
    print(f"Empirical anchors loaded: {anchors}", flush=True)

    # 1. Evaluate Shared-Foundation Baselines (B1, B2, B3) on Balanced profile
    b1_df = evaluate_policy(StaticBinaryPolicy(poll_idx=2), bal_w, anchors, n_per_regime=n_eval)
    b1_df["method"] = "B1 (1s Hard)"
    b1_df["seed"] = 0

    b2_df = evaluate_policy(StaticBinaryPolicy(poll_idx=0), bal_w, anchors, n_per_regime=n_eval)
    b2_df["method"] = "B2 (5s Hard)"
    b2_df["seed"] = 0

    b3_df = evaluate_policy(HeuristicPolicy(), bal_w, anchors, n_per_regime=n_eval)
    b3_df["method"] = "B3 (Heuristic)"
    b3_df["seed"] = 0

    # 2. Train 5 Seeds of PPO and 5 Seeds of Double DQN on Balanced Profile
    curve_rows = []
    ppo_models = {}
    ddqn_models = {}
    all_eval_dfs = [b1_df, b2_df, b3_df]
    train_times = {"RL-PPO": [], "RL-DDQN": []}

    for s in seeds:
        print(f"\n--- Seed {s}: Training PPO (100k steps) ---", flush=True)
        ppo_m, dt_ppo = train_ppo_seed(cfg, "balanced", bal_w, anchors, s, curve_rows=curve_rows)
        train_times["RL-PPO"].append(dt_ppo)
        ppo_models[s] = ppo_m
        ppo_m.save(str(models_dir / f"ppo_balanced_seed{s}.zip"))
        ev_ppo = evaluate_policy(SB3Wrapper(ppo_m), bal_w, anchors, n_per_regime=n_eval)
        ev_ppo["method"] = "RL-PPO"
        ev_ppo["seed"] = s
        all_eval_dfs.append(ev_ppo)
        print(
            f"  [PPO s={s}] {dt_ppo:.1f}s | Ret={ev_ppo['episode_return'].mean():.1f} | "
            f"Rec={ev_ppo['attack_recall'].mean()*100:.1f}% | FPR={ev_ppo['benign_fpr'].mean()*100:.2f}% | "
            f"CPU={ev_ppo['mean_cpu_pct'].mean():.1f}% | PeakTCAM={ev_ppo['peak_tcam_pct'].mean():.1f}%",
            flush=True,
        )

        print(f"--- Seed {s}: Training Double DQN (100k steps) ---", flush=True)
        dq_m, dt_dq = train_ddqn_seed(cfg, "balanced", bal_w, anchors, s, curve_rows=curve_rows)
        train_times["RL-DDQN"].append(dt_dq)
        ddqn_models[s] = dq_m
        torch.save(dq_m.state_dict(), str(models_dir / f"ddqn_balanced_seed{s}.pt"))
        ev_dq = evaluate_policy(DoubleDQNPolicy(dq_m), bal_w, anchors, n_per_regime=n_eval)
        ev_dq["method"] = "RL-DDQN"
        ev_dq["seed"] = s
        all_eval_dfs.append(ev_dq)
        print(
            f"  [DDQN s={s}] {dt_dq:.1f}s | Ret={ev_dq['episode_return'].mean():.1f} | "
            f"Rec={ev_dq['attack_recall'].mean()*100:.1f}% | FPR={ev_dq['benign_fpr'].mean()*100:.2f}% | "
            f"CPU={ev_dq['mean_cpu_pct'].mean():.1f}% | PeakTCAM={ev_dq['peak_tcam_pct'].mean():.1f}%",
            flush=True,
        )

    curves_df = pd.DataFrame(curve_rows)
    curves_df.to_csv(out_dir / "learning_curves_5seeds.csv", index=False)

    bench_ep_df = pd.concat(all_eval_dfs, ignore_index=True)
    bench_ep_df.to_csv(out_dir / "benchmark_episodes_balanced.csv", index=False)

    # 3. Single-Step CPU Decision Latency (PPO vs Double DQN)
    lat_ppo, t_ppo = benchmark_policy_latency(SB3Wrapper(ppo_models[seeds[0]]))
    lat_dq, t_dq = benchmark_policy_latency(DoubleDQNPolicy(ddqn_models[seeds[0]]))
    lat_df = pd.DataFrame(
        [{"algo": "RL-PPO", "latency_ms": v} for v in t_ppo]
        + [{"algo": "RL-DDQN", "latency_ms": v} for v in t_dq]
    )
    lat_df.to_csv(out_dir / "rl_latency_samples.csv", index=False)

    # 4. Pareto Sweeps (Overhead-First & Security-First, 3 seeds each)
    print("\n--- Running Pareto Profile Sweeps (Overhead-First & Security-First) ---", flush=True)
    pareto_rows = []
    # Add baselines & balanced RL first
    for m_name in ["B1 (1s Hard)", "B2 (5s Hard)", "B3 (Heuristic)", "RL-DDQN", "RL-PPO"]:
        sub = bench_ep_df[bench_ep_df["method"] == m_name]
        pareto_rows.append(
            {
                "method": m_name,
                "profile": "balanced",
                "attack_recall": float(sub["attack_recall"].mean()),
                "benign_fpr": float(sub["benign_fpr"].mean()),
                "mean_cpu_pct": float(sub["mean_cpu_pct"].mean()),
                "peak_tcam_pct": float(sub["peak_tcam_pct"].mean()),
                "mean_goodput_pct": float(sub["mean_goodput_pct"].mean()),
                "mean_poll_stride_sec": float(sub["mean_poll_stride_sec"].mean()),
            }
        )

    for prof in ["overhead_first", "security_first"]:
        pw = cfg["reward_profiles"][prof]
        ppo_dfs, dq_dfs = [], []
        for s in cfg["training"]["pareto_seeds"]:
            pm, _ = train_ppo_seed(cfg, prof, pw, anchors, s, curve_rows=None)
            ppo_dfs.append(evaluate_policy(SB3Wrapper(pm), pw, anchors, n_per_regime=n_eval))
            dm, _ = train_ddqn_seed(cfg, prof, pw, anchors, s, curve_rows=None)
            dq_dfs.append(evaluate_policy(DoubleDQNPolicy(dm), pw, anchors, n_per_regime=n_eval))
        for m_name, dfs in [("RL-PPO", ppo_dfs), ("RL-DDQN", dq_dfs)]:
            cat = pd.concat(dfs, ignore_index=True)
            pareto_rows.append(
                {
                    "method": m_name,
                    "profile": prof,
                    "attack_recall": float(cat["attack_recall"].mean()),
                    "benign_fpr": float(cat["benign_fpr"].mean()),
                    "mean_cpu_pct": float(cat["mean_cpu_pct"].mean()),
                    "peak_tcam_pct": float(cat["peak_tcam_pct"].mean()),
                    "mean_goodput_pct": float(cat["mean_goodput_pct"].mean()),
                    "mean_poll_stride_sec": float(cat["mean_poll_stride_sec"].mean()),
                }
            )
            print(
                f"  [Pareto {prof} | {m_name}] Rec={cat['attack_recall'].mean()*100:.1f}% | "
                f"CPU={cat['mean_cpu_pct'].mean():.1f}% | FPR={cat['benign_fpr'].mean()*100:.2f}% | "
                f"Goodput={cat['mean_goodput_pct'].mean():.1f}%",
                flush=True,
            )

    pareto_df = pd.DataFrame(pareto_rows)
    pareto_df.to_csv(out_dir / "pareto_sweep_summary.csv", index=False)

    # 5. Paired Wilcoxon Signed-Rank Tests across the 40 paired evaluation episodes (averaged over 5 seeds for RL)
    ep_keys = ["regime", "ep_idx"]
    b1_ep = bench_ep_df[bench_ep_df["method"] == "B1 (1s Hard)"].sort_values(ep_keys).reset_index(drop=True)
    b2_ep = bench_ep_df[bench_ep_df["method"] == "B2 (5s Hard)"].sort_values(ep_keys).reset_index(drop=True)
    b3_ep = bench_ep_df[bench_ep_df["method"] == "B3 (Heuristic)"].sort_values(ep_keys).reset_index(drop=True)
    ppo_ep = bench_ep_df[bench_ep_df["method"] == "RL-PPO"].groupby(ep_keys, as_index=False).mean(numeric_only=True).sort_values(ep_keys).reset_index(drop=True)
    dq_ep = bench_ep_df[bench_ep_df["method"] == "RL-DDQN"].groupby(ep_keys, as_index=False).mean(numeric_only=True).sort_values(ep_keys).reset_index(drop=True)

    wilcoxon_rows = []
    for rl_name, rl_df in [("RL-PPO", ppo_ep), ("RL-DDQN", dq_ep)]:
        for base_name, base_df in [("B1 (1s Hard)", b1_ep), ("B2 (5s Hard)", b2_ep), ("B3 (Heuristic)", b3_ep)]:
            for metric in ["episode_return", "mean_cpu_pct", "peak_tcam_pct", "benign_fpr", "mean_goodput_pct"]:
                diff = rl_df[metric].to_numpy() - base_df[metric].to_numpy()
                if np.allclose(diff, 0.0):
                    stat, pval = 0.0, 1.0
                else:
                    stat, pval = wilcoxon(diff)
                wilcoxon_rows.append(
                    {
                        "rl_method": rl_name,
                        "baseline": base_name,
                        "metric": metric,
                        "rl_mean": float(rl_df[metric].mean()),
                        "base_mean": float(base_df[metric].mean()),
                        "delta": float(rl_df[metric].mean() - base_df[metric].mean()),
                        "wilcoxon_stat": float(stat),
                        "p_value": float(pval),
                        "significant_001": bool(pval < 0.001),
                    }
                )
    wilc_df = pd.DataFrame(wilcoxon_rows)
    wilc_df.to_csv(out_dir / "wilcoxon_tests.csv", index=False)

    # 6. Summary Table (mean +- std across seeds for RL; across episodes for baselines)
    summary_rows = []
    for m_name in ["B1 (1s Hard)", "B2 (5s Hard)", "B3 (Heuristic)", "RL-DDQN", "RL-PPO"]:
        sub = bench_ep_df[bench_ep_df["method"] == m_name]
        if m_name.startswith("RL-"):
            by_seed = sub.groupby("seed").mean(numeric_only=True)
            src = by_seed
        else:
            src = sub
        summary_rows.append(
            {
                "method": m_name,
                "return_mean": float(src["episode_return"].mean()),
                "return_std": float(src["episode_return"].std(ddof=0)),
                "recall_pct_mean": float(src["attack_recall"].mean() * 100.0),
                "recall_pct_std": float(src["attack_recall"].std(ddof=0) * 100.0),
                "fpr_pct_mean": float(src["benign_fpr"].mean() * 100.0),
                "fpr_pct_std": float(src["benign_fpr"].std(ddof=0) * 100.0),
                "cpu_pct_mean": float(src["mean_cpu_pct"].mean()),
                "cpu_pct_std": float(src["mean_cpu_pct"].std(ddof=0)),
                "peak_tcam_pct_mean": float(src["peak_tcam_pct"].mean()),
                "peak_tcam_pct_std": float(src["peak_tcam_pct"].std(ddof=0)),
                "goodput_pct_mean": float(src["mean_goodput_pct"].mean()),
                "goodput_pct_std": float(src["mean_goodput_pct"].std(ddof=0)),
                "ttd_sec_mean": float(src["mean_ttd_sec"].mean()),
                "poll_stride_mean": float(src["mean_poll_stride_sec"].mean()),
                "pct_m0": float(src["pct_m0"].mean()),
                "pct_m1": float(src["pct_m1"].mean()),
                "pct_m2": float(src["pct_m2"].mean()),
                "pct_m3": float(src["pct_m3"].mean()),
            }
        )
    summary_df = pd.DataFrame(summary_rows)
    summary_df.to_csv(out_dir / "exp03_summary_table.csv", index=False)

    # Per-regime breakdown
    regime_df = (
        bench_ep_df.groupby(["regime", "method"])
        .agg(
            episode_return=("episode_return", "mean"),
            attack_recall_pct=("attack_recall", lambda s: s.mean() * 100.0),
            benign_fpr_pct=("benign_fpr", lambda s: s.mean() * 100.0),
            mean_cpu_pct=("mean_cpu_pct", "mean"),
            peak_tcam_pct=("peak_tcam_pct", "mean"),
            mean_goodput_pct=("mean_goodput_pct", "mean"),
            mean_ttd_sec=("mean_ttd_sec", "mean"),
        )
        .reset_index()
    )
    regime_df.to_csv(out_dir / "exp03_per_regime_summary.csv", index=False)

    # Save metadata JSON (latencies + training times + reward audit)
    meta = {
        "anchors": anchors,
        "latency_ms": {"RL-PPO": lat_ppo, "RL-DDQN": lat_dq},
        "mean_train_time_sec": {k: float(np.mean(v)) for k, v in train_times.items()},
        "reward_components_balanced": bench_ep_df.groupby("method")[["r_tpr_sum", "r_fpr_sum", "r_ctrl_sum", "r_tcam_sum", "episode_return"]].mean().to_dict("index"),
    }
    with open(out_dir / "exp03_metadata.json", "w") as f:
        json.dump(meta, f, indent=2)

    # 7. Record synchronized 180s Mixed Multi-Vector Wave trace (B1 vs best PPO seed)
    best_ppo_seed = max(seeds, key=lambda s: bench_ep_df[(bench_ep_df["method"] == "RL-PPO") & (bench_ep_df["seed"] == s)]["episode_return"].mean())
    trace_b1 = record_single_trace(StaticBinaryPolicy(poll_idx=2), bal_w, anchors, regime="mixed_multi_vector", seed=2026)
    trace_ppo = record_single_trace(SB3Wrapper(ppo_models[best_ppo_seed]), bal_w, anchors, regime="mixed_multi_vector", seed=2026)
    trace_b1.to_csv(out_dir / "trace_mixed_b1.csv", index=False)
    trace_ppo.to_csv(out_dir / "trace_mixed_ppo.csv", index=False)

    # 8. Generate 4 Publication-Grade 300-DPI Figures
    print("\n--- Generating 4 Publication-Grade 300-DPI Figures ---", flush=True)
    generate_figures(out_dir, curves_df, lat_df, pareto_df, bench_ep_df, trace_b1, trace_ppo)

    print("\n=== EXP-03 COMPLETE — BALANCED BENCHMARK SUMMARY ===", flush=True)
    print(summary_df[["method", "return_mean", "recall_pct_mean", "fpr_pct_mean", "cpu_pct_mean", "peak_tcam_pct_mean", "goodput_pct_mean", "ttd_sec_mean"]].to_string(index=False), flush=True)
    print("\n=== STAGE-2 POLICY CPU LATENCY (ms) ===", flush=True)
    print(json.dumps(meta["latency_ms"], indent=2), flush=True)
    print("\n=== KEY WILCOXON TESTS (RL-PPO vs B1/B2/B3 on Return & CPU) ===", flush=True)
    print(wilc_df[(wilc_df["rl_method"] == "RL-PPO") & (wilc_df["metric"].isin(["episode_return", "mean_cpu_pct", "peak_tcam_pct", "benign_fpr"]))].to_string(index=False), flush=True)


if __name__ == "__main__":
    main()
