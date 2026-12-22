"""Pydantic request and response schemas for PackWise AI."""
from typing import Any, Dict, List, Optional
from pydantic import BaseModel, Field


class RecommendationRequest(BaseModel):
    stakeholder_role: str = Field(
        default="msme_startup",
        description="farmers_fpo | msme_startup | converter | researcher_policy",
    )
    commodity_slug: str
    # Optional lab overrides (Two-tier parameter architecture)
    initial_moisture_db: Optional[float] = Field(default=None, ge=0.0, le=5.0)
    critical_moisture_db: Optional[float] = Field(default=None, ge=0.0, le=5.0)
    initial_aw: Optional[float] = Field(default=None, ge=0.01, le=0.99)
    critical_aw: Optional[float] = Field(default=None, ge=0.05, le=0.99)
    fat_percent: Optional[float] = Field(default=None, ge=0.0, le=100.0)
    ph: Optional[float] = Field(default=None, ge=1.0, le=14.0)
    respiration_rate_mg_co2_kg_h: Optional[float] = Field(default=None, ge=0.0, le=500.0)

    # Packaging & distribution inputs
    desired_shelf_life_days: int = Field(default=120, ge=1, le=1095)
    storage_mode: str = Field(default="ambient", description="ambient | chilled | frozen")
    storage_temp_c: Optional[float] = Field(default=None, ge=-30.0, le=55.0)
    external_rh_pct: Optional[float] = Field(default=None, ge=10.0, le=99.0)
    transport_stress: str = Field(default="moderate", description="low | moderate | high")
    pack_mass_kg: float = Field(default=0.5, gt=0.01, le=50.0)
    package_surface_area_m2: float = Field(default=0.08, gt=0.005, le=5.0)
    batch_volume_kg: float = Field(default=200.0, gt=1.0, le=500000.0)

    # MAP perforation preference
    perforation_diameter_um: float = Field(default=100.0, ge=30.0, le=1000.0)

    # Multi-objective Pareto weights
    weight_shelf_life: float = Field(default=0.40, ge=0.0, le=1.0)
    weight_cost: float = Field(default=0.35, ge=0.0, le=1.0)
    weight_sustainability: float = Field(default=0.25, ge=0.0, le=1.0)

    # Optional traceability metadata
    brand_epr_id: str = Field(default="CPCB-PIBO-MH-2025-00418")
    include_fg_rpet: bool = Field(default=True)
    prefer_biodegradable: bool = Field(default=False)


class LaminateCalcRequest(BaseModel):
    layer_codes: List[str] = Field(..., min_length=1, max_length=6)
    storage_temp_c: float = Field(default=35.0, ge=-30.0, le=55.0)
    external_rh_pct: float = Field(default=75.0, ge=10.0, le=99.0)
    surface_area_m2: float = Field(default=0.08, gt=0.005, le=5.0)
    food_ph: float = Field(default=6.5, ge=1.0, le=14.0)
    food_fat_pct: float = Field(default=10.0, ge=0.0, le=100.0)
    thermal_process: str = Field(default="none")


class FeedbackCreateRequest(BaseModel):
    commodity_slug: str
    structure_code: str
    defect_text: str = Field(..., min_length=4, max_length=1000)


class QrPayloadRequest(BaseModel):
    brand_epr_id: str
    commodity_name: str
    structure_code: str
    cpcb_category: str
    is_14534_code: str
    fssai_simulant: str
    storage_guidance: str
    disposal_instruction: str
    migration_cert_ref: str = "FSSAI-IS9845-2025-BATCH-01"
