# source /cvmfs/cms.cern.ch/cmsset_default.sh
# cmsrel CMSSW_14_1_0_pre4
# cd CMSSW_14_1_0_pre4/src
# cmsenv
git clone https://github.com/cms-analysis/HiggsAnalysis-CombinedLimit.git HiggsAnalysis/CombinedLimit
cd HiggsAnalysis/CombinedLimit
git fetch origin
git checkout v10.1.0

source ./env_standalone.sh
make -j 4

# scramv1 b clean; scramv1 b

# do this first time
# mamba env create -f conda_env.yml
# conda activate combine
# source set_conda_env_vars.sh
# conda deactivate
# conda activate combine
# make CONDA=1 -j 8
# end do this first time

# after you can just do
# conda activate combine