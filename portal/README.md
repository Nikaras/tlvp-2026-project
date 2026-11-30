# collab-flask

Υλοποίηση αναφοράς του πυρήνα της εφαρμογής collabfield σε Python (Flask), με τα
πρότυπα σχεδίασης και τις αρχές SOLID του μαθήματος «Τεχνολογία Λογισμικού Βασισμένη
σε Πρότυπα» (Παράρτημα Β της εργασίας 2026-2027). Είναι JSON API, χωρίς οθόνες HTML.

## Εκτέλεση

    python -m venv .venv
    source .venv/bin/activate          # Windows: .venv\Scripts\activate
    pip install -r requirements.txt
    pytest                             # 41 έλεγχοι
    mypy                               # έλεγχος τύπων (strict)
    flask --app collab.web run --port 5001
    ./demo.sh                          # σε δεύτερο τερματικό: σενάριο με curl

Με `COLLAB_DB=collab.db` τα posts αποθηκεύονται σε SQLite· χωρίς αυτό, όλα μένουν στη
μνήμη. Το `COLLAB_SECRET` ορίζει το κλειδί υπογραφής του cookie συνεδρίας.

## Αρχεία

| Αρχείο | Περιεχόμενο | Πρότυπα και αρχές |
|---|---|---|
| `collab/domain.py` | Οντότητες και κανόνες | Factory Method, πολυμορφισμός |
| `collab/categories.py` | Δέντρο κατηγοριών | Composite, Visitor |
| `collab/events.py` | Ειδοποιήσεις | Observer (pull και push) |
| `collab/identity.py` | Εξωτερικοί πάροχοι ταυτότητας | Adapter |
| `collab/repositories.py` | Αποθήκευση | Repository, DIP, ISP, LSP |
| `collab/services.py` | Περιπτώσεις χρήσης | SRP, έγχυση εξάρτησης |
| `collab/settings.py` | Ρυθμίσεις | `@cache` αντί για Singleton |
| `collab/web.py` | Επίπεδο HTTP | Application factory, composition root |

## Τι δεν περιλαμβάνει

Οθόνες HTML, πραγματικές κλήσεις OAuth προς Google ή GitHub (υπάρχουν οι adapters και
ψεύτικοι clients στα tests), μόνιμη αποθήκευση για χρήστες, συνομιλίες και επαφές,
και ρύθμιση για περιβάλλον παραγωγής.
