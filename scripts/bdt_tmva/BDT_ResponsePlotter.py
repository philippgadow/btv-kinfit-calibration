from argparse import ArgumentParser
import ROOT
import numpy as np
import matplotlib.pyplot as plt

# run ROOT in batch mode
ROOT.gROOT.SetBatch(True)
ROOT.PyConfig.IgnoreCommandLineOptions = True
from ROOT import TFile, TCanvas, TPad, TLatex, gStyle


def plot_and_save_roc_curve(file, output_file="roc_curve.png"):
    method_dir = file.Get("Method_BDT")
    if not method_dir:
        print("Error: Method_BDT directory not found!")
        return None

    bdt_dir = method_dir.Get("BDT")
    if not bdt_dir:
        print("Error: BDT directory not found!")
        return None

    hist = bdt_dir.Get("MVA_BDT_rejBvsS")
    if not hist:
        print("Error: Histogram 'MVA_BDT_rejBvsS' not found!")
        return None

    nbins = hist.GetNbinsX()
    x_values = [hist.GetBinLowEdge(i) for i in range(1, nbins + 1)]
    y_values = [hist.GetBinContent(i) for i in range(1, nbins + 1)]

    x_values = np.array(x_values)
    y_values = np.array(y_values)
    auc = np.trapz(y_values, x_values)

    plt.figure(figsize=(7, 5))
    plt.plot(x_values, y_values, label=f"ROC Curve (AUC = {auc:.4f})", color='b', linewidth=2)
    plt.fill_between(x_values, y_values, alpha=0.2, color='blue')
    plt.xlabel("Signal Efficiency (True Positive Rate)")
    plt.ylabel("Background Rejection (1 - False Positive Rate)")
    plt.title("ROC Curve from TMVA BDT")
    plt.legend(loc="lower right")
    plt.grid()
    plt.savefig(output_file, dpi=300, bbox_inches='tight')
    print(f"ROC curve saved as {output_file}")
    return auc


def main():
    parser = ArgumentParser()
    parser.add_argument("campaign")
    parser.add_argument("--basepath", default="output/bdt",
                        help="Directory containing TMVA BDT ROOT files")
    args = parser.parse_args()

    ptordered_classifiers = ['leading', 'subleading', 'others']
    campaign = args.campaign
    basepath = args.basepath

    for x in ptordered_classifiers:
        for split in range(2):
            input_file_name = f'{basepath}/TMVA_BDT_Summer{campaign}{x}split{split}.root'
            input_file = TFile.Open(input_file_name)

            histo_train = ROOT.TH1D('Histo_training_BDTResponse', 'BDT Response (Train)', 40, -1.0, 1.0)
            histo_test = ROOT.TH1D('Histo_testing_BDTResponse', 'BDT Response (Test)', 40, -1.0, 1.0)

            train_tree = input_file.Get("TrainTree")
            test_tree = input_file.Get("TestTree")

            train_tree.Project("Histo_training_BDTResponse", "BDT")
            test_tree.Project("Histo_testing_BDTResponse", "BDT")

            histo_train.SetMarkerStyle(20)
            histo_test.SetMarkerStyle(22)
            histo_train.SetMarkerColor(4)
            histo_test.SetMarkerColor(6)
            histo_train.SetFillStyle(3001)
            histo_test.SetFillStyle(3001)
            histo_train.SetFillColor(4)
            histo_test.SetFillColor(6)

            canvas_name = f"c1_{x}_split{split}"
            c1 = TCanvas(canvas_name, "", 1000, 600)

            p1 = TPad('p1', 'p1', 0.0, 0.2, 1.0, 1.0)
            p1.SetRightMargin(0.1)
            p1.SetLeftMargin(0.15)
            p1.SetTopMargin(0.1)
            p1.SetBottomMargin(0.1)
            p1.Draw()
            p1.cd()

            gStyle.SetOptStat(0)
            gStyle.SetOptTitle(0)
            histo_train.GetYaxis().SetTitle("Counts/Bin")
            histo_train.Draw('EHIST')
            histo_test.Draw("EPSAME")

            c1.cd()
            c1.BuildLegend(0.8, 0.7, 0.99, 0.99, "", "LP").SetFillColor(0)

            l1 = TLatex()
            l1.SetNDC()
            l1.DrawLatex(0.35, 0.94, f"BDT Over-training test: {x}")

            p2 = TPad('p2', 'p2', 0.0, 0.0, 1.0, 0.2)
            p2.SetRightMargin(0.1)
            p2.SetLeftMargin(0.15)
            p2.SetTopMargin(0.01)
            p2.SetBottomMargin(0.4)
            p2.SetGridx(True)
            p2.SetGridy(True)
            p2.Draw()
            p2.cd()

            ratio = histo_train.Clone('ratioframe')
            ratio.Divide(histo_test)
            ratio.GetYaxis().SetTitle('Train/Test')
            ratio.GetYaxis().SetRangeUser(0.46, 1.54)
            ratio.GetYaxis().SetNdivisions(6)
            ratio.GetYaxis().SetLabelSize(0.18)
            ratio.GetYaxis().SetTitleSize(0.2)
            ratio.GetYaxis().SetTitleOffset(0.3)
            ratio.GetXaxis().SetTitle("BDT Response")
            ratio.GetXaxis().SetLabelSize(0.18)
            ratio.GetXaxis().SetTitleSize(0.2)
            ratio.GetXaxis().SetTitleOffset(0.8)
            ratio.SetFillStyle(0)
            ratio.SetMarkerStyle(2)
            ratio.SetMarkerColor(1)
            ratio.Draw('P')

            c1.cd()
            c1.Modified()
            c1.Update()

            overtrain_plot = f'{basepath}/TMVA_BDT_{campaign}_{x}_split{split}_overtraining.png'
            c1.Print(overtrain_plot)
            print(f"Overtraining plot saved as {overtrain_plot}")

            plot_and_save_roc_curve(input_file, f'{basepath}/TMVA_BDT_{campaign}_{x}_split{split}_roc.png')

            input_file.Close()
            del c1  # Optional: Free memory

if __name__ == "__main__":
    main()
