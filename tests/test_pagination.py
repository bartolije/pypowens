"""A partial listing must never pass for a complete one, and stays on one origin."""

import httpx
import pytest

import pypowens.client as module
from pypowens import (
    PowensAPIError,
    PowensClient,
    PowensConfigError,
    PowensError,
    PowensPaginationError,
)


def _client(pages):
    queue = list(pages)

    def handler(request):
        step = queue.pop(0)
        return step if isinstance(step, httpx.Response) else httpx.Response(200, json=step)

    return PowensClient(
        "x-sandbox",
        access_token="t",
        max_retries=0,
        http_client=httpx.AsyncClient(transport=httpx.MockTransport(handler)),
    )


def _page(*ids, nxt=None):
    links = {"next": {"href": nxt}} if nxt else {}
    return {"transactions": [{"id": i} for i in ids], "_links": links}


async def _ids(client):
    return [t.id async for t in client.iter_transactions()]


NEXT = "/2.0/users/me/transactions?offset=1"


async def test_complete_listing():
    assert await _ids(_client([_page(1, nxt=NEXT), _page(2)])) == [1, 2]


@pytest.mark.parametrize(
    "second",
    [_page(2, nxt=NEXT), {"unexpected": True}, [1, 2], httpx.Response(200, content=b"<html>")],
)
async def test_incomplete_listing_raises(second):
    with pytest.raises(PowensPaginationError):
        await _ids(_client([_page(1, nxt=NEXT), second]))


async def test_page_limit_raises(monkeypatch):
    monkeypatch.setattr(module, "MAX_PAGES", 1)
    with pytest.raises(PowensPaginationError):
        await _ids(_client([_page(1, nxt=NEXT)]))


async def test_error_on_second_page_then_clean_retry_without_duplicates():
    client = _client([_page(1, nxt=NEXT), httpx.Response(503), _page(1, nxt=NEXT), _page(2)])
    with pytest.raises(PowensAPIError):
        await _ids(client)
    assert await _ids(client) == [1, 2]


@pytest.mark.parametrize(
    "href", ["http://x-sandbox.biapi.pro/2.0/next", "https://evil.test/2.0/next"]
)
async def test_next_link_must_keep_scheme_and_host(href):
    with pytest.raises(PowensError):
        await _ids(_client([_page(1, nxt=href)]))


def test_clear_text_only_to_loopback():
    with pytest.raises(PowensConfigError):
        PowensClient("http://api.example.test")
    PowensClient("http://127.0.0.1:9000")


@pytest.mark.parametrize(
    "pages",
    [
        [{"unexpected": True}],
        [{"transactions": None}],
        [{"transactions": "abc"}],
        [{"transactions": [1, 2]}],
        [None],
        [_page(1, nxt=NEXT), {"transactions": None}],
        [{"transactions": [{"id": 1}], "_links": {"next": {}}}],
        [{"transactions": [{"id": 1}], "_links": {"next": {"href": None}}}],
        [{"transactions": [{"id": 1}], "_links": {"next": ""}}],
        [{"transactions": [{"id": 1}], "_links": ["next"]}],
    ],
)
async def test_an_ambiguous_page_is_neither_empty_nor_the_last(pages):
    with pytest.raises(PowensPaginationError):
        await _ids(_client(pages))


@pytest.mark.parametrize(
    "links", [{}, {"_links": None}, {"_links": {}}, {"_links": {"next": None}}]
)
async def test_legitimate_ends(links):
    assert await _ids(_client([{"transactions": [], **links}])) == []
    assert await _ids(_client([{"transactions": [{"id": 1}], **links}])) == [1]


LISTINGS = {
    "accounts": lambda c: c.list_accounts(),
    "connections": lambda c: c.list_connections(),
    "investments": lambda c: c.list_investments(),
    "investmentvalues": lambda c: c.list_investment_history(1),
    "connectors": lambda c: c.list_connectors(),
    "bank_category": lambda c: c.list_categories(),
}


@pytest.mark.parametrize("key", LISTINGS)
async def test_every_listing_tells_empty_from_unreadable(key):
    empty = await LISTINGS[key](_client([{key: []}]))
    assert (empty.accounts if key == "accounts" else empty) == []
    assert len(getattr(bare := await LISTINGS[key](_client([[{"id": 1}]])), "accounts", bare)) == 1
    end = [{"_links": None}, {"_links": {}}, {"_links": {"next": None}}]
    for links in end:
        await LISTINGS[key](_client([{key: [], **links}]))
    broken = [{}, {key: None}, None]
    broken += [{key: [{"id": 1}], "_links": v} for v in (False, 0, [], "", "next", 1, ["next"])]
    broken += [{key: [{"id": 1}], "_links": {"next": v}} for v in (False, 0, [], "", {}, 1)]
    for body in broken:
        with pytest.raises(PowensPaginationError):
            await LISTINGS[key](_client([body]))


async def test_accounts_follow_their_pages_and_keep_the_totals():
    nxt = "/2.0/users/me/accounts?offset=1"
    first = {"accounts": [{"id": 1}], "balances": {"EUR": 3}, "_links": {"next": {"href": nxt}}}
    listed = await _client([first, {"accounts": [{"id": 2}]}]).list_accounts()
    assert [a.id for a in listed.accounts] == [1, 2] and listed.balances["EUR"] == 3
    with pytest.raises(PowensPaginationError):
        await _client([first, {"accounts": None}]).list_accounts()
