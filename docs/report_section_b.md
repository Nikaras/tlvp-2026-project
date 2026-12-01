# Ενότητα Β: Ανάλυση και Σχεδίαση με τη Διαδικασία ICONIX και UML

## Β.1 Επισκόπηση Συστήματος και Αρχιτεκτονική

Η παρούσα εργασία περιλαμβάνει δύο ανεξάρτητες διαδικτυακές εφαρμογές, αναπτυγμένες σε **Python 3.12** με αυστηρό στατικό έλεγχο τύπων (`mypy --strict`: 0 σφάλματα), αυτοματοποιημένους ελέγχους (`pytest`) και εγκατάσταση σε cloud (**Render** με βάσεις **Neon PostgreSQL**, περιοχή Frankfurt):

| Θέμα | Εφαρμογή | Τεχνολογίες & Βάση | Live URL | Έλεγχοι |
| :--- | :--- | :--- | :--- | :--- |
| **Θέμα 1** | Collab Portal (Διαχείριση & σύνθεση ομάδων εργασίας) | Python 3.12, Flask, Jinja2, Bootstrap, SSE (`gunicorn --workers 1 --threads 8`, `ProxyFix`), Neon PostgreSQL (`portal_db`) | `https://tlvp-portal.onrender.com` | 93/93 `pytest`, `mypy --strict` 0 issues |
| **Θέμα 2** | Todo REST API (Λίστες εκκρεμοτήτων με JWT) | Python 3.12, FastAPI, Pydantic, JWT, OpenAPI 3.1.0 / Swagger UI, Neon PostgreSQL (`todo_db`) | `https://tlvp-todo-api.onrender.com` | 27/27 `pytest` (TDD + PostgreSQL), `mypy --strict` 0 issues |

Και οι δύο εφαρμογές ακολουθούν καθαρή πολυεπίπεδη αρχιτεκτονική (Presentation/HTTP -> Services -> Domain -> Repositories), ώστε η επιχειρησιακή λογική να ελέγχεται πλήρως ανεξάρτητα από τη βάση δεδομένων και το πρωτόκολλο HTTP.

---

## Β.2 Διαδικασία ICONIX για το Θέμα 1 (Collab Portal)

Πριν από την υλοποίηση του Collab Portal ακολουθήθηκαν διαδοχικά τα πέντε στάδια της διαδικασίας **ICONIX** (Domain Modeling -> Use Case Modeling -> Robustness Analysis -> Sequence Diagrams -> Detailed Class Diagram). Όλα τα διαγράμματα συντάχθηκαν σε PlantUML (`docs/uml/*.puml`) και εξήχθησαν σε υψηλή ανάλυση (`docs/uml/img/*.png` και `*.svg`).

### 1. Μοντέλο Πεδίου (Domain Model)

* **Διάγραμμα UML:** `docs/uml/img/01_domain_model.png`

Το μοντέλο πεδίου αποτυπώνει τις βασικές έννοιες του προβλήματος και τις μεταξύ τους σχέσεις ανεξάρτητα από τεχνολογίες υλοποίησης:

* **`User`:** Αναπαριστά τον εγγεγραμμένο χρήστη (`name`, `email`, προαιρετικό `password_hash` για τοπική αυθεντικοποίηση). Δημιουργεί `Post`, συμμετέχει σε `Conversation`, στέλνει `Message`, διατηρεί `Contact` και λαμβάνει `Notification`.
* **`CategoryComponent` (`Category` / `CategoryGroup`):** Ιεραρχική δομή τριών ενοτήτων (`hobby`, `study`, `team`), υποομάδων (π.χ. `study/computing`) και φύλλων-κατηγοριών όπου αναρτώνται τα posts.
* **`Post`:** Δημοσίευση χρήστη με τίτλο (5–255 χαρακτήρες), περιεχόμενο (20–1000 χαρακτήρες) και διαδρομή κατηγορίας-φύλλου.
* **`Contact`:** Μοναδική σχέση ανά ζεύγος χρηστών (`user_id`, `contact_id`, `accepted: bool`).
* **`Conversation` (`PrivateConversation` / `GroupConversation`):** Κοινή αφαίρεση συνομιλίας. Μεταξύ οποιουδήποτε ζεύγους χρηστών υπάρχει το πολύ μία ιδιωτική συνομιλία, ενώ οι ομαδικές συνομιλίες συνδέονται με πολλά μέλη.
* **`Message` (`PrivateMessage` / `GroupMessage`):** Μηνύματα με διαφορετική παρακολούθηση ανάγνωσης (`seen: bool` στα ιδιωτικά, `readers: set[int]` στα ομαδικά).
* **`Notification`:** Αμετάβλητο συμβάν ειδοποίησης (`user_id`, `kind`, `data`) για νέα μηνύματα, αιτήματα επαφής και απαντήσεις.

---

### 2. Διάγραμμα και Προδιαγραφές Περιπτώσεων Χρήσης (Use Cases)

* **Διάγραμμα UML:** `docs/uml/img/02_use_case_diagram.png`
* **Πηγαία προδιαγραφή:** `docs/uml/use_cases_spec.md`

Το διάγραμμα περιπτώσεων χρήσης οργανώνει τις αλληλεπιδράσεις των τεσσάρων ρόλων (**Επισκέπτης**, **Συνδεδεμένος Χρήστης**, **Παραλήπτης / Μέλη Συνομιλίας**, **Εξωτερικός IdP — GitHub OAuth 2.0**) στις λειτουργίες αυθεντικοποίησης, posts, επαφών, άμεσων μηνυμάτων και ειδοποιήσεων. Αναλυτικά τεκμηριώνονται οι τέσσερις (4) κεντρικές περιπτώσεις χρήσης:

#### UC-01: Σύνδεση μέσω Εξωτερικού Παρόχου (GitHub OAuth 2.0)

* **Κύριος Actor:** Επισκέπτης | **Δευτερεύων Actor:** Εξωτερικός IdP (GitHub OAuth 2.0 / REST API)
* **Προϋποθέσεις:** Ο επισκέπτης δεν είναι συνδεδεμένος. Οι μεταβλητές `GITHUB_CLIENT_ID` και `GITHUB_CLIENT_SECRET` έχουν ρυθμιστεί στην εφαρμογή.
* **Μετασυνθήκες (Επιτυχία):** Ο χρήστης διαθέτει ενεργή υπογεγραμμένη συνεδρία (`session["user_id"]`), υπάρχει εγγραφή `User` στο `UserRepository` (υφιστάμενη ή νεοδημιουργημένη χωρίς τοπικό κωδικό) και ανακατευθύνεται στην αρχική σελίδα (`/`).
* **Βασική Ροή:**
  1. Ο Επισκέπτης επιλέγει «Σύνδεση με GitHub» (`GET /auth/github`).
  2. Το σύστημα δημιουργεί κρυπτογραφικά ασφαλές `state`, το αποθηκεύει στη συνεδρία (`session["oauth_state"]`) και ανακατευθύνει στο GitHub με `scope="read:user user:email"`.
  3. Ο Επισκέπτης εγκρίνει την πρόσβαση στον GitHub IdP και επιστρέφει στο `GET /auth/github/callback` με παραμέτρους `code` και `state`.
  4. Το σύστημα ανακτά και αφαιρεί το αναμενόμενο `oauth_state` από τη συνεδρία και το συγκρίνει με το εισερχόμενο `state` (`secrets.compare_digest`).
  5. Το σύστημα ανταλλάσσει το `code` με `access_token` μέσω του `HttpGitHubOAuthExchanger` (`POST https://github.com/login/oauth/access_token`).
  6. Το `AuthService.login_external("github", access_token)` καλεί τη διεπαφή `IdentityProvider.identify(token)`, που υλοποιείται από τον `GitHubAdapter`.
  7. Ο `GitHubAdapter` αντλεί τα στοιχεία χρήστη μέσω `HttpGitHubClient.get_user(token)` (συμπεριλαμβανομένου του `/user/emails` αν το email είναι κρυφό στο προφίλ) και επιστρέφει ένα κοινό `ExternalIdentity`.
  8. Το `AuthService` αναζητά τον χρήστη βάσει email (`UserRepository.by_email`). Αν δεν υπάρχει, δημιουργεί νέο `User` μέσω `UserRepository.add`.
  9. Το σύστημα καθαρίζει τη συνεδρία, αποθηκεύει το `session["user_id"]` και ανακατευθύνεται στην αρχική σελίδα (`/`).
* **Εναλλακτικές Ροές:**
  * **Ε1 (Μη ρυθμισμένος πάροχος):** Επιστροφή `404 Not Found`.
  * **Ε2 (Ασυμφωνία `state` ή απουσία `code`):** Προστασία CSRF — εγείρεται `AuthError` (`401 Unauthorized`).
  * **Ε3 (Αποτυχία επικοινωνίας με GitHub):** Εγείρεται `AuthError` (`401 Unauthorized`).
  * **Ε4 (Μη διαθέσιμο email):** Ο `GitHubAdapter` εγείρει `Forbidden` (`403 Forbidden`).
  * **Ε5 (Υπάρχων λογαριασμός):** Σύνδεση στον υφιστάμενο `User` χωρίς διπλή εγγραφή.

#### UC-02: Δημοσίευση Νέου Post

* **Κύριος Actor:** Συνδεδεμένος Χρήστης
* **Προϋποθέσεις:** Ενεργή συνεδρία με έγκυρο `session["user_id"]`.
* **Μετασυνθήκες (Επιτυχία):** Δημιουργείται και αποθηκεύεται νέο `Post` στο `PostRepository` συνδεδεμένο με φύλλο-κατηγορία, επιστρέφεται `201 Created` με `Location: /posts/<id>` και ο χρήστης μεταφέρεται στη σελίδα του post.
* **Βασική Ροή:**
  1. Ο Συνδεδεμένος Χρήστης ανοίγει τη φόρμα δημιουργίας post, επιλέγει κατηγορία-φύλλο (π.χ. `study/computing/programming`), συμπληρώνει τίτλο και περιεχόμενο και υποβάλλει (`POST /posts`).
  2. Το σύστημα ελέγχει τη συνεδρία (`me()`) και διαβάζει τα υποχρεωτικά πεδία `category`, `title`, `content`.
  3. Το `PostService.create()` ελέγχει ότι το `category` ανήκει στα φύλλα του δέντρου κατηγοριών (`CategoryGroup.leaves()`).
  4. Δημιουργείται η οντότητα `Post`, η οποία στον `__post_init__()` επικυρώνει τους κανόνες πεδίου (τίτλος 5–255 χαρακτήρες, περιεχόμενο 20–1000 χαρακτήρες).
  5. Το `PostRepository.add()` αποθηκεύει το `Post` (PostgreSQL / SQLite / InMemory) και αποδίδει μοναδικό `id`.
  6. Επιστρέφεται `201 Created` με το JSON του post και κεφαλίδα `Location: /posts/<id>`, και το UI μεταφέρει τον χρήστη στη σελίδα του νέου post.
* **Εναλλακτικές Ροές:**
  * **Ε1 (Μη συνδεδεμένος χρήστης):** Ανακατεύθυνση επισκέπτη από τη φόρμα HTML στην αρχική σελίδα· `401 Unauthorized` στο `POST /posts`.
  * **Ε2 (Ελλιπή ή λανθασμένου τύπου πεδία):** `422 Unprocessable Entity` (`ValidationError`).
  * **Ε3 (Μη φύλλο ή άγνωστη κατηγορία):** `422 Unprocessable Entity` (`ValidationError`).
  * **Ε4 (Παραβίαση ορίων μήκους):** Η `Post.__post_init__()` εγείρει `ValidationError` (`422`).

#### UC-03: Αποστολή Μηνύματος με Άμεση Ενημέρωση (SSE)

* **Κύριος Actor:** Αποστολέας (Συνδεδεμένος Χρήστης) | **Δευτερεύων Actor:** Παραλήπτης / Μέλη Συνομιλίας
* **Προϋποθέσεις:** Ο Αποστολέας είναι συνδεδεμένος και μέλος της στοχευμένης συνομιλίας (ιδιωτικής ή ομαδικής).
* **Μετασυνθήκες (Επιτυχία):** Προστίθεται νέο `PrivateMessage` ή `GroupMessage` στη συνομιλία, αποθηκεύεται στο `ConversationRepository`, εκπέμπεται `Notification(kind="message")` προς κάθε παραλήπτη μέσω `NotificationCenter` (push σε SSE και pull στο `Inbox`) και ενημερώνονται άμεσα το παράθυρο συνομιλίας και οι μετρητές αδιάβαστων.
* **Βασική Ροή:**
  1. Ο Αποστολέας πληκτρολογεί κείμενο στο παράθυρο συνομιλίας (popup ή `/messenger`) και πατά Enter (`POST /conversations/<id>/messages`).
  2. Το σύστημα επαληθεύει τη συνεδρία (`me()`) και καλεί το `ConversationService.send(user_id, conversation_id, text)`.
  3. Η υπηρεσία ανακτά τη `Conversation` από το `ConversationRepository.get(conversation_id)`.
  4. Καλείται πολυμορφικά η `conversation.post(user_id, text)` (έλεγχος μέλους, μη κενό κείμενο, δημιουργία `PrivateMessage` ή `GroupMessage` μέσω Factory Method `_create_message()`).
  5. Η συνομιλία αποθηκεύεται μέσω `ConversationRepository.save(conversation)`.
  6. Για κάθε παραλήπτη (`conversation.recipients(user_id)`), καλείται `NotificationCenter.notify(Notification(recipient, "message", ...))`.
  7. Το `NotificationCenter` ενημερώνει τους εγγεγραμμένους `Observer`: το `Inbox` (pull μέσω `GET /notifications`) και το `LiveStreams` (ουρά ανά ανοιχτή σύνδεση SSE).
  8. Η διαδρομή `GET /notifications/stream` εκπέμπει αμέσως `event: message` στον browser του Παραλήπτη, ενημερώνοντας το παράθυρο και τον μετρητή αδιάβαστων χωρίς ανανέωση σελίδας.
  9. Επιστρέφεται `201 Created` στον Αποστολέα.
* **Εναλλακτικές Ροές:**
  * **Ε1 (Μη συνδεδεμένος):** `401 Unauthorized` (`AuthError`).
  * **Ε2 (Άγνωστη συνομιλία):** `404 Not Found`.
  * **Ε3 (Μη μέλος συνομιλίας):** `403 Forbidden`.
  * **Ε4 (Κενό μήνυμα):** `422 Unprocessable Entity` (`ValidationError`).
  * **Ε5 (Εκτός σύνδεσης παραλήπτης):** Η ειδοποίηση διατηρείται στο `Inbox` και το μήνυμα προσμετράται στο `unseen_count` κατά την επόμενη επίσκεψη.

#### UC-04: Προσθήκη Επαφής σε Συνομιλία (Δημιουργία / Επέκταση Ομαδικής)

* **Κύριος Actor:** Συνδεδεμένος Χρήστης | **Δευτερεύων Actor:** Μέλη Συνομιλίας (συμπεριλαμβανομένης της νέας επαφής)
* **Προϋποθέσεις:** Ο χρήστης είναι συνδεδεμένος, είναι μέλος υπάρχουσας συνομιλίας και το `contact_id` είναι αποδεκτή επαφή του.
* **Μετασυνθήκες (Επιτυχία):** Από ιδιωτική συνομιλία δημιουργείται νέα `GroupConversation` (η ιδιωτική μένει αναλλοίωτη), ή σε υφιστάμενη `GroupConversation` προστίθεται το νέο μέλος. Αποστέλλεται αυτόματο ενημερωτικό μήνυμα και ειδοποιούνται τα μέλη σε πραγματικό χρόνο.
* **Βασική Ροή (Εκκίνηση από Ιδιωτική Συνομιλία):**
  1. Ο Χρήστης επιλέγει αποδεκτή επαφή από το μενού προσθήκης μέλους (`POST /conversations/<id>/members` με `user_id`).
  2. Το σύστημα ελέγχει τη συνεδρία (`me()`) και καλεί `ConversationService.add_member(user_id, conversation_id, contact_id)`.
  3. Η υπηρεσία ανακτά τη συνομιλία και επαληθεύει ότι ο καλών είναι μέλος και ότι το `contact_id` δεν είναι ήδη μέλος.
  4. Επιβεβαιώνεται μέσω `ContactService.are_contacts(user_id, contact_id)` ότι υπάρχει αποδεκτή επαφή (`accepted = True`).
  5. Καλείται πολυμορφικά `conversation.extended_with(contact_id, next_id)` χωρίς `if`/`isinstance`: επιστρέφεται νέα `GroupConversation` με τα υπάρχοντα μέλη συν το `contact_id`.
  6. Η ομαδική συνομιλία αποθηκεύεται στο `ConversationRepository.save(result)`.
  7. Καλείται `self.send(user_id, result.id, "Νέο μέλος στη συνομιλία: χρήστης ...")` (`<<include>>` της UC-03), δημιουργώντας `GroupMessage` και ειδοποιώντας όλα τα μέλη μέσω SSE.
  8. Επιστρέφεται `201 Created` με τα δεδομένα της ομαδικής συνομιλίας.
* **Εναλλακτικές Ροές:**
  * **Α1 (Υφιστάμενη Ομαδική Συνομιλία):** Η `GroupConversation.extended_with()` προσθέτει το `contact_id` στη λίστα `member_ids` και επιστρέφει `self`.
  * **Ε1 (Μη συνδεδεμένος):** `401 Unauthorized`.
  * **Ε2 (Άγνωστη συνομιλία ή μη μέλος):** `404 Not Found` ή `403 Forbidden`.
  * **Ε3 (Χρήστης ήδη μέλος):** `422 Unprocessable Entity` (`ValidationError`).
  * **Ε4 (Μη αποδεκτή επαφή):** `403 Forbidden`.

---

### 3. Διαγράμματα Ευρωστίας (Robustness Diagrams)

Για καθεμία από τις τέσσερις περιπτώσεις χρήσης κατασκευάστηκε διάγραμμα ευρωστίας με σαφή διαχωρισμό σε αντικείμενα **Boundary** (σελίδες/φόρμες/HTTP routes), **Control** (υπηρεσίες, adapters, observers) και **Entity** (οντότητες πεδίου και repositories), επαληθεύοντας ότι κανένα Boundary δεν προσπελάζει απευθείας Entity:

* **UC-01 (GitHub OAuth 2.0):** `docs/uml/img/03a_robustness_uc01_oauth.png` — αποτυπώνει τη ροή CSRF `state`, `HttpGitHubOAuthExchanger`, `AuthService`, `GitHubAdapter` και `UserRepository`.
* **UC-02 (Δημοσίευση Post):** `docs/uml/img/03b_robustness_uc02_create_post.png` — αποτυπώνει την επικύρωση κατηγορίας-φύλλου μέσω `CategoryGroup`, τους κανόνες πεδίου της `Post` και την αποθήκευση στο `PostRepository`.
* **UC-03 (Αποστολή Μηνύματος SSE):** `docs/uml/img/03c_robustness_uc03_send_message.png` — αποτυπώνει την αποσύνδεση `ConversationService -> NotificationCenter -> Inbox / LiveStreams -> SSE Stream`.
* **UC-04 (Προσθήκη Επαφής / Ομαδική):** `docs/uml/img/03d_robustness_uc04_add_member.png` — αποτυπώνει τον έλεγχο αποδεκτής επαφής (`ContactService`), την πολυμορφική κλήση `extended_with()` και τη διάχυση του ενημερωτικού μηνύματος.

---

### 4. Διαγράμματα Ακολουθίας (Sequence Diagrams)

* **Αποστολή Μηνύματος με Ενημέρωση Παραλήπτη (UC-03):** `docs/uml/img/04a_seq_send_message_sse.png`
  Απεικονίζει τη χρονική αλληλουχία μηνυμάτων από το `POST /conversations/<id>/messages` του Αποστολέα, στην πολυμορφική `Conversation.post()` -> `_create_message()`, την αποθήκευση στο `ConversationRepository`, τη διάχυση μέσω `NotificationCenter.notify()` προς `Inbox` και `LiveStreams`, μέχρι την εκπομπή του `event: message` στο `EventSource` του Παραλήπτη.
* **Προσθήκη Επαφής & Δημιουργία/Επέκταση Ομαδικής Συνομιλίας (UC-04):** `docs/uml/img/04b_seq_add_member.png`
  Απεικονίζει τον έλεγχο `ContactService.are_contacts()`, την πολυμορφική αποστολή `extended_with()` (διαφοροποιώντας τη συμπεριφορά `PrivateConversation` έναντι `GroupConversation` χωρίς `if`/`isinstance`), την αποθήκευση και την εσωτερική κλήση `send()` για το αυτόματο μήνυμα καλωσορίσματος.

---

### 5. Τελικό Διάγραμμα Κλάσεων και Συνέπεια με τον Κώδικα

* **Διάγραμμα UML (πλήρης σελίδα landscape):** `docs/uml/img/05_class_diagram.png`

Το τελικό διάγραμμα κλάσεων αντικατοπτρίζει με απόλυτη ακρίβεια τα αρχεία του πακέτου `portal/collab/`:

* **`domain.py`:** `User`, `Post`, `Contact`, `Message` (`PrivateMessage`, `GroupMessage`), `Conversation` (`PrivateConversation`, `GroupConversation`) και ιεραρχία εξαιρέσεων (`ValidationError`, `NotFound`, `Forbidden`, `AuthError`).
* **`categories.py`:** `CategoryComponent`, `Category`, `CategoryGroup`, `CategoryVisitor`, `PostCountVisitor`, `OutlineVisitor`, `TreeJsonVisitor`.
* **`events.py`:** `Notification`, `Observer`, `NotificationCenter`, `Inbox`, `LiveStreams`.
* **`identity.py`:** `ExternalIdentity`, `IdentityProvider`, `GitHubClient`, `GoogleClient`, `OAuthTokenExchanger`, `GitHubAdapter`, `GoogleAdapter`, `HttpGitHubClient`, `HttpGitHubOAuthExchanger`.
* **`repositories.py` & `postgres_repositories.py`:** Τα τέσσερα `Protocol` (`UserRepository`, `PostRepository`, `ContactRepository`, `ConversationRepository`) και οι τρεις πλήρεις οικογένειες υλοποιήσεων (`InMemory*`, `Sqlite*`, `Postgres*`).
* **`services.py` & `web.py`:** `AuthService`, `PostService`, `ContactService`, `ConversationService`, `Services` και το composition root `build_services()` / `create_app()`.

---

## Β.3 Αρχιτεκτονική σε Επίπεδα του Θέματος 2 (Todo REST API)

Το `todo-api/` υλοποιείται με **FastAPI** ακολουθώντας αυστηρή αρχιτεκτονική τριών επιπέδων με έγχυση εξάρτησης (Dependency Injection):

1. **Controller Layer (FastAPI Routers):** Επικυρώνει τα JSON αιτήματα μέσω Pydantic schemas, εξάγει τον συνδεδεμένο χρήστη από το Bearer JWT token και επιστρέφει τους κατάλληλους κωδικούς HTTP (`200`, `201`, `204`, `401`, `403`, `404`, `422`).
2. **Service Layer:** Υλοποιεί την επιχειρησιακή λογική (απομόνωση πόρων ανά ιδιοκτήτη `created_by`, δημιουργία/ανάκληση JWT στο logout, διαχείριση todos και items).
3. **Repository Layer (Πρότυπο Repository):** Αφαιρεί την αποθήκευση πίσω από διεπαφές με υλοποιήσεις στη μνήμη (για τους 27 TDD ελέγχους χωρίς βάση δεδομένων) και σε **Neon PostgreSQL** (`todo_db`) για την παραγωγική λειτουργία στο Render.