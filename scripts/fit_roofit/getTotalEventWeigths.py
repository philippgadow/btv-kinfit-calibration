#!/usr/bin/env python3
import os
import re
import sys
import ROOT
import yaml


def sum_weights_in_file(filepath):
    """
    Open a ROOT file, retrieve its TotalEventWeight tree,
    and return the sum of all entries in its single leaf.
    If the tree or leaf is missing or unreadable, returns 0.
    """
    f = ROOT.TFile.Open(filepath, "READ")
    if not f or f.IsZombie():
        print(f"    [WARNING] Could not open file: {filepath}")
        return 0.0

    tew = f.Get("TotalEventWeight")
    if not tew:
        print(f"    [WARNING] No TotalEventWeight tree in: {filepath}")
        f.Close()
        return 0.0

    leaves = tew.GetListOfLeaves()
    if leaves.GetEntries() == 0:
        print(f"    [WARNING] TotalEventWeight has no leaves in: {filepath}")
        f.Close()
        return 0.0

    leaf = leaves.At(0)
    if not leaf:
        print(f"    [WARNING] Could not retrieve leaf in: {filepath}")
        f.Close()
        return 0.0

    n_entries = tew.GetEntries()
    file_sum = 0.0
    for i in range(n_entries):
        tew.GetEntry(i)
        file_sum += leaf.GetValue()

    f.Close()
    return file_sum


def sum_weights_in_directory(directory):
    """
    Loop over all .root files in the given directory and
    return the total sum of weights (from each file’s TotalEventWeight tree).
    """
    if not os.path.isdir(directory):
        print(f"  [WARNING] '{directory}' is not a directory.")
        return 0.0

    total = 0.0
    files = sorted(os.listdir(directory))
    pattern = re.compile(r'^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}_[0-9]+\.root$')
    root_files = [fn for fn in files if pattern.match(fn)]

    if not root_files:
        print(f"  [WARNING] No .root files found in '{directory}'")
        return 0.0

    for fn in root_files:
        filepath = os.path.join(directory, fn)
        file_sum = sum_weights_in_file(filepath)
        total += file_sum

    return total


def main(config, output_yaml):
    """
    Given a configuration dictionary mapping process names to
    'nominal' and 'systematics' directory paths, compute sums of weights
    for each category and write the results to a YAML file.
    """
    results = {}

    for process, dirs in config.items():
        print(f"Processing process '{process}':")
        results[process] = {}

        # Nominal directory
        nominal_dir = dirs.get("nominal")
        if nominal_dir:
            print(f"  Summing nominal directory: {nominal_dir}")
            nominal_sum = sum_weights_in_directory(nominal_dir)
            results[process]["nominal"] = nominal_sum
            print(f"    Nominal sum = {nominal_sum:.6f}")
        else:
            print(f"  [WARNING] No 'nominal' key for process '{process}'.")
            results[process]["nominal"] = 0.0

        # Systematics sub-dict
        syst_dict = dirs.get("systematics", {})
        results[process]["systematics"] = {}

        for syst_name, syst_dir in syst_dict.items():
            print(f"  Summing systematic '{syst_name}' directory: {syst_dir}")
            syst_sum = sum_weights_in_directory(syst_dir)
            results[process]["systematics"][syst_name] = syst_sum
            print(f"    {syst_name} sum = {syst_sum:.6f}")


    # Ensure output directory exists
    out_dir = os.path.dirname(output_yaml)
    if out_dir and not os.path.exists(out_dir):
        os.makedirs(out_dir, exist_ok=True)

    # Write results to YAML
    with open(output_yaml, "w") as yf:
        yaml.safe_dump(results, yf, default_flow_style=False)

    print(f"\nAll sums written to '{output_yaml}'.")


if __name__ == "__main__":
    if len(sys.argv) != 2:
        print("Usage: python sum_all_weights_with_config.py /path/to/output.yaml")
        sys.exit(1)

    output_yaml = sys.argv[1]

    config = {
        "TTto2L2Nu": {
            "nominal": "/data/dust/user/pgadow/btv/phys_btag/sfb-ttkinfit/arrays/arrays_sf_ttdilep_kin_MC_Summer22_2022_sf_ttdilep_ki/nominal/TTto2L2Nu_TuneCP5_13p6TeV_powheg-pythia8",
            "systematics": {
                "JESUp":   "/data/dust/user/pgadow/btv/phys_btag/sfb-ttkinfit/arrays/arrays_sf_ttdilep_kin_MC_Summer22_2022_sf_ttdilep_ki/JESUp/TTto2L2Nu_TuneCP5_13p6TeV_powheg-pythia8",
                "JESDown": "/data/dust/user/pgadow/btv/phys_btag/sfb-ttkinfit/arrays/arrays_sf_ttdilep_kin_MC_Summer22_2022_sf_ttdilep_ki/JESDown/TTto2L2Nu_TuneCP5_13p6TeV_powheg-pythia8",
                "JERUp":   "/data/dust/user/pgadow/btv/phys_btag/sfb-ttkinfit/arrays/arrays_sf_ttdilep_kin_MC_Summer22_2022_sf_ttdilep_ki/JERUp/TTto2L2Nu_TuneCP5_13p6TeV_powheg-pythia8",
                "JERDown": "/data/dust/user/pgadow/btv/phys_btag/sfb-ttkinfit/arrays/arrays_sf_ttdilep_kin_MC_Summer22_2022_sf_ttdilep_ki/JERDown/TTto2L2Nu_TuneCP5_13p6TeV_powheg-pythia8",
                "TTto2L2Nu_Hdamp-158_TuneCP5_13p6TeV_powheg-pythia8": "/data/dust/user/pgadow/btv/phys_btag/sfb-ttkinfit/arrays/arrays_sf_ttdilep_kin_syst_MC_Summer22_2022_sf_ttdilep_ki/nominal/TTto2L2Nu_Hdamp-158_TuneCP5_13p6TeV_powheg-pythia8",
                "TTto2L2Nu_Hdamp-418_TuneCP5_13p6TeV_powheg-pythia8": "/data/dust/user/pgadow/btv/phys_btag/sfb-ttkinfit/arrays/arrays_sf_ttdilep_kin_syst_MC_Summer22_2022_sf_ttdilep_ki/nominal/TTto2L2Nu_Hdamp-418_TuneCP5_13p6TeV_powheg-pythia8",
                "TTto2L2Nu_MT-171p5_TuneCP5_13p6TeV_powheg-pythia8": "/data/dust/user/pgadow/btv/phys_btag/sfb-ttkinfit/arrays/arrays_sf_ttdilep_kin_syst_MC_Summer22_2022_sf_ttdilep_ki/nominal/TTto2L2Nu_MT-171p5_TuneCP5_13p6TeV_powheg-pythia8",
                "TTto2L2Nu_MT-175p5_TuneCP5_13p6TeV_powheg-pythia8": "/data/dust/user/pgadow/btv/phys_btag/sfb-ttkinfit/arrays/arrays_sf_ttdilep_kin_syst_MC_Summer22_2022_sf_ttdilep_ki/nominal/TTto2L2Nu_MT-175p5_TuneCP5_13p6TeV_powheg-pythia8",
                "TTto2L2Nu_TuneCP5Down_13p6TeV_powheg-pythia8": "/data/dust/user/pgadow/btv/phys_btag/sfb-ttkinfit/arrays/arrays_sf_ttdilep_kin_syst_MC_Summer22_2022_sf_ttdilep_ki/nominal/TTto2L2Nu_TuneCP5Down_13p6TeV_powheg-pythia8",
                "TTto2L2Nu_TuneCP5Up_13p6TeV_powheg-pythia8": "/data/dust/user/pgadow/btv/phys_btag/sfb-ttkinfit/arrays/arrays_sf_ttdilep_kin_syst_MC_Summer22_2022_sf_ttdilep_ki/nominal/TTto2L2Nu_TuneCP5Up_13p6TeV_powheg-pythia8",
                # add other systematics as needed…
            }
        }
        # Add additional processes here…
    }

    main(config, output_yaml)
