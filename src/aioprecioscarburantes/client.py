"""Async client for Spanish fuel prices from the Geoportal Gasolineras website."""

from __future__ import annotations

import asyncio
import json
import math
from typing import TYPE_CHECKING, Any, Self

from aiohttp import ClientError, ClientResponseError, ClientSession, ClientTimeout

from .exceptions import (
    PreciosCarburantesConnectionError,
    PreciosCarburantesError,
    PreciosCarburantesNotFoundError,
)
from .models import (
    GEOPORTAL_PRODUCT_IDS,
    FuelType,
    Municipality,
    NearbyPrice,
    Province,
    Station,
)

if TYPE_CHECKING:
    from collections.abc import Callable
    from types import TracebackType

# Undocumented API of the geoportalgasolineras.es website, which may change
# without notice. It also lists stations with restricted sales.
GEOPORTAL_URL = "https://geoportalgasolineras.es/rest"

# Every field the website sends in a search; the API needs all of them
_SEARCH_FILTER: dict[str, Any] = {
    "tipoEstacion": "EESS",
    "idProvincia": None,
    "idMunicipio": None,
    "idProducto": None,
    "rotulo": "",
    "eessEconomicas": False,
    "conPlanesDescuento": False,
    "horarioInicial": "",
    "horarioFinal": "",
    "calle": "",
    "numero": "",
    "codPostal": "",
    "tipoVenta": None,
    "tipoServicio": None,
    "idOperador": None,
    "nombrePlan": "",
    "idTipoDestinatario": None,
    "x0": "",
    "y0": "",
    "x1": "",
    "y1": "",
}


def _distance(lat1: float, lon1: float, lat2: float, lon2: float) -> float:
    """Return the great-circle distance between two points, in km."""
    phi1, phi2 = math.radians(lat1), math.radians(lat2)
    a = (
        math.sin((phi2 - phi1) / 2) ** 2
        + math.cos(phi1) * math.cos(phi2) * math.sin(math.radians(lon2 - lon1) / 2) ** 2
    )
    return 2 * 6371.0088 * math.asin(math.sqrt(a))


def _parse[T](build: Callable[[], T]) -> T:
    """Build models, turning an unexpected response format into an API error."""
    try:
        return build()
    except (KeyError, TypeError, ValueError, AttributeError) as err:
        raise PreciosCarburantesError(
            f"Unexpected response from the Geoportal: {err!r}"
        ) from err


class PreciosCarburantes:
    """Client for the Geoportal Gasolineras website."""

    def __init__(
        self,
        session: ClientSession | None = None,
        *,
        request_timeout: float = 30,
        base_url: str = GEOPORTAL_URL,
        retries: int = 1,
        retry_delay: float = 2,
    ) -> None:
        """Initialize; pass a session to share it (as Home Assistant does)."""
        self._session = session
        self._base_url = base_url.rstrip("/")
        self._retries = retries
        self._retry_delay = retry_delay
        self._close_session = False
        self._timeout = ClientTimeout(total=request_timeout)

    async def _request(
        self, path: str, *, form: dict[str, str] | None = None, json_body: Any = None
    ) -> Any:
        """Request a path, retrying once after a connection error or a 5xx."""
        for attempt in range(self._retries + 1):
            try:
                return await self._request_once(path, form=form, json_body=json_body)
            except PreciosCarburantesConnectionError as err:
                if attempt == self._retries or (
                    err.status is not None and err.status < 500
                ):
                    raise
                await asyncio.sleep(self._retry_delay)
        raise AssertionError  # pragma: no cover

    async def _request_once(
        self, path: str, *, form: dict[str, str] | None, json_body: Any
    ) -> Any:
        """Request a path and return the decoded JSON (None if empty).

        GET without a body; POST with a form or a JSON body.
        """
        if self._session is None:
            self._session = ClientSession()
            self._close_session = True
        method = "GET" if form is None and json_body is None else "POST"
        try:
            async with self._session.request(
                method,
                f"{self._base_url}/{path}",
                timeout=self._timeout,
                headers={"Accept": "application/json"},
                data=form,
                json=json_body,
            ) as response:
                response.raise_for_status()
                text = await response.text()
                data = json.loads(text) if text.strip() else None
        except TimeoutError as err:
            raise PreciosCarburantesConnectionError(
                "Timeout while connecting to the Geoportal"
            ) from err
        except ClientResponseError as err:
            raise PreciosCarburantesConnectionError(
                f"Geoportal returned HTTP {err.status}", status=err.status
            ) from err
        except (ClientError, ValueError) as err:
            raise PreciosCarburantesConnectionError(
                "Error communicating with the Geoportal"
            ) from err
        return data

    async def get_provinces(self) -> list[Province]:
        """Return all provinces."""
        data = await self._request("getProvincias")
        return _parse(
            lambda: [Province.from_geoportal(item) for item in data["provincias"]]
        )

    async def get_municipalities(self, province_id: str) -> list[Municipality]:
        """Return the municipalities of a province."""
        data = await self._request("getMunicipios", form={"idProvincia": province_id})
        return _parse(
            lambda: [Municipality.from_geoportal(item, province_id) for item in data]
        )

    async def get_stations(
        self,
        province_id: str,
        municipality_id: str | None = None,
        fuel: FuelType | None = None,
    ) -> list[Station]:
        """Return the stations of a province or municipality.

        With a fuel, only the stations selling it, each with its price; without
        one, the stations have no prices (use get_station_by_id for those).
        """
        body = {
            **_SEARCH_FILTER,
            "idProvincia": province_id,
            "idMunicipio": municipality_id,
            "idProducto": None if fuel is None else GEOPORTAL_PRODUCT_IDS[fuel],
        }
        data = await self._request("busquedaEstaciones", json_body=body)
        return _parse(
            lambda: [
                Station.from_search(
                    item,
                    province_id=province_id,
                    municipality_id=municipality_id,
                    fuel=fuel,
                )
                for item in data["estaciones"]
            ]
        )

    async def get_prices_nearby(
        self, latitude: float, longitude: float, radius: float, fuel: FuelType
    ) -> list[NearbyPrice]:
        """Return the price of a fuel at the stations within a radius, in km.

        Only stations selling to the public; nearest first. Brands and addresses
        are not included: use get_station_by_id for the ones you need.
        """
        lat_delta = radius / 111.32
        lon_delta = radius / (111.32 * max(math.cos(math.radians(latitude)), 0.01))
        body = {
            **_SEARCH_FILTER,
            "idProducto": GEOPORTAL_PRODUCT_IDS[fuel],
            "tipoVenta": "P",
            "x0": longitude - lon_delta,
            "y0": latitude - lat_delta,
            "x1": longitude + lon_delta,
            "y1": latitude + lat_delta,
        }
        data = await self._request("busquedaEstacionesMapa", json_body=body)

        def build() -> list[NearbyPrice]:
            prices = []
            for item in data["estaciones"]["listaEstaciones"]:
                if item.get("precio") is None:
                    continue
                lat = float(item["coordenadaY_dec"])
                lon = float(item["coordenadaX_dec"])
                distance = _distance(latitude, longitude, lat, lon)
                if distance <= radius:
                    prices.append(
                        NearbyPrice(
                            station_id=str(item["id"]),
                            price=float(item["precio"]),
                            latitude=lat,
                            longitude=lon,
                            distance=round(distance, 2),
                        )
                    )
            return sorted(prices, key=lambda price: price.distance)

        return _parse(build)

    async def get_station_by_id(self, station_id: str) -> Station:
        """Return a station and all its prices, also one with restricted sales.

        The returned station has no municipality or province ids.
        """
        data = await self._request(f"{station_id}/busquedaEstacionPrecio")
        if not data or str(data.get("eessId")) != str(station_id):
            raise PreciosCarburantesNotFoundError(f"Station {station_id} not found")
        return _parse(lambda: Station.from_geoportal(data))

    async def close(self) -> None:
        """Close the session if it was created here."""
        if self._session is not None and self._close_session:
            await self._session.close()

    async def __aenter__(self) -> Self:
        """Enter the async context."""
        return self

    async def __aexit__(
        self,
        exc_type: type[BaseException] | None,
        exc: BaseException | None,
        tb: TracebackType | None,
    ) -> None:
        """Exit the async context."""
        await self.close()
