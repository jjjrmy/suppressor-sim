"""The download for a person's own Modal account, without installing it."""

import importlib.util
import json
import subprocess
import sys
import tarfile
from pathlib import Path

import pytest

ROOT = Path(__file__).parents[2]


def load(name, path):
    spec = importlib.util.spec_from_file_location(name, path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


pack = load("runner_pack", ROOT / "runner/pack.py")


@pytest.fixture
def compiled(tmp_path):
    folder = tmp_path / "bin"
    folder.mkdir()
    (folder / "ssim_solver").write_text("not a real solver")
    (folder / "solver.json").write_text('{"commit": "abc1234"}')
    return folder


def test_only_what_a_run_needs_is_in_it(compiled, tmp_path):
    out = pack.stage(pack.solver(compiled, tmp_path)[1], tmp_path / "out")
    files = [str(p.relative_to(out)) for p in out.rglob("*") if p.is_file()]
    assert not [f for f in files if f.endswith((".cpp", ".H", ".h", ".ts", ".mjs", ".stl")) or "/rom/" in f or "handoffs" in f]
    assert not [f for f in files if f.endswith(".py") and "bad-idea" in (out / f).read_text().lower().replace(" ", "-")]
    assert {"licenses/LICENSE", "licenses/LICENSE-EXCEPTION.md", "licenses/AMReX.txt", "licenses/NOTICE.txt"} <= set(files)
    about = json.loads((out / "src/gcbench_simulate/payload/about.json").read_text())
    contract = json.loads((ROOT / "contract/version.json").read_text())
    assert about == {"contract": contract["contract"], "runner": pack.VERSION, "solver": "abc1234", "solver_version": contract["solver_version"]}


def test_other_libraries_are_refused(compiled, tmp_path):
    (compiled / "libcupti.so.12").write_text("x")
    with pytest.raises(SystemExit, match="libcupti"):
        pack.solver(compiled, tmp_path)


def test_the_app_loads_from_the_download_with_nothing_but_modal(compiled, tmp_path):
    """In a fresh Python that can't see this checkout, or any package the installer doesn't ask for"""
    archive, told = pack.solver(compiled, tmp_path)
    assert pack.solver(compiled, tmp_path / "again")[1] == told
    with tarfile.open(archive) as tar:
        assert tar.getnames() == ["ssim_solver", "licenses/LICENSE", "licenses/LICENSE-EXCEPTION.md", "licenses/AMReX.txt", "licenses/NOTICE.txt"] and tar.getmember("ssim_solver").mode == 0o755
    out = pack.stage(told | {"url": "https://example.com/solver.tar.gz"}, tmp_path / "out")
    code = """
import sys
sys.path[:0] = [sys.argv[1]]
class Refuse:
    def find_spec(self, name, path=None, target=None):
        if name.split(".")[0] in ("numpy", "scipy", "yaml", "trimesh", "manifold3d", "starlette"):
            raise ImportError(name)
sys.meta_path.insert(0, Refuse())
from gcbench_simulate import __main__ as m
home = m._home()
assert str(home.__file__).startswith(sys.argv[1]), home.__file__
assert sorted(home.app.registered_functions) == ["estimate", "prepare", "score", "solve", "watch", "web"]
print(home.about()["solver"])
"""
    r = subprocess.run([sys.executable, "-c", code, str(out / "src")], capture_output=True, text=True, cwd=tmp_path)
    assert r.returncode == 0 and r.stdout.strip() == "abc1234", r.stderr


def test_the_connection_code_can_be_read_back():
    import base64

    main = load("runner_main", ROOT / "runner/gcbench_simulate/__main__.py")
    word = main.code("https://me--gcbench-simulate-web.modal.run", "k" * 43)
    body = word.removeprefix("gcs1.")
    assert json.loads(base64.urlsafe_b64decode(body + "=" * (-len(body) % 4))) == {"a": "https://me--gcbench-simulate-web.modal.run", "k": "k" * 43}


def test_a_key_is_off_only_once_it_is_refused_every_time(monkeypatch):
    import urllib.error

    main = load("runner_main", ROOT / "runner/gcbench_simulate/__main__.py")
    codes = iter([401, None, 401, 503, 401, 401, 401])

    class Answer:
        __enter__ = __exit__ = lambda self, *_: None

    def answer(ask, timeout):
        code = next(codes)
        if code is None:
            return Answer()
        raise urllib.error.HTTPError(ask.full_url, code, "", {}, None)

    monkeypatch.setattr(main.urllib.request, "urlopen", answer)
    monkeypatch.setattr(main.time, "sleep", lambda _: None)
    assert main._refused("https://example.com", "old") and next(codes, "all used") == "all used"
