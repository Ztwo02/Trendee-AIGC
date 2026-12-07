"""Scan staged and committed Git objects without printing credential values."""

import re
import subprocess
from pathlib import PurePosixPath

TOKEN = re.compile(
    rb"\b(?:sk-(?:proj-|svcacct-)?[A-Za-z0-9_-]{20,}"
    rb"|AIza[A-Za-z0-9_-]{35}|gh[pousr]_[A-Za-z0-9]{30,}"
    rb"|github_pat_[A-Za-z0-9_]{30,}|hf_[A-Za-z0-9]{25,}"
    rb"|(?:AKIA|ASIA)[A-Z0-9]{16})\b"
    rb"|-----BEGIN (?:[A-Z0-9]+ )*PRIVATE KEY-----"
    rb"|(?im:^[ \t]*[A-Z0-9_]*(?:API_KEY|ACCESS_TOKEN|SECRET_KEY)"
    rb"[ \t]*=[ \t]*['\"][^'\"\r\n]{12,}['\"])"
)


def git(*args: str) -> bytes:
    return subprocess.check_output(["git", *args])


def scan() -> set[str]:
    files = [git("ls-files", "--stage", "-z")]
    for tree in set(git("log", "--all", "--format=%T").decode().splitlines()):
        files.append(git("ls-tree", "-r", "-z", tree))

    findings = set()
    seen_blobs: dict[str, bool] = {}
    for file_list in files:
        for entry in file_list.split(b"\0"):
            if not entry:
                continue
            info, _, name = entry.partition(b"\t")
            mode, kind_or_id, stage_or_id = info.decode().split()
            if mode == "160000":  # Submodule commits are not files.
                continue
            object_id = stage_or_id if kind_or_id == "blob" else kind_or_id
            path = name.decode("utf-8", errors="replace")
            filename = PurePosixPath(path).name.lower()
            if filename != ".env.example" and (
                filename == ".env" or filename.startswith(".env.")
                or filename.endswith((".key", ".pem"))
            ):
                findings.add(path)
            if object_id not in seen_blobs:
                seen_blobs[object_id] = bool(TOKEN.search(git("cat-file", "blob", object_id)))
            if seen_blobs[object_id]:
                findings.add(path)
    return findings


if __name__ == "__main__":
    flagged = scan()
    if flagged:
        for file in sorted(flagged):
            print(f"Possible credential in Git: {file}")
        raise SystemExit(1)
    print("Clean: no credentials found in the Git index or reachable history")
