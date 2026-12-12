"""
Step 2: Read the annual report PDFs.

Opens every PDF in data/reports, takes out the text page by page,
and labels each page with the company, the year and the page number.

File names must start with the company, then the year, for example:
swiggy_fy26.pdf, Swiggy_Fy_26.pdf, Eternal-FY-25.pdf  (all work)
"""

import re
from pathlib import Path

from pypdf import PdfReader
from langchain_core.documents import Document

REPORTS_FOLDER = Path("data/reports")

# Short name in the file name  ->  name we show to the user
COMPANY_NAMES = {
    "eternal": "Eternal (Zomato)",
    "swiggy": "Swiggy",
}


def read_reports(folder: Path = REPORTS_FOLDER) -> list[Document]:
    """Read every PDF in the folder. Returns one Document per page."""
    all_pages = []

    for pdf_path in sorted(folder.glob("*.pdf")):
        # "Swiggy_Fy_26" -> company "swiggy", year "26"
        match = re.match(r"([a-z]+)[\s_\-]*fy[\s_\-]*(\d{2})", pdf_path.stem.lower())
        if not match:
            print(f"Skipped {pdf_path.name}: name should look like swiggy_fy26.pdf")
            continue
        company_key, year_digits = match.groups()
        company = COMPANY_NAMES.get(company_key, company_key.title())
        year = f"fy{year_digits}"

        reader = PdfReader(pdf_path)
        for page_number, page in enumerate(reader.pages, start=1):
            text = page.extract_text() or ""
            all_pages.append(
                Document(
                    page_content=text,
                    metadata={
                        "company": company,
                        "year": year.upper(),      # "FY26"
                        "page": page_number,       # same number the PDF viewer shows
                        "file": pdf_path.name,
                    },
                )
            )

        print(f"Read {pdf_path.name}: {len(reader.pages)} pages")

    return all_pages


if __name__ == "__main__":
    pages = read_reports()
    print(f"\nTotal pages read: {len(pages)}")
    if not pages:
        raise SystemExit("No reports were read. Check the PDFs are in data/reports.")

    nearly_empty = [p for p in pages if len(p.page_content.strip()) < 50]
    print(f"Pages with almost no text: {len(nearly_empty)}")

    example = pages[10]
    print("\nExample page label:", example.metadata)
    print("First words on that page:")
    print(example.page_content[:300])
