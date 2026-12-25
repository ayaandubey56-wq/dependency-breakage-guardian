
from unittest.mock import AsyncMock, patch

import pytest
from app.services.package_metadata import MetadataFetchError

from app.services.breakage_analysis_service import (
    analyze_package_release_breakage,
    BreakageAnalysisError,
)


@pytest.mark.asyncio
async def test_analyze_package_release_breakage():

    current_metadata = {
        "info": {
            "name": "demo-package",
            "version": "1.0.0",
            "requires_python": ">=3.8",
            "requires_dist": [
                "requests>=2.20",
                "urllib3<3",
            ],
        }
    }

    target_metadata = {
        "info": {
            "name": "demo-package",
            "version": "2.0.0",
            "requires_python": ">=3.10",
            "requires_dist": [
                "requests>=2.25",
            ],
        }
    }

    with patch(
        "app.services.breakage_analysis_service.fetch_package_release_metadata",
        new=AsyncMock(
            side_effect=[current_metadata, target_metadata]
        ),
    ):

        result = await analyze_package_release_breakage(
            package_name="demo-package",
            current_version="1.0.0",
            target_version="2.0.0",
            python_version="3.9",
        )

    assert result["package"] == "demo-package"
    assert result["current_version"] == "1.0.0"
    assert result["target_version"] == "2.0.0"

    assert result["overall_risk"] == "high"
    assert result["finding_count"] == 4


@pytest.mark.asyncio
async def test_metadata_fetch_failure():

    with patch(
        "app.services.breakage_analysis_service.fetch_package_release_metadata",
        new=AsyncMock(
            side_effect=MetadataFetchError("Network error")
        ),
    ):

        with pytest.raises(BreakageAnalysisError):
            await analyze_package_release_breakage(
                package_name="demo-package",
                current_version="1.0.0",
                target_version="2.0.0",
                python_version="3.9",
            )