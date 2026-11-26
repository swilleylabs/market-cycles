"""Offline smoke test: python -m pytest tests  (or just python tests/test_demo.py)"""
import os, sys, tempfile
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from cycle_scanner.cli import main


def test_demo_end_to_end():
    with tempfile.TemporaryDirectory() as d:
        out, csv = os.path.join(d, "r.html"), os.path.join(d, "r.csv")
        main(["--demo", "--quiet", "--out", out, "--csv", csv])
        html = open(out).read()
        assert "What season is the economy in?" in html and "DEMO MODE" in html
        assert os.path.getsize(csv) > 0


if __name__ == "__main__":
    test_demo_end_to_end(); print("ok")
