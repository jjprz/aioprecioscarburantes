"""Models for the Geoportal Gasolineras API."""

from __future__ import annotations

from dataclasses import dataclass, field
from enum import StrEnum
from typing import Any


class FuelType(StrEnum):
    """Fuel types, with their Spanish names."""

    ADBLUE = "Adblue"
    AMMONIA = "Amoniaco"
    BIODIESEL = "Biodiesel"
    BIOETHANOL = "Bioetanol"
    COMPRESSED_BIOGAS = "Biogas Natural Comprimido"
    LIQUEFIED_BIOGAS = "Biogas Natural Licuado"
    RENEWABLE_DIESEL = "Diésel Renovable"
    COMPRESSED_NATURAL_GAS = "Gas Natural Comprimido"
    LIQUEFIED_NATURAL_GAS = "Gas Natural Licuado"
    LPG = "Gases licuados del petróleo"
    DIESEL_A = "Gasoleo A"
    DIESEL_B = "Gasoleo B"
    DIESEL_PREMIUM = "Gasoleo Premium"
    GASOLINE_95_E10 = "Gasolina 95 E10"
    GASOLINE_95_E25 = "Gasolina 95 E25"
    GASOLINE_95_E5 = "Gasolina 95 E5"
    GASOLINE_95_E5_PREMIUM = "Gasolina 95 E5 Premium"
    GASOLINE_95_E85 = "Gasolina 95 E85"
    GASOLINE_98_E10 = "Gasolina 98 E10"
    GASOLINE_98_E5 = "Gasolina 98 E5"
    RENEWABLE_GASOLINE = "Gasolina Renovable"
    HYDROGEN = "Hidrogeno"
    METHANOL = "Metanol"


class SaleType(StrEnum):
    """Whether the station sells to the general public."""

    PUBLIC = "P"
    RESTRICTED = "R"


# Sale type codes of a station page and of a search result
GEOPORTAL_SALE_TYPES = {"C": SaleType.PUBLIC, "T": SaleType.RESTRICTED}
SEARCH_SALE_TYPES = {"P": SaleType.PUBLIC, "R": SaleType.RESTRICTED}

# Geoportal web price fields
GEOPORTAL_PRICE_FIELDS = {
    FuelType.ADBLUE: "precioAdb",
    FuelType.AMMONIA: "precioAmo",
    FuelType.BIODIESEL: "precioBiodiesel",
    FuelType.BIOETHANOL: "precioBioetanol",
    FuelType.COMPRESSED_BIOGAS: "precioBgnc",
    FuelType.LIQUEFIED_BIOGAS: "precioBgnl",
    FuelType.RENEWABLE_DIESEL: "precioDren",
    FuelType.COMPRESSED_NATURAL_GAS: "precioGasNatComp",
    FuelType.LIQUEFIED_NATURAL_GAS: "precioGasNatLicuado",
    FuelType.LPG: "precioGasesLicuados",
    FuelType.DIESEL_A: "precioGasoleoA",
    FuelType.DIESEL_B: "precioGasoleoB",
    FuelType.DIESEL_PREMIUM: "precioGasoleoPremium",
    FuelType.GASOLINE_95_E10: "precioGasolina95E10",
    FuelType.GASOLINE_95_E25: "precioGasolina95E25",
    FuelType.GASOLINE_95_E5: "precioGasolina95E5",
    FuelType.GASOLINE_95_E5_PREMIUM: "precioGasolina95E5Premium",
    FuelType.GASOLINE_95_E85: "precioGasolina95E85",
    FuelType.GASOLINE_98_E10: "precioGasolina98E10",
    FuelType.GASOLINE_98_E5: "precioGasolina98E5",
    FuelType.RENEWABLE_GASOLINE: "precioGren",
    FuelType.HYDROGEN: "precioHidrogeno",
    FuelType.METHANOL: "precioMet",
}


# Geoportal product ids, used to search the stations selling a fuel
GEOPORTAL_PRODUCT_IDS = {
    FuelType.ADBLUE: 26,
    FuelType.AMMONIA: 30,
    FuelType.BIODIESEL: 8,
    FuelType.BIOETHANOL: 16,
    FuelType.COMPRESSED_BIOGAS: 31,
    FuelType.LIQUEFIED_BIOGAS: 32,
    FuelType.RENEWABLE_DIESEL: 27,
    FuelType.COMPRESSED_NATURAL_GAS: 18,
    FuelType.LIQUEFIED_NATURAL_GAS: 19,
    FuelType.LPG: 17,
    FuelType.DIESEL_A: 4,
    FuelType.DIESEL_B: 6,
    FuelType.DIESEL_PREMIUM: 5,
    FuelType.GASOLINE_95_E10: 23,
    FuelType.GASOLINE_95_E25: 24,
    FuelType.GASOLINE_95_E5: 1,
    FuelType.GASOLINE_95_E5_PREMIUM: 20,
    FuelType.GASOLINE_95_E85: 25,
    FuelType.GASOLINE_98_E10: 21,
    FuelType.GASOLINE_98_E5: 3,
    FuelType.RENEWABLE_GASOLINE: 28,
    FuelType.HYDROGEN: 22,
    FuelType.METHANOL: 29,
}


def _float(value: Any) -> float | None:
    """Return a number, or None if empty."""
    if value is None or value == "":
        return None
    return float(value)


@dataclass(frozen=True, slots=True)
class Province:
    """A Spanish province."""

    id: str
    name: str

    @classmethod
    def from_geoportal(cls, data: dict[str, Any]) -> Province:
        """Create from a Geoportal item."""
        return cls(id=str(data["id"]), name=data["nombre"])


@dataclass(frozen=True, slots=True)
class Municipality:
    """A Spanish municipality."""

    id: str
    name: str
    province_id: str

    @classmethod
    def from_geoportal(cls, data: dict[str, Any], province_id: str) -> Municipality:
        """Create from a Geoportal item, which does not repeat the province."""
        return cls(
            id=str(data["id"]), name=data["desMunicipio"], province_id=province_id
        )


@dataclass(frozen=True, slots=True)
class Station:
    """A fuel station and its current prices in EUR per litre (or kg).

    Stations from a search only have the price of the fuel searched, if any.
    """

    id: str
    brand: str
    address: str
    locality: str
    municipality: str
    municipality_id: str | None
    province: str
    province_id: str | None
    postal_code: str
    schedule: str
    latitude: float | None
    longitude: float | None
    sale_type: SaleType
    prices: dict[FuelType, float] = field(default_factory=dict)

    @classmethod
    def from_geoportal(cls, data: dict[str, Any]) -> Station:
        """Create from a station page, which has no municipality/province ids."""
        prices = {
            fuel: float(data[key])
            for fuel, key in GEOPORTAL_PRICE_FIELDS.items()
            if data.get(key) is not None
        }
        latitude = data.get("coordenadaY")
        longitude = data.get("coordenadaX")
        return cls(
            id=str(data["eessId"]),
            brand=data.get("rotulo") or "",
            address=data.get("direccion") or "",
            locality=data.get("localidad") or "",
            municipality=data.get("municipio") or "",
            municipality_id=None,
            province=data.get("provincia") or "",
            province_id=None,
            postal_code=data.get("codPostal") or "",
            schedule=data.get("horario") or "",
            latitude=_float(latitude),
            longitude=_float(longitude),
            sale_type=GEOPORTAL_SALE_TYPES.get(
                data.get("tipoVenta") or "", SaleType.RESTRICTED
            ),
            prices=prices,
        )

    @classmethod
    def from_search(
        cls,
        data: dict[str, Any],
        *,
        province_id: str,
        municipality_id: str | None,
        fuel: FuelType | None,
    ) -> Station:
        """Create from a search result, with the price of the fuel searched."""
        station = data["estacion"]
        price = _float(data.get("precio"))
        return cls(
            id=str(station["id"]),
            brand=station.get("rotulo") or "",
            address=station.get("direccion") or "",
            locality=(station.get("localidad") or "").strip(),
            municipality=station.get("municipio") or "",
            municipality_id=municipality_id,
            province=station.get("provincia") or "",
            province_id=province_id,
            postal_code=station.get("codPostal") or "",
            schedule=station.get("horario") or "",
            latitude=_float(station.get("coordenadaY_dec")),
            longitude=_float(station.get("coordenadaX_dec")),
            sale_type=SEARCH_SALE_TYPES.get(
                station.get("tipoVenta") or "", SaleType.RESTRICTED
            ),
            prices={} if fuel is None or price is None else {fuel: price},
        )


@dataclass(frozen=True, slots=True)
class NearbyPrice:
    """The price of a fuel at a station near a point."""

    station_id: str
    price: float
    latitude: float
    longitude: float
    distance: float  # in kilometres
