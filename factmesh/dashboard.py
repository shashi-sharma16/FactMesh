
import hashlib
import json
from datetime import datetime, timezone
from pathlib import Path

import streamlit as st

from factmesh.services.claim_verifier import (
    get_approved_values,
    verify_document,
)

from factmesh.services.blackboard_service import (
    publish_publication_approval,
)


ROOT = Path(__file__).resolve().parents[1]

REPORT_FILE = ROOT / "factmesh" / "data" / "verification_report.json"
REVIEW_FILE = ROOT / "factmesh" / "data" / "review_queue.json"
FACTS_FILE = ROOT / "factmesh" / "data" / "approved_facts.json"
HISTORY_FILE = ROOT / "factmesh" / "data" / "fact_versions.json"


def load_json(file_path):
    with open(file_path, "r", encoding="utf-8-sig") as file:
        return json.load(file)


def save_review_queue(review_queue):
    REVIEW_FILE.write_text(
        json.dumps(review_queue, indent=4),
        encoding="utf-8",
    )


def calculate_content_hash(content):
    return hashlib.sha256(content.encode("utf-8")).hexdigest()


def archive_previous_approval(item):
    """
    Preserve the previous approval reference in queue history
    before invalidating the current approval.
    """
    previous_entry_id = item.get("blackboard_approval_entry_id")
    previous_hash = item.get("approved_content_hash")

    if previous_entry_id or previous_hash:
        approval_history = item.setdefault("approval_history", [])

        record = {
            "blackboard_entry_id": previous_entry_id,
            "approved_content_hash": previous_hash,
            "invalidated_at": datetime.now(timezone.utc).isoformat(),
        }

        if record not in approval_history:
            approval_history.append(record)

    item.pop("blackboard_approval_entry_id", None)
    item.pop("approved_content_hash", None)


def render_findings(findings):
    for finding in findings:
        st.write(
            f"- **{finding.get('claim', 'Unknown claim')}** — "
            f"{finding.get('status', 'unknown').upper()}"
        )
        st.caption(finding.get("explanation", ""))


st.set_page_config(
    page_title="FactMesh | Brand Governance",
    page_icon="🔎",
    layout="wide",
)


# --------------------------------------------------
# CUSTOM STYLING
# --------------------------------------------------

st.markdown(
    """
    <style>
        .block-container {
            padding-top: 2rem;
            padding-bottom: 3rem;
            max-width: 1400px;
        }

        .main-title {
            font-size: 2.5rem;
            font-weight: 750;
            letter-spacing: -1px;
            margin-bottom: 0;
        }

        .subtitle {
            color: #9CA3AF;
            font-size: 1rem;
            margin-top: 5px;
            margin-bottom: 28px;
        }

        .section-heading {
            font-size: 1.35rem;
            font-weight: 650;
            margin-top: 20px;
            margin-bottom: 12px;
        }

        .product-card {
            padding: 22px;
            border: 1px solid rgba(128,128,128,0.25);
            border-radius: 12px;
            background: rgba(128,128,128,0.06);
        }

        .product-label {
            color: #9CA3AF;
            font-size: 0.85rem;
            margin-bottom: 5px;
        }

        .product-value {
            font-size: 1.15rem;
            font-weight: 600;
        }

        .status-banner {
            padding: 15px 18px;
            border-radius: 10px;
            border: 1px solid #D97706;
            background: rgba(217,119,6,0.10);
            margin-top: 12px;
            margin-bottom: 20px;
        }

        div[data-testid="stMetric"] {
            background: rgba(128,128,128,0.06);
            border: 1px solid rgba(128,128,128,0.22);
            padding: 18px;
            border-radius: 12px;
        }
    </style>
    """,
    unsafe_allow_html=True,
)


st.title("FactMesh")
st.caption("Evidence-linked brand and product governance")


# --------------------------------------------------
# LOAD PROJECT DATA
# --------------------------------------------------

report = load_json(REPORT_FILE)
review_queue = load_json(REVIEW_FILE)
approved_facts = load_json(FACTS_FILE)
history = load_json(HISTORY_FILE)


# --------------------------------------------------
# SIDEBAR NAVIGATION
# --------------------------------------------------

st.sidebar.title("FactMesh")

page = st.sidebar.radio(
    "Navigation",
    [
        "Overview",
        "Verification Findings",
        "Approved Facts",
        "Fact History",
        "Review Queue",
    ],
)


# ==================================================
# 1. OVERVIEW
# ==================================================

if page == "Overview":

    st.markdown(
        '<div class="main-title">Governance Overview</div>',
        unsafe_allow_html=True,
    )

    st.markdown(
        '<div class="subtitle">'
        'Monitor product claims, approved information and content compliance.'
        '</div>',
        unsafe_allow_html=True,
    )

    summary = report["summary"]
    items = review_queue.get("items", [])

    # Verification metrics
    col1, col2, col3, col4 = st.columns(4)

    col1.metric(
        "Total Findings",
        summary["total_findings"],
    )

    col2.metric(
        "Supported",
        summary["supported"],
        help="Claims matching approved product facts.",
    )

    col3.metric(
        "Conflicts",
        summary["conflicts"],
        help="Claims conflicting with approved product facts.",
    )

    col4.metric(
        "Unverified",
        summary["unverified"],
        help="Claims requiring additional evidence.",
    )

    if report.get("generated_at"):
        st.caption(
            f"Verification report generated: {report['generated_at']}"
        )

    st.markdown("---")

    # Product information
    st.markdown(
        '<div class="section-heading">Product Information</div>',
        unsafe_allow_html=True,
    )

    product_col1, product_col2 = st.columns([2, 1])

    with product_col1:
        st.markdown(
            f"""
            <div class="product-card">
                <div class="product-label">COMPANY</div>
                <div class="product-value">{approved_facts['company']}</div>
                <br>
                <div class="product-label">PRODUCT</div>
                <div class="product-value">{approved_facts['product']}</div>
            </div>
            """,
            unsafe_allow_html=True,
        )

    with product_col2:
        st.markdown(
            f"""
            <div class="product-card">
                <div class="product-label">APPROVED VERSION</div>
                <div class="product-value">
                    {approved_facts['document_version']}
                </div>
                <br>
                <div class="product-label">EFFECTIVE DATE</div>
                <div class="product-value">
                    {approved_facts['effective_date']}
                </div>
            </div>
            """,
            unsafe_allow_html=True,
        )

    # Review status
    st.markdown(
        '<div class="section-heading">Review Status</div>',
        unsafe_allow_html=True,
    )

    affected = len({
        item.get("document_id")
        for item in items
    })

    approved_count = sum(
        item.get("status") == "approved_for_publication"
        for item in items
    )

    pending = len(items) - approved_count

    if pending > 0:
        st.markdown(
            f"""
            <div class="status-banner">
                <strong>Content review requires attention</strong><br>
                {pending} item(s) are not yet approved for publication
                across {affected} affected document(s).
            </div>
            """,
            unsafe_allow_html=True,
        )
    else:
        st.success("All items in the current review queue are approved.")

    review_col1, review_col2, review_col3 = st.columns(3)

    review_col1.metric("Affected Documents", affected)
    review_col2.metric("Awaiting Action", pending)
    review_col3.metric("Approved for Publication", approved_count)

    if summary["conflicts"] > 0 or summary["unverified"] > 0:
        st.warning(
            "The verification report still contains unresolved claims. "
            "A clear review queue does not mean every marketing claim "
            "has passed verification."
        )

    st.caption(
        "FactMesh monitors changes to approved product information "
        "and identifies previously published content that may need review."
    )


# ==================================================
# 2. VERIFICATION FINDINGS
# ==================================================

elif page == "Verification Findings":

    st.header("Verification Findings")

    st.caption(
        "Review marketing claims against the currently approved "
        "product information."
    )

    if report.get("generated_at"):
        st.caption(
            f"Current verification run: {report['generated_at']}"
        )

    findings = report["findings"]

    col1, col2 = st.columns(2)

    with col1:
        selected_status = st.selectbox(
            "Filter by status",
            ["All", "supported", "conflict", "unverified"],
        )

    with col2:
        selected_document = st.selectbox(
            "Filter by document",
            ["All"] + sorted({
                finding["document_name"]
                for finding in findings
            }),
        )

    filtered_findings = findings

    if selected_status != "All":
        filtered_findings = [
            finding for finding in filtered_findings
            if finding["status"] == selected_status
        ]

    if selected_document != "All":
        filtered_findings = [
            finding for finding in filtered_findings
            if finding["document_name"] == selected_document
        ]

    st.divider()

    st.write(f"**Showing {len(filtered_findings)} findings**")

    for index, finding in enumerate(filtered_findings, start=1):

        status = finding["status"]

        if status == "supported":
            status_label = "SUPPORTED"
            status_icon = "✅"

        elif status == "conflict":
            status_label = "CONFLICT"
            status_icon = "🔴"

        else:
            status_label = "UNVERIFIED"
            status_icon = "🟡"

        with st.container(border=True):

            st.markdown(
                f"### {status_icon} {finding['document_name']}"
            )

            st.caption(
                f"Finding #{index} · "
                f"{finding['category'].replace('_', ' ').title()}"
            )

            st.write("**Detected claim**")
            st.write(finding["claim"])

            st.write("**Verification result**")
            st.markdown(f"**{status_label}**")

            st.write("**Approved fact reference**")
            st.write(
                finding["fact_id"] or "No matching approved fact"
            )

            st.write("**Explanation**")
            st.write(finding["explanation"])


# ==================================================
# 3. APPROVED FACTS
# ==================================================

elif page == "Approved Facts":

    st.header("Approved Product Facts")

    st.caption(
        "The authoritative information currently approved "
        "for NovaTech products."
    )

    facts = approved_facts["facts"]

    col1, col2 = st.columns(2)

    col1.metric("Total Approved Facts", len(facts))

    col2.metric(
        "Current Document Version",
        approved_facts["document_version"],
    )

    st.divider()

    for fact in facts:

        category = fact["category"].replace("_", " ").title()

        with st.container(border=True):

            col1, col2 = st.columns([3, 1])

            with col1:
                st.subheader(fact["fact_id"])
                st.caption(category)

            with col2:
                st.success("APPROVED")

            st.write(fact["statement"])

            st.caption(
                f"Fact Version: {fact['version']} | "
                f"Status: {fact['status'].upper()}"
            )


# ==================================================
# 4. FACT HISTORY
# ==================================================

elif page == "Fact History":

    st.header("Fact Version History")

    st.caption(
        "Track changes to approved product information "
        "and identify superseded facts."
    )

    versions = history["fact_versions"]

    col1, col2 = st.columns(2)

    col1.metric("Recorded Versions", len(versions))

    current_versions = [
        fact for fact in versions
        if fact["status"] == "approved"
    ]

    col2.metric("Currently Approved", len(current_versions))

    st.divider()

    fact_ids = sorted({
        fact["fact_id"] for fact in versions
    })

    if not fact_ids:
        st.info("No fact version history is available.")

    else:
        selected_fact = st.selectbox(
            "Select a fact",
            fact_ids,
        )

        selected_versions = sorted(
            [
                fact for fact in versions
                if fact["fact_id"] == selected_fact
            ],
            key=lambda fact: fact["version"],
        )

        st.subheader(f"History: {selected_fact}")

        for fact in selected_versions:

            version = fact["version"]
            status = fact["status"]

            with st.container(border=True):

                col1, col2 = st.columns([3, 1])

                with col1:
                    st.subheader(f"Version {version}")

                with col2:
                    if status == "approved":
                        st.success("CURRENT")
                    else:
                        st.warning("SUPERSEDED")

                st.write("**Approved statement**")
                st.write(fact["statement"])

                st.write("**Source document**")
                st.write(fact["source_document"])

                st.write("**Effective date**")
                st.write(fact["effective_date"])

        if len(selected_versions) > 1:

            st.divider()
            st.subheader("Version Comparison")

            old_version = selected_versions[-2]
            new_version = selected_versions[-1]

            col1, col2 = st.columns(2)

            with col1:
                st.markdown("**Previous version**")
                st.info(
                    f"Version {old_version['version']}\n\n"
                    f"{old_version['statement']}"
                )

            with col2:
                st.markdown("**Latest version**")
                st.success(
                    f"Version {new_version['version']}\n\n"
                    f"{new_version['statement']}"
                )

            st.caption(
                "A change in approved information may trigger "
                "re-evaluation of dependent marketing content."
            )


# ==================================================
# 5. REVIEW QUEUE
# ==================================================

elif page == "Review Queue":

    st.header("Content Review Queue")

    st.caption(
        "Track, correct, verify, and approve affected marketing content."
    )

    items = review_queue.get("items", [])

    approved_count = sum(
        item.get("status") == "approved_for_publication"
        for item in items
    )

    needs_action = len(items) - approved_count

    affected_documents = len({
        item.get("document_id")
        for item in items
    })

    col1, col2, col3 = st.columns(3)

    col1.metric(
        "Affected Documents",
        affected_documents,
    )

    col2.metric(
        "Awaiting Action",
        needs_action,
    )

    col3.metric(
        "Approved for Publication",
        approved_count,
    )

    st.divider()

    if not items:
        st.success("The review queue is empty.")

    for index, item in enumerate(items, start=1):

        with st.container(border=True):

            st.subheader(
                f"{index}. {item['document_name']}"
            )

            st.write("**Affected claim**")
            st.write(item["claim"])

            st.info(item["old_statement"])
            st.success(item["new_statement"])

            st.write("**Reason for review**")
            st.write(item["reason"])

            document_path = (
                ROOT / "sample_data" / item["document_name"]
            )

            if not document_path.exists():
                st.error(
                    f"Document not found: {document_path}"
                )
                continue

            current_content = document_path.read_text(
                encoding="utf-8-sig"
            )

            current_hash = calculate_content_hash(current_content)

            status = item.get("status", "review_required")

            # ------------------------------------------
            # APPROVAL INTEGRITY CHECK
            # ------------------------------------------

            approval_hash = item.get("approved_content_hash")

            approval_is_stale = (
                status == "approved_for_publication"
                and bool(approval_hash)
                and current_hash != approval_hash
            )

            if approval_is_stale:

                st.error(
                    "Approval is no longer valid: the current document "
                    "content differs from the content recorded at approval."
                )

                st.caption(
                    "The previous Blackboard approval remains preserved "
                    "as historical evidence."
                )

                if st.button(
                    "Reopen and Verify Current Content",
                    key=f"reopen_{item['document_id']}",
                ):

                    archive_previous_approval(item)

                    item["status"] = "content_corrected"
                    item.pop("verification_findings", None)

                    save_review_queue(review_queue)

                    st.success(
                        "The old approval reference has been archived. "
                        "The current content now requires verification."
                    )

                    st.rerun()

            elif status == "approved_for_publication":

                st.success("Approved for publication.")

                st.caption(
                    "Current document content matches the recorded "
                    "approval hash."
                )

                if item.get("blackboard_approval_entry_id"):
                    st.caption(
                        "Blackboard approval entry: "
                        f"{item['blackboard_approval_entry_id']}"
                    )

                else:
                    st.warning(
                        "Approval exists in the queue, but its Blackboard "
                        "entry reference is missing."
                    )

                    if st.button(
                        "Save Existing Approval to Blackboard",
                        key=f"publish_approval_{item['document_id']}",
                    ):

                        try:
                            approval_result = publish_publication_approval(
                                document_name=item["document_name"],
                                fact_id=item["fact_id"],
                                fact_version=item["new_version"],
                                content=current_content,
                            )

                            item["blackboard_approval_entry_id"] = (
                                approval_result["entry_id"]
                            )

                            item["approved_content_hash"] = current_hash

                            save_review_queue(review_queue)

                            st.success(
                                "Approval saved to Blackboard. "
                                f"Entry ID: {approval_result['entry_id']}"
                            )

                            st.rerun()

                        except Exception as error:
                            st.error(
                                f"Blackboard publication failed: {error}"
                            )

            # ------------------------------------------
            # CONTENT EDITOR
            # ------------------------------------------

            edited_content = st.text_area(
                "Edit marketing content",
                value=current_content,
                height=250,
                key=f"editor_{item['document_id']}",
            )

            if st.button(
                "Save Corrected Content",
                key=f"save_{item['document_id']}",
            ):

                if not edited_content.strip():

                    st.error("Content cannot be empty.")

                elif edited_content == current_content:

                    st.info(
                        "No content changes detected. "
                        "The existing document was not modified."
                    )

                else:

                    document_path.write_text(
                        edited_content,
                        encoding="utf-8",
                    )

                    # Preserve the old approval reference if one exists.
                    archive_previous_approval(item)

                    item["status"] = "content_corrected"
                    item.pop("verification_findings", None)

                    save_review_queue(review_queue)

                    st.success(
                        "Corrected content saved. "
                        "The document must be verified again."
                    )

                    st.rerun()

            # ------------------------------------------
            # VERIFY CORRECTED CONTENT
            # ------------------------------------------

            status = item.get("status")

            if status == "content_corrected":

                st.warning(
                    "Content corrected. Verification is pending."
                )

                if st.button(
                    "Verify Corrected Content",
                    key=f"verify_{item['document_id']}",
                ):

                    document = {
                        "document_id": item["document_id"],
                        "document_name": item["document_name"],
                        "content": document_path.read_text(
                            encoding="utf-8-sig"
                        ),
                    }

                    findings = verify_document(
                        document,
                        get_approved_values(),
                    )

                    item["verification_findings"] = findings

                    if findings and all(
                        finding["status"] == "supported"
                        for finding in findings
                    ):

                        item["status"] = "re_verified"

                    else:

                        item["status"] = "verification_failed"

                    save_review_queue(review_queue)

                    st.rerun()

            # ------------------------------------------
            # VERIFICATION FAILURE
            # ------------------------------------------

            if item.get("status") == "verification_failed":

                st.error(
                    "Verification failed or was inconclusive. "
                    "Check the findings and correct the content."
                )

                render_findings(
                    item.get("verification_findings", [])
                )

            # ------------------------------------------
            # SUCCESSFUL VERIFICATION
            # ------------------------------------------

            if item.get("status") == "re_verified":

                st.success(
                    "All recognized claims passed verification."
                )

                if st.button(
                    "Approve for Publication",
                    key=f"approve_{item['document_id']}",
                ):

                    try:
                        document_content = document_path.read_text(
                            encoding="utf-8-sig"
                        )

                        approval_result = publish_publication_approval(
                            document_name=item["document_name"],
                            fact_id=item["fact_id"],
                            fact_version=item["new_version"],
                            content=document_content,
                        )

                        item["status"] = "approved_for_publication"

                        item["approved_content_hash"] = (
                            calculate_content_hash(document_content)
                        )

                        item["blackboard_approval_entry_id"] = (
                            approval_result["entry_id"]
                        )

                        save_review_queue(review_queue)

                        st.success(
                            "Publication approval saved to Blackboard. "
                            f"Entry ID: {approval_result['entry_id']}"
                        )

                        st.rerun()

                    except Exception as error:

                        st.error(
                            f"Could not save approval in Blackboard: {error}"
                        )

            # ------------------------------------------
            # OTHER QUEUE STATUSES
            # ------------------------------------------

            if item.get("status") == "review_completed":

                st.info(
                    "Human review completed. Content correction is pending."
                )

            elif item.get("status") == "review_required":

                st.warning("Pending human review.")

            # ------------------------------------------
            # APPROVAL HISTORY
            # ------------------------------------------

            approval_history = item.get("approval_history", [])

            if approval_history:

                with st.expander("Previous approval history"):

                    for previous in approval_history:

                        st.write(
                            "Blackboard entry: "
                            f"{previous.get('blackboard_entry_id') or 'Not recorded'}"
                        )

                        st.write(
                            "Previous content hash: "
                            f"{previous.get('approved_content_hash') or 'Not recorded'}"
                        )

                        st.caption(
                            "Invalidated at: "
                            f"{previous.get('invalidated_at', 'Unknown')}"
                        )
