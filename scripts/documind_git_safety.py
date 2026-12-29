"""Conservative history check; never prints matching secret values."""
import re
import subprocess
import sys

def git(*args):
    return subprocess.check_output(["git", *args], text=True, encoding="utf-8", errors="replace")

def forbidden(path):
    p = path.replace("\\", "/").lower()
    base = p.rsplit("/", 1)[-1]
    is_env = (base == ".env" or base.startswith(".env.") or base.endswith(".env") or ".env." in base)
    example = base.endswith((".example", ".sample", ".template"))
    return (is_env and not example) or base in {"credentials", "task-settings.local.json"} or base.endswith((".pem",".key",".pfx",".p12")) or p.startswith(("outputs/", ".venv/", "uploads/", "storage/"))

def main():
    paths = set(git("ls-files").splitlines())
    paths.update(git("log","--all","--format=","--name-only").splitlines())
    forbidden_paths = sorted(p for p in paths if p and forbidden(p))
    # Construct at runtime to avoid self-matching when this script is committed.
    patterns = [
        "(AK" + "IA|AS" + "IA)[A-Z0-9]{16}",
        "gh" + "[pousr]_[A-Za-z0-9]{30,}",
        "github_" + "pat_[A-Za-z0-9_]{40,}",
        "sk-" + "lf-[A-Za-z0-9-]{12,}",
        "-----BEGIN [A-Z ]*PRIVATE" + " KEY-----",
        "pc" + "sk_[A-Za-z0-9_-]{20,}",
    ]
    pattern = "|".join(patterns)
    # -G matches added/removed lines in commits; results are only hashes and paths.
    suspect = git("log","--all","--format=%h","--name-only","-G",pattern,"--")
    staged = git("diff","--cached","--unified=0","--no-color","--")
    staged_match = any(re.search(pattern, line[1:]) for line in staged.splitlines() if line.startswith("+") and not line.startswith("+++"))
    if forbidden_paths:
        print("Sensitive-looking tracked/history paths:", *forbidden_paths, sep="\n")
    if suspect.strip():
        print("Potential credential-containing commit hashes and paths:", suspect)
    if staged_match:
        print("A staged line matched a credential pattern; inspect locally, do not print it here.")
    if forbidden_paths or suspect.strip() or staged_match:
        print("STOP publication. Review before pushing. False positives are possible.")
        return 1
    print("No matches in bounded path and known-token checks. Manually review for other secret formats and private documents.")
    return 0

if __name__ == "__main__":
    raise SystemExit(main())
