#!/usr/bin/env python
"""
Apply pre-trained XGBoost BDT models to ROOT files, adding a 'kindisc'
branch with the per-jet discriminant score.

The output ROOT file is a copy of the input with the 'kindisc' branch
replaced (or added) by XGBoost predictions.

Model selection per jet:
  - jet_rank 0 → leading, 1 → subleading, ≥2 → others
  - Cross-applied splits: jets with bdt_event_hash%2==0 are evaluated
    by the split1 model and vice versa (avoids overtraining bias).
  - If K-fold models (*_fold*.json) exist alongside the main model,
    predictions are averaged over all fold models for lower variance.

**Multi-file / directory mode**: When the input is a directory (or
multiple files), each file is processed independently and results are
streamed into a single output ROOT file. 

Usage:
  # single file
  python apply_kin_bdt.py INPUT.root OUTPUT.root --model_base /path/to/bdt --campaign Prompt25

  # directory of individual files (bypasses hadd)
  python apply_kin_bdt.py /path/to/dir/ OUTPUT.root --model_base /path/to/bdt --campaign Prompt25
"""

import os
import re
import sys
import glob
import time
import argparse

import uproot
import numpy as np
import xgboost as xgb


# ── Features (must match training) ──────────────────────────────────────────
# Minimum inner width for the kindisc branch. The fit only ever uses events
# with 2 <= njets <= 4 (see sfb_template_lib), but minor-background samples were
# observed merging down to width 2-4, which truncates real jets. 16 is well above
# any observed jet multiplicity and costs only padding NaNs.
KINDISC_MIN_WIDTH = 16

FEATURES = [
    "close_mlj", "close_dphi", "close_deta",
    "close_lj2ll_dphi", "close_lj2ll_deta",
    "far_mlj", "far_dphi", "far_deta",
    "far_lj2ll_dphi", "far_lj2ll_deta",
    "j2ll_dphi", "j2ll_deta",
]

RANK_NAMES = {0: "leading", 1: "subleading", 2: "others"}

# Branches needed for BDT scoring (read in first pass)
_SCORING_BRANCHES = FEATURES + ["jetrank", "bdt_event_hash"]

# Default chunk size (events per chunk).  Tune to balance memory vs overhead.
DEFAULT_CHUNK_SIZE = 100_000


# ── Model loading ───────────────────────────────────────────────────────────
def _find_fold_models(model_path):
    """Find K-fold model files alongside the main model."""
    base = model_path.replace(".json", "_fold")
    return sorted(glob.glob(base + "*.json"))


def load_models(model_base, campaign):
    """
    Load all XGBoost models for every (rank, split) combination.

    Returns a dict: models[(rank, split)] = list of xgb.Booster objects.
    If K-fold models exist, the list contains all fold models (for averaging).
    Otherwise it contains the single main model.
    """
    models = {}
    for rank_code, rank_name in RANK_NAMES.items():
        for split in (0, 1):
            main_path = os.path.join(
                model_base, campaign, f"bdt_{rank_name}_split{split}.json"
            )
            fold_paths = _find_fold_models(main_path)
            paths = fold_paths if fold_paths else [main_path]

            boosters = []
            for p in paths:
                if not os.path.exists(p):
                    continue
                bst = xgb.Booster()
                bst.load_model(p)
                boosters.append(bst)

            if boosters:
                models[(rank_code, split)] = boosters
            else:
                print(f"WARNING: no models found for {rank_name} split{split} "
                      f"at {main_path}", file=sys.stderr)

    return models


def predict_averaged(boosters, dmatrix):
    """Average predictions from a list of boosters."""
    preds = np.zeros(dmatrix.num_row())
    for bst in boosters:
        preds += bst.predict(dmatrix)
    return preds / len(boosters)


# ── Multi-file shape helpers ────────────────────────────────────────────────
def _prescan_max_shapes(file_paths):
    """
    Quick pre-scan of all input files to determine the maximum inner shape
    for each branch. 

    Returns dict:  branch_name → max inner shape (tuple of ints).
    Variable-length (jagged) branches are excluded since they don't have a
    fixed inner shape.
    """
    max_shapes = {}
    for fpath in file_paths:
        try:
            with uproot.open(fpath) as f:
                tree = f["Events"]
                for b in tree.branches:
                    try:
                        shape = b.interpretation.inner_shape
                    except AttributeError:
                        continue  # AsJagged branches have no inner_shape
                    if b.name not in max_shapes:
                        max_shapes[b.name] = shape
                    elif shape != max_shapes[b.name]:
                        max_shapes[b.name] = tuple(
                            max(a, b_) for a, b_ in
                            zip(max_shapes[b.name], shape)
                        )
        except Exception:
            continue
    return max_shapes


def _pad_array(arr, target_inner):
    """
    Pad array's inner (per-event) dimensions to *target_inner*.

    - Float arrays are padded with NaN (masks them from scoring).
    - Integer / unsigned arrays are padded with 0.
    """
    if not target_inner or arr.ndim <= 1:
        return arr
    current_inner = arr.shape[1:]
    if current_inner == target_inner:
        return arr
    fill = np.nan if np.issubdtype(arr.dtype, np.floating) else 0
    out = np.full((arr.shape[0],) + target_inner, fill, dtype=arr.dtype)
    slices = (slice(None),) + tuple(slice(0, s) for s in current_inner)
    out[slices] = arr
    return out


# ── Scoring helper for one chunk ────────────────────────────────────────────
def _score_chunk(chunk_data, models, cross_apply):
    """
    Compute kindisc for a chunk of events.

    Parameters
    ----------
    chunk_data : dict
        Branch name → numpy array for this chunk (at least _SCORING_BRANCHES).
    models : dict
        Models from load_models().
    cross_apply : bool
        Cross-apply splits.

    Returns
    -------
    kindisc : np.ndarray, shape (n_events, max_jets), dtype float64
    n_scored : int
    """
    sample = chunk_data[FEATURES[0]]
    if sample.ndim == 2:
        n_events, max_jets = sample.shape
    else:
        n_events = sample.shape[0]
        max_jets = 1

    # Stack features → (n_events, max_jets, n_features)
    if sample.ndim == 2:
        X_all = np.stack([chunk_data[f] for f in FEATURES], axis=-1)
        jr = chunk_data["jetrank"]
        hsh = chunk_data["bdt_event_hash"]
    else:
        X_all = np.stack([chunk_data[f] for f in FEATURES], axis=-1)[:, np.newaxis, :]
        jr = chunk_data["jetrank"][:, np.newaxis]
        hsh = chunk_data["bdt_event_hash"][:, np.newaxis]

    kindisc = np.full((n_events, max_jets), np.nan, dtype=np.float64)
    n_scored = 0

    for rank_code in (0, 1, 2):
        for hash_val in (0, 1):
            model_split = (1 - hash_val) if cross_apply else hash_val
            key = (rank_code, model_split)
            if key not in models:
                continue

            rank_mask = (jr == rank_code) if rank_code < 2 else (jr >= 2)
            split_mask = (hsh.astype(np.uint64) % 2 == hash_val)
            valid_mask = ~np.isnan(chunk_data[FEATURES[0]])
            if valid_mask.ndim == 1:
                valid_mask = valid_mask[:, np.newaxis]

            mask = rank_mask & split_mask & valid_mask
            if not mask.any():
                continue

            X_group = X_all[mask]
            dmatrix = xgb.DMatrix(X_group, feature_names=FEATURES)
            preds = predict_averaged(models[key], dmatrix)
            kindisc[mask] = preds
            n_scored += len(preds)

    # Collapse if input was 1-D
    if sample.ndim == 1:
        kindisc = kindisc.squeeze(axis=1)

    return kindisc, n_scored


# ── Main apply logic (chunked) ──────────────────────────────────────────────
_UUID_RE = re.compile(
    r"^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}_\d+\.root$"
)


def _resolve_input_files(input_path):
    """
    Resolve a single file or directory into a list of ROOT file paths.

    If *input_path* is a directory, return only UUID-style individual ROOT
    files (``<uuid>_<index>.root``).
    """
    if os.path.isdir(input_path):
        all_roots = sorted(glob.glob(os.path.join(input_path, "*.root")))
        # Whitelist: keep only files matching the UUID_index.root pattern
        individual = [
            p for p in all_roots
            if _UUID_RE.match(os.path.basename(p))
        ]
        if not individual:
            # Fallback: maybe it's a directory with just one merged file
            individual = all_roots
        return individual
    else:
        return [input_path]


def apply_bdt(input_path, output_path, models, cross_apply=True,
              chunk_size=DEFAULT_CHUNK_SIZE, remap=True):
    """
    Read input ROOT file(s) in chunks, compute kindisc per jet, write output.

    *input_path* may be a single ROOT file **or** a directory containing
    individual (pre-hadd) ROOT files.  In directory mode every file is
    processed one-by-one and streamed into a single output.

    Processing is chunked so that peak memory stays bounded even for files
    with millions of events.

    Parameters
    ----------
    remap : bool
        If True (default), remap XGBoost probabilities [0,1] → [-1,1] via
        ``kindisc = 2*p - 1`` so the output range matches TMVA and the
        fitter's histogram binning (VARSTOFIT = ('kindisc', -1, 1)).
    """
    input_files = _resolve_input_files(input_path)
    n_files = len(input_files)

    if remap:
        print("  Remapping kindisc: [0,1] → [-1,1]  (use --no-remap to disable)")
    if n_files > 1:
        print(f"  Directory mode: processing {n_files} individual ROOT files "
              f"(bypasses hadd)")

    # In multi-file mode, pre-scan all files to find the maximum inner shape
    # for each branch.  Individual files may have different max-jet counts
    # (e.g. one file has double[6], another double[8]), but uproot's
    # extend() requires a consistent shape.  We pad narrower arrays to the
    # global maximum so all chunks are shape-compatible.
    if n_files > 1:
        print(f"  Pre-scanning {n_files} files for array shapes ...",
              end="", flush=True)
        target_shapes = _prescan_max_shapes(input_files)
        print(" done")
    else:
        target_shapes = None

    # Single-file mode (how the condor jobs run) has no cross-file pre-scan, so
    # each output would otherwise be sized to the busiest event in THAT file —
    # widths of 2..14 were observed across chunks of one sample. hadd then locks
    # onto the width of whichever file it reads first and silently truncates the
    # rest, dropping real jets from every wider event. Enforcing a floor makes
    # every output at least KINDISC_MIN_WIDTH wide, so merged files are
    # shape-consistent and no jet inside the analysis window is ever lost.
    target_shapes = dict(target_shapes or {})
    kd_shape = target_shapes.get("kindisc")
    kd_width = kd_shape[0] if kd_shape else 0
    if kd_width < KINDISC_MIN_WIDTH:
        target_shapes["kindisc"] = (KINDISC_MIN_WIDTH,)

    os.makedirs(os.path.dirname(output_path) or ".", exist_ok=True)

    total_scored = 0
    total_written = 0
    t0 = time.time()

    with uproot.recreate(output_path) as outfile:
        first_chunk = True

        for file_idx, fpath in enumerate(input_files, 1):
            # Discover branches and total entries for this file
            try:
                with uproot.open(fpath) as f:
                    tree = f["Events"]
                    branch_names = [b.name for b in tree.branches]
                    n_total = tree.num_entries
            except Exception as e:
                print(f"\n  WARNING: cannot open {os.path.basename(fpath)}: "
                      f"{e}  – skipping", file=sys.stderr)
                continue

            if n_total == 0:
                continue

            # Branches to copy (everything except the old kindisc)
            copy_branches = [b for b in branch_names if b != "kindisc"]

            file_label = (f"[{file_idx}/{n_files}] " if n_files > 1
                          else "")

            for start in range(0, n_total, chunk_size):
                stop = min(start + chunk_size, n_total)
                pct = 100.0 * stop / n_total
                fname = os.path.basename(fpath)
                print(f"\r  {file_label}{fname}  "
                      f"[{start:>10,} – {stop:>10,}) / {n_total:,}  "
                      f"({pct:5.1f}%)", end="", flush=True)

                # Read this chunk
                with uproot.open(fpath) as f:
                    tree = f["Events"]
                    chunk = {}
                    for bname in branch_names:
                        try:
                            arr = tree[bname].array(
                                library="np",
                                entry_start=start,
                                entry_stop=stop,
                            )
                            # Pad to the global max shape if needed
                            if target_shapes and bname in target_shapes:
                                arr = _pad_array(arr, target_shapes[bname])
                            chunk[bname] = arr
                        except Exception as e:
                            print(f"\n  WARNING: skipping branch '{bname}': "
                                  f"{e}\nin file {fpath}\n",
                                  file=sys.stderr)

                # Verify required feature branches were read
                missing = [f for f in FEATURES if f not in chunk]
                if missing:
                    print(f"\n  ERROR: required feature branches missing "
                          f"from {fpath}: {missing}",
                          file=sys.stderr)
                    print(f"  This usually means the file has corrupt "
                          f"baskets from hadd. Use directory mode instead.",
                          file=sys.stderr)
                    sys.exit(1)

                # Score this chunk
                kindisc, n_scored = _score_chunk(chunk, models, cross_apply)
                total_scored += n_scored

                # Remap [0,1] → [-1,1] to match TMVA convention
                if remap:
                    valid = ~np.isnan(kindisc)
                    kindisc[valid] = 2.0 * kindisc[valid] - 1.0

                # Build output dict for this chunk. kindisc is sized from the
                # feature arrays, so it bypasses the per-branch padding above and
                # must be widened explicitly — otherwise its width is whatever
                # this chunk's busiest event happened to have, and hadd truncates
                # every wider file to the first one it reads.
                out_chunk = {b: chunk[b] for b in copy_branches if b in chunk}
                if target_shapes and "kindisc" in target_shapes:
                    kindisc = _pad_array(kindisc, target_shapes["kindisc"])
                out_chunk["kindisc"] = kindisc

                # Write / extend
                if first_chunk:
                    outfile["Events"] = out_chunk
                    first_chunk = False
                else:
                    outfile["Events"].extend(out_chunk)

                total_written += (stop - start)

            # Newline after progress bar for this file
            if n_files > 1:
                print()

    elapsed = time.time() - t0
    rate = total_written / elapsed if elapsed > 0 else 0
    print(f"\n  Scored {total_scored:,} jets across {total_written:,} events "
          f"in {elapsed:.1f}s ({rate:,.0f} evt/s)")
    if n_files > 1:
        print(f"  Processed {n_files} input files")
    print(f"  Written → {output_path}")


# ── CLI ─────────────────────────────────────────────────────────────────────
def main():
    parser = argparse.ArgumentParser(
        description="Apply XGBoost BDT models to ROOT files (adds kindisc branch)."
    )
    parser.add_argument("input",
                        help="Input ROOT file OR directory of individual ROOT "
                             "files.")
    parser.add_argument("output", help="Output ROOT file")
    parser.add_argument(
        "--model_base", required=True,
        help="Base directory containing trained models (e.g. output/bdt/Prompt25_xgboost)",
    )
    parser.add_argument(
        "--campaign", required=True,
        help="Campaign name (e.g. Prompt25)",
    )
    parser.add_argument(
        "--chunk-size", type=int, default=DEFAULT_CHUNK_SIZE,
        help=f"Events per I/O chunk (default: {DEFAULT_CHUNK_SIZE:,})",
    )
    parser.add_argument(
        "--no-cross-apply", dest="cross_apply", action="store_false",
        help="Disable cross-applied splits (not recommended)",
    )
    parser.add_argument(
        "--no-remap", dest="remap", action="store_false",
        help="Skip remapping XGBoost probabilities [0,1] → [-1,1]. "
             "By default, kindisc is remapped via 2*p-1 to match the "
             "TMVA range expected by the fitter.",
    )
    args = parser.parse_args()

    if not os.path.isfile(args.input) and not os.path.isdir(args.input):
        print(f"ERROR: Input not found: {args.input}", file=sys.stderr)
        sys.exit(1)

    print(f"Loading models from {args.model_base}/{args.campaign}/ ...")
    models = load_models(args.model_base, args.campaign)
    if not models:
        print("ERROR: No models loaded!", file=sys.stderr)
        sys.exit(1)
    n_total = sum(len(v) for v in models.values())
    print(f"  Loaded {n_total} model(s) for {len(models)} (rank, split) combinations")

    print(f"Applying BDT to {args.input} ...")
    apply_bdt(args.input, args.output, models,
              cross_apply=args.cross_apply, chunk_size=args.chunk_size,
              remap=args.remap)
    print("Done.")


if __name__ == "__main__":
    main()
