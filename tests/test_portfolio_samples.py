import tempfile
import unittest
from pathlib import Path
from moneyagent.portfolio_samples import validate_portfolio_sample, build_portfolio_sample

class PortfolioSampleTests(unittest.TestCase):
    def setUp(self):
        self.proposals = {"https://example.com/job/1": "Demo proposal"}
        self.item = {
            "signal_url": "https://example.com/job/1",
            "title": "Sample product-page audit",
            "summary": "A fictional audit showing how the requested product page could be reviewed.",
            "files": [{"name": "audit.md", "content": "# Demo audit\n\nThis fictional example reviews page clarity, mobile usability, product information and calls to action. It uses synthetic observations only.\n"}],
        }

    def test_requires_existing_signal_and_proposal(self):
        with self.assertRaises(ValueError):
            validate_portfolio_sample(dict(self.item, signal_url="https://example.com/unknown"), self.proposals)

    def test_valid_sample_is_explicitly_demonstration(self):
        result = validate_portfolio_sample(self.item, self.proposals)
        self.assertEqual(result["proposal_title"], "Demo proposal")
        with tempfile.TemporaryDirectory() as temp:
            built = build_portfolio_sample(Path(temp), 4, "20261224-120000", result)
            info = (Path(temp) / built["path"] / "PORTFOLIO_INFO.md").read_text(encoding="utf-8")
            self.assertIn("ДЕМОНСТРАЦИОННЫЙ ОБРАЗЕЦ", info)
            self.assertIn(self.item["signal_url"], info)
            self.assertTrue((Path(temp) / built["path"] / "QUALITY_REPORT.md").exists())

    def test_rejects_unsafe_html(self):
        item = dict(self.item, files=[{"name": "index.html", "content": "<html><script>alert(1)</script></html>"}])
        with self.assertRaises(ValueError):
            validate_portfolio_sample(item, self.proposals)

    def test_rejects_unsupported_extensions_and_large_bundles(self):
        item = dict(self.item, files=[{"name": "run.py", "content": "print('x')"}])
        with self.assertRaises(ValueError):
            validate_portfolio_sample(item, self.proposals)
        item = dict(self.item, files=[{"name": "large.md", "content": "x" * 51000}])
        with self.assertRaises(ValueError):
            validate_portfolio_sample(item, self.proposals)

if __name__ == "__main__":
    unittest.main()
