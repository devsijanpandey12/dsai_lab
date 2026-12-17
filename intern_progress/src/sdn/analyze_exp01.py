"""
EXP-01 Analysis & 300-DPI Plotting Script
Reads raw telemetry CSVs (telemetry_poll_{5,2,1}s.csv) and iperf3 JSON logs
(iperf_poll_{5,2,1}s.json), computes phase-by-phase metrics (Benign, Flood, Recovery),
and saves summary CSV + 2 publication-grade figures.
"""

import json
import os
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
import seaborn as sns


def load_iperf_series(json_path: Path):
    if not json_path.exists():
        return pd.DataFrame(columns=["sec", "goodput_mbps"])
    with open(json_path, "r") as f:
        text = f.read().strip()
    if not text:
        return pd.DataFrame(columns=["sec", "goodput_mbps"])
    # Handle any trailing non-JSON lines if terminated cleanly
    start = text.find("{")
    end = text.rfind("}")
    if start == -1 or end == -1:
        return pd.DataFrame(columns=["sec", "goodput_mbps"])
    data = json.loads(text[start : end + 1])
    rows = []
    for itv in data.get("intervals", []):
        s = itv.get("sum", {})
        sec = float(s.get("end", 0.0))
        mbps = float(s.get("bits_per_second", 0.0)) / 1e6
        rows.append({"sec": sec, "goodput_mbps": mbps})
    return pd.DataFrame(rows)


def main():
    out_dir = Path(os.path.expanduser("~/sdn_work/results/exp01"))
    polls = [5, 2, 1]
    palette = {5: "#15803d", 2: "#d97706", 1: "#dc2626"}
    labels = {5: "Static 5 s Poll", 2: "Static 2 s Poll", 1: "Static 1 s Poll"}

    tel_dfs = {}
    ip_dfs = {}
    summary_rows = []

    for p in polls:
        tdf = pd.read_csv(out_dir / f"telemetry_poll_{p}s.csv")
        ev_path = out_dir / f"events_poll_{p}s.json"
        if ev_path.exists():
            with open(ev_path, "r") as ef:
                ev = json.load(ef)
            t0_unix = float(ev["episode_start_unix"])
            f_start = float(ev["flood_start_rel"])
            f_end = float(ev["flood_end_rel"])
            tdf["elapsed_sec"] = tdf["unix_ts"] - t0_unix
            tdf = tdf[(tdf["elapsed_sec"] >= -0.5) & (tdf["elapsed_sec"] <= 61.0)].copy()
        else:
            f_start, f_end = 20.0, 45.0
            tdf = tdf[tdf["elapsed_sec"] <= 62.0].copy()
        tel_dfs[p] = tdf

        idf = load_iperf_series(out_dir / f"iperf_poll_{p}s.json")
        ip_dfs[p] = idf

        # Phase masks aligned to exact measured flood_start / flood_end
        m_ben = (tdf["elapsed_sec"] >= 1.5) & (tdf["elapsed_sec"] <= f_start - 1.0)
        m_fld = (tdf["elapsed_sec"] >= f_start + 1.0) & (tdf["elapsed_sec"] <= f_end - 0.5)
        m_rec = (tdf["elapsed_sec"] >= f_end + 1.0) & (tdf["elapsed_sec"] <= 60.0)

        # Time-to-First-Visibility after flood onset (first poll where tcam_max_switch jumps > 25)
        post_flood = tdf[(tdf["elapsed_sec"] >= f_start) & (tdf["tcam_max_switch"] > 25)]
        vis_delay = float(post_flood["elapsed_sec"].iloc[0] - f_start) if len(post_flood) > 0 else float("nan")

        if len(idf) > 0:
            gp_ben = float(idf[(idf["sec"] >= 1.5) & (idf["sec"] <= f_start - 1.0)]["goodput_mbps"].mean())
            gp_fld = float(idf[(idf["sec"] >= f_start + 1.0) & (idf["sec"] <= f_end - 0.5)]["goodput_mbps"].mean())
            gp_rec = float(idf[(idf["sec"] >= f_end + 1.0) & (idf["sec"] <= 60.0)]["goodput_mbps"].mean())
        else:
            gp_ben = gp_fld = gp_rec = float("nan")

        summary_rows.append(
            {
                "poll_interval_sec": p,
                "ctrl_cpu_benign_mean": float(tdf.loc[m_ben, "ctrl_cpu_pct"].mean()),
                "ctrl_cpu_flood_mean": float(tdf.loc[m_fld, "ctrl_cpu_pct"].mean()),
                "ctrl_cpu_flood_peak": float(tdf.loc[m_fld, "ctrl_cpu_pct"].max()),
                "ctrl_cpu_overall_mean": float(tdf["ctrl_cpu_pct"].mean()),
                "total_stats_replies": int(tdf["stats_reply_per_sec"].sum()),
                "total_flows_parsed": int(tdf["flows_parsed_per_sec"].sum()),
                "peak_tcam_single_switch": int(tdf["tcam_max_switch"].max()),
                "peak_tcam_all_switches": int(tdf["tcam_total"].max()),
                "peak_pktin_per_sec": int(tdf["pktin_per_sec"].max()),
                "flood_visibility_delay_sec": vis_delay,
                "goodput_benign_mbps": gp_ben,
                "goodput_flood_mbps": gp_fld,
                "goodput_recovery_mbps": gp_rec,
            }
        )

    sum_df = pd.DataFrame(summary_rows)
    sum_df.to_csv(out_dir / "exp01_polling_summary.csv", index=False)

    sns.set_theme(style="whitegrid", context="paper", font_scale=1.15)

    # --- Figure 1: 3-Panel Synchronized Live Telemetry Time-Series (0-60s) ---
    fig, axes = plt.subplots(3, 1, figsize=(12.0, 9.2), sharex=True)

    for ax in axes:
        ax.axvspan(20, 45, color="#fee2e2", alpha=0.55, label="_nolegend_")
        ax.axvline(20, color="#b91c1c", linestyle="--", linewidth=1.1, alpha=0.8)
        ax.axvline(45, color="#15803d", linestyle="--", linewidth=1.1, alpha=0.8)

    # Panel 1: Controller Process CPU %
    for p in polls:
        tdf = tel_dfs[p]
        axes[0].plot(tdf["elapsed_sec"], tdf["ctrl_cpu_pct"], color=palette[p], label=labels[p], linewidth=2.0)
    axes[0].set_ylabel("os-ken Process CPU (%)")
    axes[0].set_ylim(0, max(tdf["ctrl_cpu_pct"].max() for tdf in tel_dfs.values()) * 1.15)
    axes[0].set_title("EXP-01 Live Mininet + OVS Static Polling Overhead (Benign -> SYN Flood -> Recovery)", fontweight="bold")
    axes[0].text(32.5, axes[0].get_ylim()[1] * 0.92, "Controlled SYN Flood (t = 20–45 s)", ha="center", color="#991b1b", fontweight="bold", fontsize=9.5)
    axes[0].legend(loc="upper left", frameon=True, framealpha=0.95)

    # Panel 2: Polled Flow Entries Parsed/sec & Peak Switch TCAM Entries
    for p in polls:
        tdf = tel_dfs[p]
        axes[1].plot(tdf["elapsed_sec"], tdf["tcam_max_switch"], color=palette[p], label=f"{labels[p]} (Max Switch TCAM)", linewidth=2.0)
    axes[1].set_ylabel("Active TCAM Rules (Max Switch)")
    axes[1].legend(loc="upper left", frameon=True, framealpha=0.95)

    # Panel 3: Legitimate iperf3 Goodput (h1 -> h7, Mbps)
    for p in polls:
        idf = ip_dfs[p]
        if len(idf) > 0:
            axes[2].plot(idf["sec"], idf["goodput_mbps"], color=palette[p], label=labels[p], linewidth=2.0)
    axes[2].set_ylabel("Legitimate Goodput (Mbps)")
    axes[2].set_xlabel("Episode Time (seconds)")
    axes[2].legend(loc="lower left", frameon=True, framealpha=0.95)

    plt.tight_layout()
    fig.savefig(out_dir / "fig1_exp01_polling_timeseries.png", dpi=300, bbox_inches="tight")
    plt.close(fig)

    # --- Figure 2: Static Polling Trade-Off Summary Bars ---
    fig, axes = plt.subplots(1, 3, figsize=(14.0, 4.4))
    x_lbls = [f"{p} s Poll" for p in polls]
    cols = [palette[p] for p in polls]

    # Panel A: Total FlowStats Entries Parsed by Controller
    vals_a = sum_df["total_flows_parsed"].tolist()
    b0 = axes[0].bar(x_lbls, vals_a, color=cols, edgecolor="#1e293b", linewidth=0.8)
    axes[0].set_title("Total FlowStats Rows Parsed (60 s)", fontweight="bold")
    axes[0].set_ylabel("Flow Entries Parsed by Controller")
    axes[0].bar_label(b0, fmt="%d", padding=3, fontsize=9)
    axes[0].set_ylim(0, max(vals_a) * 1.18 if max(vals_a) > 0 else 10)

    # Panel B: Controller CPU % (Benign vs Flood)
    x = np.arange(len(polls))
    w = 0.35
    b_ben = axes[1].bar(x - w / 2, sum_df["ctrl_cpu_benign_mean"], width=w, color="#64748b", edgecolor="#1e293b", label="Benign Phase (2–19 s)")
    b_fld = axes[1].bar(x + w / 2, sum_df["ctrl_cpu_flood_mean"], width=w, color="#dc2626", edgecolor="#1e293b", label="Flood Phase (21–44 s)")
    axes[1].set_xticks(x)
    axes[1].set_xticklabels(x_lbls)
    axes[1].set_title("Mean Controller CPU % by Phase", fontweight="bold")
    axes[1].set_ylabel("os-ken Process CPU (%)")
    axes[1].bar_label(b_ben, fmt="%.1f%%", padding=2, fontsize=8.5)
    axes[1].bar_label(b_fld, fmt="%.1f%%", padding=2, fontsize=8.5)
    axes[1].set_ylim(0, max(sum_df["ctrl_cpu_flood_mean"].max(), 10) * 1.25)
    axes[1].legend(loc="upper left", fontsize=8.5, frameon=True)

    # Panel C: Overall Episode Mean Controller CPU % (0-60 s) & Southbound Replies
    vals_c = sum_df["ctrl_cpu_overall_mean"].tolist()
    b2 = axes[2].bar(x_lbls, vals_c, color=cols, edgecolor="#1e293b", linewidth=0.8)
    axes[2].set_title("Overall Episode Mean CPU % (0–60 s)", fontweight="bold")
    axes[2].set_ylabel("Mean os-ken Process CPU (%)")
    for bar, val, rep in zip(b2, vals_c, sum_df["total_stats_replies"]):
        axes[2].text(
            bar.get_x() + bar.get_width() / 2.0,
            val + 0.5,
            f"{val:.1f}%\n({rep} replies)",
            ha="center",
            va="bottom",
            fontsize=8.5,
        )
    axes[2].set_ylim(0, max(vals_c) * 1.28)

    plt.tight_layout()
    fig.savefig(out_dir / "fig2_exp01_polling_summary.png", dpi=300, bbox_inches="tight")
    plt.close(fig)

    print("=== EXP-01 LIVE MININET POLLING SUMMARY ===")
    print(sum_df.to_string(index=False))


if __name__ == "__main__":
    main()
