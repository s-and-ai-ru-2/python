"""Alternative Allergies implementation using eager modulo decomposition."""


class Allergies:
    """Decode an allergy score into precomputed collections on initialization."""

    _WEIGHTS_DESC = (
        ('cats', 128),
        ('pollen', 64),
        ('chocolate', 32),
        ('tomatoes', 16),
        ('strawberries', 8),
        ('shellfish', 4),
        ('peanuts', 2),
        ('eggs', 1),
    )

    def __init__(self, score):
        remaining = score % 256
        matched = []
        for allergen, weight in self._WEIGHTS_DESC:
            if remaining >= weight:
                matched.append(allergen)
                remaining -= weight
        self._active_list = list(reversed(matched))
        self._active_set = frozenset(self._active_list)

    def allergic_to(self, item):
        return item in self._active_set

    @property
    def lst(self):
        return list(self._active_list)
