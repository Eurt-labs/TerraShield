"""Catalog of researched public datasets for TerraShield mining & forest ML workstreams.

All entries are metadata records derived from docs/TerraShield_Master_Coding_Agent_Prompt.md
(checked 2026-12-30). None of these external archives are bundled or downloaded in this repo.
Historical mine footprints are NEVER legal concession/lease boundaries.
"""

from __future__ import annotations

from dataclasses import asdict, dataclass
from typing import Any


@dataclass(frozen=True)
class ResearchedDataset:
    dataset_id: str
    title: str
    role: str  # ground_truth_labels | historical_context | weak_supervision | satellite_imagery | future_research
    url: str
    reported_license: str
    spatial_resolution: str
    temporal_scope: str
    raw_imagery_bundled: bool
    is_legal_boundary: bool
    suitable_as_independent_holdout: bool
    downloaded: bool
    caveat: str


RESEARCHED_DATASETS: tuple[ResearchedDataset, ...] = (
    ResearchedDataset(
        dataset_id="JASANSKY-2024",
        title="Global ML-ready dataset for mining areas in satellite images (Jasansky et al., 2024)",
        role="ground_truth_labels",
        url="https://zenodo.org/records/14195737",
        reported_license="CC BY-SA 4.0 (verify before bundling/redistribution)",
        spatial_resolution="Sentinel-2 scale (10 m / 20 m)",
        temporal_scope="1,210 validated sites; match scene dates to annotation period",
        raw_imagery_bundled=False,
        is_legal_boundary=False,
        suitable_as_independent_holdout=True,
        downloaded=False,
        caveat=(
            "Label archive (~35.6 MB reported) omits raw Sentinel-2 imagery; download matched "
            "scenes separately. Reserve a geographically independent Indian holdout."
        ),
    ),
    ResearchedDataset(
        dataset_id="MAUS-2022",
        title="Global mining polygons v2 (Maus et al., 2022)",
        role="historical_context",
        url="https://doi.org/10.1594/PANGAEA.942325",
        reported_license="CC BY-SA 4.0 (verify share-alike obligations)",
        spatial_resolution="Sentinel-2 2019 baseline",
        temporal_scope="44,929 polygons (2019 historical snapshot)",
        raw_imagery_bundled=False,
        is_legal_boundary=False,
        suitable_as_independent_holdout=False,
        downloaded=False,
        caveat=(
            "Incomplete global historical inventory; NOT a legal lease/concession boundary "
            "and must NOT be treated as current ground truth without time-aligned review."
        ),
    ),
    ResearchedDataset(
        dataset_id="TANG-2023",
        title="Alternate global mining polygons (Tang et al.)",
        role="historical_context",
        url="https://doi.org/10.5281/zenodo.6806817",
        reported_license="Verify exact Zenodo terms before download",
        spatial_resolution="Satellite-scale polygons",
        temporal_scope="Historical snapshot (verify dates)",
        raw_imagery_bundled=False,
        is_legal_boundary=False,
        suitable_as_independent_holdout=False,
        downloaded=False,
        caveat="Check scope, overlap with Jasansky/Maus to avoid leakage, and license terms.",
    ),
    ResearchedDataset(
        dataset_id="HANSEN-GFC-2025",
        title="Hansen Global Forest Change 2025 v1.13",
        role="historical_context",
        url="https://storage.googleapis.com/earthenginepartners-hansen/GFC-2025-v1.13/download.html",
        reported_license="CC BY 4.0 (verify access conditions)",
        spatial_resolution="30 m (Landsat-scale)",
        temporal_scope="Tree cover 2000 + annual loss through 2025",
        raw_imagery_bundled=False,
        is_legal_boundary=False,
        suitable_as_independent_holdout=False,
        downloaded=False,
        caveat="Tree-cover loss is not automatically deforestation or illegal clearing; align year/CRS.",
    ),
    ResearchedDataset(
        dataset_id="DYNAMIC-WORLD-V1",
        title="Dynamic World V1 10 m Land-Cover Probabilities (Brown et al., 2022)",
        role="weak_supervision",
        url="https://developers.google.com/earth-engine/datasets/catalog/GOOGLE_DYNAMICWORLD_V1",
        reported_license="Verify current Earth Engine / CC terms",
        spatial_resolution="10 m",
        temporal_scope="Near-real-time model-derived probabilities",
        raw_imagery_bundled=False,
        is_legal_boundary=False,
        suitable_as_independent_holdout=False,
        downloaded=False,
        caveat="Model-derived weak supervision ONLY — never use as independent test ground truth.",
    ),
    ResearchedDataset(
        dataset_id="ESA-WORLDCOVER-2021",
        title="ESA WorldCover v200 (2021 static baseline)",
        role="historical_context",
        url="https://developers.google.com/earth-engine/datasets/catalog/ESA_WorldCover_v200",
        reported_license="Verify current ESA WorldCover terms",
        spatial_resolution="10 m",
        temporal_scope="Static 2021 baseline",
        raw_imagery_bundled=False,
        is_legal_boundary=False,
        suitable_as_independent_holdout=False,
        downloaded=False,
        caveat="Static 2021 map; align temporally before evaluating later forest disturbance.",
    ),
    ResearchedDataset(
        dataset_id="UKRAINE-FOREST-CD",
        title="Ukrainian forest change Sentinel-2 dataset & UNet-Diff code (Isaienkov et al., 2020)",
        role="future_research",
        url="https://github.com/QuantuMobileSoftware/forest_change_detection",
        reported_license="Verify repo/dataset/weights licenses separately",
        spatial_resolution="Sentinel-2 multispectral",
        temporal_scope="Annotated Ukraine forest loss",
        raw_imagery_bundled=False,
        is_legal_boundary=False,
        suitable_as_independent_holdout=False,
        downloaded=False,
        caveat="Ukraine-to-India domain transfer is unvalidated; reference architecture only.",
    ),
    ResearchedDataset(
        dataset_id="S2-L2A-EARTHSEARCH",
        title="Sentinel-2 L2A Harmonized Surface Reflectance COGs (Element 84 Earth Search)",
        role="satellite_imagery",
        url="https://earth-search.aws.element84.com/v1",
        reported_license="Copernicus Sentinel Data Terms (open public access)",
        spatial_resolution="10 m (B02/B03/B04/B08), 20 m (B11/B12/SCL)",
        temporal_scope="Archive; nominal ~5-day revisit (cloud dependent)",
        raw_imagery_bundled=False,
        is_legal_boundary=False,
        suitable_as_independent_holdout=False,
        downloaded=False,
        caveat="Read scale/offset/nodata from STAC raster:bands; never blindly divide DN by 10000.",
    ),
)


def list_researched_datasets() -> list[dict[str, Any]]:
    return [asdict(d) for d in RESEARCHED_DATASETS]


def get_dataset(dataset_id: str) -> ResearchedDataset | None:
    for d in RESEARCHED_DATASETS:
        if d.dataset_id == dataset_id:
            return d
    return None
