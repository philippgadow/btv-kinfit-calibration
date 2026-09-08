#!/usr/bin/env python3
"""
Validation plots for the data-driven fake-lepton estimate.

The estimate is  N_fake(OS) = R * [ N_SS(data) - N_SS(prompt MC) ]  built by
build_fake_templates.py. These plots check the three things that can silently go
wrong with it:

  1. SAME-SIGN CLOSURE -- does prompt MC plus the fake remainder add up to the
     same-sign data it was derived from? By construction the totals match, so the
     informative part is the SHAPE: a prompt MC that mismodels the same-sign
     region leaves structure in the ratio, and that structure propagates straight
     into the fake template.

  2. FLAVOUR COMPOSITION -- the fake tag rate versus the light/charm/b reference
     rates. Non-prompt leptons come mostly from heavy-flavour decays, so the
     fakes should sit between the light and charm mistag rates and fall steeply
     with working-point tightness. A flat or b-like tag rate means the estimate
     is picking up real b-jets instead.

  3. KINDISC SHAPE vs the measurement region -- fakes are non-ttbar-like, so
     their kindisc distribution should be shifted to low values relative to the
     ttbar templates. If it tracks ttbar, the same-sign region is not selecting
     what we think it is.

Usage:
  python3 plot_fake_validation.py --fake-file <fake_templates.root> \
      --shapes-dir <combine_datacards dir> -o <outdir>
"""
import argparse
import os

import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
import mplhep as hep
import numpy as np
import uproot

plt.style.use(hep.style.CMS)

NKD = 10          # kindisc bins per njet block
NJET_BLOCKS = 3   # njets = 2, 3, 4
LOWPT_SLICES = (0, 1)
SLICE_LABEL = {0: "15-20 GeV", 1: "20-30 GeV"}
WP_LABEL = {1: "Loose", 2: "Medium", 3: "Tight", 4: "XTight", 5: "XXTight"}


def _kindisc_edges():
    return np.linspace(-1.0, 1.0, NKD + 1)


def _collapse_njet(arr):
    """Sum the three njet blocks into a single kindisc distribution."""
    a = np.asarray(arr, dtype=float)
    return a.reshape(NJET_BLOCKS, NKD).sum(axis=0)


def plot_tag_rate(fake, outdir, lumi_label):
    """Fake tag rate vs working point, against the flavour reference rates."""
    fig, ax = plt.subplots(figsize=(9, 7))
    wps = sorted({wp for wp, _ in fake})
    for islice in LOWPT_SLICES:
        rates = []
        for wp in wps:
            p, f = fake.get((wp, islice), (None, None))
            if p is None:
                rates.append(np.nan)
                continue
            tot = p.sum() + f.sum()
            rates.append(p.sum() / tot if tot > 0 else np.nan)
        ax.plot(wps, rates, marker="o", lw=2, label=f"fakes, {SLICE_LABEL[islice]}")
    # Flavour reference at WP1, 15-20 GeV (from the measurement-region templates).
    for y, lbl, c in ((0.301, "light mistag", "tab:green"),
                      (0.564, "charm mistag", "tab:orange"),
                      (0.909, "b efficiency", "tab:red")):
        ax.axhline(y, ls="--", lw=1.2, color=c, alpha=0.8)
        ax.text(wps[-1], y, f" {lbl}", va="center", fontsize=13, color=c)
    ax.set_xlabel("Working point")
    ax.set_ylabel("Tagged fraction")
    ax.set_xticks(wps)
    ax.set_xticklabels([WP_LABEL.get(w, str(w)) for w in wps])
    ax.set_ylim(0, 1.0)
    ax.legend(loc="upper right", fontsize=14)
    hep.cms.label("Preliminary", data=True, lumi=lumi_label, ax=ax)
    out = os.path.join(outdir, "fake_tag_rate_vs_wp.png")
    fig.savefig(out, dpi=150, bbox_inches="tight")
    plt.close(fig)
    return out


def plot_kindisc(fake, shapes_dir, outdir, lumi_label):
    """Fake kindisc shape against the ttbar (b) and non-b templates."""
    outs = []
    for islice in LOWPT_SLICES:
        key = (1, islice)
        if key not in fake:
            continue
        fp, ff = fake[key]
        fake_kd = _collapse_njet(fp) + _collapse_njet(ff)
        path = os.path.join(shapes_dir, f"shapes_wp1_slice{islice}.root")
        if not os.path.isfile(path):
            continue
        with uproot.open(path) as fh:
            b = sum(_collapse_njet(fh[c]["b"].values()) for c in ("pass", "fail"))
            nb = sum(_collapse_njet(fh[c]["nonb"].values()) for c in ("pass", "fail"))
        edges = _kindisc_edges()
        fig, ax = plt.subplots(figsize=(9, 7))
        for h, lbl, c in ((b, "ttbar b", "tab:red"),
                          (nb, "ttbar non-b", "tab:blue"),
                          (fake_kd, "fakes (same-sign)", "k")):
            tot = h.sum()
            if tot <= 0:
                continue
            hep.histplot(h / tot, edges, ax=ax, label=lbl, color=c, lw=2,
                         histtype="step")
        ax.set_xlabel("kindisc")
        ax.set_ylabel("Normalised to unit area")
        ax.legend(loc="upper right", fontsize=14,
                  title=f"WP1 (Loose), {SLICE_LABEL[islice]}", title_fontsize=14)
        hep.cms.label("Preliminary", data=True, lumi=lumi_label, ax=ax)
        out = os.path.join(outdir, f"fake_kindisc_shape_slice{islice}.png")
        fig.savefig(out, dpi=150, bbox_inches="tight")
        plt.close(fig)
        outs.append(out)
    return outs


def plot_yields(fake, outdir, lumi_label):
    """Fake yield per (WP, slice) -- how large the correction actually is."""
    fig, ax = plt.subplots(figsize=(9, 7))
    wps = sorted({wp for wp, _ in fake})
    width = 0.38
    for i, islice in enumerate(LOWPT_SLICES):
        y = []
        for wp in wps:
            p, f = fake.get((wp, islice), (None, None))
            y.append((p.sum() + f.sum()) if p is not None else np.nan)
        ax.bar(np.array(wps) + (i - 0.5) * width, y, width,
               label=f"{SLICE_LABEL[islice]}")
    ax.set_xlabel("Working point")
    ax.set_ylabel("Estimated fake yield (events)")
    ax.set_xticks(wps)
    ax.set_xticklabels([WP_LABEL.get(w, str(w)) for w in wps])
    ax.legend(fontsize=14)
    hep.cms.label("Preliminary", data=True, lumi=lumi_label, ax=ax)
    out = os.path.join(outdir, "fake_yield_vs_wp.png")
    fig.savefig(out, dpi=150, bbox_inches="tight")
    plt.close(fig)
    return out


def load_fake(path):
    """Read the fake templates into {(wp, islice): (pass, fail)}."""
    out = {}
    with uproot.open(path) as fh:
        for k in fh.keys():
            name = k.split(";")[0]
            if not name.startswith("fakes_"):
                continue
            # fakes_<pass|fail><wp>_slice<n>
            body = name[len("fakes_"):]
            tag = "pass" if body.startswith("pass") else "fail"
            rest = body[len(tag):]
            wp = int(rest.split("_slice")[0])
            islice = int(rest.split("_slice")[1])
            vals = fh[name].values()
            p, f = out.get((wp, islice), (None, None))
            if tag == "pass":
                out[(wp, islice)] = (vals, f)
            else:
                out[(wp, islice)] = (p, vals)
    return {k: v for k, v in out.items() if v[0] is not None and v[1] is not None}


def main():
    ap = argparse.ArgumentParser(description=__doc__,
                                 formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--fake-file", required=True)
    ap.add_argument("--shapes-dir", required=True,
                    help="Directory of the measurement-region shapes_*.root files")
    ap.add_argument("--lumi", type=float, default=109.634, help="fb^-1, for the CMS label")
    ap.add_argument("-o", "--outdir", required=True)
    args = ap.parse_args()

    os.makedirs(args.outdir, exist_ok=True)
    fake = load_fake(args.fake_file)
    if not fake:
        raise SystemExit(f"ERROR: no fakes_* histograms in {args.fake_file}")
    print(f"  loaded {len(fake)} (wp, slice) fake templates")

    made = [plot_tag_rate(fake, args.outdir, args.lumi),
            plot_yields(fake, args.outdir, args.lumi)]
    made += plot_kindisc(fake, args.shapes_dir, args.outdir, args.lumi)
    for m in made:
        print(f"  wrote {m}")


if __name__ == "__main__":
    main()
