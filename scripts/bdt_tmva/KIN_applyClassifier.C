#include <TFile.h>
#include <TTree.h>
#include <TKey.h>
#include <TMVA/Reader.h>
#include <TString.h>
#include <iostream>
#include <map>

// MAXJETS: maximum size your jet arrays ever have
static const int MAXJETS = 10;


// Build TMVA::Reader
TMVA::Reader* buildReader(const std::string& xmlPath,
                          float& close_mlj,        float& close_dphi,        float& close_deta,
                          float& close_lj2ll_dphi,  float& close_lj2ll_deta,
                          float& far_mlj,          float& far_dphi,          float& far_deta,
                          float& far_lj2ll_dphi,    float& far_lj2ll_deta,
                          float& j2ll_dphi,        float& j2ll_deta)
{
    TMVA::Reader* reader = new TMVA::Reader("Silent");

    // Register each input exactly as it appears in the XML
    reader->AddVariable("close_mlj",        &close_mlj);
    reader->AddVariable("close_dphi",       &close_dphi);
    reader->AddVariable("close_deta",       &close_deta);
    reader->AddVariable("close_lj2ll_dphi", &close_lj2ll_dphi);
    reader->AddVariable("close_lj2ll_deta", &close_lj2ll_deta);

    reader->AddVariable("far_mlj",          &far_mlj);
    reader->AddVariable("far_dphi",         &far_dphi);
    reader->AddVariable("far_deta",         &far_deta);
    reader->AddVariable("far_lj2ll_dphi",   &far_lj2ll_dphi);
    reader->AddVariable("far_lj2ll_deta",   &far_lj2ll_deta);

    reader->AddVariable("j2ll_dphi",        &j2ll_dphi);
    reader->AddVariable("j2ll_deta",        &j2ll_deta);

    reader->BookMVA("BDT", xmlPath.c_str());
    return reader;
}


// Main function: open input file, clone everything, add a "kindisc" branch with BDT score per jet.
void KIN_applyClassifier(const char* inputFile  = "/path/to/file.root",
                               const char* outputFile = "/path/to/output.root",
                               const char* xmlBase    = "output/bdt/KIN_MVA_Summer22_BDT")
{
    // Get input file and tree
    TFile* inFile = TFile::Open(inputFile, "READ");
    if (!inFile || inFile->IsZombie()) {
        std::cerr << "ERROR: Cannot open input file: " << inputFile << std::endl;
        return;
    }
    TTree* inTree = dynamic_cast<TTree*>(inFile->Get("Events"));
    if (!inTree) {
        std::cerr << "ERROR: Tree 'Events' not found in " << inputFile << std::endl;
        inFile->Close();
        return;
    }

    // Set branches for input tree
    int       njetpt;
    double    jetrank[MAXJETS];
    ULong64_t bdt_event_hash[MAXJETS];

    double close_mlj_d[MAXJETS],         close_dphi_d[MAXJETS],       close_deta_d[MAXJETS];
    double close_lj2ll_dphi_d[MAXJETS],  close_lj2ll_deta_d[MAXJETS];
    double far_mlj_d[MAXJETS],           far_dphi_d[MAXJETS],         far_deta_d[MAXJETS];
    double far_lj2ll_dphi_d[MAXJETS],    far_lj2ll_deta_d[MAXJETS];
    double j2ll_dphi_d[MAXJETS],         j2ll_deta_d[MAXJETS];

    inTree->SetBranchAddress("njetpt",          &njetpt);
    inTree->SetBranchAddress("jetrank",         jetrank);
    inTree->SetBranchAddress("bdt_event_hash",  bdt_event_hash);

    inTree->SetBranchAddress("close_mlj",       close_mlj_d);
    inTree->SetBranchAddress("close_dphi",      close_dphi_d);
    inTree->SetBranchAddress("close_deta",      close_deta_d);
    inTree->SetBranchAddress("close_lj2ll_dphi",close_lj2ll_dphi_d);
    inTree->SetBranchAddress("close_lj2ll_deta",close_lj2ll_deta_d);

    inTree->SetBranchAddress("far_mlj",         far_mlj_d);
    inTree->SetBranchAddress("far_dphi",        far_dphi_d);
    inTree->SetBranchAddress("far_deta",        far_deta_d);
    inTree->SetBranchAddress("far_lj2ll_dphi",  far_lj2ll_dphi_d);
    inTree->SetBranchAddress("far_lj2ll_deta",  far_lj2ll_deta_d);

    inTree->SetBranchAddress("j2ll_dphi",       j2ll_dphi_d);
    inTree->SetBranchAddress("j2ll_deta",       j2ll_deta_d);

    // Build TMVA Readers for each (rank, split) combination
    std::map<std::string, TMVA::Reader*> readers;
    float close_mlj_f,        close_dphi_f,        close_deta_f;
    float close_lj2ll_dphi_f, close_lj2ll_deta_f;
    float far_mlj_f,          far_dphi_f,          far_deta_f;
    float far_lj2ll_dphi_f,   far_lj2ll_deta_f;
    float j2ll_dphi_f,        j2ll_deta_f;

    for (const auto& rank : {"leading", "subleading", "others"}) {
        for (int split = 0; split <= 1; ++split) {
            TString xmlPath = Form("%s/%s/split%d/TMVAClassification_BDT.weights.xml",
                                   xmlBase, rank, split);
            TString key     = Form("%s_split%d", rank, split);
            readers[key.Data()] = buildReader(
                std::string(xmlPath.Data()),
                close_mlj_f,        close_dphi_f,        close_deta_f,
                close_lj2ll_dphi_f, close_lj2ll_deta_f,
                far_mlj_f,          far_dphi_f,          far_deta_f,
                far_lj2ll_dphi_f,   far_lj2ll_deta_f,
                j2ll_dphi_f,        j2ll_deta_f
            );
        }
    }

    // Create output file and copy everything except “Events”
    TFile* outFile = TFile::Open(outputFile, "RECREATE");
    if (!outFile || outFile->IsZombie()) {
        std::cerr << "ERROR: Cannot create output file: " << outputFile << std::endl;
        for (auto& p : readers) delete p.second;
        inFile->Close();
        return;
    }
    TIter nextKey(inFile->GetListOfKeys());
    TKey* key;
    while ((key = static_cast<TKey*>(nextKey()))) {
        TString name = key->GetName();
        if (name != "Events") {
            inFile->cd();
            TObject* obj = key->ReadObj();
            outFile->cd();
            obj->Write();
            delete obj;
        }
    }
    outFile->cd();

    // If there is already a branch named "kindisc", deactivate it so we can replace it
    inTree->SetBranchStatus("kindisc", 0);
    // Clone the “Events” tree structure (0 entries, just the structure) 
    TTree* clonedTree = inTree->CloneTree(0);
    if (!clonedTree) {
        std::cerr << "ERROR: CloneTree(0) failed for 'Events'." << std::endl;
        for (auto& p : readers) delete p.second;
        inFile->Close();
        outFile->Close();
        return;
    }

    // Add the new “kindisc” branch as a fixed‐size float array
    float BDT_score[MAXJETS];
    // Leaf‐list: always allocate 10 floats, regardless of njetpt
    // clonedTree->Branch("kindisc", BDT_score, Form("kindisc[%d]/F", MAXJETS));

    // Dynamic allocation based on njetpt
    clonedTree->Branch("kindisc", BDT_score, "kindisc[njetpt]/F");


    // Loop over events, compute BDT_score[j] for j < njetpt, fill clonedTree
    Long64_t nentries = inTree->GetEntries();
    for (Long64_t i = 0; i < nentries; ++i) {
        inTree->GetEntry(i);

        // Initialize all slots of kindisc to a default value (-999). 
        for (int k = 0; k < MAXJETS; ++k) {
            BDT_score[k] = -999.0f;
        }

        // For each jet up to njetpt (but no more than MAXJETS), compute BDT:
        for (int j = 0; j < njetpt && j < MAXJETS; ++j) {
            // Copy doubles into float variables for TMVA:
            close_mlj_f        = static_cast<float>(close_mlj_d[j]);
            close_dphi_f       = static_cast<float>(close_dphi_d[j]);
            close_deta_f       = static_cast<float>(close_deta_d[j]);
            close_lj2ll_dphi_f = static_cast<float>(close_lj2ll_dphi_d[j]);
            close_lj2ll_deta_f = static_cast<float>(close_lj2ll_deta_d[j]);

            far_mlj_f          = static_cast<float>(far_mlj_d[j]);
            far_dphi_f         = static_cast<float>(far_dphi_d[j]);
            far_deta_f         = static_cast<float>(far_deta_d[j]);
            far_lj2ll_dphi_f   = static_cast<float>(far_lj2ll_dphi_d[j]);
            far_lj2ll_deta_f   = static_cast<float>(far_lj2ll_deta_d[j]);

            j2ll_dphi_f        = static_cast<float>(j2ll_dphi_d[j]);
            j2ll_deta_f        = static_cast<float>(j2ll_deta_d[j]);

            TString rankStr;
            if      (jetrank[j] == 0)  rankStr = "leading";
            else if (jetrank[j] == 1)  rankStr = "subleading";
            else                       rankStr = "others";
            int split = static_cast<int>(bdt_event_hash[j] % 2);
            TString keyName = Form("%s_split%d", rankStr.Data(), split);

            BDT_score[j] = readers[keyName.Data()]->EvaluateMVA("BDT");
        }

        // Fill clonedTree.  All original branches + our new “kindisc” should get written.
        clonedTree->Fill();
    }

    // Write the cloned tree (with new branch) to output
    clonedTree->Write();

    // Clean up and close files
    outFile->Close();
    inFile->Close();
    for (auto& pair : readers) {
        delete pair.second;
    }

    std::cout << "Finished. Output written to: " << outputFile << std::endl;
}
