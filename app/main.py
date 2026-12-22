"""FastAPI application entrypoint for MoFPI PackWise AI."""
from contextlib import asynccontextmanager
from pathlib import Path
from typing import Any, Dict, List
from fastapi import Depends, FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles
from sqlalchemy.orm import Session

from app.config import APP_TITLE, APP_VERSION
from app.db.database import Base, SessionLocal, engine, get_db
from app.db.models import (
    Commodity,
    FeedbackReport,
    LaminateStructure,
    PolymerLayer,
    RegulatoryRule,
    SupplierCatalog,
)
from app.db.seed import seed_database
from app.engines.biophysics import (
    compute_series_laminate_properties,
    solve_dry_food_shelf_life,
    solve_map_fresh_produce,
)
from app.engines.ml_ranker import (
    SURROGATE_MODEL,
    analyze_defect_feedback,
    apply_pareto_and_rank,
    compute_unit_economics,
)
from app.engines.regulatory import evaluate_regulatory_compliance
from app.engines.sustainability import compute_net_carbon_and_epr
from app.engines.traceability import build_qr_payload
from app.schemas import (
    FeedbackCreateRequest,
    LaminateCalcRequest,
    QrPayloadRequest,
    RecommendationRequest,
)

STATIC_DIR = Path(__file__).resolve().parent / "static"


@asynccontextmanager
async def lifespan(_app: FastAPI):
    Base.metadata.create_all(bind=engine)
    db = SessionLocal()
    try:
        seed_database(db)
    finally:
        db.close()
    yield


app = FastAPI(title=APP_TITLE, version=APP_VERSION, lifespan=lifespan)
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_methods=["*"],
    allow_headers=["*"],
)


if STATIC_DIR.exists():
    app.mount("/static", StaticFiles(directory=str(STATIC_DIR)), name="static")


@app.get("/")
def serve_root():
    return FileResponse(STATIC_DIR / "index.html")


@app.get("/sw.js")
def serve_sw():
    return FileResponse(STATIC_DIR / "sw.js", media_type="application/javascript")


@app.get("/manifest.json")
def serve_manifest():
    return FileResponse(STATIC_DIR / "manifest.json", media_type="application/manifest+json")


@app.get("/api/health")
def health_check(db: Session = Depends(get_db)) -> Dict[str, Any]:
    return {
        "status": "ok",
        "service": APP_TITLE,
        "version": APP_VERSION,
        "commodities_count": db.query(Commodity).count(),
        "polymers_count": db.query(PolymerLayer).count(),
        "laminates_count": db.query(LaminateStructure).count(),
    }


@app.get("/api/bootstrap")
def bootstrap_catalog(db: Session = Depends(get_db)) -> Dict[str, Any]:
    """Single offline-cacheable payload of commodities, polymers, rules, and Indian suppliers."""
    commodities = db.query(Commodity).order_by(Commodity.name).all()
    polymers = db.query(PolymerLayer).order_by(PolymerLayer.id).all()
    rules = db.query(RegulatoryRule).order_by(RegulatoryRule.id).all()
    suppliers = db.query(SupplierCatalog).order_by(SupplierCatalog.id).all()
    feedback = db.query(FeedbackReport).order_by(FeedbackReport.id.desc()).limit(20).all()

    return {
        "commodities": [
            {
                "slug": c.slug,
                "name": c.name,
                "category": c.category,
                "fssai_schedule_iv_group": c.fssai_schedule_iv_group,
                "is_respiring": c.is_respiring,
                "respiration_class": c.respiration_class,
                "initial_moisture_db": c.initial_moisture_db,
                "critical_moisture_db": c.critical_moisture_db,
                "initial_aw": c.initial_aw,
                "critical_aw": c.critical_aw,
                "fat_percent": c.fat_percent,
                "ph": c.ph,
                "thermal_process": c.thermal_process,
                "resp_rate_10c_mg_kg_h": c.resp_rate_10c_mg_kg_h,
                "resp_rate_20c_mg_kg_h": c.resp_rate_20c_mg_kg_h,
                "target_o2_pct": c.target_o2_pct,
                "target_co2_pct": c.target_co2_pct,
                "default_shelf_life_days": c.default_shelf_life_days,
                "postharvest_loss_pct_india": c.postharvest_loss_pct_india,
                "default_pack_mass_kg": c.default_pack_mass_kg,
                "calibration_source": c.calibration_source,
                "notes": c.notes,
            }
            for c in commodities
        ],
        "polymers": [
            {
                "code": p.code,
                "name": p.name,
                "role": p.role,
                "is_14534_code": p.is_14534_code,
                "is_food_grade_standard": p.is_food_grade_standard,
                "cpcb_epr_category": p.cpcb_epr_category,
                "thickness_um": p.thickness_um,
                "density_g_cm3": p.density_g_cm3,
                "otr_cc_m2_day": p.otr_cc_m2_day,
                "wvtr_g_m2_day": p.wvtr_g_m2_day,
                "tensile_mpa": p.tensile_mpa,
                "elongation_pct": p.elongation_pct,
                "heat_sealable": p.heat_sealable,
                "seal_temp_c": p.seal_temp_c,
                "lca_virgin_kg_co2e_kg": p.lca_virgin_kg_co2e_kg,
                "lca_recycled_kg_co2e_kg": p.lca_recycled_kg_co2e_kg,
                "cost_inr_per_kg": p.cost_inr_per_kg,
                "notes": p.notes,
            }
            for p in polymers
        ],
        "regulatory_rules": [
            {
                "rule_code": r.rule_code,
                "authority": r.authority,
                "title": r.title,
                "threshold_summary": r.threshold_summary,
                "citation": r.citation,
            }
            for r in rules
        ],
        "suppliers": [
            {
                "id": s.id,
                "supplier_name": s.supplier_name,
                "city_state": s.city_state,
                "bis_fssai_certified": s.bis_fssai_certified,
                "supported_structures": s.supported_structures,
                "min_moq_kg": s.min_moq_kg,
                "stock_pouch_supported": s.stock_pouch_supported,
                "price_band_inr_kg": s.price_band_inr_kg,
                "stock_price_band_inr_pc": s.stock_price_band_inr_pc,
                "lead_time_days": s.lead_time_days,
            }
            for s in suppliers
        ],
        "postharvest_context": {
            "total_annual_loss_inr_crore": 92651,
            "cereals_pulses_oilseeds_crore": 32853,
            "fruits_crore": 16644,
            "vegetables_crore": 14842,
            "spices_plantation_crore": 9325,
            "livestock_crore": 18987,
            "fv_processing_level_pct": 2.0,
            "aif_fund_lakh_crore": 1.0,
        },
        "recent_feedback": [
            {
                "id": f.id,
                "commodity_slug": f.commodity_slug,
                "structure_code": f.structure_code,
                "defect_text": f.defect_text,
                "detected_mode": f.detected_mode,
                "sentiment_score": f.sentiment_score,
            }
            for f in feedback
        ],
    }


def _resolve_climate(storage_mode: str, temp_c: float | None, rh_pct: float | None) -> tuple[float, float, str]:
    if storage_mode == "frozen":
        t = temp_c if temp_c is not None else -18.0
        rh = rh_pct if rh_pct is not None else 85.0
        note = "Frozen cold chain (-18 C default)"
    elif storage_mode == "chilled":
        t = temp_c if temp_c is not None else 8.0
        rh = rh_pct if rh_pct is not None else 85.0
        note = "Chilled cold chain (8 C, 85% RH default)"
    else:
        # Conservative Indian summer ambient (35-40 C, 65-90% RH) rather than 23 C
        t = temp_c if temp_c is not None else 35.0
        rh = rh_pct if rh_pct is not None else 75.0
        note = "Conservative Indian Summer Ambient (35 C, 75% RH)"
    return t, rh, note


@app.post("/api/recommend")
def recommend_packaging(req: RecommendationRequest, db: Session = Depends(get_db)) -> Dict[str, Any]:
    """Run Stage 1 (Biophysics + Regulatory), Stage 2 (ML Surrogate), and Stage 3 (Pareto Ranking)."""
    commodity = db.query(Commodity).filter(Commodity.slug == req.commodity_slug).first()
    if not commodity:
        raise HTTPException(status_code=404, detail=f"Commodity '{req.commodity_slug}' not found.")

    polymers = {p.code: p for p in db.query(PolymerLayer).all()}
    laminates = db.query(LaminateStructure).all()
    suppliers = db.query(SupplierCatalog).all()

    storage_temp_c, external_rh_pct, climate_note = _resolve_climate(
        req.storage_mode, req.storage_temp_c, req.external_rh_pct
    )
    food_ph = req.ph if req.ph is not None else commodity.ph
    food_fat = req.fat_percent if req.fat_percent is not None else commodity.fat_percent

    candidates: List[Dict[str, Any]] = []
    for lam in laminates:
        layers = [polymers[code] for code in lam.layer_codes if code in polymers]
        if len(layers) != len(lam.layer_codes):
            continue

        # Filter format mismatch: fresh respiring produce shouldn't be in retort pouches
        if commodity.is_respiring and lam.format_type == "retort_pouch":
            continue
        if not commodity.is_respiring and commodity.thermal_process != "retort_121c" and lam.format_type == "retort_pouch":
            continue

        lam_props = compute_series_laminate_properties(layers, storage_temp_c, external_rh_pct)
        reg = evaluate_regulatory_compliance(
            commodity=commodity,
            laminate=lam,
            layers=layers,
            laminate_props=lam_props,
            food_ph=food_ph,
            food_fat_pct=food_fat,
            storage_mode=req.storage_mode,
            include_fg_rpet=req.include_fg_rpet,
        )

        if commodity.is_respiring:
            physics = solve_map_fresh_produce(
                commodity=commodity,
                laminate_props=lam_props,
                storage_temp_c=storage_temp_c,
                pack_mass_kg=req.pack_mass_kg,
                surface_area_m2=req.package_surface_area_m2,
                perforation_diameter_um=req.perforation_diameter_um,
                desired_shelf_life_days=req.desired_shelf_life_days,
                override_resp_rate=req.respiration_rate_mg_co2_kg_h,
            )
            # Only breathable or rigid/compostable formats make sense for MAP produce
            if lam.format_type == "flexible_pouch" and lam.cpcb_epr_category == "Category III" and reg["is_compliant"]:
                reg["warnings"].append("High-barrier foil/Met-PET pouches require dense micro-perforation for fresh produce.")
        else:
            physics = solve_dry_food_shelf_life(
                commodity=commodity,
                laminate_props=lam_props,
                storage_temp_c=storage_temp_c,
                external_rh_pct=external_rh_pct,
                pack_mass_kg=req.pack_mass_kg,
                surface_area_m2=req.package_surface_area_m2,
                desired_shelf_life_days=req.desired_shelf_life_days,
                override_mi=req.initial_moisture_db,
                override_mc=req.critical_moisture_db,
                override_aw_i=req.initial_aw,
                override_aw_c=req.critical_aw,
            )

        ml_pred = SURROGATE_MODEL.predict_distribution_range(
            physics_days=physics["predicted_shelf_life_days"],
            temp_c=storage_temp_c,
            rh_pct=external_rh_pct,
            transport_stress=req.transport_stress,
            wvtr_std=lam_props["wvtr_std_g_m2_day"],
            otr_std=lam_props["otr_std_cc_m2_day"],
            tensile_mpa=lam_props["peak_tensile_mpa"],
            elongation_pct=lam_props["min_elongation_pct"],
            is_respiring=commodity.is_respiring,
        )

        sustainability = compute_net_carbon_and_epr(
            commodity=commodity,
            laminate=lam,
            layers=layers,
            laminate_props=lam_props,
            predicted_shelf_life_days=ml_pred["ml_expected_days"],
            desired_shelf_life_days=req.desired_shelf_life_days,
            pack_mass_kg=req.pack_mass_kg,
            surface_area_m2=req.package_surface_area_m2,
        )

        economics = compute_unit_economics(
            laminate=lam,
            layers=layers,
            laminate_props=lam_props,
            pack_mass_kg=req.pack_mass_kg,
            surface_area_m2=req.package_surface_area_m2,
            batch_volume_kg=req.batch_volume_kg,
        )

        matched_suppliers = [
            {
                "supplier_name": s.supplier_name,
                "city_state": s.city_state,
                "min_moq_kg": s.min_moq_kg,
                "price_band_inr_kg": s.price_band_inr_kg,
                "stock_price_band_inr_pc": s.stock_price_band_inr_pc,
                "lead_time_days": s.lead_time_days,
            }
            for s in suppliers
            if lam.code in s.supported_structures
        ]

        disposal_msg = (
            "Industrial Composting (IS 17088)"
            if lam.cpcb_epr_category == "Category IV"
            else ("Recycle in Mono-Stream" if lam.cpcb_epr_category in ("Category I", "Category II") else "EPR MLP Co-Processing / Recovery")
        )
        qr_data = build_qr_payload(
            brand_epr_id=req.brand_epr_id,
            commodity_name=commodity.name,
            structure_code=lam.code,
            cpcb_category=lam.cpcb_epr_category,
            is_14534_code=reg["is_14534_code"],
            fssai_simulant=reg["fssai_simulants"][0] if reg["fssai_simulants"] else "Distilled Water",
            storage_guidance=f"{req.storage_mode.title()} ({storage_temp_c:.0f} C, <= {external_rh_pct:.0f}% RH)",
            disposal_instruction=disposal_msg,
        )

        candidates.append({
            "code": lam.code,
            "name": lam.name,
            "structure_label": lam.structure_label,
            "format_type": lam.format_type,
            "recyclability_tier": lam.recyclability_tier,
            "substitution_note": lam.substitution_note,
            "laminate_properties": lam_props,
            "physics": physics,
            "ml_prediction": ml_pred,
            "regulatory": reg,
            "sustainability": sustainability,
            "economics": economics,
            "suppliers": matched_suppliers,
            "qr_traceability": qr_data,
        })

    # Optional bio boost via sustainability weight if user requested biodegradable preference
    w_sust = req.weight_sustainability + (0.25 if req.prefer_biodegradable else 0.0)
    ranked = apply_pareto_and_rank(
        candidates=candidates,
        desired_shelf_life_days=req.desired_shelf_life_days,
        w_shelf=req.weight_shelf_life,
        w_cost=req.weight_cost,
        w_sust=w_sust,
    )

    return {
        "stakeholder_role": req.stakeholder_role,
        "commodity": {
            "slug": commodity.slug,
            "name": commodity.name,
            "category": commodity.category,
            "is_respiring": commodity.is_respiring,
            "respiration_class": commodity.respiration_class,
            "fssai_schedule_iv_group": commodity.fssai_schedule_iv_group,
            "calibration_source": commodity.calibration_source,
            "postharvest_loss_pct_india": commodity.postharvest_loss_pct_india,
        },
        "operating_conditions": {
            "storage_mode": req.storage_mode,
            "storage_temp_c": storage_temp_c,
            "external_rh_pct": external_rh_pct,
            "climate_note": climate_note,
            "desired_shelf_life_days": req.desired_shelf_life_days,
            "pack_mass_kg": req.pack_mass_kg,
            "surface_area_m2": req.package_surface_area_m2,
            "batch_volume_kg": req.batch_volume_kg,
        },
        "recommendations": ranked,
    }


@app.post("/api/laminate/solve")
def solve_custom_laminate(req: LaminateCalcRequest, db: Session = Depends(get_db)) -> Dict[str, Any]:
    """Series-resistance laminate stack builder for Packaging Converters & Researchers."""
    polymers = {p.code: p for p in db.query(PolymerLayer).all()}
    layers = []
    for code in req.layer_codes:
        if code not in polymers:
            raise HTTPException(status_code=404, detail=f"Polymer layer '{code}' not found.")
        layers.append(polymers[code])

    props = compute_series_laminate_properties(layers, req.storage_temp_c, req.external_rh_pct)
    inner = layers[-1]
    warnings: List[str] = list(props["humidity_warnings"])

    if req.food_ph < 4.5 and not inner.acid_contact_safe:
        warnings.append("FSSAI BLOCK: Inner layer is unsafe for acidic foods (pH < 4.5).")
    if req.thermal_process == "retort_121c" and props["max_service_temp_c"] < 121.0:
        warnings.append("THERMAL BLOCK: Stack cannot survive 121 C retort sterilization.")
    if not props["heat_sealable"]:
        warnings.append("SEALABILITY WARNING: Innermost layer is not heat-sealable; add LDPE, LLDPE, or CPP inner web.")

    total_areal = max(props["areal_mass_g_m2"], 1e-4)
    resin_cost_kg = sum((l.thickness_um * l.density_g_cm3 / total_areal) * l.cost_inr_per_kg for l in layers)
    pack_wt_kg = (total_areal * req.surface_area_m2) / 1000.0
    est_unit_cost_inr = pack_wt_kg * (resin_cost_kg + 50.0)

    has_non_plastic = any(l.contains_non_plastic_layer for l in layers)
    all_bio = all(l.is_biodegradable for l in layers)
    cpcb_cat = "Category IV" if all_bio else ("Category III" if has_non_plastic else "Category II")

    return {
        "stack_label": " / ".join(l.code for l in layers),
        "cpcb_epr_category": cpcb_cat,
        "properties": props,
        "estimated_pack_weight_g": round(pack_wt_kg * 1000.0, 2),
        "estimated_converter_cost_inr_kg": round(resin_cost_kg + 50.0, 1),
        "estimated_unit_cost_inr": round(est_unit_cost_inr, 2),
        "warnings": warnings,
    }


@app.post("/api/qr/generate")
def generate_qr(req: QrPayloadRequest) -> Dict[str, str]:
    return build_qr_payload(
        brand_epr_id=req.brand_epr_id,
        commodity_name=req.commodity_name,
        structure_code=req.structure_code,
        cpcb_category=req.cpcb_category,
        is_14534_code=req.is_14534_code,
        fssai_simulant=req.fssai_simulant,
        storage_guidance=req.storage_guidance,
        disposal_instruction=req.disposal_instruction,
        migration_cert_ref=req.migration_cert_ref,
    )


@app.get("/api/feedback")
def list_feedback(db: Session = Depends(get_db)) -> Dict[str, Any]:
    reports = db.query(FeedbackReport).order_by(FeedbackReport.id.desc()).limit(50).all()
    mode_counts: Dict[str, int] = {}
    for r in reports:
        mode_counts[r.detected_mode] = mode_counts.get(r.detected_mode, 0) + 1
    return {
        "reports": [
            {
                "id": r.id,
                "commodity_slug": r.commodity_slug,
                "structure_code": r.structure_code,
                "defect_text": r.defect_text,
                "detected_mode": r.detected_mode,
                "sentiment_score": r.sentiment_score,
                "created_at": r.created_at.isoformat(),
            }
            for r in reports
        ],
        "failure_mode_summary": mode_counts,
    }


@app.post("/api/feedback")
def submit_feedback(req: FeedbackCreateRequest, db: Session = Depends(get_db)) -> Dict[str, Any]:
    mode, score = analyze_defect_feedback(req.defect_text)
    row = FeedbackReport(
        commodity_slug=req.commodity_slug,
        structure_code=req.structure_code,
        defect_text=req.defect_text,
        detected_mode=mode,
        sentiment_score=score,
    )
    db.add(row)
    db.commit()
    db.refresh(row)
    return {
        "id": row.id,
        "detected_mode": row.detected_mode,
        "sentiment_score": row.sentiment_score,
    }
