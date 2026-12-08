# =============================================================================
# schemas.py — схемы Pydantic для проверки входных данных API.
# =============================================================================
from typing import Any, Dict

from pydantic import BaseModel, Field


class StartWorkflowRequest(BaseModel):
    """Тело запроса POST /api/workflows/start."""
    workflow_name: str = Field(min_length=1, max_length=100)
    initial_data: Dict[str, Any] = Field(default_factory=dict)
