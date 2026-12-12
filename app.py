import os, csv, io
from datetime import datetime, date
from functools import wraps
from flask import Flask, render_template, request, redirect, url_for, flash, session, send_file
from flask_sqlalchemy import SQLAlchemy
from werkzeug.security import generate_password_hash, check_password_hash
from dotenv import load_dotenv
import pandas as pd

load_dotenv()
app = Flask(__name__)
app.config["SECRET_KEY"] = os.getenv("SECRET_KEY", "dev-only-change-this-secret")
app.config["SQLALCHEMY_DATABASE_URI"] = os.getenv("DATABASE_URL", "sqlite:///safedrug_dev.db")
app.config["SQLALCHEMY_TRACK_MODIFICATIONS"] = False
db = SQLAlchemy(app)

class User(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    name = db.Column(db.String(100), nullable=False)
    email = db.Column(db.String(160), unique=True, nullable=False)
    password_hash = db.Column(db.String(255), nullable=False)
    role = db.Column(db.String(30), nullable=False, default="Reporter")

class SafetyCase(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    case_code = db.Column(db.String(30), unique=True, nullable=False)
    reporter_id = db.Column(db.Integer, db.ForeignKey("user.id"), nullable=False)
    patient_ref = db.Column(db.String(50), nullable=False)
    drug_name = db.Column(db.String(150), nullable=False)
    dose = db.Column(db.String(80))
    reaction = db.Column(db.String(180), nullable=False)
    event_description = db.Column(db.Text, nullable=False)
    onset_date = db.Column(db.Date)
    report_date = db.Column(db.Date, default=date.today)
    reporter_severity = db.Column(db.String(30), nullable=False)
    reviewer_seriousness = db.Column(db.String(30), default="Not assessed")
    status = db.Column(db.String(40), default="Submitted")
    reviewer_notes = db.Column(db.Text)
    reviewer_id = db.Column(db.Integer, db.ForeignKey("user.id"))
    created_at = db.Column(db.DateTime, default=datetime.utcnow)

class AuditLog(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    user_id = db.Column(db.Integer, db.ForeignKey("user.id"))
    case_id = db.Column(db.Integer, db.ForeignKey("safety_case.id"))
    action = db.Column(db.String(200), nullable=False)
    created_at = db.Column(db.DateTime, default=datetime.utcnow)

def current_user():
    return db.session.get(User, session.get("user_id")) if session.get("user_id") else None

@app.context_processor
def inject_user():
    return {"current_user": current_user()}

def login_required(fn):
    @wraps(fn)
    def wrapper(*args, **kwargs):
        if not current_user():
            return redirect(url_for("login"))
        return fn(*args, **kwargs)
    return wrapper

def roles_required(*roles):
    def deco(fn):
        @wraps(fn)
        def wrapper(*args, **kwargs):
            u = current_user()
            if not u: return redirect(url_for("login"))
            if u.role not in roles:
                flash("You do not have permission to perform that action.", "error")
                return redirect(url_for("dashboard"))
            return fn(*args, **kwargs)
        return wrapper
    return deco

def audit(action, case_id=None):
    db.session.add(AuditLog(user_id=current_user().id, case_id=case_id, action=action))
    db.session.commit()

@app.route("/")
def home():
    return redirect(url_for("dashboard") if current_user() else url_for("login"))

@app.route("/login", methods=["GET", "POST"])
def login():
    if request.method == "POST":
        u = User.query.filter_by(email=request.form.get("email","").lower().strip()).first()
        if u and check_password_hash(u.password_hash, request.form.get("password","")):
            session["user_id"] = u.id
            flash(f"Welcome, {u.name}.")
            return redirect(url_for("dashboard"))
        flash("Invalid email or password.", "error")
    return render_template("login.html")

@app.route("/logout")
def logout():
    session.clear()
    return redirect(url_for("login"))

@app.route("/dashboard")
@login_required
def dashboard():
    query = SafetyCase.query
    if current_user().role == "Reporter":
        query = query.filter_by(reporter_id=current_user().id)
    cases = query.order_by(SafetyCase.created_at.desc()).limit(8).all()
    total = query.count()
    pending = query.filter(SafetyCase.status.in_(["Submitted","Under Review","Information Required"])).count()
    serious = query.filter(SafetyCase.reviewer_seriousness == "Serious").count()
    closed = query.filter_by(status="Closed").count()
    by_status = db.session.query(SafetyCase.status, db.func.count(SafetyCase.id)).group_by(SafetyCase.status).all()
    return render_template("dashboard.html", cases=cases, total=total, pending=pending, serious=serious, closed=closed, by_status=by_status)

@app.route("/cases/new", methods=["GET", "POST"])
@login_required
@roles_required("Reporter", "Admin")
def new_case():
    if request.method == "POST":
        required = ["patient_ref","drug_name","reaction","event_description","reporter_severity"]
        if any(not request.form.get(k,"").strip() for k in required):
            flash("Please complete all required fields.", "error")
            return render_template("new_case.html")
        onset = None
        if request.form.get("onset_date"):
            try: onset = datetime.strptime(request.form["onset_date"], "%Y-%m-%d").date()
            except ValueError:
                flash("Enter a valid onset date.", "error")
                return render_template("new_case.html")
        c = SafetyCase(
            case_code="ADR-"+datetime.utcnow().strftime("%y%m%d%H%M%S%f")[-12:],
            reporter_id=current_user().id, patient_ref=request.form["patient_ref"].strip(),
            drug_name=request.form["drug_name"].strip(), dose=request.form.get("dose","").strip(),
            reaction=request.form["reaction"].strip(), event_description=request.form["event_description"].strip(),
            onset_date=onset, reporter_severity=request.form["reporter_severity"], status="Submitted"
        )
        db.session.add(c); db.session.commit()
        audit("Submitted a new adverse event report", c.id)
        flash(f"Case {c.case_code} submitted successfully.")
        return redirect(url_for("case_detail", case_id=c.id))
    return render_template("new_case.html")

@app.route("/cases")
@login_required
def cases():
    q = SafetyCase.query
    if current_user().role == "Reporter": q = q.filter_by(reporter_id=current_user().id)
    term = request.args.get("q","").strip()
    if term:
        q = q.filter(db.or_(SafetyCase.case_code.ilike(f"%{term}%"), SafetyCase.drug_name.ilike(f"%{term}%"), SafetyCase.reaction.ilike(f"%{term}%")))
    status = request.args.get("status","")
    if status: q = q.filter_by(status=status)
    items = q.order_by(SafetyCase.created_at.desc()).all()
    return render_template("cases.html", cases=items, q=term, selected_status=status)

@app.route("/cases/<int:case_id>")
@login_required
def case_detail(case_id):
    c = db.get_or_404(SafetyCase, case_id)
    if current_user().role == "Reporter" and c.reporter_id != current_user().id:
        flash("You cannot view another reporter's case.", "error"); return redirect(url_for("cases"))
    logs = AuditLog.query.filter_by(case_id=c.id).order_by(AuditLog.created_at.desc()).all()
    return render_template("case_detail.html", case=c, logs=logs)

@app.route("/cases/<int:case_id>/review", methods=["POST"])
@login_required
@roles_required("Safety Reviewer","Admin")
def review_case(case_id):
    c = db.get_or_404(SafetyCase, case_id)
    status = request.form.get("status")
    allowed = ["Under Review","Information Required","Closed"]
    if status not in allowed:
        flash("Invalid status selected.", "error"); return redirect(url_for("case_detail", case_id=c.id))
    c.status = status
    c.reviewer_seriousness = request.form.get("seriousness","Not assessed")
    c.reviewer_notes = request.form.get("reviewer_notes","").strip()
    c.reviewer_id = current_user().id
    db.session.commit()
    audit(f"Updated case review: {status}", c.id)
    flash("Case review updated.")
    return redirect(url_for("case_detail", case_id=c.id))

@app.route("/reports/csv")
@login_required
@roles_required("Safety Reviewer","Admin")
def export_csv():
    q = SafetyCase.query.order_by(SafetyCase.created_at.desc()).all()
    rows = [{"case_code":c.case_code,"drug_name":c.drug_name,"reaction":c.reaction,"reporter_severity":c.reporter_severity,"reviewer_seriousness":c.reviewer_seriousness,"status":c.status,"report_date":c.report_date.isoformat()} for c in q]
    df = pd.DataFrame(rows)
    out = io.BytesIO(); df.to_csv(out, index=False); out.seek(0)
    return send_file(out, mimetype="text/csv", as_attachment=True, download_name="safedrug_safety_report.csv")

@app.route("/admin/users", methods=["GET","POST"])
@login_required
@roles_required("Admin")
def users():
    if request.method == "POST":
        email = request.form.get("email","").lower().strip()
        if User.query.filter_by(email=email).first():
            flash("That email already exists.", "error")
        elif request.form.get("role") not in ["Admin","Reporter","Safety Reviewer"]:
            flash("Invalid role.", "error")
        else:
            u = User(name=request.form["name"].strip(), email=email,
                     password_hash=generate_password_hash(request.form["password"]),
                     role=request.form["role"])
            db.session.add(u); db.session.commit()
            flash("User created.")
    return render_template("users.html", users=User.query.order_by(User.name).all())

@app.cli.command("init-db")
def init_db():
    db.create_all()
    if not User.query.filter_by(email="admin@safedrug.local").first():
        demo = [
            ("Demo Admin","admin@safedrug.local","Admin123!","Admin"),
            ("Demo Reporter","reporter@safedrug.local","Reporter123!","Reporter"),
            ("Demo Reviewer","reviewer@safedrug.local","Reviewer123!","Safety Reviewer")
        ]
        for name,email,pw,role in demo:
            db.session.add(User(name=name,email=email,password_hash=generate_password_hash(pw),role=role))
        db.session.commit()
    print("Database initialized. Demo users created if they did not exist.")

if __name__ == "__main__":
    app.run(debug=True)
