# EpiLoad — user journeys and system workflows

Diagrams are Mermaid (render on GitHub, in VS Code with a Mermaid extension, or at mermaid.live).
Purple = AI decision support. Every AI output is advisory; the human step after it is mandatory.

## 1. Outpatient journey
```mermaid
flowchart LR
  A[Reception: search patient] -->|found| C
  A -->|not found| B[Register identity<br/>duplicate check: ID number, name+DOB]
  B --> C[Book appointment<br/>clinic, physician, free slot]
  C --> D[Arrival: check-in] --> E[Waiting queue]
  E --> F{Nursing observations needed?}
  F -->|yes| G[Clinic nurse: vitals]
  F -->|no| H
  G --> H[Physician consultation<br/>notes, diagnosis]
  H --> I[Orders: lab / imaging / prescription]
  I --> J{Outcome}
  J --> K[Follow-up booked by reception]
  J --> L[Discharged from clinic]
  J --> M[Admission request → Admissions & beds]
  J --> N[Emergency referral → ED triage]
```

## 2. Emergency and inpatient journey
```mermaid
flowchart TD
  A[Arrival at ED<br/>minimal registration allowed: unidentified] --> B[Triage nurse: intake + vital signs]
  B --> M1[[Model 1: safety pre-check + 5-level suggestion]]
  M1 -->|routine| C[Level applied, physician may override]
  M1 -->|flagged / life-threatening| D[Physician confirms or corrects]
  C --> E[Physician assessment & treatment]
  D --> E
  E --> F{Decision}
  F -->|discharge home| G[Discharge record]
  F -->|admit| H[Admission request]
  H --> I[Bed manager allocates bed + equipment<br/>transactional, no double booking]
  I --> J[Inpatient care: nursing, orders, results, care plans]
  J --> K[Reassessment any time → Model 1 again]
  K --> J
  J --> L{Outcome}
  L -->|discharge| G
  L -->|transfer needed| T[Transfer workflow §3]
```

## 3. Transfer workflow and service events (multi-agent communication)
```mermaid
sequenceDiagram
  participant FS as Forecast service (Model 2)
  participant AS as Assessment service (Model 1)
  participant MD as Physician (origin)
  participant CS as Coordination service (Model 3)
  participant TC as Transfer coordinator
  participant RH as Receiving hospital
  participant AMB as Ambulance dispatcher
  FS-->>TC: event capacity.overload_predicted (unit, peak, horizon)
  MD->>AS: request latest valid assessment
  AS-->>MD: assessment (level, flags, time)
  MD->>CS: transfer.clearance_recorded (needs, stability, obstetric review)
  TC->>CS: rank destinations
  CS-->>TC: ranked list + reasons (bed type, equipment, specialty, staffing, occupancy, forecast, travel, ambulance)
  TC->>RH: transfer.requested (handover summary)
  RH-->>TC: transfer.accepted → bed/equipment reserved (expires)
  MD->>TC: transfer.recheck_done
  TC->>AMB: transport.requested
  AMB-->>TC: transport.assigned → departed
  RH-->>TC: transfer.arrived → origin bed released, destination allocation confirmed
```
Rules: events carry an idempotency key; every state change is one database transaction with an audit event; failed
deliveries are retried by the scheduler; no AI component can create `accepted`, `departed` or treatment orders.

## 4. Supporting services
```mermaid
flowchart LR
  O[Physician order] --> P{Type}
  P -->|lab| L1[Lab queue: collect specimen] --> L2[Result entry] --> L3[Verification] --> L4[Published to chart + notification]
  P -->|imaging| R1[Radiology: schedule] --> R2[Exam done] --> R3[Radiologist report signed] --> R4[Published to chart]
  P -->|medication| M1[Pharmacist verification<br/>allergy, pregnancy, interactions] --> M2[Dispense] --> M3[Nurse administers on MAR]
```

## 5. Capacity accounting (single source of truth)
```
physical capacity      = beds that exist in the unit
unavailable            = beds blocked or being cleaned (+ broken equipment)
operational capacity   = min(physical − unavailable, nurses on shift × beds-per-nurse)
occupied               = beds with an allocated patient           ← from patient movements only
reserved               = beds held for accepted incoming transfers / admissions (expire automatically)
available              = operational − occupied − reserved
predicted (Model 2)    = shown next to observed values, never written into the counts above
```
