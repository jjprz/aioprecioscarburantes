# aioprecioscarburantes

Async Python client for Spanish fuel prices, from the API behind the
[Geoportal Gasolineras](https://geoportalgasolineras.es) website. No API key
needed. That API is undocumented and may change without notice.

```python
import asyncio
from aioprecioscarburantes import FuelType, PreciosCarburantes


async def main() -> None:
    async with PreciosCarburantes() as client:
        # Stations of La Roda de Andalucía (Sevilla) selling diesel, with its price
        for station in await client.get_stations("41", "6139", FuelType.DIESEL_A):
            print(station.brand, station.prices[FuelType.DIESEL_A])
        # All prices of one station
        station = await client.get_station_by_id("6440")
        print(station.brand, station.prices)


asyncio.run(main())
```

Methods:

- `get_provinces()` and `get_municipalities(province_id)`.
- `get_stations(province_id, municipality_id=None, fuel=None)`: the stations of
  a province or municipality. With a fuel, only those selling it, each with its
  price; without one, the stations have no prices.
- `get_prices_nearby(latitude, longitude, radius, fuel)`: the price of a fuel
  at the stations selling to the public within `radius` km, nearest first.
  Brands and addresses are not included.
- `get_station_by_id(station_id)`: a station and all its prices. It has no
  municipality or province ids.

Stations that only sell to members or fleets (e.g. agricultural cooperatives)
are included, with `sale_type` set to `SaleType.RESTRICTED`.

Pass an existing `aiohttp.ClientSession` to share it. A request that fails to
connect, or gets a 5xx answer, is retried once after 2 seconds.

### Opening hours

`parse_schedule(station.schedule)` understands the published opening hours
("L-D: 24H", "L-S: 07:00-22:00; D: 08:00-14:00", "L-V: 07:00-14:00 y 16:00-21:00"…)
and returns a `Schedule` with `is_open(datetime)`; `next_change(schedule, datetime)`
gives the next opening or closing. Unknown or ambiguous formats return `None`.
