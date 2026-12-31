import json
from datetime import datetime, timezone
from pathlib import Path

from factmesh.services.claim_verifier import verify_all_documents


PROJECT_ROOT = Path(__file__).resolve().parents[2]
REPORT_FILE = PROJECT_ROOT / "factmesh" / "data" / "verification_report.json"


def generate_report():
    """Generate and save a structured verification report."""

    findings = verify_all_documents()

    summary = {
        "total_findings": len(findings),
        "supported": sum(f["status"] == "supported" for f in findings),
        "conflicts": sum(f["status"] == "conflict" for f in findings),
        "unverified": sum(f["status"] == "unverified" for f in findings),
    }

    report = {
        "report_id": "FACTMESH-REPORT-001",
        "generated_at": datetime.now(timezone.utc).isoformat(),
        "company": "NovaTech",
        "product": "NovaBuds Pro",
        "summary": summary,
        "findings": findings,
    }

    REPORT_FILE.write_text(
        json.dumps(report, indent=4),
        encoding="utf-8"
    )

    return report


if __name__ == "__main__":
    report = generate_report()

    print("FactMesh verification report generated.")
    print(f"Report location: {REPORT_FILE}")
    print("\nSummary:")

    for key, value in report["summary"].items():
        print(f"{key}: {value}")