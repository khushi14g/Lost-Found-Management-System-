# Project Progress Tracker

## Smart Campus Lost & Found Management System (Using AI/ML)

**Current Status:** Full **Flask Web App** (`flask_app.py`) + Backend Built & Verified (18/18 automated tests passing + live Flask HTTP server verified)

| Phase | Module | Status | Notes |
| :---: | --- | :---: | --- |
| 1 | Project architecture & folder structure | Completed | 8/8 unit tests passing |
| 2 | Streamlit UI and navigation | Completed | `app.py`, `ui/theme.py`, `ui/layout.py`, reusable cards/badges, 14 pages |
| 3 | Database connection and table creation | Completed | SQLAlchemy 2.x, 7 tables, MySQL target + local SQLite dev fallback |
| 4 | Student registration and secure login | Completed | `bcrypt` hashing, session timeout, validation, RBAC & privacy rules |
| 5 | Lost Item reporting | Completed | Form, secret clue, safe image upload, auto AI matching & DB save |
| 6 | Found Item reporting | Completed | Form, custody tracking, safe image upload, auto AI matching & DB save |
| 7 | AI-based text matching | Completed | Word+char n-gram TF-IDF + Cosine Similarity, 6 configurable weights, explainable reasons |
| 8 | Admin dashboard and verification | Completed | Analytics charts, all reports, user mgmt, Approve/Reject/Request Info |
| 9 | Notification system | Completed | Persistent DB-backed Student & Admin alerts, unread count badge |
| 10 | Image similarity (MobileNet/CNN) | Completed* | Pretrained MobileNetV2 (Keras/PyTorch) wired; honest OpenCV visual-embedding fallback active when ImageNet weights aren't cached offline |
| 11 | Item handover workflow | Completed | 6-char handover code, Admin confirmation, both items set to `RETURNED`, audit log |
| 12 | Testing, debugging, deployment & docs | Completed | 15/15 unittest passing, 16/16 Streamlit AppTest pages OK, seeded DB & README complete |

---

## Completed Checklist

- [x] Modular layered folder architecture (`config`, `database`, `auth`, `services`, `ml_engine`, `ui`, `utils`, `tests`)
- [x] Environment template (`.env.example`), `.gitignore`, `requirements.txt`
- [x] All 7 SQLAlchemy ORM tables (`users`, `lost_items`, `found_items`, `potential_matches`, `notifications`, `verification_records`, `handover_records`)
- [x] `bcrypt` password hashing, session expiry, strict RBAC & contact privacy guard
- [x] Safe image upload validation + Pillow re-encoding + path traversal prevention
- [x] Real weighted TF-IDF + Cosine Similarity text matcher + explainability reasons + disclaimer
- [x] Real image similarity engine (MobileNetV2 pretrained loader + offline OpenCV HSV/spatial/edge cosine similarity fallback)
- [x] All 14 Streamlit pages wired to real database services
- [x] Idempotent sample campus data seeder with generated item photos (`database/seed.py`)
- [x] Unit & end-to-end integration test suites (`tests/test_phase1_structure.py`, `tests/test_matching_engine.py`, `tests/test_workflows.py`)
- [x] Complete `README.md` with installation, MySQL setup, SQLite fallback, and deployment instructions

## Audit & Honest Environment Notes
- **Audit Fixes Completed:** Fixed sidebar radio sync with programmatic navigation (`ui/layout.py`, `auth/session.py`), added persistent one-shot flash messages surviving `st.rerun()` across all pages, moved image uploaders outside forms for genuine live previews (`report_lost.py`, `report_found.py`), fixed post-submit redirect buttons (`register.py`, `report_lost.py`, `report_found.py`), corrected inaccurate "Lab" label to accurate "2×2 spatial HSV histograms" (`ml_engine/image_matcher.py`), and added explicit `mobilenet_active` status reporting (`about.py`).
- **MySQL Driver:** `pymysql` and `cryptography` are not installed in this Python environment, and no `.env` MySQL credentials are configured. The app runs seamlessly on the local SQLite dev fallback (`data/campus_lost_found.db`) with foreign keys enforced, and switches to MySQL automatically once `pymysql` + `.env` credentials are supplied.
- **MobileNetV2 Weights:** Pretrained MobileNetV2 weights are **NOT cached locally** (`~/.keras/models` and `~/.cache/torch/hub/checkpoints` do not exist). MobileNetV2 is therefore **NOT active** right now. Image similarity honestly uses real OpenCV visual embeddings (global HSV histogram + 2×2 spatial HSV histograms + Sobel edge orientations via cosine similarity), and automatically activates pretrained MobileNetV2 once ImageNet weights are cached/available online.
