-- Hotel bookings: normalized schema (MySQL 8.0.16+, which enforces CHECK constraints)
-- The flat CSV repeats customer and property attributes on every row; they are split out here.

CREATE DATABASE IF NOT EXISTS hotel;
USE hotel;

CREATE TABLE customers (
    customer_id     INTEGER       PRIMARY KEY,
    customer_name   VARCHAR(100)  NOT NULL,
    segment         VARCHAR(20)   NOT NULL
                    CHECK (segment IN ('Individual','Group','Corporate')),
    signup_date     DATE          NOT NULL,
    home_city       VARCHAR(50)   NOT NULL,
    -- Footnote 7: 'None' is a real tier value (no tier), so it is stored as text and never NULL
    loyalty_tier    VARCHAR(10)   NOT NULL
                    CHECK (loyalty_tier IN ('None','Silver','Gold','Platinum'))
);

CREATE TABLE properties (
    property_id     INTEGER       PRIMARY KEY,
    property_name   VARCHAR(100)  NOT NULL,
    city            VARCHAR(50)   NOT NULL,
    star_rating     SMALLINT      NOT NULL CHECK (star_rating BETWEEN 1 AND 5),
    property_type   VARCHAR(20)   NOT NULL,
    total_rooms     INTEGER       NOT NULL CHECK (total_rooms > 0),
    -- Footnote 4: the same name may exist in several cities (different property_id),
    -- but never twice in one city. Queries must group by property_id, not by name.
    UNIQUE (property_name, city)
);

CREATE TABLE bookings (
    booking_id      INTEGER        PRIMARY KEY,
    customer_id     INTEGER        NOT NULL,
    property_id     INTEGER        NOT NULL,
    booking_date    DATE           NOT NULL,
    checkin_date    DATE           NOT NULL,
    checkout_date   DATE           NOT NULL,
    room_type       VARCHAR(20)    NOT NULL,
    num_rooms       SMALLINT       NOT NULL,
    nights          SMALLINT       NOT NULL,
    booking_channel VARCHAR(20)    NOT NULL,
    adr             DECIMAL(10,2)  NOT NULL,          -- money is DECIMAL, never FLOAT
    discount_amount DECIMAL(12,2)  NOT NULL DEFAULT 0,
    coupon_code     VARCHAR(20),                       -- NULL = no coupon recorded
    total_amount    DECIMAL(12,2)  NOT NULL,
    payment_method  VARCHAR(20)    NOT NULL,
    booking_status  VARCHAR(10)    NOT NULL,
    review_rating   TINYINT,                           -- 1-5 (Individual/Group) or 1-10 (Corporate)
    review_date     DATE,
    FOREIGN KEY (customer_id) REFERENCES customers(customer_id),
    FOREIGN KEY (property_id) REFERENCES properties(property_id),
    CHECK (checkout_date > checkin_date),              -- Footnote 1: invalid stays
    CHECK (num_rooms > 0),                             -- Footnote 3: zero-room bookings
    CHECK (booking_status IN ('Completed','Cancelled','No-Show')),
    CHECK (review_rating IS NULL OR review_rating BETWEEN 1 AND 10)   -- Footnote 6: two scales
);

-- Index for Q1: ROW_NUMBER() OVER (PARTITION BY customer_id ORDER BY checkin_date).
-- The window function must group rows by customer and sort them by check-in date; an index on
-- (customer_id, checkin_date) hands MySQL the rows already grouped and ordered, so it avoids
-- sorting the whole bookings table.
CREATE INDEX idx_bookings_cust_checkin ON bookings (customer_id, checkin_date);

-- Load note: 179 of the 12,000 CSV rows (zero rooms or checkout on/before check-in) violate the
-- CHECKs and were not loaded; 11,821 rows were inserted (800 customers, 60 properties).
-- Footnote 5 (reviews on Cancelled bookings, 50 rows) is not enforced by a constraint; those rows
-- are excluded in the queries instead.
