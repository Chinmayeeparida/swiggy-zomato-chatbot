"""
Step 4: Make the report pieces searchable, and save them.

1. Each piece gets a "meaning code" (an embedding): a list of numbers that
   captures what the text is about. Pieces about similar things get similar codes.
2. All pieces and their codes are saved in Chroma, a small database on your laptop
   (folder: data/chroma). We only do this once; after that the chatbot just searches it.

Embedding model: BAAI/bge-small-en-v1.5
- Free and runs on your own laptop, so no daily limits and no "too many requests" errors.
- Small and fast, and among the better-rated small English embedding models.
- The same model must be used to save the pieces and to search them later.
"""

from langchain_chroma import Chroma
from langchain_huggingface import HuggingFaceEmbeddings

from app.read_reports import read_reports
from app.make_chunks import make_chunks

STORE_FOLDER = "data/chroma"
COLLECTION_NAME = "annual_reports"
EMBEDDING_MODEL = "BAAI/bge-small-en-v1.5"
BATCH_SIZE = 500   # save 500 pieces at a time and show progress


def get_embeddings() -> HuggingFaceEmbeddings:
    """The meaning-code maker. Downloads the model the first time (about 130 MB)."""
    return HuggingFaceEmbeddings(
        model_name=EMBEDDING_MODEL,
        encode_kwargs={"normalize_embeddings": True},
    )


def load_store() -> Chroma:
    """Open the saved database (or an empty one if nothing is saved yet)."""
    return Chroma(
        collection_name=COLLECTION_NAME,
        embedding_function=get_embeddings(),
        persist_directory=STORE_FOLDER,
    )


def build_store() -> Chroma:
    """Read the reports, cut them, make meaning codes, and save everything."""
    pages = read_reports()
    chunks = make_chunks(pages)
    print(f"\nMaking meaning codes for {len(chunks)} pieces...")

    store = load_store()
    store.reset_collection()   # start fresh, so running this twice never doubles the data

    for start in range(0, len(chunks), BATCH_SIZE):
        batch = chunks[start:start + BATCH_SIZE]
        store.add_documents(batch)
        print(f"  Saved {min(start + BATCH_SIZE, len(chunks))} / {len(chunks)}")

    print(f"\nDone. Database saved in {STORE_FOLDER}")
    return store


if __name__ == "__main__":
    store = build_store()

    # Quick test: ask a question and see which pieces come back
    question = "What was the revenue from operations in FY26?"
    print(f'\nTest search: "{question}" (Swiggy only)')
    results = store.similarity_search(question, k=3, filter={"company": "Swiggy"})
    for number, piece in enumerate(results, start=1):
        label = piece.metadata
        print(f"\n{number}. {label['company']}, {label['year']}, page {label['page']}")
        print("   " + piece.page_content[:200].replace("\n", " "))
