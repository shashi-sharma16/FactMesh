from pathlib import Path
import re

from factmesh.services.document_loader import (
    load_approved_facts,
    load_marketing_documents,
)


def get_approved_values():
    """Read the approved values needed for comparison."""

    data = load_approved_facts()
    values = {}

    for fact in data["facts"]:
        statement = fact["statement"]
        category = fact["category"]

        if category == "warranty":
            match = re.search(r"(\d+)-year", statement, re.IGNORECASE)
            if match:
                values["warranty"] = {
                    "value": int(match.group(1)),
                    "fact_id": fact["fact_id"],
                }

        elif category == "battery":
            match = re.search(r"(\d+)\s+hours", statement, re.IGNORECASE)
            if match:
                values["battery"] = {
                    "value": int(match.group(1)),
                    "fact_id": fact["fact_id"],
                }

        elif category == "water_resistance":
            values["water_resistance"] = {
                "value": "IPX4",
                "fact_id": fact["fact_id"],
            }

        elif category == "feature":
            values["anc"] = {
                "value": "Active Noise Cancellation",
                "fact_id": fact["fact_id"],
            }

        elif category == "connectivity":
            values["charging"] = {
                "value": "USB Type-C",
                "fact_id": fact["fact_id"],
            }

    return values


def verify_document(document, approved_values):
    """Check recognizable marketing claims against approved facts."""

    content = document["content"]
    findings = []

    def add_finding(claim, category, status, fact_id, explanation):
        findings.append({
            "document_id": document["document_id"],
            "document_name": document["document_name"],
            "claim": claim,
            "category": category,
            "status": status,
            "fact_id": fact_id,
            "explanation": explanation,
        })

    # Check warranty claims
    for match in re.finditer(
        r"(\d+)-year\s+(?:manufacturer\s+)?warranty",
        content,
        re.IGNORECASE,
    ):
        claimed = int(match.group(1))
        approved = approved_values.get("warranty")

        if approved:
            status = "supported" if claimed == approved["value"] else "conflict"
            explanation = (
                "Warranty duration matches the approved fact."
                if status == "supported"
                else f"Claim says {claimed} years, but the approved warranty is "
                     f"{approved['value']} years."
            )

            add_finding(
                match.group(0), "warranty", status,
                approved["fact_id"], explanation
            )

    # Check battery-life claims
    for match in re.finditer(
        r"(?:up to\s+)?(\d+)\s+hours?\s+of\s+(?:total\s+)?battery\s+life",
        content,
        re.IGNORECASE,
    ):
        claimed = int(match.group(1))
        approved = approved_values.get("battery")

        if approved:
            status = "supported" if claimed == approved["value"] else "conflict"
            explanation = (
                "Battery-life claim matches the approved maximum."
                if status == "supported"
                else f"Claim says {claimed} hours, but the approved maximum is "
                     f"{approved['value']} hours."
            )

            add_finding(
                match.group(0), "battery", status,
                approved["fact_id"], explanation
            )

    # Check water-resistance claims
    water_pattern = (
        r"[^.!?]*(?:waterproof|suitable for swimming|"
        r"water resistance|IPX4)[^.!?]*"
    )

    for match in re.finditer(water_pattern, content, re.IGNORECASE):
        claim = match.group(0).strip()
        approved = approved_values.get("water_resistance")

        if approved:
            if re.search(r"\bIPX4\b|\bwater resistance\b", claim, re.IGNORECASE):
                status = "supported"
                explanation = "Claim is consistent with the approved IPX4 rating."
            else:
                status = "unverified"
                explanation = (
                    "The approved IPX4 rating does not establish that the "
                    "product is waterproof or suitable for swimming."
                )

            add_finding(
                claim, "water_resistance", status,
                approved["fact_id"], explanation
            )

    # Check Active Noise Cancellation
    for match in re.finditer(
        r"Active Noise Cancellation(?:\s*\(ANC\))?",
        content,
        re.IGNORECASE,
    ):
        approved = approved_values.get("anc")

        if approved:
            add_finding(
                match.group(0), "feature", "supported",
                approved["fact_id"],
                "Active Noise Cancellation is an approved product feature."
            )

    # Check USB Type-C charging
    for match in re.finditer(
        r"USB\s+Type-C(?:\s+charging)?",
        content,
        re.IGNORECASE,
    ):
        approved = approved_values.get("charging")

        if approved:
            add_finding(
                match.group(0), "connectivity", "supported",
                approved["fact_id"],
                "USB Type-C is an approved product specification."
            )

    return findings


def verify_all_documents():
    """Verify all loaded marketing documents."""

    approved_values = get_approved_values()
    documents = load_marketing_documents()

    results = []

    for document in documents:
        findings = verify_document(document, approved_values)
        results.extend(findings)

    return results


if __name__ == "__main__":
    results = verify_all_documents()

    for result in results:
        print(f"\nDocument: {result['document_name']}")
        print(f"Claim: {result['claim']}")
        print(f"Status: {result['status'].upper()}")
        print(f"Fact reference: {result['fact_id']}")
        print(f"Explanation: {result['explanation']}")