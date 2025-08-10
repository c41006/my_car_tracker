from flask import Flask, render_template, request, redirect, url_for, flash, send_from_directory, send_file, abort
from flask_sqlalchemy import SQLAlchemy
from sqlalchemy import func, extract
from werkzeug.utils import secure_filename
import csv, io, os, datetime, pathlib, uuid

app = Flask(__name__)
BASE_DIR = pathlib.Path(__file__).resolve().parent
UPLOAD_DIR = pathlib.Path(os.getenv("UPLOAD_DIR", str(BASE_DIR / "uploads")))
UPLOAD_DIR.mkdir(parents=True, exist_ok=True)

import os

# Get DB URL from environment variable, default to SQLite for local dev
db_url = os.getenv("DATABASE_URL", "sqlite:///car_maint.db")

# Render’s Postgres URLs start with postgres:// but SQLAlchemy needs postgresql://
if db_url.startswith("postgres://"):
    db_url = db_url.replace("postgres://", "postgresql://", 1)

app.config["SQLALCHEMY_DATABASE_URI"] = db_url
app.config["SQLALCHEMY_TRACK_MODIFICATIONS"] = False

app.config["SQLALCHEMY_TRACK_MODIFICATIONS"] = False
app.config["SECRET_KEY"] = os.getenv("SECRET_KEY", "dev-secret")
app.config["UPLOAD_FOLDER"] = str(UPLOAD_DIR)
app.config["MAX_CONTENT_LENGTH"] = 25 * 1024 * 1024  # 25MB

ALLOWED = {".jpg",".jpeg",".png",".gif",".pdf",".webp",".heic",".heif"}

db = SQLAlchemy(app)

# --- Models ---
class Vehicle(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    nickname = db.Column(db.String(80))
    make = db.Column(db.String(80))
    model = db.Column(db.String(80))
    year = db.Column(db.Integer)
    vin = db.Column(db.String(32))
    plate = db.Column(db.String(32))
    trim = db.Column(db.String(80))
    color = db.Column(db.String(80))
    options = db.Column(db.Text)    # freeform list
    packages = db.Column(db.Text)   # freeform list
    purchase_date = db.Column(db.Date)
    purchase_price = db.Column(db.Float)
    notes = db.Column(db.Text)
    created_at = db.Column(db.DateTime, default=func.now())
    # relationships
    records = db.relationship("Maintenance", backref="vehicle", cascade="all, delete-orphan")
    events = db.relationship("Event", backref="vehicle", cascade="all, delete-orphan")
    photos = db.relationship("Photo", backref="vehicle", cascade="all, delete-orphan")

class Maintenance(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    vehicle_id = db.Column(db.Integer, db.ForeignKey("vehicle.id"), nullable=False)
    service_date = db.Column(db.Date, nullable=False)
    odometer = db.Column(db.Integer)
    category = db.Column(db.String(80), nullable=False)
    title = db.Column(db.String(120), nullable=False)
    notes = db.Column(db.Text)
    cost = db.Column(db.Float)
    shop = db.Column(db.String(120))
    created_at = db.Column(db.DateTime, default=func.now())
    uploads = db.relationship("MaintUpload", backref="record", cascade="all, delete-orphan")

class MaintUpload(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    record_id = db.Column(db.Integer, db.ForeignKey("maintenance.id"), nullable=False)
    filename = db.Column(db.String(255), nullable=False)
    original_name = db.Column(db.String(255), nullable=False)
    uploaded_at = db.Column(db.DateTime, default=func.now())

class Event(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    vehicle_id = db.Column(db.Integer, db.ForeignKey("vehicle.id"), nullable=False)
    event_date = db.Column(db.Date, nullable=False)
    odometer = db.Column(db.Integer)
    category = db.Column(db.String(80), nullable=False) # Wash, Trip, Detail, Show, Other
    title = db.Column(db.String(120), nullable=False)
    description = db.Column(db.Text)
    cost = db.Column(db.Float)
    location = db.Column(db.String(120))
    created_at = db.Column(db.DateTime, default=func.now())
    uploads = db.relationship("EventUpload", backref="event", cascade="all, delete-orphan")

class EventUpload(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    event_id = db.Column(db.Integer, db.ForeignKey("event.id"), nullable=False)
    filename = db.Column(db.String(255), nullable=False)
    original_name = db.Column(db.String(255), nullable=False)
    uploaded_at = db.Column(db.DateTime, default=func.now())

class Photo(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    vehicle_id = db.Column(db.Integer, db.ForeignKey("vehicle.id"), nullable=False)
    filename = db.Column(db.String(255), nullable=False)
    original_name = db.Column(db.String(255), nullable=False)
    caption = db.Column(db.String(200))
    taken_date = db.Column(db.Date)
    uploaded_at = db.Column(db.DateTime, default=func.now())

CATEGORIES_MAIN = ["Oil Change","Tires","Brakes","Fluids","Battery","Engine","Transmission","Suspension","Inspection","Registration","Detailing","Other"]
CATEGORIES_EVT = ["Wash","Trip","Detail","Show","Fuel","Other"]

def parse_date(s):
    return datetime.datetime.strptime(s, "%Y-%m-%d").date() if s else None

def allow(fname):
    return os.path.splitext(fname)[1].lower() in ALLOWED

def save_files(filelist, dest_model, fk_field, fk_value):
    count = 0
    for fs in filelist:
        if not fs or fs.filename == "":
            continue
        if not allow(fs.filename):
            flash(f"Blocked file type: {fs.filename}", "danger")
            continue
        safe = secure_filename(fs.filename)
        ext = os.path.splitext(safe)[1].lower()
        newname = f"{uuid.uuid4().hex}{ext}"
        fs.save(UPLOAD_DIR / newname)
        if dest_model is MaintUpload:
            db.session.add(MaintUpload(record_id=fk_value, filename=newname, original_name=safe))
        elif dest_model is EventUpload:
            db.session.add(EventUpload(event_id=fk_value, filename=newname, original_name=safe))
        elif dest_model is Photo:
            db.session.add(Photo(vehicle_id=fk_value, filename=newname, original_name=safe))
        count += 1
    if count:
        db.session.commit()
        flash(f"Uploaded {count} file(s).", "success")

# --- CLI ---
@app.cli.command("init-db")
def init_db():
    db.create_all()
    # ensure one vehicle row exists
    if not Vehicle.query.first():
        v = Vehicle()
        db.session.add(v)
        db.session.commit()
    print("DB initialized.")

# --- Routes ---
@app.route("/")
def index():
    v = Vehicle.query.first()
    total_maint_cost = db.session.query(func.sum(Maintenance.cost)).scalar() or 0.0
    maint_count = db.session.query(func.count(Maintenance.id)).scalar() or 0
    event_count = db.session.query(func.count(Event.id)).scalar() or 0

    # Monthly spend (maintenance + events costs)
    monthly = db.session.query(
        extract('year', Maintenance.service_date).label('y'),
        extract('month', Maintenance.service_date).label('m'),
        func.sum(Maintenance.cost).label('total')
    ).filter(
        Maintenance.cost.isnot(None)
    ).group_by('y','m').order_by('y','m').all()

    labels = [f"{int(y)}-{int(m):02d}" for y,m,_ in monthly]
    values = [round(float(t or 0),2) for _,_,t in monthly]

    return render_template("index.html", v=v, total_maint_cost=total_maint_cost, maint_count=maint_count,
                           event_count=event_count, monthly_labels=labels, monthly_values=values)

# Profile
@app.route("/profile", methods=["GET","POST"])
def profile():
    v = Vehicle.query.first()
    if request.method == "POST":
        v.nickname = request.form.get("nickname") or None
        v.make = request.form.get("make") or None
        v.model = request.form.get("model") or None
        v.year = int(request.form["year"]) if request.form.get("year") else None
        v.vin = request.form.get("vin") or None
        v.plate = request.form.get("plate") or None
        v.trim = request.form.get("trim") or None
        v.color = request.form.get("color") or None
        v.options = request.form.get("options") or None
        v.packages = request.form.get("packages") or None
        v.purchase_date = parse_date(request.form.get("purchase_date"))
        v.purchase_price = float(request.form["purchase_price"]) if request.form.get("purchase_price") else None
        v.notes = request.form.get("notes") or None
        db.session.commit()
        flash("Profile saved.", "success")
        return redirect(url_for("profile"))
    return render_template("profile.html", v=v)

# Maintenance list
@app.route("/maintenance")
def maintenance_list():
    rows = Maintenance.query.order_by(Maintenance.service_date.desc()).all()
    total_cost = sum([r.cost or 0 for r in rows])
    return render_template("maintenance_list.html", rows=rows, total_cost=total_cost)

@app.route("/maintenance/new", methods=["GET","POST"])
def maintenance_new():
    v = Vehicle.query.first()
    if request.method == "POST":
        r = Maintenance(
            vehicle_id=v.id,
            service_date=parse_date(request.form["service_date"]),
            odometer=int(request.form["odometer"]) if request.form.get("odometer") else None,
            category=request.form["category"],
            title=request.form["title"].strip(),
            notes=request.form.get("notes") or None,
            cost=float(request.form["cost"]) if request.form.get("cost") else None,
            shop=request.form.get("shop") or None
        )
        db.session.add(r)
        db.session.commit()
        save_files(request.files.getlist("files"), MaintUpload, "record_id", r.id)
        return redirect(url_for("maintenance_list"))
    return render_template("maintenance_form.html", row=None, categories=CATEGORIES_MAIN)

@app.route("/maintenance/<int:rid>/edit", methods=["GET","POST"])
def maintenance_edit(rid):
    r = Maintenance.query.get_or_404(rid)
    if request.method == "POST":
        r.service_date = parse_date(request.form["service_date"])
        r.odometer = int(request.form["odometer"]) if request.form.get("odometer") else None
        r.category = request.form["category"]
        r.title = request.form["title"].strip()
        r.notes = request.form.get("notes") or None
        r.cost = float(request.form["cost"]) if request.form.get("cost") else None
        r.shop = request.form.get("shop") or None
        db.session.commit()
        save_files(request.files.getlist("files"), MaintUpload, "record_id", r.id)
        return redirect(url_for("maintenance_list"))
    return render_template("maintenance_form.html", row=r, categories=CATEGORIES_MAIN)

@app.route("/maintenance/<int:rid>/delete", methods=["POST"])
def maintenance_delete(rid):
    r = Maintenance.query.get_or_404(rid)
    # remove files
    for up in r.uploads:
        try: (UPLOAD_DIR / up.filename).unlink(missing_ok=True)
        except Exception: pass
    db.session.delete(r)
    db.session.commit()
    flash("Maintenance deleted.", "success")
    return redirect(url_for("maintenance_list"))

# Events
@app.route("/events")
def events_list():
    rows = Event.query.order_by(Event.event_date.desc()).all()
    total_cost = sum([e.cost or 0 for e in rows])
    return render_template("events_list.html", rows=rows, total_cost=total_cost)

@app.route("/events/new", methods=["GET","POST"])
def events_new():
    v = Vehicle.query.first()
    if request.method == "POST":
        e = Event(
            vehicle_id=v.id,
            event_date=parse_date(request.form["event_date"]),
            odometer=int(request.form["odometer"]) if request.form.get("odometer") else None,
            category=request.form["category"],
            title=request.form["title"].strip(),
            description=request.form.get("description") or None,
            cost=float(request.form["cost"]) if request.form.get("cost") else None,
            location=request.form.get("location") or None
        )
        db.session.add(e)
        db.session.commit()
        save_files(request.files.getlist("files"), EventUpload, "event_id", e.id)
        return redirect(url_for("events_list"))
    return render_template("events_form.html", row=None, categories=CATEGORIES_EVT)

@app.route("/events/<int:eid>/edit", methods=["GET","POST"])
def events_edit(eid):
    e = Event.query.get_or_404(eid)
    if request.method == "POST":
        e.event_date = parse_date(request.form["event_date"])
        e.odometer = int(request.form["odometer"]) if request.form.get("odometer") else None
        e.category = request.form["category"]
        e.title = request.form["title"].strip()
        e.description = request.form.get("description") or None
        e.cost = float(request.form["cost"]) if request.form.get("cost") else None
        e.location = request.form.get("location") or None
        db.session.commit()
        save_files(request.files.getlist("files"), EventUpload, "event_id", e.id)
        return redirect(url_for("events_list"))
    return render_template("events_form.html", row=e, categories=CATEGORIES_EVT)

@app.route("/events/<int:eid>/delete", methods=["POST"])
def events_delete(eid):
    e = Event.query.get_or_404(eid)
    for up in e.uploads:
        try: (UPLOAD_DIR / up.filename).unlink(missing_ok=True)
        except Exception: pass
    db.session.delete(e)
    db.session.commit()
    flash("Event deleted.", "success")
    return redirect(url_for("events_list"))

# Gallery
@app.route("/gallery", methods=["GET","POST"])
def gallery():
    v = Vehicle.query.first()
    if request.method == "POST":
        # upload one or more photos
        files = request.files.getlist("photos")
        count = 0
        for fs in files:
            if not fs or fs.filename == "": continue
            if not allow(fs.filename):
                flash(f"Blocked file type: {fs.filename}", "danger")
                continue
            safe = secure_filename(fs.filename)
            ext = os.path.splitext(safe)[1].lower()
            newname = f"{uuid.uuid4().hex}{ext}"
            fs.save(UPLOAD_DIR / newname)
            ph = Photo(vehicle_id=v.id, filename=newname, original_name=safe)
            db.session.add(ph); count += 1
        if count:
            db.session.commit()
            flash(f"Uploaded {count} photo(s).", "success")
        return redirect(url_for("gallery"))
    photos = Photo.query.order_by(Photo.uploaded_at.desc()).all()
    return render_template("gallery.html", photos=photos)

@app.route("/photo/<int:pid>/edit", methods=["POST"])
def photo_edit(pid):
    ph = Photo.query.get_or_404(pid)
    ph.caption = request.form.get("caption") or None
    ph.taken_date = parse_date(request.form.get("taken_date"))
    db.session.commit()
    return redirect(url_for("gallery"))

@app.route("/photo/<int:pid>/delete", methods=["POST"])
def photo_delete(pid):
    ph = Photo.query.get_or_404(pid)
    try: (UPLOAD_DIR / ph.filename).unlink(missing_ok=True)
    except Exception: pass
    db.session.delete(ph)
    db.session.commit()
    flash("Photo deleted.", "success")
    return redirect(url_for("gallery"))

# Serving uploads securely
@app.route("/uploads/<path:name>")
def serve_upload(name):
    safe = os.path.basename(name)
    path = UPLOAD_DIR / safe
    if not path.exists(): abort(404)
    return send_from_directory(app.config["UPLOAD_FOLDER"], safe, as_attachment=False)

# CSV export of maintenance
@app.route("/maintenance/export.csv")
def export_maint():
    rows = Maintenance.query.order_by(Maintenance.service_date.asc()).all()
    out = io.StringIO()
    w = csv.writer(out)
    w.writerow(["service_date","odometer","category","title","notes","cost","shop"])
    for r in rows:
        w.writerow([r.service_date.isoformat(), r.odometer or "", r.category, r.title, (r.notes or "").replace("\n"," ").strip(), f"{r.cost:.2f}" if r.cost is not None else "", r.shop or ""])
    out.seek(0)
    return send_file(io.BytesIO(out.getvalue().encode("utf-8")), as_attachment=True, download_name="maintenance.csv", mimetype="text/csv")

if __name__ == "__main__":
    with app.app_context():
        db.create_all()
        if not Vehicle.query.first():
            v = Vehicle()
            db.session.add(v); db.session.commit()
    app.run(host="0.0.0.0", port=5000)
