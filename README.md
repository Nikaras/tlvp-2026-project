# Τεχνολογία Λογισμικού Βασισμένη σε Πρότυπα (2026–2027)

* **Φοιτητής:** Νικόλαος Βασιλαντωνάκης (**ΑΜ:** Π23259)
* **Διδάσκων:** Καθ. Ευάγγελος Σακκόπουλος
* **Αποθετήριο GitHub:** https://github.com/Nikaras/tlvp-2026-project

---

## Live Cloud Deployments (Render + Neon PostgreSQL Frankfurt)

| Θέμα | Εφαρμογή | Live URL | Βάση Δεδομένων |
| :--- | :--- | :--- | :--- |
| **Θέμα 1** | Collab Portal (Ομάδες εργαστηρίων, ICONIX, SOLID & 6 Design Patterns) | https://tlvp-portal.onrender.com | Neon PostgreSQL (`portal_db`) |
| **Θέμα 2** | Todo REST API (FastAPI, JWT, TDD & OpenAPI 3.1.0 / Swagger UI) | https://tlvp-todo-api.onrender.com | Neon PostgreSQL (`todo_db`) |

> *Σημείωση:* Στο δωρεάν πλάνο του Render, το πρώτο αίτημα μετά από αδράνεια ενδέχεται να χρειαστεί 20–40 δευτερόλεπτα (cold start). Η ρίζα `/` του Todo API ανακατευθύνει αυτόματα στο διαδραστικό Swagger UI (`/docs`).

---

## Δομή Αποθετηρίου

```text
tlvp-2026/
├── portal/                           # Θέμα 1: Collab Portal (Flask, SSE, GitHub OAuth 2.0)
│   ├── collab/                       # domain, categories, events, identity, repositories, postgres_repositories, services, web, ui
│   └── tests/                        # 93/93 pytest (InMemory, SQLite & Neon PostgreSQL)
├── todo-api/                         # Θέμα 2: Todo REST API (FastAPI, JWT, 12 endpoints)
│   ├── demo_httpie.ps1               # Σενάριο δοκιμής και των 12 endpoints + 401 μετά το logout
│   └── tests/                        # 27/27 pytest (TDD χωρίς βάση + Neon PostgreSQL)
└── docs/
    ├── TLVP_2026-2027_Report_P23259.pdf   # Τελική Αναφορά Σχεδίασης, Πρότυπα, User Manual & OpenAPI
    ├── openapi.json                       # Εξαγμένο σχήμα OpenAPI 3.1.0 του Todo REST API
    ├── report_section_b.md                # Ενότητα Β (ICONIX & UML)
    ├── report_section_c.md                # Ενότητα Γ (6 Design Patterns & 5 αρχές SOLID)
    ├── user_manual.md                     # Ενότητα Δ (Εγχειρίδιο Χρήστη)
    ├── screenshots/                       # 5 screenshots (Portal, Messenger/SSE, Swagger UI, HTTPie)
    └── uml/                               # 15 διαγράμματα PlantUML (.puml), εξαγωγές (.png/.svg) & use_cases_spec.md
```

---

## Πρότυπα Σχεδίασης & Αρχές SOLID (Θέμα 1)

* **6 Πρότυπα Σχεδίασης:** Factory Method (με πολυμορφισμό συνομιλιών χωρίς `if`/`isinstance`), Observer (`NotificationCenter`, `Inbox` pull & `LiveStreams` push SSE), Composite (`CategoryComponent`/`Category`/`CategoryGroup`), Visitor (`PostCountVisitor`, `OutlineVisitor`, `TreeJsonVisitor`), Adapter (`GitHubAdapter`, `GoogleAdapter`, `HttpGitHubClient`) και Repository (`InMemory*`, `Sqlite*`, `Postgres*`).
* **5 Αρχές SOLID:** SRP, OCP, LSP, ISP και DIP με Dependency Injection και ενιαίο Composition Root (`build_services()`).

---

## Τοπική Εκτέλεση & Έλεγχοι Ποιότητας

### Θέμα 1 — Collab Portal (`portal/`)
```powershell
cd portal
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements.txt
pytest -q          # 93 passed
mypy --strict      # 0 issues
flask --app collab.web run --port 5001
```

### Θέμα 2 — Todo REST API (`todo-api/`)
```powershell
cd todo-api
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements.txt
pytest -q          # 27 passed
mypy --strict      # 0 issues
uvicorn app.main:app --reload --port 8000
# Σε δεύτερο τερματικό:
.\demo_httpie.ps1
```
