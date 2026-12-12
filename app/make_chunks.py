"""
Step 3: Cut the report pages into small pieces ("chunks").

Why: the AI finds answers better in small, focused pieces than in whole pages.

Our choice:
- CHUNK_SIZE = 1000 characters (about 150 to 200 words, roughly 2 to 3 short paragraphs).
  Small enough that a search lands on the exact part that answers the question,
  big enough to keep one complete idea together (a paragraph, or a table row with its heading).
- CHUNK_OVERLAP = 150 characters (about 15%).
  Each piece repeats the last bit of the piece before it,
  so a sentence cut at the edge of one piece still appears whole in the next.
- We cut each PAGE separately, so a piece never mixes two pages.
  That keeps the page number in every answer exactly right.
"""

from langchain_core.documents import Document
from langchain_text_splitters import RecursiveCharacterTextSplitter

from app.read_reports import read_reports

CHUNK_SIZE = 1000
CHUNK_OVERLAP = 150
MIN_PAGE_TEXT = 50   # pages with less text than this (covers, photos) are skipped


def make_chunks(pages: list[Document]) -> list[Document]:
    """Cut each page into overlapping pieces. Every piece keeps its page's label."""
    splitter = RecursiveCharacterTextSplitter(
        chunk_size=CHUNK_SIZE,
        chunk_overlap=CHUNK_OVERLAP,
        # Try to cut at a paragraph break first, then a line break, then a sentence, then a space
        separators=["\n\n", "\n", ". ", " ", ""],
    )
    useful_pages = [p for p in pages if len(p.page_content.strip()) >= MIN_PAGE_TEXT]
    return splitter.split_documents(useful_pages)


if __name__ == "__main__":
    pages = read_reports()
    chunks = make_chunks(pages)

    print(f"\nPages read: {len(pages)}")
    print(f"Pieces made: {len(chunks)}")
    average = sum(len(c.page_content) for c in chunks) // len(chunks)
    print(f"Average piece size: {average} characters")

    for company in sorted({c.metadata['company'] for c in chunks}):
        count = sum(1 for c in chunks if c.metadata["company"] == company)
        print(f"  {company}: {count} pieces")

    example = chunks[len(chunks) // 2]
    print("\nExample piece label:", example.metadata)
    print("Example piece text:")
    print(example.page_content[:400])
