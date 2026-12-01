# Ενότητα Γ: Πρότυπα Σχεδίασης και Αρχές SOLID

## Γ.1 Εφαρμοσμένα Πρότυπα Σχεδίασης (Design Patterns)

Η υλοποίηση του Collab Portal (Θέμα 1) εφαρμόζει **έξι (6) πρότυπα σχεδίασης** — υπερκαλύπτοντας το ελάχιστο όριο των τεσσάρων της εκφώνησης — ενώ το πρότυπο **Repository** εφαρμόζεται συστηματικά και στο Todo REST API (Θέμα 2). Όπου η εκφώνηση αναφέρει το πρότυπο **Singleton** για τις ρυθμίσεις, αποφεύχθηκε σκόπιμα το κλασικό global Singleton: οι ρυθμίσεις φορτώνονται μία φορά μέσω `get_settings()` (με `@cache`) και εγχέονται ως παράμετρος στο application factory `create_app(settings=...)` (`portal/collab/web.py`), ώστε κάθε test να περνά απομονωμένες ρυθμίσεις χωρίς διαμοιραζόμενη καθολική κατάσταση.

---

### 1. Factory Method & Πολυμορφισμός Συνομιλιών

* **Διάγραμμα UML:** `docs/uml/img/06a_pattern_factory_method.png`
* **Αρχεία κώδικα:** `portal/collab/domain.py`, `portal/collab/services.py`, `portal/collab/repositories.py`, `portal/collab/postgres_repositories.py`
* **Ρόλοι UML:**
  * **Product:** `Message` (αφηρημένη κλάση με `seen_by(user_id)`, `mark_seen(user_id)`, `persistence_state()`).
  * **ConcreteProduct:** `PrivateMessage` (παρακολουθεί ανάγνωση με μία σημαία `seen: bool = False`) και `GroupMessage` (παρακολουθεί ανάγνωση με σύνολο `readers: set[int]`).
  * **Creator:** `Conversation` (αφηρημένη κλάση που υλοποιεί την κοινή λειτουργία `post(author_id, text)` και ορίζει τις αφηρημένες μεθόδους κατασκευής `_create_message(author_id, text)` και `restore_message(...)`).
  * **ConcreteCreator:** `PrivateConversation` (παράγει `PrivateMessage`) και `GroupConversation` (παράγει `GroupMessage`).

**Πρόβλημα που λύνει στην εφαρμογή:**
Οι ιδιωτικές και οι ομαδικές συνομιλίες μοιράζονται την ίδια ακριβώς διαδικασία δημοσίευσης μηνύματος (έλεγχος ότι ο αποστολέας είναι μέλος, έλεγχος μη κενού κειμένου, προσθήκη στο ιστορικό `self.messages`), καθώς και κοινές λειτουργίες (`unseen_count()`, `mark_seen()`, `recipients()`, `message_slice()`), αλλά απαιτούν διαφορετικό τύπο μηνύματος με διαφορετική αναπαράσταση της κατάστασης ανάγνωσης. Η `Conversation.post()` εκτελεί τους κοινούς κανόνες και αναθέτει τη δημιουργία του κατάλληλου `Message` στην υποκλάση μέσω `_create_message()`, ενώ κατά την ανάκτηση από SQLite/PostgreSQL τα repositories καλούν την `conversation.restore_message(...)`.

**Πολυμορφισμός χωρίς `if` / `isinstance`:**
Όλες οι διαφορές συμπεριφοράς μεταξύ ιδιωτικής και ομαδικής συνομιλίας εκφράζονται πολυμορφικά στη διεπαφή της `Conversation` (`kind`, `title`, `page_size` — 10 για ιδιωτική και 15 για ομαδική — `other_member_id()`, `display_title()`, `is_between()`, `extended_with()`) και της `Message` (`persistence_state()`). Στο `ConversationService.add_member()`, η `conversation.extended_with(contact_id, next_id)` επιστρέφει νέα `GroupConversation` όταν καλείται σε ιδιωτική συνομιλία (διατηρώντας την ιδιωτική αναλλοίωτη), ενώ προσθέτει το μέλος επιτόπου όταν καλείται σε ομαδική, χωρίς κανέναν έλεγχο τύπου. Αντίστοιχα, στα `SqliteConversationRepository` και `PostgresConversationRepository`, η ανακατασκευή από βάση γίνεται μέσω πίνακα αντιστοίχισης `_CONVERSATION_BUILDERS[kind]` και `m.persistence_state()`.

**Εναλλακτική λύση που απορρίφθηκε:**
Η χρήση μίας μοναδικής κλάσης `Conversation` με πεδίο `is_group: bool` (ή ελέγχων `if isinstance(conversation, PrivateConversation): ...`) μέσα στη `post()`, στην `add_member()` και στα repositories. Απορρίφθηκε διότι: (α) παραβιάζει την αρχή Open/Closed (κάθε νέο είδος συνομιλίας θα απαιτούσε τροποποίηση όλων των διακλαδώσεων), (β) μολύνει τα μηνύματα με άχρηστα πεδία (`seen` σε ομαδικά ή `readers` σε ιδιωτικά), και (γ) αντίκειται ρητά στην απαίτηση πολυμορφισμού χωρίς `if`/`isinstance`.

---

### 2. Observer (Ειδοποιήσεις σε Πραγματικό Χρόνο — Pull & Push SSE)

* **Διάγραμμα UML:** `docs/uml/img/06b_pattern_observer.png`
* **Αρχεία κώδικα:** `portal/collab/events.py`, `portal/collab/services.py`, `portal/collab/web.py`
* **Ρόλοι UML:**
  * **Subject:** `NotificationCenter` (`attach(observer)`, `detach(observer)`, `notify(notification)`).
  * **Observer:** `Observer` (`typing.Protocol` με μία μέθοδο `update(notification: Notification) -> None`).
  * **ConcreteObserver:** `Inbox` (παρατηρητής τύπου **pull** για το `GET /notifications`) και `LiveStreams` (παρατηρητής τύπου **push** με `Queue[Notification]` ανά ανοιχτή σύνδεση για το SSE endpoint `GET /notifications/stream`).
  * **Event Object:** `Notification` (αμετάβλητο `@dataclass(frozen=True)` με `user_id`, `kind`, `data`).

**Πρόβλημα που λύνει στην εφαρμογή:**
Οι υπηρεσίες `ConversationService` και `ContactService` πρέπει να εκπέμπουν ειδοποιήσεις για νέα μηνύματα (`message`), αιτήματα επαφής (`contact_request`) και απαντήσεις (`contact_accepted`, `contact_declined`), ενημερώνοντας άμεσα τόσο τους συνδεδεμένους χρήστες μέσω Server-Sent Events όσο και τους προσωρινά αποσυνδεδεμένους μέσω `Inbox`. Με το Observer, οι υπηρεσίες καλούν αποκλειστικά `self._center.notify(...)` αγνοώντας πλήρως τον αριθμό και τον μηχανισμό των παρατηρητών. Επιπλέον, η `NotificationCenter.notify()` διατρέχει αντίγραφο της λίστας (`list(self._observers)`), επιτρέποντας ασφαλή αποσύνδεση παρατηρητή ακόμη και μέσα στην `update()`.

**Εναλλακτική λύση που απορρίφθηκε:**
Απευθείας εγγραφή σε ουρές SSE και σε πίνακα ειδοποιήσεων μέσα στις μεθόδους `ConversationService.send()` και `ContactService.request()`/`accept()`, ή περιοδικό polling από τον browser. Απορρίφθηκε διότι δημιουργεί ισχυρή σύζευξη μεταξύ επιχειρησιακής λογικής και μηχανισμών μεταφοράς HTTP/SSE (παραβίαση SRP/DIP), καθιστά δύσκολη την προσθήκη νέου καναλιού ειδοποίησης (π.χ. email ή audit logger), ενώ το client-side polling αυξάνει τον φόρτο χωρίς πραγματικό χρόνο.

---

### 3. Composite (Ιεραρχικό Δέντρο Ενοτήτων & Κατηγοριών)

* **Διάγραμμα UML:** `docs/uml/img/06c_pattern_composite.png`
* **Αρχεία κώδικα:** `portal/collab/categories.py`, `portal/collab/services.py`
* **Ρόλοι UML:**
  * **Component:** `CategoryComponent` (αφηρημένη κλάση με `name`, `parent`, υπολογιζόμενη ιδιότητα `path` και αφηρημένες μεθόδους `leaves()`, `find(path)`, `accept(visitor)`).
  * **Leaf:** `Category` (τελική κατηγορία δημοσίευσης posts, π.χ. `hobby/arts`, `study/computing/programming`).
  * **Composite:** `CategoryGroup` (ενότητες `hobby`, `study`, `team` ή ομάδες υποκατηγοριών όπως `study/computing`· διατηρεί `children: list[CategoryComponent]` και `add(child)`).
  * **Client:** `PostService` (μέσω της `_leaves(path)`).

**Πρόβλημα που λύνει στην εφαρμογή:**
Ο χρήστης μπορεί να φιλτράρει posts σε οποιοδήποτε επίπεδο της ιεραρχίας: ολόκληρη ενότητα (`study`), ομάδα υποκατηγοριών (`study/computing`) ή μεμονωμένο φύλλο (`study/computing/programming`). Επειδή τόσο το φύλλο (`Category`) όσο και η ομάδα (`CategoryGroup`) υλοποιούν την ίδια διεπαφή `CategoryComponent`, η `PostService._leaves(path)` εκτελεί τον ίδιο ακριβώς κώδικα (`node.leaves()`) ανεξαρτήτως βάθους, ενώ η `PostService.create()` διασφαλίζει ότι νέα posts αναρτώνται μόνο σε φύλλα.

**Εναλλακτική λύση που απορρίφθηκε:**
Επίπεδη μοντελοποίηση της `Category` με απλό πεδίο κειμένου `branch: str` (όπως στο αρχικό tutorial `collabfield` του Παραρτήματος Α). Απορρίφθηκε διότι περιορίζει την κατηγοριοποίηση αυστηρά σε δύο επίπεδα (αδυναμία υποστήριξης υποομάδων όπως `study/computing/databases`), επιβάλλει διακλαδώσεις κατά το φιλτράρισμα ανά ενότητα ή κατηγορία και δυσχεραίνει τον αναδρομικό υπολογισμό στατιστικών.

---

### 4. Visitor (Λειτουργίες Στατιστικών & Εξαγωγής πάνω στο Δέντρο Κατηγοριών)

* **Διάγραμμα UML:** `docs/uml/img/06d_pattern_visitor.png`
* **Αρχεία κώδικα:** `portal/collab/categories.py`, `portal/collab/services.py`, `portal/collab/web.py`
* **Ρόλοι UML:**
  * **Visitor:** `CategoryVisitor` (αφηρημένη κλάση με `visit_category(category)` και `visit_group(group)`).
  * **ConcreteVisitor:**
    1. `PostCountVisitor`: αθροίζει αναδρομικά τα posts ανά φύλλο, υποομάδα, ενότητα και συνολικά (`"all"`) για το `GET /stats`.
    2. `OutlineVisitor`: παράγει κειμενικό περίγραμμα με εσοχές για το `GET /categories`.
    3. `TreeJsonVisitor`: σειριοποιεί το δέντρο σε δομή JSON για το UI (`GET /api/ui/categories`).
  * **Element / ConcreteElement:** `CategoryComponent` (`accept(visitor)`) με `Category` (`visitor.visit_category(self)`) και `CategoryGroup` (`visitor.visit_group(self)`), υλοποιώντας διπλή αποστολή (double dispatch).

**Πρόβλημα που λύνει στην εφαρμογή:**
Πάνω στην ίδια σταθερή ιεραρχία κατηγοριών απαιτούνται διαφορετικές λειτουργίες επεξεργασίας και εξαγωγής (στατιστικά, κειμενικό περίγραμμα, JSON για το frontend, μελλοντικά CSV). Ο διαχωρισμός αυτών των λειτουργιών σε ανεξάρτητες κλάσεις `CategoryVisitor` επιτρέπει την προσθήκη νέων αναφορών χωρίς καμία τροποποίηση στις κλάσεις του δέντρου (όπως αποδεικνύει η προσθήκη του `TreeJsonVisitor` για το UI).

**Εναλλακτική λύση που απορρίφθηκε:**
Ενσωμάτωση μεθόδων `count_posts()`, `to_outline()` και `to_ui_json()` απευθείας μέσα στις κλάσεις `CategoryComponent`, `Category` και `CategoryGroup`. Απορρίφθηκε διότι παραβιάζει το SRP (φορτώνει τις κλάσεις του δέντρου με ευθύνες στατιστικών και μορφοποίησης UI) και το OCP (κάθε νέα εξαγωγή απαιτεί τροποποίηση όλων των κλάσεων κόμβων).

---

### 5. Adapter (Ενοποίηση Εξωτερικών Παρόχων Ταυτότητας OAuth 2.0 / OIDC)

* **Διάγραμμα UML:** `docs/uml/img/06e_pattern_adapter.png`
* **Αρχεία κώδικα:** `portal/collab/identity.py`, `portal/collab/services.py`, `portal/collab/web.py`
* **Ρόλοι UML:**
  * **Target:** `IdentityProvider` (`typing.Protocol` με `identify(token: str) -> ExternalIdentity`).
  * **Adaptee:** `GitHubClient` (`get_user(token)` -> `{"id", "login", "name", "email"}`, με πραγματική HTTP υλοποίηση `HttpGitHubClient` που ανακτά και το `/user/emails`) και `GoogleClient` (`userinfo(token)` -> `{"sub", "email", "email_verified", "name"}`).
  * **Adapter:** `GitHubAdapter` και `GoogleAdapter` (μεταφράζουν τα πεδία και τους κανόνες επαλήθευσης email κάθε παρόχου στο κοινό `ExternalIdentity`).
  * **Client:** `AuthService` (`login_external(provider, token)`).

**Πρόβλημα που λύνει στην εφαρμογή:**
Οι εξωτερικοί πάροχοι (GitHub REST API, Google OIDC) επιστρέφουν ασύμβατα JSON σχήματα (`id`/`login` έναντι `sub`, κρυφό email στο GitHub έναντι `email_verified` στη Google). Το πρότυπο Adapter απομονώνει τη μετάφραση σε ξεχωριστές κλάσεις, επιτρέποντας στην `AuthService` να συνεργάζεται ομοιόμορφα μόνο με το `IdentityProvider`, ενώ στους ελέγχους ο `HttpGitHubClient` αντικαθίσταται από fake client χωρίς εξωτερικές κλήσεις δικτύου. Παράλληλα, η ανταλλαγή `code -> access_token` της ροής OAuth 2.0 απομονώνεται στη διεπαφή `OAuthTokenExchanger` (`HttpGitHubOAuthExchanger`).

**Εναλλακτική λύση που απορρίφθηκε:**
Διακλαδώσεις `if provider == "github": ... elif provider == "google": ...` με απευθείας κλήσεις `urllib` μέσα στην `AuthService.login_external()`. Απορρίφθηκε διότι δεσμεύει την υπηρεσία αυθεντικοποίησης με τις λεπτομέρειες κάθε εξωτερικού API (παραβίαση SRP/DIP), δυσκολεύει την προσθήκη νέου IdP (παραβίαση OCP) και καθιστά τα unit tests εξαρτημένα από το δίκτυο.

---

### 6. Repository (Αποσύνδεση Πεδίου από την Αποθήκευση — InMemory, SQLite & PostgreSQL)

* **Διάγραμμα UML:** `docs/uml/img/06f_pattern_repository.png`
* **Αρχεία κώδικα:** `portal/collab/repositories.py`, `portal/collab/postgres_repositories.py`, `portal/collab/web.py` *(και αντίστοιχα στο `todo-api/` για το Θέμα 2)*
* **Ρόλοι UML:**
  * **Repository Interface:** Τέσσερα ανεξάρτητα `typing.Protocol`: `UserRepository`, `PostRepository`, `ContactRepository`, `ConversationRepository`.
  * **ConcreteRepository:**
    * Μνήμης: `InMemory*Repository` (για γρήγορα tests & τοπική εκτέλεση).
    * SQLite: `Sqlite*Repository` (τοπική μονιμότητα με WAL mode και custom SQL συνάρτηση `fold()` για ελληνική case-insensitive αναζήτηση).
    * PostgreSQL (Neon Cloud): `Postgres*Repository` (`psycopg` v3, παραμετροποιημένα ερωτήματα, `STRPOS(LOWER(...), LOWER(...))`, transactional save).
  * **Composition Root:** `build_services()` (`portal/collab/web.py`), το μόνο σημείο που επιλέγει backend βάσει `settings.database`.

**Πρόβλημα που λύνει στην εφαρμογή:**
Επιτρέπει στην επιχειρησιακή λογική (`domain.py`, `services.py`) να παραμένει 100% ανεξάρτητη από το μέσο αποθήκευσης. Η εφαρμογή μεταφέρθηκε από μνήμη και SQLite σε cloud PostgreSQL (Neon) απλώς προσθέτοντας το `postgres_repositories.py` και τρεις γραμμές στο `build_services()`, χωρίς καμία αλλαγή στις υπηρεσίες, ενώ όλα τα backends επαληθεύονται από τα ίδια contract tests (`pytest`). Αντίστοιχα, στο Θέμα 2 (`todo-api`) το Repository επιτρέπει πλήρη TDD έλεγχο χωρίς βάση δεδομένων.

**Εναλλακτική λύση που απορρίφθηκε:**
Πρότυπο Active Record (π.χ. κληρονομικότητα των `User`, `Post`, `Conversation` από κλάση ORM ή απευθείας SQL queries μέσα στα Flask routes και στις υπηρεσίες). Απορρίφθηκε διότι δεσμεύει τις οντότητες πεδίου με το σχήμα της βάσης (παραβίαση DIP/SRP), εμποδίζει την εκτέλεση unit tests χωρίς ενεργή βάση και καθιστά τη μετάβαση από SQLite σε PostgreSQL δαπανηρή και επισφαλή.

---

## Γ.2 Τεκμηρίωση των Πέντε (5) Αρχών SOLID με Αυτούσια Αποσπάσματα Κώδικα

### 1. Single Responsibility Principle (SRP)

Κάθε επίπεδο και κάθε κλάση έχει έναν και μοναδικό λόγο αλλαγής:
* Το `domain.py` επιβάλλει αποκλειστικά τους κανόνες του πεδίου (π.χ. όρια μήκους τίτλου/περιεχομένου ενός `Post`) ανεξάρτητα από HTTP ή SQL.
* Το `services.py` διαχωρίζει τις περιπτώσεις χρήσης σε τέσσερις εξειδικευμένες υπηρεσίες (`AuthService`, `PostService`, `ContactService`, `ConversationService`).
* Το `web.py` περιορίζεται στη μετάφραση αιτημάτων HTTP σε κλήσεις υπηρεσιών και στην ενιαία αντιστοίχιση εξαιρέσεων πεδίου σε κωδικούς HTTP.

**Αυτούσιο απόσπασμα — Κανόνες πεδίου στο `portal/collab/domain.py`:**
```python
@dataclass
class Post:
    id: int
    author_id: int
    category: str              # διαδρομή φύλλου του δέντρου, π.χ. "hobby/arts"
    title: str
    content: str
    created_at: datetime = field(default_factory=now)

    def __post_init__(self) -> None:
        if not 5 <= len(self.title) <= 255:
            raise ValidationError("ο τίτλος πρέπει να έχει 5 έως 255 χαρακτήρες")
        if not 20 <= len(self.content) <= 1000:
            raise ValidationError("το περιεχόμενο πρέπει να έχει 20 έως 1000 χαρακτήρες")
```

**Αυτούσιο απόσπασμα — Επίπεδο HTTP στο `portal/collab/web.py`:**
```python
    # ---- Σφάλματα πεδίου -> κωδικοί HTTP, σε ένα σημείο ----
    for error, status in ((ValidationError, 422), (AuthError, 401), (Forbidden, 403),
                          (NotFound, 404)):
        app.register_error_handler(
            error, lambda e, status=status: (jsonify(error=str(e)), status))
```
```python
    @app.post("/posts")
    def create_post() -> ResponseReturnValue:
        post = s.posts.create(me(), field("category"), field("title"), field("content"))
        return jsonify(post_json(post, user_name(post.author_id))), 201, {
            "Location": f"/posts/{post.id}"
        }
```

---

### 2. Open/Closed Principle (OCP)

Οι κλάσεις του πυρήνα είναι ανοιχτές σε επέκταση αλλά κλειστές σε τροποποίηση. Χαρακτηριστικά παραδείγματα στην υλοποίησή μας:
* Η προσθήκη εξαγωγής JSON για το UI υλοποιήθηκε με τη νέα κλάση `TreeJsonVisitor` χωρίς καμία αλλαγή στις `CategoryComponent`, `Category`, `CategoryGroup`.
* Η προσθήκη PostgreSQL για το cloud deployment υλοποιήθηκε με τις κλάσεις `Postgres*Repository` στο `postgres_repositories.py` χωρίς καμία αλλαγή στις υπηρεσίες.
* Η προσθήκη νέου παρατηρητή ειδοποιήσεων απαιτεί μία μόνο κλήση `center.attach(...)` στο `build_services()`.

**Αυτούσιο απόσπασμα — Επέκταση λειτουργικότητας δέντρου στο `portal/collab/categories.py`:**
```python
class TreeJsonVisitor(CategoryVisitor):
    """Εξάγει το δέντρο κατηγοριών σε δομή JSON για το UI (ενότητες, ομάδες, φύλλα)."""

    def __init__(self) -> None:
        self._stack: list[list[dict[str, Any]]] = [[]]

    @property
    def nodes(self) -> list[dict[str, Any]]:
        return self._stack[0]

    def visit_category(self, category: Category) -> None:
        self._stack[-1].append({"name": category.name, "path": category.path, "is_leaf": True})

    def visit_group(self, group: CategoryGroup) -> None:
        children_list: list[dict[str, Any]] = []
        self._stack.append(children_list)
        for child in group.children:
            child.accept(self)
        self._stack.pop()
        if not group.name:
            self._stack[-1].extend(children_list)
        else:
            self._stack[-1].append({
                "name": group.name,
                "path": group.path,
                "is_leaf": False,
                "leaves": [{"name": leaf.name, "path": leaf.path} for leaf in group.leaves()],
                "children": children_list,
            })
```

---

### 3. Liskov Substitution Principle (LSP)

Κάθε υλοποίηση μιας διεπαφής ή υποκλάσης μπορεί να αντικαταστήσει τη βασική της αφαίρεση χωρίς να παραβιάζει τη συμπεριφορά που αναμένει ο καλών:
1. **Υποκλάσεις `Conversation`:** Η `ConversationService.add_member()` καλεί την `extended_with()` χωρίς να διακρίνει μεταξύ `PrivateConversation` και `GroupConversation`.
2. **Υλοποιήσεις `PostRepository`:** Οι `InMemoryPostRepository`, `SqlitePostRepository` και `PostgresPostRepository` τηρούν το ίδιο ακριβώς συμβόλαιο case-insensitive αναζήτησης και στα ελληνικά (με custom `fold()` στη SQLite επειδή το `LIKE` της SQLite περιορίζεται σε ASCII, και `STRPOS(LOWER(...), LOWER(...))` στην PostgreSQL) και περνούν τα ίδια contract tests.

**Αυτούσιο απόσπασμα — Πολυμορφική αντικαταστασιμότητα στο `portal/collab/services.py`:**
```python
    def add_member(self, user_id: int, conversation_id: int, contact_id: int) -> Conversation:
        """Ιδιωτική συνομιλία -> νέα ομαδική. Ομαδική -> νέο μέλος. Χωρίς έλεγχο τύπου."""
        conversation = self._member(user_id, conversation_id)
        if contact_id in conversation.member_ids:
            raise ValidationError("ο χρήστης είναι ήδη μέλος της συνομιλίας")
        if not self._contacts.are_contacts(user_id, contact_id):
            raise Forbidden("προσθέτεις μόνο χρήστες που είναι επαφές σου")
        result = conversation.extended_with(contact_id, self._conversations.next_id)
        self._conversations.save(result)
        self.send(user_id, result.id, f"Νέο μέλος στη συνομιλία: χρήστης {contact_id}")
        return result
```

**Αυτούσιο απόσπασμα — Ισοδύναμο συμβόλαιο ελληνικής αναζήτησης σε `repositories.py` (SQLite) και `postgres_repositories.py` (PostgreSQL):**
```python
# portal/collab/repositories.py (SqlitePostRepository)
        self._db.create_function("fold", 1, str.casefold, deterministic=True)
...
    def search(self, categories: Collection[str], q: str, limit: int, offset: int) -> list[Post]:
        marks = ", ".join("?" * len(categories))
        rows = self._db.execute(
            f"SELECT * FROM posts WHERE category IN ({marks}) "
            "AND (instr(fold(title), ?) > 0 OR instr(fold(content), ?) > 0) "
            "ORDER BY id DESC LIMIT ? OFFSET ?",
            (*categories, q.casefold(), q.casefold(), limit, offset)).fetchall()
        return [self._post(row) for row in rows]
```
```python
# portal/collab/postgres_repositories.py (PostgresPostRepository)
    def search(
        self, categories: Collection[str], q: str, limit: int, offset: int
    ) -> list[Post]:
        cat_list = list(categories)
        if not cat_list:
            return []
        with psycopg.connect(self._dsn) as conn:
            rows = conn.execute(
                "SELECT id, author_id, category, title, content, created_at "
                "FROM posts WHERE category = ANY(%s) "
                "AND (STRPOS(LOWER(title), LOWER(%s)) > 0 "
                "OR STRPOS(LOWER(content), LOWER(%s)) > 0) "
                "ORDER BY id DESC LIMIT %s OFFSET %s",
                (cat_list, q, q, limit, offset),
            ).fetchall()
        return [self._post(row) for row in rows]
```

---

### 4. Interface Segregation Principle (ISP)

Αντί για «παχιές» διεπαφές που υποχρεώνουν τους πελάτες να εξαρτώνται από μεθόδους που δεν χρησιμοποιούν, ορίστηκαν μικρές, εστιασμένες διεπαφές `typing.Protocol`: τέσσερα ξεχωριστά Repositories (ένα ανά οντότητα), καθώς και μονομεθοδικές διεπαφές για το `Observer` (`update`) και το `IdentityProvider` (`identify`).

**Αυτούσιο απόσπασμα — Εξειδικευμένες διεπαφές στο `portal/collab/repositories.py` και `events.py`:**
```python
# portal/collab/repositories.py
class UserRepository(Protocol):
    def add(self, user: User) -> User: ...
    def get(self, user_id: int) -> User | None: ...
    def by_email(self, email: str) -> User | None: ...


class PostRepository(Protocol):
    def add(self, post: Post) -> Post: ...
    def get(self, post_id: int) -> Post | None: ...
    def search(self, categories: Collection[str], q: str, limit: int, offset: int) -> list[Post]:
        """Posts των κατηγοριών που περιέχουν το q σε τίτλο ή περιεχόμενο, νεότερα πρώτα."""
        ...
    def count_by_category(self) -> dict[str, int]: ...


class ConversationRepository(Protocol):
    def next_id(self) -> int: ...
    def save(self, conversation: Conversation) -> None: ...
    def get(self, conversation_id: int) -> Conversation | None: ...
    def for_user(self, user_id: int) -> list[Conversation]: ...


class ContactRepository(Protocol):
    def save(self, contact: Contact) -> None: ...
    def remove(self, contact: Contact) -> None: ...
    def between(self, a: int, b: int) -> Contact | None: ...
    def for_user(self, user_id: int) -> list[Contact]: ...
```
```python
# portal/collab/events.py
class Observer(Protocol):
    def update(self, notification: Notification) -> None: ...
```

---

### 5. Dependency Inversion Principle (DIP) & Dependency Injection

Τα δομοστοιχεία υψηλού επιπέδου (`AuthService`, `PostService`, `ContactService`, `ConversationService`) δεν δημιουργούν ούτε εισάγουν συγκεκριμένες υλοποιήσεις βάσης δεδομένων ή εξωτερικών HTTP clients· εξαρτώνται αποκλειστικά από αφαιρέσεις (`Protocol`) που εγχέονται στον κατασκευαστή τους. Η συναρμολόγηση όλων των συγκεκριμένων υλοποιήσεων συγκεντρώνεται σε ένα μοναδικό Composition Root (`build_services()` στο `web.py`).

**Αυτούσιο απόσπασμα — Έγχυση αφαιρέσεων στο `portal/collab/services.py`:**
```python
class AuthService:
    def __init__(self, users: UserRepository, providers: Mapping[str, IdentityProvider]) -> None:
        self._users = users
        self._providers = providers
```
```python
class ConversationService:
    def __init__(self, conversations: ConversationRepository, posts: PostService,
                 contacts: ContactService, center: NotificationCenter) -> None:
        self._conversations = conversations
        self._posts = posts
        self._contacts = contacts
        self._center = center
```

**Αυτούσιο απόσπασμα — Composition Root στο `portal/collab/web.py`:**
```python
def build_services(settings: Settings, providers: Mapping[str, IdentityProvider]) -> Services:
    """Composition root: το μόνο σημείο που γνωρίζει συγκεκριμένες κλάσεις."""
    users: UserRepository
    post_repository: PostRepository
    contact_repository: ContactRepository
    conversation_repository: ConversationRepository
    if is_postgres_dsn(settings.database):
        users = PostgresUserRepository(settings.database)
        post_repository = PostgresPostRepository(settings.database)
        contact_repository = PostgresContactRepository(settings.database)
        conversation_repository = PostgresConversationRepository(settings.database)
    elif settings.database:
        users = SqliteUserRepository(settings.database)
        post_repository = SqlitePostRepository(settings.database)
        contact_repository = SqliteContactRepository(settings.database)
        conversation_repository = SqliteConversationRepository(settings.database)
    else:
        users = InMemoryUserRepository()
        post_repository = InMemoryPostRepository()
        contact_repository = InMemoryContactRepository()
        conversation_repository = InMemoryConversationRepository()
    center, inbox, streams = NotificationCenter(), Inbox(), LiveStreams()
    center.attach(inbox)                     # Observer: νέος παρατηρητής = μία γραμμή εδώ
    center.attach(streams)
    posts = PostService(post_repository, default_tree(), settings.per_page, settings.home_posts)
    contacts = ContactService(contact_repository, users, center)
    conversations = ConversationService(conversation_repository, posts, contacts, center)
    return Services(AuthService(users, providers), posts, contacts, conversations, inbox, streams)
```