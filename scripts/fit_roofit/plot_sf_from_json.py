#!/usr/bin/env python3
import argparse, json
from pathlib import Path
from typing import Dict, Any, List, Tuple
import matplotlib.pyplot as plt

def save_figure(fig, out_path: Path, dpi: int = 160) -> None:
    """Save a figure as both PNG and PDF next to out_path."""
    out_path = Path(out_path)
    for suffix in (".png", ".pdf"):
        target = out_path.with_suffix(suffix)
        fig.savefig(target, dpi=dpi)
        print(f"Wrote {target}")

def load_json(path: Path) -> Dict[str, Any]:
    with path.open() as f:
        return json.load(f)

def get_correction(payload: Dict[str, Any], name_substring: str) -> Dict[str, Any]:
    for corr in payload.get("corrections", []):
        if name_substring in corr["name"]:
            return corr
    raise KeyError(f"Could not find a correction with name containing {name_substring}")

def pick_in_category(node: Dict[str, Any], input_name: str, key) -> Dict[str, Any]:
    assert node["nodetype"] == "category" and node["input"] == input_name
    for kv in node["content"]:
        if kv["key"] == key:
            return kv["value"]
    raise KeyError(f"Key {key} not found under category {input_name}")

def pick_in_binning(node: Dict[str, Any], x: float) -> Dict[str, Any]:
    assert node["nodetype"] == "binning"
    edges = node["edges"]
    if not (edges[0] <= x <= edges[-1]):
        flow = node.get("flow", "error")
        if flow == "clamp":
            # return first or last, but keep structure homogeneous
            idx = 0 if x < edges[0] else len(edges) - 2
            return node["content"][idx]
        else:
            raise ValueError(f"value {x} outside edges {edges} with flow={flow}")
    # find bin
    for i in range(len(edges) - 1):
        if edges[i] <= x < edges[i + 1] or (i == len(edges) - 2 and x == edges[-1]):
            return node["content"][i]
    raise RuntimeError("bin search failed")

def get_pt_bins_for_slice(corr_data: Dict[str, Any], systematic: str, wp: str, flavor: int,
                          eta_probe: float) -> Tuple[List[Tuple[float,float]], List[float]]:
    sys_node = pick_in_category(corr_data, "systematic", systematic)
    wp_node = pick_in_category(sys_node, "working_point", wp)
    flav_node = pick_in_category(wp_node, "flavor", flavor)
    # eta binning, content is a list of pt nodes
    assert flav_node["nodetype"] == "binning" and flav_node["input"] == "abseta"
    # choose the eta bin that contains eta_probe
    eta_edges = flav_node["edges"]
    # find matching index
    chosen_idx = None
    for i in range(len(eta_edges) - 1):
        if eta_edges[i] <= eta_probe < eta_edges[i+1] or (i == len(eta_edges) - 2 and eta_probe == eta_edges[-1]):
            chosen_idx = i
            break
    if chosen_idx is None:
        raise ValueError(f"|eta|={eta_probe} not inside {eta_edges}")
    pt_node = flav_node["content"][chosen_idx]
    assert pt_node["nodetype"] == "binning" and pt_node["input"] == "pt"
    pt_edges = pt_node["edges"]
    values = pt_node["content"]
    # build bin tuples and values
    bins = [(pt_edges[i], pt_edges[i+1]) for i in range(len(pt_edges) - 1)]
    return bins, values

def build_envelope(corr_data: Dict[str, Any], wp: str, flavor: int, eta_probe: float,
                   central_name: str = "central",
                   include_only: List[str] = None,
                   exclude: List[str] = None) -> Tuple[List[Tuple[float,float]], List[float], List[float], List[float]]:
    # central
    bins, cvals = get_pt_bins_for_slice(corr_data, central_name, wp, flavor, eta_probe)
    # all systematic keys
    sys_keys = [kv["key"] for kv in corr_data["content"]]
    sys_keys = [k for k in sys_keys if k != central_name]
    if include_only:
        # keep only those that contain any of the substrings
        sys_keys = [k for k in sys_keys if any(s in k for s in include_only)]
    if exclude:
        sys_keys = [k for k in sys_keys if all(s not in k for s in exclude)]
    # accumulate deltas
    up = [0.0 for _ in cvals]
    down = [0.0 for _ in cvals]
    # track whether any syst was used
    used_any = False
    for sk in sys_keys:
        try:
            _, svals = get_pt_bins_for_slice(corr_data, sk, wp, flavor, eta_probe)
        except KeyError:
            continue
        if len(svals) != len(cvals):
            # skip mismatched shapes
            continue
        used_any = True
        for i, (c, s) in enumerate(zip(cvals, svals)):
            d = s - c
            if d > up[i]:
                up[i] = d
            if d < down[i]:
                down[i] = d
    if not used_any:
        print("Warning, no non central systematics found after filters, band will be zero")
    # convert to band values
    up_vals = [c + u for c, u in zip(cvals, up)]
    down_vals = [c + d for c, d in zip(cvals, down)]
    return bins, cvals, down_vals, up_vals

def get_individual_syst_deltas(
    corr_data: Dict[str, Any], wp: str, flavor: int, eta_probe: float,
    central_name: str = "central",
    exclude: List[str] = None,
) -> Tuple[List[Tuple[float,float]], List[float], Dict[str, Tuple[List[float], List[float]]]]:
    """Return (bins, central_values, {syst_name: (delta_up_per_bin, delta_down_per_bin)}).

    Pairs up_X / down_X into a single entry keyed by X.
    The bare 'up'/'down' (total) is keyed as 'total'.
    """
    bins, cvals = get_pt_bins_for_slice(corr_data, central_name, wp, flavor, eta_probe)
    sys_keys = [kv["key"] for kv in corr_data["content"]]
    sys_keys = [k for k in sys_keys if k != central_name]

    # Collect raw values per systematic key
    raw: Dict[str, List[float]] = {}
    for sk in sys_keys:
        try:
            _, svals = get_pt_bins_for_slice(corr_data, sk, wp, flavor, eta_probe)
        except KeyError:
            continue
        if len(svals) != len(cvals):
            continue
        raw[sk] = svals

    # Pair up_X / down_X into deltas keyed by X
    paired: Dict[str, Tuple[List[float], List[float]]] = {}

    # bare up/down → "total"
    if "up" in raw and "down" in raw:
        paired["total"] = (
            [s - c for s, c in zip(raw["up"], cvals)],
            [c - s for s, c in zip(raw["down"], cvals)],
        )

    # named systematics
    up_names = {k[3:] for k in raw if k.startswith("up_")}
    down_names = {k[5:] for k in raw if k.startswith("down_")}
    syst_names = sorted(up_names & down_names)

    if exclude:
        syst_names = [n for n in syst_names if all(e not in n for e in exclude)]

    for name in syst_names:
        up_vals = raw[f"up_{name}"]
        dn_vals = raw[f"down_{name}"]
        paired[name] = (
            [s - c for s, c in zip(up_vals, cvals)],
            [c - s for s, c in zip(dn_vals, cvals)],
        )

    return bins, cvals, paired


def bin_centers(bins: List[Tuple[float,float]]) -> List[float]:
    return [(lo + hi) / 2.0 for lo, hi in bins]

def format_table(bins, c, lo, hi) -> str:
    lines = ["pt_lo pt_hi   central    band_low   band_high"]
    for (plo, phi), cv, lv, hv in zip(bins, c, lo, hi):
        lines.append(f"{plo:5.0f} {phi:5.0f}   {cv:8.6f}  {lv:8.6f}  {hv:8.6f}")
    return "\n".join(lines)


# ---------- colour palette for individual systematics ----------
_SYST_COLORS = [
    "#e41a1c", "#377eb8", "#4daf4a", "#984ea3", "#ff7f00",
    "#a65628", "#f781bf", "#999999", "#66c2a5", "#fc8d62",
    "#8da0cb", "#e78ac3", "#a6d854", "#ffd92f", "#e5c494",
]

def _color_for(idx: int) -> str:
    return _SYST_COLORS[idx % len(_SYST_COLORS)]


def plot_breakdown(bins, cvals, paired, wp, flavor, eta, out_path: Path, group_jes: bool = True):
    """Second plot: SF central with total band and individual syst as coloured lines.

    When group_jes=True (default), all jes_* split sources are collapsed into a
    single 'JES (reduced)' envelope band instead of being shown as individual lines.
    Set group_jes=False to see each reduced JES source separately.
    """
    import numpy as np

    xs = np.array(bin_centers(bins))
    cv = np.array(cvals)
    n_bins = len(cv)

    fig, ax = plt.subplots(figsize=(8, 5.5), constrained_layout=True)

    ax.axhline(1.0, color="gray", ls="--", lw=0.8)

    # Separate total from named systematics
    total_pair = paired.pop("total", None)

    # Optionally group all jes_* sources into one combined JES band
    if group_jes:
        jes_up = np.zeros(n_bins)
        jes_dn = np.zeros(n_bins)
        jes_names = [n for n in list(paired.keys()) if n.startswith("jes_")]
        for name in jes_names:
            delta_up, delta_dn = paired.pop(name)
            sym = np.array([max(abs(u), abs(d)) for u, d in zip(delta_up, delta_dn)])
            jes_up = np.maximum(jes_up, sym)
            jes_dn = np.maximum(jes_dn, sym)
        if jes_names:
            # Store the grouped JES as a single entry
            paired["JES (reduced)"] = (list(jes_up), list(jes_dn))

    syst_names = sorted(paired.keys())

    # Total uncertainty band
    if total_pair is not None:
        hi = cv + np.array(total_pair[0])
        lo = cv - np.array(total_pair[1])
        ax.fill_between(xs, lo, hi, alpha=0.20, color="black", label="total unc.", zorder=1)

    # Individual systematics as lines (central ± symmetrised δ)
    for idx, name in enumerate(syst_names):
        delta_up, delta_dn = paired[name]
        sym = np.array([max(abs(u), abs(d)) for u, d in zip(delta_up, delta_dn)])
        color = _color_for(idx)
        ax.plot(xs, cv + sym, color=color, ls="-", lw=1.2, label=name, zorder=2)
        ax.plot(xs, cv - sym, color=color, ls="-", lw=1.2, zorder=2)

    # Central values on top
    ax.plot(xs, cv, "ko", ms=4, zorder=5, label="central")

    ax.set_xlabel("pT [GeV]")
    ax.set_ylabel("Scale factor")
    ax.set_title(f"SF breakdown, wp={wp}, flavor={flavor}, |η|∼{eta}")
    ax.legend(fontsize=7, loc="best", ncol=3)
    ax.grid(True, alpha=0.3)

    save_figure(fig, out_path)
    plt.close(fig)


# ---------- combined all-working-points plot (CMS style) ----------

# Per-WP display style: colour + label, matching the DY light-mistag reference.
_WP_STYLE = {
    "L":   {"color": "#7e2f8e", "marker": "o", "label": "L WP"},   # purple
    "M":   {"color": "#4c8bf5", "marker": "+", "label": "M WP"},   # blue
    "T":   {"color": "#f5a623", "marker": "s", "label": "T WP"},   # orange
    "XT":  {"color": "#e8000b", "marker": "+", "label": "XT WP"},  # red
    "XXT": {"color": "#2ca02c", "marker": "s", "label": "XXT WP"}, # green
}

# Fallback palette for any unexpected WP key
_WP_FALLBACK_COLORS = ["#7e2f8e", "#4c8bf5", "#f5a623", "#e8000b", "#2ca02c", "#17becf"]


def detect_working_points(corr_data: Dict[str, Any],
                          central_name: str = "central") -> List[str]:
    """Return the list of working-point keys available in the correction."""
    sys_node = pick_in_category(corr_data, "systematic", central_name)
    assert sys_node["nodetype"] == "category" and sys_node["input"] == "working_point"
    return [kv["key"] for kv in sys_node["content"]]


def plot_all_working_points(
    corr_data: Dict[str, Any],
    wps: List[str],
    flavor: int,
    eta_probe: float,
    out_path: Path,
    central_name: str = "central",
    exclude: List[str] = None,
    flavor_label: str = "b",
    campaign_label: str = "",
    tagger_label: str = "UParTAK4",
    sublabel: str = "",
    y_range: Tuple[float, float] = (0.6, 2.0),
) -> None:
    """Overlay the total-uncertainty SF for every working point on one canvas.
    """
    import numpy as np

    try:
        import mplhep as hep
        plt.style.use(hep.style.CMS)
        _have_hep = True
    except Exception:
        _have_hep = False

    fig, ax = plt.subplots(figsize=(9, 6), constrained_layout=True)
    ax.axhline(1.0, color="gray", ls="--", lw=0.8, zorder=0)

    n_wp = len(wps)
    ref_bins = None  # shared pt bins (from first successful WP)
    for iwp, wp in enumerate(wps):
        try:
            bins, cvals, low, high = build_envelope(
                corr_data, wp=wp, flavor=flavor, eta_probe=eta_probe,
                central_name=central_name, exclude=exclude,
            )
        except (KeyError, ValueError) as exc:
            print(f"  [skip] WP={wp}: {exc}")
            continue

        if ref_bins is None:
            ref_bins = bins

        # Real pt positions: marker at the bin centre, horizontal bar spanning
        # the full pt bin width.
        centers = np.array(bin_centers(bins))
        widths = np.array([hi - lo for lo, hi in bins])

        cv = np.array(cvals)
        yerr_lo = cv - np.array(low)
        yerr_hi = np.array(high) - cv

        style = _WP_STYLE.get(
            wp,
            {"color": _WP_FALLBACK_COLORS[iwp % len(_WP_FALLBACK_COLORS)],
             "marker": "o", "label": f"{wp} WP"},
        )

        ax.errorbar(
            centers, cv,
            xerr=widths / 2.0,
            yerr=[yerr_lo, yerr_hi],
            fmt=style["marker"],
            color=style["color"],
            markersize=6,
            elinewidth=1.2,
            capsize=0,
            label=f"{flavor_label} jet SF ({style['label']})",
            zorder=3,
        )

    ax.set_xlabel(r"jet $p_{T}$ (GeV)")
    ax.set_ylabel(r"SF$_{%s}$" % flavor_label)
    ax.set_ylim(*y_range)

    # Linear axis with true pt spacing; clip the (often wide) last bin so the
    # plot is not dominated by the overflow bin.
    if ref_bins is not None:
        x_lo = ref_bins[0][0]
        last_lo, last_hi = ref_bins[-1]
        # Cap the visible upper edge at 2x the last bin's lower edge (or its true
        # upper edge if that is smaller), matching the reference plot style.
        x_hi = min(last_hi, 2.0 * last_lo)
        ax.set_xlim(x_lo, x_hi)

    # CMS-style header
    if _have_hep:
        import mplhep as hep
        hep.cms.text("Internal", ax=ax, loc=0)
        if campaign_label:
            ax.text(1.0, 1.005, campaign_label, transform=ax.transAxes,
                    ha="right", va="bottom", fontsize=15)
    else:
        ax.text(0.0, 1.01, "CMS", transform=ax.transAxes, ha="left", va="bottom",
                fontsize=17, fontweight="bold")
        ax.text(0.11, 1.01, "Internal", transform=ax.transAxes, ha="left",
                va="bottom", fontsize=14, style="italic")
        if campaign_label:
            ax.text(1.0, 1.01, campaign_label, transform=ax.transAxes,
                    ha="right", va="bottom", fontsize=14)

    # In-plot title line (tagger + measurement description)
    title_bits = [tagger_label]
    if sublabel:
        title_bits.append(f"({sublabel})")
    ax.text(0.5, 0.95, " ".join(title_bits), transform=ax.transAxes,
            ha="center", va="top", fontsize=13)

    ax.legend(loc="upper left", ncol=2, fontsize=10, frameon=False,
              bbox_to_anchor=(0.03, 0.90))
    ax.grid(True, which="major", alpha=0.25)

    save_figure(fig, out_path)
    plt.close(fig)


def main():
    ap = argparse.ArgumentParser(description="Plot SF with envelope uncertainty band from jsonpog file")
    ap.add_argument("json", type=Path, help="Path to json file")
    ap.add_argument("--corr-name-contains", default="kinfit", help="Substring to identify the SF correction")
    ap.add_argument("--wp", default="L", help="Working point key, for example L, M, T, XT, XXT")
    ap.add_argument("--flavor", type=int, default=5, help="Hadron flavor, 5 for b, 4 for c, 0 for udsg")
    ap.add_argument("--eta", type=float, default=0.5, help="Absolute eta probe inside the desired abseta bin")
    ap.add_argument("--central", default="central", help="Name of central systematic")
    ap.add_argument("--only", nargs="*", default=None, help="Include only systematics containing any of these substrings")
    ap.add_argument("--exclude", nargs="*", default=None, help="Exclude systematics containing any of these substrings, for example statistic")
    ap.add_argument("--no-group-jes", dest="group_jes", action="store_false",
                    help="Show each reduced JES source as a separate line in the breakdown plot "
                         "instead of collapsing them into one 'JES (reduced)' band")
    ap.set_defaults(group_jes=True)
    ap.add_argument("--out", type=Path, default=Path("sf_band.png"), help="Output image file")
    ap.add_argument("--all-wps", action="store_true",
                    help="Produce a single combined plot overlaying all working points "
                         "(CMS-style, like the DY light-mistag summary)")
    ap.add_argument("--wps", nargs="*", default=None,
                    help="Explicit list of working points for --all-wps (default: auto-detect all)")
    ap.add_argument("--flavor-label", default=None,
                    help="Flavour label for axis/legend, e.g. 'b', 'c', 'light' (default: inferred from --flavor)")
    ap.add_argument("--campaign-label", default="",
                    help="Top-right header text, e.g. 'Summer24 cWP'")
    ap.add_argument("--tagger-label", default="UParTAK4",
                    help="In-plot tagger label")
    ap.add_argument("--sublabel", default="",
                    help="In-plot description, e.g. 'ttbar dilepton kinematic fit'")
    ap.add_argument("--ymin", type=float, default=0.6, help="Y-axis lower limit for combined plot")
    ap.add_argument("--ymax", type=float, default=2.0, help="Y-axis upper limit for combined plot")
    args = ap.parse_args()

    payload = load_json(args.json)
    corr = get_correction(payload, args.corr_name_contains)
    data = corr["data"]

    # Infer a sensible flavour label if not given
    _flavor_default = {5: "b", 4: "c", 0: "light"}
    flavor_label = args.flavor_label or _flavor_default.get(args.flavor, str(args.flavor))

    # ---------- combined all-working-points plot ----------
    if args.all_wps:
        wps = args.wps or detect_working_points(data, central_name=args.central)
        print(f"Combined plot for working points: {wps}")
        plot_all_working_points(
            data, wps=wps, flavor=args.flavor, eta_probe=args.eta,
            out_path=args.out, central_name=args.central, exclude=args.exclude,
            flavor_label=flavor_label, campaign_label=args.campaign_label,
            tagger_label=args.tagger_label, sublabel=args.sublabel,
            y_range=(args.ymin, args.ymax),
        )
        return

    bins, cvals, low, high = build_envelope(
        data, wp=args.wp, flavor=args.flavor, eta_probe=args.eta,
        central_name=args.central, include_only=args.only, exclude=args.exclude
    )

    # Print a small table for sanity
    print(format_table(bins, cvals, low, high))

    # Plot 1: envelope band (original)
    xs = bin_centers(bins)
    plt.figure()
    plt.plot(xs, cvals, marker="o")
    plt.fill_between(xs, low, high, alpha=0.3, linewidth=0)
    plt.xlabel("pT [GeV]")
    plt.ylabel("Scale factor")
    plt.title(f"SF, wp={args.wp}, flavor={args.flavor}, |eta|~{args.eta}")
    plt.grid(True)
    plt.tight_layout()
    save_figure(plt.gcf(), args.out)

    # Plot 2: breakdown of individual systematic contributions
    bins2, cvals2, paired = get_individual_syst_deltas(
        data, wp=args.wp, flavor=args.flavor, eta_probe=args.eta,
        central_name=args.central, exclude=args.exclude,
    )
    out2 = args.out.with_name(args.out.stem + "_breakdown" + args.out.suffix)
    plot_breakdown(bins2, cvals2, paired, args.wp, args.flavor, args.eta, out2,
                   group_jes=args.group_jes)

if __name__ == "__main__":
    main()
