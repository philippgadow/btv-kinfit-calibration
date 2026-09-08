#!/usr/bin/env python3
"""Compute per-sample normalisation factors for minor (non-ttbar) MC backgrounds
used as *fixed* templates in the kinematic-fit b-tag SF measurement.

The template fit is insensitive to the overall MC normalisation (only the flavour
composition and shapes matter), so a fixed background must enter at the correct
level *relative to the ttbar templates*:

    s_m = (xsec_m / sumw_m) / (xsec_tt / sumw_tt)

with cross sections from the BTVNanoCommissioning xsection database and
sumw = sum of ``TotalEventWeight`` (generator weight) over each sample's array
files. The result is written as a YAML consumed by
``sfb_template_lib.py --minor_norm_yaml`` (and the HTCondor template
worker), which multiplies each minor sample's per-event weight by ``s_m``.
"""
import argparse
import importlib.util
import os
import re
import sys

import ROOT
import yaml

# Array files are named <uuid>_<n>.root by the runner; skip merged/BDT files.
UUID_RE = re.compile(
    r"^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}_[0-9]+\.root$"
)


def load_xsections(xsec_py):
    """Import a BTVNanoCommissioning ``xsection*.py`` file and return
    {process_name: cross_section_in_pb} (applying an optional kFactor)."""
    spec = importlib.util.spec_from_file_location(
        "xsec_mod_" + os.path.basename(xsec_py).replace(".", "_"), xsec_py
    )
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    table = {}
    for obj in getattr(mod, "xsection", []):
        name = obj.get("process_name")
        if not name:
            continue
        try:
            xs = float(obj.get("cross_section"))
        except (TypeError, ValueError):
            continue
        kf = obj.get("kFactor")
        if kf not in (None, "", 0, "0"):
            try:
                xs *= float(kf)
            except (TypeError, ValueError):
                pass
        table[name] = xs
    return table


def sum_totaleventweight(directory):
    """Sum the single leaf of the ``TotalEventWeight`` tree over all UUID .root
    files in ``directory`` (= sum of generator weights over the full sample)."""
    total = 0.0
    if not os.path.isdir(directory):
        print(f"  [WARN] not a directory: {directory}")
        return total
    for fn in sorted(os.listdir(directory)):
        if not fn.endswith(".root") or not UUID_RE.match(fn):
            continue
        f = ROOT.TFile.Open(os.path.join(directory, fn), "READ")
        if not f or f.IsZombie():
            print(f"  [WARN] cannot open {fn}")
            if f:
                f.Close()
            continue
        tew = f.Get("TotalEventWeight")
        if tew:
            leaves = tew.GetListOfLeaves()
            if leaves.GetEntries() > 0:
                leaf = leaves.At(0)
                for i in range(tew.GetEntries()):
                    tew.GetEntry(i)
                    total += leaf.GetValue()
        f.Close()
    return total


def main():
    p = argparse.ArgumentParser(
        description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter
    )
    p.add_argument(
        "--minor-arrays", required=True,
        help="minor arrays 'nominal' directory containing <SAMPLE>/ subdirs",
    )
    p.add_argument(
        "--ttbar-arrays", required=True,
        help="ttbar nominal sample directory (for sumw_tt)",
    )
    p.add_argument(
        "--tt-sample", required=True,
        help="ttbar sample process name (cross-section key)",
    )
    p.add_argument(
        "--xsection", required=True, nargs="+",
        help="path(s) to BTVNanoCommissioning xsection*.py file(s)",
    )
    p.add_argument("--out", required=True, help="output YAML path")
    args = p.parse_args()

    ROOT.gROOT.SetBatch(True)

    xs = {}
    for xp in args.xsection:
        if not os.path.isfile(xp):
            print(f"  [WARN] xsection file not found, skipping: {xp}")
            continue
        xs.update(load_xsections(xp))
    print(f"Loaded {len(xs)} cross sections")

    if args.tt_sample not in xs:
        sys.exit(f"ERROR: ttbar sample '{args.tt_sample}' not found in xsection DB")
    xsec_tt = xs[args.tt_sample]
    sumw_tt = sum_totaleventweight(args.ttbar_arrays)
    if sumw_tt <= 0:
        sys.exit(f"ERROR: sumw_tt <= 0 (from {args.ttbar_arrays})")
    ref = xsec_tt / sumw_tt
    print(f"ttbar {args.tt_sample}: xsec={xsec_tt} sumw={sumw_tt:.6g} xsec/sumw={ref:.6g}")

    out = {
        "ttbar": {"sample": args.tt_sample, "xsec": xsec_tt, "sumw": sumw_tt},
        "minor": {},
    }
    for sample in sorted(os.listdir(args.minor_arrays)):
        sdir = os.path.join(args.minor_arrays, sample)
        if not os.path.isdir(sdir):
            continue
        if sample not in xs:
            print(f"  [WARN] no cross section for '{sample}'; skipping")
            continue
        sumw = sum_totaleventweight(sdir)
        if sumw <= 0:
            print(f"  [WARN] sumw <= 0 for '{sample}'; skipping")
            continue
        s_m = (xs[sample] / sumw) / ref
        out["minor"][sample] = {"xsec": xs[sample], "sumw": sumw, "s_m": s_m}
        print(f"  {sample}: xsec={xs[sample]} sumw={sumw:.6g} s_m={s_m:.6g}")

    out_dir = os.path.dirname(os.path.abspath(args.out))
    if out_dir:
        os.makedirs(out_dir, exist_ok=True)
    with open(args.out, "w") as f:
        yaml.safe_dump(out, f, default_flow_style=False, sort_keys=True)
    print(f"Wrote {args.out} with {len(out['minor'])} minor samples")


if __name__ == "__main__":
    main()
