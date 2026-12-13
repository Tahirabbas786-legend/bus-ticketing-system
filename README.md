# Bus Ticketing System (MySQL + Python)

## Features
- Staff login
- Search trips, visual seat map, book a ticket
- Search, cancel and save tickets
- Add buses, routes and schedules
- Revenue report

## Files
| File | Purpose |
|---|---|
| `bus_ticketing.sql` | Database, tables, views, triggers, procedures, sample data |
| `app.py` | Python GUI (Tkinter) |
| `view_data.sql` | Shows the latest saved data in Workbench |

## What to install
1. **MySQL Server 8.0.16 or newer** and **MySQL Workbench** (from dev.mysql.com/downloads). Remember the root password you set.
2. **Python 3.9 or newer** (from python.org). On Windows, tick **Add Python to PATH**. Tkinter is included.

## Step 1: Create the database
1. Open MySQL Workbench and click your **Local instance** connection.
2. **File > Open SQL Script** and choose `bus_ticketing.sql`.
3. Click the lightning icon (or press **Ctrl+Shift+Enter**) to run the whole file.
4. Right-click in **Schemas** > **Refresh All**. You should see `bus_ticketing`.

> Running the script again erases all data and reloads the samples.

## Step 2: Install the connector
Open Command Prompt / Terminal in the project folder:

    pip install mysql-connector-python

## Step 3: Set the connection
Open `app.py` and check `DB_CONFIG` near the top (host, port, user, password).
If the password is left empty, the app asks for it at start.

## Step 4: Run

    python app.py

Enter the MySQL password, then log in with **admin** / **admin123**.

## How to use
- **Book Ticket:** click a trip, click a green seat, enter name and phone, click **Book Ticket**.
- **Tickets:** select a ticket, then **Cancel ticket** or **Save ticket**.
- **Schedules:** pick a bus and route, enter times as `2027-01-15 08:00`.
- **Buses & Routes:** add new buses and routes.
- **Reports:** tickets sold and revenue per route.

## Phone numbers
Exactly 11 digits (0-9), for example `03001234567`. Checked by the app, the booking procedure and the table itself. Stored as `CHAR(11)` because a number type would drop the leading 0.

## Seeing new data in Workbench
The app saves immediately, but Workbench does not refresh old results by itself. Open `view_data.sql` and press **Ctrl+Shift+Enter** after adding something. Do **not** run `bus_ticketing.sql` again: it erases your data.

A new bus or route appears on **Book Ticket** only after you add a schedule for it.

## Database design

    routes (1) ---< schedules >--- (1) buses
                        | (1)
                        |
                        ^ (many)
    passengers (1) ---< bookings ---> booking_log (filled by triggers)
    staff (login)

- **Views:** `v_schedule_details`, `v_booking_details`
- **Procedures:** `sp_book_ticket`, `sp_cancel_ticket`
- **Triggers:** `trg_booking_insert`, `trg_booking_update`
- A unique key stops the same seat being sold twice on one trip.

## Common errors
| Error | Fix |
|---|---|
| `No module named 'mysql'` | Run `python -m pip install mysql-connector-python` |
| `Access denied for user 'root'` | Wrong MySQL password |
| `Can't connect to MySQL server` | Start the MySQL service; check the port |
| `Unknown database 'bus_ticketing'` | Run the SQL script first |
| `pip` not recognised | Use `python -m pip ...`, or reinstall Python with PATH ticked |
| `No module named 'tkinter'` (Linux) | `sudo apt install python3-tk` |

*The staff login is deliberately simple (unsalted SHA-256) and suits a class project, not real deployment.*
