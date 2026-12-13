-- Run this (Ctrl+Shift+Enter) whenever you want to see the latest data.
-- It only reads; nothing is erased.
USE bus_ticketing;
COMMIT;  -- ends any old transaction so the newest rows are visible

SELECT * FROM buses      ORDER BY bus_id DESC;
SELECT * FROM routes     ORDER BY route_id DESC;
SELECT * FROM schedules  ORDER BY schedule_id DESC;
SELECT * FROM passengers ORDER BY passenger_id DESC;
SELECT * FROM bookings   ORDER BY booking_id DESC;
