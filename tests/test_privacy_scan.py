"""Scanner tests. Every planted value is built at run time so this file stays clean."""

import subprocess

import privacy_scan as ps
import pytest

AT, DOT = "@", "."


def kinds(text, **kw):
    return [f.kind for f in ps.Scanner(**kw).scan_text(text, "x")]


@pytest.mark.parametrize(
    "value, kind",
    [
        ("jane" + DOT + "doe" + AT + "mail" + DOT + "test" + "co" + DOT + "com", "email"),
        ("192" + DOT + "168" + DOT + "1" + DOT + "20", "ip address"),
        ("10" + DOT + "0" + DOT + "4" + DOT + "7", "ip address"),
        ("subnet 172" + DOT + "20" + DOT + "5 is home", "lan prefix"),
        ("C:" + "\\" + "Users" + "\\" + "jdoe" + "\\" + "proj", "home path"),
        ("/" + "Users" + "/" + "jdoe" + "/proj", "home path"),
        ("/" + "home" + "/" + "jdoe" + "/proj", "home path"),
        ("gh" + "p_" + "A" * 36, "github token"),
        ("s" + "k-" + "ant-" + "b" * 30, "api key"),
        ("AK" + "IA" + "ABCDEFGHIJKLMNOP", "aws key"),
        ("-----BEGIN " + "RSA PRIVATE KEY-----", "private key"),
        ("api_" + "key = '" + "z" * 20 + "'", "secret assignment"),
    ],
)
def test_catches_each_kind(value, kind):
    found = ps.Scanner().scan_text(value, "f.txt")
    assert kind in [f.kind for f in found]
    for f in found:  # masked: the full value is never echoed
        assert value not in f.shown


@pytest.mark.parametrize(
    "value",
    [
        "someone" + AT + "example" + DOT + "com",
        "123+bot" + AT + "users" + DOT + "noreply" + DOT + "github" + DOT + "com",
        "noreply" + AT + "anthropic" + DOT + "com",
        "127" + DOT + "0" + DOT + "0" + DOT + "1",
        "192" + DOT + "0" + DOT + "2" + DOT + "10",
        "version 1" + DOT + "2" + DOT + "999" + DOT + "4",
        "/" + "home" + "/" + "runner" + "/work",
        "C:" + "\\" + "Users" + "\\" + "<you>" + "\\" + "proj",
        "~/projects/lab",
    ],
)
def test_allows_public_test_values(value):
    assert kinds(value) == []


def test_terms_are_case_insensitive_and_never_printed():
    term = "Zan" + "zibar" + "Corp"
    found = ps.Scanner(terms=[term]).scan_text("we met at " + term.upper() + " today", "n.md")
    assert [f.kind for f in found] == ["personal term"]
    assert term.lower() not in str(found[0]).lower()


def test_allowlist_blanks_public_strings_before_term_check():
    term = "Qu" + "ill"
    site = "https://" + term.lower() + "site" + DOT + "example"
    s = ps.Scanner(terms=[term], allow=[site])
    assert s.scan_text("see " + site + " for more", "r.md") == []
    assert [f.kind for f in s.scan_text(term + " wrote this", "r.md")] == ["personal term"]


def _git(repo, *args, env=None):
    subprocess.run(["git", *args], cwd=repo, check=True, capture_output=True, env=env)


# Planted identity values, built at run time so this file stays clean.
HANDLE = "pl" + "umtree"
OWNER_EMAIL = "9+" + HANDLE + AT + "users" + DOT + "noreply" + DOT + "github" + DOT + "com"
DISPLAY_NAME = "Rowan" + " " + "Q" + "uill"


@pytest.fixture
def repo(tmp_path):
    _git(tmp_path, "init", "-q")
    _git(tmp_path, "config", "user.name", HANDLE)
    _git(tmp_path, "config", "user.email", OWNER_EMAIL)
    _git(tmp_path, "config", "commit.gpgsign", "false")
    (tmp_path / "tools").mkdir()
    (tmp_path / "tools" / "privacy_identities.txt").write_text(OWNER_EMAIL + "\n")
    return tmp_path


@pytest.fixture
def terms(monkeypatch, tmp_path_factory):
    path = tmp_path_factory.mktemp("t") / "terms.txt"
    path.write_text(HANDLE + "\n" + DISPLAY_NAME + "\n")
    monkeypatch.setenv("PRIVACY_TERMS_FILE", str(path))
    return path


def _commit(repo, filename="f.txt", text="clean\n", message="add", author=None, committer=None):
    import os

    env = dict(os.environ)
    if author:
        env["GIT_AUTHOR_NAME"], env["GIT_AUTHOR_EMAIL"] = author
    if committer:
        env["GIT_COMMITTER_NAME"], env["GIT_COMMITTER_EMAIL"] = committer
    (repo / filename).write_text(text)
    _git(repo, "add", filename)
    _git(repo, "commit", "-q", "-m", message, env=env)


def history(repo):
    return ps.run(["--history", "--repo", str(repo)])


def test_staged_mode_catches_planted_email(repo, terms):
    (repo / "ok.txt").write_text("nothing to see\n")
    _git(repo, "add", "ok.txt")
    assert ps.run(["--staged", "--require-terms", "--repo", str(repo)]) == 0
    (repo / "bad.txt").write_text("mail me: a" + AT + "b-mail" + DOT + "com\n")
    _git(repo, "add", "bad.txt")
    assert ps.run(["--staged", "--require-terms", "--repo", str(repo)]) == 1


def test_history_mode_finds_value_removed_later(repo, terms):
    _commit(repo, text="host 192" + DOT + "168" + DOT + "0" + DOT + "9\n")
    _commit(repo, text="clean\n", message="remove")
    assert ps.run(["--repo", str(repo)]) == 0  # working tree is clean now
    assert history(repo) == 1  # but history is not


def test_require_terms_fails_without_list(repo, monkeypatch, tmp_path_factory):
    monkeypatch.setenv("PRIVACY_TERMS_FILE", str(tmp_path_factory.mktemp("t") / "missing.txt"))
    assert ps.run(["--require-terms", "--repo", str(repo)]) == 1


# (a) display name next to the exact no-reply address passes, as author and as committer
def test_display_name_with_owner_noreply_passes_as_author(repo, terms):
    _commit(repo, author=(DISPLAY_NAME, OWNER_EMAIL))
    assert history(repo) == 0


def test_display_name_with_owner_noreply_passes_as_committer(repo, terms):
    _commit(repo, committer=(DISPLAY_NAME, OWNER_EMAIL))
    assert history(repo) == 0


def test_github_web_flow_committer_passes(repo, terms):
    _commit(repo, committer=("GitHub", "noreply" + AT + "github" + DOT + "com"))
    assert history(repo) == 0


# (b) display name with any other address fails
@pytest.mark.parametrize("field", ["author", "committer"])
def test_display_name_with_other_email_fails(repo, terms, field):
    other = (DISPLAY_NAME, "rowan" + AT + "mail-host" + DOT + "com")
    _commit(repo, **{field: other})
    assert history(repo) == 1


# (c) near-miss no-reply addresses fail
@pytest.mark.parametrize(
    "email",
    [
        "8+" + HANDLE + AT + "users.noreply.github.com",  # different id
        "9+" + HANDLE + "x" + AT + "users.noreply.github.com",  # different handle
        "9+" + HANDLE + AT + "users.noreply.github.com.evil",  # extra chars
        "x9+" + HANDLE + AT + "users.noreply.github.com",  # extra chars in front
    ],
)
def test_near_miss_noreply_fails(repo, terms, email):
    _commit(repo, author=(HANDLE, email))
    assert history(repo) == 1


# (d) the display name or handle anywhere else is still caught
def test_display_name_in_commit_message_fails(repo, terms):
    _commit(repo, message="notes from " + DISPLAY_NAME)
    assert history(repo) == 1


def test_display_name_in_file_fails(repo, terms):
    _commit(repo, text="written by " + DISPLAY_NAME + "\n")
    assert history(repo) == 1


def test_handle_in_file_fails_but_exact_address_passes(repo, terms):
    _commit(repo, text="contact " + OWNER_EMAIL + "\n")
    assert history(repo) == 0
    _commit(repo, filename="g.txt", text="by " + HANDLE + "\n")
    assert history(repo) == 1
