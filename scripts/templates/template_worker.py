#!/usr/bin/env python3
"""
HTCondor worker for parallel template creation.

Self-contained script that processes a single key (or a chunk of events
for a key) and produces a ROOT file with the filled histograms.  Designed
to run as an HTCondor job on the DESY bird cluster with LCG_104.

Usage:
    python3 template_worker.py --config job_config.json
"""
import argparse
import json
import os
import sys
import gc
import time
import logging

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s  %(levelname)-8s  %(message)s",
    datefmt="%H:%M:%S",
)
logger = logging.getLogger(__name__)

import ROOT

ROOT.gROOT.SetBatch(True)
ROOT.PyConfig.IgnoreCommandLineOptions = True
ROOT.TH1.AddDirectory(False)

# ── helpers (copied from sfb_template_lib.py) ──────────────────────


def _as_float(val, default=1.0):
    try:
        return float(val)
    except Exception:
        pass
    for getter in (lambda v: v[0], lambda v: v.at(0), lambda v: v.front()):
        try:
            return float(getter(val))
        except Exception:
            continue
    return float(default)


def _len_seq(v):
    try:
        return len(v)
    except Exception:
        try:
            return int(v.size())
        except Exception:
            return 0


def _get_seq(v, i):
    try:
        return v[i]
    except Exception:
        return v.at(i)


# ── constants (must match sfb_template_lib.py) ─────────────────────

SLICEVAR = "jetpt"
# pT slice binning — imported from the shared module so the workers cannot drift
# from the parent process. The worker is launched by absolute path on the shared
# filesystem, so resolving the path relative to this file works on the batch
# node too. LOWPT is passed through the job environment by
# 07a_submit_templates_condor.sh.
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
from sfb_binning import SLICEBINS  # noqa: E402

SYSTS_PER_KEY = {
    "data": [""],
    "mc": [
        "",
        "pileupup",
        "pileupdn",
        "isrDefup",
        "isrDefdn",
        "fsrDefup",
        "fsrDefdn",
        "PDFdn",
        "PDFup",
        "aSdn",
        "aSup",
        "muRdn",
        "muRup",
        "muFdn",
        "muFup",
    ],
    "mcjesup": ["jesup"],
    "mcjesdn": ["jesdn"],
    "mcjerup": ["jerup"],
    "mcjerdn": ["jerdn"],
    "mcmassup": ["massup"],
    "mcmassdn": ["massdn"],
    "mctuneup": ["tuneup"],
    "mctunedn": ["tunedn"],
    "mchdampup": ["hdampup"],
    "mchdampdn": ["hdampdn"],
    # Minor (non-ttbar) backgrounds: fixed template, nominal only.
    "minor": [""],
}

_WEIGHT_MAP = {
    "pileupup": "weight_syst_puweightUp",
    "pileupdn": "weight_syst_puweightDown",
    "isrDefdn": "weight_syst_UEPS_ISRDown",
    "isrDefup": "weight_syst_UEPS_ISRUp",
    "fsrDefdn": "weight_syst_UEPS_FSRDown",
    "fsrDefup": "weight_syst_UEPS_FSRUp",
    "PDFdn": "weight_syst_PDF_weightDown",
    "PDFup": "weight_syst_PDF_weightUp",
    "aSdn": "weight_syst_aS_weightDown",
    "aSup": "weight_syst_aS_weightUp",
    "PDFaSdn": "weight_syst_PDFaS_weightDown",
    "PDFaSup": "weight_syst_PDFaS_weightUp",
    "muRdn": "weight_syst_scalevar_muRDown",
    "muRup": "weight_syst_scalevar_muRUp",
    "muFdn": "weight_syst_scalevar_muFDown",
    "muFup": "weight_syst_scalevar_muFUp",
    # ttbar reweighting (weight-based). Must stay in sync with
    # sfb_template_lib._weight_name_for_syst and the datacard systematics.
    "topptup": "weight_syst_ttbar_weightUp",
    "topptdn": "weight_syst_ttbar_weightDown",
    "bfragBLup": "weight_syst_bfragBLUp",
    "bfragBLdn": "weight_syst_bfragBLDown",
    "bfragPetersonup": "weight_syst_bfragPetersonUp",
    "bfragPetersondn": "weight_syst_bfragPetersonDown",
    "bdecayup": "weight_syst_bdecayUp",
    "bdecaydn": "weight_syst_bdecayDown",
    "cfragBLup": "weight_syst_cfragBLUp",
    "cfragBLdn": "weight_syst_cfragBLDown",
    "cfragPetersonup": "weight_syst_cfragPetersonUp",
    "cfragPetersondn": "weight_syst_cfragPetersonDown",
    "cdecayup": "weight_syst_cdecayUp",
    "cdecaydn": "weight_syst_cdecayDown",
    # hdamp ML weight (used when --hdamp-source=weight or both)
    "hdampup": "weight_syst_hdampMLUp",
    "hdampdn": "weight_syst_hdampMLDown",
}


def _weight_name_for_syst(systVar):
    return _WEIGHT_MAP.get(systVar, "weight")


# ── histogram creation ────────────────────────────────────────────────────


def _is_ctag(taggerDef):
    return isinstance(taggerDef, dict) and taggerDef.get("mode") == "ctag"


def create_histograms(key, taggerDef, var, varRange, relevant_systs=None):
    """Create the empty histograms that this key will fill."""
    nOPs = (len(taggerDef["wps"]) + 1) if _is_ctag(taggerDef) else len(taggerDef) - 2
    histos = {}
    if relevant_systs is None:
        relevant_systs = SYSTS_PER_KEY[key]

    # Only create histograms for flavours this key can fill
    if key == "data":
        flavors = ["data"]
    elif key == "minor":
        flavors = ["minor"]
    else:
        flavors = ["b", "c", "other"]

    base = ROOT.TH1D(
        f"bh_{var}",
        ";Discriminator;Jets",
        30,
        varRange[0],
        varRange[0] + 3 * (varRange[1] - varRange[0]),
    )
    base.SetDirectory(0)
    base.Sumw2(0)

    for flav in flavors:
        systs_here = [""] if flav == "data" else relevant_systs
        for islice in range(len(SLICEBINS[SLICEVAR])):
            # inclusive per slice (for njets == 2)
            for systVar in systs_here:
                hkey = f"{flav}_slice{islice}_{systVar}"
                histos[hkey] = ROOT.TH1D(
                    hkey, ";Discriminator;Jets", 50, varRange[0], varRange[1]
                )
                histos[hkey].SetDirectory(0)

            # pass0
            for systVar in systs_here:
                hname = f"{flav}_pass0_slice{islice}{systVar}"
                histos[hname] = base.Clone(hname)
                histos[hname].SetDirectory(0)
                histos[hname].Sumw2(0)

            # pass / fail per operating point
            for i in range(1, nOPs):
                for status in ["pass", "fail"]:
                    for systVar in systs_here:
                        hname = f"{flav}_{status}{i}_slice{islice}{systVar}"
                        histos[hname] = base.Clone(hname)
                        histos[hname].SetDirectory(0)
                        histos[hname].Sumw2(0)

    base = None
    gc.collect()
    return histos


# ── filling logic (optimised: precomputed lookup tables, no f-strings in hot loop) ─


def _build_lookup_tables(histos, key, taggerDef, relevant_systs=None):
    """Build integer-indexed lookup tables to avoid string formatting in the hot loop.

    Returns
    -------
    flav_list      : list[str]
    slice_bins     : list[tuple]
    systs          : list[str]
    weight_branches: list[str]
    thresholds     : list[float]  – tagger WP thresholds (for op 1 … nOPs-1)
    h_incl         : h_incl[fi][si][islice]  -> TH1D | None  (inclusive, njets==2)
    h_pass0        : h_pass0[fi][si][islice] -> TH1D | None
    h_pf           : h_pf[fi][si][islice][opi][0=fail/1=pass] -> TH1D | None
    """
    systs = relevant_systs if relevant_systs is not None else SYSTS_PER_KEY[key]
    if key == "data":
        flav_list = ["data"]
    elif key == "minor":
        flav_list = ["minor"]
    else:
        flav_list = ["b", "c", "other"]
    slice_bins = SLICEBINS[SLICEVAR]
    n_slices = len(slice_bins)
    n_systs = len(systs)
    # Operating-point thresholds:
    #   btag: list of floats from taggerDef[2:-1]
    #   ctag: list of (CvL, CvB) tuples from taggerDef["wps"].values()
    if _is_ctag(taggerDef):
        thresholds = [(wp["CvL"], wp["CvB"]) for wp in taggerDef["wps"].values()]
    else:
        thresholds = [float(taggerDef[i]) for i in range(2, len(taggerDef) - 1)]
    n_ops = len(thresholds)  # one pass/fail pair per threshold; pass0 handled separately

    weight_branches = [_weight_name_for_syst(sv) for sv in systs]

    # Allocate nested lists (flav × syst × slice [× op × pf])
    nf = len(flav_list)
    h_incl = [[[None] * n_slices for _ in range(n_systs)] for _ in range(nf)]
    h_pass0 = [[[None] * n_slices for _ in range(n_systs)] for _ in range(nf)]
    h_pf = [
        [[[[None, None] for _ in range(n_ops)] for _ in range(n_slices)] for _ in range(n_systs)]
        for _ in range(nf)
    ]

    for fi, flav in enumerate(flav_list):
        for si, systVar in enumerate(systs):
            for islice in range(n_slices):
                h_incl[fi][si][islice] = histos.get(f"{flav}_slice{islice}_{systVar}")
                h_pass0[fi][si][islice] = histos.get(f"{flav}_pass0_slice{islice}{systVar}")
                for opi in range(n_ops):
                    for pfi, status in enumerate(["fail", "pass"]):
                        h_pf[fi][si][islice][opi][pfi] = histos.get(
                            f"{flav}_{status}{opi + 1}_slice{islice}{systVar}"
                        )

    return flav_list, slice_bins, systs, weight_branches, thresholds, h_incl, h_pass0, h_pf


def fill_histograms(
    chain,
    key,
    tagger,
    taggerDef,
    var,
    varRange,
    histos,
    skip_events=0,
    max_events=0,
    relevant_systs=None,
    weight_scale=1.0,
):
    """Fill histograms from *chain* for *key*, optionally for an event sub-range."""
    nentries = chain.GetEntries()
    start = skip_events
    stop = nentries
    if max_events > 0:
        stop = min(nentries, start + max_events)
    total = stop - start

    logger.info(
        "Filling key=%s  entries %d – %d  (%s events)",
        key, start, stop, f"{total:,}",
    )

    # ---- precompute everything possible before the event loop ----
    (
        flav_list, slice_bins, systs, weight_branches, thresholds,
        h_incl, h_pass0, h_pf,
    ) = _build_lookup_tables(histos, key, taggerDef, relevant_systs=relevant_systs)

    is_data = key == "data"
    is_minor = key == "minor"
    is_ctag = _is_ctag(taggerDef)
    n_slices = len(slice_bins)
    n_systs = len(systs)
    n_ops = len(thresholds)
    vMin, vMax = varRange
    vSpan = vMax - vMin

    # Branch names resolved once before the event loop
    if is_ctag:
        _cvl_branch = taggerDef["CvL_branch"]
        _cvb_branch = taggerDef["CvB_branch"]
    else:
        _tagger_branch = tagger

    # Local references for speed
    _getentry = chain.GetEntry
    _getattr = getattr
    _min = min
    _max = max
    _int = int
    _float = float
    _abs = abs

    t0 = time.time()
    processed = 0

    for _i in range(start, stop):
        _getentry(_i)
        processed += 1

        if processed % 500_000 == 0:
            elapsed = time.time() - t0
            rate = processed / elapsed if elapsed > 0 else 0
            logger.info(
                "  [%s] %s / %s events  (%.0f evt/s, %.1f min elapsed)",
                key, f"{processed:,}", f"{total:,}", rate, elapsed / 60,
            )

        jetmult = _getattr(chain, "jetmult")
        jetpt = _getattr(chain, "jetpt")
        if is_ctag:
            cvl_array = _getattr(chain, _cvl_branch)
            cvb_array = _getattr(chain, _cvb_branch)
        else:
            tagger_array = _getattr(chain, _tagger_branch)
        var_array = _getattr(chain, var)

        n_mult = _len_seq(jetmult)
        n_pt = _len_seq(jetpt)
        n_tag = _len_seq(cvl_array if is_ctag else tagger_array)
        n_var = _len_seq(var_array)

        if _min(n_mult, n_pt, n_tag, n_var) == 0:
            continue

        max_jets = _min(n_mult, n_pt, n_tag, n_var)

        # ---- precompute per-event weights (once per syst, not per jet) ----
        if is_data:
            weights = None  # not used
        else:
            weights = []
            for si in range(n_systs):
                try:
                    raww = _getattr(chain, weight_branches[si])
                except AttributeError:
                    raww = 1.0
                # weight_scale carries the per-sample minor normalisation s_m
                # (1.0 for ttbar MC).
                weights.append(_as_float(raww, default=1.0) * weight_scale)

        # ---- flavour (same for all systs, depends only on jet index) ----
        has_flavour = (not is_data) and (not is_minor) and hasattr(chain, "flavour")
        flavour_vec = chain.flavour if has_flavour else None
        flavour_len = _len_seq(flavour_vec) if has_flavour else 0

        for j in range(max_jets):
            njets = _int(_get_seq(jetmult, j))
            if njets < 2 or njets > 4:
                continue

            sliceVarVal = _float(_get_seq(jetpt, j))

            # ---- determine slice FIRST – skip jet if no slice matches ----
            islice = -1
            for s in range(n_slices):
                lo, hi = slice_bins[s]
                if lo < sliceVarVal <= hi:
                    islice = s
                    break
            if islice < 0:
                continue

            varVal0 = _float(_get_seq(var_array, j))

            # ---- flavour index ----
            if is_data or is_minor:
                fi = 0  # single 'data' or 'minor' template
            else:
                fi = 2  # "other"
                if has_flavour and j < flavour_len:
                    fv = _abs(_int(_get_seq(flavour_vec, j)))
                    if fv == 5:
                        fi = 0  # "b"
                    elif fv == 4:
                        fi = 1  # "c"

            normVarVal = _min(vMax, _max(varVal0, vMin))
            normVarValJetBins = normVarVal + vSpan * (njets - 2)

            # ---- precompute pass/fail per operating point (same for all systs) ----
            pf_flags = []
            if is_ctag:
                cvlVal = _float(_get_seq(cvl_array, j))
                cvbVal = _float(_get_seq(cvb_array, j))
                for opi in range(n_ops):
                    cvl_th, cvb_th = thresholds[opi]
                    pf_flags.append(1 if (cvlVal >= cvl_th and cvbVal >= cvb_th) else 0)
            else:
                taggerVal0 = _float(_get_seq(tagger_array, j))
                for opi in range(n_ops):
                    pf_flags.append(1 if taggerVal0 >= thresholds[opi] else 0)

            # ---- fill histograms for each systematic ----
            for si in range(n_systs):
                w = 1.0 if is_data else weights[si]
                if not is_data and w == 0.0:
                    continue

                # inclusive (njets == 2 only)
                if njets == 2:
                    h = h_incl[fi][si][islice]
                    if h is not None:
                        h.Fill(normVarVal, w)

                # pass0
                h = h_pass0[fi][si][islice]
                if h is not None:
                    h.Fill(normVarVal, w)

                # pass / fail per operating point
                pf_row = h_pf[fi][si][islice]
                for opi in range(n_ops):
                    h = pf_row[opi][pf_flags[opi]]
                    if h is not None:
                        h.Fill(normVarValJetBins, w)

    elapsed = time.time() - t0
    rate = processed / elapsed if elapsed > 0 else 0
    logger.info(
        "  [%s] Done: %s events in %.1f s (%.0f evt/s)",
        key, f"{processed:,}", elapsed, rate,
    )


# ── main ──────────────────────────────────────────────────────────────────


def main():
    parser = argparse.ArgumentParser(description="HTCondor worker for template creation")
    parser.add_argument("--config", required=True, help="Path to JSON job config")
    args = parser.parse_args()

    with open(args.config) as f:
        cfg = json.load(f)

    key = cfg["key"]
    files = cfg["files"]
    tagger = cfg["tagger"]
    taggerDef = cfg["taggerDef"]
    var = cfg.get("var", "kindisc")
    varRange = tuple(cfg.get("varRange", [-1, 1]))
    outfile = cfg["outfile"]
    skip_events = cfg.get("skip_events", 0)
    max_events = cfg.get("max_events", 0)
    relevant_systs = cfg.get("systs_for_key", None)
    weight_scale = cfg.get("weight_scale", 1.0)

    logger.info("Worker starting: key=%s, files=%d, skip=%d, max=%d", key, len(files), skip_events, max_events)
    logger.info("Output: %s", outfile)

    # Create histograms
    histos = create_histograms(key, taggerDef, var, varRange, relevant_systs=relevant_systs)
    logger.info("Created %d histograms", len(histos))

    # Build TChain and fill
    ch = ROOT.TChain("Events")
    for fp in files:
        ch.Add(fp)

    fill_histograms(
        ch, key, tagger, taggerDef, var, varRange, histos,
        skip_events=skip_events, max_events=max_events,
        relevant_systs=relevant_systs, weight_scale=weight_scale,
    )

    ch.Reset()
    del ch
    gc.collect()

    # Write output
    os.makedirs(os.path.dirname(outfile), exist_ok=True)
    fout = ROOT.TFile.Open(outfile, "RECREATE")
    fout.cd()
    n_written = 0
    for h in histos.values():
        h.Write()
        n_written += 1
    fout.Close()

    logger.info("Wrote %d histograms to %s", n_written, outfile)
    histos.clear()
    gc.collect()
    return 0


if __name__ == "__main__":
    sys.exit(main())
