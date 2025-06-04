#include <TFile.h>
#include <TTree.h>
#include <TString.h>
#include <TSystemDirectory.h>
#include <TSystemFile.h>
#include <TList.h>
#include <TMVA/Reader.h>
#include <iostream>
#include <vector>
#include <map>

const int MAXJETS = 10;

TMVA::Reader* buildReader(const std::string& xmlPath, float& close_mlj, float& close_dphi, float& close_deta,
                          float& close_lj2ll_dphi, float& close_lj2ll_deta, float& far_mlj, float& far_dphi,
                          float& far_deta, float& far_lj2ll_dphi, float& far_lj2ll_deta, float& j2ll_dphi, float& j2ll_deta)
{
    TMVA::Reader* reader = new TMVA::Reader("Silent");

    reader->AddVariable("close_mlj", &close_mlj);
    reader->AddVariable("close_dphi", &close_dphi);
    reader->AddVariable("close_deta", &close_deta);
    reader->AddVariable("close_lj2ll_dphi", &close_lj2ll_dphi);
    reader->AddVariable("close_lj2ll_deta", &close_lj2ll_deta);
    reader->AddVariable("far_mlj", &far_mlj);
    reader->AddVariable("far_dphi", &far_dphi);
    reader->AddVariable("far_deta", &far_deta);
    reader->AddVariable("far_lj2ll_dphi", &far_lj2ll_dphi);
    reader->AddVariable("far_lj2ll_deta", &far_lj2ll_deta);
    reader->AddVariable("j2ll_dphi", &j2ll_dphi);
    reader->AddVariable("j2ll_deta", &j2ll_deta);

    reader->BookMVA("BDT", xmlPath.c_str());
    return reader;
}

void KIN_applyClassifier(const char* inputFile = "/path/to/file.root",
                          const char* outputFile = "/path/to/output.root",
                          const char* xmlBase = "output/bdt/KIN_MVA_Summer22_BDT")
{
    // Variable declarations
    int njetpt;
    double jetrank[MAXJETS];
    ULong64_t bdt_event_hash[MAXJETS];

    double weight;                               // event weight
    double flavour[MAXJETS];            // per‐jet flavour array
    double btagRobustParTAK4B[MAXJETS];            // per‐jet btag array
    double btagPNetB[MAXJETS];                     // per‐jet btag array

    double close_mlj[MAXJETS], close_dphi[MAXJETS], close_deta[MAXJETS];
    double close_lj2ll_dphi[MAXJETS], close_lj2ll_deta[MAXJETS];
    double far_mlj[MAXJETS], far_dphi[MAXJETS], far_deta[MAXJETS];
    double far_lj2ll_dphi[MAXJETS], far_lj2ll_deta[MAXJETS];
    double j2ll_dphi[MAXJETS], j2ll_deta[MAXJETS];

    float BDT_score[MAXJETS];

    // Initialize BDT_score array
    for (int k = 0; k < MAXJETS; ++k) {
        BDT_score[k] = -999.0f;
    }

    // Temporary float vars for TMVA reader
    float close_mlj_f, close_dphi_f, close_deta_f;
    float close_lj2ll_dphi_f, close_lj2ll_deta_f;
    float far_mlj_f, far_dphi_f, far_deta_f;
    float far_lj2ll_dphi_f, far_lj2ll_deta_f;
    float j2ll_dphi_f, j2ll_deta_f;

    // Set up TMVA readers per model
    std::map<std::string, TMVA::Reader*> readers;
    for (const auto& rank : {"leading", "subleading", "others"}) {
        for (int split = 0; split <= 1; ++split) {
            std::string path = Form("%s/%s/split%d/TMVAClassification_BDT.weights.xml", xmlBase, rank, split);
            std::string key = Form("%s_split%d", rank, split);
            readers[key] = buildReader(path,
                                       close_mlj_f, close_dphi_f, close_deta_f,
                                       close_lj2ll_dphi_f, close_lj2ll_deta_f,
                                       far_mlj_f, far_dphi_f, far_deta_f,
                                       far_lj2ll_dphi_f, far_lj2ll_deta_f,
                                       j2ll_dphi_f, j2ll_deta_f);
        }
    }

    // Open input
    TFile* inFile = TFile::Open(inputFile);
    TTree* inTree = (TTree*)inFile->Get("Events");
    
    inTree->SetBranchAddress("njetpt", &njetpt);
    inTree->SetBranchAddress("jetrank", jetrank);
    inTree->SetBranchAddress("bdt_event_hash", bdt_event_hash);

    inTree->SetBranchAddress("close_mlj", close_mlj);
    inTree->SetBranchAddress("close_dphi", close_dphi);
    inTree->SetBranchAddress("close_deta", close_deta);
    inTree->SetBranchAddress("close_lj2ll_dphi", close_lj2ll_dphi);
    inTree->SetBranchAddress("close_lj2ll_deta", close_lj2ll_deta);
    inTree->SetBranchAddress("far_mlj", far_mlj);
    inTree->SetBranchAddress("far_dphi", far_dphi);
    inTree->SetBranchAddress("far_deta", far_deta);
    inTree->SetBranchAddress("far_lj2ll_dphi", far_lj2ll_dphi);
    inTree->SetBranchAddress("far_lj2ll_deta", far_lj2ll_deta);
    inTree->SetBranchAddress("j2ll_dphi", j2ll_dphi);
    inTree->SetBranchAddress("j2ll_deta", j2ll_deta);

    // inTree->SetBranchAddress("weight",             &weight);
    // inTree->SetBranchAddress("btagRobustParTAK4B", btagRobustParTAK4B);
    // inTree->SetBranchAddress("btagPNetB",          btagPNetB);
    // inTree->SetBranchAddress("flavour",            flavour);

    inTree->SetBranchStatus("*", 1);

    // Output - Clone tree structure to preserve all branches
    TFile* outFile = TFile::Open(outputFile, "RECREATE");
    TTree* outTree = inTree->CloneTree(0);

    // outTree->Branch("weight",                 &weight,               "weight/D");
    // outTree->Branch("btagRobustParTAK4B",     btagRobustParTAK4B,    "btagRobustParTAK4B[njetpt]/D");
    // outTree->Branch("btagPNetB",              btagPNetB,             "btagPNetB[njetpt]/D");
    // outTree->Branch("flavour",                flavour,               "flavour[njetpt]/D");

    // Add the new kindisc branch to the cloned tree
    outTree->Branch("kindisc", BDT_score, "kindisc[njetpt]/F");

    Long64_t nentries = inTree->GetEntries();
    for (Long64_t i = 0; i < nentries; ++i) {
        inTree->GetEntry(i);

        // Reset unused array elements for this event
        for (int k = njetpt; k < MAXJETS; ++k) {
            BDT_score[k] = -999.0f;
        }

        for (int j = 0; j < njetpt && j < MAXJETS; ++j) {
            // Skip nan/invalid input if needed here

            // Convert to float
            close_mlj_f         = (float)close_mlj[j];
            close_dphi_f        = (float)close_dphi[j];
            close_deta_f        = (float)close_deta[j];
            close_lj2ll_dphi_f  = (float)close_lj2ll_dphi[j];
            close_lj2ll_deta_f  = (float)close_lj2ll_deta[j];
            far_mlj_f           = (float)far_mlj[j];
            far_dphi_f          = (float)far_dphi[j];
            far_deta_f          = (float)far_deta[j];
            far_lj2ll_dphi_f    = (float)far_lj2ll_dphi[j];
            far_lj2ll_deta_f    = (float)far_lj2ll_deta[j];
            j2ll_dphi_f         = (float)j2ll_dphi[j];
            j2ll_deta_f         = (float)j2ll_deta[j];

            // Determine model
            TString rank;
            if (jetrank[j] == 0)       rank = "leading";
            else if (jetrank[j] == 1)  rank = "subleading";
            else                       rank = "others";
            int split = bdt_event_hash[j] % 2;
            std::string key = Form("%s_split%d", rank.Data(), split);

            // Evaluate BDT
            BDT_score[j] = readers[key]->EvaluateMVA("BDT");
            std::cout << "Event " << i << ", Jet " << j << ": BDT_score = " << BDT_score[j] << std::endl;
        }

        // Copy the current event data to output tree by filling it
        outTree->Fill();
    }

    outTree->Write();
    outFile->Close();
    inFile->Close();

    // Clean up TMVA readers
    for (auto& pair : readers) {
        delete pair.second;
    }

    std::cout << "Finished. Output written to: " << outputFile << std::endl;
}