import unittest
from src.model_identity import model_identity
from src.evidence_store import normalize_research_frame

class ReleaseControls(unittest.TestCase):
    def test_missing_legacy_identity_not_relabelled(self):
        r=normalize_research_frame([{"Ticker":"TEST","analysis_status":"complete"}]).iloc[0]
        for key in ("model_version","control_version","component_manifest_hash","price_basis"):
            self.assertEqual(r[key],"unknown_legacy")

    def test_new_identity(self):
        a=model_identity(period="5y",instrument_scope="full_equity")
        self.assertEqual(a["model_version"],"moonlit-independent-evidence-v1")
        self.assertEqual(a["control_version"],"moonlit-controls-2026.12.5-independent")
        old=normalize_research_frame([{"Ticker":"TEST","analysis_status":"complete",
                                      "control_version":"moonlit-controls-2026.12.3"}]).iloc[0]
        self.assertEqual(old["control_version"],"moonlit-controls-2026.12.3")
        self.assertNotEqual(a["control_version"],old["control_version"])

if __name__=="__main__": unittest.main()
