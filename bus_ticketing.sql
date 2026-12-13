-- =====================================================================
-- BUS TICKETING SYSTEM  (MySQL 8.0.16 or newer)
-- Run the whole file in MySQL Workbench (Ctrl+Shift+Enter).
-- WARNING: running it again deletes the database and all its data.
-- =====================================================================
DROP DATABASE IF EXISTS bus_ticketing;
CREATE DATABASE bus_ticketing CHARACTER SET utf8mb4;
USE bus_ticketing;

-- ---------------------------- TABLES ---------------------------------
CREATE TABLE staff (
    staff_id      INT AUTO_INCREMENT PRIMARY KEY,
    username      VARCHAR(30) NOT NULL UNIQUE,
    password_hash CHAR(64)    NOT NULL,
    full_name     VARCHAR(80) NOT NULL
);

CREATE TABLE buses (
    bus_id      INT AUTO_INCREMENT PRIMARY KEY,
    bus_number  VARCHAR(20) NOT NULL UNIQUE,
    bus_type    ENUM('Standard','AC','Sleeper','Executive') NOT NULL,
    total_seats INT NOT NULL,
    CONSTRAINT chk_seats CHECK (total_seats BETWEEN 1 AND 60)
);

CREATE TABLE routes (
    route_id    INT AUTO_INCREMENT PRIMARY KEY,
    source      VARCHAR(60) NOT NULL,
    destination VARCHAR(60) NOT NULL,
    distance_km INT NOT NULL,
    UNIQUE (source, destination),
    CONSTRAINT chk_distance CHECK (distance_km > 0),
    CONSTRAINT chk_cities CHECK (source <> destination)
);

CREATE TABLE schedules (
    schedule_id INT AUTO_INCREMENT PRIMARY KEY,
    bus_id      INT NOT NULL,
    route_id    INT NOT NULL,
    departure   DATETIME NOT NULL,
    arrival     DATETIME NOT NULL,
    fare        DECIMAL(10,2) NOT NULL,
    UNIQUE (bus_id, departure),
    FOREIGN KEY (bus_id)   REFERENCES buses(bus_id),
    FOREIGN KEY (route_id) REFERENCES routes(route_id),
    CONSTRAINT chk_times CHECK (arrival > departure),
    CONSTRAINT chk_fare CHECK (fare > 0)
);

CREATE TABLE passengers (
    passenger_id INT AUTO_INCREMENT PRIMARY KEY,
    full_name    VARCHAR(80) NOT NULL,
    phone        CHAR(11)    NOT NULL,
    UNIQUE (phone, full_name),
    CONSTRAINT chk_phone CHECK (phone REGEXP '^[0-9]{11}$')
);

CREATE TABLE bookings (
    booking_id   INT AUTO_INCREMENT PRIMARY KEY,
    schedule_id  INT NOT NULL,
    passenger_id INT NOT NULL,
    seat_no      INT NOT NULL,
    fare_paid    DECIMAL(10,2) NOT NULL,
    status       ENUM('BOOKED','CANCELLED') NOT NULL DEFAULT 'BOOKED',
    booked_at    DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
    -- NULL for cancelled tickets, so a cancelled seat can be sold again
    active_seat  INT AS (IF(status = 'BOOKED', seat_no, NULL)) VIRTUAL,
    UNIQUE KEY uq_active_seat (schedule_id, active_seat),
    FOREIGN KEY (schedule_id)  REFERENCES schedules(schedule_id),
    FOREIGN KEY (passenger_id) REFERENCES passengers(passenger_id)
);

CREATE TABLE booking_log (
    log_id     INT AUTO_INCREMENT PRIMARY KEY,
    booking_id INT NOT NULL,
    action     VARCHAR(20) NOT NULL,
    logged_at  DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP
);

-- ---------------------------- VIEWS ----------------------------------
CREATE VIEW v_schedule_details AS
SELECT s.schedule_id, b.bus_number, b.bus_type, r.source, r.destination,
       s.departure, s.arrival, s.fare, b.total_seats,
       b.total_seats - COUNT(k.booking_id) AS seats_left
FROM schedules s
JOIN buses  b ON b.bus_id = s.bus_id
JOIN routes r ON r.route_id = s.route_id
LEFT JOIN bookings k ON k.schedule_id = s.schedule_id AND k.status = 'BOOKED'
GROUP BY s.schedule_id, b.bus_number, b.bus_type, r.source, r.destination,
         s.departure, s.arrival, s.fare, b.total_seats;

CREATE VIEW v_booking_details AS
SELECT k.booking_id, p.full_name, p.phone, r.source, r.destination,
       b.bus_number, s.departure, k.seat_no, k.fare_paid, k.status, k.booked_at
FROM bookings k
JOIN passengers p ON p.passenger_id = k.passenger_id
JOIN schedules  s ON s.schedule_id = k.schedule_id
JOIN buses      b ON b.bus_id = s.bus_id
JOIN routes     r ON r.route_id = s.route_id;

-- ------------------- TRIGGERS AND PROCEDURES -------------------------
DELIMITER $$

CREATE TRIGGER trg_booking_insert AFTER INSERT ON bookings
FOR EACH ROW
BEGIN
    INSERT INTO booking_log (booking_id, action) VALUES (NEW.booking_id, 'BOOKED');
END$$

CREATE TRIGGER trg_booking_update AFTER UPDATE ON bookings
FOR EACH ROW
BEGIN
    IF OLD.status <> NEW.status THEN
        INSERT INTO booking_log (booking_id, action) VALUES (NEW.booking_id, NEW.status);
    END IF;
END$$

CREATE PROCEDURE sp_book_ticket(
    IN  p_schedule_id INT,
    IN  p_name        VARCHAR(80),
    IN  p_phone       VARCHAR(20),
    IN  p_seat        INT,
    OUT p_booking_id  INT)
BEGIN
    DECLARE v_seats, v_passenger, v_taken INT;
    DECLARE v_fare DECIMAL(10,2);
    DECLARE v_departure DATETIME;
    DECLARE EXIT HANDLER FOR SQLEXCEPTION
    BEGIN
        ROLLBACK;
        RESIGNAL;
    END;

    IF TRIM(IFNULL(p_name, '')) = '' THEN
        SIGNAL SQLSTATE '45000' SET MESSAGE_TEXT = 'Name is required';
    END IF;
    IF IFNULL(p_phone, '') NOT REGEXP '^[0-9]{11}$' THEN
        SIGNAL SQLSTATE '45000' SET MESSAGE_TEXT = 'Phone must be exactly 11 digits';
    END IF;

    START TRANSACTION;

    -- Lock this trip so two counters cannot sell the same seat at once
    SELECT fare, departure INTO v_fare, v_departure
    FROM schedules WHERE schedule_id = p_schedule_id FOR UPDATE;

    IF v_fare IS NULL THEN
        SIGNAL SQLSTATE '45000' SET MESSAGE_TEXT = 'Schedule not found';
    END IF;
    IF v_departure <= NOW() THEN
        SIGNAL SQLSTATE '45000' SET MESSAGE_TEXT = 'This bus has already departed';
    END IF;

    SELECT b.total_seats INTO v_seats
    FROM schedules s JOIN buses b ON b.bus_id = s.bus_id
    WHERE s.schedule_id = p_schedule_id;

    IF p_seat < 1 OR p_seat > v_seats THEN
        SIGNAL SQLSTATE '45000' SET MESSAGE_TEXT = 'Invalid seat number';
    END IF;

    SELECT COUNT(*) INTO v_taken FROM bookings
    WHERE schedule_id = p_schedule_id AND seat_no = p_seat AND status = 'BOOKED'
    FOR UPDATE;

    IF v_taken > 0 THEN
        SIGNAL SQLSTATE '45000' SET MESSAGE_TEXT = 'Seat is already booked';
    END IF;

    INSERT INTO passengers (full_name, phone) VALUES (TRIM(p_name), p_phone)
    ON DUPLICATE KEY UPDATE passenger_id = LAST_INSERT_ID(passenger_id);
    SET v_passenger = LAST_INSERT_ID();

    INSERT INTO bookings (schedule_id, passenger_id, seat_no, fare_paid)
    VALUES (p_schedule_id, v_passenger, p_seat, v_fare);
    SET p_booking_id = LAST_INSERT_ID();

    COMMIT;
END$$

CREATE PROCEDURE sp_cancel_ticket(IN p_booking_id INT)
BEGIN
    UPDATE bookings k
    JOIN schedules s ON s.schedule_id = k.schedule_id
    SET k.status = 'CANCELLED'
    WHERE k.booking_id = p_booking_id
      AND k.status = 'BOOKED'
      AND s.departure > NOW();

    IF ROW_COUNT() = 0 THEN
        SIGNAL SQLSTATE '45000'
        SET MESSAGE_TEXT = 'Ticket not found, already cancelled, or bus departed';
    END IF;
END$$

DELIMITER ;

-- -------------------------- SAMPLE DATA ------------------------------
-- Login for the app:  admin / admin123
INSERT INTO staff (username, password_hash, full_name) VALUES
('admin', SHA2('admin123', 256), 'System Administrator');

INSERT INTO buses (bus_number, bus_type, total_seats) VALUES
('LEA-1234', 'AC', 40),
('LEB-5678', 'Executive', 32),
('KHI-9012', 'Sleeper', 30),
('ISB-3456', 'Standard', 48);

INSERT INTO routes (source, destination, distance_km) VALUES
('Lahore', 'Islamabad', 375),
('Islamabad', 'Lahore', 375),
('Karachi', 'Hyderabad', 165),
('Lahore', 'Multan', 340);

-- Dates are relative to today, so sample trips are always in the future
INSERT INTO schedules (bus_id, route_id, departure, arrival, fare) VALUES
(1, 1, TIMESTAMP(CURDATE() + INTERVAL 1 DAY, '08:00'), TIMESTAMP(CURDATE() + INTERVAL 1 DAY, '12:30'), 1800),
(2, 2, TIMESTAMP(CURDATE() + INTERVAL 1 DAY, '15:00'), TIMESTAMP(CURDATE() + INTERVAL 1 DAY, '19:30'), 2200),
(3, 3, TIMESTAMP(CURDATE() + INTERVAL 2 DAY, '09:00'), TIMESTAMP(CURDATE() + INTERVAL 2 DAY, '11:45'),  900),
(4, 4, TIMESTAMP(CURDATE() + INTERVAL 3 DAY, '22:00'), TIMESTAMP(CURDATE() + INTERVAL 4 DAY, '03:00'), 1500);

CALL sp_book_ticket(1, 'Ali Khan',   '03001111111', 1, @id);
CALL sp_book_ticket(1, 'Sara Ahmed', '03012222222', 2, @id);
CALL sp_book_ticket(2, 'Usman Raza', '03023333333', 5, @id);

-- ------------------------- SAMPLE QUERIES ----------------------------
SELECT * FROM v_schedule_details ORDER BY departure;
SELECT * FROM v_booking_details;
SELECT source, destination, COUNT(*) AS tickets, SUM(fare_paid) AS revenue
FROM v_booking_details WHERE status = 'BOOKED'
GROUP BY source, destination;
