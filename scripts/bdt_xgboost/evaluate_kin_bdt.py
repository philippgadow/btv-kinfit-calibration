#!/usr/bin/env python
"""
Evaluate performance of pre-trained BDT models on flat (per-jet) test data,
using the complementary event hash split relative to training.
"""

import os
import glob
import argparse
import json

import uproot
import awkward as ak
import numpy as np
import pandas as pd
import xgboost as xgb
from sklearn.metrics import roc_auc_score, accuracy_score, confusion_matrix, roc_curve, auc
import matplotlib.pyplot as plt

from rich.progress import Progress, SpinnerColumn, TextColumn, TimeElapsedColumn

def load_and_flatten_tree(input_dir, tree_name="Events", max_files=None):
    # List of branches required for evaluation.
    required_branches = [
        "close_mlj", "close_dphi", "close_deta", "close_lj2ll_dphi", "close_lj2ll_deta",
        "far_mlj", "far_dphi", "far_deta", "far_lj2ll_dphi", "far_lj2ll_deta",
        "j2ll_dphi", "j2ll_deta",
        "jetrank", "bdt_event_hash", "weight", "ttbar_chan", "flavour",
        "run", "event", "luminosityBlock"
    ]
    file_list = glob.glob(os.path.join(input_dir, "*.root"))
    total_files = len(file_list)
    if max_files is not None:
        file_list = file_list[:max_files]
    processed_files = len(file_list)
    if processed_files == 0:
        raise RuntimeError(f"No ROOT files found in directory: {input_dir}")
    print(f"Found {total_files} ROOT files, processing {processed_files}.")
    # Map each file to the desired tree.
    files = {f: tree_name for f in file_list}
    tree = uproot.concatenate(files, library="ak", branches=required_branches)
    df = ak.to_pandas(tree).reset_index()
    # Drop jets where "flavour" is NaN.
    df = df.dropna(subset=["flavour"])
    return df

def run_bdt_inference(df, model_base, campaign_year, category, split, invert=True):
    """
    Run inference on the flattened DataFrame for a given jet category and event split
    (to make sure that only the relevant BDT is evaluated and no overtraining bias can
    apply to the events, i.e. invert should always be True for evaluation)
    
    Parameters:
      df            : pandas DataFrame with one row per jet.
      model_base    : base directory where models are stored.
      campaign_year : subdirectory (e.g. "Summer22_2022") under model_base.
      category      : one of "leading", "subleading", "others".
      split         : 0 or 1, for even/odd event split (from bdt_event_hash).
      invert        : if True, use the complementary split (i.e. 1-split).
    
    Returns:
      preds         : numpy array of predictions for the selected jets.
      true          : numpy array of true labels (1 if flavour==5, else 0).
    """
    # Define selection mask for jet category.
    if category == "leading":
        cat_mask = (df["jetrank"] == 0)
    elif category == "subleading":
        cat_mask = (df["jetrank"] == 1)
    elif category == "others":
        cat_mask = (df["jetrank"] >= 2)
    else:
        cat_mask = np.zeros(len(df), dtype=bool)
    
    # Determine split: if invert==True, select the complementary split.
    desired_split = 1 - split if invert else split
    split_mask = (df["bdt_event_hash"].astype(int) % 2 == desired_split)
    
    mask = cat_mask & split_mask
    if mask.sum() == 0:
        print(f"No jets found for category '{category}' and split {desired_split}.")
        return None, None

    feature_names = [
        "close_mlj", "close_dphi", "close_deta", "close_lj2ll_dphi", "close_lj2ll_deta",
        "far_mlj", "far_dphi", "far_deta", "far_lj2ll_dphi", "far_lj2ll_deta",
        "j2ll_dphi", "j2ll_deta"
    ]
    X = df.loc[mask, feature_names].values
    dmatrix = xgb.DMatrix(X, feature_names=feature_names)

    model_file = os.path.join(model_base, campaign_year, f"bdt_{category}_split{split}.json")
    if not os.path.exists(model_file):
        raise RuntimeError(f"Model file {model_file} does not exist.")
    bst = xgb.Booster()
    bst.load_model(model_file)
    preds = bst.predict(dmatrix)
    # truth: signal if flavour==5.
    true = (df.loc[mask, "flavour"] == 5).astype(int).values
    return preds, true

def evaluate_performance(df, model_base, campaign_year, invert=False):
    results = {}
    details = {}
    total_evaluations = 8  # 4 categories * 2 splits
    with Progress(
        SpinnerColumn(),
        TextColumn("[progress.description]{task.description}"),
        TimeElapsedColumn()
    ) as progress:
        eval_task = progress.add_task("Evaluating performance...", total=total_evaluations)
        for category in ["leading", "subleading", "others"]:
            for split in [0, 1]:
                preds, true = run_bdt_inference(df, model_base, campaign_year, category, split, invert=invert)
                if preds is None:
                    progress.advance(eval_task)
                    continue
                auc_value = roc_auc_score(true, preds)
                acc_value = accuracy_score(true, (preds > 0.5).astype(int))
                cm_value = confusion_matrix(true, (preds > 0.5).astype(int))
                key = f"{category}_split{split}"
                results[key] = {
                    "roc_auc": auc_value,
                    "accuracy": acc_value,
                    "confusion_matrix": cm_value.tolist()
                }
                details[key] = {"preds": preds, "true": true}
                progress.advance(eval_task)
                print(f"Category: {category}, Split (training): {split} -> Evaluated on complementary split")
                print(f"  ROC AUC: {auc_value:.3f}")
                print(f"  Accuracy: {acc_value:.3f}")
                print(f"  Confusion Matrix:\n{cm_value}\n")
        # add ROC and confusion matrix for inclusive category = leading + subleading + others, concatenate the results of the individual categories before running roc accuracy and confusion matrix calculation
        for split in [0, 1]:
            preds_categories = []
            true_categories = []
            # Loop through categories to gather the results already computed
            for category in ["leading", "subleading", "others"]:
                current_key = f"{category}_split{split}"
                if current_key in details and len(details[current_key]["preds"]) > 0:
                    preds_categories.append(details[current_key]["preds"])
                    true_categories.append(details[current_key]["true"])

            key = f"inclusive_split{split}"
            preds = np.concatenate(preds_categories)
            true = np.concatenate(true_categories)

            auc_value = roc_auc_score(true, preds)
            acc_value = accuracy_score(true, (preds > 0.5).astype(int))
            cm_value = confusion_matrix(true, (preds > 0.5).astype(int))

            results[key] = {
                "roc_auc": auc_value,
                "accuracy": acc_value,
                "confusion_matrix": cm_value.tolist()
            }
            details[key] = {"preds": preds, "true": true}
            progress.advance(eval_task)

            print(f"Category: inclusive, Split (training): {split})")
            print(f"  ROC AUC: {auc_value:.3f}")
            print(f"  Accuracy: {acc_value:.3f}")
            print(f"  Confusion Matrix:\n{cm_value}\n")

    return results, details

def plot_evaluation(key, preds, true, metrics, plot_dir):
    """
    Generate and save a plot with ROC curve and confusion matrix for a given evaluation.
    """
    # ROC curve
    fpr, tpr, _ = roc_curve(true, preds)
    roc_auc_value = auc(fpr, tpr)
    
    # Confusion matrix
    cm = confusion_matrix(true, (preds > 0.5).astype(int))

    # Plots    
    fig, axes = plt.subplots(1, 2, figsize=(12, 5))
   
    # ROC curve plot
    ax = axes[0]
    ax.plot(fpr, tpr, label=f'ROC (AUC = {roc_auc_value:.3f})')
    ax.plot([0, 1], [0, 1], 'k--', label='Chance')
    ax.set_xlabel("False Positive Rate")
    ax.set_ylabel("True Positive Rate")
    ax.set_title(f"ROC Curve: {key}")
    ax.legend(loc="lower right")
    
    # Confusion matrix plot
    ax = axes[1]
    im = ax.imshow(cm, interpolation='nearest', cmap=plt.cm.Blues)
    ax.figure.colorbar(im, ax=ax)
    classes = ['Background', 'Signal']
    tick_marks = np.arange(len(classes))
    ax.set_xticks(tick_marks)
    ax.set_yticks(tick_marks)
    ax.set_xticklabels(classes)
    ax.set_yticklabels(classes)
    ax.set_xlabel("Predicted label")
    ax.set_ylabel("True label")
    ax.set_title("Confusion Matrix")
    
    fmt = 'd'
    thresh = cm.max() / 2.
    for i in range(cm.shape[0]):
        for j in range(cm.shape[1]):
            ax.text(j, i, format(cm[i, j], fmt),
                    ha="center", va="center",
                    color="white" if cm[i, j] > thresh else "black")
    
    plt.tight_layout()
    plot_file = os.path.join(plot_dir, f"{key}.png")
    plt.savefig(plot_file)
    plt.close(fig)
    print(f"Saved plot for {key} to {plot_file}")

def main():
    parser = argparse.ArgumentParser(
        description="Evaluate BDT performance on flat (per-jet) test data using the complementary event hash."
    )
    parser.add_argument("input_dir", help="Directory containing test ROOT files")
    parser.add_argument("--model_base", required=True, help="Base directory for pre-trained models")
    parser.add_argument("--campaign_year", required=True, help="Year and campaign string (e.g. 'Summer22_2022')")
    parser.add_argument("-o", "--output", default="evaluation_results.json", help="Output JSON file for evaluation results")
    parser.add_argument("--tree", default="Events", help="Name of the TTree to use from the ROOT files")
    parser.add_argument("--no_invert", action="store_true", help="If set, do not use the complementary event hash split")
    parser.add_argument("--max_files", type=int, default=None, help="Optional: maximum number of ROOT files to process")
    parser.add_argument("--plot_dir", default="evaluation_plots", help="Directory to save evaluation plots")
    args = parser.parse_args()
    
    df = load_and_flatten_tree(args.input_dir, tree_name=args.tree, max_files=args.max_files)
    print("Loaded test data with shape:", df.shape)
    

    results, details = evaluate_performance(df, args.model_base, args.campaign_year, invert=not args.no_invert)
    
    with open(args.output, "w") as f:
        json.dump(results, f, indent=2)
    print(f"Saved evaluation results to {args.output}")
    
    # Make evaluation plots
    os.makedirs(args.plot_dir, exist_ok=True)
    with Progress(
        SpinnerColumn(),
        TextColumn("[progress.description]{task.description}"),
        TimeElapsedColumn()
    ) as progress:
        plot_task = progress.add_task("Generating plots...", total=len(details))
        for key, data in details.items():
            plot_evaluation(key, data["preds"], data["true"], results[key], args.plot_dir)
            progress.advance(plot_task)

if __name__ == "__main__":
    main()
