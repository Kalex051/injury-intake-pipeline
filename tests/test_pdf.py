import io
import unittest

from tests.helpers import STAFF, new_service

try:
    from reportlab.pdfgen import canvas
except ImportError:  # reportlab is only a dev convenience for this test
    canvas = None


def make_pdf(lines_per_page):
    buf = io.BytesIO()
    c = canvas.Canvas(buf)
    for lines in lines_per_page:
        y = 800
        for line in lines:
            c.drawString(50, y, line)
            y -= 20
        c.showPage()
    c.save()
    return buf.getvalue()


@unittest.skipIf(canvas is None, "reportlab not installed")
class PdfTests(unittest.TestCase):
    def test_pdf_pages_and_lines_are_cited(self):
        pdf = make_pdf([["Intake Form", "Client Name: Pat Quinn"],
                        ["Notes", "Date of Incident: 2026-05-01"]])
        svc = new_service()
        r = svc.ingest_bundle(STAFF, [{"file_name": "a.pdf", "content": pdf},
                                      {"file_name": "b.txt", "text": "Client Name: Pat Quinn"}])
        facts = svc.get_review(STAFF, r["matter_id"])["candidate_facts"]
        date = next(f for f in facts if f["category"] == "Incident_Date")
        ref = date["source_reference"]
        self.assertEqual((ref["doc_id"], ref["page"]), ("doc_01", 2))
        lines = svc.get_source_excerpt(r["matter_id"], ref["doc_id"], ref["page"], ref["line_range"])
        self.assertIn("2026-05-01", lines[0][1])


if __name__ == "__main__":
    unittest.main()
