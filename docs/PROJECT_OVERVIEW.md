# Project overview

## Motivation
Outbreak-driven patient surges can exceed emergency, ward and ICU capacity, strain staff, and delay referrals across hospitals. EpiLoad explores a regional decision-support workflow spanning urgent patient assessment, anticipation of capacity stress, and coordinated referrals.

## Objectives
1. Provide advisory patient triage levels 1–5 for clinician review.
2. Forecast demand/capacity conditions over the next **seven days**.
3. Identify eligible receiving hospitals based on resources and constraints.
4. Enable authorized transfers and reflect confirmed transfers in live occupancy.
5. Offer role-specific clinical, hospital-management and regional-command views.

## User journeys
- Clinician: register or select patient → validate intake → request advisory triage → clinician reviews the result.
- Hospital manager: inspect operational capacity and predicted pressure; distinguish current available beds from forecasts.
- Regional coordinator: review eligible hospital rankings → request transfer → receiving hospital confirms/rejects → track status → update occupancy only after the relevant confirmed state transition.

## Definitions
- **Occupied beds:** actual operational count, not predicted occupancy.
- **Operational capacity:** staffed/usable beds, distinct from nominal physical beds.
- **Forecast:** planning estimate for future days, not a replacement for current inventory.
- **Referral recommendation:** rule-based filtering/ranking, not an independently trained third AI model.
- **Clinical decision:** made by authorized staff, never automatically by the classifier.

## Major limitations
NHAMCS and NHS data are not direct validation on Saudi patients or hospitals. Triage experiments showed weak macro-class performance and limited support for the rarest urgency class. Forecast alerts have false positives; seasonal and site shift remain concerns. Simulated hospital data and workflow tests do not constitute real clinical impact studies. Public claims should distinguish the older implementation snapshot, later research, and final tested versions.
