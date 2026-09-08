"""Shared library for the kinematic-fit b-tagging SF measurement.

Holds everything both pipeline steps need:

* template creation (``prepareTemplates`` and its helpers) — step 07
* the RooFit template fit (``runSFFits``) — step 08

The two steps are driven by the thin entry points ``make_templates.py`` and
``run_roofit_fit.py``, which share the CLI defined here (``build_parser`` /
``configure_from_opts``) so that the systematics configuration is guaranteed to
be identical between them. Import this module rather than duplicating any of
the systematics bookkeeping.
"""
import argparse
import os, sys
import json
import ROOT
import pickle
import yaml
import gc
from array import array
from pprint import pprint
from pathlib import Path
from multiprocessing import Pool, get_start_method, set_start_method
import tempfile
import shutil
import logging
import re
from contextlib import contextmanager
from functools import wraps
import time
from rich.console import Console
from rich.progress import Progress, SpinnerColumn, TextColumn, BarColumn, TimeRemainingColumn, MofNCompleteColumn

# --- small helper functions ---
def _as_float(val, default=1.0):
    try:
        return float(val)
    except Exception:
        pass
    for getter in (lambda v: v[0], lambda v: v.at(0), lambda v: v.front()):
        try:
            return float(getter(val))
        except Exception:
            continue
    return float(default)

def _len_seq(v):
    try:
        return len(v)
    except Exception:
        try:
            return int(v.size())
        except Exception:
            return 0

def _get_seq(v, i):
    try:
        return v[i]
    except Exception:
        return v.at(i)


# --- ctag helpers ---

def _is_ctag(taggerDef):
    return isinstance(taggerDef, dict) and taggerDef.get("mode") == "ctag"

def _n_ops(taggerDef):
    """Returns n such that range(1, n) covers all WP indices.
    Matches btag convention: len(taggerDef)-2 where the sentinel 1.01 means
    n = n_actual_WPs + 1. For ctag: len(wps) + 1 for the same reason."""
    return (len(taggerDef["wps"]) + 1) if _is_ctag(taggerDef) else len(taggerDef) - 2

def _wp_thresholds(taggerDef):
    """Yield (iop_idx, threshold) pairs starting at iop_idx=1.
    btag: threshold is a float.
    ctag: threshold is a dict {"CvL": float, "CvB": float}.
    """
    if _is_ctag(taggerDef):
        yield from enumerate(taggerDef["wps"].values(), start=1)
    else:
        yield from enumerate(taggerDef[2:-1], start=1)

def _probe_branch(taggerDef, tagger):
    """Return a branch name suitable for _probe_chain."""
    return taggerDef["CvL_branch"] if _is_ctag(taggerDef) else tagger


# --- sanity check if data makes sense ---
def _probe_chain(chain, tagger, var, nmax=5):
    print("[probe] first events branch sizes and example values")
    for i in range(min(nmax, chain.GetEntries())):
        chain.GetEntry(i)
        jetmult = getattr(chain, 'jetmult')
        jetpt   = getattr(chain, 'jetpt')
        tagv    = getattr(chain, tagger)
        varv    = getattr(chain, var)
        print(f"  evt {i}: lens mult={_len_seq(jetmult)} pt={_len_seq(jetpt)} tagger={_len_seq(tagv)} var={_len_seq(varv)}")
        if _len_seq(jetpt):
            print(f"          pt[0]={float(_get_seq(jetpt,0)):.3f}")
        if _len_seq(tagv):
            print(f"          tagger[0]={float(_get_seq(tagv,0)):.3f}")
        if _len_seq(varv):
            print(f"          var[0]={float(_get_seq(varv,0)):.3f}")

# Setup logging with better formatting
logging.basicConfig(
    level=logging.INFO, 
    format='%(asctime)s - %(levelname)s - %(message)s',
    datefmt='%H:%M:%S'
)
logger = logging.getLogger(__name__)

# Initial definitions
VARSTOFIT  = [('kindisc', -1, 1)]
# pT slice binning — single source of truth, shared with the Combine scripts and
# the HTCondor template workers. Set LOWPT=true to add the (15,20) and (20,30)
# GeV bins; see scripts/sfb_binning.py.
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..'))
from sfb_binning import (  # noqa: E402
    SLICEBINS, SLICEVAR, SLICEVARTITLES, LOWPT as LOWPT_BINNING, describe as _describe_binning,
)

# Systematic uncertainties to consider
SYSTVARS = [
    # nominal
    '',
     # pile-up reweighting
    'pileupup', 'pileupdn',
    # total jet energy scale (there is also a set of alternative JES sources, see _register_reduced_jes_source)
    'jesup', 'jesdn',
    # total jet energy resolution
    'jerup', 'jerdn',
    # lepton energy scale and resolution. These act on the e-mu selection rather
    # than on the jets, so they largely cancel in the pass/fail ratio that
    # constrains SF_b
    'eleScaleup', 'eleScaledn',
    'eleSmearup', 'eleSmeardn',
    'muScaleup', 'muScaledn',
    'muResolup', 'muResoldn',
    # variation of the top quark mass in the MC simulation
    'massup', 'massdn',
    # variation of the parton shower tune in the MC simulation
    'tuneup', 'tunedn',
    # variation of the hdamp parameter (controls the matching of the matrix element and parton shower) in the MC simulation
    'hdampup', 'hdampdn',
    # variation of the ISR in the parton shower of the MC simulation
    'isrDefdn', 'isrDefup',
    # variation of the FSR in the parton shower of the MC simulation
    'fsrDefdn', 'fsrDefup',
    # variation of combined PDF and alpha_s uncertainties in the MC simulation (choose either this or the following two lines for separate PDF and alpha_s variations)
    'PDFaSdn', 'PDFaSup',
    # variation of PDF uncertainties in the MC simulation (separate variations)
    'PDFdn', 'PDFup',
    # variation of alpha_s uncertainty in the MC simulation
    'aSdn', 'aSup',
    # variation of the renormalization scale in the MC simulation
    'muRdn', 'muRup',
    # variation of the factorization scale in the MC simulation
    'muFdn', 'muFup',
    # uncertainty associated with top pt reweighting
    'topptdn', 'topptup',
    # uncertainties associated with b/c fragmentation and decay modeling (experimental, requires improved NanoAOD with full truth content to not be approximate)
    'bfragBLdn', 'bfragBLup',
    'bfragPetersondn', 'bfragPetersonup',
    'bdecaydn', 'bdecayup',
    'cfragBLdn', 'cfragBLup',
    'cfragPetersondn', 'cfragPetersonup',
    'cdecaydn', 'cdecayup',
]

# Only run the relevant syst per key
# Note: hdamp entries for 'mc' key are added dynamically based on --hdamp-source
# All PDF-related syst names (subsets selected at runtime via --pdf-mode)
_PDF_COMBINED = ['PDFaSdn', 'PDFaSup']           # combined PDF+aS envelope
_PDF_SPLIT    = ['PDFdn', 'PDFup', 'aSdn', 'aSup']  # separate PDF and aS

_MC_WEIGHT_SYSTS_BASE = [
    '', 'pileupup', 'pileupdn',
    'isrDefup', 'isrDefdn', 'fsrDefup', 'fsrDefdn',
    'muRdn', 'muRup', 'muFdn', 'muFup',
    'topptdn', 'topptup',
    'bfragBLdn', 'bfragBLup', 'bfragPetersondn', 'bfragPetersonup',
    'bdecaydn', 'bdecayup',
    'cfragBLdn', 'cfragBLup', 'cfragPetersondn', 'cfragPetersonup',
    'cdecaydn', 'cdecayup',
]
# Start with split PDF mode; adjusted at runtime by --pdf-mode
_MC_WEIGHT_SYSTS = _MC_WEIGHT_SYSTS_BASE + _PDF_SPLIT
SYSTS_PER_KEY = {
    'data': [''],
    'mc': list(_MC_WEIGHT_SYSTS),
    'mcjesup': ['jesup'],  'mcjesdn': ['jesdn'],
    'mcjerup': ['jerup'],  'mcjerdn': ['jerdn'],
    'mceleScaleup': ['eleScaleup'], 'mceleScaledn': ['eleScaledn'],
    'mceleSmearup': ['eleSmearup'], 'mceleSmeardn': ['eleSmeardn'],
    'mcmuScaleup': ['muScaleup'],   'mcmuScaledn': ['muScaledn'],
    'mcmuResolup': ['muResolup'],   'mcmuResoldn': ['muResoldn'],
    'mcmassup': ['massup'], 'mcmassdn': ['massdn'],
    'mctuneup': ['tuneup'], 'mctunedn': ['tunedn'],
    'mchdampup': ['hdampup'], 'mchdampdn': ['hdampdn'],
    # Minor (non-ttbar) backgrounds: fixed template, nominal only.
    'minor': [''],
}

# Include minor (non-ttbar) MC as a fixed background template in the fit.
# Off by default; enabled via the INCLUDE_MINOR environment variable so the
# step-07 driver can toggle it. When off, minor files are ignored entirely.
INCLUDE_MINOR = os.environ.get('INCLUDE_MINOR', '0').lower() in ('1', 'true', 'yes', 'on')

# JES scheme:
#   total   -> single jesup/jesdn nuisance (legacy behaviour)
#   reduced -> split nuisances from JESRegrouped_* samples
JES_SCHEME = 'reduced'
_RE_JES_REGROUPED = re.compile(r'JESRegrouped_([A-Za-z0-9_]+?)(Up|Down)')


def _sanitize_jes_source(src):
    """Return a stable token safe for histogram/systematic names."""
    return re.sub(r'[^A-Za-z0-9_]', '_', src)


def _register_reduced_jes_source(src):
    """Register split JES source keys/systematic names on demand."""
    src_tok = _sanitize_jes_source(src)
    sv_up = f'jes_{src_tok}up'
    sv_dn = f'jes_{src_tok}dn'
    k_up = f'mcjes_{src_tok}_up'
    k_dn = f'mcjes_{src_tok}_dn'

    SYSTS_PER_KEY.setdefault(k_up, [sv_up])
    SYSTS_PER_KEY.setdefault(k_dn, [sv_dn])

    if sv_up not in SYSTVARS:
        SYSTVARS.append(sv_up)
    if sv_dn not in SYSTVARS:
        SYSTVARS.append(sv_dn)

    return k_up, k_dn

def print_progress(current, total, prefix='Progress', bar_length=50):
    """Simple progress bar without using Rich library"""
    if total == 0:
        return
    percent = float(current) / float(total)
    filled_length = int(bar_length * percent)
    bar = '█' * filled_length + '-' * (bar_length - filled_length)
    print(f'\r{prefix}: |{bar}| {percent*100:.1f}% ({current}/{total})', end='', flush=True)
    if current == total:
        print()  # New line when complete

@contextmanager
def root_file_context(filepath, mode='READ'):
    """Context manager for ROOT file handling with automatic cleanup"""
    f = None
    try:
        f = ROOT.TFile.Open(filepath, mode)
        if not f or f.IsZombie():
            raise RuntimeError(f"Could not open ROOT file: {filepath}")
        yield f
    finally:
        if f and not f.IsZombie():
            f.Close()
        gc.collect()

def loadEventWeights(yaml_path):
    if yaml_path is None:
        raise ValueError("evtyield_yaml was not provided")
    if not os.path.isfile(yaml_path):
        raise FileNotFoundError(f"No such file: {yaml_path}")
    with open(yaml_path, "r") as f:
        data = yaml.safe_load(f)
    return data or {}


def _load_minor_norm(yaml_path):
    """Load per-sample minor normalisation factors s_m from the YAML produced by
    compute_minor_norm.py. Returns {sample_name: s_m}; empty dict if unavailable.

    Accepts either the full structure ({'minor': {sample: {'s_m': ...}}}) or a
    flat mapping {sample: s_m}."""
    if not yaml_path:
        logger.warning('INCLUDE_MINOR set but no --minor_norm_yaml provided; minor backgrounds skipped')
        return {}
    if not os.path.isfile(yaml_path):
        logger.warning(f'minor_norm_yaml not found: {yaml_path}; minor backgrounds skipped')
        return {}
    with open(yaml_path, 'r') as f:
        data = yaml.safe_load(f) or {}
    minor = data.get('minor', data) if isinstance(data, dict) else {}
    out = {}
    for sample, info in minor.items():
        if isinstance(info, dict):
            if info.get('s_m') is not None:
                out[sample] = float(info['s_m'])
        elif info is not None:
            out[sample] = float(info)
    return out


def _extract_process_event_weights(evw_data):
    """Return (nominal_sum, systematics_dict) from first process in YAML payload."""
    if not isinstance(evw_data, dict) or not evw_data:
        return 0.0, {}
    first_proc = next(iter(evw_data.values()))
    if not isinstance(first_proc, dict):
        return 0.0, {}
    nominal = float(first_proc.get('nominal', 0.0) or 0.0)
    systs = first_proc.get('systematics', {}) or {}
    return nominal, {str(k): float(v or 0.0) for k, v in systs.items()}


def _event_weight_sum_for_key(key, syst_sums, nominal_sum):
    """Resolve event-yield denominator for a template key."""
    if key == 'mc':
        return nominal_sum
    if key == 'data':
        return None

    if key == 'mcjesup':
        return syst_sums.get('JESTotalUp', syst_sums.get('JESUp'))
    if key == 'mcjesdn':
        return syst_sums.get('JESTotalDown', syst_sums.get('JESDown'))
    if key == 'mcjerup':
        return syst_sums.get('JERTotalUp', syst_sums.get('JERUp'))
    if key == 'mcjerdn':
        return syst_sums.get('JERTotalDown', syst_sums.get('JERDown'))

    if key == 'mcmassup':
        for token in ('MT-175p5', 'Par-MT-175p5'):
            for name, val in syst_sums.items():
                if token in name:
                    return val
    if key == 'mcmassdn':
        for token in ('MT-171p5', 'Par-MT-171p5'):
            for name, val in syst_sums.items():
                if token in name:
                    return val
    if key == 'mctuneup':
        for name, val in syst_sums.items():
            if 'TuneCP5Up' in name:
                return val
    if key == 'mctunedn':
        for name, val in syst_sums.items():
            if 'TuneCP5Down' in name:
                return val
    if key == 'mchdampup':
        for token in ('Par-Hdamp-418', 'Hdamp-418'):
            for name, val in syst_sums.items():
                if token in name:
                    return val
    if key == 'mchdampdn':
        for token in ('Par-Hdamp-158', 'Hdamp-158'):
            for name, val in syst_sums.items():
                if token in name:
                    return val

    m = re.match(r'^mcjes_(.+)_(up|dn)$', key)
    if m:
        src_tok, direction = m.group(1), m.group(2)
        suffix = 'Up' if direction == 'up' else 'Down'
        return syst_sums.get(f'JESRegrouped_{src_tok}{suffix}')

    return None


def _apply_event_weight_normalisation(histos, taggerDef, files_by_key, total_event_weights):
    """Scale MC template groups by nominal/syst event-yield ratios from YAML."""
    nominal_sum, syst_sums = _extract_process_event_weights(total_event_weights)
    if nominal_sum <= 0:
        logger.warning('Event-yield nominal sum not available; skipping template normalisation step')
        return

    nOPs = _n_ops(taggerDef)
    nslices = len(SLICEBINS[SLICEVAR])

    for key, files in files_by_key.items():
        if key == 'data' or not files:
            continue

        denom = _event_weight_sum_for_key(key, syst_sums, nominal_sum)
        if denom is None or denom <= 0:
            logger.warning(f'No event-yield sum available for key={key}; skipping normalisation for this key')
            continue

        sf = nominal_sum / denom
        if abs(sf - 1.0) < 1e-12:
            continue

        key_systs = SYSTS_PER_KEY.get(key, [])
        if not key_systs:
            continue

        logger.info(f'Applying event-yield normalisation for key={key}: scale={sf:.6f}')
        for flav in ['b', 'c', 'other']:
            for islice in range(nslices):
                for systVar in key_systs:
                    h = histos.get(f'{flav}_slice{islice}_{systVar}')
                    if h:
                        h.Scale(sf)

                    h = histos.get(f'{flav}_pass0_slice{islice}{systVar}')
                    if h:
                        h.Scale(sf)

                    for i in range(1, nOPs):
                        hpass = histos.get(f'{flav}_pass{i}_slice{islice}{systVar}')
                        if hpass:
                            hpass.Scale(sf)
                        hfail = histos.get(f'{flav}_fail{i}_slice{islice}{systVar}')
                        if hfail:
                            hfail.Scale(sf)

def checkTemplate(h, minVal=1e-5):
    for xbin in range(1, h.GetNbinsX()+1):
        if h.GetBinContent(xbin) <= 0:
            h.SetBinContent(xbin, minVal)

def _classify_key(filename):
    # ttbar signal MC: Run 3 uses 'TTto2L2Nu', Run 2 UL uses 'TTTo2L2Nu'.
    if 'TTto2L2Nu' in filename or 'TTTo2L2Nu' in filename:
        m = _RE_JES_REGROUPED.search(filename)
        if m:
            src, direction = m.group(1), m.group(2)
            if JES_SCHEME == 'reduced':
                k_up, k_dn = _register_reduced_jes_source(src)
                return k_up if direction == 'Up' else k_dn
            return 'mcjesup' if direction == 'Up' else 'mcjesdn'
        if 'JESUp' in filename or 'JESTotalUp' in filename:   return 'mcjesup'
        if 'JESDown' in filename or 'JESTotalDown' in filename: return 'mcjesdn'
        if 'JERTotalUp' in filename:   return 'mcjerup'
        if 'JERTotalDown' in filename: return 'mcjerdn'
        if 'ElectronScaleUp' in filename:   return 'mceleScaleup'
        if 'ElectronScaleDown' in filename: return 'mceleScaledn'
        if 'ElectronSmearUp' in filename:   return 'mceleSmearup'
        if 'ElectronSmearDown' in filename: return 'mceleSmeardn'
        if 'MuonScaleUp' in filename:   return 'mcmuScaleup'
        if 'MuonScaleDown' in filename: return 'mcmuScaledn'
        if 'MuonResolUp' in filename:   return 'mcmuResolup'
        if 'MuonResolDown' in filename: return 'mcmuResoldn'
        if 'MT-175p5' in filename:return 'mcmassup'
        if 'MT-171p5' in filename:return 'mcmassdn'
        if 'TuneCP5Up' in filename:  return 'mctuneup'
        if 'TuneCP5Down' in filename:return 'mctunedn'
        if 'Hdamp-418' in filename:  return 'mchdampup'
        if 'Hdamp-158' in filename:  return 'mchdampdn'
        return 'mc'
    # Collision data are the MuonEG primary dataset periods.
    if 'MuonEG' in filename:
        return 'data'
    # Everything else is non-ttbar MC (single top, VV, DY, TTtoLNu2Q, ...):
    # treated as a minor background rather than data.
    return 'minor'

def _files_by_key(inDir):
    files = [os.path.join(inDir, f) for f in os.listdir(inDir) if f.endswith('.root')]
    by_key = {k: [] for k in SYSTS_PER_KEY.keys()}
    for fp in files:
        key = _classify_key(os.path.basename(fp))
        if key == 'minor' and not INCLUDE_MINOR:
            # Minor (non-ttbar) backgrounds are only used when explicitly
            # enabled; otherwise skip so they are never miscounted as data.
            continue
        by_key.setdefault(key, []).append(fp)
    return by_key

def _weight_name_for_syst(systVar):
    _MAP = {
        'pileupup':          'weight_syst_puweightUp',
        'pileupdn':          'weight_syst_puweightDown',
        'isrDefup':          'weight_syst_UEPS_ISRUp',
        'isrDefdn':          'weight_syst_UEPS_ISRDown',
        'fsrDefup':          'weight_syst_UEPS_FSRUp',
        'fsrDefdn':          'weight_syst_UEPS_FSRDown',
        'PDFaSup':           'weight_syst_PDFaS_weightUp',
        'PDFaSdn':           'weight_syst_PDFaS_weightDown',
        'PDFup':             'weight_syst_PDF_weightUp',
        'PDFdn':             'weight_syst_PDF_weightDown',
        'aSup':              'weight_syst_aS_weightUp',
        'aSdn':              'weight_syst_aS_weightDown',
        'muRup':             'weight_syst_scalevar_muRUp',
        'muRdn':             'weight_syst_scalevar_muRDown',
        'muFup':             'weight_syst_scalevar_muFUp',
        'muFdn':             'weight_syst_scalevar_muFDown',
        'topptup':           'weight_syst_ttbar_weightUp',
        'topptdn':           'weight_syst_ttbar_weightDown',
        'bfragBLup':         'weight_syst_bfragBLUp',
        'bfragBLdn':         'weight_syst_bfragBLDown',
        'bfragPetersonup':   'weight_syst_bfragPetersonUp',
        'bfragPetersondn':   'weight_syst_bfragPetersonDown',
        'bdecayup':          'weight_syst_bdecayUp',
        'bdecaydn':          'weight_syst_bdecayDown',
        'cfragBLup':         'weight_syst_cfragBLUp',
        'cfragBLdn':         'weight_syst_cfragBLDown',
        'cfragPetersonup':   'weight_syst_cfragPetersonUp',
        'cfragPetersondn':   'weight_syst_cfragPetersonDown',
        'cdecayup':          'weight_syst_cdecayUp',
        'cdecaydn':          'weight_syst_cdecayDown',
        # hdamp ML weight (used when --hdamp-source=weight or both)
        'hdampup':           'weight_syst_hdampMLUp',
        'hdampdn':           'weight_syst_hdampMLDown',
    }
    return _MAP.get(systVar, 'weight')

def _fill_key_chain(chain, key, tagger, taggerDef, var, varRange, histos, max_events=0, dbg_every=50000, weight_scale=1.0):
    nentries = chain.GetEntries()
    logger.info(f'Processing {key} with {nentries} entries' + (f' (cap {max_events})' if max_events else ''))

    # Determine tagger mode once before the event loop
    is_ctag_mode = _is_ctag(taggerDef)
    if is_ctag_mode:
        _cvl_branch = taggerDef["CvL_branch"]
        _cvb_branch = taggerDef["CvB_branch"]
    # Precompute WP threshold list so we avoid re-iterating the dict in the hot loop
    _wp_list = list(_wp_thresholds(taggerDef))

    batch_size = 10000
    processed = 0
    stop = False

    # debug counters
    c_evt_anyjet = 0
    c_evt_slice_hit = 0
    c_fills_inclusive = 0
    c_fills_pass0 = 0
    c_fills_op = 0
    c_weight_zero = 0
    c_weight_nonzero = 0
    # Jets falling outside every pT slice, split by side. A non-zero
    # below-range count means the input arrays contain jets softer than the
    # first slice edge, i.e. the binning does not match the selection.
    c_jet_below_range = 0
    c_jet_above_range = 0

    for start_idx in range(0, nentries, batch_size):
        if stop: break
        end_idx = min(start_idx + batch_size, nentries)

        for _i in range(start_idx, end_idx):
            if max_events and processed >= max_events:
                stop = True
                break

            chain.GetEntry(_i)
            processed += 1
            if processed % 1000 == 0:
                print_progress(processed, max_events or nentries, f'Processing {key}')

            jetmult   = getattr(chain, 'jetmult')
            jetpt     = getattr(chain, 'jetpt')
            var_array = getattr(chain, var)
            if is_ctag_mode:
                cvl_array = getattr(chain, _cvl_branch)
                cvb_array = getattr(chain, _cvb_branch)
                n_tag = _len_seq(cvl_array)
            else:
                tagger_array = getattr(chain, tagger)
                n_tag = _len_seq(tagger_array)

            n_mult = _len_seq(jetmult)
            n_pt   = _len_seq(jetpt)
            n_var  = _len_seq(var_array)

            if min(n_mult, n_pt, n_tag, n_var) == 0:
                continue

            max_jets = min(n_mult, n_pt, n_tag, n_var)
            c_evt_anyjet += 1

            for j in range(max_jets):
                njets = int(_get_seq(jetmult, j))
                if njets < 2 or njets > 4:
                    continue

                for systVar in SYSTS_PER_KEY[key]:
                    if key == 'data':
                        w = 1.0
                    else:
                        wbranch = _weight_name_for_syst(systVar)
                        try:
                            raww = getattr(chain, wbranch)
                        except AttributeError:
                            raww = 1.0
                        w = _as_float(raww, default=1.0)
                        # Per-sample normalisation (used for minor backgrounds:
                        # weight_scale = (xsec_m/sumw_m)/(xsec_tt/sumw_tt)).
                        w *= weight_scale

                    if key != 'data' and w == 0.0:
                        c_weight_zero += 1
                        continue
                    else:
                        c_weight_nonzero += 1

                    sliceVarVal = float(_get_seq(jetpt, j))
                    varVal0     = float(_get_seq(var_array, j))

                    # Tagger value(s) — read once per jet, used for all WPs
                    if is_ctag_mode:
                        cvlVal = float(_get_seq(cvl_array, j))
                        cvbVal = float(_get_seq(cvb_array, j))
                    else:
                        taggerVal0 = float(_get_seq(tagger_array, j))

                    passed_any_slice = False
                    for islice, (lo, hi) in enumerate(SLICEBINS[SLICEVAR]):
                        if not (sliceVarVal > lo and sliceVarVal <= hi):
                            continue
                        passed_any_slice = True

                        flav = 'other'
                        if hasattr(chain, 'flavour'):
                            flen = _len_seq(chain.flavour)
                            if j < flen:
                                fv = int(_get_seq(chain.flavour, j))
                                if abs(fv) == 5: flav = 'b'
                                elif abs(fv) == 4: flav = 'c'
                        if key == 'data':
                            flav = 'data'
                        elif key == 'minor':
                            # Minor backgrounds are lumped into a single fixed
                            # template regardless of jet flavour.
                            flav = 'minor'

                        normVarVal = ROOT.TMath.Min(varRange[1], ROOT.TMath.Max(varVal0, varRange[0]))
                        normVarValJetBins = normVarVal + (varRange[1] - varRange[0]) * (njets - 2)

                        if njets == 2:
                            hkey = f'{flav}_slice{islice}_{systVar}'
                            if hkey in histos:
                                histos[hkey].Fill(normVarVal, w)
                                c_fills_inclusive += 1

                        hkey = f'{flav}_pass0_slice{islice}{systVar}'
                        if hkey in histos:
                            histos[hkey].Fill(normVarVal, w)
                            c_fills_pass0 += 1

                        for iop_idx, wp_def in _wp_list:
                            if is_ctag_mode:
                                passed = cvlVal >= wp_def["CvL"] and cvbVal >= wp_def["CvB"]
                            else:
                                passed = taggerVal0 >= float(wp_def)
                            status = 'pass' if passed else 'fail'
                            hkey = f'{flav}_{status}{iop_idx}_slice{islice}{systVar}'
                            if hkey in histos:
                                histos[hkey].Fill(normVarValJetBins, w)
                                c_fills_op += 1

                    if passed_any_slice:
                        c_evt_slice_hit += 1
                    else:
                        # Jet fell outside every pT slice. A jet below the first
                        # slice edge is the signature of a binning/threshold
                        # mismatch. Counted and reported below.
                        if sliceVarVal <= SLICEBINS[SLICEVAR][0][0]:
                            c_jet_below_range += 1
                        else:
                            c_jet_above_range += 1

            # periodic debug pulse
            if processed % dbg_every == 0:
                logger.info(f"[dbg {key}] processed={processed}, anyjet_evts={c_evt_anyjet}, slice_evts={c_evt_slice_hit}, "
                            f"fills incl={c_fills_inclusive}, pass0={c_fills_pass0}, op={c_fills_op}, "
                            f"w>0={c_weight_nonzero}, w==0={c_weight_zero}")

    print_progress(min(processed, max_events or processed), max_events or nentries, f'Processing {key}')
    logger.info(f"[dbg {key} final] processed={processed}, anyjet_evts={c_evt_anyjet}, slice_evts={c_evt_slice_hit}, "
                f"fills incl={c_fills_inclusive}, pass0={c_fills_pass0}, op={c_fills_op}, "
                f"w>0={c_weight_nonzero}, w==0={c_weight_zero}, "
                f"jets outside slices: below={c_jet_below_range}, above={c_jet_above_range}")

    # Sanity check: low pt jets present in the input but no slice to receive them.
    # This could happen if low-pT arrays (jet threshold 15 GeV) are processed with
    # the nominal binning that starts at 30 GeV.
    if c_jet_below_range > 0:
        first_edge = SLICEBINS[SLICEVAR][0][0]
        logger.warning(
            f"[{key}] {c_jet_below_range} jets were BELOW the lowest pT slice edge "
            f"({first_edge} GeV) and were discarded. If these are low-pT arrays, "
            f"rerun with LOWPT=true so the (15,20) and (20,30) GeV slices exist "
            f"(current binning: {SLICEBINS[SLICEVAR]})."
        )


def _make_base_histo(name, var, varRange):
    h = ROOT.TH1D(name, ';Discriminator;Jets', 30, varRange[0], varRange[0] + 3 * (varRange[1] - varRange[0]))
    h.SetDirectory(0)
    h.Sumw2(0)
    return h

def _process_key_worker(args):
    key, files, tagger, taggerDef, var, varRange, max_events, systs_for_key = args
    ROOT.gROOT.SetBatch(True)

    # With the 'forkserver' start method the worker re-imports this module, so
    # dynamically-registered keys (e.g. reduced-JES 'mcjes_*') and their syst
    # variables are not inherited from the parent. Register them locally from
    # the systs passed in with the task so SYSTS_PER_KEY[key] / SYSTVARS lookups
    # below (and in _fill_key_chain) resolve correctly.
    SYSTS_PER_KEY.setdefault(key, list(systs_for_key))
    for _sv in systs_for_key:
        if _sv and _sv not in SYSTVARS:
            SYSTVARS.append(_sv)

    logger.info(f"Worker processing {key} with {len(files)} files")

    nOPs = _n_ops(taggerDef)
    histos = {}

    # inclusive per slice for njets == 2
    for flav in ['b', 'c', 'other', 'data']:
        for islice in range(len(SLICEBINS[SLICEVAR])):
            systs_here = [''] if flav == 'data' else SYSTS_PER_KEY[key]
            for systVar in systs_here:
                hkey = f'{flav}_slice{islice}_{systVar}'
                histos[hkey] = ROOT.TH1D(hkey, ';Discriminator;Jets', 50, varRange[0], varRange[1])
                histos[hkey].SetDirectory(0)

    # pass0 and pass or fail for i >= 1, for all systematics, except data which stays nominal
    base = ROOT.TH1D(f'bh_{var}', ';Discriminator;Jets', 30,
                    varRange[0], varRange[0] + 3 * (varRange[1] - varRange[0]))
    base.SetDirectory(0)
    base.Sumw2(0)

    for flav in ['b', 'c', 'other', 'data']:
        for islice in range(len(SLICEBINS[SLICEVAR])):
            systs_here = [''] if flav == 'data' else SYSTVARS
            # pass0
            for systVar in systs_here:
                hname = f'{flav}_pass0_slice{islice}{systVar}'
                histos[hname] = base.Clone(hname)
                histos[hname].SetDirectory(0)
                histos[hname].Sumw2(0)
            # i >= 1
            for i in range(1, nOPs):
                for status in ['pass', 'fail']:
                    for systVar in systs_here:
                        hname = f'{flav}_{status}{i}_slice{islice}{systVar}'
                        histos[hname] = base.Clone(hname)
                        histos[hname].SetDirectory(0)
                        histos[hname].Sumw2(0)

    # clean up
    base = None
    gc.collect()

    ch = ROOT.TChain('Events')
    for f in files: 
        ch.Add(f)

    _fill_key_chain(ch, key, tagger, taggerDef, var, varRange, histos, max_events=max_events)
    
    # Clean up chain
    ch.Reset()
    ch = None
    gc.collect()

    tmpdir = tempfile.mkdtemp(prefix='templ_worker_')
    out_path = os.path.join(tmpdir, f'{key}.root')
    
    with root_file_context(out_path, 'RECREATE') as f:
        f.cd()
        for h in histos.values(): 
            h.Write()
    
    # Don't explicitly Delete histograms - let Python garbage collection handle it
    histos.clear()
    gc.collect()
    
    return out_path

def prepareTemplates(tagger, taggerDef, var, varRange, channelList, inDir, outDir, evtyield_yaml, threads, max_events, minor_norm_yaml=None):
    logger.info(f'Preparing template for {tagger} tagger.')
    logger.info(f'Variable to fit is {var}.')
    logger.info(f'Slice variable is {SLICEVAR}.')

    fOut_path = os.path.join(outDir, f'fit_templates_{tagger}.root')
    
    with root_file_context(fOut_path, 'RECREATE') as fOut:
        fOut.cd()
        logger.info(f"Saving fit templates to {fOut_path}")

        outT = ROOT.TTree('discdata', 'discdata')
        outT.SetDirectory(fOut)
        varVal = array('f', [0.])
        outT.Branch('var', varVal, 'var/F')
        taggerVal = array('f', [0.])
        outT.Branch('tagger', taggerVal, 'taggerVal/F')
        passSlice = array('i', len(SLICEBINS[SLICEVAR]) * [0])
        outT.Branch('slice', passSlice, f'slice[{len(SLICEBINS[SLICEVAR])}]/I')

        histos = {}
        baseHisto = _make_base_histo(f'bh_{var}', var, varRange)

        flav_list = ['b', 'c', 'other', 'data']
        if INCLUDE_MINOR:
            flav_list.append('minor')
        for flav in flav_list:
            for islice in range(len(SLICEBINS[SLICEVAR])):
                for systVar in SYSTVARS:
                    if flav in ('data', 'minor') and systVar != '':
                        continue
                    hkey = f'{flav}_slice{islice}_{systVar}'
                    if hkey not in histos:
                        h = ROOT.TH1D(hkey, ';Discriminator;Jets', 50, varRange[0], varRange[1])
                        h.SetDirectory(0)
                        histos[hkey] = h
                    for iop_idx, _thr in _wp_thresholds(taggerDef):
                        for status in ['pass', 'fail']:
                            keyname = f'{flav}_{status}{iop_idx}_slice{islice}{systVar}'
                            if keyname not in histos:
                                h = baseHisto.Clone(keyname)
                                h.SetDirectory(0)
                                h.Sumw2(0)
                                histos[keyname] = h
        
        # Don't call Delete() on baseHisto
        baseHisto = None

        files_by_key = _files_by_key(inDir)
        logger.info("Files by key:")
        for k, v in files_by_key.items():
            logger.info(f"  {k}: {len(v)} files")

        total_event_weights = loadEventWeights(evtyield_yaml)
        
        # Process data files first if they exist
        if files_by_key['data']:
            chain_data = ROOT.TChain('Events')
            for fp in files_by_key['data']:
                logger.info(f"Processing data file: {os.path.basename(fp)}")
                chain_data.Add(fp)
            _probe_chain(chain_data, _probe_branch(taggerDef, tagger), var, nmax=3)
            _fill_key_chain(chain_data, 'data', tagger, taggerDef, var, varRange, histos, max_events=max_events)
            chain_data.Reset()
            chain_data = None
            gc.collect()

        # Prepare parallel tasks for MC files
        tasks = []
        for key, files in files_by_key.items():
            if key in ('data', 'minor') or not files:
                continue
            # Pass the per-key systematics explicitly: reduced-JES keys are
            # registered dynamically and are not visible to forkserver workers.
            tasks.append((key, files, tagger, taggerDef, var, varRange,
                          max_events, list(SYSTS_PER_KEY.get(key, ['']))))

        tmp_files = []
        if tasks:
            try:
                if get_start_method(allow_none=True) != 'forkserver':
                    set_start_method('forkserver', force=True)
            except RuntimeError:
                pass

            nprocs = threads if threads and threads > 0 else 4
            logger.info(f"Starting {nprocs} parallel workers for MC processing")
            
            with Pool(processes=nprocs) as pool:
                for i, result in enumerate(pool.imap_unordered(_process_key_worker, tasks)):
                    tmp_files.append(result)
                    print_progress(i + 1, len(tasks), 'Processing MC samples')

        # Merge results from workers
        logger.info("Merging results from workers...")
        for i, tmp in enumerate(tmp_files):
            print_progress(i + 1, len(tmp_files), 'Merging histograms')
            
            with root_file_context(tmp) as ftmp:
                for name, hmain in histos.items():
                    htmp = ftmp.Get(name)
                    if htmp:
                        hmain.Add(htmp)
            shutil.rmtree(os.path.dirname(tmp), ignore_errors=True)
            gc.collect()

        # Minor (non-ttbar) backgrounds: fixed template, filled per sample so
        # each can carry its own relative normalisation s_m. Handled here in the
        # main process (nominal only, few samples) rather than in the pool.
        if INCLUDE_MINOR and files_by_key.get('minor'):
            minor_norm = _load_minor_norm(minor_norm_yaml)
            for fp in sorted(files_by_key['minor']):
                sample = os.path.basename(fp)
                for suf in ('_BDT.root', '.root'):
                    if sample.endswith(suf):
                        sample = sample[:-len(suf)]
                        break
                s_m = minor_norm.get(sample)
                if s_m is None:
                    logger.warning(f'No minor normalisation for sample "{sample}"; skipping it')
                    continue
                logger.info(f'Filling minor sample {sample} (s_m={s_m:.6g})')
                ch = ROOT.TChain('Events')
                ch.Add(fp)
                _fill_key_chain(ch, 'minor', tagger, taggerDef, var, varRange, histos,
                                max_events=max_events, weight_scale=s_m)
                ch.Reset()
                ch = None
                gc.collect()

        _apply_event_weight_normalisation(
            histos=histos,
            taggerDef=taggerDef,
            files_by_key=files_by_key,
            total_event_weights=total_event_weights,
        )

        fOut.cd()
        outT.Write()

        # Stamp the pT binning into the file. The histogram names only carry the
        # slice INDEX (b_pass1_slice0), so a consumer configured with a different
        # binning would happily read slice0 and mislabel its pT range. Writing the
        # edges lets the downstream steps verify they agree instead of silently
        # producing shifted results.
        _edges = SLICEBINS[SLICEVAR]
        _binning_str = ','.join(f'{lo}-{hi}' for lo, hi in _edges)
        ROOT.TNamed('slicebins', _binning_str).Write()
        ROOT.TNamed('slicevar', SLICEVAR).Write()
        logger.info(f'Stamped binning into template file: {SLICEVAR} = {_binning_str}')

        logger.info("Writing final histograms...")
        written = 0
        total = len(histos)
        for key, h in histos.items():
            if h.Integral() > 0:
                logger.debug(f'Histogram {key}, integral {h.Integral()}')
            h.Write()
            written += 1
            if written % 100 == 0:
                print_progress(written, total, 'Writing histograms')
        print_progress(total, total, 'Writing histograms')
        
        # Don't explicitly Delete histograms
        histos.clear()
        outT = None
        gc.collect()

def runSFFits(input_file, var, tagger, taggerDef, lumi, outDir):
    flavourGroups = [['b'], ['c', 'other']]
    ttFracFitter = ROOT.TTbarFracFitter()

    logger.info(f'Running SF fits from: {input_file}')
    
    effMeasurements, effExpected, sfMeasurements, systUncs, effUncs = {}, {}, {}, {}, {}
    
    with root_file_context(input_file) as fIn:
        # Discover all systematic suffixes available in the template file.
        # This is required for reduced JES when templates are recycled, because
        # split jes_* nuisances may not be present in static SYSTVARS.
        key_names = [k.GetName() for k in fIn.GetListOfKeys()]

        # Add the minor (non-ttbar) background as a fixed template group when
        # its templates are present in the file and the feature is enabled.
        if INCLUDE_MINOR and any(kn.startswith('minor_pass') for kn in key_names):
            flavourGroups = flavourGroups + [['minor']]
            logger.info('Including minor background as a fixed template in the fit')
        dyn_systvars = set()
        re_syst = re.compile(r'^b_pass\d+_slice\d+(.*)$')
        for kn in key_names:
            m = re_syst.match(kn)
            if m:
                dyn_systvars.add(m.group(1))
        dyn_systvars.discard(None)

        # Discover which syst vars are actually present in the template file
        # by probing across all WP / slice combinations (a syst must exist
        # everywhere to be included, not just in slice0).
        available_systvars = []
        _probe_wps = list(range(1, _n_ops(taggerDef)))
        _probe_slices = list(range(len(SLICEBINS[SLICEVAR])))
        syst_candidates = list(dict.fromkeys(list(SYSTVARS) + sorted(dyn_systvars)))
        for sv in syst_candidates:
            missing = False
            for _wp in _probe_wps:
                for _sl in _probe_slices:
                    if not fIn.Get(f'b_pass{_wp}_slice{_sl}{sv}'):
                        missing = True
                        break
                if missing:
                    break
            if not missing:
                available_systvars.append(sv)
            else:
                if sv != '':
                    logger.warning(f'Syst "{sv}" not found in all template slots – skipping')
        if '' not in available_systvars:
            available_systvars.insert(0, '')
        logger.info(f'Active systs from template ({len(available_systvars)}): {available_systvars}')

        total_fits = (_n_ops(taggerDef) - 1) * len(SLICEBINS[SLICEVAR]) * len(available_systvars)
        fit_count = 0
        
        for iop_idx, _thr in _wp_thresholds(taggerDef):
            for islice in range(len(SLICEBINS[SLICEVAR])):
                baseNameNominal = f'{iop_idx}_slice{islice}'

                # Load data histograms once
                data = {}
                for status in ['pass', 'fail']:
                    dataname = f'data_{status}{baseNameNominal}'
                    obj = fIn.Get(dataname)
                    if not obj:
                        keys = [k.GetName() for k in fIn.GetListOfKeys()]
                        raise KeyError(f"Missing histogram '{dataname}' in {input_file}")
                    data[status] = obj.Clone()
                    data[status].SetDirectory(0)
                    data[status].SetTitle('data')

                pseudoData = {}

                for syst in available_systvars:
                    fit_count += 1
                    print_progress(fit_count, total_fits, 'Running fits')
                    
                    baseName = baseNameNominal + syst
                    mc = {'pass': ROOT.TObjArray(), 'fail': ROOT.TObjArray()}

                    for flavGroup in flavourGroups:
                        title = '+'.join(flavGroup)
                        name  = f'{title}_{baseName}'

                        flavTemplates = {}
                        for status in mc:
                            for flav in flavGroup:
                                hname = f'{flav}_{status}{baseName}'
                                # Minor is a fixed background with no systematic
                                # variations: always read its nominal template.
                                hname_read = (f'{flav}_{status}{baseNameNominal}'
                                              if flav == 'minor' else hname)
                                ihisto = fIn.Get(hname_read)
                                if not ihisto:
                                    keys = [k.GetName() for k in fIn.GetListOfKeys()]
                                    raise KeyError(f"Missing histogram '{hname_read}'")
                                ihisto = ihisto.Clone(f'{hname}_work')
                                ihisto.SetDirectory(0)
                                ihisto.Scale(lumi)

                                hnomname = f'{flav}_{status}{baseNameNominal}'
                                inomhisto = fIn.Get(hnomname)
                                if not inomhisto:
                                    raise KeyError(f"Missing nominal histogram '{hnomname}'")

                                nom_int = inomhisto.Integral()
                                var_int = ihisto.Integral()
                                if nom_int == 0:
                                    logger.warning(f'Nominal template {hnomname} has integral = 0')
                                if var_int == 0:
                                    logger.warning(f'Systematic template {hname} has integral = 0')
                                if nom_int != 0 and var_int != 0:
                                    ihisto.Scale(nom_int / var_int)

                                if status not in flavTemplates:
                                    tmp = ihisto.Clone(name)
                                    tmp.SetDirectory(0)
                                    tmp.SetTitle(title)
                                    flavTemplates[status] = tmp
                                else:
                                    flavTemplates[status].Add(ihisto)
                                
                                # Clean up temporary histograms
                                ihisto = None
                                inomhisto = None

                        for status in flavTemplates:
                            checkTemplate(flavTemplates[status])
                            mc[status].Add(flavTemplates[status])

                            if syst == '':
                                if status not in pseudoData:
                                    tmp = flavTemplates[status].Clone(name.replace(title, 'total exp.'))
                                    tmp.SetDirectory(0)
                                    pseudoData[status] = tmp
                                else:
                                    pseudoData[status].Add(flavTemplates[status])

                    if iop_idx not in effMeasurements:
                        effMeasurements[iop_idx] = {}
                        sfMeasurements[iop_idx] = {}
                        effExpected[iop_idx] = {}
                        systUncs[iop_idx] = {}
                        effUncs[iop_idx] = {}

                    if islice not in systUncs[iop_idx]:
                        systUncs[iop_idx][islice] = {}
                    if islice not in effUncs[iop_idx]:
                        effUncs[iop_idx][islice] = {}

                    Tagger = ROOT.TString(f'{tagger}')
                    saveResultIn = ROOT.TString(f'{outDir}/{tagger}_{iop_idx}_slice{islice}') if syst == '' else ROOT.TString()

                    if len(syst) == 0:
                        res = ttFracFitter.fit(mc['pass'], data['pass'], mc['fail'], data['fail'], 
                                             Tagger, 0, iop_idx, islice, 0, saveResultIn, lumi/1000.)
                        sfMeasurements[iop_idx][islice] = (res.sf, res.sfUnc)
                        effMeasurements[iop_idx][islice] = (res.eff, res.effUnc)
                        effExpected[iop_idx][islice] = (res.effExp, res.effExpUnc)
                        
                        # Additional systematic fits
                        res = ttFracFitter.fit(mc['pass'], data['pass'], mc['fail'], data['fail'], 
                                             Tagger, 0, iop_idx, islice, 1)
                        systUncs[iop_idx][islice]['closureup'] = res.sf - sfMeasurements[iop_idx][islice][0]
                        effUncs[iop_idx][islice]['closureup']  = res.eff - effMeasurements[iop_idx][islice][0]
                        systUncs[iop_idx][islice]['mistagup']  = res.sf - sfMeasurements[iop_idx][islice][0]
                        effUncs[iop_idx][islice]['mistagup']   = res.eff - effMeasurements[iop_idx][islice][0]
                        
                        res = ttFracFitter.fit(mc['pass'], data['pass'], mc['fail'], data['fail'], 
                                             Tagger, 0, iop_idx, islice, 2)
                        systUncs[iop_idx][islice]['mistagdn']  = res.sf - sfMeasurements[iop_idx][islice][0]
                        effUncs[iop_idx][islice]['mistagdn']   = res.eff - effMeasurements[iop_idx][islice][0]
                        systUncs[iop_idx][islice]['closuredn'] = res.sf - sfMeasurements[iop_idx][islice][0]
                        effUncs[iop_idx][islice]['closuredn']  = res.eff - effMeasurements[iop_idx][islice][0]
                    else:
                        res = ttFracFitter.fit(mc['pass'], data['pass'], mc['fail'], data['fail'], 
                                             Tagger, 0, iop_idx, islice, 0)
                        systUncs[iop_idx][islice][syst] = res.sf - sfMeasurements[iop_idx][islice][0]
                        effUncs[iop_idx][islice][syst]  = res.eff - effMeasurements[iop_idx][islice][0]
                    
                    # Clean up MC arrays - don't use Delete()
                    mc['pass'].Clear()
                    mc['fail'].Clear()
                    gc.collect()
                
                # Clean up data histograms after all systematics
                data.clear()
                pseudoData.clear()

    # Post-processing: interpolate pathological systematic shifts
    # A shift is considered pathological if it exceeds 10x the statistical
    # uncertainty of the SF in that bin.  When detected, replace it with a
    # linear interpolation from the nearest healthy neighbours (or nearest
    # neighbour for edge bins).
    for iop_idx in systUncs:
        nslices = len(SLICEBINS[SLICEVAR])
        stat_unc = {islice: sfMeasurements[iop_idx][islice][1] for islice in range(nslices)}
        for syst in list(systUncs[iop_idx][0].keys()):
            vals = {islice: systUncs[iop_idx][islice].get(syst, 0.) for islice in range(nslices)}
            # Identify pathological bins: |shift| > 10 * stat_unc
            bad = set()
            for islice in range(nslices):
                threshold = 10.0 * max(stat_unc[islice], 1e-6)
                if abs(vals[islice]) > threshold:
                    bad.add(islice)
            if not bad:
                continue
            good = sorted(set(range(nslices)) - bad)
            if len(good) < 2:
                # Not enough healthy bins — fall back to zero (nominal)
                for islice in bad:
                    logger.warning(f'Syst {syst}, WP {iop_idx}, slice {islice}: '
                                   f'pathological shift {vals[islice]:.4f} replaced with 0 '
                                   f'(insufficient neighbours for interpolation)')
                    systUncs[iop_idx][islice][syst] = 0.
                    effUncs[iop_idx][islice][syst] = 0.
                continue
            # Build interpolator from healthy bins using pT bin centres
            good_x = [0.5 * (SLICEBINS[SLICEVAR][i][0] + SLICEBINS[SLICEVAR][i][1]) for i in good]
            good_y = [vals[i] for i in good]
            for islice in sorted(bad):
                x = 0.5 * (SLICEBINS[SLICEVAR][islice][0] + SLICEBINS[SLICEVAR][islice][1])
                # Find bracketing good neighbours
                below = [i for i in good if i < islice]
                above = [i for i in good if i > islice]
                if below and above:
                    i_lo, i_hi = below[-1], above[0]
                    x_lo = 0.5 * (SLICEBINS[SLICEVAR][i_lo][0] + SLICEBINS[SLICEVAR][i_lo][1])
                    x_hi = 0.5 * (SLICEBINS[SLICEVAR][i_hi][0] + SLICEBINS[SLICEVAR][i_hi][1])
                    frac = (x - x_lo) / (x_hi - x_lo)
                    interp = vals[i_lo] + frac * (vals[i_hi] - vals[i_lo])
                elif below:
                    interp = vals[below[-1]]  # extrapolate from nearest below
                else:
                    interp = vals[above[0]]   # extrapolate from nearest above
                logger.warning(f'Syst {syst}, WP {iop_idx}, slice {islice}: '
                               f'pathological shift {vals[islice]:.4f} -> interpolated {interp:.4f} '
                               f'(stat_unc={stat_unc[islice]:.4f})')
                systUncs[iop_idx][islice][syst] = interp
                # Apply same interpolation logic to efficiency uncertainties
                eff_vals = {i: effUncs[iop_idx][i].get(syst, 0.) for i in range(nslices)}
                if below and above:
                    i_lo, i_hi = below[-1], above[0]
                    eff_interp = eff_vals[i_lo] + frac * (eff_vals[i_hi] - eff_vals[i_lo])
                elif below:
                    eff_interp = eff_vals[below[-1]]
                else:
                    eff_interp = eff_vals[above[0]]
                effUncs[iop_idx][islice][syst] = eff_interp

    # Save results
    cache = f'{outDir}/{var}_{tagger}_fits.pck'
    with open(cache, 'wb') as cachefile:
        fitInfo = {'var': var, 'tagger': tagger, 'taggerDef': taggerDef, 
                  'slicevar': SLICEVAR, 'slicebins': SLICEBINS[SLICEVAR]}
        logger.info('Fit Info:')
        pprint(fitInfo)
        pickle.dump(fitInfo, cachefile, pickle.HIGHEST_PROTOCOL)
        pickle.dump(effExpected, cachefile, pickle.HIGHEST_PROTOCOL)
        pickle.dump(effMeasurements, cachefile, pickle.HIGHEST_PROTOCOL)
        pickle.dump(sfMeasurements, cachefile, pickle.HIGHEST_PROTOCOL)
        pickle.dump(systUncs, cachefile, pickle.HIGHEST_PROTOCOL)
        pickle.dump(effUncs, cachefile, pickle.HIGHEST_PROTOCOL)
    
    logger.info(f'✓ Fit results saved to {cache}')
    gc.collect()

def init_root():
    """ROOT global settings shared by both pipeline steps."""
    ROOT.gStyle.SetOptStat(0)
    ROOT.gStyle.SetOptTitle(0)
    ROOT.gROOT.SetBatch(True)
    ROOT.PyConfig.IgnoreCommandLineOptions = False

    # Optimize ROOT settings for better memory management
    ROOT.TH1.AddDirectory(False)  # Prevent auto-adding to directory

    # Disable implicit MT to avoid conflicts
    # ROOT.EnableImplicitMT()  # Can cause issues with multiprocessing


def build_parser(description="Process tagging analysis options.", need_lumi=True,
                 need_evtyield=True):
    """Build the CLI shared by make_templates.py and run_roofit_fit.py.

    Both steps must agree on the systematics configuration (``--pdf-mode``,
    ``--hdamp-source``, ``--jes-scheme``, ``--sliceVar``), so the options live
    here rather than being duplicated per entry point. ``need_lumi`` /
    ``need_evtyield`` mark the few arguments that only one of the two steps
    actually requires.
    """
    parser = argparse.ArgumentParser(description=description)
    parser.add_argument('-t', '--taggers', help='json with list of taggers', 
                       default="scripts/taggers_Summer22.json", type=str)
    parser.add_argument('-i', '--inDir', help='input directory with files',
                        required=need_evtyield, type=str)
    parser.add_argument('-v', '--var', help='templated variable', default='kindisc', type=str)
    parser.add_argument('-s', '--sliceVar', help='slicing variable', default='jetpt', type=str)
    parser.add_argument('--recycleTemplates', help='recycleTemplates', action='store_true')
    parser.add_argument('-l', '--lumi', help='integrated luminosity', default=7900, type=float)
    parser.add_argument('-o', '--outDir', help='output directory', default='fit_results', type=str)
    parser.add_argument('--channels', help='channels to use', default='-143', type=str)
    parser.add_argument("--evtyield_yaml", type=str, required=need_evtyield,
                        help="Path to event yield YAML file.")
    parser.add_argument('--minor_norm_yaml', type=str, default=None,
                        help='YAML with per-sample minor-background normalisation factors '
                             '(from compute_minor_norm.py). Used when INCLUDE_MINOR=1.')
    parser.add_argument('--threads', type=int, default=4, help='Number of parallel worker processes, default 4.')
    parser.add_argument('--verbose', action='store_true', help='Enable verbose logging')
    parser.add_argument('--max_events', type=int, default=0,
                    help='Process at most this many events per key, 0 means all')
    parser.add_argument('--hdamp-source', dest='hdamp_source', default='weight',
                    choices=['sample', 'weight', 'both'],
                    help='Source of hdamp uncertainty: "sample" uses dedicated MC samples '
                         '(mchdampup/dn), "weight" uses the hdampML event weight from the '
                         'nominal MC sample, "both" applies both simultaneously. '
                         'Default: sample.')
    parser.add_argument('--pdf-mode', dest='pdf_mode', default='split',
                    choices=['combined', 'split'],
                    help='Treatment of PDF+aS uncertainties: "combined" uses the single '
                         'PDFaS envelope (PDFaSup/dn), "split" uses separate PDF (PDFup/dn) '
                        'and aS (aSup/dn) variations. Default: split.')
    parser.add_argument('--jes-scheme', dest='jes_scheme', default='reduced',
                    choices=['total', 'reduced'],
                    help='JES nuisance scheme: "total" uses a single JES up/down pair, '
                         '"reduced" splits JESRegrouped_* inputs into separate nuisances. '
                        'Default: reduced.')
    return parser


def configure_from_opts(opt):
    """Apply CLI options to the module-level systematics configuration.

    Must be called by both steps with the *same* options: the template step
    decides which histograms are written, and the fit step decides which ones
    are read back, so a mismatch silently drops systematics.
    """
    global JES_SCHEME
    JES_SCHEME = opt.jes_scheme
    logger.info(f'JES scheme: {JES_SCHEME}')

    # Set logging level
    if opt.verbose:
        logger.setLevel(logging.DEBUG)

    # Configure PDF mode
    if opt.pdf_mode == 'split':
        # Replace combined PDFaS with separate PDF and aS
        for s in _PDF_COMBINED:
            if s in SYSTS_PER_KEY['mc']:
                SYSTS_PER_KEY['mc'].remove(s)
        SYSTS_PER_KEY['mc'] += _PDF_SPLIT
        # Remove combined systs from the global SYSTVARS loop
        for s in _PDF_COMBINED:
            if s in SYSTVARS:
                SYSTVARS.remove(s)
    else:
        # combined mode: remove split PDF systs from the global SYSTVARS loop
        for s in _PDF_SPLIT:
            if s in SYSTVARS:
                SYSTVARS.remove(s)
    # opt.pdf_mode == 'combined': already the default in _MC_WEIGHT_SYSTS
    logger.info(f'PDF mode: {opt.pdf_mode} '
                f'(pdf systs: {[s for s in SYSTS_PER_KEY["mc"] if "PDF" in s or "aS" in s]})')

    # Configure hdamp source
    if opt.hdamp_source in ('weight', 'both'):
        # Add weight-based hdamp to the nominal MC systs
        SYSTS_PER_KEY['mc'] += ['hdampup', 'hdampdn']
    if opt.hdamp_source == 'weight':
        # Disable the dedicated hdamp samples (keep keys but empty syst lists)
        SYSTS_PER_KEY['mchdampup'] = []
        SYSTS_PER_KEY['mchdampdn'] = []
    # opt.hdamp_source == 'sample': default, no changes needed
    # opt.hdamp_source == 'both':   mc gets weight systs AND sample keys remain active
    logger.info(f'hdamp source: {opt.hdamp_source} '
                f'(mc systs include hdamp: {"hdampup" in SYSTS_PER_KEY["mc"]})') 

    global SLICEVAR
    SLICEVAR = opt.sliceVar


def run_pipeline(opt, do_templates=True, do_fit=True, banner='Kinematic fit method'):
    """Run the template creation and/or the RooFit fit.

    do_templates=True, do_fit=False  -> step 07 (make_templates.py)
    do_templates=False, do_fit=True  -> step 08 (run_roofit_fit.py)

    With do_fit=False the template file is created and verified but no fit is
    run, so the same templates can be consumed by either the RooFit or the
    Combine fit downstream.
    """
    with open(opt.taggers, 'r') as taggersFile:
        taggersList = json.load(taggersFile).items()

    os.makedirs(opt.outDir, exist_ok=True)

    # Setup on top level
    console = Console()
    console.print('[bold magenta]═══════════════════════════════════════════════════════════════[/bold magenta]')
    console.print(f'[bold cyan]       ROOT B-Tagging Analysis - {banner} [/bold cyan]')
    console.print('[bold magenta]═══════════════════════════════════════════════════════════════[/bold magenta]')
    console.print(f'[yellow]Input Directory:[/yellow] {opt.inDir}')
    console.print(f'[yellow]Output Directory:[/yellow] {opt.outDir}')
    console.print(f'[yellow]Luminosity:[/yellow] {opt.lumi} pb⁻¹')
    console.print(f'[yellow]Threads:[/yellow] {opt.threads}')
    console.print('[bold magenta]═══════════════════════════════════════════════════════════════[/bold magenta]\n')

    # Load ROOT libraries
    script_dir = Path(__file__).resolve().parent
    fit_tools_path = str(script_dir / 'TTbarSFbFitTools.cc')
    fit_tools_lib = str(script_dir / 'libTTbarSFbFitTools.so')
    
    if not os.path.exists(fit_tools_lib):
        # console.print('[yellow]Compiling ROOT fit tools library...[/yellow]')
        ROOT.gSystem.CompileMacro(fit_tools_path, "fk", str(script_dir / "libTTbarSFbFitTools"))
    ROOT.gSystem.Load(fit_tools_lib)

    # Overwrite the fitter's pT-slice captions from the shared binning. The C++
    # defaults only cover the 7 nominal slices; without this a low-pT run (9
    # slices) would draw the two extra fit plots with a blank pT caption, since
    # jetptRange_labels is a std::map and a missing key yields an empty string.
    try:
        for _i, (_lo, _hi) in enumerate(SLICEBINS[SLICEVAR]):
            ROOT.jetptRange_labels[_i] = f'({_lo} < p_{{T}} < {_hi} GeV)'
        logger.info(f'Set {len(SLICEBINS[SLICEVAR])} pT-slice plot captions from the shared binning')
    except Exception as e:  # non-fatal: plots would just lose the caption
        logger.warning(f'Could not set pT-slice plot captions: {e}')

    channelList = [int(k) for k in opt.channels.split(',')]
    
    # Main processing loop with overall progress
    total_taggers = len(taggersList)
    total_vars = len(VARSTOFIT)
    
    with Progress(
        TextColumn("[progress.description]{task.description}"),
        BarColumn(),
        MofNCompleteColumn(),
        TimeRemainingColumn(),
        console=console
    ) as main_progress:
        
        main_task = main_progress.add_task(
            "[bold green]Overall Progress", 
            total=total_taggers * total_vars
        )
        
        for var, varMin, varMax in VARSTOFIT:
            for tagger, taggerDef in taggersList:
                console.print(f'\n[bold blue]Processing: {tagger} tagger with {var} variable[/bold blue]')
                varRange = (varMin, varMax)

                template_file = os.path.join(opt.outDir, f'fit_templates_{tagger}.root')
                create_templates = do_templates

                if do_templates and opt.recycleTemplates and os.path.exists(template_file):
                    console.print(f"[green]✓ Using existing template file: {template_file}[/green]")
                    create_templates = False

                if not do_templates and not os.path.exists(template_file):
                    console.print(f"[red]Template file not found: {template_file}[/red]")
                    console.print("[red]Run step 07 (07_make_templates.sh) first.[/red]")
                    main_progress.update(main_task, advance=1)
                    continue

                if create_templates:
                    console.print(f"[yellow]Creating new templates for {tagger} tagger...[/yellow]")
                    if os.path.exists(template_file):
                        os.remove(template_file)
                    
                    try:
                        prepareTemplates(
                            tagger=tagger,
                            taggerDef=taggerDef,
                            var=var,
                            varRange=varRange,
                            channelList=channelList,
                            inDir=opt.inDir,
                            outDir=opt.outDir,
                            evtyield_yaml=opt.evtyield_yaml,
                            threads=opt.threads,
                            max_events=opt.max_events,
                            minor_norm_yaml=opt.minor_norm_yaml
                        )
                    except Exception as e:
                        console.print(f"[red]Error creating templates: {e}[/red]")
                        logger.exception("Template creation failed")
                        continue

                # Verify template file
                try:
                    with root_file_context(template_file) as f:
                        console.print("[cyan]Verifying template file contents...[/cyan]")
                        test_keys = ['data_pass1_slice0', 'data_fail1_slice0', 
                                   'b_pass1_slice0', 'b_fail1_slice0',
                                   'b_slice0_pileupup', 'b_pass0_slice0pileupup']
                        for k in test_keys:
                            h = f.Get(k)
                            if h:
                                integral = h.Integral()
                                console.print(f"  {k}: {integral:.2f} events")
                                h.Delete()
                            else:
                                console.print(f"  [yellow]{k}: MISSING[/yellow]")
                except Exception as e:
                    console.print(f"[red]Error verifying template file: {e}[/red]")
                    logger.exception("Template verification failed")
                    continue

                # Run the fits
                if do_fit:
                    try:
                        runSFFits(template_file, var, tagger, taggerDef, opt.lumi, opt.outDir)
                    except Exception as e:
                        console.print(f"[red]Error running fits: {e}[/red]")
                        logger.exception("Fit execution failed")
                else:
                    console.print(f"[green]✓ Templates written: {template_file}[/green]")

                main_progress.update(main_task, advance=1)
                
                # Periodic garbage collection
                gc.collect()
                
    
    console.print('\n[bold magenta]═══════════════════════════════════════════════════════════════[/bold magenta]')
    console.print('[bold green]✓ Analysis Complete![/bold green]')
    console.print('[bold magenta]═══════════════════════════════════════════════════════════════[/bold magenta]')

    return 0


def cli_main(do_templates, do_fit, description, banner):
    """Shared entry point body for make_templates.py / run_roofit_fit.py."""
    init_root()
    parser = build_parser(description=description,
                          need_evtyield=do_templates)
    opt = parser.parse_args()
    configure_from_opts(opt)
    return run_pipeline(opt, do_templates=do_templates, do_fit=do_fit, banner=banner)


if __name__ == "__main__":
    sys.exit("This module is a library. Use make_templates.py (step 07) "
             "or run_roofit_fit.py (step 08).")