import unittest

from intake.extraction import extract_facts, normalize_date
from intake.loaders import get_lines
from intake.samples import list_samples, load_sample


class ExtractionTests(unittest.TestCase):
    def test_date_normalisation(self):
        for raw in ["2026-03-12", "March 12, 2026", "03/12/2026", "Mar 12, 2026"]:
            self.assertEqual(normalize_date(raw), "2026-03-12")
        self.assertIsNone(normalize_date("sometime in spring"))

    def test_labelled_fields_with_page_and_line(self):
        text = "--- PAGE 1 ---\nClient Name: A B\n--- PAGE 2 ---\nx\nProvider: Dr. C"
        facts = extract_facts("doc_01", text)
        by_cat = {f["category"]: f for f in facts}
        self.assertEqual((by_cat["Client_Name"]["page"], by_cat["Client_Name"]["line_range"]), (1, "1-1"))
        self.assertEqual((by_cat["Provider"]["page"], by_cat["Provider"]["line_range"]), (2, "2-2"))

    def test_narrative_date_fallback(self):
        text = "--- PAGE 1 ---\nThe collision occurred on March 12, 2026 near Main St."
        facts = extract_facts("doc_01", text)
        self.assertEqual(facts[0]["category"], "Incident_Date")
        self.assertEqual(facts[0]["value"], "2026-03-12")
        self.assertLess(facts[0]["confidence"], 0.95)

    def test_unlabelled_text_yields_no_facts(self):
        self.assertEqual(extract_facts("doc_01", "Hello there, nothing useful here."), [])

    def test_every_fact_traces_to_its_source_line(self):
        """NFR-02: 100% of candidate facts resolve to the exact cited line."""
        total = 0
        for name in list_samples():
            for doc in load_sample(name):
                for f in extract_facts("doc_01", doc["text"]):
                    lines = get_lines(doc["text"], f["page"], f["line_range"])
                    self.assertTrue(lines, f"no source for {f}")
                    self.assertIn(f["raw_text"], [t.strip() for _, t in lines])
                    total += 1
        self.assertGreater(total, 20)


if __name__ == "__main__":
    unittest.main()
