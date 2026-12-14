"""Async client for Spanish fuel prices from the Geoportal Gasolineras website."""

from .client import PreciosCarburantes
from .exceptions import (
    PreciosCarburantesConnectionError,
    PreciosCarburantesError,
    PreciosCarburantesNotFoundError,
)
from .models import FuelType, Municipality, Province, SaleType, Station
from .schedule import Schedule, next_change, parse_schedule

__all__ = [
    "FuelType",
    "Municipality",
    "PreciosCarburantes",
    "PreciosCarburantesConnectionError",
    "PreciosCarburantesError",
    "PreciosCarburantesNotFoundError",
    "Province",
    "SaleType",
    "Schedule",
    "Station",
    "next_change",
    "parse_schedule",
]
