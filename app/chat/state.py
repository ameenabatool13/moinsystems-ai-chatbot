from dataclasses import dataclass, field


@dataclass
class LeadState:
    state: str = "idle"
    collected_fields: set[str] = field(default_factory=set)

    def as_dict(self) -> dict:
        missing = [name for name in ("full_name", "email", "contact_number") if name not in self.collected_fields]
        return {
            "active": self.state in {"collecting", "ready", "failed_retryable"},
            "missing_fields": missing,
            "state": self.state,
        }

    @classmethod
    def from_dict(cls, value: dict | None) -> "LeadState":
        value = value or {}
        return cls(
            state=value.get("state", "idle"),
            collected_fields=set(value.get("collected_fields", [])),
        )

    def to_dict(self) -> dict:
        return {
            "state": self.state,
            "collected_fields": sorted(self.collected_fields),
            **self.as_dict(),
        }
