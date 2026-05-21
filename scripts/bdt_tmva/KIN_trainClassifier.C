#include <cstdlib>
#include <iostream>
#include <map>
#include <string>
#include <algorithm>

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
#include "TSystemDirectory.h"
#include "TMVA/Config.h"
#include "TTreeReader.h"
#include "TTreeReaderArray.h"
#include "TTreeReaderValue.h"

#if not defined(__CINT__) || defined(__MAKECINT__)
#include "TMVA/Factory.h"
#include "TMVA/Tools.h"
#include "TMVA/MethodCategory.h"
#include "TMVA/DataLoader.h"
#endif

using namespace std;

enum JETRANK{LEAD,SUBLEAD,OTHER, INCLUSIVE=10000};

static const char* rankName(Int_t r){
  return r==LEAD ? "leading" : r==SUBLEAD ? "subleading" : r==OTHER ? "others" : "inclusive";
}

void flatten_and_clean_tree_reader(TTree* t_in, const TString& out_path) {
  gSystem->Exec("mkdir -p " + gSystem->GetDirName(out_path));
  TFile* fout = TFile::Open(out_path, "RECREATE");
  TTree* out  = new TTree("Events", "Flattened with all variables");

  // Input readers. Match on disk types. You already verified that jetpt is Float_t.
  TTreeReader r(t_in);
  TTreeReaderArray<ULong64_t> bdt_event_hash(r, "bdt_event_hash");

  TTreeReaderArray<double> close_mlj(r, "close_mlj");
  TTreeReaderArray<double> close_dphi(r, "close_dphi");
  TTreeReaderArray<double> close_deta(r, "close_deta");
  TTreeReaderArray<double> close_lj2ll_dphi(r, "close_lj2ll_dphi");
  TTreeReaderArray<double> close_lj2ll_deta(r, "close_lj2ll_deta");

  TTreeReaderArray<double> far_mlj(r, "far_mlj");
  TTreeReaderArray<double> far_dphi(r, "far_dphi");
  TTreeReaderArray<double> far_deta(r, "far_deta");
  TTreeReaderArray<double> far_lj2ll_dphi(r, "far_lj2ll_dphi");
  TTreeReaderArray<double> far_lj2ll_deta(r, "far_lj2ll_deta");

  TTreeReaderArray<double> j2ll_dphi(r, "j2ll_dphi");
  TTreeReaderArray<double> j2ll_deta(r, "j2ll_deta");

  TTreeReaderArray<float>  jetpt(r, "jetpt");     // Float_t in the file
  TTreeReaderArray<double> flavour(r, "flavour");
  TTreeReaderArray<double> jetrank(r, "jetrank");

  TTreeReaderValue<double> weight(r, "weight");

  // Output scalars
  ULong64_t out_hash = 0;
  double out_close_mlj = 0, out_close_dphi = 0, out_close_deta = 0;
  double out_close_lj2ll_dphi = 0, out_close_lj2ll_deta = 0;
  double out_far_mlj = 0, out_far_dphi = 0, out_far_deta = 0;
  double out_far_lj2ll_dphi = 0, out_far_lj2ll_deta = 0;
  double out_j2ll_dphi = 0, out_j2ll_deta = 0;
  float  out_jetpt = 0;
  double out_flavour = 0, out_jetrank = 0, out_weight = 0;

  out->Branch("bdt_event_hash",   &out_hash);
  out->Branch("close_mlj",        &out_close_mlj);
  out->Branch("close_dphi",       &out_close_dphi);
  out->Branch("close_deta",       &out_close_deta);
  out->Branch("close_lj2ll_dphi", &out_close_lj2ll_dphi);
  out->Branch("close_lj2ll_deta", &out_close_lj2ll_deta);
  out->Branch("far_mlj",          &out_far_mlj);
  out->Branch("far_dphi",         &out_far_dphi);
  out->Branch("far_deta",         &out_far_deta);
  out->Branch("far_lj2ll_dphi",   &out_far_lj2ll_dphi);
  out->Branch("far_lj2ll_deta",   &out_far_lj2ll_deta);
  out->Branch("j2ll_dphi",        &out_j2ll_dphi);
  out->Branch("j2ll_deta",        &out_j2ll_deta);
  out->Branch("jetpt",            &out_jetpt);
  out->Branch("flavour",          &out_flavour);
  out->Branch("jetrank",          &out_jetrank);
  out->Branch("weight",           &out_weight);

  auto sz = [&](const auto& arr){ return static_cast<int>(arr.GetSize()); };

  while (r.Next()) {
    // use the minimum across arrays to keep indices aligned
    int n = std::min({
      sz(bdt_event_hash),
      sz(close_mlj), sz(close_dphi), sz(close_deta),
      sz(close_lj2ll_dphi), sz(close_lj2ll_deta),
      sz(far_mlj), sz(far_dphi), sz(far_deta),
      sz(far_lj2ll_dphi), sz(far_lj2ll_deta),
      sz(j2ll_dphi), sz(j2ll_deta),
      sz(jetpt), sz(flavour), sz(jetrank)
    });

    for (int j = 0; j < n; ++j) {
      // skip NaNs
      if (std::isnan(close_mlj[j])        || std::isnan(close_dphi[j])     || std::isnan(close_deta[j]) ||
          std::isnan(close_lj2ll_dphi[j]) || std::isnan(close_lj2ll_deta[j]) ||
          std::isnan(far_mlj[j])          || std::isnan(far_dphi[j])       || std::isnan(far_deta[j]) ||
          std::isnan(far_lj2ll_dphi[j])   || std::isnan(far_lj2ll_deta[j]) ||
          std::isnan(j2ll_dphi[j])        || std::isnan(j2ll_deta[j]) ||
          std::isnan(jetpt[j])            || std::isnan(flavour[j])        || std::isnan(jetrank[j])) {
        continue;
      }

      out_hash            = bdt_event_hash[j];
      out_close_mlj       = close_mlj[j];
      out_close_dphi      = close_dphi[j];
      out_close_deta      = close_deta[j];
      out_close_lj2ll_dphi= close_lj2ll_dphi[j];
      out_close_lj2ll_deta= close_lj2ll_deta[j];

      out_far_mlj         = far_mlj[j];
      out_far_dphi        = far_dphi[j];
      out_far_deta        = far_deta[j];
      out_far_lj2ll_dphi  = far_lj2ll_dphi[j];
      out_far_lj2ll_deta  = far_lj2ll_deta[j];

      out_j2ll_dphi       = j2ll_dphi[j];
      out_j2ll_deta       = j2ll_deta[j];

      out_jetpt           = jetpt[j];
      out_flavour         = flavour[j];
      out_jetrank         = jetrank[j];
      out_weight          = *weight;

      out->Fill();
    }
  }

  fout->cd();
  out->Write();
  fout->Close();
}

/** Your original KIN_trainClassifier, with two small changes
    1. call the TTreeReader based flattener
    2. bind scalars when reading the flattened tree
*/
void KIN_trainClassifier(TString inputFile="", TString campaign="", Int_t jetRank=LEAD, Int_t split=-1, TString outDir="output/bdt")
{
  gSystem->ExpandPathName(inputFile);
  gSystem->ExpandPathName(outDir);
  gSystem->Exec("mkdir -p " + outDir);
  TString wgtsDir = outDir + "/KIN_MVA_" + campaign + "_BDT";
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

  TMVA::Tools::Instance();
  cout << "\n==> Start TMVAClassification" << endl;

  TString outfileName = outDir + "/";
  if(jetRank==LEAD)         outfileName += "TMVA_BDT_Summer" + campaign + "leading" + split_str + ".root";
  else if(jetRank==SUBLEAD) outfileName += "TMVA_BDT_Summer" + campaign + "subleading" + split_str + ".root";
  else if(jetRank==OTHER)   outfileName += "TMVA_BDT_Summer" + campaign + "others" + split_str + ".root";
  else                      outfileName += "TMVA_BDT_Summer" + campaign + "inclusive" + split_str + ".root";
  TFile* outputFile = TFile::Open(outfileName, "RECREATE");

  cout << "Create Factory" << endl;
  TMVA::Factory *factory = new TMVA::Factory("TMVAClassification", outputFile, "!V:!Silent:Color:DrawProgressBar:Transformations=I;D;P;G,D:AnalysisType=Classification");
  cout << "Create DataLoader" << endl;
  TMVA::DataLoader *dataloader=new TMVA::DataLoader("");

  // Input, flatten
  TFile *inF_unprocessed=TFile::Open(inputFile);
  TTree *t_unprocessed=(TTree *)inF_unprocessed->Get("Events");
  cout << "Number of events in input file 'kin' tree: " << t_unprocessed->GetEntries() << endl;

  // pick a unique temp file per run, include era, rank, split, and PID
  TString rankStr  = rankName(jetRank);
  TString splitStr = split >= 0 ? Form("split%d", split) : "nosplit";
  TString tmpFile  = Form("%s/bdt_tmva_training_tree_%s_%s_%s_%d.root",
                          outDir.Data(), campaign.Data(), rankStr.Data(), splitStr.Data(), gSystem->GetPid());

  // flatten
  flatten_and_clean_tree_reader(t_unprocessed, tmpFile);
  inF_unprocessed->Close();

  // read flattened tree
  TFile *inF = TFile::Open(tmpFile);
  TTree *t   = (TTree *)inF->Get("Events");

  Float_t  Jet_pt = 0;
  Double_t Jet_flavour = 0, Jet_rank = 0, Close_mlj = 0;
  Double_t Weight = 0, J2ll_dphi = 0, J2ll_deta = 0;
  Double_t Close_dphi = 0, Close_deta = 0, Close_lj2ll_dphi = 0, Close_lj2ll_deta = 0;
  Double_t Far_mlj = 0, Far_dphi = 0, Far_deta = 0, Far_lj2ll_dphi = 0, Far_lj2ll_deta = 0;
  ULong64_t Hash = 0;

  t->SetBranchAddress("jetpt",            &Jet_pt);
  t->SetBranchAddress("flavour",          &Jet_flavour);
  t->SetBranchAddress("jetrank",          &Jet_rank);
  t->SetBranchAddress("close_mlj",        &Close_mlj);
  t->SetBranchAddress("close_dphi",       &Close_dphi);
  t->SetBranchAddress("close_deta",       &Close_deta);
  t->SetBranchAddress("close_lj2ll_dphi", &Close_lj2ll_dphi);
  t->SetBranchAddress("close_lj2ll_deta", &Close_lj2ll_deta);
  t->SetBranchAddress("far_mlj",          &Far_mlj);
  t->SetBranchAddress("far_dphi",         &Far_dphi);
  t->SetBranchAddress("far_deta",         &Far_deta);
  t->SetBranchAddress("far_lj2ll_dphi",   &Far_lj2ll_dphi);
  t->SetBranchAddress("far_lj2ll_deta",   &Far_lj2ll_deta);
  t->SetBranchAddress("j2ll_dphi",        &J2ll_dphi);
  t->SetBranchAddress("j2ll_deta",        &J2ll_deta);
  t->SetBranchAddress("weight",           &Weight);
  t->SetBranchAddress("bdt_event_hash",   &Hash);

  // optional, inspect first few rows
  for (int i=0, n=t->GetEntries(); i<n && i<10; ++i) {
    t->GetEntry(i);
    cout << "i: " << i
         << " , pT: " << Jet_pt
         << " , flavour: " << Jet_flavour
         << " , jetrank: " << Jet_rank
         << " , close_mlj: " << Close_mlj
         << endl;
  }

  outputFile->cd();

  // Cuts
  TString jetRankCut("");
  if(jetRank!=OTHER)      { jetRankCut += " && jetrank=="; jetRankCut += jetRank; }
  else                    { jetRankCut += " && jetrank>="; jetRankCut += jetRank; }

  TString splitCut("");
  if (split >= 0) { splitCut += " && bdt_event_hash%2=="; splitCut += split; }

  TCut sigCut("abs(flavour)==5 && weight>0 " + jetRankCut + splitCut);
  TCut bkgCut("abs(flavour)!=5 && weight>0 " + jetRankCut + splitCut);
  cout << "sigCut: " << sigCut << endl;
  cout << "bkgCut: " << bkgCut << endl;

  dataloader->SetInputTrees(t, sigCut, bkgCut);
  dataloader->GetDataSetInfo();

  dataloader->SetSignalWeightExpression("weight");
  dataloader->SetBackgroundWeightExpression("weight");

  dataloader->AddVariable( "close_mlj",          "M(close lepton,jet)",                  "GeV", 'F' );
  dataloader->AddVariable( "close_dphi",         "#Delta#phi(close lepton,jet)",         "rad", 'F' );
  dataloader->AddVariable( "close_deta",         "#Delta#eta(close lepton,jet)",         "",    'F' );
  dataloader->AddVariable( "close_lj2ll_dphi",   "#Delta#phi(close lepton+jet,dilepton)","rad", 'F' );
  dataloader->AddVariable( "close_lj2ll_deta",   "#Delta#eta(close lepton+jet,dilepton)","",   'F' );

  dataloader->AddVariable( "far_mlj",            "M(far lepton,jet)",                    "GeV", 'F' );
  dataloader->AddVariable( "far_dphi",           "#Delta#phi(far lepton,jet)",           "rad", 'F' );
  dataloader->AddVariable( "far_deta",           "#Delta#eta(far lepton,jet)",           "",    'F' );
  dataloader->AddVariable( "far_lj2ll_dphi",     "#Delta#phi(far lepton+jet,dilepton)",  "rad", 'F' );
  dataloader->AddVariable( "far_lj2ll_deta",     "#Delta#eta(far lepton+jet,dilepton)",  "",   'F' );

  dataloader->AddVariable( "j2ll_dphi",          "#Delta#phi(dilepton,jet)",             "rad", 'F' );
  dataloader->AddVariable( "j2ll_deta",          "#Delta#eta(dilepton,jet)",             "",    'F' );

  TCut mycuts = "";
  TCut mycutb = "";
  std::stringstream SplitOptionString;
  SplitOptionString << ":SplitMode=Random:NormMode=NumEvents:!V";
  cout << "MVA options: " << SplitOptionString.str() << endl;

  dataloader->PrepareTrainingAndTestTree(mycuts, mycutb, SplitOptionString.str());

  cout << "Booking MVA methods . . . " << endl;
  factory->BookMethod(dataloader, TMVA::Types::kBDT, "BDT",
                      "NTrees=1000:BoostType=Grad:MinNodeSize=5%:MaxDepth=3:Shrinkage=1.0:NegWeightTreatment=Pray");

  cout << "Training . . . . " << endl;
  factory->TrainAllMethods();
  cout << "Testing . . . . " << endl;
  factory->TestAllMethods();
  cout << "Evaluating . . . . " << endl;
  factory->EvaluateAllMethods();

  outputFile->Close();
  // delete the temp file after training finishes, to keep the workspace tidy
  gSystem->Unlink(tmpFile);

  cout << "==> Wrote root file: " << outputFile->GetName() << endl;
  cout << "==> TMVAClassification is done!" << endl;
  cout << " ==> Weights are stored in " << TMVA::gConfig().GetIONames().fWeightFileDir << endl;
  delete factory;
  delete dataloader;
  cout << "deleted factory and dataloader" << endl;
}
