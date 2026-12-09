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


def _git(repo, *args):
    subprocess.run(["git", *args], cwd=repo, check=True, capture_output=True)


@pytest.fixture
def repo(tmp_path):
    _git(tmp_path, "init", "-q")
    _git(tmp_path, "config", "user.name", "Test")
    _git(tmp_path, "config", "user.email", "1+test" + AT + "users.noreply.github.com")
    _git(tmp_path, "config", "commit.gpgsign", "false")
    return tmp_path


def test_staged_mode_catches_planted_email(repo, monkeypatch, tmp_path_factory):
    terms = tmp_path_factory.mktemp("t") / "terms.txt"
    terms.write_text("placeholder-term\n")
    monkeypatch.setenv("PRIVACY_TERMS_FILE", str(terms))
    (repo / "ok.txt").write_text("nothing to see\n")
    _git(repo, "add", "ok.txt")
    assert ps.run(["--staged", "--require-terms", "--repo", str(repo)]) == 0
    (repo / "bad.txt").write_text("mail me: a" + AT + "b-mail" + DOT + "com\n")
    _git(repo, "add", "bad.txt")
    assert ps.run(["--staged", "--require-terms", "--repo", str(repo)]) == 1


def test_history_mode_finds_value_removed_later(repo, monkeypatch, tmp_path_factory):
    monkeypatch.setenv("PRIVACY_TERMS_FILE", str(tmp_path_factory.mktemp("t") / "none.txt"))
    (repo / "f.txt").write_text("host 192" + DOT + "168" + DOT + "0" + DOT + "9\n")
    _git(repo, "add", "f.txt")
    _git(repo, "commit", "-q", "-m", "add")
    (repo / "f.txt").write_text("clean\n")
    _git(repo, "commit", "-q", "-am", "remove")
    assert ps.run(["--repo", str(repo)]) == 0  # working tree is clean now
    assert ps.run(["--history", "--repo", str(repo)]) == 1  # but history is not


def test_history_mode_checks_author_email(repo, monkeypatch, tmp_path_factory):
    monkeypatch.setenv("PRIVACY_TERMS_FILE", str(tmp_path_factory.mktemp("t") / "none.txt"))
    _git(repo, "config", "user.email", "real" + AT + "person-mail" + DOT + "com")
    (repo / "f.txt").write_text("clean\n")
    _git(repo, "add", "f.txt")
    _git(repo, "commit", "-q", "-m", "add")
    assert ps.run(["--history", "--repo", str(repo)]) == 1


def test_require_terms_fails_without_list(repo, monkeypatch, tmp_path_factory):
    monkeypatch.setenv("PRIVACY_TERMS_FILE", str(tmp_path_factory.mktemp("t") / "missing.txt"))
    assert ps.run(["--require-terms", "--repo", str(repo)]) == 1


def test_history_allows_noreply_identity_even_with_handle_term(repo, monkeypatch, tmp_path_factory):
    handle = "pl" + "umtree"
    terms = tmp_path_factory.mktemp("t") / "terms.txt"
    terms.write_text(handle + "\n")
    monkeypatch.setenv("PRIVACY_TERMS_FILE", str(terms))
    _git(repo, "config", "user.email", "9+" + handle + AT + "users.noreply.github.com")
    (repo / "f.txt").write_text("clean\n")
    _git(repo, "add", "f.txt")
    _git(repo, "commit", "-q", "-m", "add")
    assert ps.run(["--history", "--repo", str(repo)]) == 0
    (repo / "g.txt").write_text("by " + handle + "\n")  # the handle in content is still caught
    _git(repo, "add", "g.txt")
    _git(repo, "commit", "-q", "-m", "more")
    assert ps.run(["--history", "--repo", str(repo)]) == 1
