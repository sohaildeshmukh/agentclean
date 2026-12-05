"""Provider-neutral annotation interface. Real network adapters are a later stage."""
from typing import Protocol
from backend.core.models import Annotation, ColumnEvidence, Usage


class AnnotationProvider(Protocol):
    def annotate(self, evidence: ColumnEvidence) -> Annotation:
        """Return a validated classification, not executable code."""
        ...

    def usage(self) -> Usage:
        """Return actual provider usage, with zero API usage for mock execution."""
        ...
