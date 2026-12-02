import optparse
import os,sys
import pickle
import math
import getpass,socket
import ROOT
from sfb_template_lib import SLICEVARTITLES, _n_ops


SUMMARYCTR=0
COLORS=[1,ROOT.kAzure+9,ROOT.kGreen-5,ROOT.kOrange-1] #,ROOT.kMagenta+2]
MARKERS=[20,24,22,25]

# working point index -> short tag / long label used across tables, calibration and plots
OP_TAGS={1:'L', 2:'M', 3:'T', 4:'XT', 5:'XXT'}
OP_LABELS={1:'Loose', 2:'Medium', 3:'Tight', 4:'VeryTight', 5:'SuperTight'}


def getUpDn(uncDict, syst):
    """Return (up, dn) deviations for a systematic, filling a missing side from the
    other. Returns None if both are absent."""
    up = uncDict.get(syst+'up', None)
    dn = uncDict.get(syst+'dn', None)
    if up is None and dn is None:
        return None
    if up is None:
        up = dn
    if dn is None:
        dn = up
    return up, dn

def escape_latex(text):
    """Escape special LaTeX characters for safe use in text mode."""
    text = str(text)
    # Escape backslash first (must be done before other replacements)
    text = text.replace('\\', '\\textbackslash{}')
    # Escape other special characters
    text = text.replace('_', '\\_')
    text = text.replace('^', '\\^{}')
    text = text.replace('{', '\\{')
    text = text.replace('}', '\\}')
    text = text.replace('$', '\\$')
    text = text.replace('&', '\\&')
    text = text.replace('%', '\\%')
    text = text.replace('#', '\\#')
    text = text.replace('~', '\\textasciitilde{}')
    return text

"""
Parse pickle file
"""
def buildSFbSummary(inF,title,outDir):

    global SUMMARYCTR
    SUMMARYCTR+=1

    #read results from the pickle file
    cachefile = open(inF,'rb')
    fitInfo=pickle.load(cachefile)
    effExpected=pickle.load(cachefile)
    effObserved=pickle.load(cachefile)
    sfbMeasurement=pickle.load(cachefile)
    systUncs=pickle.load(cachefile)
    effsystUncs=pickle.load(cachefile)
    cachefile.close()

    taggerDef=fitInfo['taggerDef']
    taggerName=fitInfo['tagger']
    nOPs=_n_ops(taggerDef)

    # see https://twiki.cern.ch/twiki/bin/viewauth/CMS/BTagCalibration#Example_code_in_Python
    sliceVarName=fitInfo['slicevar']
    btvCalib = ROOT.BTagCalibration (title)

    # btvCalib = ROOT.BTagCalibration(title) if sliceVarName=='jetpt' else None


    #prepare graphs
    summaryGrs={}
    for summaryType in ['eff','sfb']:
        for uncType in ['stat','total']:
            for iop in range(1,nOPs):
                if not iop in summaryGrs: summaryGrs[iop]={}
                key=(summaryType,uncType)
                summaryGrs[iop][key]=ROOT.TGraphErrors()
                summaryGrs[iop][key].SetName('%s_pass%d_%s_%s_%d'%(taggerName,iop,summaryType,uncType,SUMMARYCTR))
                summaryGrs[iop][key].SetTitle(title)
                #print 'COLORS[(SUMMARYCTR-1)%4]: ', COLORS[(SUMMARYCTR-1)%4]
                summaryGrs[iop][key].SetMarkerColor(COLORS[(SUMMARYCTR-1)%4])
                summaryGrs[iop][key].SetLineColor(COLORS[(SUMMARYCTR-1)%4])
                if uncType=='total':
                    summaryGrs[iop][key].SetFillColor(COLORS[(SUMMARYCTR-1)%4])
                    summaryGrs[iop][key].SetFillStyle(3001+SUMMARYCTR%4)
                    summaryGrs[iop][key].SetMarkerStyle(1)
                else:
                    summaryGrs[iop][key].SetFillColor(0)
                    summaryGrs[iop][key].SetFillStyle(0)
                    summaryGrs[iop][key].SetLineWidth(2)
                    summaryGrs[iop][key].SetMarkerSize(0.6)
                    summaryGrs[iop][key].SetMarkerStyle(MARKERS[(SUMMARYCTR-1)%4])


    #iterate over the results
    table=[]
    fitPlotsPerWP={}  # keyed by iop -> list of (caption, path) tuples
    for islice in effExpected[1]:
        tablePerOp={}
        print ('Fit information: ' , fitInfo)
        sliceVarMin, sliceVarMax = fitInfo['slicebins'][islice][0], fitInfo['slicebins'][islice][1]
        sliceVarMean = 0.5*(sliceVarMax+sliceVarMin)
        sliceVarDx   = 0.5*(sliceVarMax-sliceVarMin)
        #sliceVarMean = sliceVarMean+((SUMMARYCTR-1)%4-2)*sliceVarDx*0.1
        for iop in range(1, nOPs):
            systTable=[]
            effExp,effExpUnc = effExpected[iop][islice]
            effObs,effObsUnc = effObserved[iop][islice][0],effObserved[iop][islice][1]
            sfb,sfbStatUnc   = sfbMeasurement[iop][islice]
            sfbSystUnc       = 0#sfbStatUnc**2
            effSystUnc = 0
            # Sources written individually to the CSV/JSON. Anything else in systUncs
            # (e.g. fragmentation/decay) still enters the total up/down, just not by name.
            base_systs = {'jes','jer','pileup','mass','tune','hdamp', 'fsrDef', 'isrDef', 'PDFaS', 'PDF', 'aS', 'muR', 'muF',
                          'toppt', 'eleScale', 'eleSmear', 'muScale', 'muResol'}
            
            for syst in effsystUncs[iop][islice]:
                if len(syst)==0 : continue
                if syst.endswith('dn') : continue
                syst=syst[:-2]
                updn = getUpDn(effsystUncs[iop][islice], syst)
                if updn is None:
                    continue
                effUncUp, effUncDn = updn
                effSystUnc += (0.5*(math.fabs(effUncUp)+math.fabs(effUncDn)))**2
            effSystUnc = math.sqrt(effSystUnc)
            effTotalUnc=math.sqrt(effObsUnc**2+effSystUnc**2)

            # Separate up/down accumulators so a one-sided systematic stays
            # one-sided all the way to the published band.
            sfbSystUncUp=0.
            sfbSystUncDn=0.
            for syst in systUncs[iop][islice]:
                if len(syst)==0 : continue
                if syst.endswith('dn') : continue
                syst=syst[:-2]
                updn = getUpDn(systUncs[iop][islice], syst)
                if updn is None:
                    continue
                sfbUncUp, sfbUncDn = updn
                # Accumulate the two directions SEPARATELY. Collapsing them to
                # 0.5*(|up|+|dn|) turns a genuinely one-sided uncertainty into a
                # symmetric one of half the size -- which is exactly wrong for a
                # railed bin, where the fit sits against a boundary and the value
                # can only be larger, never smaller.
                # The pair is (shift at +1 sigma, shift at -1 sigma). The upward
                # band takes the largest POSITIVE excursion from either element,
                # the downward band the largest negative one. A symmetric
                # (+d, -d) therefore gives (d, d) as before, while a one-sided
                # (+d, 0) correctly gives (d, 0) instead of a symmetric d/2.
                sfbSystUncUp += max(sfbUncUp, sfbUncDn, 0.0)**2
                sfbSystUncDn += max(-sfbUncUp, -sfbUncDn, 0.0)**2
            sfbSystUncUp=math.sqrt(sfbSystUncUp)
            sfbSystUncDn=math.sqrt(sfbSystUncDn)
            # Symmetric equivalent, kept for the summary graphs and any consumer
            # that still expects a single number.
            sfbSystUnc=0.5*(sfbSystUncUp+sfbSystUncDn)
            sfbTotalUncUp=math.sqrt(sfbStatUnc**2+sfbSystUncUp**2)
            sfbTotalUncDn=math.sqrt(sfbStatUnc**2+sfbSystUncDn**2)
            sfbTotalUnc=math.sqrt(sfbStatUnc**2+sfbSystUnc**2)

            OPtag = OP_TAGS.get(iop)
            if OPtag is None:
                print ("no such iop")

            # fill txt file for nominal an stat
            if sliceVarName=='jetpt':
                btvCalibParams = ROOT.BTagEntry.Parameters(OPtag,'kinfit','central',5,0,2.5,sliceVarMin,sliceVarMax,0,1)
                entry = ROOT.BTagEntry(str(sfb),btvCalibParams)
                btvCalib.addEntry(entry)
                
                btvCalibParams = ROOT.BTagEntry.Parameters(OPtag,'kinfit','up_statistic',5,0,2.5,sliceVarMin,sliceVarMax,0,1)
                entry = ROOT.BTagEntry(str(sfb+sfbStatUnc),btvCalibParams)
                btvCalib.addEntry(entry)
                
                btvCalibParams = ROOT.BTagEntry.Parameters(OPtag,'kinfit','down_statistic',5,0,2.5,sliceVarMin,sliceVarMax,0,1)
                entry = ROOT.BTagEntry(str(sfb-sfbStatUnc),btvCalibParams)
                btvCalib.addEntry(entry)

                btvCalibParams = ROOT.BTagEntry.Parameters(OPtag,'kinfit','up',5,0,2.5,sliceVarMin,sliceVarMax,0,1)
                entry = ROOT.BTagEntry(str(sfb+sfbTotalUncUp),btvCalibParams)
                btvCalib.addEntry(entry)

                btvCalibParams = ROOT.BTagEntry.Parameters(OPtag,'kinfit','down',5,0,2.5,sliceVarMin,sliceVarMax,0,1)
                entry = ROOT.BTagEntry(str(sfb-sfbTotalUncDn),btvCalibParams)
                btvCalib.addEntry(entry)

            for syst in systUncs[iop][islice]:
                if len(syst)==0 : continue
                if syst.endswith('dn') : continue
                syst=syst[:-2]
                if not (syst in base_systs or syst.startswith('jes_')):
                    continue
                print ("syst_name: ", syst)
                updn = getUpDn(systUncs[iop][islice], syst)
                if updn is None:
                    continue
                sfbUncUp, sfbUncDn = updn
                sfbSystUncSingle = 0.5*(math.fabs(sfbUncUp)+math.fabs(sfbUncDn))
                # 4 decimals: many individual systematics are a few times 1e-4,
                # and at %.3f they all render as "0.000 / 0.000", making the
                # breakdown table look empty even when the values are non-zero.
                systTable.append( ('~~~{\\small %s}'%escape_latex(syst),'${ %.4f / %.4f }$'%(sfbUncUp,sfbUncDn)) )

                # Report
                if sliceVarName=='jetpt':
                    btvCalibParams = ROOT.BTagEntry.Parameters(OPtag,'kinfit','up_'+syst,5,0,2.5,sliceVarMin,sliceVarMax,0,1) 
                    entry = ROOT.BTagEntry(str(sfb+sfbSystUncSingle),btvCalibParams)
                    btvCalib.addEntry(entry)
                    
                    btvCalibParams = ROOT.BTagEntry.Parameters(OPtag,'kinfit','down_'+syst,5,0,2.5,sliceVarMin,sliceVarMax,0,1) 
                    entry = ROOT.BTagEntry(str(sfb-sfbSystUncSingle),btvCalibParams)
                    btvCalib.addEntry(entry)
                    
                    
            #

            # add pre-fit and post-fit plots for every WP and slice
            prefitPlotPath = '%s/%s_%d_slice%d_prefit.pdf' % (os.path.dirname(inF), taggerName, iop, islice)
            postfitPlotPath = '%s/%s_%d_slice%d.pdf' % (os.path.dirname(inF), taggerName, iop, islice)
            sliceVarRangeText = '$%3.0f<%s<%3.0f$' % (sliceVarMin, fitInfo['slicevar'], sliceVarMax)
            if iop not in fitPlotsPerWP:
                fitPlotsPerWP[iop] = (OPtag, [])
            if os.path.isfile(prefitPlotPath):
                fitPlotsPerWP[iop][1].append((
                    'Pre-fit distributions for the %s discriminator (WP %s) for events with %s.'
                    % (title, OPtag, sliceVarRangeText),
                    prefitPlotPath
                ))
            if os.path.isfile(postfitPlotPath):
                fitPlotsPerWP[iop][1].append((
                    'Post-fit result for the %s discriminator (WP %s) for events with %s. The left (right) panel shows the pass (fail) category defined for the %s working point.'
                    % (title, OPtag, sliceVarRangeText, OPtag),
                    postfitPlotPath
                ))

            # fix from now gkole
            # fill table rows
            tablePerOp[iop]=[( '$\\varepsilon_{\\rm b}^{\\rm MC}$' , '$%0.3f \, \pm \, %0.3f$ ' % (effExp,effExpUnc) ),
                             ( '$\\varepsilon_{\\rm b}^{\\rm obs}$' , '$%0.3f \, \pm \, %0.3f$ \\\\ \hline' % (effObs,effObsUnc) ),
                             ( '${\\rm SF}_{\\rm b}$' , '$%0.3f \, \pm \, %0.3f \, \mathrm{(\\rm stat)} \, \pm \, %0.3f \, (\\rm syst)$' % (sfb,sfbStatUnc,sfbSystUnc) )] + systTable

                    # Add points to graphs
            key=('eff','stat')
            np=summaryGrs[iop][key].GetN()

            summaryGrs[iop][key].SetPoint(np,sliceVarMean,effObs)
            summaryGrs[iop][key].SetPointError(np,sliceVarDx,effObsUnc)

            key=('eff','total')
            summaryGrs[iop][key].SetPoint(np,sliceVarMean,effObs)
            summaryGrs[iop][key].SetPointError(np,sliceVarDx,effTotalUnc)

            key=('sfb','stat')
            summaryGrs[iop][key].SetPoint(np,sliceVarMean,sfb)
            summaryGrs[iop][key].SetPointError(np,sliceVarDx,sfbStatUnc)

            key=('sfb','total')
            summaryGrs[iop][key].SetPoint(np,sliceVarMean,sfb)
            summaryGrs[iop][key].SetPointError(np,sliceVarDx,sfbTotalUnc)

        sliceVarRangeText='$%3.0f<%s<%3.0f$'%(sliceVarMin,fitInfo['slicevar'],sliceVarMax)
        table.append( (sliceVarRangeText, tablePerOp) )

    #dump to file
    if btvCalib:
        with open('%s/%s_calib.csv'%(outDir,title), 'w') as f : f.write(btvCalib.makeCSV())
        #with open('%s/CSVv2_Kin.csv'%(outDir,title), 'w') as f : f.write(btvCalib.makeCSV())

    return sliceVarName,summaryGrs,table,fitPlotsPerWP


"""
"""
def produceSummaryFigures(sliceVar,summaryGr,output, lumi):

    plotsToInclude=[]

    ROOT.gStyle.SetOptStat(0)
    ROOT.gStyle.SetOptTitle(0)
    ROOT.gROOT.SetBatch(True)

    #show results in canvas
    c=ROOT.TCanvas('c','c',500,500)
    c.SetRightMargin(0)
    c.SetLeftMargin(0)
    c.SetBottomMargin(0)
    c.SetTopMargin(0)

    c.cd()
    p1=ROOT.TPad('cexc','cexc',0.0,0.45,1.0,1.0)
    p1.SetRightMargin(0.02)
    p1.SetTopMargin(0.01)
    p1.SetLeftMargin(0.12)
    p1.SetBottomMargin(0.01)
    p1.SetGrid()
    p1.Draw()

    c.cd()
    key=('sfb','diff')
    p2=ROOT.TPad('cexcsf','cexcsf',0.0,0,1.0,0.45)
    p2.SetRightMargin(0.02)
    p2.SetTopMargin(0.01)
    p2.SetLeftMargin(0.12)
    p2.SetBottomMargin(0.2)
    p2.SetGrid()
    p2.Draw()

    firstKey=list(summaryGr.keys())[0]

    output_names = output.split('/')
    tagger_name = output_names[1].split('_')
    print ('tagger_name: ', tagger_name[0])

    for iop in summaryGr[firstKey]:
        #Efficiency pad
        p1.cd()
        baseDrawOpt='a'
        leg=ROOT.TLegend(0.65,0.8,0.95,0.95)
        leg.SetFillStyle(0)
        leg.SetBorderSize(0)
        leg.SetTextFont(42)
        leg.SetTextSize(0.05)
        leg.SetHeader("#it{Methods}")

        for uncType in ['total','stat']:
            drawOpt='2' if uncType=='total' else 'p'

            for key in summaryGr:
                summaryGr[key][iop][('eff',uncType)].Draw(baseDrawOpt+drawOpt)
                summaryGr[key][iop][('eff',uncType)].GetYaxis().SetTitle('Efficiency')
                summaryGr[key][iop][('eff',uncType)].GetYaxis().SetRangeUser(0.34,1.08)
                summaryGr[key][iop][('eff',uncType)].GetXaxis().SetTitleSize(0.)
                summaryGr[key][iop][('eff',uncType)].GetXaxis().SetLabelSize(0.0)
                summaryGr[key][iop][('eff',uncType)].GetYaxis().SetTitleOffset(0.8)
                summaryGr[key][iop][('eff',uncType)].GetYaxis().SetTitleSize(0.06)
                summaryGr[key][iop][('eff',uncType)].GetYaxis().SetLabelSize(0.06)
                if uncType=='stat': leg.AddEntry(summaryGr[key][iop][('eff',uncType)],key,'p')
                baseDrawOpt=''

        leg.SetNColumns(2)
        leg.Draw()
        txt=ROOT.TLatex()
        txt.SetNDC(True)
        txt.SetTextFont(43)
        txt.SetTextSize(14)
        txt.SetTextAlign(12)
        if lumi<100:
            txt.DrawLatex(0.18,0.95,'#bf{CMS} #it{Preliminary} %3.1f pb^{-1} (13.6 TeV)' % lumi)
        else:
            txt.DrawLatex(0.18,0.95,'#bf{CMS} #it{Preliminary} %3.1f fb^{-1} (13.6 TeV)' % (lumi/1000.))

        txt_1=ROOT.TLatex()
        txt_1.SetNDC(True)
        txt_1.SetTextFont(43)
        txt_1.SetTextSize(14)
        txt_1.SetTextAlign(12)
        print ('iop: ', iop)

        workingPoint_label = '%s: %s' % (tagger_name[0], OP_LABELS.get(iop, 'iop%d' % iop))

        txt_1.DrawLatex(0.18,0.85, workingPoint_label)

        p2.cd()
        baseDrawOpt='a'
        for uncType in ['total','stat']:
            drawOpt='2' if uncType=='total' else 'p'
            for key in summaryGr:
                summaryGr[key][iop][('sfb',uncType)].Draw(baseDrawOpt+drawOpt)
                summaryGr[key][iop][('sfb',uncType)].GetYaxis().SetTitle('Scale factor')
                summaryGr[key][iop][('sfb',uncType)].GetYaxis().SetRangeUser(0.74,1.16)
                summaryGr[key][iop][('sfb',uncType)].GetYaxis().SetTitleOffset(0.7)
                summaryGr[key][iop][('sfb',uncType)].GetYaxis().SetTitleSize(0.08)
                summaryGr[key][iop][('sfb',uncType)].GetYaxis().SetLabelSize(0.08)
                summaryGr[key][iop][('sfb',uncType)].GetXaxis().SetLabelSize(0.08)
                summaryGr[key][iop][('sfb',uncType)].GetXaxis().SetTitleSize(0.08)
                summaryGr[key][iop][('sfb',uncType)].GetXaxis().SetTitle(SLICEVARTITLES[sliceVar])
                baseDrawOpt=''
        c.cd()
        c.Modified()
        c.Update()
        #for ext in ['png','pdf']: c.SaveAs('%s/EfficiencySummary_%s_%d.%s'% (output,sliceVar,iop,ext))
        #for ext in ['root','C']: c.SaveAs('%s/EfficiencySummary_%s_%d.%s'% (output,sliceVar,iop,ext))

        for ext in ['root','pdf']: c.SaveAs('%s/EfficiencySummary_%s_%d.%s'% (output,sliceVar,iop,ext))
        plotsToInclude.append( ('Efficiency measurements as function of %s for working point %d' % (SLICEVARTITLES[sliceVar],iop),
                                '%s/EfficiencySummary_%s_%d.pdf'% (output,sliceVar,iop) ) )

    return plotsToInclude


"""
"""
def createReport(tableCollection,plotsToInclude,output):

    print ('Create Report')
    #create output file
    out = open('sfb_report.tex','w')
    out.write('\\documentclass[10pt,a4paper]{article}\n')
    out.write('\\usepackage{graphicx}\n')
    out.write('\\usepackage{color}\n')
    out.write('\\setcounter{tocdepth}{3}\n')
    out.write('\\begin{document}\n')
    out.write('\\title{b-tagging efficiency measurements using $t\\bar{t}$ dilepton events}\n')
    out.write('\\author{%s@%s}\n'%(getpass.getuser(),socket.gethostname()))
    out.write('\\date{\\today}\n')
    out.write('\\maketitle\n')
    out.write('\\tableofcontents\n')
    out.write('\\section{Summary tables}\n')
    out.write('\\label{sec:tables}\n')
    out.write('The following tables report the scale factors and efficiencies measured by different methods for different slice variables.\n')

    for sliceVar in tableCollection:
        out.write('\\subsection{Results as function of %s}\n'%SLICEVARTITLES[sliceVar])
        firstMethod=list(tableCollection[sliceVar].keys())[0]

        #out.write('\\clearpage\n')
        out.write('\\subsubsection{Tables}\n')
        for iop in tableCollection[sliceVar][firstMethod][0][1]:
            out.write('\\clearpage\n')
            for i in range(0,len(tableCollection[sliceVar][firstMethod])):
                sliceDef=tableCollection[sliceVar][firstMethod][i][0]

                out.write('\\begin{table}[ht]\n')
                out.write('\\caption{Efficiency measurement for events with %s working point number %d.}\n'%(sliceDef,iop))
                out.write('\\begin{center}\n')
                out.write('\\renewcommand{\\arraystretch}{1.2}\n')
                out.write('\\begin{tabular}[ht]{l%s}\n'%('c'*len(tableCollection[sliceVar])))

                table=['Method &']
                for method in tableCollection[sliceVar]:

                    table[0] += ' %20s &'%method
                    rowCtr=1
                    for row,val in tableCollection[sliceVar][method][i][1][iop]:
                        if len(table)<=rowCtr: table.append( ' %20s &' % row )
                        table[rowCtr] += ' %20s &' % val
                        rowCtr+=1

                #dump table to file
                out.write('\\hline\n')
                for row in table: out.write( row[:-1]+'\\\\\n' )
                out.write('\\hline\n')

                out.write('\\end{tabular}\n')
                out.write('\\end{center}\n')
                out.write('\\end{table}\n')
                out.write('\n\n')

        #dump plots as well
        out.write('\\clearpage\n')
        out.write('\\subsubsection{Figures}\n')
        if sliceVar in plotsToInclude:
            iplot=0
            print ('sliceVar: ', sliceVar)
            for caption,plot in plotsToInclude[sliceVar]:
                if caption == '__wp_header__':
                    out.write('\\clearpage\n')
                    out.write('\\paragraph{%s}\n' % str(plot))
                    iplot=0
                    continue
                out.write('\n')
                out.write('\\begin{figure}[!htbp]')
                out.write('\\centering\n')
                out.write('\\includegraphics[width=0.85\\textwidth]{%s}\n' % str(plot))
                out.write('\\caption{\\small %s}\n'%str(caption))
                out.write('\\end{figure}\n')
                out.write('\n')
                iplot+=1
                if iplot%2==0 : out.write('\\clearpage\n')
    out.write('\\end{document}\n')

    # Close TeX file
    out.close()

    # Compile and move to output
    print ('output moved to ' , output)
    os.system('pdflatex sfb_report.tex')
    os.system('mv -v sfb_report.* %s'%output)




"""
steer the script
"""
def main():

    #configuration
    usage = 'usage: %prog [options]'
    parser = optparse.OptionParser(usage)
    parser.add_option('-i', '--input',              dest='input',              help='input pickle files (csv list)',   default=None,  type='string')
    parser.add_option('-o', '--output',             dest='output',             help='output directory',                default=None,  type='string')
    parser.add_option('-l', '--lumi',               dest='lumi',               help='integrated luminosity',          default=None,   type='float')##2022CD=8.1, 2022FGH=
    (opt, args) = parser.parse_args()

    #prepare output
    os.system('mkdir -p %s'%opt.output)

    #os.system('ln -s $CMSSW_RELEASE_BASE/src/RecoBTag/PerformanceDB/test/BTagCalibrationStandalone.cc')
    #os.system('ln -s $CMSSW_RELEASE_BASE/src/RecoBTag/PerformanceDB/test/BTagCalibrationStandalone.h')
    #ROOT.gROOT.ProcessLine('.L BTagCalibrationStandalone_CMSSW_8_0_2.cc+')
    
    # using standalone code:
    # ROOT.gROOT.ProcessLine('.L BTagCalibrationStandalone.cpp+')
    ROOT.gROOT.ProcessLine('.L scripts/fit_roofit/BTagCalibrationStandalone.cpp+')


    allInputs=opt.input.split(',')
    summaryTable,summaryGr,fitPlotsPerWP,plotsToInclude={},{},{},{}
    print ("allInputs: ", allInputs)
    for line in allInputs:
        print ("debug 1: ", line)
        title,inF=line.split(':')
        print ('Input file: ', inF)
        print ('title: ', title)
        sliceVar, effGrs, tables, wpPlots = buildSFbSummary(inF,title,opt.output)
        if not sliceVar in summaryGr:
            summaryGr[sliceVar]={}
            summaryTable[sliceVar]={}
            fitPlotsPerWP[sliceVar]={}
            plotsToInclude[sliceVar]=[]

        summaryGr[sliceVar][title]=effGrs
        summaryTable[sliceVar][title]=tables
        for iop in wpPlots:
            if iop not in fitPlotsPerWP[sliceVar]:
                fitPlotsPerWP[sliceVar][iop] = wpPlots[iop]
            else:
                fitPlotsPerWP[sliceVar][iop][1].extend(wpPlots[iop][1])

    # Build plotsToInclude sorted by WP
    for sliceVar in summaryGr:
        for iop in sorted(fitPlotsPerWP.get(sliceVar, {})):
            OPtag, plots = fitPlotsPerWP[sliceVar][iop]
            plotsToInclude[sliceVar].append(('__wp_header__', 'Working point %d (%s)' % (iop, OPtag)))
            plotsToInclude[sliceVar] += plots
        plotsToInclude[sliceVar] += produceSummaryFigures(sliceVar,summaryGr[sliceVar],opt.output, opt.lumi)

    createReport(summaryTable,plotsToInclude,opt.output)

    #ShowSFbSummary(inF=opt.input,outF=opt.output)

    #all done here
    exit(0)



"""
for execution from another script
"""
if __name__ == "__main__":
    sys.exit(main())