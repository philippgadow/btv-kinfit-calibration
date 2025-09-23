#include <TFile.h>
#include <TTree.h>
#include <TKey.h>
#include <TSystem.h>
#include <TString.h>
#include <TTreeReader.h>
#include <TTreeReaderArray.h>
#include <TTreeReaderValue.h>
#include <TMVA/Reader.h>
#include <TMVA/Tools.h>
#include <iostream>
#include <memory>
#include <algorithm>
#include <sstream>
#include <iomanip>
#include <cmath>
#include <vector>

// Wrapper class for safer TMVA::Reader management
class SafeTMVAReader {
private:
    std::unique_ptr<TMVA::Reader> reader;
    float close_mlj, close_dphi, close_deta;
    float close_lj2ll_dphi, close_lj2ll_deta;
    float far_mlj, far_dphi, far_deta;
    float far_lj2ll_dphi, far_lj2ll_deta;
    float j2ll_dphi, j2ll_deta;

public:
    SafeTMVAReader() : reader(nullptr) {
        // Initialize all variables to zero
        close_mlj = close_dphi = close_deta = 0.0f;
        close_lj2ll_dphi = close_lj2ll_deta = 0.0f;
        far_mlj = far_dphi = far_deta = 0.0f;
        far_lj2ll_dphi = far_lj2ll_deta = 0.0f;
        j2ll_dphi = j2ll_deta = 0.0f;
    }

    bool LoadFromXML(const std::string& xmlPath) {
        if (gSystem->AccessPathName(xmlPath.c_str())) {
            return false;
        }

        try {
            reader = std::make_unique<TMVA::Reader>("Silent");
            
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
            return true;
        } catch (const std::exception& e) {
            std::cerr << "Error loading TMVA reader from " << xmlPath << ": " << e.what() << std::endl;
            reader.reset();
            return false;
        }
    }

    float Evaluate(double close_mlj_d, double close_dphi_d, double close_deta_d,
                   double close_lj2ll_dphi_d, double close_lj2ll_deta_d,
                   double far_mlj_d, double far_dphi_d, double far_deta_d,
                   double far_lj2ll_dphi_d, double far_lj2ll_deta_d,
                   double j2ll_dphi_d, double j2ll_deta_d) {
        
        if (!reader) return -999.0f;

        // Copy inputs
        close_mlj = static_cast<float>(close_mlj_d);
        close_dphi = static_cast<float>(close_dphi_d);
        close_deta = static_cast<float>(close_deta_d);
        close_lj2ll_dphi = static_cast<float>(close_lj2ll_dphi_d);
        close_lj2ll_deta = static_cast<float>(close_lj2ll_deta_d);
        
        far_mlj = static_cast<float>(far_mlj_d);
        far_dphi = static_cast<float>(far_dphi_d);
        far_deta = static_cast<float>(far_deta_d);
        far_lj2ll_dphi = static_cast<float>(far_lj2ll_dphi_d);
        far_lj2ll_deta = static_cast<float>(far_lj2ll_deta_d);
        
        j2ll_dphi = static_cast<float>(j2ll_dphi_d);
        j2ll_deta = static_cast<float>(j2ll_deta_d);

        // Check for NaN values
        if (std::isnan(close_mlj) || std::isnan(close_dphi) || std::isnan(close_deta) ||
            std::isnan(close_lj2ll_dphi) || std::isnan(close_lj2ll_deta) ||
            std::isnan(far_mlj) || std::isnan(far_dphi) || std::isnan(far_deta) ||
            std::isnan(far_lj2ll_dphi) || std::isnan(far_lj2ll_deta) ||
            std::isnan(j2ll_dphi) || std::isnan(j2ll_deta)) {
            return -999.0f;
        }

        try {
            return reader->EvaluateMVA("BDT");
        } catch (const std::exception& e) {
            std::cerr << "Error evaluating MVA: " << e.what() << std::endl;
            return -999.0f;
        }
    }

    bool IsValid() const { return reader != nullptr; }
    
    ~SafeTMVAReader() {
        // Explicit cleanup
        reader.reset();
    }
};

template <typename... Ts>
static int min_all(Ts... vals) {
    return std::min({static_cast<int>(vals)...});
}

// Simple progress bar
static void print_progress(Long64_t i, Long64_t total) {
    static int last_pct = -1;
    if (total <= 0) return;
    int pct = static_cast<int>(((i + 1) * 100) / total);
    if (pct == last_pct) return;
    last_pct = pct;
    const int width = 50;
    int filled = (pct * width) / 100;
    std::ostringstream oss;
    oss << "\r[";
    for (int k = 0; k < width; ++k) oss << (k < filled ? '=' : ' ');
    oss << "] " << std::setw(3) << pct << "%";
    std::cout << oss.str() << std::flush;
    if (i + 1 == total) std::cout << std::endl;
}

void KIN_applyClassifier(const char* inputFile  = "/path/to/file.root",
                         const char* outputFile = "/path/to/output.root",
                         const char* xmlBase    = "output/bdt/KIN_MVA_Summer22_BDT",
                         bool crossApplySplits  = true)
{
    // Initialize TMVA Tools only once
    TMVA::Tools::Instance();

    TFile* inFile = TFile::Open(inputFile, "READ");
    if (!inFile || inFile->IsZombie()) {
        std::cerr << "ERROR: Cannot open input file: " << inputFile << std::endl;
        return;
    }

    TTree* inTree = dynamic_cast<TTree*>(inFile->Get("Events"));
    if (!inTree) {
        std::cerr << "ERROR: Tree 'Events' not found in " << inputFile << std::endl;
        inFile->Close();
        delete inFile;
        return;
    }

    // Prepare output file
    TFile* outFile = TFile::Open(outputFile, "RECREATE");
    if (!outFile || outFile->IsZombie()) {
        std::cerr << "ERROR: Cannot create output file: " << outputFile << std::endl;
        inFile->Close();
        delete inFile;
        return;
    }
    outFile->SetCompressionSettings(209);

    // Copy everything except Events
    TIter nextKey(inFile->GetListOfKeys());
    while (TKey* key = static_cast<TKey*>(nextKey())) {
        TString name = key->GetName();
        if (name == "Events") continue;
        inFile->cd();
        TObject* obj = key->ReadObj();
        if (obj) {
            outFile->cd();
            obj->Write();
            delete obj;
        }
    }

    // Handle existing kindisc branch
    inTree->SetBranchStatus("*", 1);
    if (inTree->GetBranch("kindisc")) {
        std::cout << "Note, input has an existing 'kindisc' branch, it will be replaced." << std::endl;
        inTree->SetBranchStatus("kindisc", 0);
    }

    // Create output tree structure
    outFile->cd();
    TTree* outTree = inTree->CloneTree(0, "fast");
    if (!outTree) {
        std::cerr << "ERROR: CloneTree failed" << std::endl;
        outFile->Close();
        inFile->Close();
        delete outFile;
        delete inFile;
        return;
    }

    // Re-enable all branches
    inTree->SetBranchStatus("*", 1);

    // Build readers using safer wrapper
    SafeTMVAReader readers[3][2];
    
    for (int split = 0; split <= 1; ++split) {
        for (int rank = 0; rank < 3; ++rank) {
            const char* rankName = rank == 0 ? "leading" : rank == 1 ? "subleading" : "others";
            TString xmlPath = Form("%s/%s/split%d/TMVAClassification_BDT.weights.xml", 
                                   xmlBase, rankName, split);
            
            if (!readers[rank][split].LoadFromXML(xmlPath.Data())) {
                std::cerr << "WARNING: Missing or invalid weights " << xmlPath << std::endl;
            }
        }
    }

    // Setup TTreeReader
    TTreeReader r(inTree);
    TTreeReaderValue<Int_t> njetpt(r, "njetpt");
    TTreeReaderArray<Double_t> jetrank(r, "jetrank");
    TTreeReaderArray<ULong64_t> bdt_event_hash(r, "bdt_event_hash");

    TTreeReaderArray<Double_t> close_mlj_d(r, "close_mlj");
    TTreeReaderArray<Double_t> close_dphi_d(r, "close_dphi");
    TTreeReaderArray<Double_t> close_deta_d(r, "close_deta");
    TTreeReaderArray<Double_t> close_lj2ll_dphi_d(r, "close_lj2ll_dphi");
    TTreeReaderArray<Double_t> close_lj2ll_deta_d(r, "close_lj2ll_deta");

    TTreeReaderArray<Double_t> far_mlj_d(r, "far_mlj");
    TTreeReaderArray<Double_t> far_dphi_d(r, "far_dphi");
    TTreeReaderArray<Double_t> far_deta_d(r, "far_deta");
    TTreeReaderArray<Double_t> far_lj2ll_dphi_d(r, "far_lj2ll_dphi");
    TTreeReaderArray<Double_t> far_lj2ll_deta_d(r, "far_lj2ll_deta");

    TTreeReaderArray<Double_t> j2ll_dphi_d(r, "j2ll_dphi");
    TTreeReaderArray<Double_t> j2ll_deta_d(r, "j2ll_deta");

    // Create kindisc branch with reasonable maximum
    const int max_jets = 100;
    std::vector<float> kindisc_buf(max_jets, -999.0f);
    TBranch* b_kindisc = outTree->Branch("kindisc", kindisc_buf.data(), "kindisc[njetpt]/F");
    if (!b_kindisc) {
        b_kindisc = outTree->Branch("kindisc_mva", kindisc_buf.data(), "kindisc_mva[njetpt]/F");
        if (!b_kindisc) {
            std::cerr << "ERROR: Failed to create output branch." << std::endl;
            outFile->Close();
            inFile->Close();
            delete outFile;
            delete inFile;
            return;
        }
    }

    outTree->SetAutoSave(0);
    outTree->SetAutoFlush(30 * 1024 * 1024);

    const Long64_t total = inTree->GetEntries();
    std::cout << "Evaluating BDT on " << total << " entries" << std::endl;

    Long64_t ievt = 0;
    while (r.Next()) {
        int n_by_arrays = min_all(close_mlj_d.GetSize(), close_dphi_d.GetSize(), close_deta_d.GetSize(),
                                  close_lj2ll_dphi_d.GetSize(), close_lj2ll_deta_d.GetSize(),
                                  far_mlj_d.GetSize(), far_dphi_d.GetSize(), far_deta_d.GetSize(),
                                  far_lj2ll_dphi_d.GetSize(), far_lj2ll_deta_d.GetSize(),
                                  j2ll_dphi_d.GetSize(), j2ll_deta_d.GetSize(),
                                  jetrank.GetSize(), bdt_event_hash.GetSize());
        
        int n = std::min(static_cast<int>(*njetpt), n_by_arrays);
        int safe_n = std::min(n, max_jets);
        if (safe_n < 0) safe_n = 0;

        // Reset buffer
        std::fill(kindisc_buf.begin(), kindisc_buf.begin() + std::min(static_cast<int>(*njetpt), max_jets), -999.0f);

        // Process jets
        for (int j = 0; j < safe_n; ++j) {
            int rcode = static_cast<int>(std::lround(jetrank[j]));
            int rank = rcode == 0 ? 0 : rcode == 1 ? 1 : 2;
            
            int s = static_cast<int>(bdt_event_hash[j] & 1ULL);
            int split = crossApplySplits ? (s ^ 1) : s;

            if (!readers[rank][split].IsValid()) continue;

            kindisc_buf[j] = readers[rank][split].Evaluate(
                close_mlj_d[j], close_dphi_d[j], close_deta_d[j],
                close_lj2ll_dphi_d[j], close_lj2ll_deta_d[j],
                far_mlj_d[j], far_dphi_d[j], far_deta_d[j],
                far_lj2ll_dphi_d[j], far_lj2ll_deta_d[j],
                j2ll_dphi_d[j], j2ll_deta_d[j]
            );
        }

        outTree->Fill();
        print_progress(ievt, total);
        ++ievt;
    }

    // Safe cleanup sequence
    outFile->cd();
    outTree->Write("Events", TObject::kOverwrite);
    outTree->FlushBaskets();
    
    // Clean up readers explicitly
    for (int split = 0; split <= 1; ++split) {
        for (int rank = 0; rank < 3; ++rank) {
            readers[rank][split].~SafeTMVAReader();
        }
    }
    
    outFile->Write();
    outFile->Close();
    inFile->Close();
    
    delete outFile;
    delete inFile;
    
    std::cout << "Finished. Wrote " << ievt << " entries to " << outputFile << std::endl;
}