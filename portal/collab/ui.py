"""Επίπεδο HTML του UI: προβολές Jinja2 και αποκλειστικές διαδρομές σελίδων.

Ευθύνη: μετατροπή των δεδομένων των υπηρεσιών σε context για τα templates.
Δεν περιέχει επιχειρησιακή λογική· αυτή μένει στις υπηρεσίες (services.py).
"""
from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass
from typing import TYPE_CHECKING, Any

from flask import Flask, abort, jsonify, redirect, render_template, request, session
from flask.typing import ResponseReturnValue

from .domain import AuthError, NotFound, User

if TYPE_CHECKING:  # αποφυγή κυκλικής εισαγωγής με το web.py
    from .web import Services

BRANCHES: dict[str, str] = {"hobby": "Χόμπι", "study": "Σπουδές", "team": "Ομάδες"}
HOME_PER_BRANCH = 8


def wants_html() -> bool:
    """Content negotiation: HTML μόνο όταν ο client το προτιμά ρητά έναντι του JSON."""
    best = request.accept_mimetypes.best_match(["application/json", "text/html"])
    return best is not None and best == "text/html" and request.accept_mimetypes[best] > request.accept_mimetypes["application/json"]


# ---- Επίπεδη αναπαράσταση του δέντρου κατηγοριών (tree_json) ----------------
# ΜΟΝΑΔΙΚΟ ΣΗΜΕΙΟ που γνωρίζει το σχήμα του tree_json(). Είναι ανεκτικό σε
# αρκετές μορφές (λίστα/λεξικό, κλειδιά id|path|name|label, children|items|...).

_VALUE_KEYS = ("id", "path", "key", "value", "slug", "name")
_LABEL_KEYS = ("label", "title", "name")
_CHILD_KEYS = ("children", "items", "subcategories", "categories", "groups", "leaves")


@dataclass(frozen=True)
class CategoryNode:
    value: str      # η τιμή που στέλνεται στο API (category=...)
    label: str      # η ετικέτα εμφάνισης
    depth: int
    is_leaf: bool


def _first_str(node: dict[str, Any], keys: tuple[str, ...]) -> str | None:
    for key in keys:
        candidate = node.get(key)
        if isinstance(candidate, str) and candidate:
            return candidate
    return None


def _walk_named(name: str, sub: Any, depth: int, out: list[CategoryNode]) -> None:
    out.append(CategoryNode(name, name, depth, not sub))
    if sub:
        _walk(sub, depth + 1, out)


def _walk(node: Any, depth: int, out: list[CategoryNode]) -> None:
    if isinstance(node, list):
        for item in node:
            _walk(item, depth, out)
    elif isinstance(node, str):
        out.append(CategoryNode(node, node, depth, True))
    elif isinstance(node, dict):
        value = _first_str(node, _VALUE_KEYS)
        if value is None:                       # μορφή {όνομα: υποδέντρο}
            for name, sub in node.items():
                _walk_named(str(name), sub, depth, out)
            return
        label = _first_str(node, _LABEL_KEYS) or value
        children = next((node[k] for k in _CHILD_KEYS if node.get(k)), None)
        out.append(CategoryNode(value, label, depth, not children))
        if children:
            _walk(children, depth + 1, out)


def flatten_categories(tree: Any) -> list[CategoryNode]:
    """Προ-διάταξη (pre-order) όλων των κόμβων με βάθος και σημαία φύλλου."""
    out: list[CategoryNode] = []
    _walk(tree, 0, out)
    return out


def _positional_branch(nodes: list[CategoryNode], branch: str) -> int | None:
    """Εφεδρική αντιστοίχιση: το επίπεδο με ακριβώς 3 κόμβους = οι 3 κλάδοι, με τη σειρά."""
    for depth in sorted({n.depth for n in nodes})[:2]:
        tops = [i for i, n in enumerate(nodes) if n.depth == depth]
        if len(tops) == len(BRANCHES):
            return tops[list(BRANCHES).index(branch)]
    return None


def branch_nodes(nodes: list[CategoryNode], branch: str) -> list[CategoryNode]:
    """Ο κόμβος-ρίζα του κλάδου ακολουθούμενος από όλους τους απογόνους του."""
    start = next(
        (i for i, n in enumerate(nodes) if branch in (n.value.lower(), n.label.lower())), None
    )
    if start is None:
        start = _positional_branch(nodes, branch)
    if start is None:
        return []
    end = start + 1
    while end < len(nodes) and nodes[end].depth > nodes[start].depth:
        end += 1
    return nodes[start:end]


# ---- Προβολές ---------------------------------------------------------------

class UiViews:
    """Συναρμολογεί το context των σελίδων. Καλείται και από το web.py (content negotiation)."""

    def __init__(self, services: Services, user_name: Callable[[int], str],
                 github_enabled: bool, per_page: int) -> None:
        self.s = services
        self.user_name = user_name
        self.github_enabled = github_enabled
        self.per_page = per_page

    def current_user(self) -> User | None:
        if "user_id" not in session:
            return None
        try:
            return self.s.auth.user(int(session["user_id"]))
        except NotFound:
            return None

    def _card(self, post: Any) -> dict[str, Any]:
        return {
            "id": post.id,
            "title": post.title,
            "content": post.content,
            "category": post.category,
            "author_name": self.user_name(post.author_id),
            "date": post.created_at.strftime("%d/%m/%Y"),
        }

    def home(self) -> str:
        grouped = self.s.posts.home()
        branches = []
        for key, label in BRANCHES.items():
            recent = sorted(grouped.get(key, []), key=lambda p: p.created_at, reverse=True)
            branches.append({"key": key, "label": label,
                             "posts": [self._card(p) for p in recent[:HOME_PER_BRANCH]]})
        return render_template("home.html", branches=branches)

    def branch(self, branch: str) -> str:
        nodes = branch_nodes(flatten_categories(self.s.posts.tree_json()), branch)
        base = nodes[0].depth if nodes else 0
        filters = [{"value": n.value, "label": n.label, "depth": n.depth - base,
                    "is_leaf": n.is_leaf} for n in nodes[1:]]
        return render_template(
            "branch.html", branch=branch, branch_label=BRANCHES[branch],
            root_value=nodes[0].value if nodes else branch, filters=filters,
            per_page=self.per_page,
        )

    def post_page(self, post_id: int) -> str:
        post = self.s.posts.get(post_id)
        user = self.current_user()
        viewer = user.id if user else None
        is_mine = viewer == post.author_id
        existing = (
            self.s.conversations.private_between(viewer, post.author_id)
            if viewer is not None and not is_mine else None
        )
        return render_template(
            "post.html", post=post, author_name=self.user_name(post.author_id),
            is_mine=is_mine, existing_conversation_id=existing.id if existing else None,
        )

    def new_post(self) -> str:
        nodes = flatten_categories(self.s.posts.tree_json())
        groups: list[dict[str, Any]] = []
        for key, label in BRANCHES.items():
            leaves = [n for n in branch_nodes(nodes, key)[1:] if n.is_leaf]
            if leaves:
                groups.append({"label": label, "leaves": [
                    {"value": n.value, "label": n.label} for n in leaves]})
        if not groups:                                   # εφεδρικά: όλα τα φύλλα
            groups = [{"label": "Κατηγορίες", "leaves": [
                {"value": n.value, "label": n.label} for n in nodes if n.is_leaf]}]
        return render_template("new_post.html", groups=groups)


def register_ui(app: Flask, services: Services, user_name: Callable[[int], str],
                github_enabled: bool, per_page: int) -> UiViews:
    """Καταχωρεί τις σελίδες HTML και επιστρέφει τις προβολές για το web.py."""
    views = UiViews(services, user_name, github_enabled, per_page)

    @app.context_processor
    def inject_globals() -> dict[str, Any]:
        return {"current_user": views.current_user(), "github_enabled": github_enabled,
                "branch_labels": BRANCHES}

    @app.get("/branches/<branch>")
    def ui_branch(branch: str) -> ResponseReturnValue:
        if branch not in BRANCHES:
            abort(404)
        return views.branch(branch)

    @app.get("/posts/new")
    def ui_new_post() -> ResponseReturnValue:
        if views.current_user() is None:
            return redirect("/")
        return views.new_post()

    @app.get("/login")
    def ui_login_page() -> ResponseReturnValue:
        if views.current_user() is not None:
            return redirect("/")
        return render_template("login.html")

    @app.get("/signup")
    def ui_signup_page() -> ResponseReturnValue:
        if views.current_user() is not None:
            return redirect("/")
        return render_template("signup.html")

    @app.get("/messenger")
    def ui_messenger() -> ResponseReturnValue:
        if views.current_user() is None:
            return redirect("/login")
        return render_template("messenger.html")

    @app.get("/api/ui/activity")
    def ui_activity() -> ResponseReturnValue:
        """Χρόνος τελευταίου μηνύματος ανά συνομιλία (για ταξινόμηση «νεότερες πρώτα»)."""
        if "user_id" not in session:
            raise AuthError("απαιτείται σύνδεση")
        uid = int(session["user_id"])
        return jsonify({
            str(c.id): (c.messages[-1].created_at.isoformat() if c.messages else "")
            for c in services.conversations.for_user(uid)
        })

    return views
