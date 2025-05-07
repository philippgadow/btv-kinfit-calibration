import pickle
import numpy as np
import matplotlib.pyplot as plt
import mplhep as hep

# Path to your pickle file
pickle_file_path = "fit_results/kindisc_DeepFlavourBDisc_fits.pck"

# Load the pickle file
with open(pickle_file_path, 'rb') as cachefile:
    fitInfo = pickle.load(cachefile)
    effExpected = pickle.load(cachefile)
    effMeasurements = pickle.load(cachefile)
    sfMeasurements = pickle.load(cachefile)  # This is what you need
    systUncs = pickle.load(cachefile)
    effUncs = pickle.load(cachefile)

print("sfMeasurements:", sfMeasurements)

slicevar = fitInfo['slicevar']
slicebins = fitInfo['slicebins']

operating_points = {
    '1': 'Loose',
    '2': 'Medium',
    '3': 'Tight',
    '4': 'VeryTight',
    '5': 'SuperTight'
}

labels = {
    'jetpt': 'Jet $p_{T}$ [GeV]'
}

for iop, operating_point in operating_points.items():
    # Extract scale factors and uncertainties for the current operating point
    bin_centers = [(low + high) / 2 for low, high in slicebins]
    bin_widths = [(high - low) / 2 for low, high in slicebins]
    sf_values = []
    sf_uncertainties = []

    for ibin, (low, high) in enumerate(slicebins):
        sf, sf_unc = sfMeasurements[int(iop)][ibin]
        sf_values.append(sf)
        sf_uncertainties.append(sf_unc)

    # Convert lists to numpy arrays
    sf_values = np.array(sf_values)
    sf_uncertainties = np.array(sf_uncertainties)

    # Plot histogram with error bars
    plt.figure(figsize=(8, 6))
    hep.style.use("CMS")
    plt.errorbar(bin_centers, sf_values, xerr=bin_widths, yerr=sf_uncertainties, fmt='o', capsize=5, label=f"{operating_point} Operating Point", markersize=6)
    plt.xlabel(labels[slicevar])
    plt.ylabel('Scale Factor')
    plt.legend(loc='upper right')
    hep.cms.text("Work in Progress", loc=0)
    plt.grid()
    plt.xticks()
    plt.yticks()

    # Save histogram to a PNG file
    output_filename = f'scale_factors_{operating_point}.png'
    plt.savefig(output_filename, dpi=150, bbox_inches='tight')
    print(f"Saved {output_filename}")
    plt.close()

    # Efficiency data
    eff_exp_values = np.array([effExpected[int(iop)][ibin][0] for ibin in range(len(slicebins))])
    eff_exp_unc = np.array([effExpected[int(iop)][ibin][1] for ibin in range(len(slicebins))])
    eff_meas_values = np.array([effMeasurements[int(iop)][ibin][0] for ibin in range(len(slicebins))])
    eff_meas_unc = np.array([effMeasurements[int(iop)][ibin][1] for ibin in range(len(slicebins))])

    # Ratio calculation
    ratio_values = eff_meas_values / eff_exp_values
    ratio_unc = ratio_values * np.sqrt((eff_meas_unc / eff_meas_values) ** 2 + (eff_exp_unc / eff_exp_values) ** 2)

    # Create figure with two subplots (main panel + ratio panel)
    fig, ax = plt.subplots(2, 1, gridspec_kw={'height_ratios': [3, 1]}, figsize=(8, 8), sharex=True)
    hep.style.use("CMS")

    # Upper plot: Efficiency
    ax[0].errorbar(bin_centers, eff_exp_values, xerr=bin_widths, yerr=eff_exp_unc, fmt='o', capsize=5, label=f"{operating_point} (MC)", color='blue', markersize=6)
    ax[0].errorbar(bin_centers, eff_meas_values, xerr=bin_widths, yerr=eff_meas_unc, fmt='s', capsize=5, label=f"{operating_point} (Data)", color='red', markersize=6)
    ax[0].set_ylabel('Efficiency')
    ax[0].legend(loc='upper right')
    hep.cms.text("Work in Progress", loc=0, ax=ax[0])
    ax[0].grid()

    # Lower plot: Ratio
    ax[1].errorbar(bin_centers, ratio_values, xerr=bin_widths, yerr=ratio_unc, fmt='o', capsize=5, color='black', markersize=6, label="Data / MC")
    ax[1].axhline(1.0, color='gray', linestyle='--')
    ax[1].set_xlabel(labels[slicevar])
    ax[1].set_ylabel('Ratio')
    ax[1].legend(loc="upper right")
    ax[1].grid()

    # Save efficiency plot to a PNG file
    output_filename = f'efficiency_{operating_point}.png'
    plt.savefig(output_filename, dpi=150, bbox_inches='tight')
    print(f"Saved {output_filename}")
    plt.close()
