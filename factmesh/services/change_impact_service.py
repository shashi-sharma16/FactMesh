import asyncio
import json
import os
from pathlib import Path

from mcp import ClientSession, StdioServerParameters
from mcp.client.stdio import stdio_client

from factmesh.services.claim_verifier import verify_all_documents


ROOT = Path(__file__).resolve().parents[2]

BLACKBOARD_SERVER = (
    ROOT / "packages" / "blackboard-mcp" / "dist" / "index.js"
)
CONFIG_FILE = ROOT / "factmesh" / "data" / "blackboard_config.json"
VERSION_HISTORY = ROOT / "factmesh" / "data" / "fact_versions.json"
APPROVED_FACTS = ROOT / "factmesh" / "data" / "approved_facts.json"
REVIEW_QUEUE = ROOT / "factmesh" / "data" / "review_queue.json"


def parse_result(result):
    if result.isError:
        raise RuntimeError(f"Blackboard error: {result.content}")

    for item in result.content:
        if item.type == "text":
            data = json.loads(item.text)

            if "error" in data:
                raise RuntimeError(data["error"])

            return data

    raise RuntimeError("Blackboard returned no response.")


async def call_tool(session, name, arguments):
    result = await session.call_tool(name, arguments=arguments)
    return parse_result(result)


def load_previous_queue():
    if not REVIEW_QUEUE.exists():
        return {"items": []}

    return json.loads(REVIEW_QUEUE.read_text(encoding="utf-8"))


def merge_review_queue_items(
    current_review_items,
    previous_queue,
    new_version,
    findings,
):
    """
    Merge current review requirements with same-version review history.

    A previously approved item is retained even when its latest claim is
    supported. This prevents a successful re-verification from deleting
    the publication approval record from the dashboard queue.
    """
    previous_items = {
        item["document_id"]: item
        for item in previous_queue.get("items", [])
    }

    latest_findings_by_document = {}
    for finding in findings:
        document_id = finding.get("document_id")
        if document_id:
            latest_findings_by_document.setdefault(document_id, []).append(
                finding
            )

    merged_items = []
    current_document_ids = set()

    for item in current_review_items:
        document_id = item["document_id"]
        current_document_ids.add(document_id)
        previous = previous_items.get(document_id)

        if previous and previous.get("new_version") == new_version:
            # Same version: preserve the existing review and approval state.
            item["status"] = previous.get("status", "review_required")

            for field in (
                "approval_history",
                "blackboard_approval_entry_id",
                "approved_content_hash",
            ):
                if field in previous:
                    item[field] = previous[field]

        elif previous:
            # New version: carry forward prior approval history and archive
            # the immediately previous publication approval.
            approval_history = previous.get("approval_history", []).copy()

            if previous.get("blackboard_approval_entry_id"):
                approval_history.append({
                    "fact_version": previous.get("new_version"),
                    "entry_id": previous["blackboard_approval_entry_id"],
                    "content_hash": previous.get("approved_content_hash"),
                })

            if approval_history:
                item["approval_history"] = approval_history

            item["status"] = "review_required"

        else:
            item["status"] = "review_required"

        item["verification_findings"] = latest_findings_by_document.get(
            document_id,
            item.get("verification_findings", []),
        )
        merged_items.append(item)

    # Retain same-version records that no longer need review because their
    # claims are now supported. In particular, do not lose a publication
    # approval just because the corrected document passes verification.
    for document_id, previous in previous_items.items():
        if document_id in current_document_ids:
            continue

        if previous.get("new_version") != new_version:
            continue

        latest_document_findings = latest_findings_by_document.get(
            document_id
        )

        if not latest_document_findings:
            # Keep the historical item if it still belongs to this version;
            # do not silently erase an approval because a finding was absent.
            merged_items.append(previous)
            continue

        retained = previous.copy()
        retained["verification_findings"] = latest_document_findings

        latest_warranty_finding = next(
            (
                finding for finding in latest_document_findings
                if finding.get("category") == "warranty"
            ),
            None,
        )

        if latest_warranty_finding:
            retained["claim"] = latest_warranty_finding.get(
                "claim", retained.get("claim")
            )
            retained["reason"] = latest_warranty_finding.get(
                "explanation", retained.get("reason")
            )
            retained["document_name"] = latest_warranty_finding.get(
                "document_name", retained.get("document_name")
            )

        merged_items.append(retained)

    return merged_items


async def run_change_impact():
    # Load existing FactMesh configuration and approved knowledge.
    config = json.loads(CONFIG_FILE.read_text(encoding="utf-8"))
    history = json.loads(VERSION_HISTORY.read_text(encoding="utf-8"))
    approved = json.loads(APPROVED_FACTS.read_text(encoding="utf-8"))

    blackboard_id = config["blackboard_id"]

    # Find the latest approved warranty version and its predecessor.
    versions = sorted(
        [
            fact for fact in history["fact_versions"]
            if fact["fact_id"] == "FACT-001"
        ],
        key=lambda fact: fact["version"],
    )

    approved_versions = [
        fact for fact in versions
        if fact.get("status") == "approved"
    ]

    if not approved_versions:
        raise ValueError("No approved FACT-001 version found.")

    new_fact = approved_versions[-1]

    previous_versions = [
        fact for fact in versions
        if fact["version"] < new_fact["version"]
    ]

    if not previous_versions:
        raise ValueError("No previous FACT-001 version found.")

    old_fact = previous_versions[-1]
    old_version = old_fact["version"]
    new_version = new_fact["version"]

    version_map = config.get(
        "fact_entry_versions", {}
    ).get("FACT-001", {})

    old_entry_id = version_map.get(str(old_version))

    if not old_entry_id:
        raise ValueError(
            f"Blackboard entry missing for FACT-001 version {old_version}."
        )

    # Resolve the source document for the new approved fact.
    source_name = new_fact["source_document"]
    possible_sources = [
        ROOT / "factmesh" / "data" / "sources" / source_name,
        ROOT / "sample_data" / source_name,
    ]

    new_brief = next(
        (path for path in possible_sources if path.exists()),
        None,
    )

    if new_brief is None:
        raise FileNotFoundError(
            f"Source document not found: {source_name}"
        )

    # Verify current marketing documents against current approved facts.
    findings = verify_all_documents()

    warranty_findings = [
        finding for finding in findings
        if finding["fact_id"] == "FACT-001"
        and finding["category"] == "warranty"
    ]

    # Load the previous queue before building the replacement queue.
    previous_queue = load_previous_queue()

    server_params = StdioServerParameters(
        command="node",
        args=[str(BLACKBOARD_SERVER)],
        cwd=str(ROOT),
        env={
            **os.environ,
            "CLAUDE_PROJECT_DIR": str(ROOT),
            "BLACKBOARD_MCP_OUTPUT": "json",
        },
    )

    async with stdio_client(server_params) as (read, write):
        async with ClientSession(read, write) as session:
            await session.initialize()

            state = await call_tool(
                session,
                "bb_get_state",
                {
                    "blackboard_id": blackboard_id,
                    "entry_status": "active,disputed,superseded",
                    "max_entries": 200,
                },
            )

            # Register the new approved source document only once.
            documents = {
                document["name"]: document["id"]
                for document in state["documents"]
            }

            new_document_name = new_brief.name

            if new_document_name in documents:
                new_document_id = documents[new_document_name]
                print("Source brief already registered:", new_document_id)
            else:
                document_result = await call_tool(
                    session,
                    "bb_add_document",
                    {
                        "blackboard_id": blackboard_id,
                        "name": new_document_name,
                        "text": new_brief.read_text(encoding="utf-8-sig"),
                    },
                )

                new_document_id = document_result["doc_id"]
                print("Registered source brief:", new_document_id)

            # Find whether this approved fact version already exists.
            version_tag = f"version:{new_version}"

            existing_new_fact = next(
                (
                    entry for entry in state["entries"]
                    if "approved_fact" in entry.get("tags", [])
                    and "FACT-001" in entry.get("tags", [])
                    and version_tag in entry.get("tags", [])
                ),
                None,
            )

            if existing_new_fact:
                new_entry_id = existing_new_fact["id"]
                print(
                    f"Version {new_version} fact already exists:",
                    new_entry_id,
                )
            else:
                result = await call_tool(
                    session,
                    "bb_add_entries",
                    {
                        "blackboard_id": blackboard_id,
                        "worker_id": "factmesh-version-control",
                        "entries": [
                            {
                                "type": "observation",
                                "label": f"FACT-001 version {new_version}",
                                "content": new_fact["statement"],
                                "source": {
                                    "document": new_document_id,
                                    "evidence": new_fact["statement"],
                                },
                                "confidence": 1.0,
                                "tags": [
                                    "approved_fact",
                                    "FACT-001",
                                    "warranty",
                                    version_tag,
                                ],
                                "supersedes_entries": [old_entry_id],
                            }
                        ],
                    },
                )

                new_entry_id = result["created_entries"][0]["id"]
                print(f"Created version {new_version} fact:", new_entry_id)

            # Update configuration while retaining all version mappings.
            config.setdefault("fact_entry_versions", {})
            config["fact_entry_versions"].setdefault("FACT-001", {})
            config.setdefault("fact_entry_ids", {})
            config.setdefault("document_ids", {})

            config["fact_entry_versions"]["FACT-001"][
                str(old_version)
            ] = old_entry_id

            config["fact_entry_versions"]["FACT-001"][
                str(new_version)
            ] = new_entry_id

            config["fact_entry_ids"]["FACT-001"] = new_entry_id
            config["document_ids"][new_document_name] = new_document_id

            # Read Blackboard after registering the new fact.
            old_state = await call_tool(
                session,
                "bb_get_state",
                {
                    "blackboard_id": blackboard_id,
                    "entry_status": "active,disputed,superseded",
                    "max_entries": 200,
                },
            )

            # Identify content that depended on the previous fact version.
            old_dependencies = []
            old_version_tag = f"version:{old_version}"

            for entry in old_state["entries"]:
                tags = entry.get("tags", [])

                has_relationship = (
                    old_entry_id in entry.get("supports_entries", [])
                    or old_entry_id in entry.get("contradicts_entries", [])
                )

                has_version_tag = old_version_tag in tags

                if (
                    "verification_finding" in tags
                    and "FACT-001" in tags
                    and (has_relationship or has_version_tag)
                ):
                    old_dependencies.append(entry)

            dependent_documents = {
                tag
                for entry in old_dependencies
                for tag in entry.get("tags", [])
                if tag in {
                    "website_copy",
                    "social_media_ad",
                    "product_brochure",
                }
            }

            # Re-evaluate dependent documents using current approved facts.
            current_review_items = []
            refreshed_findings = []

            for document_id in sorted(dependent_documents):
                current = [
                    finding for finding in warranty_findings
                    if finding["document_id"] == document_id
                ]

                for finding in current:
                    refreshed_findings.append({
                        "document_id": finding["document_id"],
                        "document_name": finding["document_name"],
                        "claim": finding["claim"],
                        "status": finding["status"],
                        "fact_id": finding["fact_id"],
                        "fact_version": new_version,
                        "explanation": finding["explanation"],
                    })

                    if finding["status"] != "supported":
                        current_review_items.append({
                            "document_id": finding["document_id"],
                            "document_name": finding["document_name"],
                            "claim": finding["claim"],
                            "fact_id": "FACT-001",
                            "old_version": old_version,
                            "new_version": new_version,
                            "old_statement": old_fact["statement"],
                            "new_statement": new_fact["statement"],
                            "reason": finding["explanation"],
                            "status": "review_required",
                        })

            # Publish refreshed verification findings to Blackboard.
            new_version_tag = f"version:{new_version}"

            existing_new_version_findings = [
                entry for entry in old_state["entries"]
                if (
                    "verification_finding" in entry.get("tags", [])
                    and new_version_tag in entry.get("tags", [])
                    and "FACT-001" in entry.get("tags", [])
                )
            ]

            entries_to_publish = []

            for finding in refreshed_findings:
                document_id = finding["document_id"]
                document_name = finding["document_name"]

                source_document_id = config["document_ids"].get(
                    document_name
                )

                if not source_document_id:
                    raise ValueError(
                        f"Blackboard document not found: {document_name}"
                    )

                finding_key = (
                    f"finding:FACT-001:v{new_version}:{document_id}"
                )

                already_exists = any(
                    finding_key in entry.get("tags", [])
                    for entry in existing_new_version_findings
                )

                if already_exists:
                    continue

                status = finding["status"]

                entry_payload = {
                    "type": "observation",
                    "label": (
                        f"Version {new_version} verification: {document_id}"
                    ),
                    "content": (
                        f"Verification status: {status.upper()}. "
                        f"Claim: {finding['claim']}. "
                        f"Explanation: {finding['explanation']}"
                    ),
                    "source": {
                        "document": source_document_id,
                        "evidence": finding["claim"],
                    },
                    "confidence": 0.95,
                    "tags": [
                        "verification_finding",
                        f"version:{finding['fact_version']}",
                        "FACT-001",
                        "warranty",
                        document_id,
                        status,
                        finding_key,
                    ],
                }

                if status == "supported":
                    entry_payload["supports_entries"] = [new_entry_id]
                elif status == "conflict":
                    entry_payload["contradicts_entries"] = [new_entry_id]
                elif status == "unverified":
                    entry_payload["opens_questions"] = [
                        (
                            f"Verify claim against approved FACT-001 "
                            f"version {new_version}: {finding['claim']}"
                        )
                    ]

                entries_to_publish.append(entry_payload)

            if entries_to_publish:
                publish_result = await call_tool(
                    session,
                    "bb_add_entries",
                    {
                        "blackboard_id": blackboard_id,
                        "worker_id": "factmesh-change-impact",
                        "entries": entries_to_publish,
                    },
                )

                print(
                    f"\nNew version {new_version} findings published:",
                    len(publish_result["created_entries"]),
                )
            else:
                print(
                    f"\nNo new version {new_version} findings to publish."
                )

            # Merge current review requirements with prior same-version items.
            review_items = merge_review_queue_items(
                current_review_items=current_review_items,
                previous_queue=previous_queue,
                new_version=new_version,
                findings=findings,
            )

            queue = {
                "company": approved["company"],
                "product": approved["product"],
                "trigger": {
                    "fact_id": "FACT-001",
                    "old_version": old_version,
                    "new_version": new_version,
                },
                "total_affected_documents": len(dependent_documents),
                "total_review_required": sum(
                    item["status"] == "review_required"
                    for item in review_items
                ),
                "total_review_completed": sum(
                    item["status"] in (
                        "review_completed",
                        "approved_for_publication",
                    )
                    for item in review_items
                ),
                "items": review_items,
            }

            REVIEW_QUEUE.write_text(
                json.dumps(queue, indent=4),
                encoding="utf-8",
            )

            CONFIG_FILE.write_text(
                json.dumps(config, indent=4),
                encoding="utf-8",
            )

            print("\nCHANGE IMPACT RESULTS")
            print("---------------------")
            print("Old fact entry:", old_entry_id)
            print("New fact entry:", new_entry_id)
            print("Dependent documents:", len(dependent_documents))
            print("Claims re-evaluated:", len(refreshed_findings))
            print("Items requiring review:", queue["total_review_required"])
            print("Items retained in queue:", len(review_items))

            for item in review_items:
                if item["status"] == "review_required":
                    print(
                        f"\nREVIEW REQUIRED: {item['document_name']}"
                        f"\nClaim: {item['claim']}"
                        f"\nReason: {item['reason']}"
                    )

            print("\nReview queue saved:", REVIEW_QUEUE)


if __name__ == "__main__":
    asyncio.run(run_change_impact())
