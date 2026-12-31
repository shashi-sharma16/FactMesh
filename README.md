# FactMesh
### Evidence-Linked Brand Governance & Content Verification

FactMesh is an evidence-linked brand governance platform that verifies marketing claims against approved product facts, tracks relationships between facts and content, and identifies outdated claims when approved information changes.

It helps teams reduce inconsistencies across websites, advertisements, brochures, and other marketing materials.

Built on the Irys Stateful Swarms framework, FactMesh uses Blackboard MCP as a persistent evidence and reasoning layer for facts, relationships, verification findings, and publication approvals.

---

## The Problem

Product information changes over time.

For example:
- A product warranty changes from 2 years to 3 years.
- Battery specifications are updated.
- A product feature is discontinued.
- Marketing materials continue displaying outdated information.

Traditional content review often depends on people remembering where old claims were published.

FactMesh addresses this problem by connecting approved facts to the documents that depend on them and identifying content that needs re-evaluation when those facts change.

## How FactMesh Works

1. **Register approved facts:** Store verified product information and its source.
2. **Verify marketing claims:** Compare claims in marketing documents against approved facts.
3. **Track dependencies:** Maintain relationships between approved facts and the content that uses them.
4. **Detect changes:** Identify documents affected when an approved fact is updated.
5. **Human review:** Send affected documents to a review queue for correction and re-verification.
6. **Record approval:** Store publication approval evidence in the Blackboard.

## Key Features

- **Approved Fact Management:** Maintain structured product facts and version history.
- **Claim Verification:** Identify supported, conflicting, and unverified marketing claims.
- **Dependency Tracking:** Connect product facts with dependent marketing documents.
- **Change Impact Analysis:** Identify existing content affected by fact updates.
- **Human Review Queue:** Support correction, re-verification, and approval.
- **Approval Evidence:** Record publication approvals and content hashes.
- **Persistent Blackboard:** Store evidence, relationships, and approval records through Blackboard MCP.

## Demo Scenario: NovaTech NovaBuds Pro

FactMesh demonstrates its workflow using a fictional consumer electronics company, NovaTech, and its product, NovaBuds Pro.

### Example: Warranty Change

| Version | Approved warranty |
|---|---|
| Version 1 | 2 years |
| Version 2 | 3 years |

When the approved warranty changes, FactMesh identifies documents that still depend on the previous warranty information.

The affected content enters the human review workflow, where it can be corrected, verified again, and approved for publication.

The demo also includes an intentionally conflicting claim: a brochure advertises up to 50 hours of battery life, while the approved product specification allows up to 40 hours.

This demonstrates how FactMesh detects conflicting claims against approved product information.

## Technology Stack

| Component | Technology |
|---|---|
| Backend | Python |
| Dashboard | Streamlit |
| Blackboard integration | Blackboard MCP |
| Persistent state | Irys Stateful Swarms Blackboard |
| Data storage | JSON |
| Testing | Pytest, Node.js test suite |

## Architecture

```text
           Approved Product Facts
                    |
                    v
             Fact Management
                    |
                    v
            Claim Verification
                    |
                    v
          Evidence & Relationships
                    |
                    v
             Blackboard MCP
                    |
          +---------+---------+
          |                   |
          v                   v
    Dependency Tracking   Verification
          |               Findings
          v
    Change Impact Analysis
          |
          v
      Human Review Queue
          |
          v
    Re-verification
          |
          v
   Publication Approval
          |
          v
    Blackboard Evidence
```

## Project Structure

```text
FactMesh/
│
├── factmesh/
│   ├── dashboard.py
│   ├── inspect_blackboard.py
│   ├── data/
│   │   ├── approved_facts.json
│   │   ├── fact_versions.json
│   │   ├── review_queue.json
│   │   ├── verification_report.json
│   │   └── sources/
│   └── services/
│       ├── blackboard_service.py
│       ├── change_impact_service.py
│       ├── claim_verifier.py
│       ├── document_loader.py
│       └── report_service.py
│
├── packages/
│   └── blackboard-mcp/
│
├── sample_data/
│
├── src/
├── tests/
├── LICENSE
└── README.md
```

## Getting Started

### Prerequisites

- Python 3.12 or 3.13
- Node.js and npm
- Git

### 1. Clone the repository

```bash
git clone https://github.com/shashi-sharma16/FactMesh.git
cd FactMesh
```

### 2. Create and activate a Python virtual environment

Windows PowerShell:

```powershell
py -3.13 -m venv .venv
.venv\Scripts\Activate.ps1
```

### 3. Install Python dependencies

```powershell
python -m pip install --upgrade pip
pip install -e .
```

### 4. Install and build Blackboard MCP

```powershell
cd packages/blackboard-mcp
npm ci
npm run build
cd ../..
```

### 5. Initialize the Blackboard

```powershell
python -m factmesh.services.blackboard_service
```

This initializes the Blackboard integration and registers the available project evidence and approved facts.

### 6. Generate the verification report

```powershell
python -m factmesh.services.report_service
```

### 7. Launch the dashboard

```powershell
python -m streamlit run factmesh/dashboard.py
```

Open the local address displayed in your terminal, normally:

`http://localhost:8501`

## Testing

FactMesh's current test results:

| Test suite | Result |
|---|---|
| Python tests | 573 passed, 3 skipped |
| Blackboard MCP tests | 50 passed |
| npm audit | 0 vulnerabilities |

Run the Python tests:

```powershell
python -m pytest -q
```

Run the Blackboard MCP tests:

```powershell
cd packages/blackboard-mcp
npm test
```

Check npm dependencies:

```powershell
npm audit
```

## Current Demo Results

The latest generated verification report contains:

| Finding status | Count |
|---|---:|
| Supported | 10 |
| Conflicts | 1 |
| Unverified | 0 |
| **Total** | **11** |

The remaining conflict is the intentionally outdated 50-hour battery claim in the product brochure.

These results describe the current fictional demonstration dataset, not production performance.

## Built With Irys

FactMesh builds on the Irys Stateful Swarms framework and its Blackboard MCP infrastructure.

The Blackboard provides persistent state for evidence, observations, relationships, and publication approval records.

FactMesh adds a brand-governance workflow on top of that foundation, connecting product facts with marketing content and tracking the impact of changes.

## Acknowledgements

FactMesh is built upon the [Irys Stateful Swarms](https://github.com/dl1683/irys-stateful-swarms) framework.

The original framework was developed by its respective contributors and is distributed under the MIT License.

The original framework's licence and copyright notices are retained in this repository. FactMesh's application code and domain-specific workflows represent the additional work built on top of that foundation.

## Future Scope

- Support for additional document formats.
- More advanced evidence extraction and claim matching.
- Expanded relationship-aware impact analysis.
- Multi-product and multi-brand support.
- Integration with content management and marketing platforms.
- More comprehensive audit and review workflows.

---

**FactMesh — Keep every brand claim connected to its evidence.**