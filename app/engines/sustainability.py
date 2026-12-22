"""Sustainability, EPR scoring, and Net System Carbon Impact LCA engine."""
from typing import Any, Dict, List


EPR_PENALTY_MAP = {
    "Category I": 8.0,    # Rigid mechanically recyclable
    "Category II": 12.0,  # Flexible monomaterial recyclable
    "Category III": 35.0, # MLP hard-to-recycle penalty
    "Category IV": 18.0,  # Industrial compostable (infrastructure dependent)
    "Non-Compliant": 100.0,
}


def compute_net_carbon_and_epr(
    commodity: Any,
    laminate: Any,
    layers: List[Any],
    laminate_props: Dict[str, Any],
    predicted_shelf_life_days: float,
    desired_shelf_life_days: int,
    pack_mass_kg: float,
    surface_area_m2: float,
) -> Dict[str, Any]:
    """Compute Net System Carbon Impact = Embodied Pack CO2e + End-of-Life Penalty - Avoided Food-Loss CO2e."""
    # Packaging weight per unit pack (kg)
    pack_weight_kg = (laminate_props["areal_mass_g_m2"] * surface_area_m2) / 1000.0
    if laminate.format_type == "rigid_tub":
        pack_weight_kg = max(pack_weight_kg, 0.028)  # typical 28g rigid rPET clamshell

    # Weighted LCA factor across layers by mass fraction
    total_areal = max(laminate_props["areal_mass_g_m2"], 1e-4)
    embodied_factor = 0.0
    for layer in layers:
        mass_frac = (layer.thickness_um * layer.density_g_cm3) / total_areal
        factor = layer.lca_recycled_kg_co2e_kg if (layer.recycled_fg_rpet and layer.lca_recycled_kg_co2e_kg) else layer.lca_virgin_kg_co2e_kg
        embodied_factor += mass_frac * factor

    embodied_pack_co2e_kg = pack_weight_kg * embodied_factor

    # Estimate food waste avoided vs baseline postharvest loss
    baseline_loss_frac = commodity.postharvest_loss_pct_india / 100.0
    shelf_ratio = min(1.3, predicted_shelf_life_days / max(desired_shelf_life_days, 1))
    if shelf_ratio >= 1.0:
        # Achieves target shelf life -> captures 65% of baseline packaging-preventable loss
        effective_loss_frac = baseline_loss_frac * 0.35
    else:
        # Premature spoilage penalty (analogous to low-barrier bio-film failing ambient storage)
        shortfall = 1.0 - shelf_ratio
        effective_loss_frac = min(0.40, baseline_loss_frac + shortfall * 0.15)

    net_spoilage_delta_frac = effective_loss_frac - baseline_loss_frac  # negative means waste reduced
    spoilage_carbon_delta_kg = net_spoilage_delta_frac * pack_mass_kg * commodity.food_carbon_intensity_kg_co2e_per_kg

    # End-of-life EPR adjustment (kg CO2e/pack proxy)
    eol_penalty_factor = {"Category I": 0.05, "Category II": 0.12, "Category III": 0.45, "Category IV": 0.15}.get(
        laminate.cpcb_epr_category, 0.8
    )
    eol_co2e_kg = pack_weight_kg * eol_penalty_factor

    net_system_carbon_kg = embodied_pack_co2e_kg + eol_co2e_kg + spoilage_carbon_delta_kg

    # Normalized 0-100 sustainability/EPR score (higher is better)
    base_epr = 100.0 - EPR_PENALTY_MAP.get(laminate.cpcb_epr_category, 50.0)
    # Penalize heavily if inadequate barrier causes net food waste increase
    waste_adjustment = -net_spoilage_delta_frac * 180.0
    sustainability_score = max(0.0, min(100.0, base_epr + waste_adjustment - embodied_pack_co2e_kg * 35.0))

    return {
        "pack_weight_g": round(pack_weight_kg * 1000.0, 2),
        "embodied_pack_co2e_g": round(embodied_pack_co2e_kg * 1000.0, 2),
        "avoided_or_added_food_loss_co2e_g": round(spoilage_carbon_delta_kg * 1000.0, 2),
        "net_system_carbon_co2e_g": round(net_system_carbon_kg * 1000.0, 2),
        "expected_spoilage_pct": round(effective_loss_frac * 100.0, 2),
        "epr_sustainability_score": round(sustainability_score, 1),
        "lca_calibration_note": "Modular EU PEF / Carbonfact baseline; regional Indian converter LCA factors calibrated per milestone roadmap.",
    }
