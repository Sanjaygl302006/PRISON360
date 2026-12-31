# 04 — System, AI & Security Workflows
## Prison Voice & Video Intelligence Platform

---

## 1. End-to-End Threat Screening Workflow (Audio, Video & Live)

```mermaid
flowchart LR
    A["Authorized Source<br/>(Upload / Live / Camera)"] -->|Magic-byte + Consent Gate| B["Protected Storage<br/>+ SHA-256 + AES-256-GCM"]
    B -->|asyncio.to_thread| C["ASR + LID + Diarization<br/>(faster-whisper / lid-codemix-v2)"]
    B -->|cv2 / PyAV| V["Video Analysis<br/>(opencv-motion-safety-v1)"]
    C --> D["Contextual Classifier<br/>+ YAML Rules + DravidianCodeMix"]
    D --> E{"Direct Threat &<br/>Above Threshold?"}
    V --> U["UnifiedEvent A/V<br/>Timestamp Correlator"]
    D --> U
    E -->|No / Joke / Reported| F["Save Transcript + Detection Log<br/>(No High-Priority Alert)"]
    E -->|Yes| G["Create Alert + Escalation SLA<br/>+ WebSocket Broadcast"]
    G --> H["Human Officer Review<br/>(Acknowledge / Escalate / Incident)"]
    H --> I["Evidence Vault + Hash Ledger<br/>+ PDF/CSV Report"]
```

### Trust Boundaries & Failure Handling
1. **Boundary 1 (Browser → FastAPI):** JWT validated against active `UserSession`, prison scope checked, role permission enforced on backend before touching files or DB.
2. **Boundary 2 (API Route → Whisper / OpenCV Worker):** Transcription runs via `await asyncio.to_thread(...)`; if local Whisper weights are unavailable, the recording stays safely saved with status `TRANSCRIPTION_PENDING` (never fabricated text).
3. **Boundary 3 (Optional External LLM / Translation Vault):** External calls are **off by default**. Keys are decrypted only inside backend services from the AES-256-GCM vault (`ai_provider_vault.py`) and never sent to the browser. Network errors return HTTP `503` explicitly.
4. **Boundary 4 (AI Alert → Officer Action):** Alerts always remain advisory until reviewed by an officer (`alerts:review` / `incidents:manage`). Deleting recordings under legal hold or open incidents is blocked with HTTP `409 Conflict`.

---

## 2. Live Monitoring & Full-Session Archival Workflow (`/live` & `/cameras`)

```mermaid
sequenceDiagram
    participant Officer as Authorized Officer Browser
    participant API as FastAPI Backend
    participant ASR as Local Faster-Whisper Thread
    participant Hub as AlertBroadcastHub (WS)

    Officer->>API: POST /api/v1/live/sessions (consent confirmed)
    API-->>Officer: Session ID + ACTIVE status
    loop Every Chunk Interval
        Officer->>API: POST /live/sessions/{id}/transcribe-chunk (audio blob)
        API->>ASR: asyncio.to_thread(transcribe_file)
        ASR-->>API: Segment text + LID + timestamps
        API->>API: ContextualRulesClassifier + Alert persist
        API->>Hub: Broadcast alert/notification (prison + RBAC filtered)
        Hub-->>Officer: Live transcript + priority alert
    end
    Officer->>API: POST /live/sessions/{id}/stop
    Officer->>API: POST /recordings/upload (full MediaRecorder WebM + manual_transcript fallback)
    API-->>Officer: Saved Recording ID (error caught cleanly in UI if offline)
```

---

## 3. Two-Person Evidence Approval & Tamper-Evident Ledger Workflow

```mermaid
stateDiagram-v2
    [*] --> PENDING: Officer Requests Sensitive Action
    PENDING --> APPROVED: Second Authorized Officer Approves<br/>(requester_id != approver_id)
    PENDING --> REJECTED: Second Officer Rejects
    PENDING --> CANCELLED: Requester Cancels
    PENDING --> EXPIRED: TTL Elapsed
    APPROVED --> EXECUTING: Execution Triggered
    EXECUTING --> COMPLETED: Action Done + EvidenceLedgerEvent Appended
    EXECUTING --> FAILED: Error Recorded Safely
```

- **Strict Separation of Duties:** Requesters cannot approve their own requests even across different sessions; all approvals require valid prison access and eligible approver role permissions.
- **Cryptographic Integrity Chain:** Every evidence registration, verification, custody transfer, or export appends an `EvidenceLedgerEvent` hashed with canonical JSON + `previous_event_hash` (`SHA-256`), and periodic checkpoints are signed with `Ed25519`.

---

## 4. Human Annotation Studio Workflow (Blind Pass 2) (`/annotations`)

1. Authorized supervisor imports non-privileged, consented, PII-scrubbed samples (`ANNOTATOR` cannot import or see prisoner recordings).
2. Annotator 1 submits Pass 1 (`DRAFT` → locked `SUBMITTED`).
3. Annotator 2 views the same conversation **blind** (peer labels/rationale hidden by the backend API until both passes are submitted).
4. Once Pass 2 submits, the backend checks agreement automatically (`AGREED` vs. `DISAGREEMENT`) and updates Cohen's Kappa (`κ`) metrics strictly separating `Synthetic` vs `Real` samples.
5. Disagreements route to a `SUPERVISOR` (`annotations:adjudicate`, self-adjudication blocked with `403`).
