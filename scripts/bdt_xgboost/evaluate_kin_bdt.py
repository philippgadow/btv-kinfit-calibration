#!/usr/bin/env python
"""
Evaluate performance of pre-trained XGBoost BDT models on jet-level test data,
using the complementary event hash split relative to training (to avoid
overtraining bias).

Supports both single-model and K-fold model averaging (auto-detected from
the presence of *_fold*.json files alongside the main model).

Produces:
  - Per-category and inclusive ROC AUC, accuracy, confusion matrix
  - Overtraining check: train-split vs test-split ROC overlay
  - BDT response distributions (signal vs background, train vs test)
  - Feature importance plot (averaged over all models)
  - JSON summary of all metrics

Usage:
  python evaluate_kin_bdt.py <input> --model_base output/bdt --campaign Summer22
"""

import os
import glob
import argparse
import json

import uproot
import numpy as np
import pandas as pd
import xgboost as xgb
from sklearn.metrics import (
    roc_auc_score,
    accuracy_score,
    confusion_matrix,
    roc_curve,
    auc,
)
import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt

from rich.progress import Progress, SpinnerColumn, TextColumn, TimeElapsedColumn
from rich.console import Console

console = Console()

# ── Features (must match training) ──────────────────────────────────────────
FEATURES = [
    "close_mlj", "close_dphi", "close_deta",
    "close_lj2ll_dphi", "close_lj2ll_deta",
    "far_mlj", "far_dphi", "far_deta",
    "far_lj2ll_dphi", "far_lj2ll_deta",
    "j2ll_dphi", "j2ll_deta",
]

# Per-jet branches (stored as fixed-size arrays, e.g. double[7])
JET_BRANCHES = FEATURES + ["jetrank", "bdt_event_hash", "ttbar_chan", "flavour"]
# Per-event scalar branches (broadcast to each jet)
EVENT_BRANCHES = ["weight"]
REQUIRED_BRANCHES = JET_BRANCHES + EVENT_BRANCHES


# ── Data loading ────────────────────────────────────────────────────────────
def load_data(input_path, tree_name="Events", max_files=None):
    """
    Load ROOT files into a single pandas DataFrame with one row per jet.

    The input files store per-jet quantities as fixed-size arrays of shape
    (N_events, max_jets), NaN-padded for events with fewer jets.  Scalar
    per-event branches (e.g. weight) are broadcast to each jet.
    """
    if os.path.isdir(input_path):
        file_list = sorted(
            f for f in glob.glob(os.path.join(input_path, "*.root"))
            if not f.endswith("_None.root")  # skip hadd'd files
        )
    elif os.path.isfile(input_path):
        file_list = [input_path]
    else:
        raise RuntimeError(f"No ROOT files found at: {input_path}")
    total = len(file_list)
    if max_files is not None:
        file_list = file_list[:max_files]
    if not file_list:
        raise RuntimeError(f"No ROOT files found at: {input_path}")
    console.print(f"[bold]Found {total} ROOT files, loading {len(file_list)}[/bold]")

    all_dfs = []
    skipped_files = 0
    for fpath in file_list:
        try:
            with uproot.open(fpath) as f:
                # Skip empty or corrupted files that do not contain the tree.
                if tree_name not in f:
                    console.print(
                        f"[yellow]Skipping empty/corrupted file: {fpath}[/yellow]"
                    )
                    skipped_files += 1
                    continue

                tree = f[tree_name]
                data = {}
                for name in REQUIRED_BRANCHES:
                    data[name] = tree[name].array(library="np")

                # Determine layout from a per-jet branch
                sample = data[JET_BRANCHES[0]]
                if sample.ndim == 2:
                    n_events, max_jets = sample.shape
                else:
                    all_dfs.append(pd.DataFrame(data))
                    continue

                flat = {}
                for name in JET_BRANCHES:
                    arr = data[name]
                    if arr.ndim == 2:
                        flat[name] = arr.reshape(-1)
                    else:
                        flat[name] = np.repeat(arr, max_jets)

                for name in EVENT_BRANCHES:
                    arr = data[name]
                    if arr.ndim == 1:
                        flat[name] = np.repeat(arr, max_jets)
                    else:
                        flat[name] = arr.reshape(-1)

                df_file = pd.DataFrame(flat)
                df_file = df_file.dropna(subset=JET_BRANCHES[:1])
                all_dfs.append(df_file)
        except (uproot.exceptions.KeyInFileError, OSError, EOFError) as e:
            console.print(f"[yellow]Skipping corrupted file {fpath}: {e}[/yellow]")
            skipped_files += 1
            continue

    if skipped_files > 0:
        console.print(
            f"[yellow]Skipped {skipped_files} empty/corrupted files[/yellow]"
        )

    if not all_dfs:
        raise RuntimeError(
            f"No valid jets found in any ROOT files at: {input_path}"
        )

    df = pd.concat(all_dfs, ignore_index=True)
    df = df.dropna(subset=["flavour"])

    if df.empty:
        raise RuntimeError(
            f"All jets were filtered out (no valid flavour) from: {input_path}"
        )

    console.print(f"Loaded {len(df):,} jets ({len(FEATURES)} features)")
    return df


def apply_selection(df, jet_rank, split_value):
    """Apply jet-rank and split cuts, return selected DataFrame with labels."""
    if jet_rank in (0, 1):
        rank_mask = df["jetrank"] == jet_rank
    else:
        rank_mask = df["jetrank"] >= 2

    split_mask = df["bdt_event_hash"].astype(np.uint64) % 2 == split_value
    quality_mask = (df["weight"] > 0) & (np.abs(df["ttbar_chan"]) == 143)
    mask = rank_mask & split_mask & quality_mask
    sel = df.loc[mask].copy()
    sel["label"] = (np.abs(sel["flavour"]) == 5).astype(int)
    return sel


# ── Inference ───────────────────────────────────────────────────────────────
def _find_fold_models(model_path):
    """Find K-fold model files alongside the main model."""
    base = model_path.replace(".json", "_fold")
    fold_models = sorted(glob.glob(base + "*.json"))
    return fold_models


def run_inference(df_sel, model_path):
    """
    Run XGBoost inference on the selected jets.

    If K-fold model files (*_fold*.json) are found alongside the main model,
    predictions are averaged over all fold models for lower variance.
    Otherwise, the single model is used.
    """
    if len(df_sel) == 0:
        return None, None

    X = df_sel[FEATURES].values
    dmatrix = xgb.DMatrix(X, feature_names=FEATURES)
    true = df_sel["label"].values

    # Check for K-fold models
    fold_models = _find_fold_models(model_path)
    if fold_models:
        # Average predictions across all fold models
        preds_sum = np.zeros(len(X))
        for fold_path in fold_models:
            bst = xgb.Booster()
            bst.load_model(fold_path)
            preds_sum += bst.predict(dmatrix)
        preds = preds_sum / len(fold_models)
        console.print(
            f"    Averaged predictions from {len(fold_models)} fold models"
        )
    else:
        # Single model
        bst = xgb.Booster()
        bst.load_model(model_path)
        preds = bst.predict(dmatrix)

    return preds, true


# ── Evaluation ──────────────────────────────────────────────────────────────
def evaluate_all(df, model_base, campaign, plot_dir):
    """Evaluate all jet-rank × split combinations and produce plots."""
    results = {}
    details = {}

    categories = {0: "leading", 1: "subleading", 2: "others"}

    with Progress(
        SpinnerColumn(),
        TextColumn("[progress.description]{task.description}"),
        TimeElapsedColumn(),
    ) as progress:
        task = progress.add_task("Evaluating", total=14)

        for jet_rank, cat_name in categories.items():
            for split in [0, 1]:
                model_path = os.path.join(
                    model_base, campaign, f"bdt_{cat_name}_split{split}.json"
                )
                if not os.path.exists(model_path):
                    console.print(
                        f"[yellow]Model not found: {model_path} — skipping[/yellow]"
                    )
                    progress.advance(task, 2)
                    continue

                # Test on complementary split (avoids overtraining bias)
                test_split = 1 - split
                df_test = apply_selection(df, jet_rank, test_split)
                preds_test, true_test = run_inference(df_test, model_path)

                # Also evaluate on the training split (for overtraining check)
                df_train = apply_selection(df, jet_rank, split)
                preds_train, true_train = run_inference(df_train, model_path)

                if preds_test is not None and len(preds_test) > 0:
                    auc_test = roc_auc_score(true_test, preds_test)
                    acc_test = accuracy_score(
                        true_test, (preds_test > 0.5).astype(int)
                    )
                    cm_test = confusion_matrix(
                        true_test, (preds_test > 0.5).astype(int)
                    )

                    auc_train = (
                        roc_auc_score(true_train, preds_train)
                        if preds_train is not None
                        else -1
                    )

                    key = f"{cat_name}_split{split}"
                    results[key] = {
                        "roc_auc_test": float(auc_test),
                        "roc_auc_train": float(auc_train),
                        "accuracy_test": float(acc_test),
                        "confusion_matrix": cm_test.tolist(),
                    }
                    details[key] = {
                        "preds_test": preds_test,
                        "true_test": true_test,
                        "preds_train": preds_train,
                        "true_train": true_train,
                    }

                    console.print(
                        f"  [cyan]{cat_name} split{split}[/cyan]  "
                        f"test AUC={auc_test:.4f}  train AUC={auc_train:.4f}  "
                        f"acc={acc_test:.4f}"
                    )

                progress.advance(task, 2)

        # Inclusive: concatenate predictions from all categories per split
        for split in [0, 1]:
            preds_all_test, true_all_test = [], []
            preds_all_train, true_all_train = [], []
            for cat_name in categories.values():
                key = f"{cat_name}_split{split}"
                if key in details:
                    preds_all_test.append(details[key]["preds_test"])
                    true_all_test.append(details[key]["true_test"])
                    if details[key]["preds_train"] is not None:
                        preds_all_train.append(details[key]["preds_train"])
                        true_all_train.append(details[key]["true_train"])

            if preds_all_test:
                preds_inc_test = np.concatenate(preds_all_test)
                true_inc_test = np.concatenate(true_all_test)
                auc_inc = roc_auc_score(true_inc_test, preds_inc_test)
                acc_inc = accuracy_score(
                    true_inc_test, (preds_inc_test > 0.5).astype(int)
                )
                cm_inc = confusion_matrix(
                    true_inc_test, (preds_inc_test > 0.5).astype(int)
                )

                preds_inc_train = (
                    np.concatenate(preds_all_train) if preds_all_train else None
                )
                true_inc_train = (
                    np.concatenate(true_all_train) if preds_all_train else None
                )
                auc_inc_train = (
                    roc_auc_score(true_inc_train, preds_inc_train)
                    if preds_inc_train is not None
                    else -1
                )

                key = f"inclusive_split{split}"
                results[key] = {
                    "roc_auc_test": float(auc_inc),
                    "roc_auc_train": float(auc_inc_train),
                    "accuracy_test": float(acc_inc),
                    "confusion_matrix": cm_inc.tolist(),
                }
                details[key] = {
                    "preds_test": preds_inc_test,
                    "true_test": true_inc_test,
                    "preds_train": preds_inc_train,
                    "true_train": true_inc_train,
                }
                console.print(
                    f"  [cyan]inclusive split{split}[/cyan]  "
                    f"test AUC={auc_inc:.4f}  train AUC={auc_inc_train:.4f}  "
                    f"acc={acc_inc:.4f}"
                )
            progress.advance(task)

    return results, details


# ── Plotting ────────────────────────────────────────────────────────────────
def plot_roc_and_confusion(key, data, metrics, plot_dir):
    """ROC curve (with overtraining overlay) + confusion matrix."""
    fig, axes = plt.subplots(1, 2, figsize=(14, 5))

    # ─ ROC curves ─
    ax = axes[0]
    fpr_test, tpr_test, _ = roc_curve(data["true_test"], data["preds_test"])
    auc_test = auc(fpr_test, tpr_test)
    ax.plot(fpr_test, tpr_test, label=f"Test (AUC = {auc_test:.4f})", lw=2)

    if data["preds_train"] is not None:
        fpr_train, tpr_train, _ = roc_curve(
            data["true_train"], data["preds_train"]
        )
        auc_train = auc(fpr_train, tpr_train)
        ax.plot(
            fpr_train,
            tpr_train,
            label=f"Train (AUC = {auc_train:.4f})",
            lw=2,
            linestyle="--",
            alpha=0.7,
        )

    ax.plot([0, 1], [0, 1], "k--", lw=1, alpha=0.5, label="Chance")
    ax.set_xlabel("False Positive Rate")
    ax.set_ylabel("True Positive Rate")
    ax.set_title(f"ROC: {key}")
    ax.legend(loc="lower right")
    ax.grid(True, alpha=0.3)

    # ─ Confusion matrix ─
    ax = axes[1]
    cm = confusion_matrix(
        data["true_test"], (data["preds_test"] > 0.5).astype(int)
    )
    im = ax.imshow(cm, interpolation="nearest", cmap=plt.cm.Blues)
    fig.colorbar(im, ax=ax)
    classes = ["Background", "Signal"]
    ax.set_xticks([0, 1])
    ax.set_yticks([0, 1])
    ax.set_xticklabels(classes)
    ax.set_yticklabels(classes)
    ax.set_xlabel("Predicted")
    ax.set_ylabel("True")
    ax.set_title("Confusion Matrix (test)")
    thresh = cm.max() / 2.0
    for i in range(2):
        for j in range(2):
            ax.text(
                j,
                i,
                f"{cm[i, j]:,}",
                ha="center",
                va="center",
                color="white" if cm[i, j] > thresh else "black",
            )

    plt.tight_layout()
    path = os.path.join(plot_dir, f"{key}.png")
    plt.savefig(path, dpi=150)
    plt.close(fig)
    console.print(f"  Saved plot → [green]{path}[/green]")


def plot_feature_importance(model_base, campaign, plot_dir):
    """Plot feature importance averaged over all models (including folds)."""
    importance_sum = {}
    n_models = 0
    for cat in ["leading", "subleading", "others"]:
        for split in [0, 1]:
            # Collect the main model + any fold models
            main_path = os.path.join(
                model_base, campaign, f"bdt_{cat}_split{split}.json"
            )
            paths = [main_path] + _find_fold_models(main_path)
            for path in paths:
                if not os.path.exists(path):
                    continue
                bst = xgb.Booster()
                bst.load_model(path)
                imp = bst.get_score(importance_type="gain")
                for feat, val in imp.items():
                    importance_sum[feat] = importance_sum.get(feat, 0.0) + val
                n_models += 1

    if n_models == 0:
        return
    importance_avg = {k: v / n_models for k, v in importance_sum.items()}
    sorted_feats = sorted(importance_avg.items(), key=lambda x: x[1], reverse=True)
    names, values = zip(*sorted_feats)

    fig, ax = plt.subplots(figsize=(8, max(5, len(names) * 0.3)))
    y_pos = np.arange(len(names))
    ax.barh(y_pos, values, align="center", color="#2196F3")
    ax.set_yticks(y_pos)
    ax.set_yticklabels(names)
    ax.invert_yaxis()
    ax.set_xlabel("Average Gain")
    ax.set_title(f"Feature Importance ({campaign})")

    plt.tight_layout()
    path = os.path.join(plot_dir, "feature_importance.png")
    plt.savefig(path, dpi=150)
    plt.close(fig)
    console.print(f"  Saved feature importance → [green]{path}[/green]")


def plot_bdt_response(key, data, plot_dir):
    """Signal vs background BDT output distributions (overtraining check)."""
    fig, ax = plt.subplots(figsize=(7, 5))
    bins = np.linspace(0, 1, 51)

    sig_mask_test = data["true_test"] == 1
    ax.hist(
        data["preds_test"][sig_mask_test],
        bins=bins,
        histtype="step",
        lw=2,
        label="Signal (test)",
        color="blue",
        density=True,
    )
    ax.hist(
        data["preds_test"][~sig_mask_test],
        bins=bins,
        histtype="step",
        lw=2,
        label="Background (test)",
        color="red",
        density=True,
    )

    if data["preds_train"] is not None:
        sig_mask_train = data["true_train"] == 1
        ax.hist(
            data["preds_train"][sig_mask_train],
            bins=bins,
            histtype="stepfilled",
            alpha=0.3,
            label="Signal (train)",
            color="blue",
            density=True,
        )
        ax.hist(
            data["preds_train"][~sig_mask_train],
            bins=bins,
            histtype="stepfilled",
            alpha=0.3,
            label="Background (train)",
            color="red",
            density=True,
        )

    ax.set_xlabel("BDT output")
    ax.set_ylabel("Normalised entries")
    ax.set_title(f"BDT Response: {key}")
    ax.legend()
    ax.grid(True, alpha=0.3)
    plt.tight_layout()
    path = os.path.join(plot_dir, f"{key}_response.png")
    plt.savefig(path, dpi=150)
    plt.close(fig)
    console.print(f"  Saved response → [green]{path}[/green]")


# ── Main ────────────────────────────────────────────────────────────────────
def main():
    parser = argparse.ArgumentParser(
        description="Evaluate XGBoost BDT performance on jet-level test data."
    )
    parser.add_argument(
        "input",
        help="Input ROOT file or directory containing ROOT files",
    )
    parser.add_argument(
        "--model_base",
        required=True,
        help="Base directory for pre-trained models",
    )
    parser.add_argument(
        "--campaign",
        required=True,
        help="Campaign name (e.g. Summer22, Prompt25)",
    )
    parser.add_argument(
        "-o",
        "--output",
        default="evaluation_results.json",
        help="Output JSON file for evaluation metrics",
    )
    parser.add_argument(
        "--plot_dir",
        default="evaluation_plots",
        help="Directory to save evaluation plots",
    )
    parser.add_argument(
        "--max_files",
        type=int,
        default=None,
        help="Limit number of input ROOT files",
    )
    args = parser.parse_args()

    df = load_data(args.input, max_files=args.max_files)

    plot_dir = os.path.join(args.plot_dir, args.campaign)
    os.makedirs(plot_dir, exist_ok=True)

    results, details = evaluate_all(df, args.model_base, args.campaign, plot_dir)

    # Save metrics
    with open(args.output, "w") as f:
        json.dump(results, f, indent=2)
    console.print(f"Saved metrics → [green]{args.output}[/green]")

    # Generate all plots
    console.print("[bold]Generating plots...[/bold]")
    for key, data in details.items():
        plot_roc_and_confusion(key, data, results.get(key, {}), plot_dir)
        plot_bdt_response(key, data, plot_dir)

    plot_feature_importance(args.model_base, args.campaign, plot_dir)
    console.print("[bold green]Evaluation complete.[/bold green]")


if __name__ == "__main__":
    main()
