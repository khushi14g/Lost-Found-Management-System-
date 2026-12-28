# Smart Campus Lost & Found Management System (Using AI/ML)

A complete, functional, AI/ML-powered campus web application built with **Python**, **Flask (Jinja2 + modern custom CSS/JS)**, **SQLAlchemy (MySQL + local SQLite dev fallback)**, **Scikit-learn (TF-IDF + Cosine Similarity)**, and **OpenCV visual embeddings (with pretrained MobileNetV2 auto-activation when weights are cached)**. *(The earlier Streamlit UI `app.py` is also preserved as an alternative interface.)*

> **Privacy & Verification Principle:**
> A similarity score **never** proves ownership. Every AI-flagged match goes through a **mandatory Admin Verification Workflow** with private clue review and a 6-character handover code before items are marked `RETURNED`.

---

## Features Implemented (Phases 1–12)

- **14 Complete Streamlit Pages:** Home Dashboard, Student Registration, Student Login, Student Dashboard, Report Lost Item, Report Found Item, My Lost Reports, My Found Reports, AI Matching Results, Notifications, Admin Dashboard, Admin Verification Panel, Item Return Confirmation, About Project.
- **Secure Authentication & RBAC:** Salted `bcrypt` password hashing, idle session timeout, strict `STUDENT` vs. `ADMIN` route access, and privacy-masked contact info (unlocked only after Admin approval).
- **7 Relational Database Tables (SQLAlchemy 2.x):** `users`, `lost_items`, `found_items`, `potential_matches`, `notifications`, `verification_records`, `handover_records`.
- **Automatic AI/ML Matching Engine:**
  - Text matching: Word + Character n-gram **TF-IDF + Cosine Similarity** weighted across Category (`20%`), Name & Brand (`20%`), Description (`25%`), Colour (`10%`), Location (`15%`), and Date Proximity (`10%`).
  - Image matching: **Pretrained MobileNetV2** (Keras / PyTorch when ImageNet weights are cached/available) with an honest, deterministic **OpenCV visual-embedding fallback** (HSV 3D colour histogram + 2×2 spatial colour + Sobel edge-orientation cosine similarity) for offline environments.
  - Explainable human-readable match reasons + mandatory non-ownership disclaimer.
- **Mandatory Admin Verification Workflow:** Approve, Reject, or Request More Info (with student response & full audit trail).
- **Persistent In-App Notifications:** Real DB records for Students & Admins (unread badge in sidebar, mark single/all read).
- **Secure Handover & Return Confirmation:** Random 6-character verification code verified by Admin; marks both Lost and Found items `RETURNED` and logs handover history.
- **Search, Filters & Analytics:** Search/category/status filters across reports; category, hotspot, match-status, and item-status charts on Admin Dashboard.
- **Safe File Uploads:** Extension/size validation, real image verification + Pillow re-encoding, UUID filenames inside `uploads/`, and path-traversal protection.

---

## System Architecture

```mermaid
flowchart TD
    U["Student / Admin Browser"] --> UI["Streamlit UI Layer (ui/pages & ui/components)"]
    UI --> AUTH["Auth & RBAC Layer (auth/)"]
    UI --> SVC["Service Layer (services/)"]
    SVC --> ML["AI/ML Matching Engine (ml_engine/)"]
    SVC --> UTILS["Validators & Safe Uploads (utils/)"]
    SVC --> DB["SQLAlchemy ORM (database/)"]
    DB --> STORE["MySQL (Configured) / SQLite (Local Fallback)"]
```

---

## Installation & Running Locally

### 1. Install Dependencies
```powershell
pip install -r requirements.txt
```

### 2. Choose Database Backend

**Option A — Zero-Setup Local Development (SQLite Fallback)**  
If `.env` has no MySQL credentials, the app automatically uses `data/campus_lost_found.db` with foreign keys enabled so you can run everything right away.

**Option B — MySQL (Production / Viva Target)**  
```powershell
pip install pymysql cryptography
copy .env.example .env
# Edit .env with your real DB_HOST, DB_PORT, DB_NAME, DB_USER, DB_PASSWORD
```
Create the empty MySQL database first:
```sql
CREATE DATABASE campus_lost_found CHARACTER SET utf8mb4 COLLATE utf8mb4_unicode_ci;
```

### 3. Seed Realistic Sample Data (Optional)
You can click **"Load Sample Campus Data"** right on the Login page, or run:
```powershell
python -m database.seed
```
Local demo accounts (override Admin credentials via `.env`):
- **Admin:** `admin@campus.edu` / `Admin@12345`
- **Students:** `aarav@campus.edu`, `priya@campus.edu`, `rohan@campus.edu`, `sneha@campus.edu` (Password: `Student@123`)

### 4. Run the Flask Web App (Recommended)
```powershell
python flask_app.py
```
Then open **http://127.0.0.1:5000** in your browser.

*(Optional legacy Streamlit UI: `streamlit run app.py`)*

---

## Running Automated Tests

```powershell
python -m unittest discover -s tests -v
```
Tests verify Phase 1 architecture/config, TF-IDF + image similarity matching, security/upload validation, and the complete end-to-end Lost → Found → AI Match → More Info → Approval → Handover → `RETURNED` workflow.

---

## Deployment Notes (Streamlit Cloud)
1. Push repository to GitHub (`.env` and user uploads are already excluded by `.gitignore`).
2. Add secrets (`DB_HOST`, `DB_PORT`, `DB_NAME`, `DB_USER`, `DB_PASSWORD`, `SECRET_KEY`, `ADMIN_EMAIL`, `ADMIN_INITIAL_PASSWORD`) in **Streamlit Cloud → App Settings → Secrets**.
3. Set entry point file to `app.py`.

See [PROJECT_TRACKER.md](PROJECT_TRACKER.md) for the complete phase-by-phase verification status.
