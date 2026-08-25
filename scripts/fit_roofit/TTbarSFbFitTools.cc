#include "TTbarSFbFitTools.h"
#include <iostream>
#include <map>
#include <string>
#include "TMath.h"
#include "TCanvas.h"
#include "TLatex.h"
#include "TLegend.h"
#include "TLine.h"
#include "RooHist.h"
#include "RooRealVar.h"
#include "RooDataHist.h"
#include "RooHistPdf.h"
#include "RooAddPdf.h"
#include "RooCategory.h"
#include "RooSimultaneous.h"
#include "RooPlot.h"
#include "RooMinimizer.h"
#include <RooFormulaVar.h>
#include "RooFitResult.h"
#include "RooWorkspace.h"


using namespace std;
int_char_map workingPoint_labels;
int_char_map jetptRange_labels;

//
TTbarFracFitter::TTbarFracFitter()
{
  using namespace RooFit;

  RooMsgService::instance().setSilentMode(true);
  RooMsgService::instance().getStream(0).removeTopic(Minimization);
  RooMsgService::instance().getStream(1).removeTopic(Minimization);
  RooMsgService::instance().getStream(1).removeTopic(ObjectHandling);
  RooMsgService::instance().getStream(1).removeTopic(DataHandling);
  RooMsgService::instance().getStream(1).removeTopic(Fitting);
  RooMsgService::instance().getStream(1).removeTopic(Plotting);
  RooMsgService::instance().getStream(0).removeTopic(InputArguments);
  RooMsgService::instance().getStream(1).removeTopic(InputArguments);
  RooMsgService::instance().getStream(0).removeTopic(Eval);
  RooMsgService::instance().getStream(1).removeTopic(Eval);
  RooMsgService::instance().getStream(1).removeTopic(Integration);
  RooMsgService::instance().getStream(1).removeTopic(NumIntegration);
  RooMsgService::instance().getStream(1).removeTopic(NumIntegration);

  workingPoint_labels[1] = "Loose";
  workingPoint_labels[2] = "Medium";
  workingPoint_labels[3] = "Tight";
  workingPoint_labels[4] = "VeryTight";
  workingPoint_labels[5] = "SuperTight";

  // Default (nominal) pT-slice captions for the fit plots. These are only a
  // fallback: the Python side overwrites this map from scripts/sfb_binning.py
  // before fitting, so a low-pT run (9 slices) gets the right captions instead
  // of blank ones for the two extra bins. Keep in sync with the nominal binning
  // in sfb_binning.py.
  jetptRange_labels[0] = "(30 < p_{T} < 50 GeV)";
  jetptRange_labels[1] = "(50 < p_{T} < 70 GeV)";
  jetptRange_labels[2] = "(70 < p_{T} < 100 GeV)";
  jetptRange_labels[3] = "(100 < p_{T} < 140 GeV)";
  jetptRange_labels[4] = "(140 < p_{T} < 200 GeV)";
  jetptRange_labels[5] = "(200 < p_{T} < 300 GeV)";
  jetptRange_labels[6] = "(300 < p_{T} < 600 GeV)";
}

//
TTbarFracFitterResult_t TTbarFracFitter::fit(TObjArray &passTemplates, TH1D *passDataH, TObjArray &failTemplates, TH1D *failDataH, TString tagger, Int_t idxOfInterest, Int_t workingPoint, Int_t jetptRange, Int_t NomSysupSysdown, TString saveResultIn, Float_t lumi){
  using namespace RooFit;

  TTbarFracFitterResult_t result;

  //variable to fit
  RooRealVar x(
    "x",
    passDataH->GetXaxis()->GetTitle(),
    passDataH->GetXaxis()->GetXmin(),
    passDataH->GetXaxis()->GetXmax()
  );
  x.setBins(passDataH->GetXaxis()->GetNbins());

  // Define category to distinguish pass and fail events
  RooCategory status("status","status") ;
  status.defineType("pass") ;
  status.defineType("fail");

  //Fix mass values and create a mapped data hist
  std::map<std::string,TH1 *> dataH;
  dataH["pass"]=passDataH;
  dataH["fail"]=failDataH;
  RooDataHist* data = new RooDataHist("data","data",x,status,dataH);

  //compute the expected efficiency
  std::vector<float> expEff(passTemplates.GetEntriesFast(),0.);
  std::vector<float> expEffUnc(passTemplates.GetEntriesFast(),0.);
  // two entries in templates: 0 is b histogram, 1 is c+other
  for(int i=0; i<passTemplates.GetEntriesFast(); i++)
  {
    TH1 *passH=(TH1 *)passTemplates.At(i);
    TH1 *failH=(TH1 *)failTemplates.At(i);
    if(passH==0 || failH==0) continue;

    Double_t nPassUnc(0);
    Float_t nPass(passH->IntegralAndError(1,passH->GetNbinsX(),nPassUnc)), nFail(failH->Integral());
    Float_t total(nPass+nFail);
    if(total==0) continue;

    expEff[i]=nPass/total;
    expEffUnc[i]=nPassUnc/total;
  }
  std::cout << "Expected b-efficiency: " << expEff[0] << " +/- " << expEffUnc[0] << std::endl;
  std::cout << "Expected mis-tag-efficiency: " << expEff[1] << " +/- " << expEffUnc[1] << std::endl;

  // NOTE: the hard-coded jetptbins[] array that used to live here fed only
  // `jetptbins_mid`, which was in turn used solely by the removed mistag-rate
  // lookup (see the BREAKING CHANGE note below). It was also wrong for the
  // low-pT binning, which has 9 slices rather than 7. Both are gone; the pT
  // binning now lives exclusively in scripts/sfb_binning.py.

  // ===========================================================================
  // BREAKING CHANGE (2026-08): the hard-coded mistag rates below were REMOVED.
  // Scale factors produced from here on differ from all earlier RooFit results,
  // most strongly at the loose working points. Do not compare new numbers with
  // pre-2026-08 RooFit outputs without accounting for this.
  //
  // What the old code did
  // ---------------------
  // `mistagrate` was used to initialise sf1, the scale factor of the non-b
  // (c+light) template, which is then held constant (see setConstant() below).
  //
  // Why that was wrong
  // ------------------
  // sf1 multiplies npassVar, and npassVar is set to the non-b template's own
  // integral:
  //
  //     npassVar        = h->Integral()          // non-b jets that PASS the WP
  //     npassFormulaVar = npassVar * sf1
  //
  // So sf1 is a *scale factor on an already-complete yield*, exactly parallel
  // to sf0 for the b template (correctly initialised to 1). The mistag
  // probability is already contained in the template — it is precisely what
  // makes the non-b pass-yield small. Multiplying by the mistag rate again
  // applied it a second time and suppressed the non-b component by a factor of
  // 10 (WP1) to 10^4 (WP5). The correctly measured mis-tag efficiency is in
  // fact already computed above as expEff[1] and printed to stdout.
  //
  // Effect (Summer24, UParTAK4B, identical templates, 35 WP x pT bins)
  // ------------------------------------------------------------------
  // The bias scales with the non-b fraction, so it is worst at loose WPs:
  //
  //     WP1 (19.3% non-b in pass):  SF_b 1.2478 -> 1.0795   (~17% overestimate)
  //     WP2 ( 3.3%):                        ~0.03 shift
  //     WP3-WP5 (<1%):                      <0.01 shift
  //
  // Cross-check against the independent CMS Combine implementation, which never
  // had this factor, on the same templates:
  //
  //     max |RooFit - Combine|   before: 0.1697    after: 0.0105
  //     rms |RooFit - Combine|   before: 0.0330    after: 0.0033
  //
  // With the models otherwise matched (non-b fixed in both) the two independent
  // implementations then agree to <= 1e-4, i.e. they become the same fit.
  //
  // Additional reasons not to restore this block: the rates were hard-coded per
  // working point but were era- and tagger-independent (one list shared by
  // DeepFlavour, PNet, ParT, RobustParT and UParT), so they could not have been
  // correct for all of them simultaneously.
  //
  // The block is kept, commented out, purely as a record of what earlier
  // results contained. Do not re-enable it.
  //
  // float mistagrate = 1;
  // if(tagger=="btagDeepFlavourB" || tagger=="btagPNetB" || tagger=="btagParTB" || tagger=="btagRobustParTAK4B" || tagger=="btagUParTAK4B"){
  //   if(workingPoint==1){
  //     mistagrate = 0.10;
  //   }
  //   if(workingPoint==2){
  //     mistagrate = 0.01;
  //   }
  //   if(workingPoint==3){
  //     mistagrate = 0.001;
  //   }
  //   if(workingPoint==4){
  //     mistagrate = 0.0005;
  //   }
  //   if(workingPoint==5){
  //     mistagrate = 0.0001;
  //   }
  // }
  // ===========================================================================

  // The non-b template already carries its own (mis-tagged) yield, so its scale
  // factor starts at 1, like the b template's.
  float mistagrate = 1;

  cout << "Reader: " << tagger << " variation " << NomSysupSysdown << " working point " << workingPoint << " mistagsf = " << mistagrate << endl;

  RooArgSet passPDFs,passCounts,passNonPOIPDFs,failPDFs,failCounts,sfVars,failNonPOIPDFs;
  // templates have 2 entries: 0 is b template, 1 is c+other
  for(int i=0; i<passTemplates.GetEntriesFast(); i++) {
    //build the pass PDF
    TH1 *h=(TH1 *)passTemplates.At(i);
    TString title(h->GetTitle());
    TString name("passv"); name+= i;
    Float_t nExp=h->Integral();

    //b-tag efficiency scale factor
    RooRealVar *sfVar = nullptr;
    if(i==0) sfVar = new RooRealVar(Form("sf%d",i),title,1,0,2);
    // Non-b (c+light): initialised to 1, i.e. the template enters at its own MC
    // yield. `mistagrate` is now always 1 — see the BREAKING CHANGE note above
    // for why it used to be a hard-coded per-WP suppression factor and why that
    // double-counted the mistag probability.
    else if(i==1) sfVar = new RooRealVar(Form("sf%d",i),title,mistagrate,0,2);
    // Additional templates (i>=2) are fixed backgrounds (e.g. minor MC) whose
    // absolute normalisation is already baked into the template. Initialise
    // their scale factor to 1.0 (not the mistag rate) so they enter the fit at
    // their nominal yield. They are held constant just below.
    else sfVar = new RooRealVar(Form("sf%d",i),title,1,0,2);
    sfVars.add(*sfVar);
    //the following line sets the scale factor of the non-POI to be constant, so that the fit is only sensitive to the POI
    //caveat: this is a limitation of this method and can result in the loosest working points which have more background
    // being more sensitive to the non-POI, to be biased as the non-POI is not allowed to float.
    if(i!=idxOfInterest) sfVar->setConstant(true);

    //npass expected
    RooRealVar *npassVar=new RooRealVar(name,name,nExp,nExp,nExp);
    npassVar->setConstant(true);
    name.ReplaceAll("v","fv");

    //re-scaling of the number of passing jets
    RooFormulaVar *npassFormulaVar = new RooFormulaVar(name,
      "@0*@1",
      RooArgSet(*npassVar,*sfVar)
    );
    passCounts.add( *npassFormulaVar );
    RooDataHist *itempl = new RooDataHist(name+"_hist",name+"_hist", RooArgList(x), Import(*h));
    RooHistPdf *ipdf    = new RooHistPdf (name+"_pdf", name+"_pdf",  RooArgSet(x), *itempl);
    ipdf->SetTitle(title);
    passPDFs.add(*ipdf);
    if(i!=idxOfInterest) passNonPOIPDFs.add(*ipdf);

    //build the fail PDF
    h=(TH1 *)failTemplates.At(i);
    title=h->GetTitle();
    name="failfv"; name+= i;
    nExp=h->Integral();
    RooFormulaVar *nFailFormulaVar = new RooFormulaVar(name,
      Form("@1*%f >=0 ? @0*(1-@1*%f)/(@1*%f) : 0",expEff[i],expEff[i],expEff[i]),
      RooArgSet(*npassFormulaVar,*sfVar)
    );
    failCounts.add( *nFailFormulaVar );
    itempl = new RooDataHist(name+"_hist",name+"_hist", RooArgList(x), Import(*h));
    ipdf    = new RooHistPdf (name+"_pdf", name+"_pdf",  RooArgSet(x), *itempl);
    ipdf->SetTitle(title);
    failPDFs.add(*ipdf);
    if(i!=idxOfInterest) failNonPOIPDFs.add(*ipdf);
  }

  std::cout << "now building the PDFs" << std::endl;
  //create the final pdfs
  RooSimultaneous *pdf = new RooSimultaneous("pdf","pdf",status);
  RooAddPdf *finalPassPDF = new RooAddPdf("passpdf","passpdf", passPDFs, passCounts);
  pdf->addPdf(*finalPassPDF,"pass");
  RooAddPdf *finalFailPDF = new RooAddPdf("failpdf","failpdf", failPDFs, failCounts);
  pdf->addPdf(*finalFailPDF,"fail");

  // sanity check before fit
  if (!pdf || !data) {
      std::cerr << "Error: pdf or data object is null!" << std::endl;
      return result;
  }

  // Save pre-fit parameter values so we can restore them for the pre-fit plot
  RooRealVar *sfVar_prefit = (RooRealVar *)sfVars.find(Form("sf%d",idxOfInterest));
  double prefitSFValue = sfVar_prefit->getVal();
  std::cout << saveResultIn << std::endl;


  //fit (using minos has the same behavior of profiling all variables except the parameter of interest)
  RooRealVar *sfVar=(RooRealVar *)sfVars.find(Form("sf%d",idxOfInterest));
  RooAbsReal *ll = pdf->createNLL(*data,Extended(true));

  std::cout << "Running minimisation" << std::endl;
  RooMinimizer minuit_hf(*ll);
  minuit_hf.setErrorLevel(0.5);
  minuit_hf.setStrategy(2);
  int migradStatus = minuit_hf.migrad(); // Perform the minimization
  if (migradStatus != 0) {
      std::cerr << "WARNING: MIGRAD did not converge! Status = " << migradStatus << std::endl;
  }
  int hesseStatus = minuit_hf.hesse();
  if (hesseStatus != 0) {
      std::cerr << "WARNING: HESSE did not converge! Status = " << hesseStatus << std::endl;
  }
  RooArgSet poi(*sfVar);
  int minosStatus = minuit_hf.minos(poi);
  if (minosStatus != 0) {
      std::cerr << "WARNING: MINOS did not converge! Status = " << minosStatus << std::endl;
  }
  result.minuitStatus = minosStatus;

  // Debug output of fit result
  RooFitResult* fitResult = minuit_hf.save();
  fitResult->Print("v");
  std::cout << "SF Value: " << sfVar->getVal() << " ± " << sfVar->getError() << std::endl;

  //save result
  result.effExp    = expEff[idxOfInterest];
  result.effExpUnc = expEffUnc[idxOfInterest];
  result.sf        = sfVar->getVal();
  result.sfUnc     = sfVar->getError();
  result.eff       = result.sf*result.effExp;
  result.effUnc    = TMath::Sqrt( TMath::Power(result.sfUnc*result.effExp,2)+TMath::Power(result.sf*result.effExpUnc,2) );

  std::cout << "Result of minimisation: " << result.minuitStatus << std::endl;

  // sanity checks before plotting
  if (data->sumEntries() == 0) {
    std::cerr << "Error: Data histogram has no entries!" << std::endl;
    return result;
  }

  std::cout << "Number of passNonPOIPDFs: " << passNonPOIPDFs.getSize() << std::endl;
  std::cout << "Number of failNonPOIPDFs: " << failNonPOIPDFs.getSize() << std::endl;

  if (!pdf) {
      std::cerr << "Error: pdf is NULL!" << std::endl;
      return result;
  }
  if (!data) {
      std::cerr << "Error: data is NULL!" << std::endl;
      return result;
  }
  if (!data->get()->find("status")) {
      std::cerr << "Error: 'status' category not found in data!" << std::endl;
  }
  if (!pdf->dependsOn(status)) {
      std::cerr << "Error: pdf does not depend on 'status'!" << std::endl;
  }

  //plot result
  if(saveResultIn!="") {
    std::cout << "=== POST-FIT PLOT: sfVar = " << sfVar->getVal() << " ===" << std::endl;
    std::cout << "Saving plots" << std::endl;
    TCanvas *canvas=new TCanvas("c","c",1100,500);
    canvas->SetTopMargin(0);
    canvas->SetBottomMargin(0);
    canvas->SetRightMargin(0);
    canvas->SetLeftMargin(0);
    canvas->Divide(2,1);

    for(int i=0; i<2; i++) {
      // details here: https://root.cern/doc/v630/rf501__simultaneouspdf_8C.html
      std::string statusName(i==0 ? "pass" : "fail");
      std::cout << "Plotting for category: " << statusName << std::endl;

      TPad *c=(TPad *)canvas->cd(i+1);
      c->SetTopMargin(0);
      c->SetBottomMargin(0);
      c->SetRightMargin(0);
      c->SetLeftMargin(0);

      TPad *p1 = new TPad("p1","p1",0.0,0.0,1.0,0.85);
      p1->SetRightMargin(0.05);
      p1->SetLeftMargin(0.12);
      p1->SetTopMargin(0.01);
      p1->SetBottomMargin(0.1);
      p1->Draw();
      p1->cd();

      RooPlot *frame=x.frame();
      if (!frame) {
        std::cerr << "Error: frame is NULL!" << std::endl;
        return result;
      }
      data->plotOn(frame,RooFit::Name("data"),RooFit::Cut(("status==status::"+statusName).c_str()));

      pdf->plotOn(frame,
        RooFit::Slice(status,statusName.c_str()),
        RooFit::Name("totalexp"),
        RooFit::ProjWData(status, *data),
        RooFit::LineColor(1),
        RooFit::LineWidth(1),
        RooFit::FillStyle(1001),
        RooFit::FillColor(0),
        RooFit::MoveToBack());

      pdf->plotOn(frame,
        RooFit::Slice(status,statusName.c_str()),
        RooFit::Name("nonpoifit"),
        RooFit::ProjWData(status, *data),
        RooFit::Components(i==0 ? passNonPOIPDFs : failNonPOIPDFs),
        RooFit::FillColor(kGray),
        RooFit::LineColor(kGray),
        RooFit::FillStyle(1001),
        RooFit::DrawOption("f"),
        RooFit::MoveToBack());

      frame->Draw();
      frame->GetYaxis()->SetTitleOffset(1.5);
      frame->GetXaxis()->SetTitle("Kinematic discriminator");
      frame->GetYaxis()->SetTitle("Events");
      Float_t ymax(TMath::Max(passDataH->GetMaximum(),failDataH->GetMaximum())*1.5);
      Float_t xmin(frame->GetXaxis()->GetXmin()),xmax(frame->GetXaxis()->GetXmax());
      frame->GetYaxis()->SetRangeUser(0,ymax);

      TLatex *label= new TLatex();
      label->SetNDC();
      label->SetTextFont(42);
      label->SetTextSize(0.04);

      TString tagger_label = tagger;
      TString wp_lable = workingPoint_labels[workingPoint];
      TString jpt_label = i==0 ? "tagged jets " : "vetoed jets ";
      jpt_label += jetptRange_labels[jetptRange];
      label->DrawLatex(0.54,0.94, Form("#scale[0.95]{%.2f fb^{-1} (13.6 TeV)}",lumi));
      label->DrawLatex(0.18,0.94, "#bf{CMS} #it{Work in Progress}");
      label->DrawLatex(0.54,0.90, tagger_label);
      label->DrawLatex(0.54,0.86, wp_lable);
      label->DrawLatex(0.54,0.82, jpt_label);
      label->DrawLatex(0.18,0.70, Form("#bf{Post-fit}  SF = %.4f #pm %.4f", sfVar->getVal(), sfVar->getError()));

      TLine *line=new TLine();
      line->SetLineStyle(9);
      for(Int_t k=1; k<=3; k++)
      {
        if(k<3)
        line->DrawLine(xmin+k*(xmax-xmin)/3.,0,xmin+k*(xmax-xmin)/3.,ymax/1.5);
        label->DrawLatex((2*(k-1)+1.)/6.,0.74,Form("#scale[1.0]{#it{=%d jets}}",k+1));
      }

      TLegend *leg=new TLegend(0.18,0.80,0.6,0.90);
      leg->SetNColumns(3);
      leg->AddEntry("data",      "Data",            "p");
      leg->AddEntry("totalexp",  sfVar->GetTitle(), "f");
      leg->AddEntry("nonpoifit", "udsg+c",          "f");
      leg->SetFillStyle(0);
      leg->SetTextFont(42);
      leg->SetBorderSize(0);
      leg->SetTextSize(0.035);
      leg->Draw();

      c->cd();
      TPad *p2 =new TPad("p2","p2",0.0,0.85,1.0,1.0);
      p2->SetBottomMargin(0.05);
      p2->SetRightMargin(0.05);
      p2->SetLeftMargin(0.12);
      p2->SetTopMargin(0.05);
      p2->SetGrid();
      p2->Draw();
      p2->cd();

      RooHist *hpull = frame->pullHist();
      if (!hpull) {
        std::cerr << "Error: pullHist() returned null!" << std::endl;
      } else {
        RooPlot *pullFrame = x.frame();
        pullFrame->addPlotable((RooPlotable *)hpull,"P") ;
        pullFrame->Draw();
        pullFrame->GetYaxis()->SetTitle("Pull");
        pullFrame->GetYaxis()->SetTitleSize(0.2);
        pullFrame->GetYaxis()->SetLabelSize(0.2);
        pullFrame->GetXaxis()->SetTitleSize(0);
        pullFrame->GetXaxis()->SetLabelSize(0);
        pullFrame->GetYaxis()->SetTitleOffset(0.15);
        pullFrame->GetYaxis()->SetNdivisions(4);
        pullFrame->GetYaxis()->SetRangeUser(-3.1,3.1);
        pullFrame->GetXaxis()->SetTitleOffset(0.8);
      }
      TLatex *label2= new TLatex();
      label2->SetNDC();
      label2->SetTextFont(42);
      label2->SetTextSize(0.04);
    }

    canvas->Modified();
    canvas->Update();
    canvas->SaveAs(saveResultIn+".png");
    canvas->SaveAs(saveResultIn+".pdf");
    canvas->Delete();

    // --- Pre-fit plot: restore pre-fit SF value, plot, then restore post-fit ---
    double postfitSFValue = sfVar->getVal();
    double postfitSFError = sfVar->getError();

    // Compute post-fit expected events (while SF is still at post-fit value)
    RooArgSet allObs(x, status);
    double nExpPostPass = finalPassPDF->expectedEvents(&allObs);
    double nExpPostFail = finalFailPDF->expectedEvents(&allObs);

    // Now set SF to pre-fit value and compute pre-fit expected events
    sfVar->setVal(prefitSFValue);
    sfVar->setError(0);  // no error for pre-fit
    double nExpPrePass = finalPassPDF->expectedEvents(&allObs);
    double nExpPreFail = finalFailPDF->expectedEvents(&allObs);

    // Get data counts per category
    double nDataPass = data->sumEntries("status==status::pass");
    double nDataFail = data->sumEntries("status==status::fail");

    // Pre-fit normalization = data * (prefit_prediction / postfit_prediction)
    // This shows how much the pre-fit MC over/under-shoots data
    double normPrePass = nDataPass * (nExpPrePass / nExpPostPass);
    double normPreFail = nDataFail * (nExpPreFail / nExpPostFail);

    std::cout << "=== PRE-FIT PLOT: sfVar = " << sfVar->getVal() << " ===" << std::endl;
    std::cout << "Post-fit expected: pass=" << nExpPostPass << ", fail=" << nExpPostFail << std::endl;
    std::cout << "Pre-fit expected:  pass=" << nExpPrePass << ", fail=" << nExpPreFail << std::endl;
    std::cout << "Data events:       pass=" << nDataPass << ", fail=" << nDataFail << std::endl;
    std::cout << "Pre-fit norm:      pass=" << normPrePass << " (ratio=" << nExpPrePass/nExpPostPass
              << "), fail=" << normPreFail << " (ratio=" << nExpPreFail/nExpPostFail << ")" << std::endl;
    std::cout << "Post-fit SF was: " << postfitSFValue << ", Pre-fit SF: " << prefitSFValue << std::endl;

    TCanvas *prefitCanvas=new TCanvas("c_prefit","c_prefit",1100,500);
    prefitCanvas->SetTopMargin(0);
    prefitCanvas->SetBottomMargin(0);
    prefitCanvas->SetRightMargin(0);
    prefitCanvas->SetLeftMargin(0);
    prefitCanvas->Divide(2,1);

    for(int i=0; i<2; i++) {
      std::string statusName(i==0 ? "pass" : "fail");
      std::cout << "Plotting pre-fit for category: " << statusName << std::endl;
      double normPre = (i==0) ? normPrePass : normPreFail;
      std::cout << "Pre-fit normalization for " << statusName << ": " << normPre << std::endl;

      TPad *c=(TPad *)prefitCanvas->cd(i+1);
      c->SetTopMargin(0);
      c->SetBottomMargin(0);
      c->SetRightMargin(0);
      c->SetLeftMargin(0);

      TPad *p1 = new TPad("p1","p1",0.0,0.0,1.0,0.85);
      p1->SetRightMargin(0.05);
      p1->SetLeftMargin(0.12);
      p1->SetTopMargin(0.01);
      p1->SetBottomMargin(0.1);
      p1->Draw();
      p1->cd();

      RooPlot *frame=x.frame();
      data->plotOn(frame,RooFit::Name("data"),RooFit::Cut(("status==status::"+statusName).c_str()));

      pdf->plotOn(frame,
        RooFit::Slice(status,statusName.c_str()),
        RooFit::Name("totalexp"),
        RooFit::ProjWData(status, *data),
        RooFit::Normalization(normPre, RooAbsReal::NumEvent),
        RooFit::LineColor(1),
        RooFit::LineWidth(1),
        RooFit::FillStyle(1001),
        RooFit::FillColor(0),
        RooFit::MoveToBack());

      pdf->plotOn(frame,
        RooFit::Slice(status,statusName.c_str()),
        RooFit::Name("nonpoifit"),
        RooFit::ProjWData(status, *data),
        RooFit::Normalization(normPre, RooAbsReal::NumEvent),
        RooFit::Components(i==0 ? passNonPOIPDFs : failNonPOIPDFs),
        RooFit::FillColor(kGray),
        RooFit::LineColor(kGray),
        RooFit::FillStyle(1001),
        RooFit::DrawOption("f"),
        RooFit::MoveToBack());

      frame->Draw();
      frame->GetYaxis()->SetTitleOffset(1.5);
      frame->GetXaxis()->SetTitle("Kinematic discriminator");
      frame->GetYaxis()->SetTitle("Events");
      Float_t ymax(TMath::Max(passDataH->GetMaximum(),failDataH->GetMaximum())*1.5);
      Float_t xmin(frame->GetXaxis()->GetXmin()),xmax(frame->GetXaxis()->GetXmax());
      frame->GetYaxis()->SetRangeUser(0,ymax);

      TLatex *label= new TLatex();
      label->SetNDC();
      label->SetTextFont(42);
      label->SetTextSize(0.04);

      TString tagger_label = tagger;
      TString wp_lable = workingPoint_labels[workingPoint];
      TString jpt_label = i==0 ? "tagged jets " : "vetoed jets ";
      jpt_label += jetptRange_labels[jetptRange];
      label->DrawLatex(0.54,0.94, Form("#scale[0.95]{%.2f fb^{-1} (13.6 TeV)}",lumi));
      label->DrawLatex(0.18,0.94, "#bf{CMS} #it{Work in Progress}");
      label->DrawLatex(0.54,0.90, tagger_label);
      label->DrawLatex(0.54,0.86, wp_lable);
      label->DrawLatex(0.54,0.82, jpt_label);
      label->DrawLatex(0.18,0.70, Form("#bf{Pre-fit}  SF = %.4f", prefitSFValue));

      TLine *line=new TLine();
      line->SetLineStyle(9);
      for(Int_t k=1; k<=3; k++) {
        if(k<3)
          line->DrawLine(xmin+k*(xmax-xmin)/3.,0,xmin+k*(xmax-xmin)/3.,ymax/1.5);
        label->DrawLatex((2*(k-1)+1.)/6.,0.74,Form("#scale[1.0]{#it{=%d jets}}",k+1));
      }

      TLegend *leg=new TLegend(0.18,0.80,0.6,0.90);
      leg->SetNColumns(3);
      leg->AddEntry("data",      "Data",            "p");
      leg->AddEntry("totalexp",  sfVar->GetTitle(), "f");
      leg->AddEntry("nonpoifit", "udsg+c",          "f");
      leg->SetFillStyle(0);
      leg->SetTextFont(42);
      leg->SetBorderSize(0);
      leg->SetTextSize(0.035);
      leg->Draw();

      c->cd();
      TPad *p2 =new TPad("p2","p2",0.0,0.85,1.0,1.0);
      p2->SetBottomMargin(0.05);
      p2->SetRightMargin(0.05);
      p2->SetLeftMargin(0.12);
      p2->SetTopMargin(0.05);
      p2->SetGrid();
      p2->Draw();
      p2->cd();

      RooHist *hpull = frame->pullHist();
      if (!hpull) {
        std::cerr << "Error: pre-fit pullHist() returned null!" << std::endl;
      } else {
        RooPlot *pullFrame = x.frame();
        pullFrame->addPlotable((RooPlotable *)hpull,"P") ;
        pullFrame->Draw();
        pullFrame->GetYaxis()->SetTitle("Pull");
        pullFrame->GetYaxis()->SetTitleSize(0.2);
        pullFrame->GetYaxis()->SetLabelSize(0.2);
        pullFrame->GetXaxis()->SetTitleSize(0);
        pullFrame->GetXaxis()->SetLabelSize(0);
        pullFrame->GetYaxis()->SetTitleOffset(0.15);
        pullFrame->GetYaxis()->SetNdivisions(4);
        pullFrame->GetYaxis()->SetRangeUser(-3.1,3.1);
        pullFrame->GetXaxis()->SetTitleOffset(0.8);
      }
    }

    prefitCanvas->Modified();
    prefitCanvas->Update();
    prefitCanvas->SaveAs(saveResultIn+"_prefit.png");
    prefitCanvas->SaveAs(saveResultIn+"_prefit.pdf");
    prefitCanvas->Delete();

    // Restore post-fit SF value
    sfVar->setVal(postfitSFValue);
    sfVar->setError(postfitSFError);
  }

  // // Save post-fit yields to CSV
  // if(saveResultIn!="") {
  //   std::cout << "Saving post-fit yields to CSV" << std::endl;
  //   std::ifstream csvFileIn(saveResultIn + "_yields_postfit.csv");
  //   std::vector<std::string> csvLines;
  //   std::string line;
  //   bool firstLine = true;
  //   while(std::getline(csvFileIn, line)) {
  //     if(firstLine) {
  //       csvLines.push_back(line);
  //       firstLine = false;
  //     } else {
  //       csvLines.push_back(line.substr(0, line.find(",,,,"))); // Keep only up to pre-fit columns
  //     }
  //   }
  //   csvFileIn.close();

  //   std::ofstream csvFile(saveResultIn + "_yields.csv", std::ios::out);
  //   for(size_t l=0; l<csvLines.size(); l++) {
  //     if(l==0) {
  //       csvFile << csvLines[l] << "\n";
  //       continue;
  //     }
      
  //     std::string statusName = (csvLines[l].find("pass") != std::string::npos) ? "pass" : "fail";
  //     int bin = std::stoi(csvLines[l].substr(csvLines[l].find(",")+1, csvLines[l].find(",", csvLines[l].find(",")+1)));
  //     RooAbsPdf *catPdf = (statusName=="pass" ? finalPassPDF : finalFailPDF);
  //     RooAbsData *catData = data->reduce(("status==status::" + statusName).c_str());
      
  //     x.setRange("slice", x.getBinning().binLow(bin-1), x.getBinning().binHigh(bin-1));
      
  //     // Post-fit yields
  //     double postFit_b = 0, postFit_udsgc = 0;
  //     for(int j=0; j<passTemplates.GetEntriesFast(); j++) {
  //       RooAbsPdf *pdfComp = (RooAbsPdf*) (statusName=="pass" ? passPDFs[j] : failPDFs[j]);
  //       RooRealVar *countVar = (RooRealVar*) (statusName=="pass" ? passCounts[j] : failCounts[j]);
  //       double compYield = pdfComp->expectedEvents(RooArgSet(x)) * countVar->getVal() / catPdf->expectedEvents(RooArgSet(x));
  //       compYield *= catData->sumEntries(("status==status::" + statusName + " && x>=x.slice && x<x.slice").c_str()) / catData->sumEntries();
  //       if(j==0) postFit_b = compYield;
  //       else postFit_udsgc = compYield;
  //     }
  //     double postFit_total = postFit_b + postFit_udsgc;
      
  //     csvFile << csvLines[l] << "," << postFit_b << "," << postFit_udsgc << "," << postFit_total << "\n";
  //     delete catData;
  //   }
  //   csvFile.close();
  // }

  //free memory
  delete ll;

  //all done
  return result;
}

TTbarFracFitter::~TTbarFracFitter()
{

}
