"""What does EthLib cover? Read from its source, not from its README.

Run against a checkout of ethereum/EthLib. A row is covered when the library *defines* the thing: a
`def` with that name in non-proof Lean code, wherever the file lives. Paths are not guessed, so moving
a file cannot turn a "yes" into a "no". The place each definition was found is recorded.

"Covered" means defined. It does not mean proved correct: EthLib's SOUNDNESS.md says what is proved.
"""
from __future__ import annotations

import json
import re
import subprocess
from pathlib import Path

# (area, name, where the Ethereum specification defines it, evidence)
# Evidence is a list of alternatives. Each is (path prefix, definition name): the definition must sit
# under that prefix, which only keeps apart things that share a name (`sign` exists for three curves).
# ("require", x) is a dependency pinned in the lakefile instead of a definition.
CHECKLIST = [
    ("consensus", "BLS12-381 FastAggregateVerify (eth_ wrapper)", "consensus-specs bls.md",
     [("EthLib/Cryptography/Bls", "ethFastAggregateVerify")]),
    ("consensus", "BLS12-381 aggregate public keys", "consensus-specs bls.md",
     [("EthLib/Cryptography/Bls", "ethAggregatePubkeys")]),
    ("consensus", "BLS12-381 signing", "consensus-specs bls.md",
     [("EthLib/Cryptography/Bls", "sign")]),
    ("consensus", "KZG commitments, blob proofs (EIP-4844)", "consensus-specs deneb polynomial-commitments.md",
     [("EthLib/Cryptography/Kzg", "verifyBlobKzgProof")]),
    ("consensus", "KZG cells and recovery (PeerDAS, EIP-7594)", "consensus-specs fulu polynomial-commitments-sampling.md",
     [("EthLib/Cryptography/Kzg", "recoverCellsAndKzgProofs")]),
    ("consensus", "XMSS hash-based signatures (post-quantum)", "leanSig / leanSpec",
     [("EthLib/Cryptography/Xmss", "verify")]),
    ("consensus", "SHA-256", "FIPS 180-4", [("EthLib/Cryptography/Hash/Sha256", "hash")]),
    ("consensus", "SSZ encoding and merkleization", "consensus-specs ssz/simple-serialize.md",
     [("EthLib/Serialization/Ssz", "hashTreeRoot"), ("require", "ssz")]),
    ("consensus", "Beacon state transition", "consensus-specs beacon-chain.md",
     [("EthLib/Consensus", "stateTransition")]),
    ("consensus", "Fork choice", "consensus-specs fork-choice.md", [("EthLib/Consensus", "getHead")]),
    ("networking", "libp2p unsigned varint", "multiformats unsigned-varint",
     [("EthLib/Networking/Encoding/Varint", "encode")]),
    ("execution", "Keccak-256", "FIPS 202 / Yellow Paper", [("EthLib/Cryptography/Hash", "keccak256")]),
    ("execution", "secp256k1 ECDSA / ecrecover", "Yellow Paper, SEC 2", [("EthLib/Cryptography/Secp256k1", "recover")]),
    ("execution", "RLP", "Yellow Paper appendix B", [("EthLib/Serialization/Rlp", "encode")]),
    ("execution", "Merkle-Patricia trie", "Yellow Paper appendix D", [("EthLib/Execution/Trie", "root")]),
    ("execution", "EVM", "Yellow Paper", [("EthLib/Execution/Evm", "runFrame")]),
]

_DEF = re.compile(r"^\s*(?:@\[[^\]]*\]\s*)*(?:(?:protected|partial|noncomputable|public)\s+)*def\s+([\w.]+)")


def sources(root: Path):
    """The library's Lean files. The trusted setup is 2 MB of numbers, not code."""
    return (f for f in sorted((root / "EthLib").rglob("*.lean")) if f.name != "TrustedSetupData.lean")


def definitions(root: Path) -> list[tuple[str, int, str]]:
    """(path, line, last part of the name) of every `def` outside the proofs and the C exports."""
    out = []
    for f in sources(root):
        rel = f.relative_to(root)
        if {"Proofs", "Exports"} & set(rel.with_suffix("").parts):
            continue
        for i, code in code_lines(f.read_text()):
            m = _DEF.match(code)
            if m:
                out.append((str(rel), i, m.group(1).split(".")[-1]))
    return out


def find(root: Path, defs, evidence) -> str | None:
    """Where the first alternative that exists is, or None."""
    for prefix, name in evidence:
        if prefix == "require":
            for i, line in enumerate((root / "lakefile.lean").read_text().splitlines(), 1):
                if re.match(rf'\s*require\s+"?{name}"?\s', line + " "):
                    return f"lakefile.lean:{i} (dependency)"
            continue
        for path, line, d in defs:
            if path.startswith((prefix + "/", prefix + ".lean")) and name == d:
                return f"{path}:{line} {d}"
    return None


def exports(root: Path) -> set[str]:
    names: set[str] = set()
    for f in sources(root):
        for _, code in code_lines(f.read_text()):
            names.update(re.findall(r"@\[export (\w+)\]", code))
    return names


def code_lines(text: str):
    """(line number, code) with line comments, /- block comments and string contents removed.

    Strings matter: "sorry" is a word in the BIP-39 list, not an unfinished proof.
    """
    depth, string = 0, False
    for i, line in enumerate(text.splitlines(), 1):
        out, j = [], 0
        while j < len(line):
            two = line[j:j + 2]
            if string:
                if line[j] == "\\":
                    j += 1
                elif line[j] == '"':
                    string = False
                    out.append('"')
                j += 1
            elif two == "/-":
                depth += 1
                j += 2
            elif two == "-/" and depth:
                depth -= 1
                j += 2
            elif depth == 0 and two == "--":
                break
            elif depth == 0 and line[j:j + 3] == "'\"'":     # the character literal for a quote
                j += 3
            else:
                if depth == 0:
                    out.append(line[j])
                    string = line[j] == '"'
                j += 1
        yield i, "".join(out)


def proof_hygiene(root: Path) -> dict:
    """Words in the Lean source that weaken a proof, outside comments and the data file."""
    hits: dict[str, list[str]] = {"sorry": [], "native_decide": [], "axiom": []}
    for f in sources(root):
        for i, code in code_lines(f.read_text()):
            rel = f"{f.relative_to(root)}:{i}"
            if re.search(r"\bsorry\b", code):
                hits["sorry"].append(rel)
            if re.search(r"\bnative_decide\b", code):
                hits["native_decide"].append(rel)
            if re.match(r"\s*axiom\b", code):
                hits["axiom"].append(rel)
    return hits


def time_and_io(root: Path) -> list[str]:
    """Anything in the library that could read a clock, a network, a file or randomness.

    In Lean such a function has to run in `IO` (or `BaseIO`, `EIO`), so the type name is enough.
    """
    rx = re.compile(r"\b(IO|BaseIO|EIO)\b")
    return [f"{f.relative_to(root)}:{i}: {code.strip()[:100]}"
            for f in sources(root) for i, code in code_lines(f.read_text()) if rx.search(code)]


def run(root: Path) -> dict:
    git = lambda *a: subprocess.check_output(["git", "-C", str(root), *a], text=True).strip()  # noqa: E731
    defs = definitions(root)
    rows = []
    for area, name, spec, evidence in CHECKLIST:
        where = find(root, defs, evidence)
        rows.append({"area": area, "primitive": name, "spec": spec, "covered": where is not None, "found_at": where})
    return {
        "ethlib_commit": git("rev-parse", "HEAD"),
        "commit_date": git("log", "-1", "--format=%cI"),
        "toolchain": (root / "lean-toolchain").read_text().strip(),
        "definitions": len(defs),
        "exports": sorted(exports(root)),
        "rows": rows,
        "hygiene": proof_hygiene(root),
        "time_and_io": time_and_io(root),
    }


if __name__ == "__main__":
    import sys
    json.dump(run(Path(sys.argv[1])), sys.stdout, indent=2)
    print()
