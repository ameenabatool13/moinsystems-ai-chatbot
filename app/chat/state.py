from dataclasses import dataclass, field


@dataclass
class LeadState:
    state: str = "idle"
    collected_fields: set[str] = field(default_factory=set)

    def as_dict(self) -> dict:
        missing = [name for name in ("full_name", "email", "contact_number") if name not in self.collected_fields]
        return {
            "active": self.state in {"collecting", "ready"},
            "missing_fields": missing,
            "state": self.state,
        }
