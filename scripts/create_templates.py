#!/usr/bin/env python
import glob
import uproot
import awkward as ak
import numpy as np
from hist import Hist
from rich.progress import track


# --- Definitions for the fit templates ---
VARSTOFIT = [('kindisc', -1, 1)]
SLICEBINS = {'jetpt': [(30, 50), (50, 70), (70, 100), (100, 140), (140, 200), (200, 300), (300, 600)]}
SLICEVAR = 'jetpt'
BTAGALG = "btagPNetB"
TAGGER_DEF = [0.0358, 0.1917, 0.6172, 0.7515, 0.9659, 1.01]  # Working point thresholds
TAGGER_WP = ["", "Loose", "Medium", "Tight", "VeryTight", "SuperTight"]  # Named working points

# --- Processing function: extract two leading jets per event ---
def process_chunk(arrays, isMC=False):
    kindisc = ak.where(np.isnan(arrays["kindisc"]), 0.0, arrays["kindisc"])
    weight = arrays["weight"][:, np.newaxis] * ak.ones_like(kindisc) if isMC else ak.ones_like(kindisc)
    sorted_idx = ak.argsort(kindisc, ascending=False)
    leading_two_idx = sorted_idx[:, :2]

    leading_btag = ak.pad_none(arrays[BTAGALG][leading_two_idx], 2, clip=True)
    leading_kindisc = ak.pad_none(kindisc[leading_two_idx], 2, clip=True)
    leading_jetpt = ak.pad_none(arrays["jetpt"][leading_two_idx], 2, clip=True)
    leading_flavour = ak.pad_none(arrays["flavour"][leading_two_idx], 2, clip=True)
    weight = ak.pad_none(weight[leading_two_idx], 2, clip=True)

    return leading_btag, leading_kindisc, leading_jetpt, leading_flavour, weight

# --- Read input ROOT files ---
mc_file_list = glob.glob("/data/dust/user/pgadow/btv/phys_btag/sfb-ttkinfit/arrays_bdt/arrays_sf_ttdilep_kin_MC_Summer22_2022_BTA_ttbar/nominal/TTto2L2Nu_TuneCP5_13p6TeV_powheg-pythia8/*.root")
data_file_list = glob.glob("/data/dust/user/pgadow/btv/phys_btag/sfb-ttkinfit/arrays_bdt/arrays_sf_ttdilep_kin_data_Summer22_2022_BTA_ttbar/nominal/MuonEGRun2022*/*.root")

file_groups = {"MC": mc_file_list, "data": data_file_list}
branches = [BTAGALG, "kindisc", "jetpt", "flavour", "weight"]

# --- Utility: Rename histogram keys to match desired output format ---
def convert_key(original_key):
    parts = original_key.split("_")

    # Detect if it's data or MC
    if parts[0] in ["MC", "data"]:
        dataset = parts[0]
        parts = parts[1:]
    else:
        dataset = ""

    flavour = parts[0]
    is_data = dataset == "data"

    if parts[1].startswith("slice"):
        if is_data:
            return f"data_{parts[1]}_"
        else:
            return f"{flavour}_{parts[1]}_"

    if parts[1].startswith("pass") or parts[1].startswith("fail"):
        wp_name = parts[1][4:]
        wp_index = TAGGER_WP.index(wp_name) if wp_name in TAGGER_WP else 0
        status = parts[1][:4]
        slice_part = parts[2]

        if is_data:
            return f"data_{status}{wp_index}_{slice_part}"
        else:
            return f"{flavour}_{status}{wp_index}_{slice_part}"

    return f"{'_'.join(parts)}"  # fallback



# --- Prepare histograms ---
template_histos = {}

for data_type, file_list in file_groups.items():
    files_dict = {f: "Events" for f in file_list}

    # Initialize accumulators
    acc_btag, acc_kindisc, acc_jetpt, acc_flavour, acc_weight = [], [], [], [], []

    # Processing loop
    for arrays in track(uproot.iterate(files_dict, branches=branches, library="ak", step_size="100 MB"), description=f"Processing {data_type} chunks"):
        lbtag, lkindisc, ljetpt, lflavour, weight = process_chunk(arrays, (data_type == "MC"))
        acc_btag.append(lbtag)
        acc_kindisc.append(lkindisc)
        acc_jetpt.append(ljetpt)
        acc_flavour.append(lflavour)
        acc_weight.append(weight)

    # Concatenate and flatten
    all_btag = ak.flatten(ak.concatenate(acc_btag))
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
    btag_arr = ak.to_numpy(all_btag)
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
            histo = Hist.new.Reg(50, VARSTOFIT[0][1], VARSTOFIT[0][2], name="kindisc", label="BDT Discriminant").Weight()
            histo.fill(kindisc=values, weight=weights)
            template_histos[hist_key] = histo

            for iop, threshold in zip(TAGGER_WP, TAGGER_DEF):
                pass_mask = btag_arr[combined_mask] >= threshold
                fail_mask = ~pass_mask

                hist_pass = Hist.new.Reg(50, VARSTOFIT[0][1], VARSTOFIT[0][2], name="kindisc", label="BDT Discriminant").Weight()
                hist_fail = Hist.new.Reg(50, VARSTOFIT[0][1], VARSTOFIT[0][2], name="kindisc", label="BDT Discriminant").Weight()

                hist_pass.fill(kindisc=values[pass_mask], weight=weights[pass_mask])
                hist_fail.fill(kindisc=values[fail_mask], weight=weights[fail_mask])

                template_histos[f"{data_type}_{flav}_pass{iop}_slice{i}"] = hist_pass
                template_histos[f"{data_type}_{flav}_fail{iop}_slice{i}"] = hist_fail


with uproot.recreate("fit_templates.root") as fout:
    for key, histo in template_histos.items():
        new_key = convert_key(key)
        fout[new_key] = histo
