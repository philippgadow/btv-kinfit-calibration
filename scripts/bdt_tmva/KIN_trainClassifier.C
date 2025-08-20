#include <cstdlib>
#include <iostream>
#include <map>
#include <string>

#include "TMath.h"
#include "TChain.h"
#include "TFile.h"
#include "TTree.h"
#include "TLeaf.h"
#include "TBranch.h"
#include "TString.h"
#include "TObjString.h"
#include "TSystem.h"
#include "TROOT.h"
#include "TSystem.h"
#include "TSystemDirectory.h"
#include "TMVA/Config.h"

#if not defined(__CINT__) || defined(__MAKECINT__)
#include "TMVA/Factory.h"
#include "TMVA/Tools.h"
#include "TMVA/MethodCategory.h"
#include "TMVA/DataLoader.h"
#endif

using namespace std;

enum JETRANK{LEAD,SUBLEAD,OTHER, INCLUSIVE=10000};


void flatten_and_clean_tree_dynamic(TFile *fin, TTree *oldtree) {
    // Detect dynamic array size from one array variable
    TLeaf *leaf = oldtree->GetLeaf("far_mlj");
    TString title = leaf->GetTitle();  // e.g., "far_mlj[7]/D"
    int N = 0;
    if (title.Contains("[")) {
        Ssiz_t start = title.Index("[") + 1;
        Ssiz_t end = title.Index("]");
        TString size_str = title(start, end - start);
        N = size_str.Atoi();
    } else {
        std::cerr << "Cannot determine array size from leaf title!" << std::endl;
        return;
    }

    // const int MAX_ARRAY_SIZE = 100;  // Or whatever is safe for your data
    // N = MAX_ARRAY_SIZE;
    std::cout << "Detected array length: " << N << std::endl;

    // Input arrays and scalar
    std::vector<ULong64_t> bdt_event_hash(N);
    std::vector<Double_t> close_mlj(N), close_dphi(N), close_deta(N);
    std::vector<Double_t> close_lj2ll_dphi(N), close_lj2ll_deta(N);
    std::vector<Double_t> far_mlj(N), far_dphi(N), far_deta(N);
    std::vector<Double_t> far_lj2ll_dphi(N), far_lj2ll_deta(N);
    std::vector<Double_t> j2ll_dphi(N), j2ll_deta(N);
    std::vector<Float_t> jetpt(N);
    std::vector<Double_t> flavour(N), jetrank(N);
    Double_t weight_scalar;

    // Set input branch addresses
    oldtree->SetBranchAddress("bdt_event_hash", bdt_event_hash.data());
    oldtree->SetBranchAddress("close_mlj", close_mlj.data());
    oldtree->SetBranchAddress("close_dphi", close_dphi.data());
    oldtree->SetBranchAddress("close_deta", close_deta.data());
    oldtree->SetBranchAddress("close_lj2ll_dphi", close_lj2ll_dphi.data());
    oldtree->SetBranchAddress("close_lj2ll_deta", close_lj2ll_deta.data());
    oldtree->SetBranchAddress("far_mlj", far_mlj.data());
    oldtree->SetBranchAddress("far_dphi", far_dphi.data());
    oldtree->SetBranchAddress("far_deta", far_deta.data());
    oldtree->SetBranchAddress("far_lj2ll_dphi", far_lj2ll_dphi.data());
    oldtree->SetBranchAddress("far_lj2ll_deta", far_lj2ll_deta.data());
    oldtree->SetBranchAddress("j2ll_dphi", j2ll_dphi.data());
    oldtree->SetBranchAddress("j2ll_deta", j2ll_deta.data());
    oldtree->SetBranchAddress("jetpt", jetpt.data());
    oldtree->SetBranchAddress("flavour", flavour.data());
    oldtree->SetBranchAddress("jetrank", jetrank.data());
    oldtree->SetBranchAddress("weight", &weight_scalar);

    // Output file and tree
    TFile *fout = new TFile("output/bdt/bdt_tmva_training_tree.root", "RECREATE");
    TTree *newtree = new TTree("Events", "Flattened with all variables");

    // Output scalars
    ULong64_t out_bdt_event_hash;
    Double_t out_close_mlj, out_close_dphi, out_close_deta;
    Double_t out_close_lj2ll_dphi, out_close_lj2ll_deta;
    Double_t out_far_mlj, out_far_dphi, out_far_deta;
    Double_t out_far_lj2ll_dphi, out_far_lj2ll_deta;
    Double_t out_j2ll_dphi, out_j2ll_deta;
    Float_t out_jetpt;
    Double_t out_flavour, out_jetrank;
    Double_t out_weight;

    // Output branches
    newtree->Branch("bdt_event_hash", &out_bdt_event_hash);
    newtree->Branch("close_mlj", &out_close_mlj);
    newtree->Branch("close_dphi", &out_close_dphi);
    newtree->Branch("close_deta", &out_close_deta);
    newtree->Branch("close_lj2ll_dphi", &out_close_lj2ll_dphi);
    newtree->Branch("close_lj2ll_deta", &out_close_lj2ll_deta);
    newtree->Branch("far_mlj", &out_far_mlj);
    newtree->Branch("far_dphi", &out_far_dphi);
    newtree->Branch("far_deta", &out_far_deta);
    newtree->Branch("far_lj2ll_dphi", &out_far_lj2ll_dphi);
    newtree->Branch("far_lj2ll_deta", &out_far_lj2ll_deta);
    newtree->Branch("j2ll_dphi", &out_j2ll_dphi);
    newtree->Branch("j2ll_deta", &out_j2ll_deta);
    newtree->Branch("jetpt", &out_jetpt);
    newtree->Branch("flavour", &out_flavour);
    newtree->Branch("jetrank", &out_jetrank);
    newtree->Branch("weight", &out_weight);

    // Loop over entries
    Long64_t nentries = oldtree->GetEntries();
    for (Long64_t i = 0; i < nentries; ++i) {
        oldtree->GetEntry(i);
        for (int j = 0; j < N; ++j) {
            if (
                std::isnan(close_mlj[j]) || std::isnan(close_dphi[j]) || std::isnan(close_deta[j]) ||
                std::isnan(close_lj2ll_dphi[j]) || std::isnan(close_lj2ll_deta[j]) ||
                std::isnan(far_mlj[j]) || std::isnan(far_dphi[j]) || std::isnan(far_deta[j]) ||
                std::isnan(far_lj2ll_dphi[j]) || std::isnan(far_lj2ll_deta[j]) ||
                std::isnan(j2ll_dphi[j]) || std::isnan(j2ll_deta[j]) ||
                std::isnan(jetpt[j]) || std::isnan(flavour[j]) || std::isnan(jetrank[j])
            ) continue;

            out_bdt_event_hash = bdt_event_hash[j];
            out_close_mlj = close_mlj[j];
            out_close_dphi = close_dphi[j];
            out_close_deta = close_deta[j];
            out_close_lj2ll_dphi = close_lj2ll_dphi[j];
            out_close_lj2ll_deta = close_lj2ll_deta[j];
            out_far_mlj = far_mlj[j];
            out_far_dphi = far_dphi[j];
            out_far_deta = far_deta[j];
            out_far_lj2ll_dphi = far_lj2ll_dphi[j];
            out_far_lj2ll_deta = far_lj2ll_deta[j];
            out_j2ll_dphi = j2ll_dphi[j];
            out_j2ll_deta = j2ll_deta[j];
            out_jetpt = jetpt[j];
            out_flavour = flavour[j];
            out_jetrank = jetrank[j];
            out_weight = weight_scalar;

            newtree->Fill();
        }
    }

    fout->cd();
    newtree->Write();
    fout->Close();
}


void KIN_trainClassifier(TString inputFile="", TString campaign="", Int_t jetRank=LEAD, Int_t split=-1)
{
  gSystem->ExpandPathName(inputFile);
  TString wgtsDir_name = "$PWD/output/bdt/KIN_MVA_" + campaign + "_BDT";
  TString wgtsDir(wgtsDir_name);
  gSystem->ExpandPathName(wgtsDir);
  TMVA::gConfig().GetIONames().fWeightFileDir = wgtsDir;
  if(jetRank==LEAD)         TMVA::gConfig().GetIONames().fWeightFileDir += "/leading/";
  else if(jetRank==SUBLEAD) TMVA::gConfig().GetIONames().fWeightFileDir += "/subleading/";
  else if(jetRank==OTHER)   TMVA::gConfig().GetIONames().fWeightFileDir += "/others/";
  else                      TMVA::gConfig().GetIONames().fWeightFileDir += "/inclusive/";
  TString split_str = "";
  if (split >= 0) {
    split_str = Form("split%d", split);
    TMVA::gConfig().GetIONames().fWeightFileDir += split_str + "/";
  }
  cout << "Output dir set to: " << TMVA::gConfig().GetIONames().fWeightFileDir << endl;
  gSystem->Exec("mkdir -p "+TMVA::gConfig().GetIONames().fWeightFileDir);

  // This loads the library
  TMVA::Tools::Instance();
  std::cout << std::endl;
  std::cout << "==> Start TMVAClassification" << std::endl;

  // Create a ROOT output file where TMVA will store ntuples, histograms, etc.
  TString outfileName = "output/bdt/";
  if(jetRank==LEAD)         outfileName += "TMVA_BDT_Summer" + campaign + "leading" + split_str + ".root";
  else if(jetRank==SUBLEAD) outfileName += "TMVA_BDT_Summer" + campaign + "subleading" + split_str + ".root";
  else if(jetRank==OTHER)   outfileName += "TMVA_BDT_Summer" + campaign + "others" + split_str + ".root";
  else                      outfileName += "TMVA_BDT_Summer" + campaign + "inclusive" + split_str + ".root";
  TFile* outputFile = TFile::Open( outfileName, "RECREATE" );
  cout << "Create Factory" << endl;
  TMVA::Factory *factory = new TMVA::Factory("TMVAClassification", outputFile, "!V:!Silent:Color:DrawProgressBar:Transformations=I;D;P;G,D:AnalysisType=Classification");
  cout << "Create DataLoader" << endl;
  TMVA::DataLoader *dataloader=new TMVA::DataLoader("");
  // You can add so-called "Spectator variables", which are not used in the MVA training
  // factory->AddSpectator( "spec1 := var1*2",  "Spectator 1", "units", 'F' );


  // Open and load input files from TTbarEventAnalysis step
  TFile *inF_unprocessed=TFile::Open(inputFile);
  // The 'kin' ttree we will load has one entry per jet (so don't think in terms of events)
  TTree *t_unprocessed=(TTree *)inF_unprocessed->Get("Events");
  cout << "Number of events in input file \'kin\' tree: " << t_unprocessed->GetEntries() << endl;
  // preprocess file and tree after cleaning
  flatten_and_clean_tree_dynamic(inF_unprocessed, t_unprocessed);
  TFile *inF=TFile::Open("output/bdt/bdt_tmva_training_tree.root");
  TTree *t=(TTree *)inF->Get("Events");
  inF_unprocessed->Close();

  // Load tree and clean it from entries with NaN
  typedef struct MyEventInfoBranches_t
  {
    Float_t Jet_pt[100];
    Double_t Jet_flavour[100];
    Double_t Jet_rank[100];
    Double_t close_mlj[100];
    Int_t nJet;
  } evinit;
  MyEventInfoBranches_t ev;
  t->SetBranchAddress("jetpt",          ev.Jet_pt);
  t->SetBranchAddress("flavour",        ev.Jet_flavour);
  t->SetBranchAddress("jetrank",        ev.Jet_rank);
  t->SetBranchAddress("close_mlj",      ev.close_mlj);
  // Each entry in the ttree is for a single jet in the event
  for(int i=0; i<t->GetEntries(); ++i){
    t->GetEntry(i);
    cout << "i: " << i << " , pT: " << ev.Jet_pt[0] << " , flavour: " << ev.Jet_flavour[0] << " , jetrank: " << ev.Jet_rank[0] << " , close_mlj: " << ev.close_mlj[0] << endl;
    // only print first 10 events
    if (i > 10) break;
  }

  outputFile->cd();
  // Divide input into signal and background
  TString jetRankCut("");
  if(jetRank!=OTHER)      {
    jetRankCut += " && jetrank==";
    jetRankCut += jetRank;
  }
  else if(jetRank==OTHER) {
    jetRankCut += " && jetrank>=";
    jetRankCut += jetRank;
  }
  TString splitCut("");
  if (split >= 0) {
    splitCut += " && bdt_event_hash%2==";
    splitCut += split;
  }

  // Require event passes nominal preselection (weight>0) 
  // "flavour" branch is filled with the flavour of the selected jet in the event with the lowest pT
  TCut sigCut("abs(flavour)==5 && weight>0 " + jetRankCut + splitCut);
  TCut bkgCut("abs(flavour)!=5 && weight>0 " + jetRankCut + splitCut);
  cout << "sigCut: " << sigCut << endl;
  cout << "bkgCut: " << bkgCut << endl;
  dataloader->SetInputTrees(t,sigCut,bkgCut);
  dataloader->GetDataSetInfo();

  //use common weight in the events
  dataloader->SetSignalWeightExpression("weight");
  dataloader->SetBackgroundWeightExpression("weight");

  //define variables for the training

  dataloader->AddVariable( "close_mlj",   "M(close lepton,jet)"                            "GeV", 'F' );
  dataloader->AddVariable( "close_dphi",  "#Delta#phi(close lepton,jet)"                   "rad", 'F' );
  dataloader->AddVariable( "close_deta",  "#Delta#eta(close lepton,jet)"                   "",    'F' );
  dataloader->AddVariable( "close_lj2ll_dphi",    "#Delta#phi(close lepton+jet,dilepton)"                     "rad", 'F' );
  dataloader->AddVariable( "close_lj2ll_deta",    "#Delta#eta(close lepton+jet,dilepton)"                     "",    'F' );

  dataloader->AddVariable( "far_mlj",     "M(far lepton,jet)"                              "GeV", 'F' );
  dataloader->AddVariable( "far_dphi",    "#Delta#phi(far lepton,jet)"                     "rad", 'F' );
  dataloader->AddVariable( "far_deta",    "#Delta#eta(far lepton,jet)"                     "",    'F' );
  dataloader->AddVariable( "far_lj2ll_dphi",    "#Delta#phi(far lepton+jet,dilepton)"                     "rad", 'F' );
  dataloader->AddVariable( "far_lj2ll_deta",    "#Delta#eta(far lepton+jet,dilepton)"                     "",    'F' );

  dataloader->AddVariable( "j2ll_dphi",     "#Delta#phi(dilepton,jet)",                      "rad", 'F' );
  dataloader->AddVariable( "j2ll_deta",     "#Delta#eta(dilepton,jet)",                      "",    'F' );

  // Apply additional cuts on the signal and background samples (can be different)
  TCut mycuts = "";
  TCut mycutb = "";
  std::stringstream SplitOptionString;
  SplitOptionString <<":SplitMode=Random:NormMode=NumEvents:!V";
  cout << "MVA options: " << SplitOptionString.str() << endl;
  dataloader->PrepareTrainingAndTestTree( mycuts, mycutb, SplitOptionString.str() );

  cout << "Booking MVA methods . . . " << endl;

  // ---- Book MVA methods
  factory->BookMethod(dataloader, TMVA::Types::kBDT, "BDT","NTrees=1000:BoostType=Grad:MinNodeSize=5%:MaxDepth=3:Shrinkage=1.0:NegWeightTreatment=Pray");

  // ---- Now you can optimize the setting (configuration) of the MVAs using the set of training events
  // factory->OptimizeAllMethods("SigEffAt001","Scan");
  // factory->OptimizeAllMethods("ROCIntegral","FitGA");

  cout << "Training . . . . " << endl;
  factory->TrainAllMethods();
  cout << "Testing . . . . " << endl;
  factory->TestAllMethods();
  cout << "Evaluating . . . . " << endl;
  factory->EvaluateAllMethods();

  // Save the output
  outputFile->Close();

  std::cout << "==> Wrote root file: " << outputFile->GetName() << std::endl;
  std::cout << "==> TMVAClassification is done!" << std::endl;
  std::cout << " ==> Weights are stored in " << TMVA::gConfig().GetIONames().fWeightFileDir << std::endl;
  delete factory;
  delete dataloader;
  cout << "deleted factory and dataloader" << endl;
  return;
}
