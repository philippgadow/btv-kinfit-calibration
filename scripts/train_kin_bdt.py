#!/usr/bin/env python
"""
This script demonstrates how to train an XGBoost classifier on jet-level data from ROOT files
by streaming the data in manageable chunks using uproot.iterate. It applies selection cuts,
updates the model incrementally, and displays progress bars using the rich library.
An optional parameter allows limiting the number of files processed.
"""

import os
import glob
import argparse

import uproot
import awkward as ak
import pandas as pd
import numpy as np
import xgboost as xgb

from rich.progress import Progress, SpinnerColumn, TextColumn, TimeElapsedColumn

def train_bdt_iterative(input_dir, tree_name, jet_rank, split, output_dir, params,
                        rounds_per_chunk=10, step_size="100 MB", progress=None, max_files=None):
    # List of required branches.
    required_branches = [
        "close_mlj", "close_dphi", "close_deta", "close_lj2ll_dphi", "close_lj2ll_deta",
        "far_mlj", "far_dphi", "far_deta", "far_lj2ll_dphi", "far_lj2ll_deta",
        "j2ll_dphi", "j2ll_deta",
        "jetrank", "bdt_event_hash", "weight", "ttbar_chan", "flavour"
    ]
    
    # Find all ROOT files.
    file_list = glob.glob(os.path.join(input_dir, "*.root"))
    total_files = len(file_list)
    if max_files is not None:
        file_list = file_list[:max_files]
    processed_files = len(file_list)
    
    if processed_files == 0:
        raise RuntimeError(f"No ROOT files found in directory: {input_dir}")
    
    print(f"Found {total_files} ROOT files, processing {processed_files} for jet rank {jet_rank}, split {split}.")

    # Create a mapping from each file to the tree name.
    files = {f: tree_name for f in file_list}
    booster = None  # Will hold the incrementally trained model

    # Create a sub-task for chunk processing if a progress instance is provided.
    if progress is not None:
        chunk_task = progress.add_task(f"Processing chunks for jet rank {jet_rank}, split {split}", total=None)
    else:
        chunk_task = None

    # Iterate over the dataset in chunks.
    for batch in uproot.iterate(files, branches=required_branches, library="ak", step_size=step_size):
        # Convert the current chunk to a pandas DataFrame.
        df_chunk = ak.to_pandas(batch).reset_index()
        df_chunk = df_chunk.dropna(subset=["flavour"])

        # Apply selection cuts.
        if jet_rank in [0, 1]:
            jet_rank_cut = (df_chunk["jetrank"] == jet_rank)
        else:
            jet_rank_cut = (df_chunk["jetrank"] >= 2)

        split_cut = (df_chunk["bdt_event_hash"].astype(int) % 2 == split)
        common_cut = (df_chunk["weight"] > 0) & (np.abs(df_chunk["ttbar_chan"]) == 143)

        sig_cut = (df_chunk["flavour"] == 5) & jet_rank_cut & split_cut & common_cut
        bkg_cut = (df_chunk["flavour"] != 5) & jet_rank_cut & split_cut & common_cut

        # Select events for signal and background.
        df_signal = df_chunk.loc[sig_cut].copy()
        df_background = df_chunk.loc[bkg_cut].copy()

        # If no events pass the selection in this chunk, skip.
        if df_signal.empty and df_background.empty:
            if progress is not None:
                progress.advance(chunk_task)
            continue

        # Add label columns.
        df_signal["label"] = 1
        df_background["label"] = 0

        # Combine signal and background events.
        data = pd.concat([df_signal, df_background], ignore_index=True)
        labels = data.pop("label")

        # Define training variables.
        variables = [
            "close_mlj", "close_dphi", "close_deta", "close_lj2ll_dphi", "close_lj2ll_deta",
            "far_mlj", "far_dphi", "far_deta", "far_lj2ll_dphi", "far_lj2ll_deta",
            "j2ll_dphi", "j2ll_deta"
        ]
        X = data[variables].copy()
        sample_weight = data["weight"]

        # Create a DMatrix for the current chunk.
        dtrain = xgb.DMatrix(X, label=labels, weight=sample_weight)

        # Train incrementally: if booster is None, start a new model; otherwise, update the existing one.
        if booster is None:
            booster = xgb.train(params, dtrain, num_boost_round=rounds_per_chunk)
        else:
            booster = xgb.train(params, dtrain, num_boost_round=rounds_per_chunk, xgb_model=booster)

        # Update chunk progress.
        if progress is not None:
            progress.advance(chunk_task)

    if progress is not None:
        progress.remove_task(chunk_task)

    # Save the final model.
    jet_rank_str = {0: "leading", 1: "subleading", 2: "others"}.get(jet_rank, "inclusive")
    os.makedirs(output_dir, exist_ok=True)
    model_name = os.path.join(output_dir, f"bdt_{jet_rank_str}_split{split}.json")
    booster.save_model(model_name)
    print(f"Saved model for jet rank '{jet_rank_str}', split {split} to: {model_name}")


def run_all_trainings_iterative(input_dir, output_base, year_campaign, params,
                                rounds_per_chunk=10, step_size="100 MB", max_files=None):
    # Create a subdirectory based on campaign year.
    output_dir = os.path.join(output_base, year_campaign)
    total_configurations = 6  # 3 jet ranks * 2 splits
    with Progress(
        SpinnerColumn(),
        TextColumn("[progress.description]{task.description}"),
        TimeElapsedColumn()
    ) as progress:
        overall_task = progress.add_task("Overall training...", total=total_configurations)
        for jet_rank in [0, 1, 2]:
            for split in [0, 1]:
                progress.update(overall_task, description=f"Training for Jet Rank {jet_rank}, Split {split}")
                train_bdt_iterative(
                    input_dir, tree_name="Events", jet_rank=jet_rank, split=split,
                    output_dir=output_dir, params=params,
                    rounds_per_chunk=rounds_per_chunk, step_size=step_size,
                    progress=progress, max_files=max_files
                )
                progress.advance(overall_task)
        progress.update(overall_task, description="Training completed.")


def main():
    parser = argparse.ArgumentParser(
        description="Train an XGBoost classifier on streamed jet-level data from ROOT files using uproot.iterate."
    )
    parser.add_argument("input_dir", help="Directory containing input ROOT files")
    parser.add_argument("-o", "--output_base", default="KIN_MVA_BDT", help="Base output directory for models")
    parser.add_argument("--campaign_year", required=True, help="Year and campaign string (e.g. 'Summer22_2022')")
    parser.add_argument("--rounds_per_chunk", type=int, default=10,
                        help="Number of boosting rounds per data chunk")
    parser.add_argument("--step_size", default="100 MB",
                        help="Step size for iterating over data (e.g. '100 MB')")
    parser.add_argument("--max_files", type=int, default=None,
                        help="Optional: maximum number of ROOT files to process")
    args = parser.parse_args()

    # XGBoost parameters.
    params = {
        "objective": "binary:logistic",
        "eval_metric": "auc",
        "max_depth": 5,
        "eta": 0.1,
        "subsample": 0.8,
        "colsample_bytree": 0.8,
        "verbosity": 1,
    }

    run_all_trainings_iterative(
        args.input_dir, args.output_base, args.campaign_year,
        params, rounds_per_chunk=args.rounds_per_chunk, step_size=args.step_size,
        max_files=args.max_files
    )


if __name__ == "__main__":
    main()
