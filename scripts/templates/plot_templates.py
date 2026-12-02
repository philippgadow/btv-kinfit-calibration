#!/usr/bin/env python3
"""Step 07 — data/MC plots of the kinematic discriminant from the fit templates.

Reads the template file of step 06 (fit_templates_<TAGGER>.root) and draws,
before any fit (pre-fit):

* for every pT slice: the discriminant of all selected jets
  (``<flav>_pass0_slice<i>``, no b-tagging requirement)
* for every working point and pT slice: jets that pass and that fail the
  working point (``<flav>_{pass,fail}<wp>_slice<i>``), side by side. The x axis
  of these templates is ``kindisc + 2*(njets-2)``, i.e. three blocks for events
  with 2, 3 and >= 4 jets, exactly as they enter the fit.

The MC is stacked by jet flavour (b, c, light) plus the minor backgrounds, if
present. As in the datacards (scripts/fit_combine/create_datacards.py), the
total MC is normalised to data with ONE factor per working point and pT slice,
common to pass and fail, so the pass/fail split (which measures SF_b) is
shown as predicted by the simulation.

The hatched band is the MC uncertainty from the shape systematics in the
template file: for every systematic, the varied total MC is normalised to the
nominal total (shape only, like the fit), the larger of the up/down deviations
is taken per bin, and all systematics are added in quadrature.

Example:
  python3 scripts/templates/plot_templates.py \\
      -i output/fit_results/Summer24_2024/fit_templates_btagUParTAK4B.root \\
      -o output/plots/kindisc_datamc/Summer24_2024 --wp-names L,M,T,XT,XXT
"""
import argparse
import os
import re
import sys

import numpy as np
import uproot
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.backends.backend_pdf import PdfPages
import mplhep as hep

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
from sfb_binning import SLICEBINS_LIST  # noqa: E402

# Stack order (bottom to top), legend label, colour
PROCESSES = [
    ("minor", "minor bkg. (non-$t\\bar{t}$)", "#94a4a2"),
    ("other", "light jets", "#5790fc"),
    ("c",     "c jets",     "#f89c20"),
    ("b",     "b jets",     "#e42536"),
]
NJET_LABELS = ["2 jets", "3 jets", "$\\geq$4 jets"]


class Templates:
    """Thin reader around the template file."""

    def __init__(self, path):
        self.f = uproot.open(path)
        self.keys = {k.split(";")[0] for k in self.f.keys()}

    def get(self, name):
        """(values, edges) of a histogram, or None if it does not exist."""
        if name not in self.keys:
            return None
        h = self.f[name]
        return h.values(flow=False).astype(float), h.axis().edges()

    def systematics(self, prefix):
        """Names of the up/down pairs available for histogram <prefix><syst>{up,dn}."""
        pat = re.compile(re.escape(prefix) + r"(.+?)(up|dn)$")
        names = set()
        for k in self.keys:
            m = pat.match(k)
            if m:
                names.add(m.group(1))
        return sorted(names)


def mc_stack(tpl, region, syst=""):
    """{process: values} for one region, e.g. region='pass1_slice0'."""
    out = {}
    for proc, _, _ in PROCESSES:
        # minor backgrounds are nominal-only (also in the fit)
        name = f"{proc}_{region}{syst if proc != 'minor' else ''}"
        h = tpl.get(name)
        if h is not None:
            out[proc] = h[0]
    return out


def syst_band(tpl, region, nominal_total):
    """Per-bin shape uncertainty on the total MC (see module docstring)."""
    var2 = np.zeros_like(nominal_total)
    nom_int = nominal_total.sum()
    for syst in tpl.systematics(f"b_{region}"):
        devs = []
        for d in ("up", "dn"):
            stack = mc_stack(tpl, region, syst + d)
            if "b" not in stack:
                continue
            tot = sum(stack.values())
            if tot.sum() > 0:
                tot = tot * (nom_int / tot.sum())
            devs.append(np.abs(tot - nominal_total))
        if devs:
            var2 += np.max(devs, axis=0) ** 2
    return np.sqrt(var2)


def draw_panel(ax, rax, edges, data, stack, band, title, njet_blocks):
    """One data/MC panel with ratio below."""
    centers = 0.5 * (edges[1:] + edges[:-1])
    total = sum(stack.values()) if stack else np.zeros_like(data)

    procs = [p for p in PROCESSES if p[0] in stack]
    hep.histplot([stack[p] for p, _, _ in procs], edges, ax=ax, stack=True,
                 histtype="fill", label=[lab for _, lab, _ in procs],
                 color=[col for _, _, col in procs])
    ax.stairs(total + band, edges, baseline=total - band, fill=True,
              facecolor="none", edgecolor="grey", hatch="////", linewidth=0,
              label="MC syst. (shape)")
    ax.errorbar(centers, data, yerr=np.sqrt(data), fmt="ko", markersize=3,
                label="Data")
    ax.set_ylabel("Jets / bin")
    ax.set_ylim(0, 1.6 * max(data.max(), (total + band).max(), 1))
    ax.text(0.02, 0.97, title, ha="left", va="top", fontsize=12,
            transform=ax.transAxes)

    with np.errstate(divide="ignore", invalid="ignore"):
        ratio = np.where(total > 0, data / total, np.nan)
        rerr = np.where(total > 0, np.sqrt(data) / total, np.nan)
        rband = np.where(total > 0, band / total, 0)
    rax.stairs(1 + rband, edges, baseline=1 - rband, fill=True, facecolor="none",
               edgecolor="grey", hatch="////", linewidth=0)
    rax.errorbar(centers, ratio, yerr=rerr, fmt="ko", markersize=3)
    rax.axhline(1, color="k", lw=0.8, ls="--")
    rax.set_ylim(0.5, 1.5)
    rax.set_ylabel("Data / MC")

    if njet_blocks:
        width = (edges[-1] - edges[0]) / 3
        for i in range(1, 3):
            x = edges[0] + i * width
            ax.axvline(x, color="k", lw=0.8, ls=":")
            rax.axvline(x, color="k", lw=0.8, ls=":")
        for i, lab in enumerate(NJET_LABELS):
            ax.text(edges[0] + (i + 0.5) * width, 0.78, lab, ha="center",
                    va="top", fontsize=12, transform=ax.get_xaxis_transform())
        # each block covers kindisc from -1 to 1
        ticks = [edges[0] + i * width + t * width / 2 for i in range(3) for t in (0, 1)]
        rax.set_xticks(ticks + [edges[-1]])
        rax.set_xticklabels(["-1", "0"] * 3 + ["1"])
        rax.set_xlabel("kinematic discriminant (2 | 3 | $\\geq$4 jets)")
    else:
        rax.set_xlabel("kinematic discriminant")
    rax.set_xlim(edges[0], edges[-1])


def new_figure(ncols):
    fig, axes = plt.subplots(2, ncols, figsize=(8 * ncols, 8), sharex="col",
                             gridspec_kw={"height_ratios": [3, 1], "hspace": 0.05},
                             squeeze=False)
    return fig, axes


def cms_label(ax, lumi):
    hep.cms.label("Preliminary", data=True, ax=ax, fontsize=13,
                  rlabel=f"{lumi / 1000.0:.1f} fb$^{{-1}}$ (13.6 TeV)")


def plot_inclusive(tpl, islice, lo, hi, lumi, tagger):
    region = f"pass0_slice{islice}"
    d = tpl.get(f"data_{region}")
    if d is None:
        return None
    data, edges = d
    stack = mc_stack(tpl, region)
    total = sum(stack.values())
    sf = data.sum() / total.sum() if total.sum() > 0 else 1.0
    stack = {k: v * sf for k, v in stack.items()}
    band = syst_band(tpl, region, total) * sf

    # pass0 is only filled in the first block (kindisc in [-1, 1])
    keep = edges[1:] <= edges[0] + (edges[-1] - edges[0]) / 3 + 1e-9
    nb = int(keep.sum())
    edges = edges[: nb + 1]
    data, band = data[:nb], band[:nb]
    stack = {k: v[:nb] for k, v in stack.items()}

    fig, axes = new_figure(1)
    draw_panel(axes[0, 0], axes[1, 0], edges, data, stack, band,
               f"all jets, {lo} < $p_T$ < {hi} GeV", njet_blocks=False)
    cms_label(axes[0, 0], lumi)
    axes[0, 0].legend(loc="upper right", fontsize=11, frameon=False)
    axes[0, 0].text(0.02, 0.90, f"MC normalised to data (x {sf:.3g})", ha="left",
                    va="top", fontsize=11, transform=axes[0, 0].transAxes)
    return fig


def plot_wp(tpl, iwp, wpname, islice, lo, hi, lumi, tagger):
    regions = {s: f"{s}{iwp}_slice{islice}" for s in ("pass", "fail")}
    data = {s: tpl.get(f"data_{r}") for s, r in regions.items()}
    if any(v is None for v in data.values()):
        return None
    stacks = {s: mc_stack(tpl, r) for s, r in regions.items()}
    totals = {s: sum(stacks[s].values()) for s in regions}

    # one common factor for pass + fail, as in the datacards
    mc_sum = totals["pass"].sum() + totals["fail"].sum()
    data_sum = data["pass"][0].sum() + data["fail"][0].sum()
    sf = data_sum / mc_sum if mc_sum > 0 else 1.0

    fig, axes = new_figure(2)
    for col, s in enumerate(("pass", "fail")):
        values, edges = data[s]
        stack = {k: v * sf for k, v in stacks[s].items()}
        band = syst_band(tpl, regions[s], totals[s]) * sf
        eff = data[s][0].sum() / data_sum if data_sum > 0 else 0
        draw_panel(axes[0, col], axes[1, col], edges, values, stack, band,
                   f"{s} {wpname} ({tagger}), {lo} < $p_T$ < {hi} GeV",
                   njet_blocks=True)
        cms_label(axes[0, col], lumi)
        axes[0, col].text(0.02, 0.90, f"{s}: {eff:.1%} of the data jets", ha="left",
                          va="top", fontsize=11, transform=axes[0, col].transAxes)
    axes[0, 0].legend(loc="upper right", fontsize=11, frameon=False,
                      bbox_to_anchor=(1.0, 0.72))
    axes[0, 1].text(0.02, 0.84, f"MC normalised to data, pass+fail (x {sf:.3g})",
                    ha="left", va="top", fontsize=11, transform=axes[0, 1].transAxes)
    return fig


def save(fig, outdir, name, pdf):
    fig.savefig(os.path.join(outdir, name + ".png"), dpi=110, bbox_inches="tight")
    pdf.savefig(fig, bbox_inches="tight")
    plt.close(fig)


def main():
    p = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    p.add_argument("-i", "--input", required=True, help="fit_templates_<TAGGER>.root")
    p.add_argument("-o", "--outdir", required=True)
    p.add_argument("-t", "--tagger", default="UParTAK4B", help="tagger name for the titles")
    p.add_argument("--wp-names", default="L,M,T,XT,XXT",
                   help="comma-separated working point names, in template order (wp1, wp2, ...)")
    p.add_argument("-l", "--lumi", type=float, default=109634, help="luminosity in /pb (label only)")
    args = p.parse_args()

    hep.style.use("CMS")
    plt.rcParams.update({"axes.labelsize": 18, "xtick.labelsize": 15,
                         "ytick.labelsize": 15})
    tpl = Templates(args.input)
    os.makedirs(args.outdir, exist_ok=True)

    stamp = tpl.f["slicebins"].member("fTitle") if "slicebins" in tpl.keys else None
    expected = ",".join(f"{lo}-{hi}" for lo, hi in SLICEBINS_LIST)
    if stamp is not None and stamp != expected:
        sys.exit(f"ERROR: template binning {stamp} != configured binning {expected}")

    wp_names = args.wp_names.split(",")
    n = 0
    with PdfPages(os.path.join(args.outdir, "kindisc_inclusive.pdf")) as pdf:
        for islice, (lo, hi) in enumerate(SLICEBINS_LIST):
            fig = plot_inclusive(tpl, islice, lo, hi, args.lumi, args.tagger)
            if fig is not None:
                save(fig, args.outdir, f"kindisc_inclusive_slice{islice}", pdf)
                n += 1
    for iwp, wpname in enumerate(wp_names, start=1):
        with PdfPages(os.path.join(args.outdir, f"kindisc_{wpname}.pdf")) as pdf:
            for islice, (lo, hi) in enumerate(SLICEBINS_LIST):
                fig = plot_wp(tpl, iwp, wpname, islice, lo, hi, args.lumi, args.tagger)
                if fig is not None:
                    save(fig, args.outdir, f"kindisc_{wpname}_slice{islice}", pdf)
                    n += 1
    print(f"Wrote {n} plots to {args.outdir}/ (PNG per plot, one PDF per working point)")


if __name__ == "__main__":
    main()
