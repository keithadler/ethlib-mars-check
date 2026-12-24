"""The coverage audit decides each row from definitions in the source, so test it on a tiny fake tree."""
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from marscheck import audit  # noqa: E402


def make_tree(tmp_path: Path) -> Path:
    lib = tmp_path / "EthLib" / "Cryptography" / "Bls"
    lib.mkdir(parents=True)
    (lib / "Exports.lean").write_text(
        "@[export eth_bls_fast_aggregate_verify]\ndef a := 1\n"
        "-- @[export eth_bls_sign]\n"
        "/- @[export eth_bls_fake] -/\n")
    (tmp_path / "lakefile.lean").write_text('require ssz from git "x"\n')
    return tmp_path


def test_exports_are_read_from_code_not_comments(tmp_path):
    assert audit.exports(make_tree(tmp_path)) == {"eth_bls_fast_aggregate_verify"}


def test_a_row_needs_a_real_definition(tmp_path):
    t = make_tree(tmp_path)
    bls = t / "EthLib" / "Cryptography" / "Bls"
    evidence = [("EthLib/Cryptography/Bls", "sign")]
    look = lambda: audit.find(t, audit.definitions(t), evidence)  # noqa: E731

    (bls / "Notes.lean").write_text('-- def sign := 1\n/- def sign := 1 -/\ntheorem sign_ok : True := trivial\ndef s := "def sign"\n')
    assert look() is None                                  # a comment, a theorem and a string are not definitions
    (bls / "Proofs").mkdir()
    (bls / "Proofs" / "Sign.lean").write_text("def sign := 1\n")
    assert look() is None                                  # neither is a helper inside the proofs
    (t / "EthLib" / "Other.lean").write_text("def sign := 1\n")
    assert look() is None                                  # nor the same name somewhere else
    (bls / "Moved.lean").write_text("\n@[inline] protected def Scheme.sign (x : Nat) := x\n")
    assert look() == "EthLib/Cryptography/Bls/Moved.lean:2 sign"


def test_a_pinned_dependency_counts_and_is_named_as_one(tmp_path):
    t = make_tree(tmp_path)
    assert audit.find(t, [], [("require", "ssz")]) == "lakefile.lean:1 (dependency)"
    assert audit.find(t, [], [("require", "rlp")]) is None


def test_hygiene_ignores_comments_and_strings(tmp_path):
    t = make_tree(tmp_path)
    (t / "EthLib" / "P.lean").write_text(
        "/-! this proof is kernel-checked without `native_decide` and has no sorry -/\n"
        "theorem a : True := trivial -- not a sorry\n"
        "theorem b : 1 = 1 := by native_decide\n"
        "theorem c : True := by sorry\n"
        'def words := ["sorry", "sort"]\n')
    h = audit.proof_hygiene(t)
    assert h["native_decide"] == ["EthLib/P.lean:3"]
    assert h["sorry"] == ["EthLib/P.lean:4"]
    assert h["axiom"] == []


def test_clock_and_network_reads_are_found(tmp_path):
    t = make_tree(tmp_path)
    (t / "EthLib" / "T.lean").write_text("def now : IO Nat := IO.monoMsNow\n-- IO.sleep 5\ndef r : BaseIO Nat := f\n")
    assert audit.time_and_io(t) == ["EthLib/T.lean:1: def now : IO Nat := IO.monoMsNow",
                                    "EthLib/T.lean:3: def r : BaseIO Nat := f"]


def test_the_recorded_audit_is_what_the_readme_says():
    d = json.loads((ROOT / "results" / "coverage.json").read_text())
    assert len(d["rows"]) == 16
    assert [r["primitive"] for r in d["rows"] if not r["covered"]] == ["XMSS hash-based signatures (post-quantum)"]
    assert all(bool(r["found_at"]) == r["covered"] for r in d["rows"])
    assert d["time_and_io"] == []
    assert d["hygiene"] == {"sorry": [], "native_decide": [], "axiom": []}
