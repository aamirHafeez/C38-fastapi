"""Registration rules, cancellation, cascading deletes and last-seat contention."""

import asyncio


async def test_roster_and_cancellation(client, auth, employee, event_url):
    """Check normalization, paging, duplicate prevention and seat reuse."""
    url = event_url + "/registrations"
    assert (await client.get(url, headers=auth)).json() == []
    first = await client.post(url, json=employee)
    assert first.status_code == 201
    assert first.json() == {**employee, "id": 1, "event_id": 1}
    duplicate = await client.post(
        url, json={**employee, "employee_email": " SAM@example.com "}
    )
    assert duplicate.status_code == 409 and "already" in duplicate.json()["detail"]
    second = await client.post(
        url, json={**employee, "employee_email": "lee@example.com"}
    )
    assert second.status_code == 201
    roster = await client.get(url, headers=auth, params={"skip": 1, "limit": 1})
    assert roster.json() == [second.json()]
    third = {**employee, "employee_email": "eva@example.com"}
    full = await client.post(url, json=third)
    assert full.status_code == 409 and "capacity" in full.json()["detail"]
    assert (await client.get(event_url)).json()["registered_count"] == 2
    removed = await client.delete("/registrations/1", headers=auth)
    assert removed.status_code == 204 and not removed.content
    assert (await client.delete("/registrations/1", headers=auth)).status_code == 404
    assert (await client.post(url, json=third)).status_code == 201
    assert (await client.delete(event_url, headers=auth)).status_code == 204
    assert (await client.delete("/registrations/2", headers=auth)).status_code == 404


async def test_missing_event_and_bad_employee(client, auth, employee, event_url):
    """Invalid attendees cannot reserve seats and missing events return 404."""
    path = "/events/999/registrations"
    assert (await client.post(path, json=employee)).status_code == 404
    assert (await client.get(path, headers=auth)).status_code == 404
    for data in [
        {},
        {**employee, "employee_name": "  "},
        {**employee, "employee_email": "oops"},
    ]:
        assert (
            await client.post(event_url + "/registrations", json=data)
        ).status_code == 422


async def test_cannot_shrink_below_attendance(client, auth, event_url, event, employee):
    """A conflicting edit should leave the old capacity unchanged."""
    for name in ["sam", "ali"]:
        data = {**employee, "employee_email": name + "@example.com"}
        assert (
            await client.post(event_url + "/registrations", json=data)
        ).status_code == 201
    result = await client.put(
        event_url, headers=auth, json={**event, "max_capacity": 1}
    )
    assert result.status_code == 409
    assert (await client.get(event_url)).json()["max_capacity"] == 2


async def test_competing_seat_requests(client, auth, event_url, employee):
    """Only two of six simultaneous requests can reserve the two seats."""
    url = event_url + "/registrations"
    responses = await asyncio.gather(
        *(
            client.post(
                url, json={**employee, "employee_email": f"person{i}@example.com"}
            )
            for i in range(6)
        )
    )
    assert sorted(r.status_code for r in responses) == [201, 201, 409, 409, 409, 409]
    assert len((await client.get(url, headers=auth)).json()) == 2


async def test_concurrent_duplicate(client, event_url, employee):
    """The same employee cannot hold both seats even with parallel requests."""
    url = event_url + "/registrations"
    responses = await asyncio.gather(
        client.post(url, json=employee), client.post(url, json=employee)
    )
    assert sorted(r.status_code for r in responses) == [201, 409]
    assert (await client.get(event_url)).json()["registered_count"] == 1
