-- C-Q1: average total_amount by booking sequence (Completed bookings only)
-- booking_id is a tie-breaker so two bookings with the same check-in date get a stable order.
WITH ranked AS (
    SELECT customer_id,
           total_amount,
           ROW_NUMBER() OVER (PARTITION BY customer_id
                              ORDER BY checkin_date, booking_id) AS seq
    FROM bookings
    WHERE booking_status = 'Completed'
)
SELECT CASE WHEN seq = 1 THEN '1st'
            WHEN seq = 2 THEN '2nd'
            ELSE '3rd or later' END AS sequence_label,
       ROUND(AVG(total_amount), 2)   AS avg_total,
       COUNT(*)                      AS n
FROM ranked
GROUP BY sequence_label
ORDER BY MIN(seq);

-- C-Q2: top 5 properties by normalized average rating, at least 20 reviews
-- Footnote 4: group by property_id (names repeat across cities).
-- Footnote 5: reviews on Cancelled bookings are impossible, so they are excluded.
-- Footnote 6: Corporate ratings are 1-10; divide by 2 BEFORE averaging.
SELECT p.property_name,
       p.city,
       COUNT(*) AS num_reviews,
       ROUND(AVG(CASE WHEN c.segment = 'Corporate'
                      THEN b.review_rating / 2
                      ELSE b.review_rating END), 3) AS norm_avg_rating
FROM bookings b
JOIN customers  c ON b.customer_id = c.customer_id
JOIN properties p ON b.property_id = p.property_id
WHERE b.review_rating IS NOT NULL
  AND b.booking_status <> 'Cancelled'
GROUP BY p.property_id, p.property_name, p.city
HAVING COUNT(*) >= 20
ORDER BY norm_avg_rating DESC
LIMIT 5;
