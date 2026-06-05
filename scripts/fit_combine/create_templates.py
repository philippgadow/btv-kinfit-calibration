#!/usr/bin/env python
import argparse
import glob
import json
import uproot
import awkward as ak
import numpy as np
from hist import Hist
from rich.progress import track


# --- Definitions for the fit templates ---
VARSTOFIT = [('kindisc', -1, 1)]
SLICEBINS = {'jetpt': [(30, 50), (50, 70), (70, 100), (100, 140), (140, 200), (200, 300), (300, 600)]}
SLICEVAR = 'jetpt'


def parse_args():
    parser = argparse.ArgumentParser(description="Create fit templates for b-tagging SF measurement")
    parser.add_argument("--tagger-key", required=True, help="Key in tagger config JSON")
    parser.add_argument("--tagger-config", required=True, help="Path to tagger config JSON")
    parser.add_argument("--input-mc", required=True,
                        help="Glob pattern for MC input ROOT files")
    parser.add_argument("--input-data", required=True,
                        help="Glob pattern for data input ROOT files")
    parser.add_argument("--output", default="fit_templates.root",
                        help="Output ROOT file (default: fit_templates.root)")
    return parser.parse_args()


def load_tagger_from_json(tagger_config_path, tagger_key):
    """Load and normalise a tagger entry from JSON.

    Handles both the legacy btag list format
        [label, branch, th1, th2, ..., 1.01]
    and the new ctag dict format
        {"mode": "ctag", "CvL_branch": ..., "CvB_branch": ..., "wps": {...}}
    """
    with open(tagger_config_path) as f:
        config = json.load(f)
    entry = config[tagger_key]
    if isinstance(entry, list):
        # Legacy format: normalise to dict
        wp_defaults = ["", "Loose", "Medium", "Tight", "VeryTight", "SuperTight"]
        n_wps = len(entry) - 2
        return {
            "mode": "btag",
            "label": entry[0],
            "branch": entry[1],
            "wps": dict(zip(wp_defaults[:n_wps], entry[2:])),
        }
    return entry


def process_chunk(arrays, tagger_cfg, isMC=False):
    """Extract the two leading jets per event (sorted by kindisc)."""
    kindisc = ak.where(np.isnan(arrays["kindisc"]), 0.0, arrays["kindisc"])
    weight = (
        arrays["weight"][:, np.newaxis] * ak.ones_like(kindisc)
        if isMC
        else ak.ones_like(kindisc)
    )
    sorted_idx = ak.argsort(kindisc, ascending=False)
    leading_two_idx = sorted_idx[:, :2]

    if tagger_cfg["mode"] == "btag":
        leading_tag1 = ak.pad_none(arrays[tagger_cfg["branch"]][leading_two_idx], 2, clip=True)
        leading_tag2 = None
    else:  # ctag: read CvL and CvB separately
        leading_tag1 = ak.pad_none(arrays[tagger_cfg["CvL_branch"]][leading_two_idx], 2, clip=True)
        leading_tag2 = ak.pad_none(arrays[tagger_cfg["CvB_branch"]][leading_two_idx], 2, clip=True)

    leading_kindisc = ak.pad_none(kindisc[leading_two_idx], 2, clip=True)
    leading_jetpt = ak.pad_none(arrays["jetpt"][leading_two_idx], 2, clip=True)
    leading_flavour = ak.pad_none(arrays["flavour"][leading_two_idx], 2, clip=True)
    leading_weight = ak.pad_none(weight[leading_two_idx], 2, clip=True)

    return leading_tag1, leading_tag2, leading_kindisc, leading_jetpt, leading_flavour, leading_weight


def convert_key(original_key, wp_names):
    """Transform internal histogram keys to the ROOT output format."""
    parts = original_key.split("_")

    if parts[0] in ["MC", "data"]:
        dataset = parts[0]
        parts = parts[1:]
    else:
        dataset = ""

    flavour = parts[0]
    is_data = dataset == "data"

    if parts[1].startswith("slice"):
        return f"data_{parts[1]}_" if is_data else f"{flavour}_{parts[1]}_"

    if parts[1].startswith("pass") or parts[1].startswith("fail"):
        wp_name = parts[1][4:]
        wp_index = wp_names.index(wp_name) if wp_name in wp_names else 0
        status = parts[1][:4]
        slice_part = parts[2]
        if is_data:
            return f"data_{status}{wp_index}_{slice_part}"
        return f"{flavour}_{status}{wp_index}_{slice_part}"

    return "_".join(parts)


def main():
    args = parse_args()

    tagger_cfg = load_tagger_from_json(args.tagger_config, args.tagger_key)
    tagger_mode = tagger_cfg["mode"]
    wp_names = list(tagger_cfg["wps"].keys())

    # Build branch list to read from the ROOT trees
    if tagger_mode == "btag":
        tagger_branches = [tagger_cfg["branch"]]
    else:
        tagger_branches = [tagger_cfg["CvL_branch"], tagger_cfg["CvB_branch"]]
    branches = tagger_branches + ["kindisc", "jetpt", "flavour", "weight"]

    mc_file_list = glob.glob(args.input_mc)
    data_file_list = glob.glob(args.input_data)
    file_groups = {"MC": mc_file_list, "data": data_file_list}

    # --- Prepare histograms ---
    template_histos = {}

    for data_type, file_list in file_groups.items():
        files_dict = {f: "Events" for f in file_list}
        acc_tag1, acc_tag2, acc_kindisc, acc_jetpt, acc_flavour, acc_weight = [], [], [], [], [], []

        for arrays in track(
            uproot.iterate(files_dict, branches=branches, library="ak", step_size="100 MB"),
            description=f"Processing {data_type} chunks",
        ):
            ltag1, ltag2, lkindisc, ljetpt, lflavour, lweight = process_chunk(
                arrays, tagger_cfg, isMC=(data_type == "MC")
            )
            acc_tag1.append(ltag1)
            if ltag2 is not None:
                acc_tag2.append(ltag2)
            acc_kindisc.append(lkindisc)
            acc_jetpt.append(ljetpt)
            acc_flavour.append(lflavour)
            acc_weight.append(lweight)

        all_tag1 = ak.flatten(ak.concatenate(acc_tag1))
        all_tag2 = ak.flatten(ak.concatenate(acc_tag2)) if acc_tag2 else None
        all_kindisc = ak.flatten(ak.concatenate(acc_kindisc))
        all_jetpt = ak.flatten(ak.concatenate(acc_jetpt))
        all_flavour = ak.flatten(ak.concatenate(acc_flavour))
        all_weight = ak.flatten(ak.concatenate(acc_weight))

        def get_flavour_label(x):
            if abs(x) == 5:
                return "b"
            elif abs(x) == 4:
                return "c"
            return "other"

        jetpt_arr = ak.to_numpy(all_jetpt)
        kindisc_arr = ak.to_numpy(all_kindisc)
        tag1_arr = ak.to_numpy(all_tag1)
        tag2_arr = ak.to_numpy(all_tag2) if all_tag2 is not None else None
        flavour_arr = np.vectorize(get_flavour_label)(ak.to_numpy(all_flavour))
        weights_arr = ak.to_numpy(all_weight)

        for i, (low, high) in enumerate(SLICEBINS[SLICEVAR]):
            slice_mask = (jetpt_arr >= low) & (jetpt_arr < high)
            for flav in ["b", "c", "other"]:
                flav_mask = flavour_arr == flav
                combined_mask = slice_mask & flav_mask
                values = kindisc_arr[combined_mask]
                weights = weights_arr[combined_mask]

                hist_key = f"{data_type}_{flav}_slice{i}"
                histo = Hist.new.Reg(
                    50, VARSTOFIT[0][1], VARSTOFIT[0][2],
                    name="kindisc", label="BDT Discriminant"
                ).Weight()
                histo.fill(kindisc=values, weight=weights)
                template_histos[hist_key] = histo

                for wp_name, wp_def in tagger_cfg["wps"].items():
                    if tagger_mode == "btag":
                        pass_mask = tag1_arr[combined_mask] >= wp_def
                    else:  # ctag: 2D cut — both CvL and CvB must pass
                        pass_mask = (
                            (tag1_arr[combined_mask] >= wp_def["CvL"])
                            & (tag2_arr[combined_mask] >= wp_def["CvB"])
                        )
                    fail_mask = ~pass_mask

                    hist_pass = Hist.new.Reg(
                        50, VARSTOFIT[0][1], VARSTOFIT[0][2],
                        name="kindisc", label="BDT Discriminant"
                    ).Weight()
                    hist_fail = Hist.new.Reg(
                        50, VARSTOFIT[0][1], VARSTOFIT[0][2],
                        name="kindisc", label="BDT Discriminant"
                    ).Weight()

                    hist_pass.fill(kindisc=values[pass_mask], weight=weights[pass_mask])
                    hist_fail.fill(kindisc=values[fail_mask], weight=weights[fail_mask])

                    template_histos[f"{data_type}_{flav}_pass{wp_name}_slice{i}"] = hist_pass
                    template_histos[f"{data_type}_{flav}_fail{wp_name}_slice{i}"] = hist_fail

    with uproot.recreate(args.output) as fout:
        for key, histo in template_histos.items():
            fout[convert_key(key, wp_names)] = histo


if __name__ == "__main__":
    main()
