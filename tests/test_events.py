"""Event lifecycle, collection queries, documentation and Pydantic validation."""

import pytest
from pydantic import ValidationError

from schemas import EventCreate


async def test_event_lifecycle(client, auth, event):
    """Data survives separate HTTP sessions until a successful deletion."""
    result = await client.post("/events", headers=auth, json=event)
    assert result.status_code == 201
    item = result.json()
    url = f"/events/{item['id']}"
    assert item == {**event, "id": 1, "registered_count": 0}
    assert (await client.get("/events")).json() == [item]
    assert (await client.get(url)).json() == item
    update = {**event, "title": "Python meetup", "max_capacity": 12}
    edited = await client.put(url, json=update, headers=auth)
    assert edited.status_code == 200
    assert (await client.get(url)).json() == {**item, **update}
    deleted = await client.delete(url, headers=auth)
    assert deleted.status_code == 204 and not deleted.content
    assert (await client.get("/events")).json() == []
    assert (await client.get(url)).status_code == 404
    assert (await client.put(url, json=event, headers=auth)).status_code == 404
    assert (await client.delete(url, headers=auth)).status_code == 404


@pytest.mark.parametrize(
    "bad",
    [
        {"title": "  "},
        {"title": "a" * 151},
        {"location": "\x00"},
        {"description": ""},
        {"date": "2027-02-29"},
        {"date": 0},
        {"date": "2027-01-01T00:00:00"},
        {"max_capacity": 0},
        {"max_capacity": -2},
        {"max_capacity": True},
        {"max_capacity": 1.5},
        {"max_capacity": 2**31},
        {"id": 12},
    ],
)
def test_invalid_event_fields(event, bad):
    """Reject unsafe or malformed input before a database query is needed."""
    with pytest.raises(ValidationError):
        EventCreate(**{**event, **bad})


async def test_validation_responses(client, auth, event_url, event):
    """Invalid requests must not partially write a new or existing event."""
    for invalid in [
        {},
        {**event, "title": " "},
        {**event, "date": "no"},
        {**event, "max_capacity": 0},
    ]:
        assert (
            await client.post("/events", headers=auth, json=invalid)
        ).status_code == 422
        assert (
            await client.put(event_url, headers=auth, json=invalid)
        ).status_code == 422
    assert (await client.get(event_url)).json()["title"] == event["title"]
    assert len((await client.get("/events")).json()) == 1
    for bad_id in ["0", "-1", "abc", "2147483648"]:
        assert (await client.get(f"/events/{bad_id}")).status_code == 422


async def test_combined_filters(client, event, auth):
    """Search literal characters, intersect with date and then apply a stable page."""
    for title, day in [
        ("Python 100%", "2027-03-20"),
        ("PYTHON workshop", "2027-03-18"),
        ("Python lab", "2027-03-18"),
        ("Design lab", "2027-03-18"),
    ]:
        response = await client.post(
            "/events", json={**event, "title": title, "date": day}, headers=auth
        )
        assert response.status_code == 201

    async def ids(**params):
        """Read result IDs in server order."""
        result = await client.get("/events", params=params)
        assert result.status_code == 200
        return [row["id"] for row in result.json()]

    assert await ids() == [2, 3, 4, 1]
    assert await ids(title="yTh") == [2, 3, 1]
    assert await ids(title="%") == [1]
    assert await ids(title="_") == []
    assert await ids(date="2027-03-18") == [2, 3, 4]
    assert await ids(date="2027-03-18", title="Py", skip=1, limit=1) == [3]
    assert await ids(skip=10) == []
    for params in [{"date": "2027-02-30"}, {"title": "  "}, {"date": "1234567890"}]:
        assert (await client.get("/events", params=params)).status_code == 422


async def test_page_bounds(client, event_url, auth):
    """Both collection endpoints use identical limits."""
    for url in ["/events", f"{event_url}/registrations"]:
        for params in [{"skip": -1}, {"limit": 0}, {"limit": 101}, {"skip": "bad"}]:
            assert (
                await client.get(url, params=params, headers=auth)
            ).status_code == 422


async def test_docs(client):
    """Swagger is served locally and every API operation has useful metadata."""
    docs = await client.get("/docs")
    assert docs.status_code == 200 and "SwaggerUIBundle" in docs.text
    spec = (await client.get("/openapi.json")).json()
    operations = [op for path in spec["paths"].values() for op in path.values()]
    assert len(operations) == 9
    for op in operations:
        assert op["summary"] and op["description"] and op["tags"] and op["responses"]
    assert "security" not in spec["paths"]["/events"]["get"]
    assert spec["paths"]["/events"]["post"]["security"]
