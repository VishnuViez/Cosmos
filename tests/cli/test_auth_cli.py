"""cosmos-auth: account management from the shell.

The CLI is the only path that can re-password a locked-out admin — the API's
``reset_user_password`` refuses admin targets on purpose — so these tests pin
both that capability and the guards that keep it from locking an instance out
of admin access entirely.
"""
import json
import time

import pytest

from tests.helpers.cli_loader import load_script


FUTURE = 10**11  # session expiry far enough out that _load_sessions keeps it


@pytest.fixture
def cli(tmp_path, monkeypatch):
    """The script, pointed at a throwaway data directory."""
    module = load_script("cosmos-auth")
    monkeypatch.setattr(module, "_AUTH_PATH", tmp_path / "auth.json")
    return module


def _seed(cli, users, sessions=None):
    cli._AUTH_PATH.parent.mkdir(parents=True, exist_ok=True)
    cli._AUTH_PATH.write_text(json.dumps({"users": users}, indent=2))
    if sessions is not None:
        (cli._AUTH_PATH.parent / "sessions.json").write_text(json.dumps(sessions))


def _hashed(password):
    import bcrypt
    return bcrypt.hashpw(password.encode(), bcrypt.gensalt()).decode()


def _run(cli, argv, stdin=None, monkeypatch=None):
    if stdin is not None:
        import io
        monkeypatch.setattr("sys.stdin", io.StringIO(stdin))
    args = cli._build_parser().parse_args(argv)
    return args.func(args)


def _users(cli):
    return json.loads(cli._AUTH_PATH.read_text())["users"]


def test_list_never_emits_password_hashes(cli, capsys):
    _seed(cli, {"admin": {"password_hash": _hashed("secret123"), "is_admin": True}})

    _run(cli, ["list"])

    out = capsys.readouterr().out
    assert "admin" in out
    assert "$2b$" not in out, "a bcrypt hash reached stdout"
    assert "password_hash" not in out


def test_set_password_rejects_under_the_minimum_length(cli, monkeypatch):
    _seed(cli, {"admin": {"password_hash": _hashed("secret123"), "is_admin": True}})
    before = _users(cli)["admin"]["password_hash"]

    with pytest.raises(SystemExit):
        _run(cli, ["set-password", "admin", "--stdin"], stdin="short\n", monkeypatch=monkeypatch)

    assert _users(cli)["admin"]["password_hash"] == before, "hash changed despite rejection"


def test_set_password_rejects_more_than_72_utf8_bytes(cli, monkeypatch):
    """bcrypt silently truncates past 72 bytes, so anything longer must be refused."""
    _seed(cli, {"admin": {"password_hash": _hashed("secret123"), "is_admin": True}})

    with pytest.raises(SystemExit):
        _run(cli, ["set-password", "admin", "--stdin"], stdin="é" * 40 + "\n",
             monkeypatch=monkeypatch)


def test_set_password_writes_a_verifiable_hash_for_an_admin(cli, monkeypatch):
    """The API refuses admin targets; the filesystem tool must not."""
    import bcrypt
    _seed(cli, {"admin": {"password_hash": _hashed("secret123"), "is_admin": True}})

    _run(cli, ["set-password", "admin", "--stdin"], stdin="brand-new-pw\n",
         monkeypatch=monkeypatch)

    stored = _users(cli)["admin"]["password_hash"]
    assert bcrypt.checkpw(b"brand-new-pw", stored.encode())


def test_set_password_revokes_that_users_sessions_only(cli, monkeypatch):
    _seed(
        cli,
        {
            "admin": {"password_hash": _hashed("secret123"), "is_admin": True},
            "bob": {"password_hash": _hashed("secret123"), "is_admin": False},
        },
        sessions={
            "tok-admin": {"username": "admin", "expiry": FUTURE},
            "tok-bob": {"username": "bob", "expiry": FUTURE},
        },
    )

    _run(cli, ["set-password", "admin", "--stdin"], stdin="brand-new-pw\n",
         monkeypatch=monkeypatch)

    sessions = json.loads((cli._AUTH_PATH.parent / "sessions.json").read_text())
    assert "tok-admin" not in sessions
    assert "tok-bob" in sessions, "revoked an unrelated user's session"


def test_set_password_backs_up_the_file_before_writing(cli, monkeypatch):
    _seed(cli, {"admin": {"password_hash": _hashed("original1"), "is_admin": True}})

    _run(cli, ["set-password", "admin", "--stdin"], stdin="brand-new-pw\n",
         monkeypatch=monkeypatch)

    backup = cli._AUTH_PATH.with_suffix(cli._AUTH_PATH.suffix + ".bak")
    assert backup.is_file(), "no .bak written"
    import bcrypt
    assert bcrypt.checkpw(
        b"original1", json.loads(backup.read_text())["users"]["admin"]["password_hash"].encode()
    ), "the backup does not hold the pre-change hash"


def test_create_refuses_a_reserved_username(cli, monkeypatch):
    _seed(cli, {"admin": {"password_hash": _hashed("secret123"), "is_admin": True}})

    with pytest.raises(SystemExit):
        _run(cli, ["create", "api", "--stdin"], stdin="brand-new-pw\n", monkeypatch=monkeypatch)

    assert "api" not in _users(cli)


def test_create_adds_a_user_with_a_working_password(cli, monkeypatch):
    import bcrypt
    _seed(cli, {"admin": {"password_hash": _hashed("secret123"), "is_admin": True}})

    _run(cli, ["create", "bob", "--stdin"], stdin="brand-new-pw\n", monkeypatch=monkeypatch)

    bob = _users(cli)["bob"]
    assert bob["is_admin"] is False
    assert bcrypt.checkpw(b"brand-new-pw", bob["password_hash"].encode())


def test_delete_refuses_the_last_admin(cli):
    _seed(cli, {"admin": {"password_hash": _hashed("secret123"), "is_admin": True}})

    with pytest.raises(SystemExit):
        _run(cli, ["delete", "admin"])

    assert "admin" in _users(cli)


def test_delete_removes_a_non_admin(cli):
    _seed(
        cli,
        {
            "admin": {"password_hash": _hashed("secret123"), "is_admin": True},
            "bob": {"password_hash": _hashed("secret123"), "is_admin": False},
        },
    )

    _run(cli, ["delete", "bob"])

    assert "bob" not in _users(cli)


def test_admin_off_refuses_the_last_admin(cli):
    _seed(cli, {"admin": {"password_hash": _hashed("secret123"), "is_admin": True}})

    with pytest.raises(SystemExit):
        _run(cli, ["admin", "admin", "--off"])

    assert _users(cli)["admin"]["is_admin"] is True


def test_admin_on_promotes_an_existing_user(cli):
    _seed(
        cli,
        {
            "admin": {"password_hash": _hashed("secret123"), "is_admin": True},
            "bob": {"password_hash": _hashed("secret123"), "is_admin": False},
        },
    )

    _run(cli, ["admin", "bob", "--on"])

    assert _users(cli)["bob"]["is_admin"] is True


def test_mutations_tell_the_operator_to_restart(cli, capsys, monkeypatch):
    """auth.json is read once at AuthManager construction, so a live server
    keeps serving the old hash until it reloads."""
    _seed(cli, {"admin": {"password_hash": _hashed("secret123"), "is_admin": True}})

    _run(cli, ["set-password", "admin", "--stdin"], stdin="brand-new-pw\n",
         monkeypatch=monkeypatch)

    assert "restart" in capsys.readouterr().err.lower()


def test_help_works_without_the_apps_heavy_dependencies(monkeypatch):
    """`cosmos help auth` spawns the script via its shebang, so it can run
    under an interpreter that has no pyotp/bcrypt. Importing the module and
    building the parser must not pull core.auth in at module level."""
    import sys

    monkeypatch.setitem(sys.modules, "pyotp", None)
    for stale in [m for m in sys.modules if m == "core" or m.startswith("core.")]:
        monkeypatch.delitem(sys.modules, stale, raising=False)

    module = load_script("cosmos-auth")

    assert module._build_parser().parse_args(["list"]).func
