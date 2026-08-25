#!/usr/bin/env python3
"""
Recompute per-systematic SF impacts using the exclusive-impact method:
substitute ±1σ shape templates one at a time, fit only SF_b via Poisson NLL.

The minor (non-ttbar) background, when present in the shapes files, enters as a
fixed additive term with no SF_b dependence and no systematic variations — the
model must match create_datacards.py, or the recomputed impacts (which overwrite
syst_shifts in combine_results.json and flow into the final POG JSON) are wrong.

Usage:
  python3 scripts/fit_combine/compute_syst_impacts.py \\
      --dcdir  output/combine_datacards/Prompt25_2025 \\
      --fitdir output/combine_fits/Prompt25_2025 \\
      --nwp 5
"""

import argparse
import json
import math
import os
import sys

import numpy as np
import uproot
from scipy.optimize import minimize_scalar

# pT slice binning — shared with create_datacards.py and the template step.
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..'))
from sfb_binning import SLICEBINS_LIST as SLICEBINS  # noqa: E402


def _safe_log(x):
    return np.log(np.maximum(x, 1e-10))


def build_nll(b_pass, b_fail, nonb_pass, nonb_fail, obs_pass, obs_fail, eff_b,
              minor_pass=None, minor_fail=None):
    """
    Build a NLL function of SF_b given the template arrays.
    All arrays must be 1-D with the same length (one entry per histogram bin).

    minor_pass/minor_fail are the optional minor (non-ttbar) background templates.
    They are a *fixed* background: they enter as a constant addend with no SF_b
    dependence, matching a Combine process whose yield scale is 1.
    """
    if minor_pass is None:
        minor_pass = np.zeros_like(b_pass)
    if minor_fail is None:
        minor_fail = np.zeros_like(b_fail)

    def nll(sfb):
        if sfb <= 0:
            return 1e10
        # fail SF from pass/fail balance
        denom = 1.0 - eff_b
        if abs(denom) < 1e-9:
            return 1e10
        sf_fail = (1.0 - sfb * eff_b) / denom
        if sf_fail <= 0:
            return 1e10

        # Expected yields per bin  (templates already in absolute counts)
        exp_pass = b_pass * sfb + nonb_pass + minor_pass
        exp_fail = b_fail * sf_fail + nonb_fail + minor_fail

        exp_pass = np.maximum(exp_pass, 1e-10)
        exp_fail = np.maximum(exp_fail, 1e-10)

        nll_val = (np.sum(exp_pass - obs_pass * _safe_log(exp_pass)) +
                   np.sum(exp_fail - obs_fail * _safe_log(exp_fail)))
        return float(nll_val)

    return nll


def fit_sf(b_pass, b_fail, nonb_pass, nonb_fail, obs_pass, obs_fail, eff_b,
           sf_range=(0.2, 2.0), minor_pass=None, minor_fail=None):
    """Minimize the Poisson NLL over SF_b. Returns (sf_b, converged)."""
    nll_fn = build_nll(b_pass, b_fail, nonb_pass, nonb_fail, obs_pass, obs_fail, eff_b,
                       minor_pass=minor_pass, minor_fail=minor_fail)
    result = minimize_scalar(nll_fn, bounds=sf_range, method='bounded',
                             options={'xatol': 1e-6})
    return float(result.x), result.success


def read_hist(f, name):
    """Read a histogram from an uproot file. Returns numpy array of bin values."""
    try:
        h = f[name]
        vals = h.values()
        return np.array(vals, dtype=float)
    except Exception:
        return None


def process_bin(shapes_path, wp, islice, eff_b, result_central):
    """
    Re-compute all syst impacts for one (wp, islice) bin.
    Returns updated syst_shifts dict.
    """
    if not os.path.exists(shapes_path):
        print(f'  ERROR: shapes file not found: {shapes_path}')
        return {}

    with uproot.open(shapes_path) as f:
        # Read nominal templates
        b_pass_nom    = read_hist(f, 'pass/b')
        b_fail_nom    = read_hist(f, 'fail/b')
        nonb_pass_nom = read_hist(f, 'pass/nonb')
        nonb_fail_nom = read_hist(f, 'fail/nonb')
        obs_pass      = read_hist(f, 'pass/data_obs')
        obs_fail      = read_hist(f, 'fail/data_obs')

        if b_pass_nom is None or b_fail_nom is None or obs_pass is None or obs_fail is None:
            print(f'  ERROR: missing nominal histograms in {shapes_path}')
            return {}

        if nonb_pass_nom is None:
            nonb_pass_nom = np.zeros_like(b_pass_nom)
        if nonb_fail_nom is None:
            nonb_fail_nom = np.zeros_like(b_fail_nom)

        # Minor (non-ttbar) background: a fixed, nominal-only template. Absent in
        # shapes files created without --include-minor, in which case it is zero
        # and the NLL reduces exactly to the ttbar-only case.
        minor_pass = read_hist(f, 'pass/minor')
        minor_fail = read_hist(f, 'fail/minor')
        if minor_pass is None:
            minor_pass = np.zeros_like(b_pass_nom)
        if minor_fail is None:
            minor_fail = np.zeros_like(b_fail_nom)

        # Fit nominal SF (should match the stored result)
        sf_nom, ok = fit_sf(b_pass_nom, b_fail_nom, nonb_pass_nom, nonb_fail_nom,
                            obs_pass, obs_fail, eff_b,
                            minor_pass=minor_pass, minor_fail=minor_fail)
        delta_nom = sf_nom - result_central
        if abs(delta_nom) > 0.05:
            print(f'  WARNING: py-nominal={sf_nom:.4f} vs stored={result_central:.4f} '
                  f'(delta={delta_nom:.4f}) — using stored value as reference')

        syst_shifts = {}

        # Collect syst names from pass/b_{syst}Up / pass/b_{syst}Down
        syst_set = set()
        for key in f.keys():
            # keys like 'pass/b_jesUp;1' (uproot includes ROOT cycle ';N')
            k = key.split(';')[0]  # strip cycle suffix
            for prefix in ('pass/b_', 'fail/b_'):
                if k.startswith(prefix):
                    suff = k[len(prefix):]
                    for d in ('Up', 'Down'):
                        if suff.endswith(d):
                            syst_set.add(suff[:-len(d)])

        for syst_name in sorted(syst_set):
            for direction, suffix in [('up', 'Up'), ('dn', 'Down')]:
                b_pass_var    = read_hist(f, f'pass/b_{syst_name}{suffix}')
                b_fail_var    = read_hist(f, f'fail/b_{syst_name}{suffix}')
                nonb_pass_var = read_hist(f, f'pass/nonb_{syst_name}{suffix}')
                nonb_fail_var = read_hist(f, f'fail/nonb_{syst_name}{suffix}')

                if b_pass_var is None:
                    b_pass_var = b_pass_nom.copy()
                if b_fail_var is None:
                    b_fail_var = b_fail_nom.copy()
                if nonb_pass_var is None:
                    nonb_pass_var = nonb_pass_nom.copy()
                if nonb_fail_var is None:
                    nonb_fail_var = nonb_fail_nom.copy()

                # Minor has no systematic variations: reuse the nominal template
                # for both directions (fixed background).
                sf_syst, ok = fit_sf(b_pass_var, b_fail_var, nonb_pass_var, nonb_fail_var,
                                     obs_pass, obs_fail, eff_b,
                                     minor_pass=minor_pass, minor_fail=minor_fail)
                key = f'{syst_name}{direction}'
                syst_shifts[key] = sf_syst - sf_nom

    return syst_shifts, sf_nom


def main():
    parser = argparse.ArgumentParser(description='Recompute syst impacts from shapes ROOT files')
    parser.add_argument('--dcdir',  required=True, help='Datacards directory (contains shapes_*.root)')
    parser.add_argument('--fitdir', required=True, help='Fit output directory (contains combine_results.json)')
    parser.add_argument('--nwp',    type=int, default=5)
    args = parser.parse_args()

    results_path = os.path.join(args.fitdir, 'combine_results.json')
    if not os.path.exists(results_path):
        print(f'ERROR: {results_path} not found')
        sys.exit(1)

    with open(results_path) as f:
        results = json.load(f)

    n_updated = 0
    for wp_str in sorted(results.keys(), key=int):
        wp = int(wp_str)
        if wp > args.nwp:
            continue
        for islice_str in sorted(results[wp_str].keys(), key=int):
            islice = int(islice_str)
            r = results[wp_str][islice_str]

            shapes_path = os.path.join(args.dcdir, f'shapes_wp{wp}_slice{islice}.root')
            eff_b = r.get('eff_b_mc', 0.5)
            sf_central = r.get('sf_b', 1.0)

            print(f'WP{wp} slice{islice} (pT {r.get("pt_lo")}-{r.get("pt_hi")} GeV, '
                  f'eff_b={eff_b:.3f}, SF_b={sf_central:.4f})')

            ret = process_bin(shapes_path, wp, islice, eff_b, sf_central)
            if not ret:
                continue
            syst_shifts, sf_py_nom = ret

            # Print comparison with old (profile-impact) systs
            old_shifts = r.get('syst_shifts', {})
            print(f'  py-nominal: {sf_py_nom:.4f}  (stored: {sf_central:.4f})')
            for k in sorted(syst_shifts.keys()):
                old_v = old_shifts.get(k, float('nan'))
                print(f'    {k:<20s}  new={syst_shifts[k]:+.4f}  old={old_v:+.4f}')

            r['syst_shifts'] = syst_shifts
            n_updated += 1

    # Write updated results
    with open(results_path, 'w') as f:
        json.dump(results, f, indent=2)
    print(f'\nUpdated syst_shifts for {n_updated} bins. Wrote {results_path}')


if __name__ == '__main__':
    main()
