import pandas as pd
import json
import os
from optparse import OptionParser

# start
parser = OptionParser()
parser.add_option('-i', '--input', dest='input', help='input CSV file', default=None, type='string')
parser.add_option('-o', '--output', dest='output', help='output directory', default=None, type='string')
(options, args) = parser.parse_args()

# Validate inputs
if not options.input or not options.output:
    parser.error("Both --input and --output are required")

# Load input csv
df = pd.read_csv(options.input)

# Convert 'formula' column to float if it's a string
df["formula"] = df["formula"].astype(float)

# Group by 'wp' and 'syst' (still not finalize)
output_data = {}
for (wp, syst), group in df.groupby(["wp", "syst"]):
    records = group.drop(columns=["wp", "syst"]).to_dict(orient="records")
    output_data.setdefault(wp, {})[syst] = records

# Ensure output directory exists
os.makedirs(options.output, exist_ok=True)

# Write JSON file
output_file = os.path.join(options.output, "kin_calib.json")
with open(output_file, "w") as f:
    json.dump(output_data, f, indent=2)

# print(f"JSON written to: {output_file}")
print(f"\033[92m JSON written to: {output_file}\033[0m")
