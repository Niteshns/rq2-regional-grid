import pytest
from scripts.checks import baseline_sync as sync


@pytest.mark.parametrize("source,dest", sync.PAIRS.items())
def test_eight_pairs(tmp_path, source, dest, monkeypatch, capsys):
    assert len(sync.PAIRS) == 8
    root = tmp_path / "source"
    copy = tmp_path / "copy"
    monkeypatch.setattr(sync, "REPO_ROOT", root)
    for a, b in sync.PAIRS.items():
        for path in (root / a, copy / b):
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_bytes(a.encode())
    args = ["--rq3-root", str(copy)]
    assert sync.main(args) == 0
    (copy / dest).write_bytes(b"changed")
    assert sync.main(args) == 1
    assert (copy / dest).read_bytes() == b"changed"
    (copy / dest).unlink()
    assert sync.main(args) == 1
    assert "FAIL " + str(root / source) in capsys.readouterr().out
