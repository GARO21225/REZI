"""Types partagés par les modules."""
from decimal import Decimal
from typing import Annotated

from pydantic import PlainSerializer


def _nombre(v):
    if v is None:
        return None
    v = Decimal(v)
    return int(v) if v == v.to_integral_value() else float(v)


# Montant exact en base (NUMERIC) et en calcul (Decimal), envoyé en nombre JSON (pas en chaîne).
Montant = Annotated[Decimal, PlainSerializer(_nombre, when_used="json")]
