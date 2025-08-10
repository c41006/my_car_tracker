# My Car Tracker (Single Vehicle)

Track one car: profile (options/packages), maintenance (with receipts), events (washes, trips, etc.), and a photo gallery.

## Features
- Single vehicle profile: trim, color, VIN/plate, options, packages, purchase info, notes
- Maintenance log with attachments + CSV export; charts on dashboard
- Events log (wash, trip, detail, show, fuel, other) with attachments
- Photo gallery with captions and taken dates
- SQLite database + local uploads

## Quickstart (macOS/Linux/Windows WSL)
```bash
python3 -m venv .venv
source .venv/bin/activate          # Windows: .venv\Scripts\activate
pip install -r requirements.txt
flask --app app init-db            # one-time
flask --app app run --debug
```
Open http://127.0.0.1:5000

## Notes
- Uploads go to `uploads/` by default. Set `UPLOAD_DIR` env var to change.
- Max upload per request ~25MB (tweak in `app.py`).
- Backup: copy `car_maint.db` and the `uploads/` folder.
