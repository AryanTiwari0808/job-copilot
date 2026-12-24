from pathlib import Path

import pytest
from typer.testing import CliRunner

from copilot.cli import app
from copilot.models import Profile, ProfileError

run = CliRunner().invoke


def test_valid_profile_loads(profile_path):
    assert Profile.load(profile_path).cgpa == 8.0


def test_every_missing_field_is_named(profile_path):
    text = profile_path.read_text(encoding="utf-8")
    profile_path.write_text(text.replace("cgpa: 8.0\n", "").replace("name: Test Person\n", ""))
    with pytest.raises(ProfileError) as caught:
        Profile.load(profile_path)
    assert [p.split(":")[0] for p in caught.value.problems] == ["name", "cgpa"]


def test_unfilled_example_is_rejected():
    example = Path(__file__).parent.parent / "profile.example.yaml"
    with pytest.raises(ProfileError, match=r"\[Your Name\]"):
        Profile.load(example)


def test_help_works():
    assert run(app, ["--help"]).exit_code == 0


def test_profile_check_command(profile_path, tmp_path):
    good = run(app, ["profile", "check", "--file", str(profile_path)])
    assert good.exit_code == 0
    assert "Profile OK: Test Person" in good.output
    missing = run(app, ["profile", "check", "--file", str(tmp_path / "none.yaml")])
    assert missing.exit_code == 1
    assert "not found" in missing.output
