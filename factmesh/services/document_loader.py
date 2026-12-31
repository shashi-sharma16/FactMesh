from pathlib import Path
import json


# Find the main FactMesh project directory
PROJECT_ROOT = Path(__file__).resolve().parents[2]

# Default file locations
FACTS_FILE = PROJECT_ROOT / "factmesh" / "data" / "approved_facts.json"
DOCUMENTS_DIR = PROJECT_ROOT / "sample_data"


def load_approved_facts(file_path=FACTS_FILE):
    """Load approved product facts from the JSON file."""

    with open(file_path, "r", encoding="utf-8-sig") as file:
        data = json.load(file)

    facts = data.get("facts")

    if not isinstance(facts, list):
        raise ValueError("The approved facts file must contain a facts list.")

    required_fields = {
        "fact_id", "statement", "category", "version", "status"
    }

    for fact in facts:
        missing_fields = required_fields - fact.keys()

        if missing_fields:
            raise ValueError(
                f"Fact {fact.get('fact_id', 'UNKNOWN')} is missing: "
                f"{', '.join(sorted(missing_fields))}"
            )

    return data


def load_marketing_documents(directory=DOCUMENTS_DIR):
    """Load marketing text documents, excluding the approved reference brief."""

    documents = []

    for file_path in sorted(Path(directory).glob("*.txt")):

        # Do not treat the approved brief as marketing content
        if file_path.name == "approved_product_brief.txt":
            continue

        content = file_path.read_text(encoding="utf-8-sig").strip()

        documents.append({
            "document_id": file_path.stem,
            "document_name": file_path.name,
            "content": content
        })

    return documents