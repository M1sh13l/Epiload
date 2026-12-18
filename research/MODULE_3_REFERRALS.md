# Module 3 — Hospital referral and transfer coordination

## Nature of the component
**Rule-based resource eligibility, ranking and transfer orchestration.** It is not a third trained predictive model; the application combines two predictive research streams with transparent referral constraints.

## Candidate decision inputs
Patient stability and urgency, required care level (ICU/ward), specialty and equipment, staff and usable beds, current occupancy, forecast pressure, ambulance availability, travel duration, maximum permitted travel time, and receiving-hospital acceptance.

## Suggested processing
1. Reject candidates that cannot satisfy hard constraints.
2. Rank eligible candidates using documented operational criteria.
3. Show the rationale for each ranking.
4. Require an authorized human to submit/approve a referral.
5. Record receiving-hospital acceptance or rejection and transfer status.
6. Update source/destination actual census at the appropriate confirmed completion state.
7. Keep forecast values separate from observed occupancy.

## Network and testing
Early research referenced a five-hospital Jeddah network; later presentation materials described seven simulated hospitals. Record the exact fixture version used in each run rather than describing either number as universally final.

## Required safeguards and verification
- No transfer when bed type, specialty or safety constraints fail.
- No negative free beds or duplicate transfer application.
- Role-based authorization, audit trails and clear state transitions.
- Transport failures/aborted transfers and destination refusal.
- Capacity changes reflected consistently in hospital and regional dashboards.
- Test data are synthetic unless separately documented.

## Claims boundary
Simulation can test software constraints and workflow consistency, but it does not demonstrate patient outcome improvement, clinical acceptance, ambulance dispatch integration, or real-time Saudi hospital connectivity.
