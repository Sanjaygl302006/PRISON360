# PRISON360 — Technical Architecture Diagrams (`PRISON360_ARCHITECTURE_DIAGRAMS.md`)

## 1. Overall System Architecture
```mermaid
flowchart LR
    User["Authorized Officer / Admin"] --> Proxy["Nginx HTTPS + WSS Proxy"]
    Proxy --> FE["Next.js 15 Frontend (:3000)"]
    Proxy --> BE["FastAPI Backend (:8000)"]
    BE --> DB["PostgreSQL 16 / SQLite"]
    BE --> Vault["Protected Evidence Vault (LocalProtectedStorage)"]
    BE --> ASR["faster-whisper (small) + VAD"]
    BE --> NLP["ContextualRulesClassifier"]
```

## 2. Recorded Audio & Contextual Alert Pipeline
```mermaid
flowchart TD
    Upload["POST /recordings/upload"] --> Val["Extension + Magic-Byte + Size Check"]
    Val --> Store["Save UUID File + SHA-256"]
    Store --> ASR["faster-whisper (task=transcribe)"]
    ASR --> LID["Language ID (kn/hi/ta/te/ml/en/mixed)"]
    LID --> Ctx["ContextualRulesClassifier + Neighbor Context"]
    Ctx -->|"DIRECT_INDICATOR"| Alert["Deduplicated Alert + WS Broadcast"]
    Ctx -->|"REPORTED / HYPOTHETICAL / ROUTINE"| Seg["Segment Stored (No Alert)"]
```

## 3. Authentication, RBAC & Prison Isolation
```mermaid
flowchart LR
    Req["HTTP / WebSocket Request"] --> JWT["Decode HS256 JWT"]
    JWT --> Active["Verify Active User & Role"]
    Active --> Perm["require_permissions(...)"]
    Perm --> Scope["_assert_prison_scope(prison_id)"]
    Scope --> Handler["Route Handler + AuditLog"]
```

## 4. Incident & Evidence Vault Lifecycle
```mermaid
stateDiagram-v2
    [*] --> NEW: Contextual Alert
    NEW --> UNDER_REVIEW
    UNDER_REVIEW --> CONFIRMED
    UNDER_REVIEW --> FALSE_POSITIVE
    CONFIRMED --> ESCALATED: Linked Incident Created
    ESCALATED --> RESOLVED
    FALSE_POSITIVE --> [*]
    RESOLVED --> [*]
```

## 5. Evidence Chain of Custody
```mermaid
flowchart LR
    Intake["UPLOADED_AND_STORED (SHA-256)"] --> View["ACCESSED_VIEWED"]
    View --> Verify["CHECKSUM_VERIFIED"]
    Verify --> Hold["LEGAL_HOLD_APPLIED / RELEASED"]
    Hold --> Export["TRANSFERRED / EXPORTED"]
```
