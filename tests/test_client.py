"""Tests for aioprecioscarburantes."""

import json
from collections.abc import Awaitable, Callable
from pathlib import Path
from typing import Any

import pytest
from aiohttp import web
from aiohttp.test_utils import TestServer

from aioprecioscarburantes import (
    FuelType,
    PreciosCarburantes,
    PreciosCarburantesConnectionError,
    PreciosCarburantesError,
    PreciosCarburantesNotFoundError,
    SaleType,
)

FIXTURES = Path(__file__).parent / "fixtures"
ServerFactory = Callable[[web.Application], Awaitable[TestServer]]
Reply = Callable[[web.Request], Awaitable[web.Response]]


def load(name: str) -> Any:
    """Load a fixture."""
    return json.loads((FIXTURES / name).read_text(encoding="utf-8"))


async def make_client(
    aiohttp_server: ServerFactory,
    routes: dict[str, Reply | Callable[[], web.Response]],
) -> PreciosCarburantes:
    """Start a fake Geoportal answering the given paths (GET and POST)."""
    app = web.Application()
    for path, reply in routes.items():

        async def handler(request: web.Request, reply: Any = reply) -> web.Response:
            if getattr(reply, "takes_request", False):
                response: web.Response = await reply(request)
            else:
                response = reply()
            return response

        app.router.add_route("*", f"/{path}", handler)
    server = await aiohttp_server(app)
    return PreciosCarburantes(
        base_url=str(server.make_url("")), request_timeout=1, retry_delay=0
    )


def json_reply(name: str) -> Callable[[], web.Response]:
    """Reply with a fixture."""
    return lambda: web.json_response(load(name))


def with_request(func: Reply) -> Reply:
    """Mark a reply that needs the request."""
    func.takes_request = True  # type: ignore[attr-defined]
    return func


async def test_provinces(aiohttp_server: ServerFactory) -> None:
    """Provinces are parsed."""
    client = await make_client(
        aiohttp_server, {"getProvincias": json_reply("geoportal_provincias.json")}
    )
    async with client:
        provinces = await client.get_provinces()
    assert provinces[0].id == "02"
    assert provinces[0].name == "ALBACETE"


async def test_municipalities(aiohttp_server: ServerFactory) -> None:
    """Municipalities are asked by province in a form, and keep its id."""
    sent: dict[str, Any] = {}

    @with_request
    async def reply(request: web.Request) -> web.Response:
        sent.update(await request.post())
        return web.json_response(load("geoportal_municipios.json"))

    client = await make_client(aiohttp_server, {"getMunicipios": reply})
    async with client:
        municipalities = await client.get_municipalities("41")
    assert sent == {"idProvincia": "41"}
    roda = next(m for m in municipalities if m.id == "6139")
    assert roda.name == "Roda de Andalucía (La)"
    assert roda.province_id == "41"


async def test_stations_with_fuel(aiohttp_server: ServerFactory) -> None:
    """A search by fuel gives each station its price and sale type."""
    sent: dict[str, Any] = {}

    @with_request
    async def reply(request: web.Request) -> web.Response:
        sent.update(await request.json())
        return web.json_response(load("geoportal_busqueda_producto.json"))

    client = await make_client(aiohttp_server, {"busquedaEstaciones": reply})
    async with client:
        stations = await client.get_stations("41", "6139", FuelType.DIESEL_A)
    assert sent["idProvincia"] == "41"
    assert sent["idMunicipio"] == "6139"
    assert sent["idProducto"] == 4
    assert sent["tipoEstacion"] == "EESS"
    by_id = {station.id: station for station in stations}
    assert by_id["6440"].prices == {FuelType.DIESEL_A: pytest.approx(1.885)}
    assert by_id["6440"].sale_type is SaleType.PUBLIC
    assert by_id["9683"].sale_type is SaleType.RESTRICTED
    assert by_id["6440"].municipality_id == "6139"
    assert by_id["6440"].province_id == "41"
    assert by_id["6440"].latitude == pytest.approx(37.19775)
    assert by_id["6440"].locality == "RODA DE ANDALUCIA (LA)"


async def test_stations_without_fuel(aiohttp_server: ServerFactory) -> None:
    """A search without a fuel gives stations without prices."""
    sent: dict[str, Any] = {}

    @with_request
    async def reply(request: web.Request) -> web.Response:
        sent.update(await request.json())
        return web.json_response(load("geoportal_busqueda.json"))

    client = await make_client(aiohttp_server, {"busquedaEstaciones": reply})
    async with client:
        stations = await client.get_stations("41")
    assert sent["idMunicipio"] is None
    assert sent["idProducto"] is None
    assert len(stations) == 3
    assert all(station.prices == {} for station in stations)
    assert all(station.municipality_id is None for station in stations)


async def test_prices_nearby(aiohttp_server: ServerFactory) -> None:
    """Prices near a point: public stations within the radius, nearest first."""
    sent: dict[str, Any] = {}

    @with_request
    async def reply(request: web.Request) -> web.Response:
        sent.update(await request.json())
        return web.json_response(load("geoportal_mapa.json"))

    client = await make_client(aiohttp_server, {"busquedaEstacionesMapa": reply})
    async with client:
        # Repsol of La Roda de Andalucía
        prices = await client.get_prices_nearby(
            37.214444, -4.777056, 5, FuelType.DIESEL_A
        )
    assert sent["idProducto"] == 4
    assert sent["tipoVenta"] == "P"
    assert sent["y0"] < 37.214444 < sent["y1"]
    assert sent["x0"] < -4.777056 < sent["x1"]
    assert [price.station_id for price in prices] == ["7370", "6440"]
    assert prices[0].distance == 0
    assert prices[0].price == pytest.approx(1.705)
    assert prices[1].distance == pytest.approx(2.54, abs=0.01)


async def test_station_by_id(aiohttp_server: ServerFactory) -> None:
    """A station page gives all its prices; an empty page is not found."""
    client = await make_client(
        aiohttp_server,
        {
            "9683/busquedaEstacionPrecio": json_reply("geoportal_estacion.json"),
            "1/busquedaEstacionPrecio": lambda: web.Response(text=""),
        },
    )
    async with client:
        station = await client.get_station_by_id("9683")
        assert station.brand == "COOPERATIVA"
        assert station.sale_type is SaleType.RESTRICTED
        assert station.municipality_id is None
        assert station.latitude == pytest.approx(37.195583)
        assert station.prices == {
            FuelType.DIESEL_A: pytest.approx(1.802),
            FuelType.DIESEL_B: pytest.approx(1.477),
        }
        with pytest.raises(PreciosCarburantesNotFoundError):
            await client.get_station_by_id("1")


@pytest.mark.parametrize(
    "reply",
    [
        lambda: web.Response(status=500),
        lambda: web.Response(text="no json"),
    ],
)
async def test_connection_errors(
    aiohttp_server: ServerFactory, reply: Callable[[], web.Response]
) -> None:
    """HTTP errors and bad JSON become connection errors."""
    client = await make_client(aiohttp_server, {"getProvincias": reply})
    async with client:
        with pytest.raises(PreciosCarburantesConnectionError):
            await client.get_provinces()


async def test_unreachable() -> None:
    """An unreachable host is a connection error."""
    async with PreciosCarburantes(
        base_url="http://127.0.0.1:9", retry_delay=0
    ) as client:
        with pytest.raises(PreciosCarburantesConnectionError):
            await client.get_provinces()


@pytest.mark.parametrize(
    ("path", "payload", "call"),
    [
        ("getProvincias", [{"nombre": "X"}], "get_provinces"),
        ("getMunicipios", [{"id": 1}], "get_municipalities"),
        ("busquedaEstaciones", {"bbox": {}}, "get_stations"),
        ("busquedaEstacionesMapa", {"estaciones": {}}, "get_prices_nearby"),
    ],
)
async def test_unexpected_format(
    aiohttp_server: ServerFactory, path: str, payload: Any, call: str
) -> None:
    """A changed response format is an API error, not a crash."""
    client = await make_client(
        aiohttp_server, {path: lambda: web.json_response(payload)}
    )
    async with client:
        method = getattr(client, call)
        args: tuple[Any, ...] = {
            "get_provinces": (),
            "get_prices_nearby": (37.2, -4.8, 5, FuelType.DIESEL_A),
        }.get(call, ("41",))
        with pytest.raises(PreciosCarburantesError):
            await method(*args)


async def test_retry_once(aiohttp_server: ServerFactory) -> None:
    """A single dropped request is retried; a second failure is raised."""
    calls = 0

    def flaky() -> web.Response:
        nonlocal calls
        calls += 1
        if calls == 1:
            return web.Response(status=503)
        return web.json_response(load("geoportal_provincias.json"))

    client = await make_client(aiohttp_server, {"getProvincias": flaky})
    async with client:
        assert len(await client.get_provinces()) == 3
        assert calls == 2

    client = await make_client(
        aiohttp_server, {"getProvincias": lambda: web.Response(status=503)}
    )
    async with client:
        with pytest.raises(PreciosCarburantesConnectionError):
            await client.get_provinces()


async def test_no_retry_on_client_error(aiohttp_server: ServerFactory) -> None:
    """A 4xx answer is not retried."""
    calls = 0

    def not_found() -> web.Response:
        nonlocal calls
        calls += 1
        return web.Response(status=404)

    client = await make_client(aiohttp_server, {"getProvincias": not_found})
    async with client:
        with pytest.raises(PreciosCarburantesConnectionError):
            await client.get_provinces()
    assert calls == 1


def test_connection_error_without_arguments() -> None:
    """The connection error can be raised without a message, like any exception."""
    err = PreciosCarburantesConnectionError()
    assert err.status is None
