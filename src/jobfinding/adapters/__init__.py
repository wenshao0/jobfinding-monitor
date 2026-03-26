"""Source adapters."""

from jobfinding.adapters.greenhouse import GreenhouseBoardAdapter
from jobfinding.adapters.lever import LeverBoardAdapter
from jobfinding.adapters.local_json import LocalJsonOpportunityAdapter

__all__ = [
    "GreenhouseBoardAdapter",
    "LeverBoardAdapter",
    "LocalJsonOpportunityAdapter",
]
