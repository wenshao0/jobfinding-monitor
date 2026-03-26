from __future__ import annotations

import json

from jobfinding.adapters.base import OpportunityAdapter
from jobfinding.models import RawOpportunity


class LocalJsonOpportunityAdapter(OpportunityAdapter):
    def __init__(self, path: str) -> None:
        self.path = path

    def load(self) -> list[RawOpportunity]:
        with open(self.path, "r", encoding="utf-8") as handle:
            payload = json.load(handle)
        if not isinstance(payload, list):
            raise ValueError("Opportunity JSON must be a list of records.")
        return [RawOpportunity.from_dict(item) for item in payload]

