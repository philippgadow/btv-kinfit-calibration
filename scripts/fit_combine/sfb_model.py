"""
Custom CMS Combine PhysicsModel for the b-tagging SF measurement.

The model has one POI: SF_b (the b-tagging efficiency scale factor).

In the pass category:
  - b rate is scaled by SF_b
  - nonb rate is unmodified (or scaled by a fixed SF_nonb)

In the fail category:
  - b rate is scaled by (1 - SF_b * eff_b) / (1 - eff_b)
    where eff_b is the MC b-tagging efficiency
  - nonb rate is unmodified

Usage:
  text2workspace.py datacard.txt -P sfb_model:SFbModel --PO eff_b=0.85 -o ws.root
"""
from HiggsAnalysis.CombinedLimit.PhysicsModel import PhysicsModel


class SFbModel(PhysicsModel):
    """Physics model with SF_b as POI, linking pass and fail categories."""

    def __init__(self):
        super().__init__()
        self.eff_b = 0.5  # default, overridden by --PO

    def setPhysicsOptions(self, physOptions):
        for po in physOptions:
            if po.startswith('eff_b='):
                self.eff_b = float(po.split('=')[1])
                print(f'[SFbModel] MC b-efficiency = {self.eff_b:.6f}')

    def doParametersOfInterest(self):
        """Define SF_b as the POI."""
        self.modelBuilder.doVar('SF_b[1.0,0.0,2.0]')
        self.modelBuilder.doSet('POI', 'SF_b')

        # Define the fail-category scaling formula
        # r_fail = (1 - SF_b * eff_b) / (1 - eff_b)
        one_minus_eff = 1.0 - self.eff_b
        self.modelBuilder.factory_(
            f'expr::SF_b_fail("(1.0 - @0*{self.eff_b:.8f})/{one_minus_eff:.8f}", SF_b)'
        )

    def getYieldScale(self, bin, process):
        """Return the yield scaling expression for each (bin, process) pair."""
        if process == 'b':
            if bin == 'pass':
                return 'SF_b'
            elif bin == 'fail':
                return 'SF_b_fail'
        # Every other process is unscaled. This fall-through deliberately covers
        # both 'nonb' and the optional 'minor' (non-ttbar) background: minor is a
        # FIXED background whose normalisation relative to ttbar is set by cross
        # sections, so a yield scale of 1 is correct — do not add a branch for it.
        return 1


# This line is needed for text2workspace.py to find the model
# text2workspace expects an *instance* of the model class
SFbModel = SFbModel()
