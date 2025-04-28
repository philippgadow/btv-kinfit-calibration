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
SYSTVARS   = ['']

def checkTemplate(h,minVal=1e-5):
    for xbin in range(1,h.GetNbinsX()+1):
        y=h.GetBinContent(xbin)
        if y<=0: h.SetBinContent(xbin,minVal)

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

    for var,_,_ in VARSTOFIT:
        for tagger,taggerDef in taggersList:
            print(var, tagger, taggerDef)
            template_file = "fit_templates.root"
            runSFFits(template_file, var,tagger,taggerDef,opt.lumi,opt.outDir)

if __name__ == "__main__":
    sys.exit(main())
