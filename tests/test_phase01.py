import csv, json, subprocess, sys, tempfile, unittest
from pathlib import Path
ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
import collect_ecb
import generate_demo_portfolio as gen

class Phase01Tests(unittest.TestCase):
    def test_ecb_url_and_normalise(self):
        url = collect_ecb.build_url("fx", "2026-01-01", "2026-01-31", "USD+GBP", "DFR")
        self.assertIn("EXR/D.USD+GBP.EUR.SP00.A", url)
        rows = collect_ecb.normalise("fx", [{"KEY":"EXR.D.USD.EUR.SP00.A","CURRENCY":"USD",
            "TIME_PERIOD":"2026-01-02","OBS_VALUE":"1.08"}], "2026-12-18")
        self.assertEqual(rows[0]["series_code"], "USD")
        self.assertEqual(rows[0]["is_simulated"], "false")
    def test_isin_check_digit(self):
        self.assertEqual(len(gen.make_isin("LU", 1000)), 12)
    def test_generator_reproducible_sample(self):
        with tempfile.TemporaryDirectory() as tmp:
            out = Path(tmp) / "sample"
            cmd = [sys.executable, str(ROOT/"src/generate_demo_portfolio.py"),
                   "--instruments","12","--days","10","--output-dir",str(out)]
            subprocess.run(cmd, check=True, capture_output=True, text=True)
            manifest = json.loads((out/"manifest.json").read_text())
            self.assertEqual(manifest["seed"], 20261218)
            with (out/"fact_positions_simulated.csv").open(newline="", encoding="utf-8") as f:
                rows = list(csv.DictReader(f))
            self.assertGreaterEqual(len(rows), 120)
            self.assertTrue(all(r["is_simulated"]=="true" for r in rows))
            with (out/"anomaly_truth.csv").open(newline="", encoding="utf-8") as f:
                truth = list(csv.DictReader(f))
            self.assertEqual(len(truth), 8)
if __name__ == "__main__":
    unittest.main()
