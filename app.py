"""Bus Ticketing System - Tkinter GUI connected to MySQL.

Install:  pip install mysql-connector-python
Run:      python app.py          (login: admin / admin123)
"""
import re
import tkinter as tk
from datetime import datetime
from tkinter import filedialog, messagebox, simpledialog, ttk

import mysql.connector

# ---------- Change these to match your MySQL Workbench connection ----------
DB_CONFIG = {
    "host": "localhost",
    "port": 3306,
    "user": "root",
    "password": "",          # leave empty to be asked when the app starts
    "database": "bus_ticketing",
}


class Database:
    def __init__(self, config):
        self.conn = mysql.connector.connect(autocommit=True, **config)

    def _cursor(self):
        self.conn.ping(reconnect=True, attempts=2, delay=1)
        return self.conn.cursor()

    def query(self, sql, params=()):
        cur = self._cursor()
        try:
            cur.execute(sql, params)
            return cur.fetchall()
        finally:
            cur.close()

    def execute(self, sql, params=()):
        """Run an INSERT/UPDATE and return the new row's ID."""
        cur = self._cursor()
        try:
            cur.execute(sql, params)
            return cur.lastrowid
        finally:
            cur.close()

    def call(self, procedure, args):
        cur = self._cursor()
        try:
            return cur.callproc(procedure, args)
        finally:
            cur.close()


def make_table(parent, columns, height=10):
    """Create a scrollable table. columns = [(heading, width), ...]"""
    frame = ttk.Frame(parent)
    ids = [str(i) for i in range(len(columns))]
    tree = ttk.Treeview(frame, columns=ids, show="headings",
                        height=height, selectmode="browse")
    for cid, (title, width) in zip(ids, columns):
        tree.heading(cid, text=title)
        tree.column(cid, width=width, anchor="center")
    bar = ttk.Scrollbar(frame, orient="vertical", command=tree.yview)
    tree.configure(yscrollcommand=bar.set)
    tree.pack(side="left", fill="both", expand=True)
    bar.pack(side="right", fill="y")
    return frame, tree


def fill(tree, rows):
    tree.delete(*tree.get_children())
    for row in rows:
        tree.insert("", "end", values=row)


def make_form(parent, title, fields, button, command):
    """Labelled input boxes. fields = [(label, choices or None), ...]"""
    box = ttk.LabelFrame(parent, text=title, padding=8)
    widgets = []
    for i, (label, choices) in enumerate(fields):
        ttk.Label(box, text=label).grid(row=0, column=i, sticky="w", padx=4)
        if choices is None:
            widget = ttk.Entry(box, width=18)
        else:
            widget = ttk.Combobox(box, values=choices, state="readonly", width=18)
        widget.grid(row=1, column=i, padx=4)
        widgets.append(widget)
    ttk.Button(box, text=button, command=command).grid(row=1, column=len(fields), padx=8)
    return box, widgets


class App(tk.Tk):
    def __init__(self):
        super().__init__()
        self.title("Bus Ticketing System")
        self.geometry("1050x700")
        self.withdraw()
        self.db = None
        self.ready = False
        self.schedule = None      # (schedule_id, total_seats, fare)
        self.seat = None

        if not (self.connect() and self.login()):
            self.destroy()
            return

        self.tabs = ttk.Notebook(self)
        self.tabs.pack(fill="both", expand=True, padx=8, pady=8)
        self.build_booking_tab()
        self.build_tickets_tab()
        self.build_schedule_tab()
        self.build_fleet_tab()
        self.build_report_tab()
        self.tabs.bind("<<NotebookTabChanged>>", lambda e: self.refresh())
        self.refresh()
        self.deiconify()
        self.ready = True

    # ---------------- start-up ----------------
    def connect(self):
        config = dict(DB_CONFIG)
        if not config["password"]:
            pwd = simpledialog.askstring("MySQL", "Enter MySQL password:",
                                         show="*", parent=self)
            if pwd is None:
                return False
            config["password"] = pwd
        try:
            self.db = Database(config)
            # show which server and database the data is being saved in
            self.title(f"Bus Ticketing System  [{config['user']}@{config['host']}:"
                       f"{config['port']} / {config['database']}]")
            return True
        except mysql.connector.Error as err:
            messagebox.showerror("Connection failed", str(err))
            return False

    def login(self):
        for _ in range(3):
            user = simpledialog.askstring("Login", "Username:", parent=self)
            if user is None:
                return False
            pwd = simpledialog.askstring("Login", "Password:", show="*", parent=self)
            if pwd is None:
                return False
            if self.db.query("SELECT 1 FROM staff WHERE username=%s "
                             "AND password_hash=SHA2(%s,256)", (user, pwd)):
                return True
            messagebox.showerror("Login", "Wrong username or password")
        return False

    def report_callback_exception(self, exc, value, tb):
        """Show any error from a button click in a dialog box."""
        message = getattr(value, "msg", str(value))
        messagebox.showerror("Error", message)

    def new_tab(self, title):
        tab = ttk.Frame(self.tabs, padding=10)
        self.tabs.add(tab, text=title)
        return tab

    # ---------------- Book Ticket ----------------
    def build_booking_tab(self):
        tab = self.new_tab("Book Ticket")

        search = ttk.Frame(tab)
        search.pack(fill="x")
        ttk.Label(search, text="From").pack(side="left")
        self.from_box = ttk.Combobox(search, width=16)
        self.from_box.pack(side="left", padx=5)
        ttk.Label(search, text="To").pack(side="left")
        self.to_box = ttk.Combobox(search, width=16)
        self.to_box.pack(side="left", padx=5)
        ttk.Button(search, text="Search", command=self.load_trips).pack(side="left", padx=5)
        ttk.Button(search, text="Show all", command=self.show_all).pack(side="left")

        frame, self.trips = make_table(tab, [
            ("ID", 45), ("Bus", 90), ("Type", 85), ("From", 100), ("To", 100),
            ("Departure", 140), ("Arrival", 140), ("Fare", 80), ("Seats left", 80)], 7)
        frame.pack(fill="x", pady=8)
        self.trips.bind("<<TreeviewSelect>>", self.on_trip_selected)

        bottom = ttk.Frame(tab)
        bottom.pack(fill="both", expand=True)
        self.seat_frame = ttk.LabelFrame(bottom, text="Seats (select a trip)", padding=8)
        self.seat_frame.pack(side="left", fill="both", expand=True)

        form = ttk.LabelFrame(bottom, text="Passenger", padding=12)
        form.pack(side="right", fill="y", padx=(10, 0))
        ttk.Label(form, text="Full name").pack(anchor="w")
        self.name_entry = ttk.Entry(form, width=30)
        self.name_entry.pack(pady=(0, 8))
        ttk.Label(form, text="Phone").pack(anchor="w")
        # only digits can be typed, and no more than 11
        digits_only = (self.register(
            lambda text: re.fullmatch(r"[0-9]{0,11}", text) is not None), "%P")
        ttk.Label(form, text="(11 digits, e.g. 03001234567)").pack(anchor="w")
        self.phone_entry = ttk.Entry(form, width=30, validate="key",
                                     validatecommand=digits_only)
        self.phone_entry.pack(pady=(0, 8))
        self.summary = ttk.Label(form, text="No seat selected")
        self.summary.pack(pady=8)
        ttk.Button(form, text="Book Ticket", command=self.book).pack(fill="x")

    def show_all(self):
        self.from_box.set("")
        self.to_box.set("")
        self.load_trips()

    def load_trips(self):
        rows = self.db.query(
            "SELECT * FROM v_schedule_details WHERE departure > NOW() "
            "AND source LIKE %s AND destination LIKE %s ORDER BY departure",
            (f"%{self.from_box.get().strip()}%", f"%{self.to_box.get().strip()}%"))
        fill(self.trips, rows)
        self.clear_seats()

    def clear_seats(self):
        self.schedule = self.seat = None
        for child in self.seat_frame.winfo_children():
            child.destroy()
        self.summary.config(text="No seat selected")

    def on_trip_selected(self, _event):
        selected = self.trips.selection()
        if not selected:
            return
        values = self.trips.item(selected[0], "values")
        self.clear_seats()
        schedule_id = int(values[0])
        total = self.db.query("SELECT total_seats FROM v_schedule_details "
                              "WHERE schedule_id=%s", (schedule_id,))[0][0]
        self.schedule = (schedule_id, total, values[7])
        self.draw_seats()

    def draw_seats(self):
        schedule_id, total, _fare = self.schedule
        taken = {r[0] for r in self.db.query(
            "SELECT seat_no FROM bookings WHERE schedule_id=%s AND status='BOOKED'",
            (schedule_id,))}
        ttk.Label(self.seat_frame, text="Green = free, Red = booked, Yellow = selected"
                  ).grid(row=0, column=0, columnspan=10, sticky="w", pady=(0, 6))
        self.seat_buttons = {}
        for n in range(1, total + 1):
            column, row = divmod(n - 1, 4)        # 4 seats across the bus
            if row >= 2:
                row += 1                          # leave an aisle
            booked = n in taken
            button = tk.Button(self.seat_frame, text=n, width=3,
                               bg="#e57373" if booked else "#81c784",
                               state="disabled" if booked else "normal",
                               command=lambda s=n: self.choose_seat(s))
            # wrap long buses onto a second block
            block, col = divmod(column, 8)
            button.grid(row=1 + block * 6 + row, column=col, padx=3, pady=2)
            self.seat_buttons[n] = button
        for block in range((total - 1) // 32 + 1):
            self.seat_frame.rowconfigure(3 + block * 6, minsize=14)

    def choose_seat(self, seat):
        if self.seat:
            self.seat_buttons[self.seat].config(bg="#81c784")
        self.seat = seat
        self.seat_buttons[seat].config(bg="#fff176")
        self.summary.config(text=f"Seat {seat}   Fare: Rs. {self.schedule[2]}")

    def book(self):
        if not self.schedule or not self.seat:
            messagebox.showwarning("Booking", "Select a trip and a seat first")
            return
        name = self.name_entry.get().strip()
        phone = self.phone_entry.get().strip()
        if not name:
            messagebox.showwarning("Booking", "Enter passenger name")
            return
        if not re.fullmatch(r"[0-9]{11}", phone):
            messagebox.showwarning("Booking", "Phone number must be exactly 11 digits")
            return
        result = self.db.call("sp_book_ticket",
                              (self.schedule[0], name, phone, self.seat, 0))
        messagebox.showinfo("Booked", f"Ticket booked and saved in MySQL.\nBooking ID: {result[4]}")
        self.name_entry.delete(0, "end")
        self.phone_entry.delete(0, "end")
        self.load_trips()

    # ---------------- Tickets ----------------
    def build_tickets_tab(self):
        tab = self.new_tab("Tickets")
        bar = ttk.Frame(tab)
        bar.pack(fill="x")
        ttk.Label(bar, text="Search name / phone / ID").pack(side="left")
        self.search_entry = ttk.Entry(bar, width=28)
        self.search_entry.pack(side="left", padx=5)
        self.search_entry.bind("<Return>", lambda e: self.load_tickets())
        ttk.Button(bar, text="Search", command=self.load_tickets).pack(side="left")
        ttk.Button(bar, text="Cancel ticket", command=self.cancel_ticket).pack(side="right")
        ttk.Button(bar, text="Save ticket", command=self.save_ticket).pack(side="right", padx=5)
        frame, self.tickets = make_table(tab, [
            ("ID", 45), ("Name", 130), ("Phone", 105), ("From", 90), ("To", 90),
            ("Bus", 85), ("Departure", 135), ("Seat", 45), ("Fare", 75),
            ("Status", 85), ("Booked at", 135)], 20)
        frame.pack(fill="both", expand=True, pady=8)

    def load_tickets(self):
        text = self.search_entry.get().strip()
        like = f"%{text}%"
        fill(self.tickets, self.db.query(
            "SELECT * FROM v_booking_details WHERE full_name LIKE %s OR phone LIKE %s "
            "OR CAST(booking_id AS CHAR) = %s ORDER BY booking_id DESC",
            (like, like, text)))

    def selected_ticket(self):
        selected = self.tickets.selection()
        if not selected:
            messagebox.showwarning("Tickets", "Select a ticket first")
            return None
        # read from the database so phone numbers keep their leading zeros
        booking_id = self.tickets.item(selected[0], "values")[0]
        return self.db.query("SELECT * FROM v_booking_details WHERE booking_id=%s",
                             (booking_id,))[0]

    def cancel_ticket(self):
        ticket = self.selected_ticket()
        if ticket and messagebox.askyesno("Cancel", f"Cancel booking {ticket[0]}?"):
            self.db.call("sp_cancel_ticket", (ticket[0],))
            self.load_tickets()

    def save_ticket(self):
        ticket = self.selected_ticket()
        if not ticket:
            return
        path = filedialog.asksaveasfilename(defaultextension=".txt",
                                            initialfile=f"ticket_{ticket[0]}.txt")
        if not path:
            return
        labels = ["Booking ID", "Passenger", "Phone", "From", "To", "Bus",
                  "Departure", "Seat", "Fare (Rs.)", "Status", "Booked at"]
        with open(path, "w", encoding="utf-8") as file:
            file.write("========== BUS TICKET ==========\n")
            for label, value in zip(labels, ticket):
                file.write(f"{label:<12}: {value}\n")
        messagebox.showinfo("Saved", "Ticket saved")

    # ---------------- Schedules ----------------
    def build_schedule_tab(self):
        tab = self.new_tab("Schedules")
        box, self.schedule_fields = make_form(tab, "Add schedule", [
            ("Bus", []), ("Route", []),
            ("Departure (YYYY-MM-DD HH:MM)", None),
            ("Arrival (YYYY-MM-DD HH:MM)", None),
            ("Fare", None)], "Add", self.add_schedule)
        box.pack(fill="x")
        frame, self.all_trips = make_table(tab, [
            ("ID", 45), ("Bus", 90), ("Type", 85), ("From", 100), ("To", 100),
            ("Departure", 140), ("Arrival", 140), ("Fare", 80),
            ("Seats", 60), ("Left", 60)], 18)
        frame.pack(fill="both", expand=True, pady=8)

    def add_schedule(self):
        bus, route, departure, arrival, fare = [w.get().strip() for w in self.schedule_fields]
        if not all((bus, route, departure, arrival, fare)):
            raise ValueError("Fill in all fields")
        departure = datetime.strptime(departure, "%Y-%m-%d %H:%M")
        arrival = datetime.strptime(arrival, "%Y-%m-%d %H:%M")
        if departure <= datetime.now():
            raise ValueError("Departure must be in the future")
        bus_id, route_id = bus.split(":")[0], route.split(":")[0]
        # a bus cannot be on two trips at the same time
        if self.db.query("SELECT 1 FROM schedules WHERE bus_id=%s "
                         "AND departure < %s AND arrival > %s LIMIT 1",
                         (bus_id, arrival, departure)):
            raise ValueError("This bus already has a trip during that time")
        new_id = self.db.execute("INSERT INTO schedules (bus_id, route_id, departure, arrival, fare) "
                        "VALUES (%s,%s,%s,%s,%s)",
                        (bus_id, route_id, departure, arrival, float(fare)))
        self.refresh()
        messagebox.showinfo("Schedules", f"Schedule saved in table 'schedules' (ID {new_id})")

    # ---------------- Buses and Routes ----------------
    def build_fleet_tab(self):
        tab = self.new_tab("Buses & Routes")
        box, self.bus_fields = make_form(tab, "Add bus", [
            ("Bus number", None), ("Type", ["Standard", "AC", "Sleeper", "Executive"]),
            ("Total seats (1-60)", None)], "Add bus", self.add_bus)
        box.pack(fill="x")
        frame, self.buses = make_table(tab, [
            ("ID", 60), ("Number", 150), ("Type", 150), ("Seats", 100)], 7)
        frame.pack(fill="x", pady=8)

        box, self.route_fields = make_form(tab, "Add route", [
            ("From", None), ("To", None), ("Distance (km)", None)],
            "Add route", self.add_route)
        box.pack(fill="x")
        frame, self.routes = make_table(tab, [
            ("ID", 60), ("From", 150), ("To", 150), ("Distance (km)", 100)], 7)
        frame.pack(fill="x", pady=8)

    def add_bus(self):
        number, kind, seats = [w.get().strip() for w in self.bus_fields]
        if not all((number, kind, seats)):
            raise ValueError("Fill in all fields")
        new_id = self.db.execute("INSERT INTO buses (bus_number, bus_type, total_seats) "
                        "VALUES (%s,%s,%s)", (number, kind, int(seats)))
        self.refresh()
        messagebox.showinfo("Buses", f"Bus saved in table 'buses' (ID {new_id})")

    def add_route(self):
        source, destination, distance = [w.get().strip() for w in self.route_fields]
        if not all((source, destination, distance)):
            raise ValueError("Fill in all fields")
        new_id = self.db.execute("INSERT INTO routes (source, destination, distance_km) "
                        "VALUES (%s,%s,%s)", (source, destination, int(distance)))
        self.refresh()
        messagebox.showinfo("Routes", f"Route saved in table 'routes' (ID {new_id})")

    # ---------------- Reports ----------------
    def build_report_tab(self):
        tab = self.new_tab("Reports")
        self.totals = ttk.Label(tab, font=("Segoe UI", 14, "bold"))
        self.totals.pack(anchor="w", pady=(0, 8))
        frame, self.report = make_table(tab, [
            ("From", 200), ("To", 200), ("Tickets sold", 150), ("Revenue (Rs.)", 180)], 18)
        frame.pack(fill="both", expand=True)

    # ---------------- reload data ----------------
    def refresh(self):
        cities = self.db.query("SELECT source FROM routes UNION "
                               "SELECT destination FROM routes ORDER BY 1")
        self.from_box["values"] = self.to_box["values"] = [c[0] for c in cities]
        self.load_trips()
        self.load_tickets()
        fill(self.all_trips, self.db.query(
            "SELECT * FROM v_schedule_details ORDER BY departure DESC"))

        buses = self.db.query("SELECT * FROM buses ORDER BY bus_id")
        routes = self.db.query("SELECT * FROM routes ORDER BY route_id")
        fill(self.buses, buses)
        fill(self.routes, routes)
        self.schedule_fields[0]["values"] = [f"{b[0]}: {b[1]} ({b[2]})" for b in buses]
        self.schedule_fields[1]["values"] = [f"{r[0]}: {r[1]} -> {r[2]}" for r in routes]

        fill(self.report, self.db.query(
            "SELECT source, destination, COUNT(*), SUM(fare_paid) FROM v_booking_details "
            "WHERE status='BOOKED' GROUP BY source, destination ORDER BY 4 DESC"))
        count, revenue = self.db.query(
            "SELECT COUNT(*), IFNULL(SUM(fare_paid),0) FROM bookings "
            "WHERE status='BOOKED'")[0]
        self.totals.config(text=f"Tickets sold: {count}     Total revenue: Rs. {revenue}")


if __name__ == "__main__":
    app = App()
    if app.ready:
        app.mainloop()
