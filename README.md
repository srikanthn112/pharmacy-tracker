# pharmacy-tracker

A lightweight **Smart Pharmacy & Medical Warehouse Expiry Tracker** built with Python, SQLite, and HTML. Designed for day-to-day pharmacy operations to monitor medicine inventory, flag upcoming expirations, and record daily sales without requiring a cloud subscription.

---

## Features

- **Inventory Management:** Add, update, search, and remove medicine batches with stock quantities, batch numbers, and unit prices.
- **Expiry Tracking & Alerts:** Automatically flags expired stock and highlights medicines approaching their expiry date so batches can be prioritized or returned in time.
- **Daily Sales Logging:** Record customer sales, automatically deduct sold quantities from current stock, and review daily transaction totals.
- **Local-First Storage:** Uses SQLite for zero-configuration, offline-capable data persistence.
- **Simple Web Interface:** Clean HTML dashboard built for quick data entry at the counter.

---

## Tech Stack

- **Backend:** Python 3.10+
- **Database:** SQLite3
- **Frontend:** HTML5, CSS3, JavaScript

---

## Project Structure

```text
pharmacy-tracker/
├── app.py               # Main application entry point & routes
├── database.py          # SQLite connection & table initialization
├── pharmacy.db          # Local SQLite database (auto-generated)
├── requirements.txt     # Python dependencies
├── templates/           # HTML templates for the dashboard
└── static/              # CSS and client-side JS files
```

---

## Getting Started

### Prerequisites

- Python 3.10 or higher
- Git

### Installation

1. **Clone the repository**
   ```bash
   git clone [https://github.com/srikanthn112/pharmacy-tracker.git](https://github.com/srikanthn112/pharmacy-tracker.git)
   cd pharmacy-tracker
   ```

2. **Create and activate a virtual environment**
   ```powershell
   python -m venv venv
   .\venv\Scripts\Activate.ps1
   ```

3. **Install dependencies**
   ```bash
   pip install -r requirements.txt
   ```

4. **Run the application**
   ```bash
   python app.py
   ```

5. **Open in your browser**
   Navigate to `http://127.0.0.1:5000` (or the port configured in `app.py`).

---

## Usage

1. **Add Stock:** Enter the medicine name, batch number, quantity, price, and expiry date.
2. **Monitor Expiries:** Check the dashboard's expiry alerts section to review items expiring within the next 30–90 days.
3. **Log Sales:** Select medicines during checkout to record a sale and automatically update remaining inventory.

---

## Roadmap

- [ ] Export monthly stock and sales reports to CSV/Excel
- [ ] Low-stock threshold notifications
- [ ] Barcode scanner support for faster billing
- [ ] Automated local database backups

---

## License

This project is licensed under the MIT License.
