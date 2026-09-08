#!/usr/bin/env python
"""
Train an XGBoost BDT classifier for kinematic jet-flavour tagging.

Selection:
  - Signal = abs(flavour) == 5  (b + anti-b)
  - Background = abs(flavour) != 5
  - Weight > 0 and |ttbar_chan| == 143
  - Per-jet-rank and even/odd event-hash split

Usage:
  # Default (5-fold CV, best default performance):
  python train_kin_bdt.py <input> --campaign Summer22

  # Optuna tuning (slowest, best possible performance):
  python train_kin_bdt.py <input> --campaign Summer22 --tune --tune_trials 100
"""

import os
import glob
import argparse
import json

import uproot
import numpy as np
import pandas as pd
import xgboost as xgb
from sklearn.model_selection import train_test_split, StratifiedKFold

from rich.progress import Progress, SpinnerColumn, TextColumn, TimeElapsedColumn
from rich.console import Console

console = Console()

# ── Features ────────────────────────────────────────────────────────────────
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
    console.print(
        f"[bold]Found {total} ROOT files, loading {len(file_list)}[/bold]"
    )

    all_dfs = []
    skipped_files = 0
    for fpath in file_list:
        try:
            with uproot.open(fpath) as f:
                # Check if file is empty or tree doesn't exist
                if tree_name not in f:
                    console.print(f"[yellow]Skipping empty/corrupted file: {fpath}[/yellow]")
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
                    # Already flat (one jet per event) — just use as-is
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
                # Drop NaN-padded slots (jet doesn't exist)
                df_file = df_file.dropna(subset=JET_BRANCHES[:1])
                all_dfs.append(df_file)
        except (uproot.exceptions.KeyInFileError, OSError, EOFError) as e:
            console.print(f"[yellow]Skipping corrupted file {fpath}: {e}[/yellow]")
            skipped_files += 1
            continue
    
    if skipped_files > 0:
        console.print(f"[yellow]Skipped {skipped_files} empty/corrupted files[/yellow]")

    if not all_dfs:
        raise RuntimeError(f"No valid jets found in any ROOT files at: {input_path}")
    
    df = pd.concat(all_dfs, ignore_index=True)
    df = df.dropna(subset=["flavour"])
    
    if df.empty:
        raise RuntimeError(f"All jets were filtered out (no valid flavour) from: {input_path}")
    
    console.print(f"Loaded {len(df):,} jets ({len(FEATURES)} features)")
    return df


def select_jets(df, jet_rank, split):
    """Apply jet-rank, event-hash split, and quality cuts ."""
    if jet_rank in (0, 1):
        rank_mask = df["jetrank"] == jet_rank
    else:  # "others": jet_rank >= 2
        rank_mask = df["jetrank"] >= 2

    split_mask = df["bdt_event_hash"].astype(np.uint64) % 2 == split
    quality_mask = (df["weight"] > 0) & (np.abs(df["ttbar_chan"]) == 143)
    mask = rank_mask & split_mask & quality_mask
    sel = df.loc[mask].copy()

    # Signal: abs(flavour) == 5  (b AND anti-b)
    sel["label"] = (np.abs(sel["flavour"]) == 5).astype(int)

    n_sig = sel["label"].sum()
    n_bkg = len(sel) - n_sig
    rank_name = {0: "leading", 1: "subleading"}.get(jet_rank, "others")
    console.print(
        f"  [cyan]{rank_name} split{split}[/cyan]: "
        f"{n_sig:,} signal, {n_bkg:,} background"
    )
    return sel


# ── Hyperparameters ─────────────────────────────────────────────────────────
def default_params():
    """
    Optimised XGBoost parameters.
    """
    return {
        "objective": "binary:logistic",
        "eval_metric": "auc",
        "tree_method": "hist",
        "max_depth": 4,
        "eta": 0.05,
        "min_child_weight": 30,
        "subsample": 0.8,
        "colsample_bytree": 0.8,
        "colsample_bylevel": 0.7,
        "gamma": 0.5,
        "reg_lambda": 1.0,
        "reg_alpha": 0.1,
        "max_delta_step": 1,
        "verbosity": 1,
        "num_boost_round": 5000,
        "seed": 42,
    }


# ── Training  ───────────────────────────────────────────────────────────────
def train_kfold(df_sel, params, output_path, n_folds=5, seed=42):
    """
    Train K models using stratified K-fold cross-validation.

    Saves:
      - K fold models: bdt_<cat>_split<s>_fold<k>.json
      - 1 final model: bdt_<cat>_split<s>.json  (trained on all data
        using the median best iteration from the folds)
      - Metadata: bdt_<cat>_split<s>_kfold_meta.json

    At evaluation time, the K fold models can be averaged for best performance,
    or the single final model can be used for simplicity.
    """
    if df_sel is None or df_sel.empty:
        console.print("[red]ERROR: empty DataFrame — skipping[/red]")
        return None
    
    X = df_sel[FEATURES].values
    y = df_sel["label"].values
    w = df_sel["weight"].values

    n_sig = y.sum()
    n_bkg = len(y) - n_sig
    if n_sig == 0 or n_bkg == 0:
        console.print("[red]WARNING: no signal or no background jets — skipping[/red]")
        return None

    params = dict(params)
    params["scale_pos_weight"] = n_bkg / n_sig
    num_boost_round = params.pop("num_boost_round", 5000)

    skf = StratifiedKFold(n_splits=n_folds, shuffle=True, random_state=seed)

    best_iterations = []
    best_scores = []

    os.makedirs(os.path.dirname(output_path), exist_ok=True)

    for fold, (train_idx, val_idx) in enumerate(skf.split(X, y)):
        dtrain = xgb.DMatrix(
            X[train_idx], label=y[train_idx], weight=w[train_idx],
            feature_names=FEATURES,
        )
        dval = xgb.DMatrix(
            X[val_idx], label=y[val_idx], weight=w[val_idx],
            feature_names=FEATURES,
        )

        booster = xgb.train(
            params,
            dtrain,
            num_boost_round=num_boost_round,
            evals=[(dtrain, "train"), (dval, "eval")],
            early_stopping_rounds=50,
            verbose_eval=False,
        )

        fold_path = output_path.replace(".json", f"_fold{fold}.json")
        booster.save_model(fold_path)

        best_iterations.append(booster.best_iteration)
        best_scores.append(booster.best_score)
        console.print(
            f"    Fold {fold}: iter={booster.best_iteration}, "
            f"AUC={booster.best_score:.4f}"
        )

    # Train a final model on ALL data using the median best iteration
    median_rounds = int(np.median(best_iterations))
    dall = xgb.DMatrix(X, label=y, weight=w, feature_names=FEATURES)
    final = xgb.train(params, dall, num_boost_round=median_rounds)
    final.save_model(output_path)

    # Save K-fold metadata
    meta = {
        "n_folds": n_folds,
        "best_iterations": best_iterations,
        "best_scores": [float(s) for s in best_scores],
        "mean_auc": float(np.mean(best_scores)),
        "std_auc": float(np.std(best_scores)),
        "median_rounds": median_rounds,
    }
    meta_path = output_path.replace(".json", "_kfold_meta.json")
    with open(meta_path, "w") as f:
        json.dump(meta, f, indent=2)

    mean_auc = np.mean(best_scores)
    console.print(
        f"  K-fold CV AUC: {mean_auc:.4f} (±{np.std(best_scores):.4f})"
    )
    console.print(
        f"  Final model ({median_rounds} rounds) → [green]{output_path}[/green]"
    )
    return final


# ── Optuna ──────────────────────────────────────────────────────────────────
def run_optuna_tuning(df_sel, n_trials=100, seed=42):
    """
    Run Optuna hyperparameter optimisation with a wide search space.
    Falls back to defaults if Optuna is not installed.
    """
    try:
        import optuna

        optuna.logging.set_verbosity(optuna.logging.WARNING)
    except ImportError:
        console.print(
            "[yellow]optuna not installed — using default hyperparameters. "
            "Install with: pip install optuna[/yellow]"
        )
        return default_params()

    X = df_sel[FEATURES].values
    y = df_sel["label"].values
    w = df_sel["weight"].values
    n_sig = y.sum()
    n_bkg = len(y) - n_sig

    X_train, X_val, y_train, y_val, w_train, w_val = train_test_split(
        X, y, w, test_size=0.2, random_state=seed, stratify=y
    )
    dtrain = xgb.DMatrix(
        X_train, label=y_train, weight=w_train, feature_names=FEATURES
    )
    dval = xgb.DMatrix(
        X_val, label=y_val, weight=w_val, feature_names=FEATURES
    )

    def objective(trial):
        p = {
            "objective": "binary:logistic",
            "eval_metric": "auc",
            "tree_method": "hist",
            "max_depth": trial.suggest_int("max_depth", 2, 7),
            "eta": trial.suggest_float("eta", 0.005, 0.5, log=True),
            "min_child_weight": trial.suggest_int("min_child_weight", 1, 200),
            "subsample": trial.suggest_float("subsample", 0.5, 1.0),
            "colsample_bytree": trial.suggest_float("colsample_bytree", 0.4, 1.0),
            "colsample_bylevel": trial.suggest_float("colsample_bylevel", 0.4, 1.0),
            "gamma": trial.suggest_float("gamma", 0.0, 5.0),
            "reg_lambda": trial.suggest_float("reg_lambda", 0.01, 20.0, log=True),
            "reg_alpha": trial.suggest_float("reg_alpha", 1e-4, 10.0, log=True),
            "max_delta_step": trial.suggest_int("max_delta_step", 0, 5),
            "scale_pos_weight": n_bkg / max(n_sig, 1),
            "verbosity": 0,
            "seed": seed,
        }
        bst = xgb.train(
            p,
            dtrain,
            num_boost_round=5000,
            evals=[(dval, "eval")],
            early_stopping_rounds=50,
            verbose_eval=False,
        )
        return bst.best_score

    study = optuna.create_study(direction="maximize")
    study.optimize(objective, n_trials=n_trials, show_progress_bar=True)

    best = study.best_params
    best.update(
        {
            "objective": "binary:logistic",
            "eval_metric": "auc",
            "tree_method": "hist",
            "scale_pos_weight": n_bkg / max(n_sig, 1),
            "verbosity": 1,
            "seed": seed,
            "num_boost_round": 5000,
        }
    )
    console.print(
        f"[bold green]Best Optuna AUC: {study.best_value:.4f}[/bold green]"
    )
    console.print(f"Best params: {json.dumps(best, indent=2)}")
    return best


# ── Main driver ─────────────────────────────────────────────────────────────
def run_all(args):
    df = load_data(args.input, tree_name="Events", max_files=args.max_files)

    jet_ranks = args.jet_ranks if args.jet_ranks else [0, 1, 2]
    splits = args.splits if args.splits else [0, 1]
    total = len(jet_ranks) * len(splits)

    with Progress(
        SpinnerColumn(),
        TextColumn("[progress.description]{task.description}"),
        TimeElapsedColumn(),
    ) as progress:
        task = progress.add_task("Training BDTs", total=total)

        for jet_rank in jet_ranks:
            for split in splits:
                rank_name = {0: "leading", 1: "subleading"}.get(jet_rank, "others")
                progress.update(
                    task,
                    description=f"Training {rank_name} split{split}",
                )

                df_sel = select_jets(df, jet_rank, split)
                if df_sel is None or df_sel.empty:
                    console.print(
                        f"[yellow]No jets after selection for {rank_name} split{split} "
                        f"— skipping[/yellow]"
                    )
                    progress.advance(task)
                    continue
                if len(df_sel) < 100:
                    console.print(
                        f"[yellow]Too few jets ({len(df_sel)}) for {rank_name} split{split} "
                        f"— skipping[/yellow]"
                    )
                    progress.advance(task)
                    continue

                # Get hyperparameters
                if args.tune:
                    console.print(
                        f"[bold]Running Optuna tuning for {rank_name} split{split} "
                        f"({args.tune_trials} trials)...[/bold]"
                    )
                    params = run_optuna_tuning(
                        df_sel, n_trials=args.tune_trials, seed=42
                    )
                else:
                    params = default_params()

                out_path = os.path.join(
                    args.output,
                    args.campaign,
                    f"bdt_{rank_name}_split{split}.json",
                )

                # Resume support: a finished combination writes the merged
                # model next to its per-fold models. If it is already there,
                # skip it instead of spending hours retraining it. Note this is
                # per combination, not per fold — an interrupted combination
                # restarts from fold 0.
                if args.skip_existing and os.path.exists(out_path):
                    console.print(
                        f"[yellow]  [SKIP] {rank_name} split{split}: "
                        f"{out_path} already exists[/yellow]"
                    )
                    progress.advance(task)
                    continue

                # Train
                console.print(
                    f"  [bold]K-fold CV training ({args.n_folds} folds)...[/bold]"
                )
                train_kfold(
                    df_sel, params, out_path,
                    n_folds=args.n_folds, seed=42,
                )

                # Save the hyperparameters alongside the model
                meta_path = out_path.replace(".json", "_params.json")
                with open(meta_path, "w") as f:
                    json.dump(
                        {k: v for k, v in params.items()
                         if k != "scale_pos_weight"},
                        f,
                        indent=2,
                    )

                progress.advance(task)

    console.print("[bold green]All trainings complete.[/bold green]")


def main():
    parser = argparse.ArgumentParser(
        description="Train XGBoost BDT for kinematic jet-flavour tagging."
    )
    parser.add_argument(
        "input",
        help="Input ROOT file or directory containing ROOT files",
    )
    parser.add_argument(
        "--campaign",
        required=True,
        help="Campaign name (e.g. Summer22, Summer23BPix, Prompt25)",
    )
    parser.add_argument(
        "-o",
        "--output",
        default="output/bdt",
        help="Base output directory for models (default: output/bdt)",
    )
    parser.add_argument(
        "--max_files",
        type=int,
        default=None,
        help="Limit number of input ROOT files (for quick tests)",
    )
    parser.add_argument(
        "--n_folds",
        type=int,
        default=5,
        help="Number of folds for K-fold CV (default: 5)",
    )
    parser.add_argument(
        "--jet-ranks",
        type=int,
        nargs="+",
        choices=[0, 1, 2],
        default=None,
        help="Jet ranks to train (0=leading, 1=subleading, 2=others). "
             "Default: all three.",
    )
    parser.add_argument(
        "--splits",
        type=int,
        nargs="+",
        choices=[0, 1],
        default=None,
        help="Hash splits to train (0=even, 1=odd). Default: both.",
    )
    parser.add_argument(
        "--skip-existing",
        action="store_true",
        help="Skip a category/split whose merged model already exists. Use to "
             "resume an interrupted run without redoing finished trainings.",
    )
    parser.add_argument(
        "--tune",
        action="store_true",
        help="Run Optuna hyperparameter tuning (requires: pip install optuna)",
    )
    parser.add_argument(
        "--tune_trials",
        type=int,
        default=100,
        help="Number of Optuna trials (default: 100)",
    )
    args = parser.parse_args()
    run_all(args)


if __name__ == "__main__":
    main()
