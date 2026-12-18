"""Real-browser end-to-end test of the complete workflow through the actual UI against a LIVE server.
Use a fresh, disposable database. Example:
    EPILOAD_E2E_URL=http://127.0.0.1:8000 EPILOAD_E2E_PASSWORD=Demo-Pass-2026 EPILOAD_E2E_ADMIN_PASSWORD=Admin-Pass-2026 \
    CHROMIUM_PATH=/path/to/chrome python tests/e2e_browser.py
Requires: pip install playwright (and a Chromium binary)."""
import os, json, re
from pathlib import Path
from playwright.sync_api import sync_playwright, expect

URL = os.environ.get("EPILOAD_E2E_URL", "http://127.0.0.1:8000")
PW = os.environ.get("EPILOAD_E2E_PASSWORD", "Demo-Pass-2026")
ADMIN_PW = os.environ.get("EPILOAD_E2E_ADMIN_PASSWORD", PW)
OUT = Path(os.environ.get("EPILOAD_SCREEN_DIR", "screenshots")); OUT.mkdir(exist_ok=True)
steps = []


with sync_playwright() as p:
    b = p.chromium.launch(executable_path=os.environ.get("CHROMIUM_PATH") or None, headless=True, args=["--no-sandbox"])
    page = b.new_page(viewport={"width": 1440, "height": 950})
    errors = []
    page.on("pageerror", lambda e: errors.append(f"pageerror: {e}"))
    page.on("console", lambda m: errors.append(f"console.{m.type}: {m.text}") if m.type == "error" else None)

    def step(name):
        steps.append(name); print("✓", name)

    def shot(name):
        page.screenshot(path=str(OUT / f"{name}.png"), full_page=True)

    def login(user, pw=None):
        page.goto(URL)
        page.get_by_label("Employee email / staff ID").fill(user)
        page.get_by_label("Password").fill(pw or (ADMIN_PW if user == "admin" else PW))
        page.get_by_role("button", name=re.compile("Sign In")).click()
        expect(page.locator("main h1")).to_be_visible(timeout=30000)

    def signout():
        page.get_by_role("button", name="Sign out").click()
        expect(page.get_by_role("heading", name="Welcome back", exact=True)).to_be_visible()

    def go(label):
        page.locator("aside nav a", has_text=label).click()
        expect(page.locator("main h1")).to_have_text(label, timeout=15000)

    def modal(label):
        page.locator(".modal button", has_text=label).click()

    def toast(text):
        expect(page.locator(".toast", has_text=text).first).to_be_visible(timeout=30000)

    def api(path):
        return page.evaluate("p => fetch('/api' + p, {headers: {Authorization: 'Bearer ' + sessionStorage.getItem('epiload-session')}}).then(r => r.json())", path)

    page.goto(URL); expect(page.get_by_role("heading", name="Welcome back", exact=True)).to_be_visible(); shot("01_login"); step("login page")
    login("admin"); expect(page.get_by_text("Network map")).to_be_visible(); shot("02_admin_network"); step("admin network overview + map")
    go("Administration"); page.get_by_role("tab", name="System").click(); expect(page.get_by_text("Frozen artifacts")).to_be_visible(); shot("03_admin_system"); step("admin system page")
    page.get_by_role("tab", name="Users").click(); expect(page.get_by_text("jed06-nurse")).to_be_visible(); step("admin users page"); signout()

    login("jed06-manager"); expect(page.locator(".dept-card").first).to_be_visible(); shot("04_manager_overview"); step("manager hospital overview")
    expect(page.get_by_text("Network map")).to_have_count(0)
    assert [h["id"] for h in api("/network")["hospitals"]] == ["JED06"]
    assert page.evaluate("fetch('/api/forecasts/JED02', {headers: {Authorization: 'Bearer ' + sessionStorage.getItem('epiload-session')}}).then(r => r.status)") == 403
    step("hospital isolation: manager sees only own hospital; other hospital's forecast is 403")
    go("Capacity forecast"); expect(page.get_by_text("occupancy · last 14 days and next 7")).to_be_visible(timeout=20000); shot("05_forecast"); step("Model 2 forecast chart")
    go("Resources"); expect(page.locator(".room-grid")).to_be_visible(); shot("06_resources_beds"); step("rooms & beds")
    page.get_by_role("tab", name="Staff & shifts").click(); expect(page.get_by_text("Staff roster")).to_be_visible(); step("staff roster"); signout()

    login("jed06-nurse"); shot("06b_nurse_home")
    assert [t.split()[-1] for t in page.locator("aside nav a").all_inner_texts()] == ["shift", "patients", "Outpatients", "assignments", "tasks", "schedule"], page.locator("aside nav a").all_inner_texts()
    expect(page.locator(".pcard").first).to_be_visible(timeout=30000); expect(page.locator(".vtile").first).to_be_visible(timeout=30000)
    page.get_by_role("button", name="Record vitals").first.click()
    page.get_by_label("Heart rate (bpm)").fill("88"); page.get_by_label("Systolic (mmHg)").fill("118"); page.get_by_label("Diastolic (mmHg)").fill("72")
    page.get_by_label("Resp. rate (/min)").fill("18"); page.get_by_label("SpO₂ (%)").fill("96"); page.get_by_label("Temperature (°C)").fill("37.2")
    page.get_by_role("button", name="Save observations").click(); toast("Vitals saved"); step("nurse shift board + record vitals (NEWS2)")
    for card in page.locator(".pcard").all():
        card.click(); page.get_by_role("tab", name=re.compile("Medications")).click(); page.wait_for_timeout(300)
        if page.get_by_role("button", name="Give", exact=True).count():
            page.get_by_role("button", name="Give", exact=True).first.click(); modal("Confirm given"); toast("recorded as given"); step("medication dose given from MAR"); break
    shot("06c_nurse_board")
    page.get_by_role("tab", name="Progress notes").click()
    page.get_by_role("button", name=re.compile("New nursing")).click(); page.get_by_role("button", name="DAR", exact=True).click()
    page.get_by_label(re.compile("^Data")).fill("Patient reports mild nausea after breakfast; abdomen soft.")
    page.get_by_label(re.compile("^Action")).fill("Ondansetron given as prescribed; physician informed.")
    page.get_by_label(re.compile("^Response")).fill("Nausea settled within 30 minutes.")
    page.get_by_role("button", name="Save note").click(); toast("Progress note saved"); step("nurse writes a DAR progress note")
    page.get_by_role("tab", name=re.compile("Care team")).click()
    page.get_by_placeholder(re.compile("Message the physician")).fill("Please review potassium result this morning.")
    page.get_by_role("button", name=re.compile("Send to physician")).click(); toast("Message sent"); shot("06d_care_team"); step("nurse messages the physician about the patient")
    go("All patients"); page.get_by_role("button", name=re.compile("Add patient")).click()
    page.get_by_label("Full name").fill("Maha Saad Al-Otaibi"); page.get_by_role("button", name="Fill a valid test number").click()
    page.get_by_label("Date of birth").fill("1981-03-14"); page.get_by_label(re.compile("^Blood group")).select_option("A+")
    page.get_by_label(re.compile("^Pregnancy")).select_option("not_pregnant"); page.get_by_label("Allergies").fill("Penicillin"); page.get_by_role("button", name=re.compile("Register & triage")).click()
    expect(page.get_by_role("heading", name="Triage assessment")).to_be_visible(timeout=20000)
    page.get_by_label("Chief complaint").fill("Abdominal pain since this morning")
    for lab, val in (("Arrival mode", "private_car"), ("EMS arrival", "No"), ("Injury", "No"), ("Pain present", "yes"), ("Consciousness", "alert"), ("Stability", "stable"), ("Change since last assessment", "not_applicable")):
        page.get_by_label(re.compile("^" + re.escape(lab))).select_option(val)
    for lab, val in (("Pain score (0–10)", "5"), ("Heart rate (bpm)", "84"), ("Respiratory rate (/min)", "18"), ("Systolic BP (mmHg)", "124"), ("Diastolic BP (mmHg)", "78"), ("SpO₂ (%)", "98"), ("Temperature", "37.1")):
        page.get_by_label(re.compile("^" + re.escape(lab))).first.fill(val)
    for lab in ("Airway Compromise", "Severe Respiratory Distress", "Circulatory Instability", "Active Seizure", "Severe Bleeding", "New Neurological Symptoms", "Immediate Intervention Needed", "High Risk Deterioration"):
        page.get_by_label(re.compile("^" + re.escape(lab))).select_option("no")
    shot("07_nurse_intake")
    page.get_by_role("button", name="Run triage assessment").click(); toast("Assessment saved"); pid = page.url.rstrip("/").split("/")[-1]
    expect(page.get_by_text("Triage assessment #1")).to_be_visible(); shot("08_model1_result"); step(f"nurse registers {pid} and runs Model 1"); signout()

    login("jed06-clinician"); page.goto(f"{URL}/patients/{pid}"); page.wait_for_timeout(1500)
    if page.get_by_role("heading", name="Clinician confirmation").count():
        page.locator("textarea").last.fill("Synthetic review: stable abdominal pain.")
        page.get_by_label("I reviewed all screen flags").check(); page.get_by_label(re.compile("Escalation addressed")).check()
        page.get_by_role("button", name=re.compile("Confirm (corrected )?level")).click(); toast("Clinical assessment confirmed"); step("physician confirms the flagged triage level")
    else:
        expect(page.get_by_text("Applied (routine)")).to_be_visible(); step("Model 1 level applied automatically (routine safety screen)")
    # ---- v0.8 structured transfer review: start -> nurse reassessment -> physician decision
    page.get_by_label("Details", exact=True).fill("Ward at capacity; needs general medicine bed (synthetic)")
    page.get_by_role("button", name="Start transfer review").click(); toast("Review started"); step("physician starts a transfer review (nurse task created)"); signout()
    login("jed06-nurse"); page.goto(f"{URL}/patients/{pid}")
    rc = page.locator("section.card", has_text="nurse reassessment")
    rc.get_by_label("Current condition and care requirements").fill("Stable on room air, IV cannula in situ, mobile with help")
    rc.get_by_role("button", name="Send to physician").click(); toast("Reassessment sent"); step("nurse completes the transfer reassessment"); signout()
    login("jed06-clinician"); page.goto(f"{URL}/patients/{pid}")
    dc = page.locator("section.card", has_text="physician decision")
    dc.get_by_label("Suitable for transfer").check()
    dc.get_by_label("Care the receiving hospital must provide").fill("General medicine ward bed, review within 12 h")
    dc.get_by_label("Clinical rationale").fill("Stable, local ward full; transfer is safe and appropriate (synthetic)")
    shot("08b_transfer_decision")
    dc.get_by_role("button", name="Authorise as suitable").click(); toast("Suitable for transfer"); step("physician authorises transfer suitability"); signout()

    login("jed06-coordinator"); page.goto(f"{URL}/patients/{pid}")
    page.get_by_role("button", name="Rank receiving hospitals").click()
    expect(page.get_by_role("button", name="Request transfer").first).to_be_visible(timeout=30000); shot("09_model3_ranking")
    expect(page.get_by_text("Predicted peak")).to_have_count(0); expect(page.get_by_text("Meets every mandatory requirement").first).to_be_visible()
    step("Model 3 ranking with explanations (no other-hospital capacity shown)")
    page.get_by_role("button", name="Request transfer").first.click(); modal("Send request"); toast("Request sent")
    t = api("/transfers?direction=outgoing")[0]; tid, dest = t["id"], t["destination"].lower(); step(f"coordinator requests {tid} to {dest.upper()}"); signout()

    def card():
        c = page.locator("section.card.transfer", has_text=tid)
        expect(c).to_be_visible(timeout=20000)
        return c

    def do(label, fill=None, check=None):
        c = card(); c.get_by_role("button", name=label, exact=True).first.click()
        f = c.locator(".action-form")
        if check: f.get_by_label(check).check()
        for k, v in (fill or {}).items():
            f.get_by_label(k, exact=True).fill(v)
        f.locator("button.primary, button.danger").click(); toast("Recorded")

    login(f"{dest}-clinician"); go("Transfers"); card(); shot("10_incoming_request")
    do("Clinically accept"); step("receiving physician clinically accepts"); signout()
    login(f"{dest}-bed-manager"); go("Transfers"); do("Confirm bed and reserve"); step("receiving bed manager confirms the bed (atomic reservation)"); signout()
    login("jed06-dispatcher"); do("Assign ambulance and crew", fill={"Crew": "Paramedic + ward nurse escort"}); step("dispatcher assigns ambulance and crew"); signout()
    for who, nav_label in (("jed06-nurse", "Transfer tasks"), ("jed06-resource-officer", None), (f"{dest}-bed-manager", "Transfers")):
        login(who)
        if nav_label: go(nav_label)
        card().get_by_role("button", name="Mark done").first.click(); toast("Task completed"); signout()
    step("preparation tasks completed by nurse, resource officer and receiving bed manager")
    login("jed06-clinician"); go("Transfers"); do("Predeparture recheck", check="Patient reviewed now"); step("sending physician predeparture recheck"); signout()
    login("jed06-transport"); shot("10b_ready_to_depart"); do("Confirm departure"); step("transport team confirms departure (all requirements met)")
    do("Report transport update", fill={"Details": "Heavy traffic, ETA later (simulated)"}); step("in-transit delay reported"); signout()
    login(f"{dest}-coordinator"); do("Confirm arrival and handover", check="Identity checked", fill={"Handover received": "Arrived stable, cannula patent, documents received"})
    shot("11_arrival"); step("receiving coordinator confirms identity, arrival and handover"); signout()
    login("jed06-dispatcher"); do("Ambulance back at base"); step("ambulance return tracked separately"); signout()
    login(f"{dest}-bed-manager"); expect(page.get_by_role("heading", name="Beds waiting for cleaning")).to_be_visible(); shot("11b_bed_board"); step("receiving bed board"); signout()

    login(f"{dest}-clinician"); page.goto(f"{URL}/patients/{pid}"); expect(page.get_by_text("Allocation & transfer history")).to_be_visible(timeout=20000)
    shot("12_patient_history"); page.get_by_role("button", name="Record discharge").click(); modal("Discharge"); toast("Discharged"); step("receiving clinician discharges; resources released")
    signout()

    login("jed06-coordinator"); shot("13b_coordinator_home"); step("coordinator home"); signout()

    # ---- v0.4: whole-unit ICU view, nurse schedule, education day, manager approvals, staff account activation
    from datetime import date, timedelta
    login("jed06-nurse")
    page.get_by_role("button", name="Whole unit").click(); page.locator(".seg button", has_text="ICU").click()
    expect(page.get_by_text("Intensive care unit")).to_be_visible(timeout=15000); shot("16_nurse_icu_unit"); step("nurse switches whole-unit view to ICU")
    go("My schedule"); expect(page.get_by_text("Upcoming")).to_be_visible(timeout=15000); shot("17_my_roster"); step("nurse roster calendar")
    page.get_by_role("tab", name="Requests").click()
    page.get_by_label("From").fill((date.today() + timedelta(days=6)).isoformat()); page.get_by_label("Note for your manager").fill("Sister's wedding")
    page.get_by_role("button", name="Submit request").click(); toast("Request sent"); shot("18_requests"); step("nurse requests a day off")
    page.get_by_role("tab", name="On-call").click(); expect(page.get_by_text("On-call rota")).to_be_visible(); step("on-call rota")
    page.get_by_role("tab", name="Education day").click(); page.locator(".cal-d:has(.slot.ok)").nth(2).click()
    page.get_by_label("Course / topic").fill("ACLS provider course"); page.get_by_role("button", name="Reserve day").click(); toast("Education day reserved"); step("nurse reserves an education day")
    page.locator("a.profile-card").click(); expect(page.get_by_text("SCFHS licence")).to_be_visible(); shot("19_profile"); step("nurse profile (sidebar)"); signout()
    login("jed06-head-nurse"); expect(page.locator("main h1")).to_have_text("Nursing"); shot("21_head_nurse_home")
    page.get_by_role("tab", name=re.compile("Schedule requests")).click()
    page.locator("tr", has_text="Sister's wedding").get_by_role("button", name="Approve").click(); toast("Approved"); step("head nurse approves the day-off request")
    page.get_by_role("tab", name="Roster").click(); expect(page.locator("table.roster")).to_be_visible(); shot("20_unit_roster"); step("head nurse unit roster")
    signout(); login("jed06-cno")
    newbie = None
    for x in api("/hospitals/JED06/staff"):
        if x["role"] == "nurse" and x["active"] and not api(f"/staff/{x['id']}/profile")["account"]:
            newbie = x; break
    signout()
    page.get_by_role("button", name="Create / activate staff account").click()
    page.get_by_label("Staff ID").fill(newbie["employee_no"]); page.get_by_label("Work e-mail").fill(newbie["email"])
    page.get_by_label("Create password").fill("Fresh-Pass-2026"); page.get_by_label("Repeat password").fill("Fresh-Pass-2026")
    page.get_by_role("button", name=re.compile("Request access")).click(); expect(page.get_by_text("Request sent")).to_be_visible(); step("staff account activation request")
    page.get_by_role("button", name="Back to sign in").click()
    login("jed06-cno"); page.get_by_role("tab", name=re.compile("Sign-in requests")).click()
    page.locator("tr", has_text=newbie["display_name"]).get_by_role("button", name="Approve").click(); toast("Account approved"); step("director of nursing approves the new account"); signout()
    login(newbie["email"], "Fresh-Pass-2026"); expect(page.locator(".who b")).to_have_text(newbie["display_name"]); step("new nurse signs in with work e-mail"); signout()
    # ---- v0.6: charge nurse assignments, outpatients, physician worklist, guide
    login("jed06-charge-nurse"); go("Assignments"); page.get_by_role("button", name="Suggest assignments").click(); toast("Suggestion ready")
    if page.get_by_role("button", name=re.compile("^Publish \\(")).count():
        page.get_by_role("button", name=re.compile("^Publish")).click(); toast("Assignments published")
    shot("22_assignments"); step("charge nurse assigns the shift's patients"); signout()
    login("jed06-nurse"); go("Outpatients"); page.get_by_role("button", name="Check in").first.click(); toast("Updated"); shot("23_outpatients"); step("nurse checks in a clinic patient")
    signout()
    login("jed06-clinician"); expect(page.locator("main h1")).to_have_text("Worklist"); shot("25_physician_home")
    go("My patients"); page.locator(".link-row").first.click(); page.get_by_role("tab", name="Care plan").click()
    page.get_by_role("button", name="New care plan").click(); page.get_by_placeholder(re.compile("Community-acquired")).fill("Fluid overload")
    page.get_by_placeholder(re.compile("Neuro observations")).first.fill("Daily weight before breakfast")
    page.get_by_role("button", name="Send plan to nursing").click(); toast("Care plan sent"); step("physician writes a care plan for nursing")
    go("My rota"); expect(page.locator("table.roster")).to_be_visible(timeout=20000); shot("26_physician_rota"); step("physician rota and cross-cover")
    go("Clinic"); page.get_by_role("button", name=re.compile("Book appointment")).click(); page.get_by_placeholder("Name or MRN").fill("Al")
    page.locator(".modal button.ghost.sm").first.click(); page.locator(".modal select").nth(0).select_option(index=1); page.locator(".modal select").nth(1).select_option(index=1)
    tomorrow = (__import__("datetime").date.today() + __import__("datetime").timedelta(days=1)).isoformat(); page.get_by_label("Date").fill(tomorrow)
    page.locator(".slots button:not([disabled])").first.click(); page.get_by_role("button", name="Book", exact=True).click(); toast("Booked"); step("physician books a clinic appointment"); signout()
    login("regional"); go("Alerts"); expect(page.locator("table")).to_be_visible(); shot("13_regional_alerts"); step("regional alerts view")
    go("Network"); page.set_viewport_size({"width": 390, "height": 844}); page.wait_for_timeout(400); shot("14_phone_overview"); step("phone viewport")
    page.set_viewport_size({"width": 1440, "height": 950}); signout()
    login("admin"); go("Models"); expect(page.get_by_text("Research evidence")).to_be_visible(); shot("15_models"); step("models page (admin only)")
    b.close()

bad = [e for e in errors if "favicon" not in e]
# exactly one expected 403: the deliberate cross-hospital forecast request in the isolation step
expected403 = [e for e in bad if "status of 403" in e]
assert len(expected403) <= 1, expected403
bad = [e for e in bad if "status of 403" not in e]
print(json.dumps({"steps": len(steps), "errors": bad}, indent=1))
assert not bad, bad
print(f"PASS: {len(steps)} browser steps, no JavaScript errors")
