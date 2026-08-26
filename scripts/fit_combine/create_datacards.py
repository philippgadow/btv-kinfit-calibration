#!/usr/bin/env python3
"""
Create CMS Combine datacards and shape files from the RooFit template ROOT file.

For each (WP, pT-slice), produces:
  - A shapes ROOT file with pass/fail histograms for b, nonb (=c+other), data_obs
    and, with --include-minor, the minor (non-ttbar) background
  - A text datacard referencing the shapes and defining the SF_b rate parameter

The fit model mirrors the RooFit approach:
  - Two categories: pass and fail
  - Two processes: b (signal-like, index 0) and nonb (c+other, index 1), plus an
    optional third fixed process minor (non-ttbar MC, index 2) via --include-minor
  - POI: SF_b implemented via rateParam with pass/fail linkage through MC efficiency
  - Shape systematics from alternative templates
"""
import argparse
import json
import math
import os
import sys


# pT slice binning — shared with the template step so the slice indices in the
# histogram names (b_pass1_slice0, ...) always mean the same thing. Set
# LOWPT=true for the extra (15,20) and (20,30) GeV bins.
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..'))
from sfb_binning import SLICEBINS_LIST as SLICEBINS  # noqa: E402

# Base systematics always included
_SYST_PAIRS_BASE = [
    ('pileup',          'pileupup',          'pileupdn'),
    # JES is handled separately, either as a single total JES nuisance or as split JES sources discovered dynamically from the template histograms
    ('jer',             'jerup',             'jerdn'),
    # Lepton energy scale / resolution. Included for completeness: they act on the
    # e-mu selection rather than the jets and so largely cancel in the pass/fail
    # ratio, but the size of that cancellation is worth measuring rather than
    # assuming. Absent variations are skipped automatically by the has_any check.
    ('eleScale',        'eleScaleup',        'eleScaledn'),
    ('eleSmear',        'eleSmearup',        'eleSmeardn'),
    ('muScale',         'muScaleup',         'muScaledn'),
    ('muResol',         'muResolup',         'muResoldn'),
    ('mass',            'massup',            'massdn'),
    ('tune',            'tuneup',            'tunedn'),
    ('isrDef',          'isrDefup',          'isrDefdn'),
    ('fsrDef',          'fsrDefup',          'fsrDefdn'),
    ('muR',             'muRup',             'muRdn'),
    ('muF',             'muFup',             'muFdn'),
    ('toppt',           'topptup',           'topptdn'),
    ('bfragBL',         'bfragBLup',         'bfragBLdn'),
    ('bfragPeterson',   'bfragPetersonup',   'bfragPetersondn'),
    ('bdecay',          'bdecayup',          'bdecaydn'),
    ('cfragBL',         'cfragBLup',         'cfragBLdn'),
    ('cfragPeterson',   'cfragPetersonup',   'cfragPetersondn'),
    ('cdecay',          'cdecayup',          'cdecaydn'),
]

# hdamp: sample-based (dedicated MC) or weight-based (hdampML)
_SYST_HDAMP_SAMPLE = [('hdamp',    'hdampup',    'hdampdn')]
_SYST_HDAMP_WEIGHT = [('hdamp',    'hdampup',    'hdampdn')]  # same names, templates from nominal MC

# PDF: combined PDFaS envelope or split PDF + aS
_SYST_PDF_COMBINED = [('PDFaS',    'PDFaSup',    'PDFaSdn')]
_SYST_PDF_SPLIT    = [('PDF',      'PDFup',      'PDFdn'),
                      ('aS',       'aSup',       'aSdn')]

# JES: total (single nuisance) or reduced (discovered dynamically per source)
_SYST_JES_TOTAL = [('jes', 'jesup', 'jesdn')]

# Active list — overridden in main() based on CLI flags
SYST_PAIRS = _SYST_PAIRS_BASE + _SYST_HDAMP_SAMPLE + _SYST_PDF_COMBINED


def discover_jes_pairs(f, wp, islice, jes_scheme='reduced'):
    """Discover available JES nuisance pairs in template histograms for one (wp,islice)."""
    if jes_scheme == 'total':
        return list(_SYST_JES_TOTAL)

    # reduced mode: discover names like jes_Absolute_2024up/dn from keys
    prefix_pass = f'b_pass{wp}_slice{islice}'
    prefix_fail = f'b_fail{wp}_slice{islice}'
    seen = {}

    for key in f.GetListOfKeys():
        name = key.GetName()
        if name.startswith(prefix_pass):
            suff = name[len(prefix_pass):]
        elif name.startswith(prefix_fail):
            suff = name[len(prefix_fail):]
        else:
            continue

        if not suff.startswith('jes_'):
            continue
        if suff.endswith('up'):
            base = suff[:-2]
            seen.setdefault(base, set()).add('up')
        elif suff.endswith('dn'):
            base = suff[:-2]
            seen.setdefault(base, set()).add('dn')

    out = []
    for base in sorted(seen.keys()):
        if {'up', 'dn'}.issubset(seen[base]):
            out.append((base, f'{base}up', f'{base}dn'))
    return out



def get_hist(f, name, lumi=1.0):
    """Get histogram, optionally scale, return clone."""
    h = f.Get(name)
    if not h:
        return None
    h = h.Clone()
    h.SetDirectory(0)
    if lumi != 1.0:
        h.Scale(lumi)
    return h


def merge_c_other(f, status, wp, islice, syst, lumi):
    """Merge c and other flavours into a single 'nonb' template."""
    c_name = f'c_{status}{wp}_slice{islice}{syst}'
    o_name = f'other_{status}{wp}_slice{islice}{syst}'
    hc = get_hist(f, c_name, lumi)
    ho = get_hist(f, o_name, lumi)
    if hc is None and ho is None:
        return None
    if hc is not None and ho is not None:
        hc.Add(ho)
        return hc
    return hc if hc is not None else ho


def get_minor(f, status, wp, islice, lumi=1.0):
    """Get the minor (non-ttbar) background template, or None if not present.

    Minor backgrounds are nominal-only by construction: they enter the fit as a
    single fixed template whose normalisation relative to ttbar (s_m) is already
    baked in by the template creation step. There is therefore no systematic
    suffix argument — this mirrors the RooFit fitter, which always reads the
    nominal minor template even when looping over systematic variations.
    """
    return get_hist(f, f'minor_{status}{wp}_slice{islice}', lumi)


def normalise_shape(h_var, h_nom, label=''):
    """Scale varied template to match nominal integral (shape-only normalisation).

    A corrupt input tree can yield a variation whose integral is NaN or of order
    1e307. The old `var_int > 0` guard silently skipped scaling in exactly that
    case, so the absurd bin contents were passed through to the shapes file and
    only surfaced much later as a Combine "Bogus norm" abort. Such a template is
    never salvageable by rescaling, so refuse it here — the caller drops the
    variation and reports it, instead of writing poison into the datacard.
    """
    if h_var is None or h_nom is None:
        return h_var
    nom_int = h_nom.Integral()
    var_int = h_var.Integral()

    # Sanity-check the variation before touching it.
    #
    # Only NON-FINITE integrals are rejected. An earlier version also dropped
    # variations whose integral exceeded 1e3 * nominal, which was wrong: the
    # nominal templates have already been scaled by global_sf (~1e-4) by the time
    # this runs, while the variations are still raw, so the ratio is ~1/global_sf
    # for every healthy systematic. That silently removed 15 of 18 systematics
    # from every datacard -- the surviving three were simply the ones whose ratio
    # happened to fall below the threshold. Since this function rescales the
    # variation to the nominal integral anyway, a large ratio carries no
    # information about corruption; NaN/inf is the only real failure mode here,
    # and empty or negative bins are handled by ensure_positive().
    if not math.isfinite(var_int):
        print(f'    WARNING: dropping variation {label or "<unnamed>"} '
              f'with non-finite integral ({var_int})')
        return None

    if nom_int > 0 and var_int > 0:
        h_var.Scale(nom_int / var_int)
    return h_var


def ensure_positive(h):
    """Replace non-finite, zero or negative bins with a tiny value.

    The NaN case is the subtle one: `x <= 0` is False for NaN, so a plain
    comparison lets NaN bins through untouched. Combine then computes a NaN
    kappa and dies with the opaque "Bogus norm nan for channel ... systematic
    ... Down", three steps removed from the corrupt input that caused it.
    Non-finite bins are therefore treated exactly like empty ones here.
    """
    if h is None:
        return h
    for ib in range(0, h.GetNbinsX() + 2):
        c = h.GetBinContent(ib)
        if not math.isfinite(c) or c <= 0:
            h.SetBinContent(ib, 1e-6)
            h.SetBinError(ib, 1e-6)
    return h


def create_datacard(template_file, tagger, wp, islice, lumi, outdir, jes_scheme='reduced',
                    float_nonb=False, include_minor=False, warn_no_minor=False,
                    fake_file=None, fake_unc=0.5):
    """
    Create a Combine datacard + shapes file for one (WP, pT-slice).

    The model:
      - pass category: b rate = N_b_pass * SF_b,  nonb rate = N_nonb_pass (fixed or with SF_nonb)
      - fail category: b rate = N_b_fail * (1 - SF_b * eff_b) / (1 - eff_b),
                        nonb rate = N_nonb_fail (fixed)
      where eff_b = N_b_pass / (N_b_pass + N_b_fail) from MC.

    If float_nonb is True, a single shared 'SF_nonb' rateParam is added across the
    pass and fail categories, letting the total non-b normalisation float freely
    while keeping its MC pass/fail split.

    If include_minor is True and the template file contains 'minor_*' histograms,
    the minor (non-ttbar) MC backgrounds are added as a third, *fixed* process.
    Its normalisation relative to ttbar is already baked into the templates, so it
    carries no rateParam and no shape systematics; the SFbModel physics model
    assigns it a yield scale of 1 via its fall-through. When the histograms are
    absent the fit degrades gracefully to ttbar-only (warn_no_minor controls
    whether that is reported, so the warning is printed once per run).
    """
    f = ROOT.TFile.Open(template_file, 'READ')
    _ffake = ROOT.TFile.Open(fake_file, 'READ') if fake_file else None
    if not f or f.IsZombie():
        raise RuntimeError(f'Cannot open {template_file}')

    pt_lo, pt_hi = SLICEBINS[islice]
    tag = f'wp{wp}_slice{islice}'
    os.makedirs(outdir, exist_ok=True)

    # --- Collect nominal templates ---
    templates = {}
    for status in ['pass', 'fail']:
        b_name = f'b_{status}{wp}_slice{islice}'
        d_name = f'data_{status}{wp}_slice{islice}'

        templates[f'{status}_b'] = get_hist(f, b_name, 1.0)
        templates[f'{status}_nonb'] = merge_c_other(f, status, wp, islice, '', 1.0)
        templates[f'{status}_data_obs'] = get_hist(f, d_name)
        templates[f'{status}_minor'] = get_minor(f, status, wp, islice, 1.0) if include_minor else None
        # Data-driven fake-lepton template. Present only for the low-pT slices
        # (see build_fake_templates.py); get_hist returns None elsewhere, so the
        # process simply does not appear in those datacards.
        templates[f'{status}_fakes'] = (
            get_hist(_ffake, f'fakes_{status}{wp}_slice{islice}', 1.0)
            if _ffake is not None else None)

        if templates[f'{status}_b'] is None:
            raise RuntimeError(f'Missing histogram {b_name}')
        if templates[f'{status}_data_obs'] is None:
            raise RuntimeError(f'Missing histogram {d_name}')

    # Minor is only usable if present in *both* categories — the fit needs the
    # pass/fail pair. Missing templates (e.g. a template file created before minor
    # backgrounds were supported) degrade gracefully to a ttbar-only fit.
    has_fakes = bool(templates['pass_fakes'] is not None
                     and templates['fail_fakes'] is not None)

    has_minor = bool(include_minor
                     and templates['pass_minor'] is not None
                     and templates['fail_minor'] is not None)
    if include_minor and not has_minor:
        if warn_no_minor:
            print(f'  WARNING: --include-minor requested but no minor_* histograms found in '
                  f'{template_file}; proceeding WITHOUT minor backgrounds (ttbar-only fit).')
        templates['pass_minor'] = None
        templates['fail_minor'] = None

    # Compute MC b-efficiency for the pass/fail linkage.
    # NOTE: eff_b is deliberately computed from the b templates alone — the minor
    # background is not b-signal and must never enter this efficiency.
    n_b_pass = templates['pass_b'].Integral()
    n_b_fail = templates['fail_b'].Integral()
    n_nonb_pass = templates['pass_nonb'].Integral() if templates['pass_nonb'] else 0
    n_nonb_fail = templates['fail_nonb'].Integral() if templates['fail_nonb'] else 0
    n_minor_pass = templates['pass_minor'].Integral() if templates['pass_minor'] else 0
    n_minor_fail = templates['fail_minor'].Integral() if templates['fail_minor'] else 0
    eff_b = n_b_pass / (n_b_pass + n_b_fail) if (n_b_pass + n_b_fail) > 0 else 0.5
    n_data_pass = float(templates['pass_data_obs'].Integral())
    n_data_fail = float(templates['fail_data_obs'].Integral())

    # Normalise total MC to data with a single global factor applied to both pass and fail.
    # Separate per-category normalisation would destroy the pass/fail ratio that constrains SF_b.
    # The minor background must be part of mc_total and be scaled by the same factor:
    # omitting it would make the total MC overshoot data by the minor fraction and
    # distort the minor contribution relative to ttbar.
    mc_total = n_b_pass + n_nonb_pass + n_minor_pass + n_b_fail + n_nonb_fail + n_minor_fail
    data_total = n_data_pass + n_data_fail
    global_sf = (data_total / mc_total) if mc_total > 0 else 1.0

    for key in ['pass_b', 'pass_nonb', 'pass_minor', 'fail_b', 'fail_nonb', 'fail_minor']:
        if templates.get(key):
            templates[key].Scale(global_sf)

    # --- Build per-bin active systematics ---
    jes_pairs = discover_jes_pairs(f, wp, islice, jes_scheme=jes_scheme)
    active_syst_pairs = list(SYST_PAIRS) + jes_pairs

    # --- Collect systematic templates ---
    syst_templates = {}
    for syst_name, syst_up, syst_dn in active_syst_pairs:
        for status in ['pass', 'fail']:
            # b templates
            for var_label, var_suff in [('Up', syst_up), ('Down', syst_dn)]:
                b_var = get_hist(f, f'b_{status}{wp}_slice{islice}{var_suff}', 1.0)
                b_nom = templates[f'{status}_b']
                b_var = normalise_shape(b_var, b_nom,
                                        f'{status}/b/{syst_name}{var_label}')
                b_var = ensure_positive(b_var)
                key = f'{status}_b_{syst_name}{var_label}'
                syst_templates[key] = b_var

                # nonb templates
                nonb_var = merge_c_other(f, status, wp, islice, var_suff, 1.0)
                nonb_nom = templates[f'{status}_nonb']
                nonb_var = normalise_shape(nonb_var, nonb_nom,
                                           f'{status}/nonb/{syst_name}{var_label}')
                nonb_var = ensure_positive(nonb_var)
                syst_templates[f'{status}_nonb_{syst_name}{var_label}'] = nonb_var

    # Recompute normalisations after scaling
    n_b_pass = templates['pass_b'].Integral()
    n_b_fail = templates['fail_b'].Integral()
    n_nonb_pass = templates['pass_nonb'].Integral() if templates['pass_nonb'] else 0
    n_nonb_fail = templates['fail_nonb'].Integral() if templates['fail_nonb'] else 0
    n_minor_pass = templates['pass_minor'].Integral() if templates['pass_minor'] else 0
    n_minor_fail = templates['fail_minor'].Integral() if templates['fail_minor'] else 0

    # Processes entering the datacard, in column order. 'minor' is a fixed
    # background: it gets no shape systematics and no rateParam.
    n_fakes_pass = templates['pass_fakes'].Integral() if templates['pass_fakes'] else 0
    n_fakes_fail = templates['fail_fakes'].Integral() if templates['fail_fakes'] else 0

    # 'fakes' is FIXED like 'minor': its normalisation comes from the same-sign
    # control region, not from the fit. A freely-normalised fake component is
    # degenerate with SF_b (both rebalance pass vs fail) and the fit would trade
    # one against the other with no preferred value.
    procs = (['b', 'nonb'] + (['minor'] if has_minor else [])
             + (['fakes'] if has_fakes else []))
    n_proc = {'b': {'pass': n_b_pass, 'fail': n_b_fail},
              'nonb': {'pass': n_nonb_pass, 'fail': n_nonb_fail},
              'minor': {'pass': n_minor_pass, 'fail': n_minor_fail},
              'fakes': {'pass': n_fakes_pass, 'fail': n_fakes_fail}}

    f.Close()
    if _ffake is not None:
        _ffake.Close()

    # Ensure positive nominal templates
    for key in templates:
        if 'data_obs' not in key:
            templates[key] = ensure_positive(templates[key])

    # --- Write shapes ROOT file ---
    shapes_path = os.path.join(outdir, f'shapes_{tag}.root')
    fout = ROOT.TFile.Open(shapes_path, 'RECREATE')

    for status in ['pass', 'fail']:
        fout.mkdir(status)
        fout.cd(status)

        # data_obs
        h = templates[f'{status}_data_obs'].Clone('data_obs')
        h.Write()

        # nominal b, nonb and (optionally) minor
        for proc in procs:
            h = templates[f'{status}_{proc}']
            if h:
                hout = h.Clone(proc)
                hout.Write()

        # Systematic variations — 'minor' is deliberately excluded: a process with
        # no shape entry for a nuisance is left unaffected by Combine, which is the
        # desired fixed-background behaviour.
        # 'minor' and 'fakes' are deliberately excluded: both are fixed
        # backgrounds, and a process with no shape entry for a nuisance is left
        # unaffected by Combine, which is the desired behaviour.
        for syst_name, _, _ in active_syst_pairs:
            for proc in ['b', 'nonb']:
                for var_label in ['Up', 'Down']:
                    key = f'{status}_{proc}_{syst_name}{var_label}'
                    h = syst_templates.get(key)
                    if h:
                        hout = h.Clone(f'{proc}_{syst_name}{var_label}')
                        hout.Write()

    fout.Close()

    # --- Write text datacard ---
    dc_path = os.path.join(outdir, f'datacard_{tag}.txt')
    shapes_basename = os.path.basename(shapes_path)

    with open(dc_path, 'w') as dc:
        dc.write(f'# Datacard for {tagger} WP{wp} pT=[{pt_lo},{pt_hi}] GeV\n')
        dc.write(f'# MC b-efficiency: {eff_b:.6f}\n')
        dc.write('imax 2\n')
        dc.write('jmax *\n')
        dc.write('kmax *\n')
        dc.write('-' * 60 + '\n')

        # Shapes
        for status in ['pass', 'fail']:
            dc.write(f'shapes * {status} {shapes_basename} {status}/$PROCESS {status}/$PROCESS_$SYSTEMATIC\n')

        dc.write('-' * 60 + '\n')

        # Observation
        n_data_pass = int(templates['pass_data_obs'].Integral())
        n_data_fail = int(templates['fail_data_obs'].Integral())
        dc.write(f'bin          pass    fail\n')
        dc.write(f'observation  {n_data_pass}  {n_data_fail}\n')

        dc.write('-' * 60 + '\n')

        # Processes. Columns are (status, process) pairs built from `procs` so the
        # process, index, rate and every shape-systematic line always agree in
        # width — Combine rejects the datacard if they do not.
        columns = [(status, proc) for status in ['pass', 'fail'] for proc in procs]
        # Process index: 0 = signal, >0 = background (minor and fakes are
        # backgrounds). Combine requires every process in `procs` to have an
        # index; a missing entry here raises KeyError when the row is written.
        proc_index = {'b': 0, 'nonb': 1, 'minor': 2, 'fakes': 3}

        rows = [
            ('bin',     [status for status, _ in columns]),
            ('process', [proc for _, proc in columns]),
            ('process', [str(proc_index[proc]) for _, proc in columns]),
            ('rate',    [f'{n_proc[proc][status]:.4f}' for status, proc in columns]),
        ]
        syst_rows = []
        for syst_name, _, _ in active_syst_pairs:
            entries = []
            has_any = False
            for status, proc in columns:
                key_up = f'{status}_{proc}_{syst_name}Up'
                key_dn = f'{status}_{proc}_{syst_name}Down'
                if syst_templates.get(key_up) is not None and syst_templates.get(key_dn) is not None:
                    entries.append('1')
                    has_any = True
                else:
                    entries.append('-')
            if has_any:
                syst_rows.append((syst_name, entries))

        # Column widths must fit the widest cell in *every* row (rates are the
        # long ones); otherwise adjacent numbers run together and Combine
        # misparses the line.
        widths = [
            max([len(vals[i]) for _, vals in rows + syst_rows] + [len(columns[i][1])]) + 2
            for i in range(len(columns))
        ]

        def _cells(values):
            return ''.join(f'{v:<{w}s}' for v, w in zip(values, widths)).rstrip()

        for label, values in rows:
            dc.write(f'{label:<12s} {_cells(values)}\n')

        dc.write('-' * 60 + '\n')

        # Shape systematics. 'minor' always gets '-' (fixed background, no variations).
        for syst_name, entries in syst_rows:
            dc.write(f'{syst_name:20s} shape  {_cells(entries)}\n')

        # Normalisation uncertainty on the data-driven fake estimate. Its size is
        # dominated by the OS/SS transfer factor R, which is assumed to be 1
        # (fake leptons carry no charge correlation) but is not measured. This is
        # a pure NORMALISATION uncertainty, not a shape one: varying R rescales
        # the template without changing its kindisc distribution, so lnN is the
        # correct form and a shape nuisance would be redundant.
        if has_fakes and fake_unc > 0:
            kappa = f'{1.0 + fake_unc:.3f}'
            entries = [kappa if proc == 'fakes' else '-' for _, proc in columns]
            dc.write(f'{"fake_norm":20s} lnN    {_cells(entries)}\n')

        dc.write('-' * 60 + '\n')

        # Optional: let the non-b (c+light) normalisation float freely with a
        # single shared rateParam across the pass and fail categories.
        # NOTE: this names 'nonb' explicitly, so the minor background is NOT
        # scaled by it — minor's normalisation is fixed by cross sections (s_m)
        # and must stay fixed. This is the reason minor is a separate process
        # rather than being merged into 'nonb'.
        if float_nonb:
            dc.write('SF_nonb rateParam pass nonb 1 [0.0,5.0]\n')
            dc.write('SF_nonb rateParam fail nonb 1 [0.0,5.0]\n')
            dc.write('-' * 60 + '\n')

        # Note: SF_b pass/fail scaling is handled by the SFbModel physics model.
        # Use: text2workspace.py datacard.txt -P sfb_model:SFbModel --PO eff_b=<val>

    # Save metadata for the harvester
    meta = {
        'wp': wp, 'islice': islice, 'pt_lo': pt_lo, 'pt_hi': pt_hi,
        'eff_b_mc': eff_b,
        'n_b_pass': n_b_pass, 'n_b_fail': n_b_fail,
        'n_nonb_pass': n_nonb_pass, 'n_nonb_fail': n_nonb_fail,
        'n_minor_pass': n_minor_pass, 'n_minor_fail': n_minor_fail,
        'n_data_pass': n_data_pass, 'n_data_fail': n_data_fail,
        'tagger': tagger,
        'float_nonb': float_nonb,
        'has_minor': has_minor,
        'datacard': dc_path, 'shapes': shapes_path,
    }
    meta_path = os.path.join(outdir, f'meta_{tag}.json')
    with open(meta_path, 'w') as mf:
        json.dump(meta, mf, indent=2)

    minor_info = f', minor={n_minor_pass:.1f}/{n_minor_fail:.1f}' if has_minor else ''
    print(f'  Created {dc_path}  (eff_b={eff_b:.4f}{minor_info})')
    return dc_path, meta


def check_template_binning(template_file):
    """Verify the template file was built with the binning we are configured for.

    Histogram names carry only the slice INDEX, so reading a template file with a
    different binning silently mislabels every pT range (e.g. the nominal 30-50
    GeV slice0 read as 15-20 GeV in low-pT mode). The template step stamps the
    edges into the file; compare them here and refuse to continue on a mismatch.

    Files produced before the stamp existed carry no 'slicebins' key — warn and
    continue, so old templates remain usable.
    """
    f = ROOT.TFile.Open(template_file, 'READ')
    if not f or f.IsZombie():
        raise RuntimeError(f'Cannot open {template_file}')
    stamped = f.Get('slicebins')
    stamped_str = stamped.GetTitle() if stamped else None
    f.Close()

    expected = ','.join(f'{lo}-{hi}' for lo, hi in SLICEBINS)
    if stamped_str is None:
        print(f'  WARNING: {template_file} carries no binning stamp (created before '
              f'this check existed). Assuming it matches the configured binning '
              f'({expected}). Rerun step 07 to add the stamp.')
        return
    if stamped_str != expected:
        raise SystemExit(
            f'ERROR: pT binning mismatch.\n'
            f'  template file : {stamped_str}\n'
            f'  configured    : {expected}\n'
            f'The slice indices in the histogram names would be misinterpreted. '
            f'Set LOWPT to match the template file, or rebuild the templates '
            f'(step 07) with the binning you want.'
        )
    print(f'  Binning check OK: {stamped_str}')


def main():
    import ROOT  # defer import so constants can be imported without ROOT
    globals()['ROOT'] = ROOT  # make ROOT available in module-level functions
    ROOT.gROOT.SetBatch(True)
    ROOT.TH1.AddDirectory(False)

    parser = argparse.ArgumentParser(description='Create Combine datacards from template ROOT file')
    parser.add_argument('-i', '--input', required=True, help='Input template ROOT file')
    parser.add_argument('-t', '--tagger', required=True, help='Tagger name, e.g. btagUParTAK4B')
    parser.add_argument('-n', '--nwp', type=int, default=5, help='Number of working points')
    parser.add_argument('-l', '--lumi', type=float, required=True, help='Integrated luminosity (pb^-1)')
    parser.add_argument('-o', '--outdir', required=True, help='Output directory for datacards')
    parser.add_argument('--hdamp-source', dest='hdamp_source', default='weight',
                        choices=['sample', 'weight', 'both'],
                        help='Source of hdamp uncertainty: "sample" uses dedicated MC samples, '
                             '"weight" uses the hdampML event weight from nominal MC, '
                             '"both" applies both simultaneously. Default: weight.')
    parser.add_argument('--pdf-mode', dest='pdf_mode', default='split',
                        choices=['combined', 'split'],
                        help='Treatment of PDF+aS uncertainties: "combined" uses the single '
                             'PDFaS envelope, "split" uses separate PDF and aS variations. '
                             'Default: split.')
    parser.add_argument('--jes-scheme', dest='jes_scheme', default='reduced',
                        choices=['total', 'reduced'],
                        help='JES nuisance scheme: "total" uses a single jes up/down pair, '
                             '"reduced" discovers split jes_* nuisances from template histograms. '
                             'Default: reduced.')
    parser.add_argument('--float-nonb', dest='float_nonb', action='store_true',
                        help='Let the non-b (c+light) normalisation float freely via a single '
                             'shared SF_nonb rateParam across the pass and fail categories. '
                             'Default: off (non-b normalisation fixed to MC).')
    parser.add_argument('--fake-file', dest='fake_file', default=None,
                        help='ROOT file of data-driven fake templates from the same-sign '
                             'control region (see build_fake_templates.py). Only the low-pT '
                             'slices carry templates; other slices are unaffected.')
    parser.add_argument('--fake-unc', dest='fake_unc', type=float, default=0.5,
                        help='Fractional normalisation uncertainty on the fake template '
                             '(default 0.5, i.e. +-50%%). Dominated by the OS/SS transfer '
                             'factor R, which is assumed to be 1 but is not measured. '
                             'Set 0 to disable the nuisance.')
    parser.add_argument('--include-minor', dest='include_minor', action='store_true',
                        help='Add the minor (non-ttbar) MC backgrounds as a third, fixed '
                             'process in the fit. Requires minor_* histograms in the input '
                             'template file (created by the template step with '
                             'INCLUDE_MINOR=1); if absent, degrades to a ttbar-only fit. '
                             'Default: off.')
    args = parser.parse_args()

    # Build active SYST_PAIRS from flags
    global SYST_PAIRS
    SYST_PAIRS = list(_SYST_PAIRS_BASE)
    if args.hdamp_source in ('sample', 'both'):
        SYST_PAIRS += _SYST_HDAMP_SAMPLE
    if args.hdamp_source in ('weight', 'both'):
        # Weight-based hdamp uses the same pair names ('hdampup'/'hdampdn') — templates
        # are filled from the nominal MC file via the weight branches by the template step.
        if _SYST_HDAMP_WEIGHT[0] not in SYST_PAIRS:
            SYST_PAIRS += _SYST_HDAMP_WEIGHT
    SYST_PAIRS += _SYST_PDF_SPLIT if args.pdf_mode == 'split' else _SYST_PDF_COMBINED

    print(f'Creating datacards from {args.input}')
    print(f'Tagger: {args.tagger}, NWP: {args.nwp}, Lumi: {args.lumi}')
    print(f'hdamp source: {args.hdamp_source}, PDF mode: {args.pdf_mode}, JES scheme: {args.jes_scheme}')
    print(f'Active systematics: {[s[0] for s in SYST_PAIRS]}')
    print(f'Float non-b normalisation: {args.float_nonb}')
    print(f'Include minor (non-ttbar) backgrounds: {args.include_minor}')
    print(f'pT slices ({len(SLICEBINS)}): {SLICEBINS}')
    check_template_binning(args.input)

    first = True
    for wp in range(1, args.nwp + 1):
        for islice in range(len(SLICEBINS)):
            pt_lo, pt_hi = SLICEBINS[islice]
            print(f'WP {wp}, pT [{pt_lo}, {pt_hi}] GeV ...')
            create_datacard(args.input, args.tagger, wp, islice, args.lumi, args.outdir,
                            jes_scheme=args.jes_scheme, float_nonb=args.float_nonb,
                            include_minor=args.include_minor,
                            fake_file=args.fake_file,
                            fake_unc=args.fake_unc,
                            # Report a missing-minor fallback only once per run.
                            warn_no_minor=first)
            first = False

    print(f'\nAll datacards written to {args.outdir}')


if __name__ == '__main__':
    main()
