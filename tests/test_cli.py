import py_compile

import pytest

from proton.cli import TEMPLATE_FILES, create_project, main


def test_new_creates_project(tmp_path, monkeypatch, capsys):
    monkeypatch.chdir(tmp_path)
    assert main(["new", "myapp"]) == 0
    project = tmp_path / "myapp"
    assert sorted(p.name for p in project.iterdir()) == sorted(TEMPLATE_FILES)
    for filename in TEMPLATE_FILES:
        assert "{{name}}" not in (project / filename).read_text(encoding="utf-8")
    assert "<title>myapp</title>" in (project / "index.html").read_text(encoding="utf-8")
    py_compile.compile(str(project / "main.py"), cfile=str(tmp_path / "main.pyc"), doraise=True)
    assert "python main.py" in capsys.readouterr().out


def test_empty_folder_is_accepted(tmp_path):
    (tmp_path / "myapp").mkdir()
    create_project("myapp", str(tmp_path))
    assert (tmp_path / "myapp" / "main.py").is_file()


def test_non_empty_folder_is_left_untouched(tmp_path, monkeypatch, capsys):
    monkeypatch.chdir(tmp_path)
    (tmp_path / "myapp").mkdir()
    (tmp_path / "myapp" / "main.py").write_text("keep", encoding="utf-8")
    assert main(["new", "myapp"]) == 1
    assert (tmp_path / "myapp" / "main.py").read_text(encoding="utf-8") == "keep"
    assert "not an empty folder" in capsys.readouterr().err


def test_existing_file_is_refused(tmp_path):
    (tmp_path / "myapp").write_text("keep", encoding="utf-8")
    with pytest.raises(FileExistsError):
        create_project("myapp", str(tmp_path))


@pytest.mark.parametrize("name", ["", ".", "..", "a/b", "a\\b", "../x", "-x", ".x", "x.", "a<b", "x\n"])
def test_invalid_names(tmp_path, name):
    with pytest.raises(ValueError):
        create_project(name, str(tmp_path))
    assert list(tmp_path.iterdir()) == []


def test_no_command_prints_help(capsys):
    assert main([]) == 2
    assert "new" in capsys.readouterr().out
