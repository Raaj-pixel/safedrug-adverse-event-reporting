# SafeDrug — Drug Safety & Adverse Event Reporting System

A Flask + MySQL portfolio application that demonstrates adverse event intake, role-based case review, status tracking, audit history and CSV safety reporting. Uses synthetic data only.

## Features
- Role-based login: Admin, Reporter, Safety Reviewer
- Submit adverse event reports with validation
- Unique case IDs and case search/filtering
- Separate reporter severity and reviewer seriousness fields
- Review workflow: Submitted → Under Review / Information Required / Closed
- Reviewer notes and case audit history
- Dashboard metrics and CSV export
- Admin user creation

## Stack
Python, Flask, Flask-SQLAlchemy, MySQL (PyMySQL), Pandas, Jinja, HTML, CSS.

## Run locally
1. Install Python 3.10+ and MySQL.
2. Create a MySQL database:
   ```sql
   CREATE DATABASE safedrug CHARACTER SET utf8mb4 COLLATE utf8mb4_unicode_ci;
   ```
3. Create and activate a virtual environment:
   ```bash
   python -m venv .venv
   # Windows
   .venv\Scripts\activate
   # macOS/Linux
   source .venv/bin/activate
   ```
4. Install packages:
   ```bash
   pip install -r requirements.txt
   ```
5. Copy `.env.example` to `.env`, update `DATABASE_URL` and set a strong `SECRET_KEY`.
   Example: `mysql+pymysql://root:YOUR_PASSWORD@localhost/safedrug`
6. Initialize tables and demo users:
   ```bash
   flask --app app init-db
   ```
7. Start:
   ```bash
   flask --app app run --debug
   ```
8. Visit http://127.0.0.1:5000

## Demo accounts
- Admin: `admin@safedrug.local` / `Admin123!`
- Reporter: `reporter@safedrug.local` / `Reporter123!`
- Safety Reviewer: `reviewer@safedrug.local` / `Reviewer123!`

Change demo passwords and secret key before any deployment. Demo credentials are for local development only.

## Important limitations
This is an educational prototype, not a validated pharmacovigilance system and not suitable for real patient data or regulatory submissions. It does not implement regulatory case standards, electronic signatures, validated audit-trail controls, privacy compliance, or medical decision-making. Do not upload real personal or health information.
