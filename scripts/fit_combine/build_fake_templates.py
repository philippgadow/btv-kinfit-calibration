#!/usr/bin/env python3
"""
Build a data-driven fake-lepton template from the same-sign (SS) control region.
(only needed for non-standard low pt scale factors below 30 GeV)

The measurement region requires an opposite-sign e-mu pair. Events where one
lepton is a misidentified jet (non-prompt, typically from a heavy-flavour decay)
carry no charge correlation, so they populate same-sign at a comparable rate.
Inverting the charge requirement therefore isolates them:

    N_fake(OS) = R * ( N_SS(data) - N_SS(prompt MC) )

where the prompt-MC subtraction removes genuine same-sign events (WZ, ZZ, and
electron charge mis-identification) and R is the OS/SS transfer factor.

SCOPE -- low-pT slices only. The fake contribution is a few percent everywhere,
but only in the lowest pT bins is it comparable to the b-jet yield that
constrains SF_b (at 15-20 GeV non-b is ~79% of the sample). Above 30 GeV the
b-jets dominate and the fit absorbs the fake contribution without bias, so the
template is deliberately not applied there -- adding a free component where it
is not needed only introduces degeneracy with SF_b.

The template is FIXED, not floating: a freely-normalised fake component is
degenerate with SF_b (both scale the pass/fail balance), and the fit will trade
one against the other without a preferred value.
"""
import argparse
import glob
import os
import sys

import numpy as np
import uproot

# pT slices carrying the fake template. Indices match sfb_binning SLICEBINS_LIST
# under LOWPT=true: 0 -> (15,20), 1 -> (20,30).
LOWPT_SLICES = (0, 1)
NKD = 10          # kindisc bins, matching the datacard binning
NJET_BLOCKS = 3   # njets = 2, 3, 4


def _accumulate(paths, wp_cut, pt_lo, pt_hi, weighted):
    """Fill (pass, fail) histograms of 30 bins = 3 njet blocks x 10 kindisc."""
    hp = np.zeros(NJET_BLOCKS * NKD)
    hf = np.zeros(NJET_BLOCKS * NKD)
    for path in paths:
        try:
            tree = uproot.open(path)["Events"]
        except Exception:
            continue
        need = ["kindisc", "jetpt", "njetpt", "btagUParTAK4B"]
        if not all(b in tree.keys() for b in need):
            continue
        kd = tree["kindisc"].array(library="np")
        pt = tree["jetpt"].array(library="np")
        nj = tree["njetpt"].array(library="np")
        tg = tree["btagUParTAK4B"].array(library="np")
        wt = tree["weight"].array(library="np") if weighted and "weight" in tree.keys() else None
        for i in range(len(kd)):
            n = int(nj[i])
            if not (2 <= n <= 4):
                continue
            pt_i = np.atleast_1d(pt[i])
            # kindisc is a fixed-width array (padded); truncate to the real jets
            kd_i = np.atleast_1d(kd[i])[: len(pt_i)]
            tg_i = np.atleast_1d(tg[i])
            w = float(wt[i]) if wt is not None else 1.0
            block = n - 2
            for j in range(min(len(pt_i), len(kd_i), len(tg_i))):
                if not (np.isfinite(kd_i[j]) and np.isfinite(pt_i[j])):
                    continue
                if not (pt_lo <= pt_i[j] < pt_hi):
                    continue
                kb = int(np.clip((kd_i[j] + 1.0) / (2.0 / NKD), 0, NKD - 1))
                idx = block * NKD + kb
                if tg_i[j] > wp_cut:
                    hp[idx] += w
                else:
                    hf[idx] += w
    return hp, hf


def _find_sample_dir(base, sample):
    """Locate a sample's RAW array directory under `base`, e.g.
    arrays_hists_ss_MC/nominal/<sample>. That tree holds TotalEventWeight."""
    hits = glob.glob(os.path.join(base, "*", "nominal", sample))
    return hits[0] if hits else None


def build(ss_data_dir, ss_mc_specs, wp_cuts, slicebins, transfer_factor):
    """Return {(wp, islice): (pass, fail)} fake templates."""
    data_files = sorted(glob.glob(os.path.join(ss_data_dir, "*.root")))
    n_mc = sum(len(s["files"]) for s in ss_mc_specs)
    print(f"  SS data files: {len(data_files)},  SS prompt-MC files: {n_mc} "
          f"across {len(ss_mc_specs)} samples")

    out = {}
    for wp, cut in enumerate(wp_cuts, start=1):
        for islice in LOWPT_SLICES:
            if islice >= len(slicebins):
                continue
            lo, hi = slicebins[islice]
            dp, df = _accumulate(data_files, cut, lo, hi, weighted=False)
            # Each prompt sample is scaled by its OWN xsec*lumi/sumw. Summing raw
            # generator weights across samples and applying one global factor is
            # wrong: ttbar, WW and ZZ have completely different xsec/sumw, so a
            # single constant misweights every sample but one. The factors are
            # pure bookkeeping -- derived from the xsection database and the
            # TotalEventWeight trees -- so this is reproducible from the repo and
            # independent of any fitted or post-global_sf quantity.
            mp = np.zeros_like(dp)
            mf = np.zeros_like(df)
            for spec in ss_mc_specs:
                sp, sf_ = _accumulate(spec["files"], cut, lo, hi, weighted=True)
                mp += sp * spec["scale"]
                mf += sf_ * spec["scale"]
            # Prompt-subtract, floor at zero (a negative fake yield is unphysical
            # and would confuse Combine), then apply the OS/SS transfer factor.
            fp = np.clip(dp - mp, 0.0, None) * transfer_factor
            ff = np.clip(df - mf, 0.0, None) * transfer_factor
            out[(wp, islice)] = (fp, ff)
            tot = fp.sum() + ff.sum()
            rate = fp.sum() / tot if tot > 0 else 0.0
            print(f"    wp{wp} slice{islice} [{lo},{hi}] GeV: "
                  f"SS data={dp.sum()+df.sum():>8,.0f}  prompt={mp.sum()+mf.sum():>8,.0f}  "
                  f"fake={tot:>8,.0f}  tag rate={rate:.3f}")
    return out


def main():
    ap = argparse.ArgumentParser(description=__doc__,
                                 formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--ss-data", required=True, help="Directory of BDT-scored SS data files")
    ap.add_argument("--ss-mc", nargs="*", default=[],
                    help="BDT-scored SS prompt-MC files as SAMPLE=path pairs (or bare "
                         "paths whose basename gives the sample name). Names must match "
                         "the xsection database.")
    ap.add_argument("--ss-mc-arrays", default=None,
                    help="Base dir of the RAW same-sign MC arrays (holding TotalEventWeight); "
                         "sumw is summed from there per sample.")
    ap.add_argument("--xsection", nargs="+", default=None,
                    help="BTVNanoCommissioning xsection*.py file(s) -- the same source "
                         "compute_minor_norm.py uses.")
    ap.add_argument("--lumi", type=float, default=None, help="Integrated luminosity (pb^-1)")
    ap.add_argument("--tagger-json", required=True)
    ap.add_argument("--tagger-key", default="btagUParTAK4B")
    ap.add_argument("--transfer-factor", type=float, default=1.0,
                    help="OS/SS transfer factor R. Fakes carry no charge correlation, "
                         "so R=1 is the natural default; vary it as a systematic.")
    ap.add_argument("-o", "--output", required=True, help="Output ROOT file")
    args = ap.parse_args()

    import json
    import sys
    sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
    os.environ.setdefault("LOWPT", "true")
    from sfb_binning import SLICEBINS_LIST as slicebins  # noqa: E402

    tj = json.load(open(args.tagger_json))
    entry = tj[args.tagger_key]
    wp_cuts = [float(x) for x in entry[2:7]]
    print(f"  WP cuts: {wp_cuts}")

    # Per-sample prompt normalisation: xsec * lumi / sumw. All bookkeeping read
    # from the repo -- no fitted quantity, nothing calibrated against a
    # post-global_sf yield -- so the numbers are reproducible.
    ss_mc_specs = []
    if args.ss_mc:
        if not (args.ss_mc_arrays and args.xsection and args.lumi):
            ap.error("--ss-mc requires --ss-mc-arrays, --xsection and --lumi so that "
                     "each sample's xsec*lumi/sumw can be derived")
        sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)),
                                        "..", "fit_roofit"))
        from compute_minor_norm import load_xsections, sum_totaleventweight  # noqa: E402
        xsec_table = {}
        for xp in args.xsection:
            if os.path.isfile(xp):
                xsec_table.update(load_xsections(xp))
        print(f"  cross sections loaded: {len(xsec_table)} processes")
        for item in args.ss_mc:
            # strip(): a stray space from shell argument construction would
            # otherwise make every lookup miss and silently zero the subtraction.
            name, _, path = item.strip().partition("=")
            if not path:
                path, name = name, os.path.basename(name).replace("_BDT.root", "")
            if name not in xsec_table:
                print(f"    [WARN] no cross section for '{name}' -- skipped")
                continue
            arr_dir = _find_sample_dir(args.ss_mc_arrays, name)
            if arr_dir is None:
                print(f"    [WARN] no SS array dir for '{name}' -- skipped")
                continue
            sumw = sum_totaleventweight(arr_dir)
            if sumw <= 0:
                print(f"    [WARN] sumw<=0 for '{name}' -- skipped")
                continue
            scale = xsec_table[name] * args.lumi / sumw
            ss_mc_specs.append({"name": name, "files": [path], "scale": scale})
            print(f"    {name[:44]:44s} xsec={xsec_table[name]:>10.4g} "
                  f"sumw={sumw:>12.6g} scale={scale:.6e}")

        # Fail loudly. Without prompt subtraction the "fakes" template is just
        # the raw same-sign yield -- roughly double the truth -- and nothing
        # downstream would reveal it.
        if not ss_mc_specs:
            ap.error("--ss-mc was given but no sample resolved to a cross section and "
                     "sumw; refusing to build templates with zero prompt subtraction")

    tpl = build(args.ss_data, ss_mc_specs, wp_cuts, slicebins, args.transfer_factor)

    import ROOT
    ROOT.gROOT.SetBatch(True)
    fout = ROOT.TFile.Open(args.output, "RECREATE")
    for (wp, islice), (fp, ff) in sorted(tpl.items()):
        for tag, arr in (("pass", fp), ("fail", ff)):
            h = ROOT.TH1D(f"fakes_{tag}{wp}_slice{islice}", "fakes",
                          len(arr), 0, len(arr))
            for i, v in enumerate(arr):
                h.SetBinContent(i + 1, max(float(v), 1e-6))
                h.SetBinError(i + 1, max(float(np.sqrt(abs(v))), 1e-6))
            h.Write()
    fout.Close()
    print(f"  wrote {len(tpl)} (wp, slice) fake templates -> {args.output}")


if __name__ == "__main__":
    main()
