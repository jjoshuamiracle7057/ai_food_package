"""Indian FSSAI (Packaging) Regulations 2018 (Version-V, Apr 2025) and CPCB EPR Compliance Engine."""
from typing import Any, Dict, List


def evaluate_regulatory_compliance(
    commodity: Any,
    laminate: Any,
    layers: List[Any],
    laminate_props: Dict[str, Any],
    food_ph: float,
    food_fat_pct: float,
    storage_mode: str,
    include_fg_rpet: bool = True,
) -> Dict[str, Any]:
    """Run hard deterministic pre-filter and generate FSSAI IS 9845 + CPCB EPR audit metadata."""
    hard_blocks: List[str] = []
    warnings: List[str] = []
    audit_checks: List[str] = []

    inner_layer = layers[-1]
    outer_layer = layers[0]
    layer_codes = [l.code for l in layers]

    # 1. Hard prohibition on non-food recycled paper / newspaper ink contact
    if any(l.code == "RECYCLED_INK_PAPER" for l in layers) or laminate.cpcb_epr_category == "Non-Compliant":
        hard_blocks.append(
            "BLOCKED (FSSAI 2018): Recycled non-food-grade paper / newspaper ink residues are strictly prohibited for food contact."
        )

    # 2. Acidic food (pH < 4.5) unlacquered Al foil contact block
    if food_ph < 4.5 and not inner_layer.acid_contact_safe:
        hard_blocks.append(
            f"BLOCKED (FSSAI IS 9845): Product pH ({food_ph:.1f}) < 4.5 triggers acid corrosion & aluminum migration; unlacquered Al foil inner contact is prohibited."
        )

    # 3. FG rPET toggle / March 28, 2025 revision
    if any(l.recycled_fg_rpet for l in layers):
        if include_fg_rpet:
            audit_checks.append(
                "FG rPET permitted under March 28, 2025 FSSAI revision; verify FSSAI-approved decontamination process certificate."
            )
        else:
            hard_blocks.append("FG rPET excluded by user preference.")

    # 4. Thermal process compatibility (retort 121C, hot-fill, frozen sub-zero)
    if commodity.thermal_process == "retort_121c" and laminate_props["max_service_temp_c"] < 121.0:
        hard_blocks.append(
            f"BLOCKED (Thermal Process): Retort sterilization (121 C) exceeds max service temp ({laminate_props['max_service_temp_c']} C)."
        )
    elif commodity.thermal_process == "hot_fill" and laminate_props["max_service_temp_c"] < 85.0:
        hard_blocks.append(
            f"BLOCKED (Thermal Process): Hot-fill processing (>85 C) exceeds film heat deflection ({laminate_props['max_service_temp_c']} C)."
        )

    if storage_mode == "frozen" and laminate_props["min_service_temp_c"] > -18.0:
        hard_blocks.append(
            f"BLOCKED (Frozen Storage): Structure risks brittle cracking at -18 C (min rated {laminate_props['min_service_temp_c']} C); select LLDPE or copolymer PP."
        )

    # 5. Heat sealability check for flexible pouches
    if laminate.format_type in ("flexible_pouch", "retort_pouch") and not laminate_props["heat_sealable"]:
        hard_blocks.append(
            f"BLOCKED (Form-Fill-Seal): Inner web ({inner_layer.name}) cannot heat-seal reliably on VFFS/HFFS lines."
        )

    # 6. IS 9845:1998 Food Simulant Mapping
    simulants: List[str] = []
    if food_fat_pct >= 5.0:
        simulants.append("n-Heptane / Olive Oil (Fatty Food Simulant, 2h elevated or 40 C / 10 days)")
    if food_ph < 4.5:
        simulants.append("3% Acetic Acid (Acidic Food Simulant, 40 C / 10 days)")
    if commodity.alcohol_percent > 0:
        simulants.append("15% Ethanol (Alcoholic Simulant)")
    if not simulants or commodity.initial_aw >= 0.85:
        simulants.append("Distilled Water (Aqueous Simulant, 40 C / 10 days)")

    # 7. Specific Migration Limits & Polymer Standards
    standards = sorted({l.is_food_grade_standard for l in layers})
    is_14534 = inner_layer.is_14534_code if len(layers) == 1 else f"Multilayer ({' / '.join(l.is_14534_code.split()[1] if len(l.is_14534_code.split())>1 else l.is_14534_code for l in layers)})"

    audit_checks.extend([
        f"IS 9845:1998 OML <= 60 mg/kg (10 mg/dm2) using: {', '.join(simulants)}.",
        "SML verification: Ba <= 1.0, Co <= 0.05, Cu <= 5.0, Fe <= 48.0, Sb <= 0.04, Pb <= 1.0, BPA <= 0.6 mg/kg.",
        f"Applicable BIS Polymer Standards: {', '.join(standards)}.",
        "Confirm reverse-printed outer inks do not contact food; IS 14534 code is for recycling ID, not food-contact certification.",
    ])

    if any("PET" in c for c in layer_codes):
        warnings.append("Draft FSSAI PFAS/BPA & Antimony (Sb <= 0.04 mg/kg) tightening flagged for supplier CoA check.")

    if laminate.cpcb_epr_category == "Category IV":
        warnings.append("Category IV Compostable: requires IS 17088 certificate, CPCB SOP verification, and matte texture labeling.")
    elif laminate.cpcb_epr_category == "Category III":
        warnings.append("Category III MLP: verify whether recyclable Category II mono-material (BOPP/MBOPP/CPP or MDOPE/EVOH) meets barrier targets.")

    if laminate.format_type == "breathable_bag" and laminate_props["total_thickness_um"] < 120.0:
        audit_checks.append(
            f"CPCB PWM Note: Primary product packaging ({laminate_props['total_thickness_um']} um) is distinct from retail carry bags (<120 um carry bags banned since Dec 2022)."
        )

    return {
        "is_compliant": len(hard_blocks) == 0,
        "hard_blocks": hard_blocks,
        "warnings": warnings,
        "cpcb_epr_category": laminate.cpcb_epr_category,
        "is_14534_code": is_14534,
        "fssai_simulants": simulants,
        "bis_standards": standards,
        "audit_checklist": audit_checks,
        "datasheet_verification_notice": "Verify laboratory OTR/WVTR and IS 9845 batch migration certificate against the converter's resin batch datasheet.",
    }
