import pytest
from conftest import FakeGitHub, FakeGoogle

from collab.domain import Forbidden
from collab.identity import ExternalIdentity, GitHubAdapter, GoogleAdapter, IdentityProvider


def test_adapters_translate_each_provider_to_the_same_target() -> None:
    providers: list[IdentityProvider] = [GitHubAdapter(FakeGitHub()), GoogleAdapter(FakeGoogle())]
    assert [p.identify("token") for p in providers] == [
        ExternalIdentity("github", "42", "Octo@Example.org", "octocat"),   # name=None -> login
        ExternalIdentity("google", "1093", "eleni@example.org", "Ελένη")]


def test_adapters_refuse_identities_without_usable_email() -> None:
    with pytest.raises(Forbidden):
        GitHubAdapter(FakeGitHub()).identify("hidden")
    with pytest.raises(Forbidden):
        GoogleAdapter(FakeGoogle()).identify("unverified")
