"""Automated tests for biophysical solvers, regulatory rules, ML ranker, and FastAPI endpoints."""
import pytest
from fastapi.testclient import TestClient

from app.db.database import Base, SessionLocal, engine
from app.db.seed import seed_database
from app.engines.biophysics import (
    arrhenius_scale,
    compute_series_laminate_properties,
    gab_equilibrium_moisture,
)
from app.main import app


@pytest.fixture(scope="module")
def client():
    Base.metadata.create_all(bind=engine)
    db = SessionLocal()
    seed_database(db)
    db.close()
    with TestClient(app) as c:
        yield c


def test_health_and_bootstrap(client):
    res = client.get("/api/health")
    assert res.status_code == 200
    body = res.json()
    assert body["status"] == "ok"
    assert body["commodities_count"] >= 15
    assert body["polymers_count"] >= 15

    boot = client.get("/api/bootstrap")
    assert boot.status_code == 200
    assert len(boot.json()["suppliers"]) >= 4


def test_series_resistance_laminate_benchmark(client):
    # Benchmark from research: 12um PET (45/110) + Met-PET (1/1.2) + 50um LDPE (10/2500) -> ~0.89 WVTR, ~1.18 OTR
    res = client.post(
        "/api/laminate/solve",
        json={
            "layer_codes": ["BOPET_12", "MET_PET_12", "LDPE_50"],
            "storage_temp_c": 25.0,
            "external_rh_pct": 65.0,
        },
    )
    assert res.status_code == 200
    props = res.json()["properties"]
    assert 0.80 <= props["wvtr_std_g_m2_day"] <= 0.95
    assert 1.10 <= props["otr_std_cc_m2_day"] <= 1.25
    assert props["heat_sealable"] is True


def test_arrhenius_temperature_acceleration():
    # 25C -> 35C should scale ~1.7x-2.5x depending on Ea
    scaled = arrhenius_scale(1.0, 48.0, 25.0, 35.0)
    assert 1.7 <= scaled <= 2.3


def test_gab_monotonic():
    m_low = gab_equilibrium_moisture(0.2, 0.05, 18.0, 0.78)
    m_high = gab_equilibrium_moisture(0.7, 0.05, 18.0, 0.78)
    assert m_high > m_low


def test_recommend_dry_millet_and_acidic_block(client):
    res = client.post(
        "/api/recommend",
        json={
            "stakeholder_role": "msme_startup",
            "commodity_slug": "roasted-millet-snack",
            "desired_shelf_life_days": 120,
            "storage_mode": "ambient",
            "batch_volume_kg": 80.0,
        },
    )
    assert res.status_code == 200
    recs = res.json()["recommendations"]
    assert len(recs) >= 5
    # Newspaper wrap must be blocked
    newspaper = [r for r in recs if r["code"] == "NEWSPAPER_WRAP"][0]
    assert newspaper["regulatory"]["is_compliant"] is False
    # Top compliant recommendation must have QR traceability
    top = recs[0]
    assert top["regulatory"]["is_compliant"] is True
    assert top["qr_traceability"]["qr_image_data_uri"].startswith("data:image/png;base64,")


def test_recommend_acidic_pickle_blocks_unlacquered_foil(client):
    res = client.post(
        "/api/recommend",
        json={
            "commodity_slug": "mango-pickle-acidic",
            "desired_shelf_life_days": 365,
            "storage_mode": "ambient",
        },
    )
    assert res.status_code == 200
    recs = res.json()["recommendations"]
    unlacquered = [r for r in recs if r["code"] == "UNLACQUERED_AL_DIRECT"][0]
    assert unlacquered["regulatory"]["is_compliant"] is False
    assert any("acid" in b.lower() for b in unlacquered["regulatory"]["hard_blocks"])


def test_recommend_fresh_tomato_map_perforations(client):
    res = client.post(
        "/api/recommend",
        json={
            "stakeholder_role": "farmers_fpo",
            "commodity_slug": "fresh-tomato",
            "desired_shelf_life_days": 14,
            "storage_mode": "ambient",
            "pack_mass_kg": 1.0,
            "package_surface_area_m2": 0.12,
        },
    )
    assert res.status_code == 200
    data = res.json()
    assert data["commodity"]["is_respiring"] is True
    top = data["recommendations"][0]
    assert top["physics"]["recommended_perforations_n"] >= 1
    assert len(top["physics"]["equilibration_48h_curve"]) > 5


def test_feedback_nlp_endpoint(client):
    res = client.post(
        "/api/feedback",
        json={
            "commodity_slug": "dry-biscuits",
            "structure_code": "LDPE_50_MONO",
            "defect_text": "Biscuits became soggy due to moisture ingress during monsoon.",
        },
    )
    assert res.status_code == 200
    assert res.json()["detected_mode"] == "oxidation_and_moisture_ingress"
