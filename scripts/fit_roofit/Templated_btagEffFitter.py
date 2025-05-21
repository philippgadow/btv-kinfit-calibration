import argparse
import os,sys
import json
#import commands
import ROOT
import pickle
from array import array
from pprint import pprint
from rich.progress import Progress
from pathlib import Path

# Initial definitions
# fit variable (VARSTOFIT) and definitions of binning (SLICE...)
VARSTOFIT  = [('kindisc',-1,1)]
SLICEBINS  = {
    'jetpt': [(30,50),(50,70),(70,100),(100,140),(140,200),(200,300),(300,600)],
    #'jeteta': [(-2.4,-1.1),(-1.1,1.1),(1.1,2.4)],
    #'npv': [(0,7),(7,13),(13,16),(16,30)],
    }
SLICEVARTITLES={
    'jetpt':'Jet pT [GeV]',
    #'jeteta':'Pseudo-rapidity',
    #'npv':'Primary vertex multiplicity'
}
SLICEVAR   = 'jetpt'

# Systematic uncertainties to consider
# SYSTVARS   = ['','jesup','jesdn','jerup','jerdn','pileupup','pileupdn','massup','massdn','tuneup','tunedn','hdampup','hdampdn','seldn','selup','muIsodn','muIsoup','elRecodn','elRecoup','qcdscaledn','qcdscaleup','isrDefdn','isrDefup','fsrDefdn','fsrDefup']
SYSTVARS   = ['']

def checkTemplate(h,minVal=1e-5):
    for xbin in range(1,h.GetNbinsX()+1):
        y=h.GetBinContent(xbin)
        if y<=0: h.SetBinContent(xbin,minVal)


def prepareTemplates(tagger,taggerDef,var,varRange,channelList,inDir,outDir,TT_syst):

    print(f'Preparing template for {tagger} tagger.')
    print(f'Variable to fit is {var}.')
    print(f'Slice variable is {SLICEVAR}.')

    nOPs=len(taggerDef)-2

    #prepare output file
    fOut = ROOT.TFile.Open("fit_templates.root", 'RECREATE')

    #prepare tree with discriminator to unfold
    outT=ROOT.TTree( 'discdata', 'discdata')
    outT.SetDirectory(fOut)
    varVal = array( 'f', [ 0. ] )
    outT.Branch( 'var', varVal, 'var/F' )
    taggerVal = array( 'f', [ 0. ] )
    outT.Branch( 'tagger',taggerVal, 'taggerVal/F' )
    passSlice = array( 'i',len(SLICEBINS[SLICEVAR])*[ 0 ] )
    outT.Branch( 'slice', passSlice, 'slice[%d]/I'%len(SLICEBINS[SLICEVAR]) )

    #prepare templates
    histos={}
    baseHisto=ROOT.TH1F(var,';Discriminator;Jets',10*3,varRange[0],varRange[0]+3*(varRange[1]-varRange[0]))
    for flav in ['b','c','other','data']:
        for i in range(0,nOPs):
            for islice in range(0,len(SLICEBINS[SLICEVAR])):
                for systVar in SYSTVARS:
                    if flav=='data' and len(systVar)>0 : continue
                    #if TT_syst != 'nominal' and len(systVar)>0 : continue
                    if i==0:
                        hkey='%s_slice%d_%s'%(flav,islice,systVar)
                        histos[hkey]=ROOT.TH1F(hkey,';Discriminator;Jets',50,varRange[0],varRange[1])
                    for status in ['pass','fail']:
                        key='%s_%s%d_slice%d%s' % (flav, status, i, islice,systVar)
                        if i==0 and status=='fail': continue
                        histos[key]=baseHisto.Clone(key)
                        histos[key].SetDirectory(0)
                        histos[key].Sumw2(0)
    baseHisto.Delete()

    # Add files to the corresponding chains
    # If running on TT systematic variation we can simply ensure the TT samples are taken from the alternative directory
    files = []
    syst_TT_inDir=''
    print(f'inDir: {inDir}')
    if TT_syst != 'nominal':
        # take the TT samples from the alternative directory
        files = [ f for f in os.listdir(syst_TT_inDir) if '.root' in f ]
        # add the rest of the files from the nominal directory
        files = files + [f_b for f_b in os.listdir(inDir) if '.root' in f_b and 'TTJets' not in f_b]
    else:
        # take all the nominal samples
        files = [ f for f in os.listdir(inDir) if '.root' in f ]
    pprint(files)

    # set up chains
    chains = {
        'mc': ROOT.TChain('Events'),
        # 'mcjesup': ROOT.TChain('Events'),
        # 'mcjesdn': ROOT.TChain('Events'),
        # 'mcjerup': ROOT.TChain('Events'),
        # 'mcjerdn': ROOT.TChain('Events'),
        'data': ROOT.TChain('Events'),
        # 'mcmassup': ROOT.TChain('Events'),
        # 'mcmassdn': ROOT.TChain('Events'),
        # 'mctuneup': ROOT.TChain('Events'),
        # 'mctunedn': ROOT.TChain('Events'),
        # 'mchdampup': ROOT.TChain('Events'),
        # 'mchdampdn': ROOT.TChain('Events')
    }

    # total_events = 1
    total_events = {}
    jesup_str = 'JESUp'
    jesdn_str = 'JESDown'
    jerup_str = 'JERUp'
    jerdn_str = 'JERDown'
    massup_str = 'MT-175p5'
    massdn_str = 'MT-171p5'
    tuneup_str = 'TuneCP5Up'
    tunedn_str = 'TuneCP5Down'
    hdampup_str = 'Hdamp-418'
    hdampdn_str = 'Hdamp-158'

    for f in files:
        if ('TTto2L2Nu' in f and jesup_str in f):
            nom_file_name = ROOT.TFile("%s"%(inDir+'/'+f))
            print ("file_name", nom_file_name)
            h_total_events = nom_file_name.Get("Events")
            total_events['mcjesup'] = 1 # h_total_events.GetBinContent(1)
            nom_file_name.Close()
        elif ('TTto2L2Nu' in f and jesdn_str in f):
            nom_file_name = ROOT.TFile("%s"%(inDir+'/'+f))
            print ("file_name", nom_file_name)
            h_total_events = nom_file_name.Get("Events")
            total_events['mcjesdn'] = 1 # h_total_events.GetBinContent(1)
            nom_file_name.Close()
        elif ('TTto2L2Nu' in f and jerup_str in f):
            nom_file_name = ROOT.TFile("%s"%(inDir+'/'+f))
            print ("file_name", nom_file_name)
            h_total_events = nom_file_name.Get("Events")
            total_events['mcjerup'] = 1 # h_total_events.GetBinContent(1)
            nom_file_name.Close()
        elif ('TTto2L2Nu' in f and jerdn_str in f):
            nom_file_name = ROOT.TFile("%s"%(inDir+'/'+f))
            print ("file_name", nom_file_name)
            h_total_events = nom_file_name.Get("Events")
            total_events['mcjerdn'] = 1 # h_total_events.GetBinContent(1)
            nom_file_name.Close()
        elif ('TTto2L2Nu' in f and not jesup_str in f and not jesdn_str in f and not jerup_str in f and not jerdn_str in f and not massup_str in f and not massdn_str in f and not tuneup_str in f and not tunedn_str in f and not hdampup_str in f and not hdampdn_str in f):
            nom_file_name = ROOT.TFile("%s"%(inDir+'/'+f))
            print ("nom_file_name", nom_file_name)
            h_total_events = nom_file_name.Get("Events")
            total_events['mc'] = 1 # h_total_events.GetBinContent(1)
            nom_file_name.Close()
        else:
            total_events['data'] = 1.0

    print ("Total nominal events: ->", total_events)
    fOut.cd()

    for f in files:
        if ('TTto2L2Nu' in f and jesup_str in f):
            key = 'mcjesup'
        elif ('TTto2L2Nu' in f and jesdn_str in f):
            key = 'mcjesdn'
        elif ('TTto2L2Nu' in f and jerup_str in f):
            key = 'mcjerup'
        elif ('TTto2L2Nu' in f and jerdn_str in f):
            key = 'mcjerdn'
        elif ('TTto2L2Nu' in f and massup_str in f):
            key = 'mcmassup'
        elif ('TTto2L2Nu' in f and massdn_str in f):
            key = 'mcmassdn'
        elif ('TTto2L2Nu' in f and tuneup_str in f):
            key = 'mctuneup'
        elif ('TTto2L2Nu' in f and tunedn_str in f):
            key = 'mctunedn'
        elif ('TTto2L2Nu' in f and hdampup_str in f):
            key = 'mchdampup'
        elif ('TTto2L2Nu' in f and hdampdn_str in f):
            key = 'mchdampdn'
        elif ('TTto2L2Nu' in f and not jesup_str in f and not jesdn_str in f and not jerup_str in f and not jerdn_str in f and not massup_str in f and not massdn_str in f and not tuneup_str in f and not tunedn_str in f and not hdampup_str in f and not hdampdn_str in f):
            key = 'mc'
        else:
            key = 'data'

        if TT_syst != 'nominal' and 'MC13TeV_TTJets' in f:
            dir_file_name = syst_TT_inDir+'/'+f
            chains[key].Add(dir_file_name)
        else:
            dir_file_name=inDir+'/'+f
            print ("key", key, "and file", dir_file_name)
            chains[key].Add(dir_file_name)

    # Fill histos
    for key in chains:
        nentries = chains[key].GetEntries()
        print(f'Starting with {key} containing {nentries} entries')
        
        with Progress() as progress:
            task = progress.add_task(f"Processing {key}", total=nentries)
            
            for i in range(nentries):
                progress.update(task, advance=1)

                # Get entry from TChain/TTree = kinTree_ = TTree w. entry per jet
                chains[key].GetEntry(i)

                # Safety check: skip events with no jets
                if len(chains[key].jetmult) == 0:
                    continue

                n_jets_in_event = len(chains[key].jetmult)

                # Loop over jets
                for j in range(n_jets_in_event):
                    njets = chains[key].jetmult[j]
                    if njets < 2 or njets > 4:
                        continue

                
                    weight      = chains[key].weight

                    # No need to proceed if event is not selected
                    if weight==0: continue

                    # Variable to slice on
                    sliceVarVal  = getattr(chains[key],SLICEVAR)
                    # variable to be fit

                    varVal[0]    = getattr(chains[key],var)[j]
                    # print ("varVal[0]", varVal[0])

                    # print 'var: %s , tagger: %s' % (var,tagger)

                    # Tagger to apply
                    # print "tagger: ", tagger
                    # print "att of chains[key]", dir(chains[key])
                    taggerVal[0] = getattr(chains[key],tagger)[j]

                    #determine categories
                    #print "taggerVal[0] ",taggerVal[0]
                    # print 'sliceVarVal: ', sliceVarVal
                    for islice in range(0,len(SLICEBINS[SLICEVAR])):
                        passSlice[islice]=0
                        if sliceVarVal[j]<=SLICEBINS[SLICEVAR][islice][0] or sliceVarVal[j]>SLICEBINS[SLICEVAR][islice][1] : continue
                        #print 'passed %s < jet pt < %s' % (SLICEBINS[SLICEVAR][islice][0], SLICEBINS[SLICEVAR][islice][1])
                        passSlice[islice]=1

                    # print 'passSlice: ', passSlice
                    #assign flavour
                    flav='other'
                    if abs(chains[key].flavour[j])==5: flav='b'
                    if abs(chains[key].flavour[j])==4: flav='c'
                    if key=='data' : flav='data'

                    # Fill the histos
                    normVarVal = ROOT.TMath.Min( varRange[1],ROOT.TMath.Max(varVal[0],varRange[0]) )
                    normVarValJetBins = normVarVal+ (varRange[1]-varRange[0])*(njets-2)
                    for islice in range(0,len(passSlice)):
                        if passSlice[islice]==0 : continue
                        #print 'njets = ', njets
                        if njets==2:
                            hkey='%s_slice%d_%s'%(flav,islice,systVar)
                            #print 'Filling njets==2 %s with normVarVal %s ' % (hkey,normVarVal)
                            histos[hkey].Fill(normVarVal,weight)

                        hkey='%s_pass0_slice%d%s'%(flav,islice,systVar)
                        # print 'Filling %s with normVarVal %s ' % (hkey,normVarVal) #gkole: 04/12/2023
                        histos[hkey].Fill(normVarVal,weight)

                        # Check to see if jet passed/failed the btag cut and fill appropriate histogram.
                        for iop in range(2,len(taggerDef)-1):
                            status='fail' if taggerVal[0] < taggerDef[iop] else 'pass'
                            hkey='%s_%s%d_slice%d%s'%(flav,status,iop-1,islice,systVar)
                            # print 'Check if jet passed/failed btag cut: taggerVal[0] = %s , taggerDef[iop] = %s' % (taggerVal[0], taggerDef[iop])
                            # print 'Filling %s with normVarValJetBins %s ' % (hkey,normVarValJetBins)
                            histos[hkey].Fill(normVarValJetBins,weight)

                    #fill histo for data
                    if key=='data' : outT.Fill()

    #save templates to file
    outT.Write()
    for key in histos :
        print ('Check histogram %s , integral %s ' % (key, histos[key].Integral()))
        histos[key].Write()
    fOut.Close()



"""
run the fits
"""
def runSFFits(input_file, var,tagger,taggerDef,lumi,outDir):

    flavourGroups=[ ['b'], ['c','other'] ]

    #customized fraction fitter tool
    ttFracFitter=ROOT.TTbarFracFitter()

    #input file
    # input_file = '%s/%s_templates/%s.root' % (outDir, var, tagger)
    print ('input_file: ',input_file)
    fIn=ROOT.TFile.Open(input_file)

    effMeasurements,effExpected,sfMeasurements,systUncs,effUncs={},{},{},{},{}
    nOPs=len(taggerDef)-2

    for iop in range(1,nOPs):
        for islice in range(0,len(SLICEBINS[SLICEVAR])):
            totalExp=0
            baseNameNominal = '%d_slice%d' % (iop,islice)

            # get data
            data={}
            for status in ['pass','fail']:
                dataname = 'data_%s%s'%(status,baseNameNominal)
                print(dataname)
                data[status]=fIn.Get(dataname).Clone()
                data[status].SetDirectory(0)
                data[status].SetTitle('data')

            #pseudo-data (to be constructed below from the nominal variation)
            pseudoData={}

            # iterate over the systematic variations
            for syst in SYSTVARS:
                print(f"running for systematic {syst}")
                #build flavour templates
                baseName = baseNameNominal+syst

                mc={'pass':ROOT.TObjArray(),
                    'fail':ROOT.TObjArray()}

                for flavGroup in flavourGroups:
                    title='+'.join(flavGroup)
                    name='%s_%s'%(title,baseName)

                    #build combined template
                    flavTemplates={}
                    for status in mc:
                        for flav in flavGroup:
                            hname='%s_%s%s'%(flav,status,baseName)
                            ihisto=fIn.Get(hname)
                            ihisto.Scale(lumi)

                            #only interested in shape variations
                            hnomname='%s_%s%s'%(flav,status,baseNameNominal)
                            inomhisto=fIn.Get(hnomname)
                            if inomhisto.Integral() == 0:
                                print ('Warning: Nominal template histogram ', hnomname, ' has integral = ', inomhisto.Integral())
                            if ihisto.Integral() == 0:
                                print ('Warning: Systematic template histogram ', hname, ' has integral = ', ihisto.Integral())
                            if inomhisto.Integral() != 0 and ihisto.Integral() != 0:
                                ihisto.Scale(inomhisto.Integral()/ihisto.Integral())

                            if not status in flavTemplates:
                                flavTemplates[status]=ihisto.Clone(name)
                                flavTemplates[status].SetDirectory(0)
                                flavTemplates[status].SetTitle(title)
                            else:
                                flavTemplates[status].Add( ihisto )

                    #check for empty bins and add to templates
                    for status in flavTemplates:
                        checkTemplate(flavTemplates[status])
                        mc[status].Add(flavTemplates[status])

                        #add also to pseudo-data
                        if syst=='':
                            if not status in pseudoData:
                                pseudoData[status]=flavTemplates[status].Clone( name.replace(title,'total exp.') )
                                pseudoData[status].SetDirectory(0)
                            else:
                                pseudoData[status].Add(flavTemplates[status])

                #fit
                if not iop in effMeasurements:
                    effMeasurements[iop]={}
                    sfMeasurements[iop]={}
                    effExpected[iop]={}
                    systUncs[iop]={}
                    effUncs[iop]={}

                if not islice in systUncs[iop]: systUncs[iop][islice]={}
                if not islice in effUncs[iop]: effUncs[iop][islice]={}

                Tagger = ROOT.TString('%s'%(tagger))
                saveResultIn = ROOT.TString('%s/%s_templates/%s_%s'%(outDir,var,tagger,baseName) if syst=='' else '')
                # Always fill nominal first and save results of fit in sfMeasurements(effMeasurements) etc.
                if len(syst)==0:
                    # Nominal variation
                    print(mc['pass'])
                    print(data['pass'])
                    print(mc['fail'])
                    print(data['fail'])
                    print(Tagger)
                    res=ttFracFitter.fit(mc['pass'],data['pass'],mc['fail'],data['fail'],Tagger,0,iop,islice,0,saveResultIn,lumi/1000.)
                    sfMeasurements[iop][islice]=(res.sf,res.sfUnc)
                    effMeasurements[iop][islice]=(res.eff,res.effUnc)
                    effExpected[iop][islice]=(res.effExp,res.effExpUnc)
                    # Up variation
                    res=ttFracFitter.fit(mc['pass'],data['pass'],mc['fail'],data['fail'],Tagger,0,iop,islice,1)
                    systUncs[iop][islice]['closureup']=res.sf-sfMeasurements[iop][islice][0] #gkole it was commented out
                    effUncs[iop][islice]['closureup']=res.eff-effMeasurements[iop][islice][0] #gkole it was commented out
                    systUncs[iop][islice]['mistagup']=res.sf-sfMeasurements[iop][islice][0]
                    effUncs[iop][islice]['mistagup']=res.eff-effMeasurements[iop][islice][0]
                    # Down variation
                    res=ttFracFitter.fit(mc['pass'],data['pass'],mc['fail'],data['fail'],Tagger,0,iop,islice,2)
                    systUncs[iop][islice]['mistagdn']=res.sf-sfMeasurements[iop][islice][0] #gkole it was commented out
                    effUncs[iop][islice]['mistagdn']=res.eff-effMeasurements[iop][islice][0] #gkole it was commented out
                    systUncs[iop][islice]['closuredn']=res.sf-sfMeasurements[iop][islice][0]
                    effUncs[iop][islice]['closuredn']=res.eff-effMeasurements[iop][islice][0]
                else:# After nominal, compare with fits using systematic templates to obtain uncertainties.
                    #saveResultIn=ROOT.TString('%s/%s_templates/%s_%s_%s'%(outDir,var,tagger,baseName,syst))
                    #res=ttFracFitter.fit(mc['pass'],pseudoData['pass'],mc['fail'],pseudoData['fail'],0,saveResultIn,lumi/1000.)
                    #systUncs[iop][islice][syst]=res.sf-1.0
                    res=ttFracFitter.fit(mc['pass'],data['pass'],mc['fail'],data['fail'],Tagger,0,iop,islice,0)
                    systUncs[iop][islice][syst]=res.sf-sfMeasurements[iop][islice][0]
                    print ("syst", syst)
                    print ("res.sf", res.sf)
                    print ("sfMeasurements[iop][islice][0]", sfMeasurements[iop][islice][0])
                    effUncs[iop][islice][syst]=res.eff-effMeasurements[iop][islice][0]

    #all fits done
    fIn.Close()

    #dump to pickle
    cache =  f'{outDir}/{var}_{tagger}_fits.pck'
    cachefile = open(cache,'wb')
    fitInfo={'var':var,'tagger':tagger,'taggerDef':taggerDef,'slicevar':SLICEVAR,'slicebins':SLICEBINS[SLICEVAR]}
    print ('fitInfo: ')
    print (fitInfo)
    pickle.dump(fitInfo, cachefile,pickle.HIGHEST_PROTOCOL)
    pickle.dump(effExpected, cachefile, pickle.HIGHEST_PROTOCOL)
    pickle.dump(effMeasurements, cachefile, pickle.HIGHEST_PROTOCOL)
    pickle.dump(sfMeasurements, cachefile, pickle.HIGHEST_PROTOCOL)
    print ("systUncs: ", systUncs)
    pickle.dump(systUncs, cachefile, pickle.HIGHEST_PROTOCOL)
    print ("effUncs: ", effUncs)
    pickle.dump(effUncs, cachefile, pickle.HIGHEST_PROTOCOL)
    cachefile.close()
    print ('Fit results have been stored in %s'%cache)


def main():
    # force root to shut up
    ROOT.gStyle.SetOptStat(0)
    ROOT.gStyle.SetOptTitle(0)
    ROOT.gROOT.SetBatch(True)
    ROOT.PyConfig.IgnoreCommandLineOptions = False

    parser = argparse.ArgumentParser(description="Process tagging analysis options.")
    parser.add_argument('-t', '--taggers', help='json with list of taggers', default="scripts/taggers_Summer22.json", type=str)
    parser.add_argument('-i', '--inDir', help='input directory with files', default=None, type=str)
    parser.add_argument('-v', '--var', help='templated variable', default='kindisc', type=str)
    parser.add_argument('-s', '--sliceVar', help='slicing variable', default='jetpt', type=str)
    parser.add_argument('--recycleTemplates', help='recycleTemplates', action='store_true')
    parser.add_argument('-n', '--njobs', help='# jobs to run in parallel', default=0, type=int)
    parser.add_argument('-l', '--lumi', help='integrated luminosity', default=7900, type=float)
    parser.add_argument('-o', '--outDir', help='output directory', default='fit_results', type=str)
    parser.add_argument('--channels', help='channels to use', default='-143', type=str)
    parser.add_argument('--TT_syst', help='TT systematic variation', default='nominal', type=str)
    opt = parser.parse_args()

    #update slicing variable
    global SLICEVAR
    SLICEVAR=opt.sliceVar
    TT_syst=opt.TT_syst

    #read list of taggers
    taggersFile = open(opt.taggers,'r')
    taggersList=json.load(taggersFile).items()
    taggersFile.close()

    os.mkdir(f"{opt.outDir}")

    # run the fits
    print ('Preparing to run fits:')
    script_dir = Path(__file__).resolve().parent
    fit_tools_path = str(script_dir / 'TTbarSFbFitTools.cc')
    fit_tools_lib = str(script_dir / 'libTTbarSFbFitTools.so')
    if not os.path.exists(fit_tools_lib):
        ROOT.gSystem.CompileMacro(fit_tools_path, "fk", str(script_dir/"libTTbarSFbFitTools"))
    ROOT.gSystem.Load(fit_tools_lib)

    #channels to filter
    channelList=[ int(k) for k in opt.channels.split(',') ]

    for var,varMin,varMax in VARSTOFIT:
        for tagger,taggerDef in taggersList:
            print(var, tagger, taggerDef)
            template_file = "fit_templates.root"

            varRange = (varMin,varMax)

            # create templates
            prepareTemplates(
                tagger=tagger,
                taggerDef=taggerDef,
                var=var,
                varRange=varRange,
                channelList=channelList,
                inDir=opt.inDir,
                outDir=opt.outDir,
                TT_syst=TT_syst)

            # run fit
            runSFFits(template_file, var,tagger,taggerDef,opt.lumi,opt.outDir)

if __name__ == "__main__":
    sys.exit(main())
