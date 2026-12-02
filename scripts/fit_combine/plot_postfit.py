#!/usr/bin/env python3
"""
Pre-fit and post-fit data/MC comparisons for the Combine b-tagging SF fit.

Reads the fitDiagnostics.*.root files written by run_combine_fit.py when
RUN_DIAGNOSTICS=true, and draws for each (WP, pT-slice) the kindisc distribution
in the pass and fail categories: data points over the stacked b / non-b / minor /
fakes templates, with a data/MC ratio panel underneath.

This is the direct visual check on the fit. The measurement is driven entirely by
how data redistributes b-jets between pass and fail relative to MC, so a
mismodelling that the numbers only hint at -- an excess at low kindisc, say --
shows up here immediately.

The templates are binned as 3 njet blocks (njets = 2, 3, 4) x 10 kindisc bins.
The x axis is therefore drawn as bin index with the njet block boundaries marked,
rather than as a single kindisc axis, which would silently glue the three blocks
into one meaningless distribution.

Usage:
  python3 plot_postfit.py -i <fitdir> -o <outdir> [--prefit] [--wp 2] [--slice 0]
"""
import argparse
import glob
import os
import re

import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
import mplhep as hep
import numpy as np
import uproot

plt.style.use(hep.style.CMS)

NKD = 10          # kindisc bins per njet block
NJET_BLOCKS = 3   # njets = 2, 3, 4

# Draw order is stacking order: signal at the bottom, then backgrounds.
PROCS = [
    ('b',     'b jets',        '#e42536'),
    ('nonb',  'non-b (c+light)', '#5790fc'),
    ('minor', 'minor bkg',     '#f89c20'),
    ('fakes', 'fakes (SS)',    '#964a8b'),
]
WP_LABEL = {1: 'Loose', 2: 'Medium', 3: 'Tight', 4: 'XTight', 5: 'XXTight'}


def _get(chan, name):
    """Return bin contents of one entry, or None if absent from this bin.

    Combine writes the templates as TH1 but the observed data as a
    TGraphAsymmErrors, whose .values() needs an explicit axis. Without the
    fallback the data silently comes back empty and the plot shows a stack with
    no points and a blank ratio panel.
    """
    try:
        obj = chan[name]
    except Exception:
        return None
    try:
        v = np.asarray(obj.values(), dtype=float)
    except Exception:
        return None
    # A TH1 gives a 1-D array of bin contents. A TGraphAsymmErrors gives a 2-D
    # (x, y) pair -- taking it as-is silently yields a 2-element object that
    # matplotlib draws as nothing, which is how the data points and the whole
    # ratio panel came out blank. Keep the y row in that case.
    if v.ndim == 2 and v.shape[0] == 2:
        return v[1]
    return v


def plot_bin(path, wp, islice, outdir, which='fit_s', lumi=109.634, pt_label='', fmt='png'):
    key = 'shapes_' + which
    with uproot.open(path) as f:
        if key not in [k.split(';')[0] for k in f.keys()]:
            return None
        shapes = f[key]
        chans = [k.split(';')[0] for k in shapes.keys() if '/' not in k]
        if not {'pass', 'fail'} <= set(chans):
            return None
        data = {c: shapes[c] for c in ('pass', 'fail')}
        # Read everything before the file closes.
        content = {}
        for c in ('pass', 'fail'):
            content[c] = {'data': _get(data[c], 'data'),
                          'total': _get(data[c], 'total')}
            for pname, _, _ in PROCS:
                content[c][pname] = _get(data[c], pname)

    fig, axes = plt.subplots(
        2, 2, figsize=(17, 9), sharex='col',
        gridspec_kw={'height_ratios': [3, 1], 'hspace': 0.06, 'wspace': 0.18})

    nbins = NKD * NJET_BLOCKS
    edges = np.arange(nbins + 1)
    centres = edges[:-1] + 0.5

    for col, cat in enumerate(('pass', 'fail')):
        ax, rax = axes[0][col], axes[1][col]
        cc = content[cat]

        # data: the 'data' entry of a shapes directory is a TGraphAsymmErrors,
        # so uproot gives the y values directly; fall back to the stack if absent.
        obs = cc['data']
        stack, labels, colors = [], [], []
        for pname, plabel, pcolor in PROCS:
            v = cc.get(pname)
            if v is None or not np.any(v):
                continue
            stack.append(v); labels.append(plabel); colors.append(pcolor)

        if stack:
            hep.histplot(stack, edges, ax=ax, stack=True, histtype='fill',
                         label=labels, color=colors, edgecolor='black', linewidth=0.4)
        tot = cc['total'] if cc['total'] is not None else np.sum(stack, axis=0)
        if obs is not None and len(obs) == nbins:
            ax.errorbar(centres, obs, yerr=np.sqrt(np.maximum(obs, 0)), fmt='ko',
                        ms=4, lw=1, label='Data')

        # njet block boundaries -- the three blocks are separate distributions
        for b in range(1, NJET_BLOCKS):
            for a in (ax, rax):
                a.axvline(b * NKD, color='grey', ls=':', lw=1.2)
        for b in range(NJET_BLOCKS):
            ax.text((b + 0.5) * NKD, ax.get_ylim()[1] * 0.92, f'$n_j$={b+2}',
                    ha='center', fontsize=13, color='grey')

        ax.set_ylabel('Jets')
        ax.set_yscale('log')
        ax.set_ylim(max(1e-1, np.min(tot[tot > 0]) * 0.2) if np.any(tot > 0) else 1e-1,
                    (np.max(tot) if np.any(tot) else 1.0) * 50)
        ax.legend(ncol=2, fontsize=13, loc='upper right',
                  title=f'{cat}  |  WP{wp} ({WP_LABEL.get(wp, wp)})  {pt_label}',
                  title_fontsize=13)

        if obs is not None and len(obs) == nbins:
            with np.errstate(divide='ignore', invalid='ignore'):
                ratio = np.where(tot > 0, obs / tot, np.nan)
                rerr = np.where(tot > 0, np.sqrt(np.maximum(obs, 0)) / tot, np.nan)
            rax.errorbar(centres, ratio, yerr=rerr, fmt='ko', ms=4, lw=1)
        rax.axhline(1.0, color='red', lw=1)
        rax.set_ylim(0.5, 1.5)
        rax.set_ylabel('Data/MC')
        rax.set_xlabel('bin index  (kindisc $\\in[-1,1]$ within each $n_j$ block)', labelpad=10)

    hep.cms.label('Preliminary', data=True, lumi=lumi, ax=axes[0][0])
    tag = 'postfit' if which == 'fit_s' else 'prefit'
    out = os.path.join(outdir, f'{tag}_wp{wp}_slice{islice}.{fmt}')
    fig.subplots_adjust(left=0.07, right=0.98, bottom=0.16, top=0.92, wspace=0.18, hspace=0.08)
    fig.savefig(out, dpi=140, bbox_inches='tight')
    plt.close(fig)
    return out


def main():
    ap = argparse.ArgumentParser(description=__doc__,
                                 formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument('-i', '--fitdir', required=True,
                    help='Combine fit output directory (contains wp*_slice*/ subdirs)')
    ap.add_argument('-o', '--outdir', required=True)
    ap.add_argument('--prefit', action='store_true', help='Also draw the pre-fit shapes')
    ap.add_argument('--lumi', type=float, default=109.634)
    ap.add_argument('--wp', type=int, default=None, help='Only this working point')
    ap.add_argument('--slice', type=int, default=None, help='Only this pT slice')
    ap.add_argument('--format', dest='fmt', default='png', choices=['png', 'pdf'],
                    help='Output image format. Default: png.')
    args = ap.parse_args()

    import sys
    sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..'))
    try:
        from sfb_binning import SLICEBINS_LIST as SLICEBINS
    except Exception:
        SLICEBINS = []

    os.makedirs(args.outdir, exist_ok=True)
    found = glob.glob(os.path.join(args.fitdir, 'wp*_slice*', 'fitDiagnostics*.root'))
    if not found:
        raise SystemExit(
            f'ERROR: no fitDiagnostics*.root under {args.fitdir}.\n'
            '       Rerun step 08 with RUN_DIAGNOSTICS=true.')
    made = 0
    for path in sorted(found):
        m = re.search(r'wp(\d+)_slice(\d+)', path)
        if not m:
            continue
        wp, islice = int(m.group(1)), int(m.group(2))
        if args.wp is not None and wp != args.wp:
            continue
        if args.slice is not None and islice != args.slice:
            continue
        pt = (f'{SLICEBINS[islice][0]}-{SLICEBINS[islice][1]} GeV'
              if islice < len(SLICEBINS) else '')
        for which in (('fit_s', 'prefit') if args.prefit else ('fit_s',)):
            out = plot_bin(path, wp, islice, args.outdir, which, args.lumi, pt, args.fmt)
            if out:
                made += 1
                print(f'  wrote {out}')
    print(f'  {made} plot(s) from {len(found)} fitDiagnostics file(s)')


if __name__ == '__main__':
    main()
