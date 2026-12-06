# Architecture

## Component and data flow

```mermaid
flowchart LR
    U[Upload 2-4 files] --> I[Ingestion\nMatter ID + Document IDs]
    I --> E[Extraction\ncandidate facts + page/line citations]
    E --> F[Flagging\nconflict / missing / duplicate]
    F --> W[Staff Review Workbench\nedit / reject / approve / sign-off]
    W -->|sign-off| G{Attorney gate}
    G -->|not signed off: 403| X[Access Denied]
    G -->|signed off| A[Attorney Portal\nAccept / Reject / Refer]
    I -.-> L[(Append-only audit log)]
    E -.-> L
    F -.-> L
    W -.-> L
    A -.-> L
    I --> D[(SQLite: matters, documents, facts, flags)]
```

## State machine

```mermaid
stateDiagram-v2
    [*] --> REGISTERED
    REGISTERED --> CANDIDATE_PARSED
    CANDIDATE_PARSED --> FLAGGED_REVIEW: blocking flags
    CANDIDATE_PARSED --> READY_FOR_REVIEW: no blocking flags
    FLAGGED_REVIEW --> READY_FOR_REVIEW: staff clear flags
    READY_FOR_REVIEW --> FLAGGED_REVIEW: new blocking flag
    READY_FOR_REVIEW --> APPROVED_REPORT: staff sign-off
    APPROVED_REPORT --> ATTORNEY_REVIEW: report unlocked
    ATTORNEY_REVIEW --> ATTORNEY_DECIDED: attorney decision
```

GitHub renders these diagrams automatically.
