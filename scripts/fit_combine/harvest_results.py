#!/usr/bin/env python3
"""
Harvest CMS Combine fit results into the pickle format expected by
createSFbSummaryReport.py, so the same report infrastructure can be reused.

The pickle contains (in order):
  1. fitInfo     - dict with tagger metadata
  2. effExpected - {iop: {islice: (eff_mc, eff_mc_unc)}}
  3. effObserved - {iop: {islice: (eff_obs, eff_obs_unc)}}
  4. sfMeasured  - {iop: {islice: (sf, sf_stat_unc)}}
  5. systUncs    - {iop: {islice: {syst: delta_sf}}}
  6. effSystUncs - {iop: {islice: {syst: delta_eff}}}
"""
import argparse
import json
import math
import os
import pickle

# pT slice binning — shared source of truth. This module writes 'slicebins' into
# the results pickle, which is what createSFbSummaryReport.py and the POG JSON
# use to label the pT ranges, so a stale copy here would mislabel every bin.
import sys
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..'))
from sfb_binning import SLICEBINS_LIST as SLICEBINS  # noqa: E402


def main():
    parser = argparse.ArgumentParser(description='Harvest Combine results into pickle for report')
    parser.add_argument('-i', '--input', required=True, help='Path to combine_results.json')
    parser.add_argument('-t', '--taggers', required=True, help='Path to tagger JSON config')
    parser.add_argument('-k', '--tagger-key', required=True, help='Tagger key, e.g. btagUParTAK4B')
    parser.add_argument('-o', '--output', required=True, help='Output pickle file path')
    parser.add_argument('--railed-syst', default='',
                        help='One-sided systematic for bins where the fit is railed, as '
                             '"WP:SLICE:FRACTION" entries separated by commas, e.g. '
                             '"1:0:0.10,1:1:0.10" for a +-10%% one-sided uncertainty on '
                             'WP1 slices 0 and 1. Use --railed-syst-dir to choose the '
                             'direction. Applied only where the fit actually railed '
                             '(stat error consistent with zero), so a typo cannot '
                             'silently inflate a healthy bin.')
    parser.add_argument('--railed-syst-dir', choices=('up', 'dn'), default='up',
                        help='Direction of the one-sided railed systematic (default up). '
                             'At a 1/eff_b ceiling the fit cannot go higher, so the true '
                             'value lies ABOVE the reported one and "up" is correct.')
    parser.add_argument('--interpolate', action='store_true',
                        help='Interpolate pathological systematic shifts (>10x stat unc)')
    args = parser.parse_args()

    # Load tagger definition
    with open(args.taggers) as tf:
        taggers = json.load(tf)
    taggerDef = taggers[args.tagger_key]

    # Load combine results
    with open(args.input) as rf:
        results = json.load(rf)

    fitInfo = {
        'var': 'kindisc',
        'tagger': args.tagger_key,
        'taggerDef': taggerDef,
        'slicevar': 'jetpt',
        'slicebins': {i: SLICEBINS[i] for i in range(len(SLICEBINS))},
    }

    effExpected = {}
    effObserved = {}
    sfMeasurements = {}
    systUncs = {}
    effSystUncs = {}

    for wp_str in results:
        iop = int(wp_str)
        effExpected[iop] = {}
        effObserved[iop] = {}
        sfMeasurements[iop] = {}
        systUncs[iop] = {}
        effSystUncs[iop] = {}

        for slice_str in results[wp_str]:
            islice = int(slice_str)
            r = results[wp_str][slice_str]

            sf = r['sf_b']
            sf_stat = r['sf_b_err_sym']
            eff_mc = r['eff_b_mc']

            # MC efficiency uncertainty
            n_pass = r.get('n_b_pass', 0)
            n_fail = r.get('n_b_fail', 0)
            n_total = n_pass + n_fail
            eff_mc_unc = math.sqrt(eff_mc * (1 - eff_mc) / max(n_total, 1)) if n_total > 0 else 0

            # Observed efficiency = SF * eff_MC
            eff_obs = sf * eff_mc
            eff_obs_unc = sf_stat * eff_mc  # propagate stat uncertainty

            effExpected[iop][islice] = (eff_mc, eff_mc_unc)
            effObserved[iop][islice] = (eff_obs, eff_obs_unc)
            sfMeasurements[iop][islice] = (sf, sf_stat)

            # Systematic shifts
            systUncs[iop][islice] = {}
            effSystUncs[iop][islice] = {}
            syst_shifts = r.get('syst_shifts', {})
            for syst_key, delta_sf in syst_shifts.items():
                systUncs[iop][islice][syst_key] = delta_sf
                # Propagate to efficiency: delta_eff = delta_sf * eff_mc
                effSystUncs[iop][islice][syst_key] = delta_sf * eff_mc

    # One-sided systematic for railed bins.
    #
    # Where the fit hits the 1/eff_b boundary (fail category emptied of b-jets)
    # the reported SF is set by where the fit ran out of parameter space, not by
    # the data: the uncertainty comes back as exactly zero on that side and no
    # nuisance can move it. Assigning a large one-sided uncertainty records the
    # honest statement "the value is at least this, and the measurement cannot
    # say how much more".
    #
    # It is stored as an explicit up/dn PAIR with one side zero. getUpDn() in the
    # report mirrors a missing side onto the other, so writing only one key would
    # silently produce a symmetric band -- the opposite of the intent.
    if args.railed_syst:
        for spec in args.railed_syst.split(','):
            spec = spec.strip()
            if not spec:
                continue
            try:
                wp_s, sl_s, frac_s = spec.split(':')
                iop, islice, frac = int(wp_s), int(sl_s), float(frac_s)
            except ValueError:
                sys.exit(f"ERROR: bad --railed-syst entry {spec!r}; expected WP:SLICE:FRACTION")
            if iop not in sfMeasurements or islice not in sfMeasurements[iop]:
                print(f'  WARNING: railed-syst WP{iop} slice{islice} not in the results; skipped')
                continue
            sf, sf_stat = sfMeasurements[iop][islice]
            # Guard: only apply where the fit is genuinely railed. A railed bin
            # reports a vanishing statistical error because the likelihood cannot
            # be scanned past the boundary.
            if sf_stat > 1e-3:
                print(f'  WARNING: WP{iop} slice{islice} has stat unc {sf_stat:.5f} '
                      f'(not railed); refusing to add the one-sided systematic')
                continue
            delta = frac * sf
            up = delta if args.railed_syst_dir == 'up' else 0.0
            dn = 0.0 if args.railed_syst_dir == 'up' else -delta
            systUncs[iop][islice]['railedup'] = up
            systUncs[iop][islice]['raileddn'] = dn
            eff_mc = effExpected[iop][islice][0] if islice in effExpected.get(iop, {}) else 0.0
            effSystUncs[iop][islice]['railedup'] = up * eff_mc
            effSystUncs[iop][islice]['raileddn'] = dn * eff_mc
            print(f'  railed systematic: WP{iop} slice{islice} SF={sf:.4f} '
                  f'-> {args.railed_syst_dir} {delta:+.4f} ({100*frac:.0f}% one-sided)')

    # Interpolate pathological shifts if requested
    if args.interpolate:
        for iop in systUncs:
            nslices = len(SLICEBINS)
            stat_unc = {islice: sfMeasurements[iop][islice][1] for islice in range(nslices)}
            all_systs = set()
            for islice in range(nslices):
                all_systs.update(systUncs[iop][islice].keys())

            for syst in all_systs:
                # The railed systematic is deliberately large -- that is its whole
                # point -- so it must not be treated as a pathological shift and
                # interpolated away. The interpolation exists to repair fit
                # failures, not to overrule an assigned uncertainty.
                if syst.startswith('railed'):
                    continue
                vals = {islice: systUncs[iop][islice].get(syst, 0.) for islice in range(nslices)}
                bad = set()
                for islice in range(nslices):
                    threshold = 10.0 * max(stat_unc[islice], 1e-6)
                    if abs(vals[islice]) > threshold:
                        bad.add(islice)
                if not bad:
                    continue
                good = sorted(set(range(nslices)) - bad)
                if len(good) < 2:
                    for islice in bad:
                        print(f'  WARNING: {syst} WP{iop} slice{islice}: '
                              f'{vals[islice]:.4f} -> 0 (no neighbours)')
                        systUncs[iop][islice][syst] = 0.
                        effSystUncs[iop][islice][syst] = 0.
                    continue
                for islice in sorted(bad):
                    x = 0.5 * (SLICEBINS[islice][0] + SLICEBINS[islice][1])
                    below = [i for i in good if i < islice]
                    above = [i for i in good if i > islice]
                    if below and above:
                        i_lo, i_hi = below[-1], above[0]
                        x_lo = 0.5 * (SLICEBINS[i_lo][0] + SLICEBINS[i_lo][1])
                        x_hi = 0.5 * (SLICEBINS[i_hi][0] + SLICEBINS[i_hi][1])
                        frac = (x - x_lo) / (x_hi - x_lo)
                        interp = vals[i_lo] + frac * (vals[i_hi] - vals[i_lo])
                    elif below:
                        interp = vals[below[-1]]
                    else:
                        interp = vals[above[0]]
                    print(f'  WARNING: {syst} WP{iop} slice{islice}: '
                          f'{vals[islice]:.4f} -> {interp:.4f} (interpolated)')
                    systUncs[iop][islice][syst] = interp
                    eff_mc = effExpected[iop][islice][0]
                    effSystUncs[iop][islice][syst] = interp * eff_mc

    # Write pickle in the same format as sfb_template_lib.py
    os.makedirs(os.path.dirname(os.path.abspath(args.output)), exist_ok=True)
    with open(args.output, 'wb') as pf:
        pickle.dump(fitInfo, pf, pickle.HIGHEST_PROTOCOL)
        pickle.dump(effExpected, pf, pickle.HIGHEST_PROTOCOL)
        pickle.dump(effObserved, pf, pickle.HIGHEST_PROTOCOL)
        pickle.dump(sfMeasurements, pf, pickle.HIGHEST_PROTOCOL)
        pickle.dump(systUncs, pf, pickle.HIGHEST_PROTOCOL)
        pickle.dump(effSystUncs, pf, pickle.HIGHEST_PROTOCOL)

    print(f'Pickle written to {args.output}')


if __name__ == '__main__':
    main()
