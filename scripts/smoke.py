"""Check the Geoportal still answers as the library expects.

Run daily by the "Smoke test" workflow. Fails if the data cannot be read.
"""

import asyncio

import aiohttp

from aioprecioscarburantes import FuelType, PreciosCarburantes

PROVINCE_ID = "29"  # Málaga
MUNICIPALITY_ID = "4469"  # Antequera, about 20 stations
STATION_ID = "9683"  # A cooperative with restricted sales


async def main() -> None:
    """Fetch provinces, municipalities, a search by fuel and a station."""
    async with aiohttp.ClientSession() as session:
        client = PreciosCarburantes(session=session)
        provinces = await client.get_provinces()
        assert len(provinces) >= 50, f"only {len(provinces)} provinces"
        municipalities = await client.get_municipalities(PROVINCE_ID)
        assert municipalities, "no municipalities in Málaga"
        stations = await client.get_stations(
            PROVINCE_ID, MUNICIPALITY_ID, FuelType.DIESEL_A
        )
        assert stations, "no stations selling diesel in the municipality"
        assert all(FuelType.DIESEL_A in s.prices for s in stations), "no prices"
        station = await client.get_station_by_id(STATION_ID)
        assert station.prices, "the station has no prices"
    print(
        f"OK: {len(provinces)} provinces, {len(stations)} stations selling diesel, "
        f"station {STATION_ID} with {len(station.prices)} prices"
    )


asyncio.run(main())
