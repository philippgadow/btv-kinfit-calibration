#!/usr/bin/env python3
"""
Compare b-tagging scale factors from two JSON files.

Produces one plot per working point with:
  - Top panel : SF vs pT for both inputs with total uncertainty bands
  - Bottom panel: ratio New / Ref

Example
-------
    # RooFit vs Combine
    conda run -n btv_coffea python3 scripts/compare_sf.py \
        --new  output/scale_factors/Prompt25_2025/UParTAK4B_combine/UParTAK4_kinfit_combine_v0.json \
        --ref  output/scale_factors/Prompt25_2025/UParTAK4B_roofit/UParTAK4_kinfit_v0.json \
        --outdir output/sf_comparison/roofit_vs_combine \
        --new-label "Combine" --ref-label "RooFit"

    # 2025 full vs partial corrections
    conda run -n btv_coffea python3 scripts/compare_sf.py \
        --new  output/scale_factors/Prompt25_2025/UParTAK4B_roofit/UParTAK4_kinfit_v0.json \
        --ref  output_reference/scale_factors/Prompt25_2025/UParTAK4B_roofit/UParTAK4_kinfit_v0.json \
        --outdir output/sf_comparison/Prompt25_2025 \
        --new-label "Full corrections" --ref-label "Partial corrections"
"""
from __future__ import annotations

import argparse
import json
import os
from pathlib import Path
from typing import Any, Dict, List, Tuple

import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
import mplhep as hep
import numpy as np

plt.style.use(hep.style.CMS)

# ── helpers re-used from plot_sf_from_json.py ─────────────────────────────

def load_json(path: Path) -> Dict[str, Any]:
    with path.open() as f:
        return json.load(f)


def get_correction(payload: Dict[str, Any], name_substring: str) -> Dict[str, Any]:
    for corr in payload.get("corrections", []):
        if name_substring in corr["name"]:
            return corr
    raise KeyError(f"No correction with name containing '{name_substring}'")


def pick_category(node: Dict[str, Any], input_name: str, key) -> Dict[str, Any]:
    assert node["nodetype"] == "category" and node["input"] == input_name
    for kv in node["content"]:
        if kv["key"] == key:
            return kv["value"]
    raise KeyError(f"Key '{key}' not found under category '{input_name}'")


def get_pt_bins_for_slice(
    corr_data: Dict[str, Any],
    systematic: str,
    wp: str,
    flavor: int,
    eta_probe: float,
) -> Tuple[List[Tuple[float, float]], List[float]]:
    node = pick_category(corr_data, "systematic", systematic)
    node = pick_category(node, "working_point", wp)
    node = pick_category(node, "flavor", flavor)
    assert node["nodetype"] == "binning" and node["input"] == "abseta"
    eta_edges = node["edges"]
    idx = None
    for i in range(len(eta_edges) - 1):
        if eta_edges[i] <= eta_probe < eta_edges[i + 1] or (
            i == len(eta_edges) - 2 and eta_probe == eta_edges[-1]
        ):
            idx = i
            break
    if idx is None:
        raise ValueError(f"|eta|={eta_probe} outside {eta_edges}")
    pt_node = node["content"][idx]
    assert pt_node["nodetype"] == "binning" and pt_node["input"] == "pt"
    edges = pt_node["edges"]
    bins = [(edges[i], edges[i + 1]) for i in range(len(edges) - 1)]
    return bins, pt_node["content"]


def build_envelope(
    corr_data: Dict[str, Any],
    wp: str,
    flavor: int,
    eta_probe: float,
    exclude: List[str] | None = None,
) -> Tuple[List[Tuple[float, float]], List[float], List[float], List[float]]:
    """Return (bins, central, band_down, band_up) using bare 'up'/'down' keys."""
    bins, cvals = get_pt_bins_for_slice(corr_data, "central", wp, flavor, eta_probe)

    # Try bare up/down first (total envelope stored directly)
    try:
        _, up_vals = get_pt_bins_for_slice(corr_data, "up", wp, flavor, eta_probe)
        _, dn_vals = get_pt_bins_for_slice(corr_data, "down", wp, flavor, eta_probe)
        return bins, cvals, dn_vals, up_vals
    except KeyError:
        pass

    # Fall back: accumulate individual named systs
    sys_keys = [kv["key"] for kv in corr_data["content"] if kv["key"] != "central"]
    if exclude:
        sys_keys = [k for k in sys_keys if all(e not in k for e in exclude)]
    delta_up = [0.0] * len(cvals)
    delta_dn = [0.0] * len(cvals)
    for sk in sys_keys:
        try:
            _, svals = get_pt_bins_for_slice(corr_data, sk, wp, flavor, eta_probe)
        except KeyError:
            continue
        if len(svals) != len(cvals):
            continue
        for i, (c, s) in enumerate(zip(cvals, svals)):
            d = s - c
            if d > delta_up[i]:
                delta_up[i] = d
            if d < delta_dn[i]:
                delta_dn[i] = d
    return (
        bins,
        cvals,
        [c + d for c, d in zip(cvals, delta_dn)],
        [c + u for c, u in zip(cvals, delta_up)],
    )


# ── plotting ──────────────────────────────────────────────────────────────

def make_plot(
    new_json: Path,
    ref_json: Path,
    wp: str,
    flavor: int,
    eta_probe: float,
    outdir: Path,
    new_label: str = "Full corrections",
    ref_label: str = "Partial corrections",
) -> None:
    new_payload = load_json(new_json)
    ref_payload = load_json(ref_json)
    new_corr = get_correction(new_payload, "kinfit")["data"]
    ref_corr = get_correction(ref_payload, "kinfit")["data"]

    bins_new, cen_new, dn_new, up_new = build_envelope(new_corr, wp, flavor, eta_probe)
    bins_ref, cen_ref, dn_ref, up_ref = build_envelope(ref_corr, wp, flavor, eta_probe)

    # Build common pt axis from new (they should match, but be safe)
    edges = [b[0] for b in bins_new] + [bins_new[-1][1]]
    cx = np.array([0.5 * (lo + hi) for lo, hi in bins_new])
    ex = np.array([0.5 * (hi - lo) for lo, hi in bins_new])

    cen_new = np.array(cen_new)
    dn_new  = np.array(dn_new)
    up_new  = np.array(up_new)
    cen_ref = np.array(cen_ref)
    dn_ref  = np.array(dn_ref)
    up_ref  = np.array(up_ref)

    c_new = '#e41a1c'  # red
    c_ref = '#377eb8'  # blue

    fig, (ax, rax) = plt.subplots(
        2, 1,
        figsize=(9, 8),
        gridspec_kw={'height_ratios': [3, 1]},
        constrained_layout=True,
        sharex=True,
    )

    # ── top panel ─────────────────────────────────────────────────────────
    for cen, dn, up, color, label in [
        (cen_ref, dn_ref, up_ref, c_ref, ref_label),
        (cen_new, dn_new, up_new, c_new, new_label),
    ]:
        ax.errorbar(cx, cen, xerr=ex, fmt='o', color=color, ms=4,
                    label=label, zorder=4)
        ax.fill_between(
            np.repeat(edges, 2)[1:-1],
            np.repeat(dn, 2),
            np.repeat(up, 2),
            color=color, alpha=0.25, linewidth=0,
        )

    ax.axhline(1.0, color='gray', lw=0.8, ls='--')
    ax.set_ylabel('Scale factor', labelpad=6)
    ax.set_ylim(0.5, 1.5)
    ax.legend(fontsize=11, frameon=False)
    ax.set_xlim(edges[0], edges[-1])
    ax.set_xticks(edges, minor=True)
    hep.cms.label('Preliminary', data=False, ax=ax)

    # ── ratio panel ───────────────────────────────────────────────────────
    with np.errstate(divide='ignore', invalid='ignore'):
        ratio     = np.where(cen_ref > 0, cen_new / cen_ref, np.nan)
        ratio_up  = np.where(cen_ref > 0, up_new  / cen_ref, np.nan)
        ratio_dn  = np.where(cen_ref > 0, dn_new  / cen_ref, np.nan)

    rax.axhline(1.0, color=c_ref, lw=1.5)
    rax.errorbar(cx, ratio, xerr=ex, fmt='o', color=c_new, ms=4, zorder=4)
    rax.fill_between(
        np.repeat(edges, 2)[1:-1],
        np.repeat(ratio_dn, 2),
        np.repeat(ratio_up, 2),
        color=c_new, alpha=0.25, linewidth=0,
    )
    rax.axhline(1.0, color='gray', lw=0.8, ls='--')
    rax.set_ylabel(f'{new_label} / {ref_label}', fontsize=9, labelpad=4)
    rax.set_xlabel('Jet $p_{\\mathrm{T}}$ [GeV]', labelpad=6)
    rax.set_ylim(0.85, 1.15)
    rax.yaxis.set_major_locator(plt.MultipleLocator(0.05))
    rax.yaxis.set_minor_locator(plt.MultipleLocator(0.025))
    rax.grid(axis='y', which='major', alpha=0.3)
    rax.set_xticks(edges, minor=True)

    ax.set_title(f'WP {wp}', loc='right', fontsize=11)

    outdir.mkdir(parents=True, exist_ok=True)
    for ext in ('png', 'pdf'):
        out = outdir / f'sf_compare_WP{wp}.{ext}'
        fig.savefig(out, dpi=150)
        print(f'  Saved: {out}')
    plt.close(fig)


# ── CLI ───────────────────────────────────────────────────────────────────

def main() -> None:
    parser = argparse.ArgumentParser(
        description='Compare b-tagging SF from two correctionlib JSON files.'
    )
    parser.add_argument('--new',  required=True, help='New (numerator) JSON')
    parser.add_argument('--ref',  required=True, help='Reference (denominator) JSON')
    parser.add_argument('--outdir', default='output/sf_comparison',
                        help='Output directory')
    parser.add_argument('--wps', nargs='+', default=None,
                        help='Working points to plot (default: auto-discover)')
    parser.add_argument('--flavor', type=int, default=5,
                        help='Jet flavour PDG ID (default: 5=b)')
    parser.add_argument('--eta', type=float, default=0.5,
                        help='|eta| probe value (default: 0.5)')
    parser.add_argument('--new-label', dest='new_label', default='Full corrections',
                        help='Legend label for the new JSON')
    parser.add_argument('--ref-label', dest='ref_label', default='Partial corrections',
                        help='Legend label for the reference JSON')
    args = parser.parse_args()

    new_json = Path(args.new)
    ref_json = Path(args.ref)
    outdir   = Path(args.outdir)

    # Discover working points from the new JSON if not specified
    if args.wps:
        wps = args.wps
    else:
        payload = load_json(new_json)
        corr = get_correction(payload, "kinfit")["data"]
        sys0 = corr["content"][0]["value"]   # first systematic node
        wp_node = sys0                        # systematic → working_point
        wps = [kv["key"] for kv in wp_node["content"]]

    print(f'Working points: {wps}')
    for wp in wps:
        make_plot(new_json, ref_json, wp, args.flavor, args.eta, outdir,
                  new_label=args.new_label, ref_label=args.ref_label)
    print('Done.')


if __name__ == '__main__':
    main()
