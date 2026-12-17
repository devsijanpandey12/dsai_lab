"""
EXP-02: Stage-1 OpenFlow-Native IDS Competitor Benchmark (InSDN)
Compares LightGBM vs. XGBoost, Random Forest, and Compact 1D-CNN on strict
OpenFlow 1.3 FlowStats-observable features (zero IP/timestamp leakage, DPI excluded).

Reads locked hyperparameters from configs/exp02_ids_benchmark.yaml.
Writes authentic raw CSV/JSON logs, frozen LightGBM model, and 300-DPI figures.
"""

import glob
import json
import os
import pickle
import platform
import time
from pathlib import Path

import lightgbm as lgb
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
import seaborn as sns
import torch
import torch.nn as nn
from torch.utils.data import DataLoader, TensorDataset
import xgboost as xgb
import yaml
from sklearn.ensemble import RandomForestClassifier
from sklearn.metrics import (
    accuracy_score,
    average_precision_score,
    confusion_matrix,
    f1_score,
    precision_recall_curve,
    precision_score,
    recall_score,
    roc_auc_score,
    roc_curve,
)
from sklearn.model_selection import StratifiedKFold, train_test_split
from sklearn.preprocessing import StandardScaler


def set_seeds(seed: int):
    np.random.seed(seed)
    torch.manual_seed(seed)


class Compact1DCNN(nn.Module):
    """Compact 1D-CNN over 12 OpenFlow-native flow features (Slide 15 benchmark)."""

    def __init__(self, n_features: int, channels=(16, 32), kernel_size=3, dropout=0.15):
        super().__init__()
        c1, c2 = channels
        pad = kernel_size // 2
        self.net = nn.Sequential(
            nn.Conv1d(1, c1, kernel_size=kernel_size, padding=pad),
            nn.BatchNorm1d(c1),
            nn.ReLU(),
            nn.Conv1d(c1, c2, kernel_size=kernel_size, padding=pad),
            nn.BatchNorm1d(c2),
            nn.ReLU(),
            nn.AdaptiveAvgPool1d(1),
            nn.Flatten(),
            nn.Dropout(dropout),
            nn.Linear(c2, 2),
        )

    def forward(self, x):
        # x: (batch, n_features) -> (batch, 1, n_features)
        return self.net(x.unsqueeze(1))


def load_and_audit_insdn(data_dir: Path, cfg: dict):
    csv_paths = sorted(glob.glob(str(data_dir / "**" / "*.csv"), recursive=True))
    if not csv_paths:
        raise FileNotFoundError(f"No CSV files found under {data_dir}")

    dfs = []
    file_stats = {}
    for p in csv_paths:
        df_part = pd.read_csv(p, low_memory=False)
        file_stats[os.path.basename(p)] = {
            "rows": int(len(df_part)),
            "cols": int(df_part.shape[1]),
            "raw_labels": {str(k): int(v) for k, v in df_part["Label"].value_counts(dropna=False).items()},
        }
        dfs.append(df_part)

    df = pd.concat(dfs, ignore_index=True)
    raw_total = int(len(df))

    # Fix real InSDN trailing-whitespace bug (e.g., "DDoS " in OVS.csv)
    df["Label_Clean"] = df["Label"].astype(str).str.strip()
    stripped_counts = {str(k): int(v) for k, v in df["Label_Clean"].value_counts().items()}

    # Exclude out-of-scope DPI payload attacks (Web-Attack, U2R)
    excluded = set(cfg["dataset"]["excluded_labels"])
    dpi_mask = df["Label_Clean"].isin(excluded)
    dpi_dropped = int(dpi_mask.sum())
    df = df.loc[~dpi_mask].copy()

    # Strictly select OpenFlow 1.3 FlowStats-observable features (drop all IDs/IPs/timestamps)
    features = list(cfg["dataset"]["openflow_native_features"])
    missing_feats = [f for f in features if f not in df.columns]
    if missing_feats:
        raise ValueError(f"Missing OpenFlow features in CSV: {missing_feats}")

    work = df[features + ["Label_Clean"]].copy()
    for col in features:
        work[col] = pd.to_numeric(work[col], errors="coerce")

    # Replace Inf with NaN and drop invalid rows
    work.replace([np.inf, -np.inf], np.nan, inplace=True)
    nan_inf_dropped = int(work[features].isna().any(axis=1).sum())
    work.dropna(subset=features, inplace=True)

    # Drop exact feature+label duplicates to avoid split leakage
    dup_dropped = 0
    if cfg["dataset"]["split"].get("drop_exact_duplicates", True):
        before = len(work)
        work.drop_duplicates(subset=features + ["Label_Clean"], inplace=True)
        dup_dropped = int(before - len(work))

    work.reset_index(drop=True, inplace=True)
    work["y"] = (work["Label_Clean"] != "Normal").astype(int)

    audit = {
        "files": file_stats,
        "raw_total_rows": raw_total,
        "stripped_label_counts": stripped_counts,
        "excluded_dpi_labels": sorted(excluded),
        "dpi_rows_dropped": dpi_dropped,
        "nan_inf_rows_dropped": nan_inf_dropped,
        "exact_duplicate_rows_dropped": dup_dropped,
        "clean_total_rows": int(len(work)),
        "clean_label_counts": {str(k): int(v) for k, v in work["Label_Clean"].value_counts().items()},
        "binary_counts": {
            "Normal (0)": int((work["y"] == 0).sum()),
            "Attack (1)": int((work["y"] == 1).sum()),
        },
        "openflow_features": features,
    }
    return work, features, audit


def compute_metrics(y_true, y_prob, threshold=0.5):
    y_pred = (y_prob >= threshold).astype(int)
    tn, fp, fn, tp = confusion_matrix(y_true, y_pred).ravel()
    tpr = tp / max(tp + fn, 1)
    fpr = fp / max(fp + tn, 1)
    return {
        "accuracy": float(accuracy_score(y_true, y_pred)),
        "macro_f1": float(f1_score(y_true, y_pred, average="macro")),
        "attack_f1": float(f1_score(y_true, y_pred, pos_label=1)),
        "precision": float(precision_score(y_true, y_pred, zero_division=0)),
        "recall_tpr": float(tpr),
        "fpr": float(fpr),
        "roc_auc": float(roc_auc_score(y_true, y_prob)),
        "pr_auc": float(average_precision_score(y_true, y_prob)),
        "tn": int(tn),
        "fp": int(fp),
        "fn": int(fn),
        "tp": int(tp),
    }


def benchmark_single_flow_latency(predict_fn, X_sample: np.ndarray, warmup: int, n_calls: int):
    # Warm up caches / JIT / threads
    for i in range(warmup):
        _ = predict_fn(X_sample[i % len(X_sample) : (i % len(X_sample)) + 1])

    times_ms = np.empty(n_calls, dtype=np.float64)
    n_rows = len(X_sample)
    for i in range(n_calls):
        row = X_sample[i % n_rows : (i % n_rows) + 1]
        t0 = time.perf_counter()
        _ = predict_fn(row)
        times_ms[i] = (time.perf_counter() - t0) * 1000.0

    summary = {
        "mean_ms": float(np.mean(times_ms)),
        "std_ms": float(np.std(times_ms)),
        "p50_ms": float(np.percentile(times_ms, 50)),
        "p95_ms": float(np.percentile(times_ms, 95)),
        "p99_ms": float(np.percentile(times_ms, 99)),
        "min_ms": float(np.min(times_ms)),
        "max_ms": float(np.max(times_ms)),
    }
    return summary, times_ms


def train_compact_cnn(X_tr_s, y_tr, X_va_s, y_va, cfg_cnn: dict, seed: int):
    set_seeds(seed)
    device = torch.device("cpu")
    torch.set_num_threads(min(4, os.cpu_count() or 1))

    # Inverse class weights matching tree models
    counts = np.bincount(y_tr)
    weights = len(y_tr) / (2.0 * counts.astype(np.float32))
    class_weights = torch.tensor(weights, dtype=torch.float32, device=device)

    tr_ds = TensorDataset(
        torch.tensor(X_tr_s, dtype=torch.float32),
        torch.tensor(y_tr, dtype=torch.long),
    )
    va_x_t = torch.tensor(X_va_s, dtype=torch.float32, device=device)
    va_y_t = torch.tensor(y_va, dtype=torch.long, device=device)

    tr_loader = DataLoader(tr_ds, batch_size=cfg_cnn["batch_size"], shuffle=True)

    model = Compact1DCNN(
        n_features=X_tr_s.shape[1],
        channels=tuple(cfg_cnn["channels"]),
        kernel_size=cfg_cnn["kernel_size"],
        dropout=cfg_cnn["dropout"],
    ).to(device)

    criterion = nn.CrossEntropyLoss(weight=class_weights)
    optimizer = torch.optim.Adam(
        model.parameters(),
        lr=cfg_cnn["learning_rate"],
        weight_decay=cfg_cnn["weight_decay"],
    )

    best_val_loss = float("inf")
    best_state = None
    patience_left = cfg_cnn["early_stopping_patience"]
    epoch_logs = []

    t_start = time.perf_counter()
    for epoch in range(1, cfg_cnn["epochs"] + 1):
        ep_t0 = time.perf_counter()
        model.train()
        running_loss = 0.0
        total_n = 0
        for bx, by in tr_loader:
            optimizer.zero_grad()
            logits = model(bx)
            loss = criterion(logits, by)
            loss.backward()
            optimizer.step()
            running_loss += float(loss.item()) * len(by)
            total_n += len(by)
        train_loss = running_loss / max(total_n, 1)

        model.eval()
        with torch.no_grad():
            va_logits = model(va_x_t)
            val_loss = float(criterion(va_logits, va_y_t).item())
            va_probs = torch.softmax(va_logits, dim=1)[:, 1].cpu().numpy()
        va_m = compute_metrics(y_va, va_probs)

        epoch_logs.append(
            {
                "epoch": epoch,
                "train_loss": train_loss,
                "val_loss": val_loss,
                "val_macro_f1": va_m["macro_f1"],
                "val_tpr": va_m["recall_tpr"],
                "val_fpr": va_m["fpr"],
                "epoch_time_s": time.perf_counter() - ep_t0,
            }
        )
        print(
            f"  [1D-CNN] Epoch {epoch:02d}/{cfg_cnn['epochs']} | "
            f"tr_loss={train_loss:.4f} | val_loss={val_loss:.4f} | "
            f"val_macro_f1={va_m['macro_f1']:.4f} | val_fpr={va_m['fpr']:.4f}",
            flush=True,
        )

        if val_loss < best_val_loss - 1e-4:
            best_val_loss = val_loss
            best_state = {k: v.clone() for k, v in model.state_dict().items()}
            patience_left = cfg_cnn["early_stopping_patience"]
        else:
            patience_left -= 1
            if patience_left <= 0:
                print(f"  [1D-CNN] Early stopping triggered at epoch {epoch}", flush=True)
                break

    train_time_s = time.perf_counter() - t_start
    if best_state is not None:
        model.load_state_dict(best_state)
    model.eval()
    return model, pd.DataFrame(epoch_logs), train_time_s


def generate_figures(
    out_dir: Path,
    summary_df: pd.DataFrame,
    latency_df: pd.DataFrame,
    roc_data: dict,
    pr_data: dict,
    cm_data: dict,
    cnn_epochs_df: pd.DataFrame,
    boost_df: pd.DataFrame,
    feat_imp_df: pd.DataFrame,
    per_attack_df: pd.DataFrame,
    sdn_budget_ms: float,
):
    sns.set_theme(style="whitegrid", context="paper", font_scale=1.15)
    palette = {
        "LightGBM": "#1d4ed8",
        "XGBoost": "#0f766e",
        "Random Forest": "#b45309",
        "Compact 1D-CNN": "#be123c",
    }
    order = ["LightGBM", "XGBoost", "Random Forest", "Compact 1D-CNN"]

    # --- Figure 1: Model Detection Performance Comparison ---
    fig, axes = plt.subplots(1, 2, figsize=(12.5, 4.8), gridspec_kw={"width_ratios": [2.2, 1.0]})
    m_melt = summary_df.melt(
        id_vars="model",
        value_vars=["macro_f1", "recall_tpr", "pr_auc"],
        var_name="Metric",
        value_name="Score",
    )
    metric_labels = {
        "macro_f1": "Macro-F1",
        "recall_tpr": "Attack Recall (TPR)",
        "pr_auc": "PR-AUC",
    }
    m_melt["Metric"] = m_melt["Metric"].map(metric_labels)

    sns.barplot(
        data=m_melt,
        x="Metric",
        y="Score",
        hue="model",
        hue_order=order,
        palette=palette,
        ax=axes[0],
        edgecolor="#1e293b",
        linewidth=0.7,
    )
    axes[0].set_ylim(0.85, 1.038)
    axes[0].set_title("Test-Set Detection Quality (OpenFlow-Native InSDN)", fontweight="bold")
    axes[0].set_ylabel("Score")
    axes[0].set_xlabel("")
    axes[0].legend(title="Model", loc="lower left", frameon=True, framealpha=0.95)
    for container in axes[0].containers:
        axes[0].bar_label(container, fmt="%.4f", fontsize=7.5, padding=2, rotation=90)

    sns.barplot(
        data=summary_df,
        x="model",
        y="fpr",
        order=order,
        palette=palette,
        hue="model",
        legend=False,
        ax=axes[1],
        edgecolor="#1e293b",
        linewidth=0.7,
    )
    axes[1].set_title("False Positive Rate (Lower is Better)", fontweight="bold")
    axes[1].set_ylabel("FPR (Benign Misclassified as Attack)")
    axes[1].set_xlabel("")
    axes[1].tick_params(axis="x", rotation=18)
    for container in axes[1].containers:
        axes[1].bar_label(container, fmt="%.4f", fontsize=8.5, padding=2)
    axes[1].set_ylim(0, max(summary_df["fpr"].max() * 1.28, 0.01))

    plt.tight_layout()
    fig.savefig(out_dir / "fig1_exp02_model_comparison.png", dpi=300, bbox_inches="tight")
    plt.close(fig)

    # --- Figure 2: Single-Flow Live CPU Inference Latency ---
    fig, axes = plt.subplots(1, 2, figsize=(12.5, 4.8), gridspec_kw={"width_ratios": [1.4, 1.0]})
    sns.boxplot(
        data=latency_df,
        x="model",
        y="latency_ms",
        order=order,
        palette=palette,
        hue="model",
        legend=False,
        showfliers=False,
        ax=axes[0],
        linewidth=1.1,
    )
    axes[0].axhline(sdn_budget_ms, color="#dc2626", linestyle="--", linewidth=1.6, label=f"Live SDN Budget ({sdn_budget_ms:.1f} ms)")
    axes[0].set_yscale("log")
    axes[0].set_title("Single-Flow CPU Inference Latency Distribution (n=1,000)", fontweight="bold")
    axes[0].set_ylabel("Latency per Flow (ms, log scale)")
    axes[0].set_xlabel("")
    axes[0].tick_params(axis="x", rotation=14)
    axes[0].legend(loc="upper left", frameon=True)

    # Right panel: Macro-F1 vs Median Latency (Trade-off Pareto view)
    for _, row in summary_df.iterrows():
        m = row["model"]
        axes[1].scatter(
            row["p50_ms"],
            row["macro_f1"],
            s=170,
            color=palette[m],
            edgecolor="#0f172a",
            linewidth=1.2,
            zorder=5,
            label=f"{m} (p50={row['p50_ms']:.3f} ms)",
        )
        dx, dy = (7, -14) if m == "Random Forest" else (8, 5)
        ha = "right" if m == "Random Forest" else "left"
        axes[1].annotate(
            m,
            (row["p50_ms"], row["macro_f1"]),
            textcoords="offset points",
            xytext=(dx, dy),
            ha=ha,
            fontsize=8.5,
            fontweight="bold",
            color=palette[m],
        )
    axes[1].axvline(sdn_budget_ms, color="#dc2626", linestyle="--", linewidth=1.4, label=f"{sdn_budget_ms:.1f} ms Budget")
    axes[1].set_xscale("log")
    axes[1].set_xlim(summary_df["p50_ms"].min() * 0.65, summary_df["p50_ms"].max() * 1.9)
    axes[1].set_ylim(summary_df["macro_f1"].min() - 0.012, 1.007)
    axes[1].set_title("Accuracy vs. Live Controller Latency Trade-Off", fontweight="bold")
    axes[1].set_xlabel("Median Single-Flow CPU Latency (ms, log — lower is better)")
    axes[1].set_ylabel("Test Macro-F1 (higher is better)")
    axes[1].legend(loc="center right", fontsize=8, frameon=True, framealpha=0.95)

    plt.tight_layout()
    fig.savefig(out_dir / "fig2_exp02_inference_latency.png", dpi=300, bbox_inches="tight")
    plt.close(fig)

    # --- Figure 3: ROC, PR Curves & Confusion Matrices ---
    fig = plt.figure(figsize=(13.5, 8.2))
    gs = fig.add_gridspec(2, 4, height_ratios=[1.15, 1.0], hspace=0.35, wspace=0.32)

    ax_roc = fig.add_subplot(gs[0, 0:2])
    ax_pr = fig.add_subplot(gs[0, 2:4])
    for m in order:
        fpr_c, tpr_c, auc_v = roc_data[m]
        ax_roc.plot(fpr_c, tpr_c, label=f"{m} (AUC={auc_v:.4f})", color=palette[m], linewidth=2.0)
        prec_c, rec_c, ap_v = pr_data[m]
        ax_pr.plot(rec_c, prec_c, label=f"{m} (AP={ap_v:.4f})", color=palette[m], linewidth=2.0)

    ax_roc.plot([0, 1], [0, 1], "k--", alpha=0.4, linewidth=1.0)
    ax_roc.set_title("ROC Curves (Test Set)", fontweight="bold")
    ax_roc.set_xlabel("False Positive Rate")
    ax_roc.set_ylabel("True Positive Rate")
    ax_roc.legend(loc="lower right", fontsize=8.5, frameon=True)

    ax_pr.set_title("Precision-Recall Curves (Test Set)", fontweight="bold")
    ax_pr.set_xlabel("Recall (TPR)")
    ax_pr.set_ylabel("Precision")
    ax_pr.legend(loc="lower left", fontsize=8.5, frameon=True)

    for idx, m in enumerate(order):
        ax_cm = fig.add_subplot(gs[1, idx])
        cm = cm_data[m]
        cm_pct = cm / cm.sum(axis=1, keepdims=True) * 100.0
        annot = np.array(
            [[f"{cm[r, c]:,}\n({cm_pct[r, c]:.2f}%)" for c in range(2)] for r in range(2)]
        )
        sns.heatmap(
            cm_pct,
            annot=annot,
            fmt="",
            cmap="Blues",
            cbar=False,
            xticklabels=["Pred Normal", "Pred Attack"],
            yticklabels=["True Normal", "True Attack"] if idx == 0 else ["", ""],
            ax=ax_cm,
            vmin=0,
            vmax=100,
            annot_kws={"size": 8.5},
        )
        ax_cm.set_title(m, fontweight="bold", color=palette[m])

    fig.savefig(out_dir / "fig3_exp02_roc_pr_and_cm.png", dpi=300, bbox_inches="tight")
    plt.close(fig)

    # --- Figure 4: Training Dynamics (1D-CNN Epochs & GBDT Rounds) + LightGBM Feature Importance ---
    fig, axes = plt.subplots(1, 3, figsize=(15.5, 4.7))

    # Panel A: 1D-CNN Epoch Loss & Val Macro-F1
    ax0 = axes[0]
    ax0.plot(cnn_epochs_df["epoch"], cnn_epochs_df["train_loss"], "o-", color="#be123c", label="Train Loss", linewidth=1.8, markersize=4)
    ax0.plot(cnn_epochs_df["epoch"], cnn_epochs_df["val_loss"], "s--", color="#fb7185", label="Val Loss", linewidth=1.8, markersize=4)
    ax0.set_xlabel("Epoch")
    ax0.set_ylabel("Weighted Cross-Entropy Loss", color="#be123c")
    ax0.set_title("Compact 1D-CNN Training Dynamics", fontweight="bold")
    ax0_r = ax0.twinx()
    ax0_r.plot(cnn_epochs_df["epoch"], cnn_epochs_df["val_macro_f1"], "^-", color="#1d4ed8", label="Val Macro-F1", linewidth=1.8, markersize=4)
    ax0_r.set_ylabel("Validation Macro-F1", color="#1d4ed8")
    ax0_r.set_ylim(0.45, 1.03)
    lines1, labels1 = ax0.get_legend_handles_labels()
    lines2, labels2 = ax0_r.get_legend_handles_labels()
    ax0.legend(lines1 + lines2, labels1 + labels2, loc="lower right", fontsize=8, frameon=True, framealpha=0.95)

    # Panel B: LightGBM vs XGBoost Validation LogLoss over Boosting Rounds
    for m_name, col_c in [("LightGBM", "#1d4ed8"), ("XGBoost", "#0f766e")]:
        sub = boost_df[boost_df["model"] == m_name]
        axes[1].plot(sub["iteration"], sub["val_logloss"], color=col_c, label=f"{m_name} Val LogLoss", linewidth=2.0)
        axes[1].plot(sub["iteration"], sub["train_logloss"], color=col_c, linestyle=":", alpha=0.65, label=f"{m_name} Train LogLoss", linewidth=1.4)
    axes[1].set_title("GBDT Convergence (Boosting Iterations)", fontweight="bold")
    axes[1].set_xlabel("Boosting Iteration")
    axes[1].set_ylabel("Binary Log-Loss")
    axes[1].legend(loc="upper right", fontsize=8, frameon=True)

    # Panel C: LightGBM OpenFlow-Native Feature Importance (Normalized Gain %)
    top_f = feat_imp_df.sort_values("gain_pct", ascending=True)
    axes[2].barh(top_f["feature"], top_f["gain_pct"], color="#1d4ed8", edgecolor="#1e293b", linewidth=0.6)
    axes[2].set_title("LightGBM OpenFlow-Native Feature Gain (%)", fontweight="bold")
    axes[2].set_xlabel("Relative Split Gain (%)")
    for idx, val in enumerate(top_f["gain_pct"]):
        axes[2].text(val + 0.5, idx, f"{val:.1f}%", va="center", fontsize=8)
    axes[2].set_xlim(0, top_f["gain_pct"].max() * 1.18)

    plt.tight_layout()
    fig.savefig(out_dir / "fig4_exp02_training_and_features.png", dpi=300, bbox_inches="tight")
    plt.close(fig)

    # --- Figure 5: Per-Attack-Category Recall Heatmap across Competitors ---
    fig, ax = plt.subplots(figsize=(8.8, 4.0))
    piv = per_attack_df.pivot(index="model", columns="attack_class", values="recall").reindex(order) * 100.0
    sns.heatmap(
        piv,
        annot=True,
        fmt=".2f",
        cmap="YlGn",
        vmin=70,
        vmax=100,
        linewidths=0.6,
        ax=ax,
        cbar_kws={"label": "Detection Recall (%)"},
    )
    ax.set_title("Per-Attack-Class Detection Recall (%) on Held-Out InSDN Test Set", fontweight="bold")
    ax.set_ylabel("")
    ax.set_xlabel("OpenFlow-Visible Attack Family (DPI Web-Attack & U2R Excluded)")
    plt.tight_layout()
    fig.savefig(out_dir / "fig5_exp02_per_attack_recall.png", dpi=300, bbox_inches="tight")
    plt.close(fig)


def main():
    root = Path(os.path.expanduser("~/sdn_work"))
    cfg_path = root / "configs" / "exp02_ids_benchmark.yaml"
    data_dir = root / "data" / "insdn"
    out_dir = root / "results" / "exp02"
    out_dir.mkdir(parents=True, exist_ok=True)

    with open(cfg_path, "r") as f:
        cfg = yaml.safe_load(f)

    seed = int(cfg["seed"])
    set_seeds(seed)
    print(f"=== Running {cfg['experiment_id']}: {cfg['title']} (seed={seed}) ===", flush=True)

    # 1. Load & audit authentic InSDN data
    work, features, audit = load_and_audit_insdn(data_dir, cfg)
    print(
        f"Loaded clean InSDN: {audit['clean_total_rows']:,} rows "
        f"(raw={audit['raw_total_rows']:,}, dpi_dropped={audit['dpi_rows_dropped']}, "
        f"nan_inf_dropped={audit['nan_inf_rows_dropped']}, dup_dropped={audit['exact_duplicate_rows_dropped']})",
        flush=True,
    )

    # 2. Leak-free stratified 70 / 15 / 15 split (stratified on exact attack class!)
    X_all = work[features].to_numpy(dtype=np.float32)
    y_all = work["y"].to_numpy(dtype=np.int64)
    lbl_all = work["Label_Clean"].to_numpy()

    idx_all = np.arange(len(work))
    idx_train, idx_temp = train_test_split(
        idx_all, test_size=0.30, stratify=lbl_all, random_state=seed
    )
    idx_val, idx_test = train_test_split(
        idx_temp, test_size=0.50, stratify=lbl_all[idx_temp], random_state=seed
    )

    X_train, y_train = X_all[idx_train], y_all[idx_train]
    X_val, y_val = X_all[idx_val], y_all[idx_val]
    X_test, y_test = X_all[idx_test], y_all[idx_test]
    lbl_test = lbl_all[idx_test]

    audit["split_sizes"] = {
        "train": int(len(idx_train)),
        "val": int(len(idx_val)),
        "test": int(len(idx_test)),
    }
    audit["test_attack_class_counts"] = {
        str(k): int(v) for k, v in pd.Series(lbl_test).value_counts().items()
    }
    audit["runtime_env"] = {
        "python": platform.python_version(),
        "os": platform.platform(),
        "cpu_count": os.cpu_count(),
        "lightgbm": lgb.__version__,
        "xgboost": xgb.__version__,
        "torch": torch.__version__,
    }

    with open(out_dir / "data_audit.json", "w") as f:
        json.dump(audit, f, indent=2)

    # Fit StandardScaler strictly on TRAIN split only (zero validation/test leakage)
    scaler = StandardScaler()
    X_train_s = scaler.fit_transform(X_train)
    X_val_s = scaler.transform(X_val)
    X_test_s = scaler.transform(X_test)

    # Balanced sample weights for XGBoost (exact match with class_weight="balanced")
    n_neg = int((y_train == 0).sum())
    n_pos = int((y_train == 1).sum())
    scale_pos_weight = n_neg / max(n_pos, 1)

    summary_rows = []
    latency_records = []
    roc_data = {}
    pr_data = {}
    cm_data = {}
    per_attack_rows = []
    boost_rows = []

    lat_cfg = cfg["latency_benchmark"]
    n_warm = int(lat_cfg["warmup_calls"])
    n_timed = int(lat_cfg["timed_single_flow_calls"])
    X_lat = X_test[: min(2000, len(X_test))]
    X_lat_s = X_test_s[: min(2000, len(X_test_s))]

    # ---------------- MODEL 1: LightGBM ----------------
    print("\n--- [1/4] Training LightGBM ---", flush=True)
    lgb_cfg = cfg["models"]["lightgbm"]
    lgb_evals = {}
    t0 = time.perf_counter()
    lgb_model = lgb.LGBMClassifier(
        n_estimators=lgb_cfg["n_estimators"],
        max_depth=lgb_cfg["max_depth"],
        num_leaves=lgb_cfg["num_leaves"],
        learning_rate=lgb_cfg["learning_rate"],
        subsample=lgb_cfg["subsample"],
        colsample_bytree=lgb_cfg["colsample_bytree"],
        class_weight=lgb_cfg["class_weight"],
        random_state=seed,
        n_jobs=4,
        verbose=-1,
    )
    lgb_model.fit(
        X_train,
        y_train,
        eval_set=[(X_train, y_train), (X_val, y_val)],
        eval_names=["train", "val"],
        eval_metric="binary_logloss",
        callbacks=[
            lgb.early_stopping(lgb_cfg["early_stopping_rounds"], verbose=False),
            lgb.record_evaluation(lgb_evals),
        ],
    )
    lgb_train_s = time.perf_counter() - t0
    lgb_probs = lgb_model.predict_proba(X_test)[:, 1]
    lgb_m = compute_metrics(y_test, lgb_probs)

    for it, (tr_l, va_l) in enumerate(
        zip(lgb_evals["train"]["binary_logloss"], lgb_evals["val"]["binary_logloss"]), start=1
    ):
        boost_rows.append({"model": "LightGBM", "iteration": it, "train_logloss": tr_l, "val_logloss": va_l})

    # Live single-flow CPU latency (single-thread Booster.predict — real Ryu production call!)
    lgb_booster = lgb_model.booster_
    lgb_lat, lgb_times = benchmark_single_flow_latency(
        lambda row: lgb_booster.predict(row, num_threads=1), X_lat, n_warm, n_timed
    )
    print(f"  LightGBM Test Macro-F1={lgb_m['macro_f1']:.4f} | TPR={lgb_m['recall_tpr']:.4f} | FPR={lgb_m['fpr']:.4f} | p50={lgb_lat['p50_ms']:.4f} ms", flush=True)

    # Save frozen Stage-1 LightGBM bundle
    with open(out_dir / "frozen_lightgbm_stage1.pkl", "wb") as f:
        pickle.dump({"model": lgb_model, "features": features, "seed": seed}, f)

    gains = lgb_booster.feature_importance(importance_type="gain")
    feat_imp_df = pd.DataFrame(
        {"feature": features, "gain": gains, "gain_pct": 100.0 * gains / max(gains.sum(), 1e-9)}
    ).sort_values("gain_pct", ascending=False)
    feat_imp_df.to_csv(out_dir / "lgbm_feature_importance.csv", index=False)

    # ---------------- MODEL 2: XGBoost ----------------
    print("\n--- [2/4] Training XGBoost ---", flush=True)
    xgb_cfg = cfg["models"]["xgboost"]
    t0 = time.perf_counter()
    xgb_model = xgb.XGBClassifier(
        n_estimators=xgb_cfg["n_estimators"],
        max_depth=xgb_cfg["max_depth"],
        learning_rate=xgb_cfg["learning_rate"],
        subsample=xgb_cfg["subsample"],
        colsample_bytree=xgb_cfg["colsample_bytree"],
        tree_method=xgb_cfg["tree_method"],
        scale_pos_weight=scale_pos_weight,
        eval_metric="logloss",
        early_stopping_rounds=xgb_cfg["early_stopping_rounds"],
        random_state=seed,
        n_jobs=4,
    )
    xgb_model.fit(X_train, y_train, eval_set=[(X_train, y_train), (X_val, y_val)], verbose=False)
    xgb_train_s = time.perf_counter() - t0
    xgb_probs = xgb_model.predict_proba(X_test)[:, 1]
    xgb_m = compute_metrics(y_test, xgb_probs)

    xgb_evals = xgb_model.evals_result()
    for it, (tr_l, va_l) in enumerate(
        zip(xgb_evals["validation_0"]["logloss"], xgb_evals["validation_1"]["logloss"]), start=1
    ):
        boost_rows.append({"model": "XGBoost", "iteration": it, "train_logloss": tr_l, "val_logloss": va_l})

    xgb_model.set_params(n_jobs=1)
    xgb_booster = xgb_model.get_booster()
    xgb_booster.set_param({"nthread": 1})
    xgb_lat, xgb_times = benchmark_single_flow_latency(
        lambda row: xgb_booster.inplace_predict(row), X_lat, n_warm, n_timed
    )
    print(f"  XGBoost  Test Macro-F1={xgb_m['macro_f1']:.4f} | TPR={xgb_m['recall_tpr']:.4f} | FPR={xgb_m['fpr']:.4f} | p50={xgb_lat['p50_ms']:.4f} ms", flush=True)

    # ---------------- MODEL 3: Random Forest ----------------
    print("\n--- [3/4] Training Random Forest ---", flush=True)
    rf_cfg = cfg["models"]["random_forest"]
    t0 = time.perf_counter()
    rf_model = RandomForestClassifier(
        n_estimators=rf_cfg["n_estimators"],
        max_depth=rf_cfg["max_depth"],
        min_samples_leaf=rf_cfg["min_samples_leaf"],
        class_weight=rf_cfg["class_weight"],
        random_state=seed,
        n_jobs=4,
    )
    rf_model.fit(X_train, y_train)
    rf_train_s = time.perf_counter() - t0
    rf_probs = rf_model.predict_proba(X_test)[:, 1]
    rf_m = compute_metrics(y_test, rf_probs)

    rf_model.set_params(n_jobs=1)
    rf_lat, rf_times = benchmark_single_flow_latency(
        lambda row: rf_model.predict_proba(row), X_lat, n_warm, n_timed
    )
    print(f"  RF       Test Macro-F1={rf_m['macro_f1']:.4f} | TPR={rf_m['recall_tpr']:.4f} | FPR={rf_m['fpr']:.4f} | p50={rf_lat['p50_ms']:.4f} ms", flush=True)

    # ---------------- MODEL 4: Compact 1D-CNN (PyTorch CPU) ----------------
    print("\n--- [4/4] Training Compact 1D-CNN (PyTorch CPU) ---", flush=True)
    cnn_cfg = cfg["models"]["compact_1d_cnn"]
    cnn_model, cnn_epochs_df, cnn_train_s = train_compact_cnn(
        X_train_s, y_train, X_val_s, y_val, cnn_cfg, seed
    )
    cnn_epochs_df.to_csv(out_dir / "cnn_epoch_log.csv", index=False)

    with torch.no_grad():
        cnn_probs = torch.softmax(cnn_model(torch.tensor(X_test_s, dtype=torch.float32)), dim=1)[:, 1].numpy()
    cnn_m = compute_metrics(y_test, cnn_probs)

    torch.set_num_threads(1)
    def cnn_single_predict(row_scaled):
        with torch.no_grad():
            return cnn_model(torch.from_numpy(row_scaled))

    cnn_lat, cnn_times = benchmark_single_flow_latency(cnn_single_predict, X_lat_s, n_warm, n_timed)
    print(f"  1D-CNN   Test Macro-F1={cnn_m['macro_f1']:.4f} | TPR={cnn_m['recall_tpr']:.4f} | FPR={cnn_m['fpr']:.4f} | p50={cnn_lat['p50_ms']:.4f} ms", flush=True)

    # ---------------- 5-Fold Stratified CV Stability Check (Tree Competitors on Train Pool) ----------------
    print("\n--- Running 5-Fold Stratified CV Stability Check (LightGBM, XGBoost, RF) ---", flush=True)
    skf = StratifiedKFold(n_splits=int(cfg["dataset"]["cv_folds"]), shuffle=True, random_state=seed)
    cv_rows = []
    for fold, (f_tr, f_va) in enumerate(skf.split(X_train, y_train), start=1):
        X_ftr, y_ftr = X_train[f_tr], y_train[f_tr]
        X_fva, y_fva = X_train[f_va], y_train[f_va]
        f_spw = int((y_ftr == 0).sum()) / max(int((y_ftr == 1).sum()), 1)

        m_lgb = lgb.LGBMClassifier(
            n_estimators=lgb_cfg["n_estimators"], max_depth=lgb_cfg["max_depth"],
            num_leaves=lgb_cfg["num_leaves"], learning_rate=lgb_cfg["learning_rate"],
            subsample=lgb_cfg["subsample"], colsample_bytree=lgb_cfg["colsample_bytree"],
            class_weight=lgb_cfg["class_weight"], random_state=seed + fold, n_jobs=4, verbose=-1
        )
        m_lgb.fit(X_ftr, y_ftr)
        p_lgb = m_lgb.predict_proba(X_fva)[:, 1]
        cv_rows.append({"model": "LightGBM", "fold": fold, **compute_metrics(y_fva, p_lgb)})

        m_xgb = xgb.XGBClassifier(
            n_estimators=xgb_cfg["n_estimators"], max_depth=xgb_cfg["max_depth"],
            learning_rate=xgb_cfg["learning_rate"], subsample=xgb_cfg["subsample"],
            colsample_bytree=xgb_cfg["colsample_bytree"], tree_method="hist",
            scale_pos_weight=f_spw, eval_metric="logloss", random_state=seed + fold, n_jobs=4
        )
        m_xgb.fit(X_ftr, y_ftr, verbose=False)
        p_xgb = m_xgb.predict_proba(X_fva)[:, 1]
        cv_rows.append({"model": "XGBoost", "fold": fold, **compute_metrics(y_fva, p_xgb)})

        m_rf = RandomForestClassifier(
            n_estimators=rf_cfg["n_estimators"], max_depth=rf_cfg["max_depth"],
            min_samples_leaf=rf_cfg["min_samples_leaf"], class_weight=rf_cfg["class_weight"],
            random_state=seed + fold, n_jobs=4
        )
        m_rf.fit(X_ftr, y_ftr)
        p_rf = m_rf.predict_proba(X_fva)[:, 1]
        cv_rows.append({"model": "Random Forest", "fold": fold, **compute_metrics(y_fva, p_rf)})
        print(f"  Fold {fold}/5 complete", flush=True)

    cv_df = pd.DataFrame(cv_rows)
    cv_df.to_csv(out_dir / "cv_5fold_results.csv", index=False)
    cv_agg = cv_df.groupby("model")[["macro_f1", "recall_tpr", "fpr", "roc_auc"]].agg(["mean", "std"])
    cv_agg.to_csv(out_dir / "cv_5fold_summary.csv")

    # ---------------- Aggregate Results, ROC/PR/CM, Per-Attack Recall ----------------
    model_pack = [
        ("LightGBM", lgb_probs, lgb_m, lgb_lat, lgb_times, lgb_train_s, int(lgb_model.best_iteration_ or lgb_cfg["n_estimators"])),
        ("XGBoost", xgb_probs, xgb_m, xgb_lat, xgb_times, xgb_train_s, int(xgb_model.best_iteration + 1 if hasattr(xgb_model, "best_iteration") else xgb_cfg["n_estimators"])),
        ("Random Forest", rf_probs, rf_m, rf_lat, rf_times, rf_train_s, int(rf_cfg["n_estimators"])),
        ("Compact 1D-CNN", cnn_probs, cnn_m, cnn_lat, cnn_times, cnn_train_s, int(len(cnn_epochs_df))),
    ]

    attack_classes = sorted([c for c in np.unique(lbl_test) if c != "Normal"])
    for m_name, probs, metrics, lat, times, tr_s, iters in model_pack:
        summary_rows.append(
            {
                "model": m_name,
                "train_time_s": tr_s,
                "effective_iters_or_epochs": iters,
                **metrics,
                **lat,
            }
        )
        for t_val in times:
            latency_records.append({"model": m_name, "latency_ms": float(t_val)})

        fpr_c, tpr_c, _ = roc_curve(y_test, probs)
        prec_c, rec_c, _ = precision_recall_curve(y_test, probs)
        roc_data[m_name] = (fpr_c, tpr_c, metrics["roc_auc"])
        pr_data[m_name] = (prec_c, rec_c, metrics["pr_auc"])
        cm_data[m_name] = confusion_matrix(y_test, (probs >= 0.5).astype(int))

        preds = (probs >= 0.5).astype(int)
        for ac in attack_classes:
            mask = lbl_test == ac
            per_attack_rows.append(
                {
                    "model": m_name,
                    "attack_class": ac,
                    "support": int(mask.sum()),
                    "detected": int(preds[mask].sum()),
                    "recall": float(preds[mask].mean()),
                }
            )

    summary_df = pd.DataFrame(summary_rows)
    summary_df.to_csv(out_dir / "test_benchmark_summary.csv", index=False)

    latency_df = pd.DataFrame(latency_records)
    latency_df.to_csv(out_dir / "latency_samples.csv", index=False)

    boost_df = pd.DataFrame(boost_rows)
    boost_df.to_csv(out_dir / "boosting_curves.csv", index=False)

    per_attack_df = pd.DataFrame(per_attack_rows)
    per_attack_df.to_csv(out_dir / "per_attack_recall.csv", index=False)

    # ---------------- Generate All 5 High-DPI Figures ----------------
    print("\n--- Generating 300-DPI Publication Figures ---", flush=True)
    generate_figures(
        out_dir=out_dir,
        summary_df=summary_df,
        latency_df=latency_df,
        roc_data=roc_data,
        pr_data=pr_data,
        cm_data=cm_data,
        cnn_epochs_df=cnn_epochs_df,
        boost_df=boost_df,
        feat_imp_df=feat_imp_df,
        per_attack_df=per_attack_df,
        sdn_budget_ms=float(lat_cfg["sdn_budget_ms"]),
    )

    print("\n=== EXP-02 COMPLETE — HELD-OUT TEST SUMMARY ===", flush=True)
    cols_show = ["model", "macro_f1", "recall_tpr", "fpr", "roc_auc", "pr_auc", "p50_ms", "p95_ms", "train_time_s"]
    print(summary_df[cols_show].to_string(index=False), flush=True)
    print("\n=== 5-FOLD CV SUMMARY (MEAN ± STD) ===", flush=True)
    print(cv_agg.to_string(), flush=True)
    print("\n=== PER-ATTACK RECALL (TEST SET) ===", flush=True)
    print(per_attack_df.pivot(index="model", columns="attack_class", values="recall").to_string(), flush=True)


if __name__ == "__main__":
    main()
