"""Relational schema (SQLAlchemy 2.0). Alembic migrations are generated from these definitions."""
from datetime import datetime, date
from sqlalchemy import (String, Integer, Float, Boolean, DateTime, Date, ForeignKey, Text, JSON, CheckConstraint,
                        UniqueConstraint, Index, text)
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column, relationship

from datetime import timezone as _tz
from sqlalchemy.types import TypeDecorator

J = JSON().with_variant(JSONB(), "postgresql")


class UTCDateTime(TypeDecorator):
    """Timestamps are always stored in UTC and returned timezone-aware. SQLite has no time zones, so without this a
    local (+03:00) time would be stored as its wall-clock digits and read back as UTC."""
    impl = DateTime(timezone=True)
    cache_ok = True

    def process_bind_param(self, value, dialect):
        if value is None:
            return None
        if value.tzinfo is None:
            value = value.replace(tzinfo=_tz.utc)
        value = value.astimezone(_tz.utc)
        return value.replace(tzinfo=None) if dialect.name == "sqlite" else value

    def process_result_value(self, value, dialect):
        if value is None:
            return None
        return value.replace(tzinfo=_tz.utc) if value.tzinfo is None else value.astimezone(_tz.utc)


TS = UTCDateTime()


class Base(DeclarativeBase):
    pass


class Setting(Base):
    __tablename__ = "setting"
    key: Mapped[str] = mapped_column(String(64), primary_key=True)
    value: Mapped[float] = mapped_column(Float)


class Meta(Base):
    __tablename__ = "meta"
    key: Mapped[str] = mapped_column(String(64), primary_key=True)
    value: Mapped[str] = mapped_column(Text)


class Hospital(Base):
    __tablename__ = "hospital"
    id: Mapped[str] = mapped_column(String(16), primary_key=True)
    name: Mapped[str] = mapped_column(String(200), unique=True)
    short_name: Mapped[str] = mapped_column(String(60))
    city: Mapped[str] = mapped_column(String(80), default="Jeddah")
    latitude: Mapped[float] = mapped_column(Float)
    longitude: Mapped[float] = mapped_column(Float)
    location_quality: Mapped[str] = mapped_column(String(200), default="")
    identity_type: Mapped[str] = mapped_column(String(40), default="real_public_reference")
    data_origin: Mapped[str] = mapped_column(String(200), default="simulated")
    published_beds: Mapped[int | None] = mapped_column(Integer, nullable=True)
    published_year: Mapped[int | None] = mapped_column(Integer, nullable=True)
    source_url: Mapped[str] = mapped_column(String(500), default="")
    active: Mapped[bool] = mapped_column(Boolean, default=True)
    created_at: Mapped[datetime] = mapped_column(TS)
    departments = relationship("Department", back_populates="hospital", order_by="Department.kind")


class Department(Base):
    __tablename__ = "department"
    __table_args__ = (UniqueConstraint("hospital_id", "kind"), CheckConstraint("kind IN ('general','icu')"),
                      CheckConstraint("beds_per_nurse > 0"))
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    hospital_id: Mapped[str] = mapped_column(ForeignKey("hospital.id"))
    kind: Mapped[str] = mapped_column(String(16))
    name: Mapped[str] = mapped_column(String(100))
    beds_per_nurse: Mapped[int] = mapped_column(Integer)
    nurses_per_shift: Mapped[int | None] = mapped_column(Integer, nullable=True)  # planned nurses on each 12-h shift (roster target)
    verified_at: Mapped[datetime] = mapped_column(TS)
    forecast_dirty: Mapped[bool] = mapped_column(Boolean, default=True)
    hospital = relationship("Hospital", back_populates="departments")


class Room(Base):
    __tablename__ = "room"
    __table_args__ = (UniqueConstraint("department_id", "label"),)
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    department_id: Mapped[int] = mapped_column(ForeignKey("department.id"))
    label: Mapped[str] = mapped_column(String(40))
    isolation: Mapped[bool] = mapped_column(Boolean, default=False)


class Bed(Base):
    __tablename__ = "bed"
    __table_args__ = (
        CheckConstraint("status IN ('available','occupied','reserved','out_of_service')"),
        CheckConstraint("(status IN ('available','out_of_service') AND patient_id IS NULL) OR "
                        "(status IN ('occupied','reserved') AND patient_id IS NOT NULL)"),
        Index("uq_bed_patient_occupied", "patient_id", unique=True,
              postgresql_where=text("status = 'occupied'"), sqlite_where=text("status = 'occupied'")),
        Index("uq_bed_patient_reserved", "patient_id", unique=True,
              postgresql_where=text("status = 'reserved'"), sqlite_where=text("status = 'reserved'")),
        Index("ix_bed_room_status", "room_id", "status"),
    )
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    room_id: Mapped[int] = mapped_column(ForeignKey("room.id"))
    label: Mapped[str] = mapped_column(String(40))
    status: Mapped[str] = mapped_column(String(20), default="available")
    patient_id: Mapped[str | None] = mapped_column(ForeignKey("patient.id"), nullable=True)
    unavailable_reason: Mapped[str | None] = mapped_column(String(20), nullable=True)  # cleaning | maintenance (with status out_of_service)


class Staff(Base):
    __tablename__ = "staff"
    __table_args__ = (CheckConstraint("role IN ('nurse','physician','respiratory_therapist','other')"),
                      Index("ix_staff_dept_shift", "department_id", "role", "on_shift", "active"),
                      Index("uq_staff_employee_no", "employee_no", unique=True))
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    hospital_id: Mapped[str] = mapped_column(ForeignKey("hospital.id"))
    department_id: Mapped[int | None] = mapped_column(ForeignKey("department.id"), nullable=True)
    code: Mapped[str] = mapped_column(String(40), unique=True)
    display_name: Mapped[str] = mapped_column(String(100))
    role: Mapped[str] = mapped_column(String(30))
    on_shift: Mapped[bool] = mapped_column(Boolean, default=False)
    active: Mapped[bool] = mapped_column(Boolean, default=True)
    # Profile (v0.4) — editable by the hospital manager / administrator; contact details by the staff member
    employee_no: Mapped[str | None] = mapped_column(String(20), nullable=True)
    email: Mapped[str | None] = mapped_column(String(120), nullable=True)
    phone: Mapped[str | None] = mapped_column(String(30), nullable=True)
    gender: Mapped[str | None] = mapped_column(String(10), nullable=True)
    nationality: Mapped[str | None] = mapped_column(String(40), nullable=True)
    job_title: Mapped[str | None] = mapped_column(String(60), nullable=True)
    license_no: Mapped[str | None] = mapped_column(String(30), nullable=True)
    license_expiry: Mapped[date | None] = mapped_column(Date, nullable=True)
    hire_date: Mapped[date | None] = mapped_column(Date, nullable=True)
    certifications: Mapped[list] = mapped_column(J, default=list)
    # Position (v0.6). Nurses: staff_nurse | charge_nurse | head_nurse | director_of_nursing.
    # Physicians: resident | specialist | consultant. Access in the application follows the position.
    position: Mapped[str | None] = mapped_column(String(24), nullable=True)


class Ventilator(Base):
    __tablename__ = "ventilator"
    __table_args__ = (CheckConstraint("status IN ('operational','maintenance')"),
                      Index("uq_vent_patient", "patient_id", unique=True,
                            postgresql_where=text("patient_id IS NOT NULL"), sqlite_where=text("patient_id IS NOT NULL")),
                      Index("uq_vent_transfer", "reserved_transfer_id", unique=True,
                            postgresql_where=text("reserved_transfer_id IS NOT NULL"), sqlite_where=text("reserved_transfer_id IS NOT NULL")))
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    hospital_id: Mapped[str] = mapped_column(ForeignKey("hospital.id"))
    code: Mapped[str] = mapped_column(String(40), unique=True)
    status: Mapped[str] = mapped_column(String(20), default="operational")
    patient_id: Mapped[str | None] = mapped_column(ForeignKey("patient.id"), nullable=True)
    reserved_transfer_id: Mapped[str | None] = mapped_column(ForeignKey("transfer.id", use_alter=True), nullable=True)


class Ambulance(Base):
    __tablename__ = "ambulance"
    __table_args__ = (CheckConstraint("status IN ('available','reserved','transit','returning','out_of_service')"),)
    id: Mapped[str] = mapped_column(String(40), primary_key=True)
    hospital_id: Mapped[str] = mapped_column(ForeignKey("hospital.id"))
    call_sign: Mapped[str] = mapped_column(String(40))
    advanced: Mapped[bool] = mapped_column(Boolean, default=False)
    vent_capable: Mapped[bool] = mapped_column(Boolean, default=False)
    isolation_capable: Mapped[bool] = mapped_column(Boolean, default=False)
    status: Mapped[str] = mapped_column(String(20), default="available")


class Capability(Base):
    __tablename__ = "capability"
    hospital_id: Mapped[str] = mapped_column(ForeignKey("hospital.id"), primary_key=True)
    specialty: Mapped[str] = mapped_column(String(40), primary_key=True)


class Route(Base):
    __tablename__ = "route"
    __table_args__ = (CheckConstraint("minutes > 0"), CheckConstraint("origin <> destination"))
    origin: Mapped[str] = mapped_column(ForeignKey("hospital.id"), primary_key=True)
    destination: Mapped[str] = mapped_column(ForeignKey("hospital.id"), primary_key=True)
    minutes: Mapped[float] = mapped_column(Float)
    source: Mapped[str] = mapped_column(String(60))


class Account(Base):
    __tablename__ = "account"
    __table_args__ = (Index("uq_account_staff", "staff_id", unique=True),)
    username: Mapped[str] = mapped_column(String(60), primary_key=True)
    display_name: Mapped[str] = mapped_column(String(100))
    role: Mapped[str] = mapped_column(String(20))
    hospital_id: Mapped[str | None] = mapped_column(ForeignKey("hospital.id"), nullable=True)
    password_hash: Mapped[str] = mapped_column(String(200))
    must_change_password: Mapped[bool] = mapped_column(Boolean, default=True)
    active: Mapped[bool] = mapped_column(Boolean, default=True)
    failed_attempts: Mapped[int] = mapped_column(Integer, default=0)
    locked_until: Mapped[datetime | None] = mapped_column(TS, nullable=True)
    created_at: Mapped[datetime] = mapped_column(TS)
    last_login_at: Mapped[datetime | None] = mapped_column(TS, nullable=True)
    staff_id: Mapped[int | None] = mapped_column(ForeignKey("staff.id"), nullable=True)  # nurse account ↔ roster entry
    email: Mapped[str | None] = mapped_column(String(120), nullable=True, index=True)
    approval_status: Mapped[str] = mapped_column(String(10), default="approved")  # approved | pending | rejected
    reset_requested_at: Mapped[datetime | None] = mapped_column(TS, nullable=True)


class AuthSession(Base):
    __tablename__ = "auth_session"
    token_hash: Mapped[str] = mapped_column(String(64), primary_key=True)
    username: Mapped[str] = mapped_column(ForeignKey("account.username"))
    expires_at: Mapped[datetime] = mapped_column(TS, index=True)
    created_at: Mapped[datetime] = mapped_column(TS)
    last_activity_at: Mapped[datetime | None] = mapped_column(TS, nullable=True)


class Patient(Base):
    __tablename__ = "patient"
    __table_args__ = (CheckConstraint("status IN ('waiting','admitted','in_transit','discharged')"),
                      CheckConstraint("age BETWEEN 18 AND 120"), Index("ix_patient_hospital_status", "hospital_id", "status"))
    id: Mapped[str] = mapped_column(String(24), primary_key=True)
    mrn: Mapped[str] = mapped_column(String(24), unique=True)
    hospital_id: Mapped[str] = mapped_column(ForeignKey("hospital.id"))
    age: Mapped[int] = mapped_column(Integer)
    sex: Mapped[str] = mapped_column(String(10))
    status: Mapped[str] = mapped_column(String(16))
    department_kind: Mapped[str | None] = mapped_column(String(16), nullable=True)
    specialty: Mapped[str | None] = mapped_column(String(40), nullable=True)
    needs_vent: Mapped[bool] = mapped_column(Boolean, default=False)
    needs_isolation: Mapped[bool] = mapped_column(Boolean, default=False)
    needs_advanced: Mapped[bool] = mapped_column(Boolean, default=False)
    cleared_assessment_id: Mapped[str | None] = mapped_column(String(40), nullable=True)
    seed_census: Mapped[bool] = mapped_column(Boolean, default=False)
    created_at: Mapped[datetime] = mapped_column(TS)
    admitted_at: Mapped[datetime | None] = mapped_column(TS, nullable=True)
    discharged_at: Mapped[datetime | None] = mapped_column(TS, nullable=True)
    created_by: Mapped[str] = mapped_column(String(60))
    # Identity & clinical profile (v0.3)
    full_name: Mapped[str] = mapped_column(String(120), default="")
    national_id: Mapped[str | None] = mapped_column(String(10), nullable=True, index=True)
    date_of_birth: Mapped[date | None] = mapped_column(Date, nullable=True)
    allergies: Mapped[str] = mapped_column(String(300), default="")          # "" = not recorded, "NKDA" = none known
    diagnosis: Mapped[str] = mapped_column(String(200), default="")          # admitting problem
    conditions: Mapped[list] = mapped_column(J, default=list)               # chronic conditions
    fall_risk: Mapped[bool] = mapped_column(Boolean, default=False)
    assigned_staff_id: Mapped[int | None] = mapped_column(ForeignKey("staff.id"), nullable=True, index=True)
    attending_staff_id: Mapped[int | None] = mapped_column(ForeignKey("staff.id", name="fk_patient_attending"), nullable=True, index=True)
    source: Mapped[str] = mapped_column(String(200), default="registered")  # provenance of the clinical profile
    # Registration & obstetric profile (v0.5)
    id_type: Mapped[str] = mapped_column(String(16), default="national_id")  # national_id | iqama | gcc_id | passport | unidentified
    id_number: Mapped[str | None] = mapped_column(String(20), nullable=True, index=True)
    nationality: Mapped[str | None] = mapped_column(String(40), nullable=True)
    phone: Mapped[str | None] = mapped_column(String(20), nullable=True)
    emergency_contact: Mapped[str | None] = mapped_column(String(120), nullable=True)
    emergency_phone: Mapped[str | None] = mapped_column(String(20), nullable=True)
    blood_type: Mapped[str] = mapped_column(String(8), default="unknown")   # A+ … O- | unknown
    pregnancy_status: Mapped[str] = mapped_column(String(14), default="not_applicable")  # not_applicable | not_pregnant | pregnant | unknown | postpartum
    gestation_weeks: Mapped[int | None] = mapped_column(Integer, nullable=True)
    gravida: Mapped[int | None] = mapped_column(Integer, nullable=True)
    para: Mapped[int | None] = mapped_column(Integer, nullable=True)
    abortions: Mapped[int | None] = mapped_column(Integer, nullable=True)  # miscarriages / terminations
    breastfeeding: Mapped[bool] = mapped_column(Boolean, default=False)


class VitalSign(Base):
    __tablename__ = "vital_sign"
    __table_args__ = (Index("ix_vital_patient_time", "patient_id", "taken_at"),)
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    patient_id: Mapped[str] = mapped_column(ForeignKey("patient.id"))
    taken_at: Mapped[datetime] = mapped_column(TS)
    hr: Mapped[int | None] = mapped_column(Integer, nullable=True)
    sbp: Mapped[int | None] = mapped_column(Integer, nullable=True)
    dbp: Mapped[int | None] = mapped_column(Integer, nullable=True)
    rr: Mapped[int | None] = mapped_column(Integer, nullable=True)
    spo2: Mapped[int | None] = mapped_column(Integer, nullable=True)
    temp: Mapped[float | None] = mapped_column(Float, nullable=True)
    on_oxygen: Mapped[bool | None] = mapped_column(Boolean, nullable=True)
    consciousness: Mapped[str] = mapped_column(String(12), default="alert")  # alert | confusion | voice | pain | unresponsive
    pain: Mapped[int | None] = mapped_column(Integer, nullable=True)
    glucose: Mapped[float | None] = mapped_column(Float, nullable=True)      # mmol/L
    news2: Mapped[int | None] = mapped_column(Integer, nullable=True)
    recorded_by: Mapped[str] = mapped_column(String(60))
    source: Mapped[str] = mapped_column(String(40), default="charted")      # charted | source_record | generated


class MedOrder(Base):
    __tablename__ = "med_order"
    __table_args__ = (CheckConstraint("status IN ('active','stopped')"),)
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    patient_id: Mapped[str] = mapped_column(ForeignKey("patient.id"), index=True)
    drug: Mapped[str] = mapped_column(String(100))
    dose: Mapped[str] = mapped_column(String(60))
    route: Mapped[str] = mapped_column(String(20))
    frequency_hours: Mapped[int | None] = mapped_column(Integer, nullable=True)  # None = PRN
    indication: Mapped[str] = mapped_column(String(120), default="")
    start_at: Mapped[datetime] = mapped_column(TS)
    status: Mapped[str] = mapped_column(String(10), default="active")
    ordered_by: Mapped[str] = mapped_column(String(60))
    source: Mapped[str] = mapped_column(String(40), default="ordered")


class MedAdmin(Base):
    __tablename__ = "med_admin"
    __table_args__ = (UniqueConstraint("order_id", "scheduled_at"), CheckConstraint("action IN ('given','held')"))
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    order_id: Mapped[int] = mapped_column(ForeignKey("med_order.id"), index=True)
    scheduled_at: Mapped[datetime] = mapped_column(TS)
    action: Mapped[str] = mapped_column(String(8))
    reason: Mapped[str] = mapped_column(String(200), default="")
    recorded_at: Mapped[datetime] = mapped_column(TS)
    recorded_by: Mapped[str] = mapped_column(String(60))


class ClinicalOrder(Base):
    """Non-medication orders: labs, imaging, nursing. New orders must be acknowledged by nursing."""
    __tablename__ = "clinical_order"
    __table_args__ = (CheckConstraint("status IN ('new','acknowledged','completed','cancelled')"),
                      CheckConstraint("category IN ('lab','imaging','nursing')"))
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    patient_id: Mapped[str] = mapped_column(ForeignKey("patient.id"), index=True)
    category: Mapped[str] = mapped_column(String(10))
    description: Mapped[str] = mapped_column(String(200))
    due_at: Mapped[datetime | None] = mapped_column(TS, nullable=True)
    status: Mapped[str] = mapped_column(String(12), default="new")
    ordered_by: Mapped[str] = mapped_column(String(60))
    ordered_at: Mapped[datetime] = mapped_column(TS)
    acknowledged_by: Mapped[str | None] = mapped_column(String(60), nullable=True)
    completed_by: Mapped[str | None] = mapped_column(String(60), nullable=True)
    completed_at: Mapped[datetime | None] = mapped_column(TS, nullable=True)
    care_plan_id: Mapped[int | None] = mapped_column(Integer, nullable=True, index=True)
    repeat_hours: Mapped[int | None] = mapped_column(Integer, nullable=True)  # recurring nursing instruction


class LabResult(Base):
    __tablename__ = "lab_result"
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    patient_id: Mapped[str] = mapped_column(ForeignKey("patient.id"), index=True)
    test: Mapped[str] = mapped_column(String(60))
    value: Mapped[float] = mapped_column(Float)
    unit: Mapped[str] = mapped_column(String(20))
    ref_low: Mapped[float | None] = mapped_column(Float, nullable=True)
    ref_high: Mapped[float | None] = mapped_column(Float, nullable=True)
    flag: Mapped[str] = mapped_column(String(4), default="")  # "", L, H, LL, HH
    resulted_at: Mapped[datetime] = mapped_column(TS)
    acknowledged_by: Mapped[str | None] = mapped_column(String(60), nullable=True)
    acknowledged_at: Mapped[datetime | None] = mapped_column(TS, nullable=True)
    source: Mapped[str] = mapped_column(String(40), default="laboratory")


class IntakeOutput(Base):
    __tablename__ = "intake_output"
    __table_args__ = (CheckConstraint("direction IN ('in','out')"), CheckConstraint("amount_ml > 0"))
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    patient_id: Mapped[str] = mapped_column(ForeignKey("patient.id"), index=True)
    at: Mapped[datetime] = mapped_column(TS)
    direction: Mapped[str] = mapped_column(String(3))
    kind: Mapped[str] = mapped_column(String(30))  # oral, IV, urine, drain, emesis...
    amount_ml: Mapped[int] = mapped_column(Integer)
    recorded_by: Mapped[str] = mapped_column(String(60))


class Assessment(Base):
    __tablename__ = "assessment"
    __table_args__ = (UniqueConstraint("patient_id", "seq"),)
    id: Mapped[str] = mapped_column(String(40), primary_key=True)
    patient_id: Mapped[str] = mapped_column(ForeignKey("patient.id"), index=True)
    seq: Mapped[int] = mapped_column(Integer)
    result: Mapped[dict] = mapped_column(J)
    review: Mapped[dict | None] = mapped_column(J, nullable=True)
    created_by: Mapped[str] = mapped_column(String(60))
    created_at: Mapped[datetime] = mapped_column(TS)
    reviewed_by: Mapped[str | None] = mapped_column(String(60), nullable=True)
    reviewed_at: Mapped[datetime | None] = mapped_column(TS, nullable=True)


class Allocation(Base):
    """Patient resource allocation history (bed + ventilator), one row per stay segment."""
    __tablename__ = "allocation"
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    patient_id: Mapped[str] = mapped_column(ForeignKey("patient.id"), index=True)
    hospital_id: Mapped[str] = mapped_column(ForeignKey("hospital.id"))
    bed_id: Mapped[int] = mapped_column(ForeignKey("bed.id"))
    ventilator_id: Mapped[int | None] = mapped_column(ForeignKey("ventilator.id"), nullable=True)
    started_at: Mapped[datetime] = mapped_column(TS)
    ended_at: Mapped[datetime | None] = mapped_column(TS, nullable=True)
    start_reason: Mapped[str] = mapped_column(String(40))
    end_reason: Mapped[str | None] = mapped_column(String(40), nullable=True)


class Transfer(Base):
    __tablename__ = "transfer"
    __table_args__ = (
        CheckConstraint("state IN ('requested','accepted','in_transit','arrived','declined','cancelled','expired')"),
        CheckConstraint("origin <> destination"),
        Index("uq_transfer_active", "patient_id", unique=True,
              postgresql_where=text("state IN ('requested','accepted','in_transit')"),
              sqlite_where=text("state IN ('requested','accepted','in_transit')")),
        Index("ix_transfer_dest_state", "destination", "state"), Index("ix_transfer_origin_state", "origin", "state"))
    id: Mapped[str] = mapped_column(String(24), primary_key=True)
    patient_id: Mapped[str] = mapped_column(ForeignKey("patient.id"))
    origin: Mapped[str] = mapped_column(ForeignKey("hospital.id"))
    destination: Mapped[str] = mapped_column(ForeignKey("hospital.id"))
    assessment_id: Mapped[str] = mapped_column(String(40))
    confirmed_level: Mapped[int | None] = mapped_column(Integer, nullable=True)
    state: Mapped[str] = mapped_column(String(16))
    department_kind: Mapped[str] = mapped_column(String(16))
    specialty: Mapped[str] = mapped_column(String(40))
    needs_vent: Mapped[bool] = mapped_column(Boolean)
    needs_isolation: Mapped[bool] = mapped_column(Boolean)
    needs_advanced: Mapped[bool] = mapped_column(Boolean)
    ranking: Mapped[dict | None] = mapped_column(J, nullable=True)  # explanation captured at request time
    bed_id: Mapped[int | None] = mapped_column(ForeignKey("bed.id"), nullable=True)
    ambulance_id: Mapped[str | None] = mapped_column(ForeignKey("ambulance.id"), nullable=True)
    reserved_until: Mapped[datetime | None] = mapped_column(TS, nullable=True)
    recheck_at: Mapped[datetime | None] = mapped_column(TS, nullable=True)
    recheck_by: Mapped[str | None] = mapped_column(String(60), nullable=True)
    reason: Mapped[str | None] = mapped_column(Text, nullable=True)
    ambulance_returned: Mapped[bool] = mapped_column(Boolean, default=False)
    requested_by: Mapped[str] = mapped_column(String(60))
    created_at: Mapped[datetime] = mapped_column(TS)
    updated_at: Mapped[datetime] = mapped_column(TS)
    departed_at: Mapped[datetime | None] = mapped_column(TS, nullable=True)
    arrived_at: Mapped[datetime | None] = mapped_column(TS, nullable=True)
    # v0.8 transfer module
    initiation: Mapped[str] = mapped_column(String(24), default="medical_necessity")  # predicted_overload | current_overload | medical_necessity | outbreak
    review_id: Mapped[int | None] = mapped_column(Integer, nullable=True)
    review_status: Mapped[str] = mapped_column(String(20), default="pending_review")  # pending_review | info_requested | clinically_accepted
    info_request: Mapped[str | None] = mapped_column(Text, nullable=True)
    info_response: Mapped[str | None] = mapped_column(Text, nullable=True)
    clinical_accepted_by: Mapped[str | None] = mapped_column(String(60), nullable=True)
    clinical_accepted_at: Mapped[datetime | None] = mapped_column(TS, nullable=True)
    operational_confirmed_by: Mapped[str | None] = mapped_column(String(60), nullable=True)
    identity_confirmed_by: Mapped[str | None] = mapped_column(String(60), nullable=True)
    handover_notes: Mapped[str | None] = mapped_column(Text, nullable=True)
    outcome: Mapped[str | None] = mapped_column(String(60), nullable=True)  # completed | returned_to_origin | diverted:<hospital>


class Snapshot(Base):
    """Daily capacity observations (Model 2 input). One row per hospital/department/day."""
    __tablename__ = "capacity_snapshot"
    hospital_id: Mapped[str] = mapped_column(ForeignKey("hospital.id"), primary_key=True)
    kind: Mapped[str] = mapped_column(String(16), primary_key=True)
    day: Mapped[date] = mapped_column(Date, primary_key=True)
    staffed: Mapped[int] = mapped_column(Integer)
    occupied: Mapped[int] = mapped_column(Integer)
    source: Mapped[str] = mapped_column(String(40))  # live | carried_forward | synthetic_seed
    updated_at: Mapped[datetime] = mapped_column(TS)


class ForecastRun(Base):
    __tablename__ = "forecast_run"
    __table_args__ = (Index("ix_forecast_latest", "hospital_id", "kind", "computed_at"),)
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    hospital_id: Mapped[str] = mapped_column(ForeignKey("hospital.id"))
    kind: Mapped[str] = mapped_column(String(16))
    computed_at: Mapped[datetime] = mapped_column(TS)
    trigger: Mapped[str] = mapped_column(String(40))
    status: Mapped[str] = mapped_column(String(40))
    input_last_day: Mapped[date | None] = mapped_column(Date, nullable=True)
    input_hash: Mapped[str | None] = mapped_column(String(64), nullable=True)
    result: Mapped[dict] = mapped_column(J)


class Alert(Base):
    __tablename__ = "alert"
    __table_args__ = (Index("uq_alert_open", "hospital_id", "kind", unique=True,
                            postgresql_where=text("closed_at IS NULL"), sqlite_where=text("closed_at IS NULL")),)
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    hospital_id: Mapped[str] = mapped_column(ForeignKey("hospital.id"))
    kind: Mapped[str] = mapped_column(String(16))
    level: Mapped[str] = mapped_column(String(20))  # watch | warning | high_actual | critical_actual | stale
    basis: Mapped[str] = mapped_column(String(20))  # actual | forecast | data_quality
    message: Mapped[str] = mapped_column(Text)
    opened_at: Mapped[datetime] = mapped_column(TS)
    escalated_at: Mapped[datetime] = mapped_column(TS)
    last_seen_at: Mapped[datetime] = mapped_column(TS)
    closed_at: Mapped[datetime | None] = mapped_column(TS, nullable=True)
    notifications: Mapped[int] = mapped_column(Integer, default=1)
    acknowledged_by: Mapped[str | None] = mapped_column(String(60), nullable=True)
    acknowledged_at: Mapped[datetime | None] = mapped_column(TS, nullable=True)


class Audit(Base):
    __tablename__ = "audit"
    __table_args__ = (Index("ix_audit_hospital", "hospital_id", "id"),)
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    at: Mapped[datetime] = mapped_column(TS)
    actor: Mapped[str] = mapped_column(String(60))
    hospital_id: Mapped[str | None] = mapped_column(String(16), nullable=True)
    event: Mapped[str] = mapped_column(String(60))
    entity: Mapped[str] = mapped_column(String(80))
    detail: Mapped[str] = mapped_column(Text, default="")


class ShiftAssignment(Base):
    """Planned roster: one code per staff member per day. D = 07–19, N = 19–07, OFF, AL = annual leave, EDU = education day."""
    __tablename__ = "shift_assignment"
    __table_args__ = (CheckConstraint("code IN ('D','N','OFF','AL','EDU')"), Index("ix_shift_dept_day", "department_id", "day"))
    staff_id: Mapped[int] = mapped_column(ForeignKey("staff.id"), primary_key=True)
    day: Mapped[date] = mapped_column(Date, primary_key=True)
    department_id: Mapped[int] = mapped_column(ForeignKey("department.id"))
    code: Mapped[str] = mapped_column(String(4))
    updated_by: Mapped[str] = mapped_column(String(60), default="roster")


class OnCall(Base):
    __tablename__ = "on_call"
    __table_args__ = (UniqueConstraint("department_id", "day", "kind"), CheckConstraint("kind IN ('primary','backup')"))
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    department_id: Mapped[int] = mapped_column(ForeignKey("department.id"))
    day: Mapped[date] = mapped_column(Date)
    kind: Mapped[str] = mapped_column(String(8))
    staff_id: Mapped[int] = mapped_column(ForeignKey("staff.id"), index=True)


class ScheduleRequest(Base):
    __tablename__ = "schedule_request"
    __table_args__ = (CheckConstraint("kind IN ('day_off','annual_leave','shift_change','shift_swap','oncall_swap','monthly_preference')"),
                      CheckConstraint("status IN ('pending','approved','rejected','cancelled')"))
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    staff_id: Mapped[int] = mapped_column(ForeignKey("staff.id"), index=True)
    hospital_id: Mapped[str] = mapped_column(ForeignKey("hospital.id"), index=True)
    kind: Mapped[str] = mapped_column(String(20))
    start_day: Mapped[date] = mapped_column(Date)
    end_day: Mapped[date] = mapped_column(Date)
    requested_code: Mapped[str | None] = mapped_column(String(4), nullable=True)
    swap_with_staff_id: Mapped[int | None] = mapped_column(ForeignKey("staff.id"), nullable=True)
    note: Mapped[str] = mapped_column(String(500), default="")
    status: Mapped[str] = mapped_column(String(10), default="pending")
    created_at: Mapped[datetime] = mapped_column(TS)
    decided_by: Mapped[str | None] = mapped_column(String(60), nullable=True)
    decided_at: Mapped[datetime | None] = mapped_column(TS, nullable=True)
    decision_note: Mapped[str] = mapped_column(String(300), default="")


class EducationBooking(Base):
    __tablename__ = "education_booking"
    __table_args__ = (Index("uq_edu_staff_day", "staff_id", "day", unique=True, postgresql_where=text("status = 'booked'"),
                            sqlite_where=text("status = 'booked'")),)
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    staff_id: Mapped[int] = mapped_column(ForeignKey("staff.id"), index=True)
    department_id: Mapped[int] = mapped_column(ForeignKey("department.id"))
    day: Mapped[date] = mapped_column(Date)
    topic: Mapped[str] = mapped_column(String(120))
    status: Mapped[str] = mapped_column(String(10), default="booked")
    previous_code: Mapped[str] = mapped_column(String(4), default="OFF")
    created_at: Mapped[datetime] = mapped_column(TS)


class ProgressNote(Base):
    """Nursing notes in DAR format (Data, Action, Response) and physician notes in SOAP format. Notes are never edited;
    a correction is a new note that references the one it amends."""
    __tablename__ = "progress_note"
    __table_args__ = (CheckConstraint("discipline IN ('nursing','physician')"), Index("ix_note_patient_time", "patient_id", "created_at"))
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    patient_id: Mapped[str] = mapped_column(ForeignKey("patient.id"))
    discipline: Mapped[str] = mapped_column(String(10))
    format: Mapped[str] = mapped_column(String(10), default="narrative")  # narrative | soap | soapi | dar | pie
    author: Mapped[str] = mapped_column(String(60))
    author_name: Mapped[str] = mapped_column(String(120))
    author_title: Mapped[str] = mapped_column(String(80), default="")
    created_at: Mapped[datetime] = mapped_column(TS)
    sections: Mapped[dict] = mapped_column(J, default=dict)   # {"D":..,"A":..,"R":..} or {"S":..,"O":..,"A":..,"P":..}
    incident: Mapped[bool] = mapped_column(Boolean, default=False)
    incident_type: Mapped[str] = mapped_column(String(40), default="")
    amends_id: Mapped[int | None] = mapped_column(Integer, nullable=True)


class CareMessage(Base):
    """Physician ↔ nurse communication about one patient (not general chat)."""
    __tablename__ = "care_message"
    __table_args__ = (CheckConstraint("to_role IN ('nursing','physician','all')"), CheckConstraint("priority IN ('routine','urgent')"),
                      Index("ix_msg_patient_time", "patient_id", "created_at"))
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    patient_id: Mapped[str] = mapped_column(ForeignKey("patient.id"))
    author: Mapped[str] = mapped_column(String(60))
    author_name: Mapped[str] = mapped_column(String(120))
    author_role: Mapped[str] = mapped_column(String(20))
    to_role: Mapped[str] = mapped_column(String(10))
    priority: Mapped[str] = mapped_column(String(8), default="routine")
    body: Mapped[str] = mapped_column(String(2000))
    created_at: Mapped[datetime] = mapped_column(TS)
    reply_to: Mapped[int | None] = mapped_column(Integer, nullable=True)
    acknowledged_by: Mapped[str | None] = mapped_column(String(60), nullable=True)
    acknowledged_at: Mapped[datetime | None] = mapped_column(TS, nullable=True)


class CarePlan(Base):
    """Physician's plan for one problem: goal plus instructions the nurses follow (each becomes a nursing task)."""
    __tablename__ = "care_plan"
    __table_args__ = (CheckConstraint("status IN ('active','resolved')"),)
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    patient_id: Mapped[str] = mapped_column(ForeignKey("patient.id"), index=True)
    problem: Mapped[str] = mapped_column(String(200))
    goal: Mapped[str] = mapped_column(String(300), default="")
    instructions: Mapped[list] = mapped_column(J, default=list)   # [{"text": .., "every_hours": int|None}]
    status: Mapped[str] = mapped_column(String(10), default="active")
    created_by: Mapped[str] = mapped_column(String(60))
    created_by_name: Mapped[str] = mapped_column(String(120))
    created_at: Mapped[datetime] = mapped_column(TS)
    resolved_at: Mapped[datetime | None] = mapped_column(TS, nullable=True)


class Appointment(Base):
    """Outpatient clinic appointment."""
    __tablename__ = "appointment"
    __table_args__ = (CheckConstraint("status IN ('booked','arrived','in_consultation','completed','no_show','cancelled')"),
                      Index("ix_appt_hospital_time", "hospital_id", "start_at"))
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    hospital_id: Mapped[str] = mapped_column(ForeignKey("hospital.id"))
    patient_id: Mapped[str] = mapped_column(ForeignKey("patient.id"), index=True)
    clinic: Mapped[str] = mapped_column(String(60))
    physician_staff_id: Mapped[int | None] = mapped_column(ForeignKey("staff.id"), nullable=True, index=True)
    start_at: Mapped[datetime] = mapped_column(TS)
    reason: Mapped[str] = mapped_column(String(200), default="")
    status: Mapped[str] = mapped_column(String(16), default="booked")
    arrived_at: Mapped[datetime | None] = mapped_column(TS, nullable=True)
    completed_at: Mapped[datetime | None] = mapped_column(TS, nullable=True)
    outcome: Mapped[str] = mapped_column(String(300), default="")


class TransferReview(Base):
    """Structured transfer eligibility review: nominated → nurse reassessment → physician decision."""
    __tablename__ = "transfer_review"
    __table_args__ = (CheckConstraint("status IN ('awaiting_nurse','awaiting_physician','suitable','not_suitable','cancelled')"),
                      CheckConstraint("initiation IN ('predicted_overload','current_overload','medical_necessity','outbreak')"),
                      Index("ix_review_patient", "patient_id", "status"))
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    patient_id: Mapped[str] = mapped_column(ForeignKey("patient.id"))
    hospital_id: Mapped[str] = mapped_column(ForeignKey("hospital.id"))
    initiation: Mapped[str] = mapped_column(String(24))
    reason: Mapped[str] = mapped_column(String(500), default="")
    status: Mapped[str] = mapped_column(String(20), default="awaiting_nurse")
    started_by: Mapped[str] = mapped_column(String(60))
    started_at: Mapped[datetime] = mapped_column(TS)
    nurse_task_id: Mapped[int | None] = mapped_column(Integer, nullable=True)
    nurse_by: Mapped[str | None] = mapped_column(String(60), nullable=True)
    nurse_at: Mapped[datetime | None] = mapped_column(TS, nullable=True)
    nurse_summary: Mapped[str | None] = mapped_column(Text, nullable=True)
    assessment_id: Mapped[str | None] = mapped_column(String(40), nullable=True)
    decided_by: Mapped[str | None] = mapped_column(String(60), nullable=True)
    decided_at: Mapped[datetime | None] = mapped_column(TS, nullable=True)
    rationale: Mapped[str | None] = mapped_column(Text, nullable=True)
    receiving_care: Mapped[str | None] = mapped_column(String(300), nullable=True)
    transport_level: Mapped[str | None] = mapped_column(String(20), nullable=True)  # bls | als | critical_care
    escort: Mapped[str | None] = mapped_column(String(100), nullable=True)
    risks: Mapped[str | None] = mapped_column(String(500), nullable=True)


class TransferTask(Base):
    """Preparation task for one role; mandatory tasks block departure until done."""
    __tablename__ = "transfer_task"
    __table_args__ = (CheckConstraint("status IN ('open','done','cancelled')"), Index("ix_ttask_transfer", "transfer_id", "status"))
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    transfer_id: Mapped[str] = mapped_column(ForeignKey("transfer.id"))
    hospital_id: Mapped[str] = mapped_column(ForeignKey("hospital.id"))
    role: Mapped[str] = mapped_column(String(20))
    title: Mapped[str] = mapped_column(String(200))
    mandatory: Mapped[bool] = mapped_column(Boolean, default=True)
    status: Mapped[str] = mapped_column(String(10), default="open")
    done_by: Mapped[str | None] = mapped_column(String(60), nullable=True)
    done_at: Mapped[datetime | None] = mapped_column(TS, nullable=True)
    note: Mapped[str | None] = mapped_column(String(300), nullable=True)


class TransferEvent(Base):
    """Append-only event log of a transfer (also the idempotency record for client actions)."""
    __tablename__ = "transfer_event"
    __table_args__ = (Index("uq_tevent_idem", "transfer_id", "idempotency_key", unique=True,
                            postgresql_where=text("idempotency_key IS NOT NULL"), sqlite_where=text("idempotency_key IS NOT NULL")),
                      Index("ix_tevent_transfer", "transfer_id", "id"))
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    transfer_id: Mapped[str] = mapped_column(ForeignKey("transfer.id"))
    kind: Mapped[str] = mapped_column(String(40))
    actor: Mapped[str] = mapped_column(String(60))
    hospital_id: Mapped[str | None] = mapped_column(String(10), nullable=True)
    detail: Mapped[dict] = mapped_column(J, default=dict)
    idempotency_key: Mapped[str | None] = mapped_column(String(80), nullable=True)
    created_at: Mapped[datetime] = mapped_column(TS)


class AmbulanceTrip(Base):
    """Transport of one transfer. Updates are reported by people (no GPS tracking)."""
    __tablename__ = "ambulance_trip"
    __table_args__ = (CheckConstraint("status IN ('assigned','en_route','arrived','returned','aborted')"),)
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    transfer_id: Mapped[str] = mapped_column(ForeignKey("transfer.id"), unique=True)
    ambulance_id: Mapped[str] = mapped_column(ForeignKey("ambulance.id"))
    crew: Mapped[str] = mapped_column(String(200), default="")
    level: Mapped[str] = mapped_column(String(20), default="bls")
    status: Mapped[str] = mapped_column(String(10), default="assigned")
    assigned_by: Mapped[str] = mapped_column(String(60))
    assigned_at: Mapped[datetime] = mapped_column(TS)
    planned_minutes: Mapped[float | None] = mapped_column(Float, nullable=True)
    delay_minutes: Mapped[int] = mapped_column(Integer, default=0)
    updates: Mapped[list] = mapped_column(J, default=list)   # [{"at", "by", "kind": delay|incident|note, "text", "severity"}]
    departed_at: Mapped[datetime | None] = mapped_column(TS, nullable=True)
    arrived_at: Mapped[datetime | None] = mapped_column(TS, nullable=True)
    returned_at: Mapped[datetime | None] = mapped_column(TS, nullable=True)


class TransportAssignment(Base):
    """Authorized reporting employee for a trip; separate from descriptive crew notes."""
    __tablename__ = "transport_assignment"
    trip_id: Mapped[int] = mapped_column(ForeignKey("ambulance_trip.id"), primary_key=True)
    staff_id: Mapped[int] = mapped_column(ForeignKey("staff.id"), index=True)
    assigned_by: Mapped[str] = mapped_column(ForeignKey("account.username"))
    assigned_at: Mapped[datetime] = mapped_column(TS)


class EDFlowSnapshot(Base):
    """Synthetic aggregate ED observations at 08:00 local time, not inpatient beds."""
    __tablename__ = "ed_flow_snapshot"
    __table_args__ = (
        CheckConstraint("staffed > 0 AND occupied >= 0 AND occupied <= staffed", name="ck_ed_capacity"),
        CheckConstraint("waiting >= 0 AND arrivals >= 0 AND exits >= 0 AND left_before >= 0 AND left_before <= exits", name="ck_ed_flow"),
        CheckConstraint("source = 'synthetic_ed_flow_v1'", name="ck_ed_source"),
    )
    hospital_id: Mapped[str] = mapped_column(ForeignKey("hospital.id"), primary_key=True)
    day: Mapped[date] = mapped_column(Date, primary_key=True)
    episode_id: Mapped[str] = mapped_column(String(40))
    staffed: Mapped[int] = mapped_column(Integer)
    occupied: Mapped[int] = mapped_column(Integer)
    waiting: Mapped[int] = mapped_column(Integer)
    arrivals: Mapped[int] = mapped_column(Integer)
    exits: Mapped[int] = mapped_column(Integer)
    left_before: Mapped[int] = mapped_column(Integer)
    source: Mapped[str] = mapped_column(String(40))
    updated_at: Mapped[datetime] = mapped_column(TS)


class EDEncounter(Base):
    """Individual synthetic ED encounter; active patient and treatment slot are unique."""
    __tablename__ = 'ed_encounter'
    __table_args__ = (
        CheckConstraint("state IN ('waiting','treatment','closed')", name='ck_ed_encounter_state'),
        CheckConstraint("(state = 'treatment' AND slot IS NOT NULL AND slot > 0) OR (state != 'treatment' AND slot IS NULL)", name='ck_ed_encounter_slot'),
        CheckConstraint("(state = 'closed' AND closed_at IS NOT NULL) OR (state != 'closed' AND closed_at IS NULL)", name='ck_ed_encounter_closed'),
        Index('uq_ed_active_patient', 'patient_id', unique=True, sqlite_where=text("state != 'closed'"), postgresql_where=text("state != 'closed'")),
        Index('uq_ed_active_slot', 'hospital_id', 'slot', unique=True, sqlite_where=text('slot IS NOT NULL'), postgresql_where=text('slot IS NOT NULL')),
    )
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    patient_id: Mapped[str] = mapped_column(ForeignKey('patient.id'))
    hospital_id: Mapped[str] = mapped_column(ForeignKey('hospital.id'))
    state: Mapped[str] = mapped_column(String(16))
    slot: Mapped[int | None] = mapped_column(Integer, nullable=True)
    opened_at: Mapped[datetime] = mapped_column(TS)
    closed_at: Mapped[datetime | None] = mapped_column(TS, nullable=True)
    disposition: Mapped[str | None] = mapped_column(String(24), nullable=True)


class EDEncounterEvent(Base):
    __tablename__ = 'ed_encounter_event'
    __table_args__ = (Index('ix_ed_event_hospital_at', 'hospital_id', 'at'),
        CheckConstraint("action IN ('arrive','assign','release','admit','transfer','discharge','left_before')", name='ck_ed_event_action'))
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    encounter_id: Mapped[int] = mapped_column(ForeignKey('ed_encounter.id'))
    hospital_id: Mapped[str] = mapped_column(ForeignKey('hospital.id'))
    at: Mapped[datetime] = mapped_column(TS)
    action: Mapped[str] = mapped_column(String(24))
    waiting_delta: Mapped[int] = mapped_column(Integer)
    occupied_delta: Mapped[int] = mapped_column(Integer)
    actor: Mapped[str] = mapped_column(String(60))


class EDReconciliation(Base):
    """Decomposition of a combined snapshot; older snapshots are entirely background."""
    __tablename__ = 'ed_reconciliation'
    __table_args__ = (CheckConstraint('tracked_occupied >= 0 AND tracked_waiting >= 0', name='ck_ed_reconciliation_nonnegative'),)
    hospital_id: Mapped[str] = mapped_column(ForeignKey('hospital.id'), primary_key=True)
    day: Mapped[date] = mapped_column(Date, primary_key=True)
    tracked_occupied: Mapped[int] = mapped_column(Integer)
    tracked_waiting: Mapped[int] = mapped_column(Integer)
