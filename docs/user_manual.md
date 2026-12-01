# Ενότητα Δ: Εγχειρίδιο Χρήστη (User Manual)

Το παρόν εγχειρίδιο καλύπτει την πρόσβαση στις εγκατεστημένες cloud εφαρμογές, την τοπική εγκατάσταση/εκτέλεση και τις πλήρεις ροές χρήσης για το **Θέμα 1 (Collab Portal)** και το **Θέμα 2 (Todo REST API)**.

---

## Δ.1 Σύνδεσμοι Παραγωγής & Αποθετήριο Κώδικα

* **Αποθετήριο GitHub:** `https://github.com/Nikaras/tlvp-2026-project`
* **Θέμα 1 — Collab Portal (Live Render):** `https://tlvp-portal.onrender.com`
* **Θέμα 2 — Todo REST API & Swagger UI (Live Render):** `https://tlvp-todo-api.onrender.com` *(η ρίζα `/` ανακατευθύνει αυτόματα στο διαδραστικό Swagger UI `/docs`)*
* **Εξαγμένο Σχήμα OpenAPI 3.1.0:** `docs/openapi.json` (και live στο `https://tlvp-todo-api.onrender.com/openapi.json`)

> **Σημείωση για το δωρεάν πλάνο Render:** Μετά από περίοδο αδράνειας, το πρώτο αίτημα σε κάθε υπηρεσία ενδέχεται να χρειαστεί 20–40 δευτερόλεπτα (cold start) μέχρι να ενεργοποιηθεί ο server.

---

## Δ.2 Θέμα 1: Εγχειρίδιο Χρήστη — Collab Portal

### 1. Τοπική Εγκατάσταση και Εκτέλεση

**Προαπαιτούμενα:** Python 3.12+ (δοκιμασμένο σε Windows 11 με Python 3.12.2).

```powershell
git clone https://github.com/Nikaras/tlvp-2026-project.git
cd tlvp-2026-project\portal
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements.txt
```

**Επιλογές εκτέλεσης:**

* Με αποθήκευση στη μνήμη (ανάπτυξη/δοκιμές):

```powershell
flask --app collab.web run --port 5001
```

* Με τοπική βάση SQLite:

```powershell
$env:COLLAB_DB="collab.db"
flask --app collab.web run --port 5001
```

* Με PostgreSQL (π.χ. Neon) και GitHub OAuth 2.0: ορίζονται οι μεταβλητές περιβάλλοντος `COLLAB_DB` (`postgresql://...`), `COLLAB_SECRET`, `GITHUB_CLIENT_ID` και `GITHUB_CLIENT_SECRET`.

**Εκτέλεση αυτοματοποιημένων ελέγχων:**

```powershell
pytest -q          # 93/93 tests (InMemory, SQLite & PostgreSQL)
mypy --strict      # 0 issues
```

### 2. Οδηγός Λειτουργιών και Οθονών

#### Α) Εγγραφή, Σύνδεση και GitHub OAuth 2.0

* **Τοπική Εγγραφή (`/signup`):** Συμπλήρωση ονόματος, έγκυρου email και κωδικού τουλάχιστον 8 χαρακτήρων. Οι κωδικοί αποθηκεύονται αποκλειστικά ως κρυπτογραφικά hashes (`werkzeug.security`).
* **Τοπική Σύνδεση (`/login`) & Αποσύνδεση (`/logout`):** Χρήση υπογεγραμμένου `HttpOnly` cookie συνεδρίας (`SameSite=Lax`).
* **Σύνδεση με GitHub (`/auth/github`):** Επιλέγοντας «Σύνδεση με GitHub», ο χρήστης ανακατευθύνεται στη σελίδα εξουσιοδότησης του GitHub με προστασία CSRF (`state`) και επιστρέφει συνδεδεμένος στο portal.
* **Περιορισμοί επισκεπτών:** Οι μη συνδεδεμένοι επισκέπτες μπορούν να περιηγηθούν και να αναζητήσουν posts, αλλά βλέπουν προτροπή σύνδεσης για δημιουργία post, αποστολή μηνυμάτων και διαχείριση επαφών.

*(Ενσωμάτωση Screenshot: `docs/screenshots/01_portal_home.png` — Αρχική σελίδα με τις τρεις ενότητες hobby, study, team και τα πιο πρόσφατα posts.)*

#### Β) Δημοσίευση, Φιλτράρισμα και Αναζήτηση Posts

* **Αρχική Σελίδα (`/`):** Παρουσιάζει τις τρεις ενότητες (**hobby**, **study**, **team**) με τα έως 8 πιο πρόσφατα posts για καθεμία (νεότερο πρώτο). Με κλικ σε ένα post ανοίγει αναδυόμενο παράθυρο (modal) με το πλήρες κείμενο και σύνδεσμο προς τη σελίδα του post.
* **Σελίδα Ενότητας & Ιεραρχία Κατηγοριών:** Υποστηρίζει ιεραρχικό φιλτράρισμα ανά ενότητα, υποομάδα (π.χ. `study/computing`) ή φύλλο-κατηγορία (`hobby/arts`, `hobby/sports`, `hobby/reading`, `study/mathematics`, `study/computing/programming`, `study/computing/databases`, `team/startup`, `team/study-group`, `team/open-source`) σε συνδυασμό με ελεύθερη αναζήτηση κειμένου (χωρίς διάκριση πεζών-κεφαλαίων, πλήρης υποστήριξη ελληνικών) και σταδιακή φόρτωση παλαιότερων posts. Όταν δεν υπάρχουν αποτελέσματα εμφανίζεται ενημερωτικό μήνυμα.
* **Δημιουργία Νέου Post:** Φόρμα με υποχρεωτική επιλογή κατηγορίας-φύλλου, τίτλο **5–255 χαρακτήρων** και περιεχόμενο **20–1000 χαρακτήρων**. Μετά την αποθήκευση, ο χρήστης μεταφέρεται αυτόματα στη σελίδα του νέου post.
* **Στατιστικά & Δέντρο Κατηγοριών:** Διαθέσιμα στα `GET /stats` (σύνολα posts ανά κόμβο) και `GET /categories` (κειμενικό περίγραμμα δέντρου).

*(Ενσωμάτωση Screenshot: `docs/screenshots/02_portal_branch_search.png` — Σελίδα ενότητας με φίλτρο κατηγορίας και αναζήτηση.)*

#### Γ) Άμεσα Μηνύματα (Ιδιωτικές & Ομαδικές Συνομιλίες) και Messenger

* **Έναρξη Ιδιωτικής Συνομιλίας:** Από τη σελίδα ενός post (άλλου χρήστη), ο συνδεδεμένος χρήστης στέλνει το πρώτο μήνυμα στον συντάκτη. Για κάθε ζεύγος χρηστών διατηρείται μία μόνο ιδιωτική συνομιλία.
* **Popup Παράθυρα Συνομιλίας:** Ανοίγουν στο κάτω μέρος της σελίδας, υποστηρίζουν άνοιγμα, ελαχιστοποίηση και κλείσιμο, αποστολή με `Enter` και σταδιακή φόρτωση παλαιότερου ιστορικού (10 μηνύματα ανά σελίδα στις ιδιωτικές, 15 στις ομαδικές).
* **Ομαδική Συνομιλία:** Μέσα από μια ιδιωτική συνομιλία ο χρήστης επιλέγει μία αποδεκτή επαφή του για να δημιουργηθεί νέα ομαδική συνομιλία (ενώ η ιδιωτική παραμένει αναλλοίωτη), και μπορεί να προσθέσει επιπλέον επαφές σε υπάρχουσα ομαδική. Κάθε προσθήκη καταγράφεται με αυτόματο ενημερωτικό μήνυμα.
* **Σελίδα Messenger (`/messenger`):** Πλήρης προβολή με τη λίστα όλων των συνομιλιών αριστερά (ταξινομημένη κατά πιο πρόσφατη δραστηριότητα) και την ενεργή συνομιλία δεξιά. Το άνοιγμα συνομιλίας σημειώνει τα μηνύματα ως διαβασμένα και ενημερώνει τους μετρητές.

*(Ενσωμάτωση Screenshot: `docs/screenshots/03_portal_messenger_sse.png` — Σελίδα Messenger / popup συνομιλίες, επαφές και live μετρητές ειδοποιήσεων.)*

#### Δ) Προσωπικές Επαφές και Άμεσες Ειδοποιήσεις (SSE)

* **Διαχείριση Επαφών:** Ο χρήστης στέλνει αίτημα επαφής μέσα από τη συνομιλία (`POST /contacts`). Ο παραλήπτης βλέπει τον μετρητή εκκρεμών αιτημάτων στη γραμμή πλοήγησης και μπορεί να αποδεχθεί (`PUT /contacts/<id>`) ή να απορρίψει/αφαιρέσει (`DELETE /contacts/<id>`).
* **Ενημερώσεις σε Πραγματικό Χρόνο (Server-Sent Events):** Κάθε συνδεδεμένος χρήστης διατηρεί ανοιχτή ροή `EventSource` στο `GET /notifications/stream`. Νέα μηνύματα (`message`), αιτήματα επαφής (`contact_request`) και απαντήσεις (`contact_accepted`, `contact_declined`) ενημερώνουν άμεσα τα παράθυρα και τους μετρητές στη γραμμή πλοήγησης χωρίς ανανέωση σελίδας.

---

## Δ.3 Θέμα 2: Εγχειρίδιο Χρήστη & OpenAPI / Swagger — Todo REST API

### 1. Τοπική Εγκατάσταση και Εκτέλεση

```powershell
cd C:\dev\tlvp-2026\todo-api
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements.txt
uvicorn app.main:app --reload --port 8000
```

**Εκτέλεση ελέγχων TDD & ελέγχου τύπων:**

```powershell
pytest -q          # 27/27 tests (χωρίς βάση + Neon PostgreSQL)
mypy --strict      # 0 issues
```

### 2. Διαδραστική Τεκμηρίωση Swagger UI (OpenAPI 3.1.0)

Το API παράγει αυτόματα τεκμηρίωση **OpenAPI 3.1.0** (`Todo REST API – ΤΛΒΠ 2026-2027`), διαθέσιμη:

* **Live:** `https://tlvp-todo-api.onrender.com/docs` (αυτόματη ανακατεύθυνση από `/`)
* **Τοπικά:** `http://127.0.0.1:8000/docs`
* **Αρχείο προδιαγραφής στο αποθετήριο:** `docs/openapi.json`

**Ροή αυθεντικοποίησης (JWT) στο Swagger UI:**

1. Εκτελέστε `POST /signup` με `name`, `email` και `password` για δημιουργία λογαριασμού.
2. Εκτελέστε `POST /auth/login` με `email` και `password` και αντιγράψτε την τιμή `access_token` από την απάντηση JSON.
3. Πατήστε το κουμπί **Authorize** (επάνω δεξιά στο Swagger UI) και επικολλήστε το JWT token (Bearer authentication). Όλα τα επόμενα αιτήματα `/todos` και `/auth/logout` θα φέρουν αυτόματα την κεφαλίδα `Authorization: Bearer <token>`.
4. Κάθε χρήστης έχει πρόσβαση αποκλειστικά στα δικά του Todos και Items. Μετά την κλήση `POST /auth/logout`, το token ανακαλείται και οποιαδήποτε μεταγενέστερη χρήση του επιστρέφει `401 Unauthorized`.

*(Ενσωμάτωση Screenshot: `docs/screenshots/04_todo_swagger.png` — Διαδραστική σελίδα Swagger UI στο `https://tlvp-todo-api.onrender.com/docs` με τα 12 endpoints.)*

### 3. Πλήρης Πίνακας Endpoints (OpenAPI 3.1.0)

| # | Μέθοδος | Endpoint | Περιγραφή | Απαιτεί JWT | Ενδεικτικό Payload |
| :-: | :--- | :--- | :--- | :-: | :--- |
| 1 | `POST` | `/signup` | Εγγραφή νέου χρήστη | Όχι | `{"name": "...", "email": "...", "password": "..."}` |
| 2 | `POST` | `/auth/login` | Σύνδεση και έκδοση JWT (`access_token`) | Όχι | `{"email": "...", "password": "..."}` |
| 3 | `POST` | `/auth/logout` | Αποσύνδεση και ανάκληση ενεργού JWT | Ναι | — |
| 4 | `GET` | `/todos` | Λίστα όλων των todos (με τα items τους) του χρήστη | Ναι | — |
| 5 | `POST` | `/todos` | Δημιουργία νέου todo | Ναι | `{"title": "TLVP 2026 Project"}` |
| 6 | `GET` | `/todos/{todo_id}` | Ανάκτηση ενός todo με τα items του | Ναι | — |
| 7 | `PUT` | `/todos/{todo_id}` | Ενημέρωση τίτλου ενός todo | Ναι | `{"title": "Updated Title"}` |
| 8 | `DELETE` | `/todos/{todo_id}` | Διαγραφή todo και όλων των items του | Ναι | — |
| 9 | `POST` | `/todos/{todo_id}/items` | Προσθήκη νέου item σε todo | Ναι | `{"name": "Test with httpie", "done": false}` |
| 10 | `GET` | `/todos/{todo_id}/items/{item_id}` | Ανάκτηση συγκεκριμένου item | Ναι | — |
| 11 | `PUT` | `/todos/{todo_id}/items/{item_id}` | Ενημέρωση item (`name`, `done`) | Ναι | `{"name": "Test with httpie (OK)", "done": true}` |
| 12 | `DELETE` | `/todos/{todo_id}/items/{item_id}` | Διαγραφή συγκεκριμένου item | Ναι | — |

### 4. Δοκιμή Endpoints με HTTPie (`demo_httpie.ps1`)

Το αποθετήριο περιλαμβάνει το έτοιμο σενάριο επίδειξης `todo-api/demo_httpie.ps1`, το οποίο εκτελεί σειριακά και τα **12 endpoints** και επιπλέον ένα **13ο βήμα** που επιβεβαιώνει ότι το ανακληθέν JWT απορρίπτεται (`401 Unauthorized`):

```powershell
# Προαπαιτούμενο: εγκατεστημένο HTTPie (pip install httpie) και ενεργός server στη θύρα 8000
cd C:\dev\tlvp-2026\todo-api
.\demo_httpie.ps1
```

**Συνοπτική ροή εκτέλεσης των 13 βημάτων του `demo_httpie.ps1`:**

1. `POST /signup` — δημιουργία μοναδικού χρήστη (`demo.<timestamp>@example.com`).
2. `POST /auth/login` — ανάκτηση JWT και κατασκευή κεφαλίδας `Authorization:Bearer <Token>`.
3. `POST /todos` — δημιουργία todo με τίτλο `"TLVP 2026 Project"`.
4. `GET /todos` — προβολή λίστας todos.
5. `GET /todos/$TodoId` — προβολή του συγκεκριμένου todo.
6. `PUT /todos/$TodoId` — ενημέρωση τίτλου σε `"TLVP 2026 Project - Updated"`.
7. `POST /todos/$TodoId/items` — προσθήκη item `"Test with httpie"` (`done: false`).
8. `GET /todos/$TodoId/items/$ItemId` — ανάκτηση του item.
9. `PUT /todos/$TodoId/items/$ItemId` — ενημέρωση item σε `"Test with httpie (OK)"` (`done: true`).
10. `DELETE /todos/$TodoId/items/$ItemId` — διαγραφή του item.
11. `DELETE /todos/$TodoId` — διαγραφή του todo.
12. `POST /auth/logout` — ανάκληση του JWT token.
13. `GET /todos` με το ίδιο JWT — επιβεβαίωση απόρριψης με `HTTP/1.1 401 Unauthorized`.

*(Ενσωμάτωση Screenshot: `docs/screenshots/05_todo_httpie.png` — Εκτέλεση του `demo_httpie.ps1` στο PowerShell.)*