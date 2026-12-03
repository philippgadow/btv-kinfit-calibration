#!/usr/bin/env python3
import os
import re
import sys
import ROOT
import yaml


def _filter_systematics_by_jes_scheme(syst_dict, jes_scheme):
    """Filter JES-related entries according to the chosen JES scheme.

    - total:   keep JES/JESTotal, drop JESRegrouped_*
    - reduced: keep JESRegrouped_*, drop JES/JESTotal
    """
    if not isinstance(syst_dict, dict):
        return {}

    if jes_scheme == "total":
        keep = {}
        for k, v in syst_dict.items():
            if str(k).startswith("JESRegrouped_"):
                continue
            keep[k] = v
        return keep

    if jes_scheme == "reduced":
        keep = {}
        for k, v in syst_dict.items():
            kstr = str(k)
            if kstr.startswith("JESTotal") or kstr in ("JESUp", "JESDown"):
                continue
            keep[k] = v
        return keep

    return dict(syst_dict)


def get_tree(root_file, tree_name):
    """Return a TTree object if it exists in the ROOT file, otherwise None."""
    obj = root_file.Get(tree_name)
    if not obj or not isinstance(obj, ROOT.TTree):
        return None
    return obj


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
        has_events = bool(get_tree(f, "Events"))
        if has_events:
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


def _expand_paths(node):
    """Expand ${VAR} in every string of the config (e.g. ${BASEDIR_ARRAYS}).

    An unset variable would leave a literal '$' in the path, which then only
    shows up as a 'directory not found' warning and a silent 0.0 sum, so fail
    loudly instead.
    """
    if isinstance(node, dict):
        return {k: _expand_paths(v) for k, v in node.items()}
    if isinstance(node, list):
        return [_expand_paths(v) for v in node]
    if isinstance(node, str):
        expanded = os.path.expandvars(node)
        if "$" in expanded:
            raise SystemExit(f"ERROR: unset environment variable in config path: {node}\n"
                             f"       (source 000_common.sh, which exports BASEDIR_ARRAYS)")
        return expanded
    return node


def main(config, output_yaml, jes_scheme="total"):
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
        syst_dict = _filter_systematics_by_jes_scheme(syst_dict, jes_scheme)
        results[process]["systematics"] = {}

        if syst_dict is None: continue
        for syst_name, syst_dir in syst_dict.items():
            if syst_name is None: pass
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
    import argparse

    parser = argparse.ArgumentParser(description="Sum event weights from ROOT files using a config YAML.")
    parser.add_argument("output_yaml", type=str, help="Path to output YAML file.")
    parser.add_argument("--config", type=str, required=True, help="Path to config YAML file describing processes and directories.")
    parser.add_argument("--jes-scheme", dest="jes_scheme", default="reduced", choices=["total", "reduced"],
                        help="JES scheme for event-yield export: 'total' or 'reduced'. Default: reduced.")
    args = parser.parse_args()

    output_yaml = args.output_yaml

    # Load config from YAML file
    with open(args.config, "r") as cf:
        config = yaml.safe_load(cf)
    config = _expand_paths(config)

    main(config, output_yaml, jes_scheme=args.jes_scheme)
