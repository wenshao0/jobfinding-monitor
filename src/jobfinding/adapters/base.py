from __future__ import annotations

from abc import ABC, abstractmethod

from jobfinding.models import RawOpportunity


class OpportunityAdapter(ABC):
    @abstractmethod
    def load(self) -> list[RawOpportunity]:
        raise NotImplementedError

