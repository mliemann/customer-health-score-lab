"""Release sync: dry run by default, fast-forward only, refuses dirty or diverged states."""

import subprocess

import publish_release as pr
import pytest

AT, DOT = "@", "."
EMAIL = "9+" + "bot" + AT + "users" + DOT + "noreply" + DOT + "github" + DOT + "com"


def git(cwd, *args):
    return subprocess.run(["git", *args], cwd=cwd, check=True, capture_output=True,
                          text=True).stdout.strip()


def commit(repo, name, text):
    (repo / name).write_text(text)
    git(repo, "add", name)
    git(repo, "commit", "-q", "-m", "add " + name)


@pytest.fixture
def setup(tmp_path, monkeypatch):
    terms = tmp_path / "terms.txt"
    terms.write_text("zzplaceholderterm\n")
    monkeypatch.setenv("PRIVACY_TERMS_FILE", str(terms))
    origin = tmp_path / "origin.git"
    target = tmp_path / "target.git"
    git(tmp_path, "init", "-q", "--bare", "-b", "main", str(origin))
    git(tmp_path, "init", "-q", "--bare", "-b", "main", str(target))
    work = tmp_path / "work"
    git(tmp_path, "clone", "-q", str(origin), str(work))
    for key, value in (("user.name", "bot"), ("user.email", EMAIL), ("commit.gpgsign", "false")):
        git(work, "config", key, value)
    git(work, "switch", "-q", "-c", "main")
    (work / "tools").mkdir()
    commit(work, "tools/privacy_identities.txt", EMAIL + "\n")
    git(work, "push", "-q", "origin", "main")
    return work, target


def target_head(target):
    out = subprocess.run(["git", "rev-parse", "refs/heads/main"], cwd=target,
                         capture_output=True, text=True)
    return out.stdout.strip() if out.returncode == 0 else None


def test_dry_run_pushes_nothing(setup):
    work, target = setup
    msg = pr.publish(work, str(target), "main", push=False)
    assert msg.startswith("dry run") and "(empty)" in msg
    assert target_head(target) is None


def test_push_then_fast_forward_then_up_to_date(setup):
    work, target = setup
    assert pr.publish(work, str(target), "main", push=True).startswith("pushed")
    assert target_head(target) == git(work, "rev-parse", "main")
    commit(work, "b.txt", "more\n")
    git(work, "push", "-q", "origin", "main")
    assert pr.publish(work, str(target), "main", push=True).startswith("pushed")
    assert target_head(target) == git(work, "rev-parse", "main")
    assert pr.publish(work, str(target), "main", push=True).startswith("up to date")


def test_refuses_diverged_target(setup, tmp_path):
    work, target = setup
    pr.publish(work, str(target), "main", push=True)
    other = tmp_path / "other"
    git(tmp_path, "clone", "-q", str(target), str(other))
    for key, value in (("user.name", "bot"), ("user.email", EMAIL), ("commit.gpgsign", "false")):
        git(other, "config", key, value)
    commit(other, "x.txt", "diverge\n")
    git(other, "push", "-q", "origin", "main")
    commit(work, "c.txt", "local\n")
    git(work, "push", "-q", "origin", "main")
    with pytest.raises(pr.Refused, match="diverged"):
        pr.publish(work, str(target), "main", push=True)


def test_refuses_dirty_tree_and_unpushed_main(setup):
    work, target = setup
    (work / "dirty.txt").write_text("x\n")
    with pytest.raises(pr.Refused, match="not clean"):
        pr.publish(work, str(target), "main", push=False)
    (work / "dirty.txt").unlink()
    commit(work, "d.txt", "not pushed\n")
    with pytest.raises(pr.Refused, match="is not origin/main"):
        pr.publish(work, str(target), "main", push=False)


def test_refuses_failing_privacy_scan(setup):
    work, target = setup
    commit(work, "leak.txt", "host 192" + DOT + "168" + DOT + "1" + DOT + "7\n")
    git(work, "push", "-q", "origin", "main")
    with pytest.raises(pr.Refused, match="privacy scan"):
        pr.publish(work, str(target), "main", push=True)
    assert target_head(target) is None


def test_refuses_unknown_identity(setup):
    work, target = setup
    with pytest.raises(pr.Refused, match="allowed identity"):
        pr.check_identities(work, "main", {"someone-else" + AT + "example" + DOT + "com"})
