#!/usr/bin/env python3
import argparse, json
from pathlib import Path
from typing import Dict, Any, List, Tuple
import matplotlib.pyplot as plt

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

def bin_centers(bins: List[Tuple[float,float]]) -> List[float]:
    return [(lo + hi) / 2.0 for lo, hi in bins]

def format_table(bins, c, lo, hi) -> str:
    lines = ["pt_lo pt_hi   central    band_low   band_high"]
    for (plo, phi), cv, lv, hv in zip(bins, c, lo, hi):
        lines.append(f"{plo:5.0f} {phi:5.0f}   {cv:8.6f}  {lv:8.6f}  {hv:8.6f}")
    return "\n".join(lines)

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
    ap.add_argument("--out", type=Path, default=Path("sf_band.png"), help="Output image file")
    args = ap.parse_args()

    payload = load_json(args.json)
    corr = get_correction(payload, args.corr_name_contains)
    data = corr["data"]

    bins, cvals, low, high = build_envelope(
        data, wp=args.wp, flavor=args.flavor, eta_probe=args.eta,
        central_name=args.central, include_only=args.only, exclude=args.exclude
    )

    # Print a small table for sanity
    print(format_table(bins, cvals, low, high))

    # Plot
    xs = bin_centers(bins)
    plt.figure()
    plt.plot(xs, cvals, marker="o")
    plt.fill_between(xs, low, high, alpha=0.3, linewidth=0)
    plt.xlabel("pT [GeV]")
    plt.ylabel("Scale factor")
    plt.title(f"SF, wp={args.wp}, flavor={args.flavor}, |eta|~{args.eta}")
    plt.grid(True)
    plt.tight_layout()
    plt.savefig(args.out, dpi=160)
    print(f"Wrote {args.out}")

if __name__ == "__main__":
    main()
