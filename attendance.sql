-- Run in psql before and after a registration or cancellation.
SELECT e.id,
       e.title,
       e.date,
       e.max_capacity,
       COUNT(r.id) AS registered,
       e.max_capacity - COUNT(r.id) AS available
FROM events AS e
LEFT JOIN registrations AS r ON r.event_id = e.id
GROUP BY e.id
ORDER BY e.date, e.id;
