"""Το επίπεδο HTTP (Flask). Μεταφράζει αιτήματα σε κλήσεις υπηρεσιών και τίποτε άλλο."""
from __future__ import annotations

from werkzeug.middleware.proxy_fix import ProxyFix

from .postgres_repositories import (
    PostgresContactRepository,
    PostgresConversationRepository,
    PostgresPostRepository,
    PostgresUserRepository,
    is_postgres_dsn,
)

import json
import secrets
from collections.abc import Iterable, Iterator, Mapping
from dataclasses import asdict, dataclass
from queue import Empty
from typing import Any
from urllib.parse import urlencode

from flask import Flask, Response, jsonify, redirect, request, session, url_for
from flask.typing import ResponseReturnValue

from .categories import default_tree
from .domain import AuthError, Conversation, Forbidden, NotFound, Post, User, ValidationError
from .events import Inbox, LiveStreams, NotificationCenter
from .identity import (
    GitHubAdapter,
    HttpGitHubClient,
    HttpGitHubOAuthExchanger,
    IdentityProvider,
    OAuthTokenExchanger,
)
from .repositories import (
    ContactRepository,
    ConversationRepository,
    InMemoryContactRepository,
    InMemoryConversationRepository,
    InMemoryPostRepository,
    InMemoryUserRepository,
    PostRepository,
    SqliteContactRepository,
    SqliteConversationRepository,
    SqlitePostRepository,
    SqliteUserRepository,
    UserRepository,
)
from .services import AuthService, ContactService, ConversationService, PostService
from .settings import Settings, get_settings
from .ui import register_ui, wants_html
# Claude: import settings   # UI-HOOK 1


@dataclass(frozen=True)
class Services:
    auth: AuthService
    posts: PostService
    contacts: ContactService
    conversations: ConversationService
    inbox: Inbox
    streams: LiveStreams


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


# ---- Αναπαράσταση JSON (ευθύνη του επιπέδου παρουσίασης, όχι του πεδίου) ----

def user_json(user: User) -> dict[str, Any]:
    return {"id": user.id, "name": user.name, "email": user.email}   # ποτέ το hash


def post_json(post: Post, author_name: str = "") -> dict[str, Any]:
    data = {**asdict(post), "created_at": post.created_at.isoformat()}
    if author_name:
        data["author_name"] = author_name
    return data


def conversation_json(conversation: Conversation, viewer: int) -> dict[str, Any]:
    return {"id": conversation.id, "title": conversation.title,
            "members": conversation.member_ids, "unseen": conversation.unseen_count(viewer),
            "messages": [{"from": m.author_id, "text": m.text, "seen": m.seen_by(viewer)}
                         for m in conversation.messages]}


def create_app(
    settings: Settings | None = None,
    providers: Mapping[str, IdentityProvider] | None = None,
    github_exchanger: OAuthTokenExchanger | None = None,
) -> Flask:
    """Application factory: κάθε κλήση φτιάχνει ανεξάρτητη εφαρμογή (χρήσιμο στα tests)."""
    settings = settings or get_settings()
    resolved_providers: dict[str, IdentityProvider] = dict(providers or {})
    if settings.github_client_id and settings.github_client_secret:
        resolved_providers.setdefault("github", GitHubAdapter(HttpGitHubClient()))
        if github_exchanger is None:
            github_exchanger = HttpGitHubOAuthExchanger(
                settings.github_client_id, settings.github_client_secret
            )
    s = build_services(settings, resolved_providers)
    app = Flask(__name__)
    setattr(app, "wsgi_app", ProxyFix(app.wsgi_app, x_for=1, x_proto=1, x_host=1))
    app.config.update(SECRET_KEY=settings.secret_key, SESSION_COOKIE_HTTPONLY=True,
                      SESSION_COOKIE_SAMESITE="Lax")
    app.json.ensure_ascii = False            # type: ignore[attr-defined]  # ελληνικά στο JSON

    def me() -> int:
        if "user_id" not in session:
            raise AuthError("απαιτείται σύνδεση")
        return int(session["user_id"])

    def field(name: str, kind: type = str) -> Any:
        data = request.get_json(silent=True)
        if not isinstance(data, dict) or type(data.get(name)) is not kind:   # το True δεν είναι int
            raise ValidationError(f"λείπει ή είναι λάθος το πεδίο: {name}")
        return data[name]

    def signed_in(user: User, status: int = 200) -> ResponseReturnValue:
        session.clear()
        session["user_id"] = user.id
        return jsonify(user_json(user)), status

    def user_name(user_id: int) -> str:
        try:
            return s.auth.user(user_id).name
        except NotFound:
            return f"Χρήστης {user_id}"

    def names_map(user_ids: Iterable[int]) -> dict[int, str]:
        return {uid: user_name(uid) for uid in set(user_ids)}

    # UI-HOOK 2: σελίδες HTML + context processor
    ui = register_ui(app, s, user_name,
                     bool(settings.github_client_id and github_exchanger is not None),
                     settings.per_page)

    # ---- Σφάλματα πεδίου -> κωδικοί HTTP, σε ένα σημείο ----
    for error, status in ((ValidationError, 422), (AuthError, 401), (Forbidden, 403),
                          (NotFound, 404)):
        app.register_error_handler(
            error, lambda e, status=status: (jsonify(error=str(e)), status))

    # ---- Αυθεντικοποίηση ----
    @app.post("/signup")
    def signup() -> ResponseReturnValue:
        return signed_in(s.auth.signup(field("name"), field("email"), field("password")), 201)

    @app.post("/login")
    def login() -> ResponseReturnValue:
        return signed_in(s.auth.login(field("email"), field("password")))

    @app.post("/login/<provider>")
    def login_external(provider: str) -> ResponseReturnValue:
        return signed_in(s.auth.login_external(provider, field("token")))

    @app.get("/auth/github")
    def github_oauth_start() -> ResponseReturnValue:
        if not settings.github_client_id or github_exchanger is None:
            raise NotFound("η σύνδεση με GitHub δεν έχει ρυθμιστεί")
        state = secrets.token_urlsafe(24)
        session["oauth_state"] = state
        redirect_uri = url_for("github_oauth_callback", _external=True)
        params = urlencode({
            "client_id": settings.github_client_id,
            "redirect_uri": redirect_uri,
            "scope": "read:user user:email",
            "state": state,
        })
        return redirect(f"https://github.com/login/oauth/authorize?{params}")

    @app.get("/auth/github/callback")
    def github_oauth_callback() -> ResponseReturnValue:
        if github_exchanger is None:
            raise NotFound("η σύνδεση με GitHub δεν έχει ρυθμιστεί")
        expected_state = session.pop("oauth_state", None)
        received_state = request.args.get("state", "")
        code = request.args.get("code", "")
        if not expected_state or not received_state or not secrets.compare_digest(
            str(expected_state), received_state
        ):
            raise AuthError("μη έγκυρη κατάσταση OAuth (state mismatch)")
        if not code:
            raise AuthError("λείπει ο κωδικός εξουσιοδότησης από το GitHub")
        redirect_uri = url_for("github_oauth_callback", _external=True)
        access_token = github_exchanger.exchange(code, redirect_uri)
        user = s.auth.login_external("github", access_token)
        session.clear()
        session["user_id"] = user.id
        return redirect("/")

    @app.post("/logout")
    def logout() -> ResponseReturnValue:
        session.clear()
        return "", 204

    @app.get("/me")
    def whoami() -> ResponseReturnValue:
        return jsonify(user_json(s.auth.user(me())))

    # ---- Posts και κατηγορίες ----
    @app.get("/")
    def home() -> ResponseReturnValue:
        if wants_html():               # UI-HOOK 3
           return ui.home()
        return jsonify({
            b: [post_json(p, user_name(p.author_id)) for p in posts]
            for b, posts in s.posts.home().items()
        })

    @app.get("/categories")
    def categories() -> ResponseReturnValue:
        return Response("\n".join(s.posts.outline()) + "\n", mimetype="text/plain")

    @app.get("/stats")
    def stats() -> ResponseReturnValue:
        return jsonify(s.posts.stats())

    @app.get("/posts")
    def search_posts() -> ResponseReturnValue:
        found = s.posts.search(request.args.get("category", ""), request.args.get("q", ""),
                               request.args.get("page", 1, type=int))
        return jsonify([post_json(p, user_name(p.author_id)) for p in found])

    @app.post("/posts")
    def create_post() -> ResponseReturnValue:
        post = s.posts.create(me(), field("category"), field("title"), field("content"))
        return jsonify(post_json(post, user_name(post.author_id))), 201, {
            "Location": f"/posts/{post.id}"
        }

    @app.get("/posts/<int:post_id>")
    def show_post(post_id: int) -> ResponseReturnValue:
        if wants_html():                      # UI-HOOK 4
            return ui.post_page(post_id)
        post = s.posts.get(post_id)
        return jsonify(post_json(post, user_name(post.author_id)))

    @app.post("/posts/<int:post_id>/contact")
    def contact_author(post_id: int) -> ResponseReturnValue:
        conversation = s.conversations.contact_author(me(), post_id, field("text"))
        return jsonify(conversation_json(conversation, me())), 201

    # ---- Συνομιλίες ----
    @app.get("/conversations")
    def list_conversations() -> ResponseReturnValue:
        return jsonify([{"id": c.id, "title": c.title, "unseen": c.unseen_count(me())}
                        for c in s.conversations.for_user(me())])

    @app.get("/conversations/<int:conversation_id>")
    def open_conversation(conversation_id: int) -> ResponseReturnValue:
        return jsonify(conversation_json(s.conversations.open(me(), conversation_id), me()))

    @app.post("/conversations/<int:conversation_id>/messages")
    def send_message(conversation_id: int) -> ResponseReturnValue:
        message = s.conversations.send(me(), conversation_id, field("text"))
        return jsonify({"from": message.author_id, "text": message.text}), 201

    @app.post("/conversations/<int:conversation_id>/members")
    def add_member(conversation_id: int) -> ResponseReturnValue:
        result = s.conversations.add_member(me(), conversation_id, field("user_id", int))
        return jsonify(conversation_json(result, me())), 201

    # ---- Επαφές ----
    @app.get("/contacts")
    def list_contacts() -> ResponseReturnValue:
        return jsonify([{"user_id": c.other(me()), "accepted": c.accepted,
                         "requested_by_me": c.user_id == me()}
                        for c in s.contacts.for_user(me())])

    @app.post("/contacts")
    def request_contact() -> ResponseReturnValue:
        return jsonify(asdict(s.contacts.request(me(), field("user_id", int)))), 201

    @app.put("/contacts/<int:user_id>")
    def accept_contact(user_id: int) -> ResponseReturnValue:
        return jsonify(asdict(s.contacts.accept(me(), user_id)))

    @app.delete("/contacts/<int:user_id>")
    def remove_contact(user_id: int) -> ResponseReturnValue:
        s.contacts.remove(me(), user_id)
        return "", 204

    # ---- Ειδοποιήσεις: pull (JSON) και push (Server-Sent Events) ----
    @app.get("/notifications")
    def notifications() -> ResponseReturnValue:
        return jsonify([{"kind": n.kind, **n.data} for n in s.inbox.take(me())])

    @app.get("/notifications/stream")
    def stream() -> ResponseReturnValue:
        user_id = me()
        queue = s.streams.open(user_id)

        def events() -> Iterator[str]:
            yield ": connected\n\n"
            while True:
                try:
                    n = queue.get(timeout=settings.keepalive)
                    payload = json.dumps(n.data, ensure_ascii=False)
                    yield f"event: {n.kind}\ndata: {payload}\n\n"
                except Empty:
                    yield ": keep-alive\n\n"

        response = Response(events(), mimetype="text/event-stream",
                            headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"})
        response.call_on_close(lambda: s.streams.close(user_id, queue))
        return response

# ---- Βοηθητικά endpoints για το Frontend UI ----
    @app.get("/api/ui/categories")
    def ui_categories() -> ResponseReturnValue:
        return jsonify(s.posts.tree_json())

    @app.get("/api/ui/posts/<int:post_id>")
    def ui_show_post(post_id: int) -> ResponseReturnValue:
        post = s.posts.get(post_id)
        viewer = int(session["user_id"]) if "user_id" in session else None
        existing = (
            s.conversations.private_between(viewer, post.author_id)
            if viewer is not None and viewer != post.author_id
            else None
        )
        return jsonify({
            **post_json(post, user_name(post.author_id)),
            "is_mine": viewer == post.author_id,
            "existing_conversation_id": existing.id if existing else None,
        })

    @app.get("/api/ui/state")
    def ui_state() -> ResponseReturnValue:
        uid = me()
        current_user = s.auth.user(uid)
        convs = s.conversations.for_user(uid)
        contacts = s.contacts.for_user(uid)
        all_ids: set[int] = {uid}
        for c in convs:
            all_ids.update(c.member_ids)
        for ct in contacts:
            all_ids.add(ct.other(uid))
        names = names_map(all_ids)
        return jsonify({
            "me": user_json(current_user),
            "conversations": [
                {
                    "id": c.id,
                    "kind": c.kind,
                    "title": c.display_title(uid, names),
                    "other_user_id": c.other_member_id(uid),
                    "members": [{"id": mid, "name": names[mid]} for mid in c.member_ids],
                    "unseen": c.unseen_count(uid),
                    "page_size": c.page_size,
                }
                for c in convs
            ],
            "unread_conversations": sum(1 for c in convs if c.unseen_count(uid) > 0),
            "contacts": [
                {
                    "user_id": ct.other(uid),
                    "name": names[ct.other(uid)],
                    "accepted": ct.accepted,
                    "requested_by_me": ct.user_id == uid,
                }
                for ct in contacts
            ],
            "pending_requests_count": sum(
                1 for ct in contacts if not ct.accepted and ct.user_id != uid
            ),
        })

    @app.get("/api/ui/conversations/<int:conversation_id>")
    def ui_open_conversation(conversation_id: int) -> ResponseReturnValue:
        uid = me()
        before = request.args.get("before", type=int)
        limit = request.args.get("limit", type=int)
        conversation = (
            s.conversations.open(uid, conversation_id)
            if before is None
            else s.conversations.peek(uid, conversation_id)
        )
        items, has_more = conversation.message_slice(limit=limit, before=before)
        all_ids = set(conversation.member_ids) | {m.author_id for _, m in items}
        names = names_map(all_ids)
        return jsonify({
            "id": conversation.id,
            "kind": conversation.kind,
            "title": conversation.display_title(uid, names),
            "other_user_id": conversation.other_member_id(uid),
            "page_size": conversation.page_size,
            "members": [{"id": mid, "name": names[mid]} for mid in conversation.member_ids],
            "unseen": conversation.unseen_count(uid),
            "has_more": has_more,
            "next_before": items[0][0] if items else 0,
            "messages": [
                {
                    "index": idx,
                    "from": m.author_id,
                    "author_name": names[m.author_id],
                    "text": m.text,
                    "created_at": m.created_at.isoformat(),
                    "seen": m.seen_by(uid),
                }
                for idx, m in items
            ],
        })

    return app
