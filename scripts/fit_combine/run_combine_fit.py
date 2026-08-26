#!/usr/bin/env python3
"""
Run CMS Combine fits for all (WP, pT-slice) datacards and extract SF_b.

For each datacard:
  1. text2workspace.py to create the workspace
  2. combine -M MultiDimFit for the nominal fit (POI = SF_b)
  3. combine -M MultiDimFit --algo=singles for MINOS-like uncertainties
  4. Optionally run pre-fit/post-fit diagnostics (FitDiagnostics)

Results are saved as JSON per (WP, slice) and a combined summary JSON.
"""
import argparse
import glob
import json
import os
import subprocess
import sys


# pT slice binning — shared with create_datacards.py and the template step.
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..'))
from sfb_binning import SLICEBINS_LIST as SLICEBINS  # noqa: E402

FREEZE_ALL_NUISANCES = '--freezeParameters allConstrainedNuisances'


def parse_shape_nuisances_from_datacard(dc_path):
    """Return nuisance names from a datacard's systematic lines.

    Both 'shape' and 'lnN' rows are collected. The impact scan below shifts each
    nuisance by +-1 sigma and records how SF_b moves, and a normalisation
    nuisance moves it just as a shape one does -- reading only 'shape' rows would
    silently drop the fake-normalisation uncertainty from the systematic budget
    while it still floats in the fit.
    """
    nuis = []
    with open(dc_path) as f:
        for line in f:
            s = line.strip()
            if not s or s.startswith('#'):
                continue
            toks = s.split()
            if len(toks) >= 2 and toks[1] in ('shape', 'lnN'):
                nuis.append(toks[0])
    return nuis


def run_cmd(cmd, cwd=None, check=True):
    """Run a shell command and return stdout."""
    print(f'  $ {cmd}')
    result = subprocess.run(cmd, shell=True, cwd=cwd,
                            capture_output=True, text=True)
    if result.returncode != 0 and check:
        print(f'  STDERR: {result.stderr}')
        print(f'  STDOUT: {result.stdout}')
        raise RuntimeError(f'Command failed (exit {result.returncode}): {cmd}')
    return result.stdout, result.stderr


def find_crossing(sf_arr, dnll_arr, center_idx, direction):
    """Find SF_b where deltaNLL crosses 0.5, searching outward from center_idx."""
    n = len(sf_arr)
    indices = range(center_idx - 1, -1, -1) if direction == 'down' else range(center_idx + 1, n)
    prev_sf, prev_dnll = sf_arr[center_idx], dnll_arr[center_idx]
    for idx in indices:
        sf, dnll = sf_arr[idx], dnll_arr[idx]
        if dnll >= 0.5:
            frac = (0.5 - prev_dnll) / (dnll - prev_dnll)
            return prev_sf + frac * (sf - prev_sf)
        prev_sf, prev_dnll = sf, dnll
    return None


def run_single_fit(dc_path, meta, outdir, do_diagnostics=False, active_syst_names=None):
    """
    Run Combine for one datacard.

    Returns dict with fit results:
      sf_b, sf_b_err_up, sf_b_err_down, fit_status, ...
    """
    wp = meta['wp']
    islice = meta['islice']
    tag = f'wp{wp}_slice{islice}'
    fit_dir = os.path.join(outdir, tag)
    os.makedirs(fit_dir, exist_ok=True)

    dc_basename = os.path.basename(dc_path)
    dc_dir = os.path.dirname(os.path.abspath(dc_path))

    # Copy datacard and shapes to fit directory (combine needs them together)
    shapes_file = os.path.join(dc_dir, f'shapes_{tag}.root')
    os.system(f'cp -f {dc_path} {fit_dir}/')
    os.system(f'cp -f {shapes_file} {fit_dir}/')

    ws_name = f'workspace_{tag}.root'
    eff_b = meta['eff_b_mc']
    model_path = os.path.abspath('scripts/fit_combine/sfb_model.py')
    model_dir = os.path.dirname(model_path)
    sf_b_max = min(1.5, 0.999 / eff_b) if eff_b > 0 else 1.5
    sf_b_range = f'SF_b=0.0,{sf_b_max:.5f}'

    # If the datacard floats the non-b normalisation (SF_nonb rateParam), track it
    # so its best-fit value ends up in the output tree/result.
    float_nonb = meta.get('float_nonb', False)
    track_arg = '--trackParameters SF_nonb ' if float_nonb else ''

    # Step 1: text2workspace with custom physics model
    run_cmd(
        f'PYTHONPATH={model_dir}:$PYTHONPATH '
        f'text2workspace.py {dc_basename} '
        f'-P sfb_model:SFbModel --PO eff_b={eff_b:.8f} '
        f'-o {ws_name}',
        cwd=fit_dir)

    result = {
        'wp': wp, 'islice': islice,
        'pt_lo': meta['pt_lo'], 'pt_hi': meta['pt_hi'],
        'eff_b_mc': meta['eff_b_mc'],
        # Provenance: record whether the minor (non-ttbar) background was in the
        # fit, so it is auditable from the results file alone.
        'has_minor': meta.get('has_minor', False),
        'n_minor_pass': meta.get('n_minor_pass', 0.0),
        'n_minor_fail': meta.get('n_minor_fail', 0.0),
    }

    # Step 2: Best-fit value (algo=none)
    bestfit_cmd = (
        f'combine -M MultiDimFit {ws_name} '
        f'--algo none '
        f'--redefineSignalPOIs SF_b '
        f'{FREEZE_ALL_NUISANCES} '
        f'--setParameterRanges {sf_b_range} '
        f'--cminDefaultMinimizerStrategy 2 '
        f'--saveWorkspace '
        f'{track_arg}'
        f'-n .{tag}_bestfit '
        f'-v 1'
    )
    run_cmd(bestfit_cmd, cwd=fit_dir, check=False)

    # Step 3: NLL profile scan (algo=grid) starting from the bestfit snapshot.
    bestfit_ws = f'higgsCombine.{tag}_bestfit.MultiDimFit.mH120.root'
    sf_b_scan_lo = 0.5
    sf_b_scan_hi = min(float(sf_b_max), 1.5)
    grid_cmd = (
        f'combine -M MultiDimFit {bestfit_ws} '
        f'--algo grid '
        f'--redefineSignalPOIs SF_b '
        f'--snapshotName MultiDimFit '
        f'--robustFit 1 '
        f'--points 60 '
        f'--setParameterRanges SF_b={sf_b_scan_lo:.5f},{sf_b_scan_hi:.5f} '
        f'--cminDefaultMinimizerStrategy 0 '
        f'-n .{tag}_grid '
        f'-v 0'
    )
    run_cmd(grid_cmd, cwd=fit_dir, check=False)

    # Parse best-fit from the bestfit file
    import ROOT
    ROOT.gROOT.SetBatch(True)

    bestfit_root = os.path.join(fit_dir, f'higgsCombine.{tag}_bestfit.MultiDimFit.mH120.root')
    grid_root = os.path.join(fit_dir, f'higgsCombine.{tag}_grid.MultiDimFit.mH120.root')

    sf_b = 1.0
    sf_b_err_up = 0.0
    sf_b_err_down = 0.0

    # Read best-fit
    if os.path.exists(bestfit_root):
        ff = ROOT.TFile.Open(bestfit_root)
        tree = ff.Get('limit')
        if tree and tree.GetEntries() > 0:
            tree.GetEntry(0)
            sf_b = float(tree.SF_b)
            if float_nonb and tree.GetBranch('trackedParam_SF_nonb'):
                result['sf_nonb'] = float(tree.trackedParam_SF_nonb)
        ff.Close()

    # Read grid NLL scan and find 68% CI (deltaNLL = 0.5 crossing)
    if os.path.exists(grid_root):
        ff = ROOT.TFile.Open(grid_root)
        tree = ff.Get('limit')
        sf_pts = []
        dnll_pts = []
        for i in range(tree.GetEntries()):
            tree.GetEntry(i)
            sf_pts.append(float(tree.SF_b))
            dnll_pts.append(float(tree.deltaNLL))
        ff.Close()
        if sf_pts:
            # Subtract global minimum so deltaNLL is relative to best-fit
            min_dnll = min(dnll_pts)
            dnll_pts = [d - min_dnll for d in dnll_pts]
            # Find best-fit from grid (minimum deltaNLL point)
            imin = dnll_pts.index(min(dnll_pts))
            sf_b_grid = sf_pts[imin]
            # Sort by SF_b for clean interpolation
            pairs = sorted(zip(sf_pts, dnll_pts))
            sf_pts_s = [p[0] for p in pairs]
            dnll_pts_s = [p[1] for p in pairs]
            imin_s = dnll_pts_s.index(min(dnll_pts_s))
            sf_lo = find_crossing(sf_pts_s, dnll_pts_s, imin_s, 'down')
            sf_hi = find_crossing(sf_pts_s, dnll_pts_s, imin_s, 'up')
            if sf_lo is not None:
                sf_b_err_down = sf_b - sf_lo
            if sf_hi is not None:
                sf_b_err_up = sf_hi - sf_b

    result['sf_b'] = sf_b
    result['sf_b_err_up'] = sf_b_err_up
    result['sf_b_err_down'] = sf_b_err_down
    result['sf_b_err_sym'] = 0.5 * (abs(sf_b_err_up) + abs(sf_b_err_down))
    result['fit_status'] = 0 if (sf_b_err_up > 0 or sf_b_err_down > 0) else -1
    print(f'  WP{wp} slice{islice}: SF_b = {sf_b:.4f} +{sf_b_err_up:.4f} / -{sf_b_err_down:.4f}')

    # Optional: FitDiagnostics for pre/post-fit plots
    if do_diagnostics:
        diag_cmd = (
            f'combine -M FitDiagnostics {ws_name} '
            f'--setParameterRanges {sf_b_range} '
            f'--cminDefaultMinimizerStrategy 2 '
            f'--plots '
            f'--saveShapes '
            f'--saveWithUncertainties '
            f'-n .{tag}_diag '
            f'-v 1'
        )
        run_cmd(diag_cmd, cwd=fit_dir, check=False)

    # Step 4: Systematic impacts — exclusive-impact method:
    # freeze all NPs at nominal, vary only the target NP, fit SF_b.
    if active_syst_names is None:
        active_syst_names = parse_shape_nuisances_from_datacard(dc_path)
    syst_shifts = {}
    for syst_name in active_syst_names:
        for direction, val in [('up', 1.0), ('dn', -1.0)]:
            freeze_cmd = (
                f'combine -M MultiDimFit {ws_name} '
                f'--algo none '
                f'--redefineSignalPOIs SF_b '
                f'--setParameterRanges {sf_b_range} '
                f'--setParameters {syst_name}={val} '
                f'--freezeParameters allConstrainedNuisances '
                f'--cminDefaultMinimizerStrategy 2 '
                f'-n .{tag}_{syst_name}_{direction} '
                f'-v 0'
            )
            stdout_s, _ = run_cmd(freeze_cmd, cwd=fit_dir, check=False)

            syst_root = os.path.join(fit_dir,
                f'higgsCombine.{tag}_{syst_name}_{direction}.MultiDimFit.mH120.root')
            if os.path.exists(syst_root):
                fs = ROOT.TFile.Open(syst_root)
                tree_s = fs.Get('limit')
                if tree_s and tree_s.GetEntries() > 0:
                    tree_s.GetEntry(0)
                    sf_syst = float(tree_s.SF_b)
                    syst_shifts[f'{syst_name}{direction}'] = sf_syst - result['sf_b']
                else:
                    syst_shifts[f'{syst_name}{direction}'] = 0.0  # fit failed → no impact
                fs.Close()
            else:
                syst_shifts[f'{syst_name}{direction}'] = 0.0

    result['syst_shifts'] = syst_shifts

    # Save per-point result
    res_path = os.path.join(fit_dir, f'result_{tag}.json')
    with open(res_path, 'w') as rf:
        json.dump(result, rf, indent=2)

    return result


def main():
    parser = argparse.ArgumentParser(description='Run Combine fits for b-tagging SFs')
    parser.add_argument('-d', '--dcdir', required=True, help='Directory containing datacards')
    parser.add_argument('-o', '--outdir', required=True, help='Output directory for fit results')
    parser.add_argument('--nwp', type=int, default=5, help='Number of working points')
    parser.add_argument('--diagnostics', action='store_true', help='Run FitDiagnostics for pre/post-fit plots')
    parser.add_argument('--wp', type=int, default=None, help='Single WP to process (for condor parallelisation)')
    parser.add_argument('--islice', type=int, default=None, help='Single pT slice to process (for condor parallelisation)')
    parser.add_argument('--collect', action='store_true',
                        help='Collect all per-bin result JSONs into combine_results.json (run after all condor jobs finish)')
    parser.add_argument('--hdamp-source', dest='hdamp_source', default='weight',
                        choices=['sample', 'weight', 'both'],
                        help='Source of hdamp uncertainty (must match what was used in create_datacards.py). Default: weight.')
    parser.add_argument('--pdf-mode', dest='pdf_mode', default='split',
                        choices=['combined', 'split'],
                        help='Treatment of PDF+aS uncertainties (must match create_datacards.py). Default: split.')
    parser.add_argument('--jes-scheme', dest='jes_scheme', default='reduced',
                        choices=['total', 'reduced'],
                        help='JES nuisance scheme (must match create_datacards.py). '
                             'Nuisance names are read from datacards, so this is informational. '
                             'Default: reduced.')
    args = parser.parse_args()

    # Build the active syst name list to match what datacards were created with
    from create_datacards import (
        _SYST_PAIRS_BASE, _SYST_HDAMP_SAMPLE, _SYST_HDAMP_WEIGHT,
        _SYST_PDF_COMBINED, _SYST_PDF_SPLIT,
    )
    global _active_syst_names
    active_pairs = list(_SYST_PAIRS_BASE)
    if args.hdamp_source in ('sample', 'both'):
        active_pairs += _SYST_HDAMP_SAMPLE
    if args.hdamp_source in ('weight', 'both'):
        if _SYST_HDAMP_WEIGHT[0] not in active_pairs:
            active_pairs += _SYST_HDAMP_WEIGHT
    active_pairs += _SYST_PDF_SPLIT if args.pdf_mode == 'split' else _SYST_PDF_COMBINED
    _active_syst_names = [s[0] for s in active_pairs]
    print(f'hdamp source: {args.hdamp_source}, PDF mode: {args.pdf_mode}, JES scheme: {args.jes_scheme}')
    print(f'Active systematics for impact scan: {_active_syst_names}')

    os.makedirs(args.outdir, exist_ok=True)

    # ── Collect mode: merge per-bin JSONs → combine_results.json ──────────
    if args.collect:
        all_results = {}
        for wp in range(1, args.nwp + 1):
            all_results[str(wp)] = {}
            for islice in range(len(SLICEBINS)):
                tag = f'wp{wp}_slice{islice}'
                res_path = os.path.join(args.outdir, tag, f'result_{tag}.json')
                if not os.path.exists(res_path):
                    print(f'WARNING: missing {res_path}')
                    continue
                with open(res_path) as rf:
                    all_results[str(wp)][str(islice)] = json.load(rf)
        summary_path = os.path.join(args.outdir, 'combine_results.json')
        with open(summary_path, 'w') as sf:
            json.dump(all_results, sf, indent=2)
        print(f'Collected {sum(len(v) for v in all_results.values())} results → {summary_path}')
        return

    # ── Determine which (wp, slice) pairs to process ──────────────────────
    if args.wp is not None and args.islice is not None:
        pairs = [(args.wp, args.islice)]
    else:
        pairs = [(wp, islice)
                 for wp in range(1, args.nwp + 1)
                 for islice in range(len(SLICEBINS))]

    all_results = {}
    for wp, islice in pairs:
        tag = f'wp{wp}_slice{islice}'
        # Skip if already done
        res_path = os.path.join(args.outdir, tag, f'result_{tag}.json')
        if os.path.exists(res_path):
            print(f'[SKIP] {tag} — result already exists')
            if args.wp is None:  # batch mode: collect existing results
                with open(res_path) as rf:
                    all_results.setdefault(wp, {})[islice] = json.load(rf)
            continue

        dc_path = os.path.join(args.dcdir, f'datacard_{tag}.txt')
        meta_path = os.path.join(args.dcdir, f'meta_{tag}.json')

        if not os.path.exists(dc_path):
            print(f'WARNING: {dc_path} not found, skipping')
            continue

        with open(meta_path) as mf:
            meta = json.load(mf)

        print(f'\n=== WP {wp}, pT [{SLICEBINS[islice][0]}, {SLICEBINS[islice][1]}] GeV ===')
        active_syst_names = parse_shape_nuisances_from_datacard(dc_path)
        print(f'  Datacard nuisances ({len(active_syst_names)}): {active_syst_names}')
        result = run_single_fit(dc_path, meta, args.outdir,
                    do_diagnostics=args.diagnostics,
                    active_syst_names=active_syst_names)
        all_results.setdefault(wp, {})[islice] = result

    # Only write combined results if running all bins (not single-bin condor mode)
    if args.wp is None:
        summary_path = os.path.join(args.outdir, 'combine_results.json')
        json_results = {str(wp): {str(islice): r for islice, r in slices.items()}
                        for wp, slices in all_results.items()}
        with open(summary_path, 'w') as sf:
            json.dump(json_results, sf, indent=2)
        print(f'\nAll results saved to {summary_path}')


if __name__ == '__main__':
    main()
