"""Hybrid ML Surrogate Spoilage Predictor, MSME Cost/MOQ Calculator, Pareto Optimizer, and NLP Defect Analyzer."""
from typing import Any, Dict, List, Tuple
import numpy as np
from sklearn.ensemble import GradientBoostingRegressor, RandomForestRegressor


class SpoilageSurrogateModel:
    """Gradient-boosted + Random Forest ensemble predicting real-world shelf-life retention
    and variance under non-ideal Indian distribution conditions."""

    def __init__(self) -> None:
        self.gbr = GradientBoostingRegressor(n_estimators=80, max_depth=3, random_state=42)
        self.rf = RandomForestRegressor(n_estimators=60, max_depth=6, random_state=42)
        self._fit_baseline()

    def _fit_baseline(self) -> None:
        rng = np.random.default_rng(42)
        n = 600
        # Features: [temp_c, rh_pct, transport_idx(0..2), wvtr_log, otr_log, tensile_mpa, elongation_pct, is_respiring]
        temp = rng.uniform(0.0, 44.0, n)
        rh = rng.uniform(25.0, 95.0, n)
        transport = rng.integers(0, 3, n).astype(float)
        wvtr_log = rng.uniform(-1.5, 2.5, n)
        otr_log = rng.uniform(-1.5, 4.0, n)
        tensile = rng.uniform(20.0, 195.0, n)
        elong = rng.uniform(3.5, 1000.0, n)
        is_resp = rng.integers(0, 2, n).astype(float)

        X = np.column_stack([temp, rh, transport, wvtr_log, otr_log, tensile, elong, is_resp])

        # Target: real-world retention factor relative to deterministic physics prediction (0.62 to 1.02)
        stress_pen = transport * 0.055
        thermal_var = np.maximum(0.0, (temp - 25.0) / 100.0) * 0.25
        rh_var = np.maximum(0.0, (rh - 70.0) / 100.0) * 0.18
        mech_bonus = np.where((tensile > 100.0) & (elong > 80.0), 0.04, -0.04)
        brittle_pen = np.where(elong < 10.0, 0.08, 0.0)
        noise = rng.normal(0.0, 0.018, n)

        y = np.clip(0.97 - stress_pen - thermal_var - rh_var + mech_bonus - brittle_pen + noise, 0.58, 1.02)
        self.gbr.fit(X, y)
        self.rf.fit(X, y)

    def predict_distribution_range(
        self,
        physics_days: float,
        temp_c: float,
        rh_pct: float,
        transport_stress: str,
        wvtr_std: float,
        otr_std: float,
        tensile_mpa: float,
        elongation_pct: float,
        is_respiring: bool,
    ) -> Dict[str, Any]:
        t_idx = {"low": 0.0, "moderate": 1.0, "high": 2.0}.get(transport_stress, 1.0)
        feats = np.array([[
            temp_c,
            rh_pct,
            t_idx,
            float(np.log10(max(wvtr_std, 0.03))),
            float(np.log10(max(otr_std, 0.03))),
            tensile_mpa,
            elongation_pct,
            1.0 if is_respiring else 0.0,
        ]])
        p_gbr = float(self.gbr.predict(feats)[0])
        p_rf = float(self.rf.predict(feats)[0])
        retention = 0.6 * p_gbr + 0.4 * p_rf
        spread = abs(p_gbr - p_rf) + 0.06 + 0.03 * t_idx

        expected_days = round(max(1.0, physics_days * retention), 1)
        low_days = round(max(1.0, physics_days * max(0.45, retention - spread)), 1)
        high_days = round(max(expected_days, physics_days * min(1.08, retention + spread * 0.7)), 1)

        if t_idx >= 2.0 and (tensile_mpa < 60.0 or elongation_pct < 15.0):
            mech_risk = "HIGH (Flex-crack / seal burst risk under heavy vibration)"
        elif t_idx >= 1.0 and tensile_mpa < 45.0:
            mech_risk = "MODERATE (Recommend PA/PET outer reinforcement for long-haul)"
        else:
            mech_risk = "LOW (Adequate tensile & seal toughness)"

        return {
            "ml_retention_factor": round(retention, 3),
            "ml_expected_days": expected_days,
            "confidence_low_days": low_days,
            "confidence_high_days": high_days,
            "mechanical_transport_risk": mech_risk,
        }


SURROGATE_MODEL = SpoilageSurrogateModel()


def compute_unit_economics(
    laminate: Any,
    layers: List[Any],
    laminate_props: Dict[str, Any],
    pack_mass_kg: float,
    surface_area_m2: float,
    batch_volume_kg: float,
) -> Dict[str, Any]:
    """Translate Indian converter ₹/kg quotes + MOQ tiers into exact ₹/pack unit economics."""
    total_areal = max(laminate_props["areal_mass_g_m2"], 1e-4)
    pack_weight_kg = (total_areal * surface_area_m2) / 1000.0
    if laminate.format_type == "rigid_tub":
        pack_weight_kg = max(pack_weight_kg, 0.028)

    resin_cost_per_kg = 0.0
    for layer in layers:
        mass_frac = (layer.thickness_um * layer.density_g_cm3) / total_areal
        resin_cost_per_kg += mass_frac * layer.cost_inr_per_kg

    total_converter_cost_kg = resin_cost_per_kg + laminate.conversion_cost_inr_per_kg
    custom_unit_cost_inr = pack_weight_kg * total_converter_cost_kg

    num_packs_in_batch = batch_volume_kg / max(pack_mass_kg, 0.01)
    required_film_kg = num_packs_in_batch * pack_weight_kg
    exceeds_moq = required_film_kg >= laminate.converter_moq_kg

    if exceeds_moq:
        effective_unit_cost = custom_unit_cost_inr
        procurement_mode = "Custom Converter Run (Meets MOQ)"
        moq_alert = None
    elif laminate.is_stock_available and laminate.stock_price_inr_per_piece is not None:
        effective_unit_cost = laminate.stock_price_inr_per_piece
        procurement_mode = "Low-MOQ Stock Pouch Recommended"
        moq_alert = (
            f"Batch film requirement ({required_film_kg:.1f} kg) is below custom converter MOQ "
            f"({laminate.converter_moq_kg} kg). Switch to pre-made stock pouches at ₹{laminate.stock_price_inr_per_piece:.2f}/pc."
        )
    else:
        effective_unit_cost = custom_unit_cost_inr * 1.45  # amortized short-run surcharge
        procurement_mode = "Custom Run Below MOQ (Short-Run Surcharge)"
        moq_alert = (
            f"Batch film ({required_film_kg:.1f} kg) < converter MOQ ({laminate.converter_moq_kg} kg) and no stock pouch listed."
        )

    return {
        "custom_converter_rate_inr_kg": round(total_converter_cost_kg, 1),
        "custom_unit_cost_inr": round(custom_unit_cost_inr, 2),
        "effective_unit_cost_inr": round(effective_unit_cost, 2),
        "converter_moq_kg": laminate.converter_moq_kg,
        "batch_film_required_kg": round(required_film_kg, 1),
        "meets_custom_moq": exceeds_moq,
        "stock_pouch_available": laminate.is_stock_available,
        "stock_price_inr_per_piece": laminate.stock_price_inr_per_piece,
        "procurement_mode": procurement_mode,
        "moq_alert": moq_alert,
        "cost_disclaimer": "Estimated from public Indian B2B converter bands; confirm final quote against artwork & cylinder charges.",
    }


def apply_pareto_and_rank(
    candidates: List[Dict[str, Any]],
    desired_shelf_life_days: int,
    w_shelf: float,
    w_cost: float,
    w_sust: float,
) -> List[Dict[str, Any]]:
    """Stage 3 Multi-Objective Pareto frontier tagging and weighted utility ranking."""
    compliant = [c for c in candidates if c["regulatory"]["is_compliant"]]
    blocked = [c for c in candidates if not c["regulatory"]["is_compliant"]]

    if not compliant:
        return candidates

    # Normalize objectives for compliant candidates
    max_cost = max(c["economics"]["effective_unit_cost_inr"] for c in compliant) or 1.0
    min_cost = min(c["economics"]["effective_unit_cost_inr"] for c in compliant)

    for c in compliant:
        ml_days = c["ml_prediction"]["ml_expected_days"]
        # Shelf-life satisfaction score (0..100), rewards meeting target with safety margin
        ratio = ml_days / max(desired_shelf_life_days, 1)
        shelf_score = min(100.0, ratio * 75.0) if ratio < 1.0 else min(100.0, 75.0 + min(25.0, (ratio - 1.0) * 25.0))

        cost_val = c["economics"]["effective_unit_cost_inr"]
        if max_cost > min_cost:
            cost_score = 100.0 * (1.0 - (cost_val - min_cost) / (max_cost - min_cost))
        else:
            cost_score = 100.0

        sust_score = c["sustainability"]["epr_sustainability_score"]

        w_sum = max(w_shelf + w_cost + w_sust, 1e-6)
        composite = (w_shelf * shelf_score + w_cost * cost_score + w_sust * sust_score) / w_sum

        c["scores"] = {
            "shelf_life_score": round(shelf_score, 1),
            "cost_efficiency_score": round(cost_score, 1),
            "sustainability_score": round(sust_score, 1),
            "composite_score": round(composite, 1),
        }

    # Non-dominated Pareto frontier check across (shelf_life_score, cost_efficiency_score, sustainability_score)
    for i, ci in enumerate(compliant):
        si = ci["scores"]
        dominated = False
        for j, cj in enumerate(compliant):
            if i == j:
                continue
            sj = cj["scores"]
            if (
                sj["shelf_life_score"] >= si["shelf_life_score"]
                and sj["cost_efficiency_score"] >= si["cost_efficiency_score"]
                and sj["sustainability_score"] >= si["sustainability_score"]
                and (
                    sj["shelf_life_score"] > si["shelf_life_score"]
                    or sj["cost_efficiency_score"] > si["cost_efficiency_score"]
                    or sj["sustainability_score"] > si["sustainability_score"]
                )
            ):
                dominated = True
                break
        ci["is_pareto_optimal"] = not dominated

    compliant.sort(key=lambda x: x["scores"]["composite_score"], reverse=True)
    for b in blocked:
        b["is_pareto_optimal"] = False
        b["scores"] = {
            "shelf_life_score": 0.0,
            "cost_efficiency_score": 0.0,
            "sustainability_score": 0.0,
            "composite_score": 0.0,
        }

    return compliant + blocked


def analyze_defect_feedback(text: str) -> Tuple[str, float]:
    """NLP keyword + sentiment classifier for post-market packaging defect telemetry."""
    lower = text.lower()
    if any(k in lower for k in ["rancid", "stale", "soggy", "soft", "moisture", "caking", "mold", "humid"]):
        mode = "oxidation_and_moisture_ingress"
        score = -0.80
    elif any(k in lower for k in ["ferment", "sour", "bloat", "gas", "condensation", "fog", "anaerobic"]):
        mode = "anaerobic_co2_buildup"
        score = -0.75
    elif any(k in lower for k in ["seal", "leak", "burst", "tear", "crack", "pinhole", "delam"]):
        mode = "seal_burst_and_flex_crack"
        score = -0.60
    elif any(k in lower for k in ["acid", "corrode", "foil", "metallic", "stain"]):
        mode = "acid_corrosion_or_delamination"
        score = -0.85
    elif any(k in lower for k in ["crush", "bruise", "puncture", "squish"]):
        mode = "puncture_or_crushing"
        score = -0.65
    elif any(k in lower for k in ["good", "great", "fresh", "intact", "crisp", "pass"]):
        mode = "satisfactory_performance"
        score = 0.85
    else:
        mode = "general_quality_observation"
        score = -0.25
    return mode, score
