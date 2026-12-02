import copy
import math

import pytest

from flange_agent import checks, company, intake, research, standards, store, workflow
from flange_agent.checks.mechanics import ug34_thickness
from flange_agent.llm import extract_json
from flange_agent.spec import SPEC_TEMPLATE


@pytest.fixture(autouse=True)
def runs_tmp(tmp_path, monkeypatch):
    monkeypatch.setattr("flange_agent.config.RUNS_DIR", tmp_path / "runs")


def std_spec(dn=100, pn=16, **kw):
    row = standards.en1092_row(dn, pn)
    g = standards.en1514_ibc(dn, pn)
    s = copy.deepcopy(SPEC_TEMPLATE)
    s.update(dn=dn, pn=pn, outer_diameter_mm=row["D"], thickness_mm=row["C"], bolt_circle_mm=row["K"], bolt_hole_count=row["n"], bolt_hole_diameter_mm=row["L"], bolt_size=row["bolt"])
    s["sealing_face"].update(raised_face_diameter_mm=row["d1"], raised_face_height_mm=row["f1"])
    s["gasket"].update(inner_diameter_mm=g["d1"], outer_diameter_mm=g["d2"])
    s.update(kw)
    return s


# ----------------------------------------------------------------- standards data

def test_verified_table_spot_values():
    r = standards.en1092_row(100, 16)
    assert (r["D"], r["K"], r["L"], r["n"], r["bolt"], r["C"], r["d1"], r["f1"]) == (220, 180, 18, 8, "M16", 20, 158, 3)
    r = standards.en1092_row(200, 40)
    assert (r["D"], r["K"], r["L"], r["n"], r["bolt"], r["C"], r["d1"]) == (375, 320, 30, 12, "M27", 36, 285)
    assert standards.en1092_row(300, 16)["d1"] == 378
    assert standards.en1514_ibc(100, 40) == {"d1": 115, "d2": 168, "confidence": "medium", "sources": standards.SRC["en1514"]}


def test_ibc_gasket_od_equals_k_minus_l():
    for (dn, pn), g in standards.EN1514_IBC.items():
        row = standards.EN1092.get((dn, pn))
        if row:
            assert g["d2"] == row["K"] - row["L"], (dn, pn)


def test_inch_bolt_lookup_prefers_longest_key():
    assert standards.bolt("1-1/8-7UNC")["size"] == "1-1/8"
    assert standards.bolt("1-8UNC")["size"] == "1"
    assert abs(standards.bolt("5/8-11UNC")["stress_area_mm2"] - 145.8) < 0.5


# ----------------------------------------------------------------- calculations

def test_ug34_matches_hand_calculation():
    s = std_spec(design_temperature_c=20.0)
    c = ug34_thickness(s)
    # gasket contact: OD = min(162, d1 158) = 158, ID 115 -> N = 21.5, b0 = 10.75 > 6.35 -> b = 2.52*sqrt(b0)
    b = 2.52 * math.sqrt(10.75)
    G = 158 - 2 * b
    hG = (180 - G) / 2
    P = 1.6
    H = math.pi / 4 * G**2 * P
    Hp = 2 * b * math.pi * G * 2.75 * P
    S = 255 / 1.5
    Sb = 640 / 2.5
    Am = max((H + Hp) / Sb, math.pi * b * G * 25.5 / Sb)
    Ab = 8 * 157
    W = (Am + Ab) * Sb / 2
    t_op = G * math.sqrt(0.3 * P / S + 1.9 * (H + Hp) * hG / (S * G**3))
    t_seat = G * math.sqrt(1.9 * W * hG / (S * G**3))
    assert c["G_mm"] == pytest.approx(G)
    assert c["t_operating_mm"] == pytest.approx(t_op, rel=1e-9)
    assert c["t_seating_mm"] == pytest.approx(t_seat, rel=1e-9)
    assert c["t_required_mm"] == pytest.approx(max(t_op, t_seat) + 1.0)
    # EN 1092-1: C includes the raised face -> plate behind face = C - f1
    assert c["t_available_mm"] == 20 - 3


def test_thicker_plate_passes_and_thinner_fails():
    thin = checks.run_all(std_spec(thickness_mm=18))
    thick = checks.run_all(std_spec(thickness_mm=24))
    assert thin["summary"]["plate_thickness"] == "fail"
    assert thick["summary"]["plate_thickness"] == "pass"
    assert thick["summary"]["standard_conformance"] in ("pass", "warn")


def test_bolt_load_fails_with_too_few_bolts():
    s = std_spec(pn=40, dn=200, design_pressure_bar=40, bolt_size="M12", thickness_mm=50)  # 12 x 84.3 mm2 < Am ~1540 mm2
    res = checks.run_all(s)
    assert res["summary"]["bolt_load"] == "fail"
    fb = [f for f in res["feedback"] if f["test"].startswith("bolt_load")]
    assert fb and fb[0]["fix_hint"]


def test_cost_mass_disc_minus_holes():
    from flange_agent.checks.cost import mass_kg

    s = std_spec()
    s["sealing_face"]["raised_face_height_mm"] = 0
    m = mass_kg(s, 7850)
    expected = (math.pi / 4 * 220**2 - 8 * math.pi / 4 * 18**2) * 20 * 7850e-9
    assert m == pytest.approx(expected)


# ----------------------------------------------------------------- rules

def test_grades_stay_strings():
    assert company.get_material("1.4462")["grade"] == "1.4462"
    assert company.get_material("316L")["grade"] == "1.4404"


def test_s235jr_rejected_for_natural_gas():
    s = std_spec(dn=150, pn=40, design_pressure_bar=40, design_temperature_c=50, medium="natural gas", material="S235JR", thickness_mm=40)
    res = checks.run_all(s, only=["material_check"])
    names = {f["test"] for f in res["feedback"]}
    assert "material_check.grade_allowed_for_medium" in names


def test_1_4404_seawater_temperature_cap():
    s = std_spec(medium="seawater", material="1.4404", design_temperature_c=40, corrosion_allowance_mm=0)
    res = checks.run_all(s, only=["material_check"])
    assert "material_check.medium_specific_temperature_cap" in {f["test"] for f in res["feedback"]}


def test_adapter_ligament_depends_on_offset():
    a = standards.asme_row_from_text("ASME B16.5 Class 150 NPS 4")
    base = std_spec(flange_type="adapter", outer_diameter_mm=235, thickness_mm=24)
    base["adapter_pattern"] = {"standard": "ASME B16.5 Class 150 NPS 4", "bolt_circle_mm": a["BC"], "bolt_hole_count": a["n"], "bolt_hole_diameter_mm": a["hole"], "bolt_size": a["bolt"], "bolt_property_class": "B7", "angular_offset_deg": 0}
    bad = checks.run_all(base, only=["geometry_rules"])
    assert "geometry_rules.min_ligament_between_holes" in {f["test"] for f in bad["feedback"]}
    base["adapter_pattern"]["angular_offset_deg"] = 22.5
    good = checks.run_all(base, only=["geometry_rules"])
    assert "geometry_rules.min_ligament_between_holes" not in {f["test"] for f in good["feedback"]}


def test_unknown_medium_needs_human():
    s = std_spec(medium="hydrofluoric acid")
    res = checks.run_all(s, only=["material_check"])
    assert res["requires_human"]


# ----------------------------------------------------------------- intake

def test_intake_asks_for_missing_safety_inputs():
    r = intake.validate({"dn": 100, "medium": "water"})
    fields = {q["field"] for q in r["questions"]}
    assert {"design_pressure_bar", "design_temperature_c"} <= fields
    assert not r["complete"]


def test_intake_pn_only_is_recorded_as_assumption():
    r = intake.validate({"dn": 100, "pn": 16, "design_temperature_c": 60, "medium": "water"})
    assert r["complete"] and r["intake"]["design_pressure_bar"] == 16
    assert any("PN rating" in a for a in r["assumptions"])


def test_intake_consistency_blocks_lowering_pressure():
    s = std_spec(design_pressure_bar=10, thickness_mm=24)
    res = checks.run_all(s, {"dn": 100, "design_pressure_bar": 16, "design_temperature_c": 120, "medium": "water"})
    assert "intake_consistency.design_pressure_bar" in {f["test"] for f in res["feedback"]}


# ----------------------------------------------------------------- workflow / status gate

def test_loop_status_gate_and_round_limit():
    run = store.new_run("DN100 PN16 water 120C")
    rid = run["run_id"]
    assert not workflow.submit_round(rid, std_spec())["ok"]  # intake first
    workflow.set_intake(rid, {"dn": 100, "pn": 16, "design_pressure_bar": 16, "design_temperature_c": 120, "medium": "water", "quantity": 1})
    r1 = workflow.submit_round(rid, std_spec())
    assert r1["ok"] and not r1["all_passed"] and r1["feedback"]
    r2 = workflow.submit_round(rid, std_spec(thickness_mm=24), "thicker per plate_thickness fix_hint")
    assert r2["all_passed"], r2["feedback"]
    fin = workflow.finalize(rid, ["test"])
    assert fin["status"] == store.STATUS_READY
    final = store.load(rid)["final"]
    assert final["iteration_log"][1]["changes"] == [{"field": "thickness_mm", "from": 20, "to": 24}]
    assert final["cost_breakdown"]["unit_cost"] > 0


def test_five_failing_rounds_needs_human():
    rid = store.new_run("x")["run_id"]
    workflow.set_intake(rid, {"dn": 100, "pn": 16, "design_pressure_bar": 16, "design_temperature_c": 120, "medium": "water"})
    for _ in range(5):
        assert workflow.submit_round(rid, std_spec())["ok"]
    assert not workflow.submit_round(rid, std_spec())["ok"]
    assert workflow.finalize(rid)["status"] == store.STATUS_NEEDS_HUMAN


def test_record_fact_requires_retrieved_source():
    rid = store.new_run("x")["run_id"]
    r = research.record_fact(rid, "price", 1.5, "EUR/kg", "https://example.com/never-searched")
    assert not r["ok"]
    ok = research.record_fact(rid, "P265GH price", 1.48, "EUR/kg", "company_pack://materials.csv#grade=P265GH", "high")
    assert ok["ok"] and ok["fact"]["source_url"].startswith("company_pack://")


def test_record_fact_downgrades_when_value_not_in_snippet():
    rid = store.new_run("x")["run_id"]
    store.update(rid, lambda r: r["research_log"].append({"tool": "tavily", "query": "q", "at": "2026-12-02T00:00:00+00:00", "ok": True, "results": [{"url": "https://x.test/a", "content": "price is 1.62 EUR per kg"}]}))
    good = research.record_fact(rid, "price", 1.62, "EUR/kg", "https://x.test/a", "high")
    bad = research.record_fact(rid, "price", 9.99, "EUR/kg", "https://x.test/a", "high")
    assert good["fact"]["confidence"] == "high"
    assert bad["fact"]["confidence"] == "low" and bad["warnings"]


def test_company_search_finds_past_design():
    hits = company.search("adapter ASME Class 150 NPS 4", ["past_design"])
    assert hits and hits[0]["data"]["job_id"] == "PD-2025-031"


def test_extract_json_from_fenced_reply():
    assert extract_json('thinking...\n```json\n{"dn": 100, "pn": 16}\n```') == {"dn": 100, "pn": 16}
    assert extract_json('<think>{"no": 1}</think> here: {"spec": {"dn": 50}}') == {"dn": 50}


def test_uncertain_safety_field_is_asked_back():
    base = {"dn": 150, "pn": 40, "design_pressure_bar": 40, "design_temperature_c": 255, "medium": "steam"}
    r = intake.validate({**base, "uncertain_fields": ["pn", "quantity"]})
    assert not r["complete"] and [q["field"] for q in r["questions"]] == ["pn"]
    assert intake.validate(base)["complete"]


def test_asked_safety_field_needs_user_answer():
    rid = store.new_run("DN150 PN40 steam")["run_id"]
    base = {"dn": 150, "pn": 40, "design_pressure_bar": 40, "medium": "saturated steam"}
    first = workflow.set_intake(rid, base)
    assert [q["field"] for q in first["questions"]] == ["design_temperature_c"]
    guessed = workflow.set_intake(rid, {**base, "design_temperature_c": 250})
    assert guessed.get("rejected") and not guessed["complete"]
    assert store.load(rid)["intake"].get("design_temperature_c") is None
    answered = workflow.set_intake(rid, {**base, "design_temperature_c": 255, "user_answers": {"design_temperature_c": "max 255 C"}})
    assert answered["complete"]
    prov = store.load(rid)["intake"]["provenance"]
    assert prov["design_temperature_c"] == {"source": "user_answer", "quote": "max 255 C"}
    assert prov["dn"] == {"source": "request"}
