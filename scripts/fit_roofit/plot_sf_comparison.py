#!/usr/bin/env python3
"""
Compare b-tagging scale factors across different campaigns / years.

Produces one plot per working point showing SF vs pT for each campaign,
with total uncertainty bands.  Uses CMS style via mplhep.

Example
-------
    python scripts/fit_roofit/plot_sf_comparison.py

    # custom selection
    python scripts/fit_roofit/plot_sf_comparison.py \
        --inputs "2024 Summer24:output/scale_factors/Summer24_2024/UParTAK4B/UParTAK4_kinfit_v0.json" \
                 "2025 Prompt25:output/scale_factors/Prompt25_2025/UParTAK4B/UParTAK4_kinfit_v0.json" \
        --wps L M T \
        --outdir output/plots/sf_comparison
"""
from __future__ import annotations

import argparse
import json
from pathlib import Path
from typing import Any, Dict, List, Tuple

import matplotlib.pyplot as plt
import mplhep as hep
import numpy as np

plt.style.use(hep.style.CMS)

# ── JSON navigation helpers (reused from plot_sf_from_json.py) ────────────

def load_json(path: Path) -> Dict[str, Any]:
    with path.open() as f:
        return json.load(f)


def get_correction(payload: Dict[str, Any], name_substring: str) -> Dict[str, Any]:
    for corr in payload.get("corrections", []):
        if name_substring in corr["name"]:
            return corr
    raise KeyError(f"No correction with name containing '{name_substring}'")


def pick_in_category(node: Dict[str, Any], input_name: str, key) -> Dict[str, Any]:
    assert node["nodetype"] == "category" and node["input"] == input_name, \
        f"Expected category/{input_name}, got {node.get('nodetype')}/{node.get('input')}"
    for kv in node["content"]:
        if kv["key"] == key:
            return kv["value"]
    raise KeyError(f"Key '{key}' not found under category '{input_name}'")


def get_pt_bins_and_values(
    corr_data: Dict[str, Any],
    systematic: str,
    wp: str,
    flavor: int,
    eta_probe: float,
) -> Tuple[np.ndarray, np.ndarray]:
    """Return (pt_edges, values) for a given systematic / WP / flavor / eta."""
    sys_node = pick_in_category(corr_data, "systematic", systematic)
    wp_node = pick_in_category(sys_node, "working_point", wp)
    flav_node = pick_in_category(wp_node, "flavor", flavor)

    assert flav_node["nodetype"] == "binning" and flav_node["input"] == "abseta"
    eta_edges = flav_node["edges"]
    chosen_idx = None
    for i in range(len(eta_edges) - 1):
        if eta_edges[i] <= eta_probe < eta_edges[i + 1] or (
            i == len(eta_edges) - 2 and eta_probe == eta_edges[-1]
        ):
            chosen_idx = i
            break
    if chosen_idx is None:
        raise ValueError(f"|η|={eta_probe} not inside {eta_edges}")

    pt_node = flav_node["content"][chosen_idx]
    assert pt_node["nodetype"] == "binning" and pt_node["input"] == "pt"
    return np.array(pt_node["edges"]), np.array(pt_node["content"], dtype=float)


def build_envelope(
    corr_data: Dict[str, Any],
    wp: str,
    flavor: int,
    eta_probe: float,
    central_name: str = "central",
    exclude: List[str] | None = None,
) -> Tuple[np.ndarray, np.ndarray, np.ndarray, np.ndarray]:
    """Return (pt_edges, central, band_lo, band_hi)."""
    pt_edges, cvals = get_pt_bins_and_values(corr_data, central_name, wp, flavor, eta_probe)

    sys_keys = [kv["key"] for kv in corr_data["content"] if kv["key"] != central_name]
    if exclude:
        sys_keys = [k for k in sys_keys if all(e not in k for e in exclude)]

    up = np.zeros_like(cvals)
    down = np.zeros_like(cvals)

    for sk in sys_keys:
        try:
            _, svals = get_pt_bins_and_values(corr_data, sk, wp, flavor, eta_probe)
        except (KeyError, ValueError):
            continue
        if len(svals) != len(cvals):
            continue
        delta = svals - cvals
        up = np.maximum(up, delta)
        down = np.minimum(down, delta)

    return pt_edges, cvals, cvals + down, cvals + up


# ── plotting ──────────────────────────────────────────────────────────────

COLORS = [
    "#1f77b4",  # muted blue
    "#d62728",  # brick red
    "#2ca02c",  # cooked asparagus green
    "#ff7f0e",  # safety orange
    "#9467bd",  # muted purple
    "#8c564b",  # chestnut brown
]


def plot_wp(
    wp: str,
    entries: List[Tuple[str, Dict[str, Any]]],  # [(label, corr_data), ...]
    flavor: int,
    eta_probe: float,
    exclude: List[str] | None,
    outdir: Path,
    lumi_label: str,
    eta_label: str,
):
    """Create one comparison plot for a single working point."""
    fig, ax = plt.subplots(figsize=(10, 7))
    hep.cms.label("Work in Progress", data=True, lumi=lumi_label, ax=ax)

    ax.axhline(1.0, color="gray", ls="--", lw=0.8)

    for idx, (label, corr_data) in enumerate(entries):
        color = COLORS[idx % len(COLORS)]

        try:
            pt_edges, central, lo, hi = build_envelope(
                corr_data, wp=wp, flavor=flavor, eta_probe=eta_probe, exclude=exclude,
            )
        except (KeyError, ValueError) as exc:
            print(f"  Skipping {label} WP {wp}: {exc}")
            continue

        # bin centres and half-widths
        xc = (pt_edges[:-1] + pt_edges[1:]) / 2
        xerr = (pt_edges[1:] - pt_edges[:-1]) / 2

        ax.errorbar(
            xc,
            central,
            xerr=xerr,
            yerr=[central - lo, hi - central],
            fmt="o",
            ms=5,
            capsize=3,
            color=color,
            label=label,
        )

    flav_name = {5: "b jets", 4: "c jets", 0: "udsg jets"}.get(flavor, f"flavor {flavor}")
    ax.set_xlabel(r"Jet $p_{\mathrm{T}}$ [GeV]")
    ax.set_ylabel("Scale factor")
    ax.set_title(f"WP {wp}, {flav_name}, {eta_label}", fontsize=16)
    ax.legend(loc="best")
    ax.set_ylim(0.7, 1.3)
    ax.grid(True, alpha=0.3)

    outpath = outdir / f"sf_comparison_{wp}.png"
    fig.savefig(outpath, dpi=150, bbox_inches="tight")
    outpath_pdf = outpath.with_suffix(".pdf")
    fig.savefig(outpath_pdf, bbox_inches="tight")
    print(f"  Wrote {outpath}  and  {outpath_pdf}")
    plt.close(fig)


# ── main ──────────────────────────────────────────────────────────────────

DEFAULT_INPUTS = [
    ("2024 Summer24", "output/scale_factors/Summer24_2024/UParTAK4B/UParTAK4_kinfit_v0.json"),
    ("2025 Prompt25", "output/scale_factors/Prompt25_2025/UParTAK4B/UParTAK4_kinfit_v0.json"),
]

ALL_WPS = ["L", "M", "T", "XT", "XXT"]


def main():
    ap = argparse.ArgumentParser(
        description="Compare b-tagging SFs across campaigns (CMS style)",
        formatter_class=argparse.RawDescriptionHelpFormatter,
    )
    ap.add_argument(
        "--inputs",
        nargs="+",
        metavar="LABEL:PATH",
        default=None,
        help='Space-separated "label:path/to/json" pairs. '
             "Default: 2024 Summer24 vs 2025 Prompt25.",
    )
    ap.add_argument("--wps", nargs="+", default=ALL_WPS, help="Working points to plot")
    ap.add_argument("--flavor", type=int, default=5, help="Hadron flavor (5=b, 4=c, 0=udsg)")
    ap.add_argument("--eta", type=float, default=1.2, help="Absolute eta probe value")
    ap.add_argument("--corr-name", default="kinfit", help="Substring to identify the SF correction")
    ap.add_argument("--exclude", nargs="*", default=["statistic"], help="Exclude systematics containing these substrings")
    ap.add_argument("--lumi", default="", help="Luminosity label for CMS header (e.g. '110.7')")
    ap.add_argument("--outdir", type=Path, default=Path("output/plots/sf_comparison"), help="Output directory")
    args = ap.parse_args()

    # Parse inputs
    if args.inputs is None:
        input_pairs = DEFAULT_INPUTS
    else:
        input_pairs = []
        for item in args.inputs:
            # Accept "label:path" or "label path" (split on last colon)
            if ":" in item:
                label, path = item.rsplit(":", 1)
            else:
                raise ValueError(f"Expected 'label:path', got '{item}'")
            input_pairs.append((label.strip(), path.strip()))

    # Load all JSONs
    entries: List[Tuple[str, Dict[str, Any]]] = []
    for label, path in input_pairs:
        p = Path(path)
        if not p.exists():
            print(f"WARNING: {p} does not exist, skipping")
            continue
        payload = load_json(p)
        corr = get_correction(payload, args.corr_name)
        entries.append((label, corr["data"]))
        print(f"Loaded {label} from {p}")

    if not entries:
        print("ERROR: No valid inputs loaded.")
        return

    args.outdir.mkdir(parents=True, exist_ok=True)

    eta_label = rf"$|\eta| \approx {args.eta}$"

    for wp in args.wps:
        print(f"Plotting WP {wp} …")
        plot_wp(
            wp=wp,
            entries=entries,
            flavor=args.flavor,
            eta_probe=args.eta,
            exclude=args.exclude,
            outdir=args.outdir,
            lumi_label=args.lumi,
            eta_label=eta_label,
        )

    print("Done.")


if __name__ == "__main__":
    main()
