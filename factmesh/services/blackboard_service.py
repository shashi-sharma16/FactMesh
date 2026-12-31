from datetime import datetime, timezone
import hashlib
import asyncio
import json
import os
from pathlib import Path

from mcp import ClientSession, StdioServerParameters
from mcp.client.stdio import stdio_client

from factmesh.services.document_loader import (
    load_approved_facts,
    load_marketing_documents,
)
from factmesh.services.claim_verifier import verify_all_documents


PROJECT_ROOT = Path(__file__).resolve().parents[2]
BLACKBOARD_SERVER = (
    PROJECT_ROOT / "packages" / "blackboard-mcp" / "dist" / "index.js"
)

APPROVED_BRIEF = PROJECT_ROOT / "sample_data" / "approved_product_brief.txt"

CONFIG_FILE = (
    PROJECT_ROOT / "factmesh" / "data" / "blackboard_config.json"
)


def parse_tool_result(result):
    """Convert the Blackboard MCP JSON response into a Python dictionary."""

    if result.isError:
        raise RuntimeError(f"Blackboard tool failed: {result.content}")

    for item in result.content:
        if item.type == "text":
            try:
                data = json.loads(item.text)
            except json.JSONDecodeError:
                raise RuntimeError(
                    f"Expected JSON from Blackboard, received: {item.text}"
                )

            if "error" in data:
                raise RuntimeError(data["error"])

            return data

    raise RuntimeError("Blackboard returned no text response.")


async def call_blackboard(session, tool_name, arguments):
    """Call one Blackboard MCP tool and parse its response."""

    result = await session.call_tool(
        tool_name,
        arguments=arguments,
    )

    return parse_tool_result(result)


async def publish_to_blackboard():
    """Publish FactMesh documents and verification findings to Blackboard."""

    if not BLACKBOARD_SERVER.exists():
        raise FileNotFoundError(
            f"Blackboard server not found: {BLACKBOARD_SERVER}"
        )

    # Load FactMesh data.
    approved_data = load_approved_facts()
    marketing_documents = load_marketing_documents()
    findings = verify_all_documents()

    # Prepare the Node.js MCP server.
    server_params = StdioServerParameters(
        command="node",
        args=[str(BLACKBOARD_SERVER)],
        cwd=str(PROJECT_ROOT),
        env={
            **os.environ,
            "CLAUDE_PROJECT_DIR": str(PROJECT_ROOT),
            "BLACKBOARD_MCP_OUTPUT": "json",
        },
    )

    async with stdio_client(server_params) as (read_stream, write_stream):
        async with ClientSession(read_stream, write_stream) as session:

            await session.initialize()

            # Reuse an existing FactMesh Blackboard if configured.
            if CONFIG_FILE.exists():
                config = json.loads(
                    CONFIG_FILE.read_text(encoding="utf-8")
                )

                blackboard_id = config["blackboard_id"]

                state = await call_blackboard(
                    session,
                    "bb_get_state",
                    {"blackboard_id": blackboard_id},
                )

                print("Existing FactMesh Blackboard found.")
                print("Blackboard ID:", blackboard_id)
                print("Current summary:", state["summary"])

                return state

            # Create a new Blackboard.
            created = await call_blackboard(
                session,
                "bb_create",
                {
                    "task": (
                        "FactMesh: Verify NovaTech NovaBuds Pro "
                        "marketing content against approved product facts "
                        "and maintain evidence-linked relationships."
                    ),
                    "metadata": json.dumps({
                        "project": "FactMesh",
                        "company": approved_data["company"],
                        "product": approved_data["product"],
                    }),
                },
            )

            blackboard_id = created["blackboard_id"]

            print("Created Blackboard:", blackboard_id)

            # Register the approved product brief.
            brief_text = APPROVED_BRIEF.read_text(encoding="utf-8-sig")

            brief_result = await call_blackboard(
                session,
                "bb_add_document",
                {
                    "blackboard_id": blackboard_id,
                    "name": APPROVED_BRIEF.name,
                    "text": brief_text,
                },
            )

            document_ids = {
                APPROVED_BRIEF.name: brief_result["doc_id"]
            }

            print("Registered:", APPROVED_BRIEF.name)

            # Register the three marketing documents.
            for document in marketing_documents:
                result = await call_blackboard(
                    session,
                    "bb_add_document",
                    {
                        "blackboard_id": blackboard_id,
                        "name": document["document_name"],
                        "text": document["content"],
                    },
                )

                document_ids[document["document_name"]] = result["doc_id"]

                print("Registered:", document["document_name"])

            # Add approved facts first so their IDs are available
            # when we create relationships to marketing claims.
            fact_entries = []

            for fact in approved_data["facts"]:
                fact_entries.append({
                    "type": "observation",
                    "label": fact["fact_id"],
                    "content": fact["statement"],
                    "source": {
                        "document": document_ids[APPROVED_BRIEF.name],
                        "evidence": fact["statement"],
                    },
                    "confidence": 1.0,
                    "tags": [
                        "approved_fact",
                        fact["fact_id"],
                        fact["category"],
                        f"version:{fact['version']}",
                    ],
                })

            fact_result = await call_blackboard(
                session,
                "bb_add_entries",
                {
                    "blackboard_id": blackboard_id,
                    "entries": fact_entries,
                    "worker_id": "factmesh-approved-facts",
                },
            )

            fact_entry_ids = {}

            for entry in fact_result["created_entries"]:
                for tag in entry["tags"]:
                    if tag.startswith("FACT-"):
                        fact_entry_ids[tag] = entry["id"]

            print("Added approved facts:", len(fact_entry_ids))

            # Add verification findings and connect them to
            # the corresponding approved fact entries.
            finding_entries = []

            for finding in findings:
                status = finding["status"]
                fact_id = finding.get("fact_id")

                linked_fact_id = fact_entry_ids.get(fact_id)

                supports = []
                contradicts = []
                questions = []

                if linked_fact_id and status == "supported":
                    supports.append(linked_fact_id)

                elif linked_fact_id and status == "conflict":
                    contradicts.append(linked_fact_id)

                elif status == "unverified":
                    questions.append(
                        f"Verify this marketing claim: {finding['claim']}"
                    )

                source_document = finding["document_name"]

                finding_entries.append({
                    "type": "observation",
                    "label": f"{status}: {finding['category']}",
                    "content": (
                        f"Verification status: {status.upper()}. "
                        f"Claim: {finding['claim']}. "
                        f"Explanation: {finding['explanation']}"
                    ),
                    "source": {
                        "document": document_ids[source_document],
                        "evidence": finding["claim"],
                    },
                    "confidence": (
                        0.95 if status == "supported"
                        else 0.90 if status == "conflict"
                        else 0.60
                    ),
                    "tags": [
                        "verification_finding",
                        status,
                        finding["category"],
                        finding["document_id"],
                        fact_id or "no_linked_fact",
                    ],
                    "supports_entries": supports,
                    "contradicts_entries": contradicts,
                    "opens_questions": questions,
                })

            finding_result = await call_blackboard(
                session,
                "bb_add_entries",
                {
                    "blackboard_id": blackboard_id,
                    "entries": finding_entries,
                    "worker_id": "factmesh-verification",
                },
            )

            print(
                "Added verification findings:",
                len(finding_result["created_entries"]),
            )

            # Save the Blackboard ID for future runs.
            config = {
                "blackboard_id": blackboard_id,
                "company": approved_data["company"],
                "product": approved_data["product"],
                "document_ids": document_ids,
                "fact_entry_ids": fact_entry_ids,
                "initialized": True,
            }

            CONFIG_FILE.write_text(
                json.dumps(config, indent=4),
                encoding="utf-8",
            )

            # Retrieve the complete saved state.
            final_state = await call_blackboard(
                session,
                "bb_get_state",
                {
                    "blackboard_id": blackboard_id,
                    "entry_status": "active,disputed",
                    "max_entries": 200,
                },
            )

            return final_state

async def _publish_publication_approval(
    document_name,
    fact_id,
    fact_version,
    content_hash,
):
    """Save a verified publication approval in the persistent Blackboard."""

    if not CONFIG_FILE.exists():
        raise FileNotFoundError("FactMesh Blackboard configuration not found.")

    config = json.loads(CONFIG_FILE.read_text(encoding="utf-8"))

    blackboard_id = config["blackboard_id"]
    document_id = config["document_ids"].get(document_name)

    if not document_id:
        raise ValueError(
            f"Document '{document_name}' is not registered in Blackboard."
        )

    server_params = StdioServerParameters(
        command="node",
        args=[str(BLACKBOARD_SERVER)],
        cwd=str(PROJECT_ROOT),
        env={
            **os.environ,
            "CLAUDE_PROJECT_DIR": str(PROJECT_ROOT),
            "BLACKBOARD_MCP_OUTPUT": "json",
        },
    )

    approval_tag = (
        f"approval:{document_id}:{fact_id}:"
        f"v{fact_version}:{content_hash}"
    )

    async with stdio_client(server_params) as (read_stream, write_stream):
        async with ClientSession(read_stream, write_stream) as session:

            await session.initialize()

            state = await call_blackboard(
                session,
                "bb_get_state",
                {
                    "blackboard_id": blackboard_id,
                    "entry_status": "active,disputed,superseded",
                    "max_entries": 200,
                },
            )

            # Avoid creating duplicate approval records.
            for entry in state["entries"]:
                if approval_tag in entry.get("tags", []):
                    return {
                        "success": True,
                        "entry_id": entry["id"],
                        "already_exists": True,
                    }

            approved_at = datetime.now(timezone.utc).isoformat()

            approval_entry = {
                "type": "observation",
                "label": f"Publication approved: {document_name}",
                "content": (
                    f"Document: {document_name}. "
                    f"Fact: {fact_id}, version: {fact_version}. "
                    f"Status: Approved for publication after successful "
                    f"FactMesh verification. "
                    f"Content SHA-256: {content_hash}. "
                    f"Approval timestamp: {approved_at}."
                ),
                "source": {
                    "document": document_id,
                    "evidence": (
                        f"Verified document content hash: {content_hash}"
                    ),
                },
                "confidence": 1.0,
                "tags": [
                    "publication_approval",
                    "approved_for_publication",
                    document_id,
                    document_name,
                    fact_id,
                    f"version:{fact_version}",
                    approval_tag,
                    f"content_sha256:{content_hash}",
                ],
            }

            result = await call_blackboard(
                session,
                "bb_add_entries",
                {
                    "blackboard_id": blackboard_id,
                    "entries": [approval_entry],
                    "worker_id": "factmesh-publication-approval",
                },
            )

            created_entries = result.get("created_entries", [])

            if not created_entries:
                raise RuntimeError(
                    "Blackboard did not confirm creation of the approval."
                )

            return {
                "success": True,
                "entry_id": created_entries[0]["id"],
                "already_exists": False,
            }


def publish_publication_approval(
    document_name,
    fact_id,
    fact_version,
    content,
):
    """Publish an approval and return its confirmed Blackboard entry ID."""

    content_hash = hashlib.sha256(
        content.encode("utf-8")
    ).hexdigest()

    return asyncio.run(
        _publish_publication_approval(
            document_name,
            fact_id,
            fact_version,
            content_hash,
        )
    )

if __name__ == "__main__":
    state = asyncio.run(publish_to_blackboard())

    print("\nFACTMESH BLACKBOARD SUMMARY")
    print("---------------------------")
    print("Blackboard ID:", state["blackboard_id"])
    print("Summary:", state["summary"])
    print("Documents:", len(state["documents"]))
    print("Entries:", len(state["entries"]))
    print("Open signals:", len(state["signals"]))
