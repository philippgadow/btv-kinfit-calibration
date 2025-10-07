import argparse
import os, sys
import json
import ROOT
import pickle
import yaml
from array import array
from pprint import pprint
from rich.progress import Progress
from pathlib import Path
from multiprocessing import Pool, get_start_method, set_start_method
import tempfile
import shutil

# Initial definitions
VARSTOFIT  = [('kindisc', -1, 1)]
SLICEBINS  = {
    'jetpt': [(30,50),(50,70),(70,100),(100,140),(140,200),(200,300),(300,600)],
}
SLICEVARTITLES = {'jetpt': 'Jet pT [GeV]'}
SLICEVAR = 'jetpt'

# Systematic uncertainties to consider
SYSTVARS = [
    '',
    'pileupup', 'pileupdn',
    'jesup', 'jesdn',
    'jerup', 'jerdn',
    'massup', 'massdn',
    'tuneup', 'tunedn',
    'hdampup', 'hdampdn',
    'isrDefdn', 'isrDefup',
    'fsrDefdn', 'fsrDefup'
]

# Only run the relevant syst per key
SYSTS_PER_KEY = {
    'data': [''],
    'mc': ['', 'pileupup', 'pileupdn', 'isrDefup', 'isrDefdn', 'fsrDefup', 'fsrDefdn'],
    'mcjesup': ['jesup'],  'mcjesdn': ['jesdn'],
    'mcjerup': ['jerup'],  'mcjerdn': ['jerdn'],
    'mcmassup': ['massup'], 'mcmassdn': ['massdn'],
    'mctuneup': ['tuneup'], 'mctunedn': ['tunedn'],
    'mchdampup': ['hdampup'], 'mchdampdn': ['hdampdn'],
}

def loadEventWeights(yaml_path):
    if yaml_path is None:
        raise ValueError("evtyield_yaml was not provided")
    if not os.path.isfile(yaml_path):
        raise FileNotFoundError(f"No such file: {yaml_path}")
    with open(yaml_path, "r") as f:
        data = yaml.safe_load(f)
    return data or {}

def checkTemplate(h, minVal=1e-5):
    for xbin in range(1, h.GetNbinsX()+1):
        if h.GetBinContent(xbin) <= 0:
            h.SetBinContent(xbin, minVal)

def _classify_key(filename):
    if 'TTto2L2Nu' in filename:
        if 'JESUp' in filename:   return 'mcjesup'
        if 'JESDown' in filename: return 'mcjesdn'
        if 'JERUp' in filename:   return 'mcjerup'
        if 'JERDown' in filename: return 'mcjerdn'
        if 'MT-175p5' in filename:return 'mcmassup'
        if 'MT-171p5' in filename:return 'mcmassdn'
        if 'TuneCP5Up' in filename:  return 'mctuneup'
        if 'TuneCP5Down' in filename:return 'mctunedn'
        if 'Hdamp-418' in filename:  return 'mchdampup'
        if 'Hdamp-158' in filename:  return 'mchdampdn'
        return 'mc'
    return 'data'

def _files_by_key(inDir):
    files = [os.path.join(inDir, f) for f in os.listdir(inDir) if f.endswith('.root')]
    by_key = {k: [] for k in SYSTS_PER_KEY.keys()}
    for fp in files:
        key = _classify_key(os.path.basename(fp))
        by_key[key].append(fp)
    return by_key

def _weight_name_for_syst(systVar):
    if systVar == 'pileupup': return "weight_syst_puweightUp"
    if systVar == 'pileupdn': return "weight_syst_puweightDown"
    if systVar == 'isrDefdn': return "weight_syst_UEPS_ISRDown"
    if systVar == 'isrDefup': return "weight_syst_UEPS_ISRUp"
    if systVar == 'fsrDefdn': return "weight_syst_UEPS_FSRDown"
    if systVar == 'fsrDefup': return "weight_syst_UEPS_FSRUp"
    return "weight"

def _fill_key_chain(chain, key, tagger, taggerDef, var, varRange, histos):
    nentries = chain.GetEntries()
    print(f'Starting with {key} containing {nentries} entries')

    for _i in range(nentries):
        chain.GetEntry(_i)
        if len(chain.jetmult) == 0: continue

        jetpt        = getattr(chain, 'jetpt')
        tagger_array = getattr(chain, tagger)
        var_array    = getattr(chain, var)

        max_jets = min(len(chain.jetmult), len(jetpt), len(tagger_array), len(var_array))
        for j in range(max_jets):
            njets = chain.jetmult[j]
            if njets < 2 or njets > 4: continue

            for systVar in SYSTS_PER_KEY[key]:
                wbranch = _weight_name_for_syst(systVar)
                weight = getattr(chain, wbranch, 1.0)
                if weight == 0: continue

                sliceVarVal = jetpt[j]
                varVal0     = var_array[j]
                taggerVal0  = tagger_array[j]

                # slice selection flags
                passSlice_local = []
                for islice, (lo, hi) in enumerate(SLICEBINS[SLICEVAR]):
                    passSlice_local.append(1 if (sliceVarVal > lo and sliceVarVal <= hi) else 0)

                # flavour
                flav = 'other'
                if hasattr(chain, 'flavour') and j < len(chain.flavour):
                    if abs(chain.flavour[j]) == 5: flav = 'b'
                    elif abs(chain.flavour[j]) == 4: flav = 'c'
                if key == 'data': flav = 'data'

                normVarVal = ROOT.TMath.Min(varRange[1], ROOT.TMath.Max(varVal0, varRange[0]))
                normVarValJetBins = normVarVal + (varRange[1] - varRange[0]) * (njets - 2)

                for islice, passed in enumerate(passSlice_local):
                    if not passed: continue

                    # njets == 2 inclusive shape
                    if njets == 2:
                        hkey = f'{flav}_slice{islice}_{systVar}'
                        if hkey in histos: histos[hkey].Fill(normVarVal, weight)

                    # pass0 always exists
                    hkey = f'{flav}_pass0_slice{islice}{systVar}'
                    if hkey in histos: histos[hkey].Fill(normVarVal, weight)

                    # iop index is iop - 1, where iop runs over 2..len(taggerDef)-1
                    for iop in range(2, len(taggerDef) - 1):
                        idx = iop - 1  # 1..N
                        status = 'fail' if taggerVal0 < taggerDef[iop] else 'pass'
                        hkey = f'{flav}_{status}{idx}_slice{islice}{systVar}'
                        if hkey in histos: histos[hkey].Fill(normVarValJetBins, weight)


def _make_base_histo(name, var, varRange):
    h = ROOT.TH1D(name, ';Discriminator;Jets', 30, varRange[0], varRange[0] + 3 * (varRange[1] - varRange[0]))
    h.SetDirectory(0)
    h.Sumw2(0)
    return h

def _process_key_worker(args):
    key, files, tagger, taggerDef, var, varRange = args
    ROOT.gROOT.SetBatch(True)

    # inside prepareTemplates, replace the whole "histos = {} ..." block
    nOPs = len(taggerDef) - 2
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
    base.SetDirectory(0); base.Sumw2(0)

    for flav in ['b', 'c', 'other', 'data']:
        for islice in range(len(SLICEBINS[SLICEVAR])):
            systs_here = [''] if flav == 'data' else SYSTVARS
            # pass0
            for systVar in systs_here:
                hname = f'{flav}_pass0_slice{islice}{systVar}'
                histos[hname] = base.Clone(hname); histos[hname].SetDirectory(0); histos[hname].Sumw2(0)
            # i >= 1
            for i in range(1, nOPs):
                for status in ['pass', 'fail']:
                    for systVar in systs_here:
                        hname = f'{flav}_{status}{i}_slice{islice}{systVar}'
                        histos[hname] = base.Clone(hname); histos[hname].SetDirectory(0); histos[hname].Sumw2(0)

    base.Delete()


    ch = ROOT.TChain('Events')
    for f in files: ch.Add(f)

    _fill_key_chain(ch, key, tagger, taggerDef, var, varRange, histos)

    tmpdir = tempfile.mkdtemp(prefix='templ_worker_')
    out_path = os.path.join(tmpdir, f'{key}.root')
    f = ROOT.TFile(out_path, 'RECREATE'); f.cd()
    for h in histos.values(): h.Write()
    f.Close()
    return out_path

def prepareTemplates(tagger, taggerDef, var, varRange, channelList, inDir, outDir, evtyield_yaml, threads):
    print(f'Preparing template for {tagger} tagger.')
    print(f'Variable to fit is {var}.')
    print(f'Slice variable is {SLICEVAR}.')

    fOut_path = os.path.join(outDir, f'fit_templates_{tagger}.root')
    fOut = ROOT.TFile.Open(fOut_path, 'RECREATE')
    if not fOut or fOut.IsZombie():
        raise RuntimeError(f"Could not create output ROOT file at {fOut_path}")
    fOut.cd()
    print(f"Saving fit templates to {fOut_path}")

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
    for flav in ['b', 'c', 'other', 'data']:
        for islice in range(len(SLICEBINS[SLICEVAR])):
            for systVar in SYSTVARS:
                if flav == 'data' and systVar != '':
                    continue
                hkey = f'{flav}_slice{islice}_{systVar}'
                if hkey not in histos:
                    h = ROOT.TH1D(hkey, ';Discriminator;Jets', 50, varRange[0], varRange[1])
                    h.SetDirectory(0)
                    histos[hkey] = h
                for iop_idx, _thr in enumerate(taggerDef[2:-1], start=1):
                    for status in ['pass', 'fail']:
                        keyname = f'{flav}_{status}{iop_idx}_slice{islice}{systVar}'
                        if keyname not in histos:
                            h = baseHisto.Clone(keyname)
                            h.SetDirectory(0)
                            h.Sumw2(0)
                            histos[keyname] = h
    baseHisto.Delete()

    print(f'inDir: {inDir}')
    files_by_key = _files_by_key(inDir)
    pprint({k: len(v) for k, v in files_by_key.items()})

    total_event_weights = loadEventWeights(evtyield_yaml)
    total_events = {}
    for f in [os.path.basename(x) for xs in files_by_key.values() for x in xs]:
        if 'TTto2L2Nu' in f and 'JESUp' in f:
            total_events['mcjesup'] = total_event_weights['TTto2L2Nu']['systematics']['JESUp']
        elif 'TTto2L2Nu' in f and 'JESDown' in f:
            total_events['mcjesdn'] = total_event_weights['TTto2L2Nu']['systematics']['JESDown']
        elif 'TTto2L2Nu' in f and 'JERUp' in f:
            total_events['mcjerup'] = total_event_weights['TTto2L2Nu']['systematics']['JERUp']
        elif 'TTto2L2Nu' in f and 'JERDown' in f:
            total_events['mcjerdn'] = total_event_weights['TTto2L2Nu']['systematics']['JERDown']
        elif 'TTto2L2Nu' in f and not any(s in f for s in ['JESUp','JESDown','JERUp','JERDown','MT-175p5','MT-171p5','TuneCP5Up','TuneCP5Down','Hdamp-418','Hdamp-158']):
            total_events['mc'] = total_event_weights['TTto2L2Nu']['nominal']
        else:
            total_events['data'] = 1.0
    print("Total nominal events: ->", total_events)

    if files_by_key['data']:
        chain_data = ROOT.TChain('Events')
        for fp in files_by_key['data']:
            print("key data and file", fp)
            chain_data.Add(fp)
        _fill_key_chain(chain_data, 'data', tagger, taggerDef, var, varRange, histos)
        

    tasks = []
    for key, files in files_by_key.items():
        if key == 'data' or not files:
            continue
        tasks.append((key, files, tagger, taggerDef, var, varRange))

    tmp_files = []
    if tasks:
        try:
            if get_start_method(allow_none=True) != 'forkserver':
                set_start_method('forkserver', force=True)
        except RuntimeError:
            pass

        nprocs = threads if threads and threads > 0 else 4
        with Pool(processes=nprocs) as pool:
            tmp_files = pool.map(_process_key_worker, tasks)

    for tmp in tmp_files:
        ftmp = ROOT.TFile.Open(tmp)
        if not ftmp or ftmp.IsZombie():
            print(f"Warning, could not open worker file {tmp}")
            continue
        for name, hmain in histos.items():
            htmp = ftmp.Get(name)
            if htmp:
                hmain.Add(htmp)
        ftmp.Close()
        shutil.rmtree(os.path.dirname(tmp), ignore_errors=True)

    fOut.cd()
    outT.Write()
    for key in histos:
        print('Check histogram %s , integral %s ' % (key, histos[key].Integral()))
        histos[key].Write()
    fOut.Close()

def runSFFits(input_file, var, tagger, taggerDef, lumi, outDir):
    flavourGroups = [['b'], ['c', 'other']]
    ttFracFitter = ROOT.TTbarFracFitter()

    print('input_file: ', input_file)
    fIn = ROOT.TFile.Open(input_file)
    if not fIn or fIn.IsZombie():
        raise RuntimeError(f"Could not open input file {input_file}")

    effMeasurements, effExpected, sfMeasurements, systUncs, effUncs = {}, {}, {}, {}, {}

    for iop_idx, _thr in enumerate(taggerDef[2:-1], start=1):
        for islice in range(len(SLICEBINS[SLICEVAR])):
            baseNameNominal = f'{iop_idx}_slice{islice}'

            data = {}
            for status in ['pass', 'fail']:
                dataname = f'data_{status}{baseNameNominal}'
                print(dataname)
                obj = fIn.Get(dataname)
                if not obj:
                    keys = [k.GetName() for k in fIn.GetListOfKeys()]
                    raise KeyError(f"Missing histogram '{dataname}' in {input_file}. Example keys: {keys[:20]}")
                data[status] = obj.Clone()
                data[status].SetDirectory(0)
                data[status].SetTitle('data')

            pseudoData = {}

            for syst in SYSTVARS:
                print(f"running for systematic {syst}")
                baseName = baseNameNominal + syst

                mc = {'pass': ROOT.TObjArray(), 'fail': ROOT.TObjArray()}

                for flavGroup in flavourGroups:
                    title = '+'.join(flavGroup)
                    name  = f'{title}_{baseName}'

                    flavTemplates = {}
                    for status in mc:
                        for flav in flavGroup:
                            hname = f'{flav}_{status}{baseName}'
                            ihisto = fIn.Get(hname)
                            if not ihisto:
                                keys = [k.GetName() for k in fIn.GetListOfKeys()]
                                raise KeyError(f"Missing histogram '{hname}' in {input_file}. Example keys: {keys[:20]}")
                            ihisto = ihisto.Clone(f'{hname}_work')
                            ihisto.SetDirectory(0)
                            ihisto.Scale(lumi)

                            hnomname = f'{flav}_{status}{baseNameNominal}'
                            inomhisto = fIn.Get(hnomname)
                            if not inomhisto:
                                keys = [k.GetName() for k in fIn.GetListOfKeys()]
                                raise KeyError(f"Missing nominal histogram '{hnomname}' in {input_file}. Example keys: {keys[:20]}")

                            nom_int = inomhisto.Integral()
                            var_int = ihisto.Integral()
                            if nom_int == 0:
                                print('Warning: Nominal template histogram', hnomname, 'has integral = 0')
                            if var_int == 0:
                                print('Warning: Systematic template histogram', hname, 'has integral = 0')
                            if nom_int != 0 and var_int != 0:
                                ihisto.Scale(nom_int / var_int)

                            if status not in flavTemplates:
                                tmp = ihisto.Clone(name)
                                tmp.SetDirectory(0)
                                tmp.SetTitle(title)
                                flavTemplates[status] = tmp
                            else:
                                flavTemplates[status].Add(ihisto)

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
                    res = ttFracFitter.fit(mc['pass'], data['pass'], mc['fail'], data['fail'], Tagger, 0, iop_idx, islice, 0, saveResultIn, lumi/1000.)
                    sfMeasurements[iop_idx][islice] = (res.sf, res.sfUnc)
                    effMeasurements[iop_idx][islice] = (res.eff, res.effUnc)
                    effExpected[iop_idx][islice] = (res.effExp, res.effExpUnc)
                    res = ttFracFitter.fit(mc['pass'], data['pass'], mc['fail'], data['fail'], Tagger, 0, iop_idx, islice, 1)
                    systUncs[iop_idx][islice]['closureup'] = res.sf - sfMeasurements[iop_idx][islice][0]
                    effUncs[iop_idx][islice]['closureup']  = res.eff - effMeasurements[iop_idx][islice][0]
                    systUncs[iop_idx][islice]['mistagup']  = res.sf - sfMeasurements[iop_idx][islice][0]
                    effUncs[iop_idx][islice]['mistagup']   = res.eff - effMeasurements[iop_idx][islice][0]
                    res = ttFracFitter.fit(mc['pass'], data['pass'], mc['fail'], data['fail'], Tagger, 0, iop_idx, islice, 2)
                    systUncs[iop_idx][islice]['mistagdn']  = res.sf - sfMeasurements[iop_idx][islice][0]
                    effUncs[iop_idx][islice]['mistagdn']   = res.eff - effMeasurements[iop_idx][islice][0]
                    systUncs[iop_idx][islice]['closuredn'] = res.sf - sfMeasurements[iop_idx][islice][0]
                    effUncs[iop_idx][islice]['closuredn']  = res.eff - effMeasurements[iop_idx][islice][0]
                else:
                    res = ttFracFitter.fit(mc['pass'], data['pass'], mc['fail'], data['fail'], Tagger, 0, iop_idx, islice, 0)
                    systUncs[iop_idx][islice][syst] = res.sf - sfMeasurements[iop_idx][islice][0]
                    effUncs[iop_idx][islice][syst]  = res.eff - effMeasurements[iop_idx][islice][0]
                    print("syst", syst)
                    print("res.sf", res.sf)
                    print("sfMeasurements[iop_idx][islice][0]", sfMeasurements[iop_idx][islice][0])

    fIn.Close()

    cache = f'{outDir}/{var}_{tagger}_fits.pck'
    with open(cache, 'wb') as cachefile:
        fitInfo = {'var': var, 'tagger': tagger, 'taggerDef': taggerDef, 'slicevar': SLICEVAR, 'slicebins': SLICEBINS[SLICEVAR]}
        print('fitInfo: ')
        print(fitInfo)
        pickle.dump(fitInfo, cachefile, pickle.HIGHEST_PROTOCOL)
        pickle.dump(effExpected, cachefile, pickle.HIGHEST_PROTOCOL)
        pickle.dump(effMeasurements, cachefile, pickle.HIGHEST_PROTOCOL)
        pickle.dump(sfMeasurements, cachefile, pickle.HIGHEST_PROTOCOL)
        print("systUncs: ", systUncs)
        pickle.dump(systUncs, cachefile, pickle.HIGHEST_PROTOCOL)
        print("effUncs: ", effUncs)
        pickle.dump(effUncs, cachefile, pickle.HIGHEST_PROTOCOL)
    print('Fit results have been stored in %s' % cache)

def main():
    ROOT.gStyle.SetOptStat(0)
    ROOT.gStyle.SetOptTitle(0)
    ROOT.gROOT.SetBatch(True)
    ROOT.PyConfig.IgnoreCommandLineOptions = False

    parser = argparse.ArgumentParser(description="Process tagging analysis options.")
    parser.add_argument('-t', '--taggers', help='json with list of taggers', default="scripts/taggers_Summer22.json", type=str)
    parser.add_argument('-i', '--inDir', help='input directory with files', required=True, type=str)
    parser.add_argument('-v', '--var', help='templated variable', default='kindisc', type=str)
    parser.add_argument('-s', '--sliceVar', help='slicing variable', default='jetpt', type=str)
    parser.add_argument('--recycleTemplates', help='recycleTemplates', action='store_true')
    parser.add_argument('-n', '--njobs', help='# jobs to run in parallel', default=0, type=int)
    parser.add_argument('-l', '--lumi', help='integrated luminosity', default=7900, type=float)
    parser.add_argument('-o', '--outDir', help='output directory', default='fit_results', type=str)
    parser.add_argument('--channels', help='channels to use', default='-143', type=str)
    parser.add_argument("--evtyield_yaml", type=str, required=True, help="Path to event yield YAML file.")
    parser.add_argument('--threads', type=int, default=4, help='Number of parallel worker processes, default 4.')
    opt = parser.parse_args()

    global SLICEVAR
    SLICEVAR = opt.sliceVar

    with open(opt.taggers, 'r') as taggersFile:
        taggersList = json.load(taggersFile).items()

    os.makedirs(opt.outDir, exist_ok=True)

    print('Preparing to run fits:')
    script_dir = Path(__file__).resolve().parent
    fit_tools_path = str(script_dir / 'TTbarSFbFitTools.cc')
    fit_tools_lib = str(script_dir / 'libTTbarSFbFitTools.so')
    if not os.path.exists(fit_tools_lib):
        ROOT.gSystem.CompileMacro(fit_tools_path, "fk", str(script_dir / "libTTbarSFbFitTools"))
    ROOT.gSystem.Load(fit_tools_lib)

    channelList = [int(k) for k in opt.channels.split(',')]

    for var, varMin, varMax in VARSTOFIT:
        for tagger, taggerDef in taggersList:
            print(var, tagger, taggerDef)
            varRange = (varMin, varMax)

            template_file = os.path.join(opt.outDir, f'fit_templates_{tagger}.root')
            create_templates = True
            if opt.recycleTemplates and os.path.exists(template_file):
                print(f"Using existing template file: {template_file}")
                create_templates = False

            if create_templates:
                print(f"Creating templates for {tagger} tagger.")
                if os.path.exists(template_file):
                    os.remove(template_file)
                prepareTemplates(
                    tagger=tagger,
                    taggerDef=taggerDef,
                    var=var,
                    varRange=varRange,
                    channelList=channelList,
                    inDir=opt.inDir,
                    outDir=opt.outDir,
                    evtyield_yaml=opt.evtyield_yaml,
                    threads=opt.threads
                )


            f = ROOT.TFile.Open(template_file)
            for k in ['data_pass1_slice0', 'data_fail1_slice0', 'b_pass1_slice0', 'b_fail1_slice0',
                    'b_slice0_pileupup', 'b_pass0_slice0pileupup']:
                h = f.Get(k)
                print(k, '->', h.Integral() if h else 'MISSING')
            f.Close()

            runSFFits(template_file, var, tagger, taggerDef, opt.lumi, opt.outDir)

if __name__ == "__main__":
    sys.exit(main())
