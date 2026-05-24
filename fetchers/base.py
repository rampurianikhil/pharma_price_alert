from abc import ABC, abstractmethod
from dataclasses import dataclass, field
from datetime import datetime
from typing import List


@dataclass
class PriceRecord:
    source: str
    symbol: str
    name: str
    price: float
    unit: str = "USD"
    recorded_at: str = field(default_factory=lambda: datetime.utcnow().isoformat())


class BaseFetcher(ABC):
    source_name: str = "base"

    @abstractmethod
    def fetch(self) -> List[PriceRecord]:
        pass

    def safe_fetch(self) -> List[PriceRecord]:
        try:
            return self.fetch()
        except Exception as exc:
            print(f"  [{self.source_name}] Fetch error: {exc}")
            return []
