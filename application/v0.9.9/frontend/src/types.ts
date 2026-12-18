export type Role = "nurse" | "clinician" | "manager" | "coordinator" | "bed_manager" | "resource_officer" | "dispatcher" | "transport" | "regional" | "admin";
export interface User { username: string; display_name: string; role: Role; hospital_id: string | null; must_change_password: boolean; staff_id?: number | null; position?: string | null; department_id?: number | null; persona?: string; permissions?: string[] }

export interface Dept {
  id: number; kind: "general" | "icu"; name: string; physical: number; in_service: number; out_of_service: number;
  nurses_on_shift: number; beds_per_nurse: number; staffed: number; occupied: number; reserved: number; available: number;
  free_physical: number; isolation_total: number; isolation_free: number; rate: number | null; verified_at: string; stale: boolean;
  actual_status: "normal" | "high_actual" | "critical_actual";
}
export interface Alert {
  id: number; hospital_id: string; hospital_name?: string; kind: string; level: string; basis: string; message: string;
  opened_at: string; escalated_at: string; last_seen_at: string; closed_at: string | null; notifications: number; acknowledged_by: string | null;
}
export interface Forecast {
  status: string; reason?: string; peak?: number; max_daily?: number; score?: number | null; score_type?: string;
  daily_model?: string; peak_model?: string; assumed_staffed?: number; computed_at?: string; age_hours?: number; trigger?: string;
  daily?: { day: string; rate: number; estimated_occupied: number; estimated_free: number }[]; input_sources?: string[];
}
export interface Hospital {
  id: string; name: string; short_name: string; latitude: number; longitude: number; identity_type: string; data_origin: string;
  active: boolean; location_quality: string; published_beds: number | null; published_year: number | null; source_url: string;
  departments: { general: Dept; icu: Dept };
  ventilators: { total: number; operational: number; maintenance: number; in_use: number; reserved: number; available: number };
  ambulances: { total: number; available: number; by_status: Record<string, number> };
  specialties: string[]; forecast?: Record<string, Forecast>; alerts?: Alert[];
}
export interface Network { hosted_demo?: boolean; today: string; hospitals: Hospital[]; seed_scenario: string; scheduler: any; user: User }

export interface PatientRow {
  chart_access?: boolean;
  id: string; mrn: string; full_name: string; national_id: string | null; diagnosis: string; allergies: string; fall_risk: boolean; conditions: string[]; age: number; sex: string; status: string; department_kind: string | null; specialty: string | null;
  needs_vent: boolean; needs_isolation: boolean; needs_advanced: boolean; seed_census: boolean; created_at: string; admitted_at: string | null;
  bed: string | null; suggested_level: number | null; review_action: string | null; assessment_id: string | null; assessment_seq: number;
  confirmed_level: number | null; awaiting_confirmation: boolean; cleared: boolean;
  transfer: { id: string; state: string; destination: string; origin: string } | null;
}
export interface AssessmentItem {
  id: string; seq: number; created_at: string; created_by: string; suggested_level: number | null; action: string; stability: string;
  confirmed_level: number | null; reviewed_by: string | null; reviewed_at: string | null; model_source?: string | null; result?: any; review?: any;
}
export interface PatientDetail extends PatientRow {
  assessments: AssessmentItem[];
  allocations: { hospital_id: string; bed: string; ventilator: string | null; started_at: string; ended_at: string | null; start_reason: string; end_reason: string | null }[];
  transfers: Transfer[];
}
export interface Candidate {
  id: string; name: string; short_name: string; eligible: boolean; reasons: string[]; minutes: number | null; peak: number | null;
  forecast_status: string; forecast_computed_at: string | null; penalty: number | null; score: number | null; available: number;
  staffed: number; occupied: number; threshold: number; rank: number | null; pressure?: "low" | "moderate" | "high" | "very_high" | "unknown"; explanation?: string;
}
export interface Transfer {
  id: string; patient_id: string; origin: string; destination: string; origin_name: string; destination_name: string; state: string;
  confirmed_level: number | null; department_kind: string; specialty: string; needs_vent: boolean; needs_isolation: boolean; needs_advanced: boolean;
  ranking: Candidate | null; bed: string | null; ambulance_id: string | null; reserved_until: string | null; recheck_at: string | null;
  recheck_current: boolean; recheck_by: string | null; reason: string | null; ambulance_returned: boolean; requested_by: string;
  created_at: string; updated_at: string; departed_at: string | null; arrived_at: string | null;
  handover?: { name: string; mrn: string; age: number; sex: string; diagnosis: string; conditions: string[]; allergies: string; blood_type: string;
    pregnancy_status: string; gestation_weeks: number | null; ai_level: number | null; confirmed_level: number | null; confirmed_by: string | null;
    rationale: string | null; vitals: Record<string, any> | null; medications: string[] } | null;
  // v0.8 transfer module
  initiation?: string; review_status?: string; info_request?: string | null; info_response?: string | null;
  clinical_accepted_by?: string | null; operational_confirmed_by?: string | null; identity_confirmed_by?: string | null; handover_notes?: string | null;
  outcome?: string | null; waiting_on?: string; patient_name?: string | null; direction?: "incoming" | "outgoing" | "network"; my_turn?: boolean;
  transport?: { level: string; ambulance: string | null; ambulance_id: string; crew: string; status: string; planned_minutes: number | null; delay_minutes: number;
    updates: { at: string; by: string; kind: string; text: string; delay_minutes: number; severity: string }[]; assigned_by: string;
    departed_at: string | null; arrived_at: string | null; returned_at: string | null } | null;
  decision?: { rationale?: string | null; receiving_care?: string | null; transport_level: string | null; escort: string | null; risks?: string | null;
    decided_by?: string | null; nurse_summary?: string | null; nurse_by?: string | null } | null;
  tasks?: TransferTask[]; blockers?: string[]; next_actions?: { action: string; label: string }[];
  events?: { kind: string; actor: string | null; hospital_id: string | null; at: string; detail: Record<string, any> }[];
}
export interface TransferTask { id: number; hospital_id: string; role: string; title: string; mandatory: boolean; status: string; done_by: string | null; done_at: string | null; note: string | null; mine: boolean }
export interface Review {
  id: number; patient_id: string; initiation: string; reason: string; status: string; started_by: string; started_at: string;
  nurse_by: string | null; nurse_at: string | null; nurse_summary: string | null; assessment_id: string | null; decided_by: string | null; decided_at: string | null;
  rationale: string | null; receiving_care: string | null; transport_level: string | null; escort: string | null; risks: string | null;
  patient_name?: string; mrn?: string; department_kind?: string | null; patient_status?: string; ready_to_request?: boolean; my_turn?: boolean;
}
export interface Ambulance { id: string; call_sign: string; status: string; advanced: boolean; vent_capable: boolean; isolation_capable: boolean; transfer_id: string | null }
export interface Center { role: string; hospital_id: string | null; transfers: Transfer[]; reviews: Review[]; ambulances: Ambulance[]; crew_options: { staff_id: number; username: string }[]; counts: { my_turn: number; active: number } }
