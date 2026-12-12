"""Check the real services still answer as the library expects.

Run daily by the "Smoke test" workflow. Fails if the data cannot be read. Prints
a warning annotation, without failing, when the Ministry's service is down (HTTP
5xx), so an outage on their side doesn't fail the run every day; the Geoportal
check still has to pass. Also warns if the Ministry's server needed the legacy
cipher.
"""

import asyncio
import contextlib
import ssl

import aiohttp

from aioprecioscarburantes import (
    FuelType,
    PreciosCarburantes,
    PreciosCarburantesConnectionError,
)
from aioprecioscarburantes.client import BASE_URL

MUNICIPALITY_ID = "4469"  # Antequera, about 20 stations
STATION_ID = "9683"  # A cooperative with restricted sales, only on the Geoportal


async def default_cipher_works() -> bool:
    """Return if the Ministry's server accepts Python's default context."""
    host = BASE_URL.split("/")[2]
    try:
        _, writer = await asyncio.open_connection(
            host, 443, ssl=ssl.create_default_context()
        )
    except (OSError, ssl.SSLError):
        return False
    writer.close()
    # The handshake worked; a slow close does not matter
    with contextlib.suppress(OSError, TimeoutError):
        await asyncio.wait_for(writer.wait_closed(), 5)
    return True


async def check_ministry(client: PreciosCarburantes) -> str | None:
    """Fetch provinces, municipalities and stations from the Ministry's service.

    Returns a summary, or None when the service is down (HTTP 5xx).
    """
    try:
        provinces = await client.get_provinces()
    except PreciosCarburantesConnectionError as err:
        if err.status is not None and err.status >= 500:
            print(
                f"::warning::The Ministry's service is down (HTTP {err.status}); "
                "skipped its checks"
            )
            return None
        raise
    assert len(provinces) >= 50, f"only {len(provinces)} provinces"
    municipalities = await client.get_municipalities("29")
    assert municipalities, "no municipalities in Málaga"
    result = await client.get_stations_by_municipality(MUNICIPALITY_ID)
    assert result.stations, "no stations in the municipality"
    prices = [station.prices for station in result.stations]
    assert any(FuelType.DIESEL_A in p for p in prices), "no diesel prices"
    return (
        f"{len(provinces)} provinces, {len(result.stations)} stations, "
        f"updated {result.updated_at:%Y-%m-%d %H:%M}"
    )


async def main() -> None:
    """Check the Ministry's service and a station by code on the Geoportal."""
    async with aiohttp.ClientSession() as session:
        client = PreciosCarburantes(session=session)
        ministry = await check_ministry(client)
        station = await client.get_station_by_id(STATION_ID)
        assert station.prices, "the station by code has no prices"
    print(
        f"OK: {ministry or 'Ministry skipped'}, station {STATION_ID} on the Geoportal"
    )
    if ministry is not None and not await default_cipher_works():
        print(
            "::warning::The Ministry's server rejects the default cipher; "
            "the legacy fallback was needed"
        )


asyncio.run(main())
