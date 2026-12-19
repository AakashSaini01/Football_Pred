"""The one interface every data provider implements.

Switching to a paid API later means writing one new adapter and changing config.
Adapters are written in Phase 4. If a provider has no value, return None:
the app shows "Not available" and never invents data.
"""
from abc import ABC, abstractmethod
from dataclasses import dataclass
from datetime import date, datetime


class ProviderError(Exception):
    """Provider returned an error or unreadable data."""


class QuotaExceeded(ProviderError):
    """Daily or per-minute request quota used up."""


@dataclass
class ProviderMatch:
    external_id: str
    competition: str | None
    home_team: str | None
    away_team: str | None
    kickoff_at: datetime | None
    status: str | None          # scheduled / live / finished / postponed / cancelled
    minute: int | None
    home_score: int | None
    away_score: int | None


@dataclass
class ProviderEvent:
    minute: int | None
    extra_minute: int | None
    type: str                   # goal, yellow_card, red_card, substitution, ...
    team: str | None
    player: str | None
    related_player: str | None


class Provider(ABC):
    name: str

    @abstractmethod
    def fixtures_by_date(self, day: date) -> list[ProviderMatch]: ...

    @abstractmethod
    def live_matches(self) -> list[ProviderMatch]: ...

    @abstractmethod
    def match_events(self, external_match_id: str) -> list[ProviderEvent]: ...
