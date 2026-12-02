"""Make one environment's deployer policy, split into the customer managed policies Operations attaches, its
settings role's policy and its app roles' permissions boundary (deploy/iam/README.md).

    python3 deploy/iam/split-policy.py --env qa          # writes deploy/iam/out/bmu-qa-deployer-policy-part<N>.json,
                                                         # bmu-qa-settings-policy.json and
                                                         # bmu-qa-role-boundary-policy.json
    python3 deploy/iam/split-policy.py --check           # only checks that every committed environment's fits
    python3 deploy/iam/split-policy.py --env qa --json   # prints the parts as a JSON list of documents, for ./bmu aws
                                                         # rehearsal-vpc and pipeline (policy_parts)
    python3 deploy/iam/split-policy.py --env qa --boundary-json   # prints the boundary, compact, for rehearsal-vpc

--env is the environment's BMU_ENV_NAME (qa, prod), not its ./bmu aws name (ucb-qa, ucb-prod).

bmu-deployer-policy.json, bmu-settings-policy.json and bmu-role-boundary-policy.json are the only copies of the
policies: templates in which @ENV@
stands for the environment's name and @Env@ for it capitalised (in a statement's Sid), so that QA's roles reach only
bmu-qa-… and production's only bmu-prod-… (PA2). What's made from them is never stored (out/ isn't committed). A
customer managed policy holds at most 6,144 characters, whitespace not counted, and a role at most 10 managed
policies; the deployer policy is split between whole statements into at most MAX_PARTS parts, each repeating the
region Deny (OnlyItsRegion), so that no part on its own allows anything outside the region.
"""
import json
import re
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
POLICY = HERE / "bmu-deployer-policy.json"
SETTINGS_POLICY = HERE / "bmu-settings-policy.json"
BOUNDARY_POLICY = HERE / "bmu-role-boundary-policy.json"
ENVIRONMENTS = HERE.parent / "environments"
OUT = HERE / "out"
LIMIT = 6144
MAX_PARTS = 3
REGION_DENY = "OnlyItsRegion"
# No hyphen, so that bmu-qa-* can't match another environment's bmu-qa-x-…; and not the state bucket's bmu-tfstate-….
ENV_NAME = re.compile(r"^[a-z][a-z0-9]{1,15}$")
RESERVED = {"tfstate"}


def size(doc) -> int:
    """The length AWS counts: the JSON without whitespace (no string in the policy contains any)."""
    return len(json.dumps(doc, separators=(",", ":")))


def check_env(env: str) -> str:
    if not ENV_NAME.match(env) or env in RESERVED:
        raise ValueError(f"'{env}' can't name an environment's policy: 2 to 16 lowercase letters or digits, starting "
                         f"with a letter, no hyphen, and not {', '.join(sorted(RESERVED))}")
    return env


def render(template: Path, env: str) -> dict:
    """The template with the environment's name in it."""
    text = template.read_text().replace("@ENV@", check_env(env)).replace("@Env@", env.capitalize())
    if "@" in text:
        raise ValueError(f"{template.name} has a placeholder other than @ENV@ and @Env@")
    return json.loads(text)


def split(policy: dict) -> list[dict]:
    """First-fit by size, largest statement first; each part keeps the policy's order and starts with the Deny."""
    deny = [s for s in policy["Statement"] if s.get("Sid") == REGION_DENY]
    if len(deny) != 1:
        raise ValueError(f"the policy needs exactly one {REGION_DENY} statement")
    rest = [s for s in policy["Statement"] if s.get("Sid") != REGION_DENY]
    order = {id(s): i for i, s in enumerate(rest)}
    parts: list[list[dict]] = []
    for st in sorted(rest, key=lambda s: -size(s)):
        for part in parts:
            if size(_doc(policy, deny + part + [st])) <= LIMIT:
                part.append(st)
                break
        else:
            if size(_doc(policy, deny + [st])) > LIMIT:
                raise ValueError(f"statement {st.get('Sid')} alone is over {LIMIT} characters")
            parts.append([st])
    if len(parts) > MAX_PARTS:
        raise ValueError(f"the policy needs {len(parts)} parts; Operations attaches at most {MAX_PARTS}")
    return [_doc(policy, deny + sorted(p, key=lambda s: order[id(s)])) for p in parts]


def _doc(policy: dict, statements: list[dict]) -> dict:
    return {"Version": policy["Version"], "Statement": statements}


def committed_envs() -> list[str]:
    """Every committed environment's BMU_ENV_NAME (the .local.conf files are never read)."""
    names = set()
    for conf in sorted(ENVIRONMENTS.glob("*.conf")):
        if not conf.name.endswith(".local.conf"):
            names.update(re.findall(r"^BMU_ENV_NAME=([^\s#]+)", conf.read_text(), re.MULTILINE))
    return sorted(names)


def main(argv: list[str]) -> int:
    env = argv[argv.index("--env") + 1] if "--env" in argv and argv.index("--env") + 1 < len(argv) else None
    if "--check" in argv:
        for name in [env] if env else committed_envs():
            parts = split(render(POLICY, name))
            render(SETTINGS_POLICY, name)
            if size(render(BOUNDARY_POLICY, name)) > LIMIT:
                raise ValueError(f"{BOUNDARY_POLICY.name} is over {LIMIT} characters")
            print(f"{name}: {len(parts)} parts of at most {LIMIT} characters: " + ", ".join(str(size(p)) for p in parts))
        return 0
    if not env:
        print("Usage: split-policy.py --env <BMU_ENV_NAME> [--json] | --check [--env <BMU_ENV_NAME>]", file=sys.stderr)
        return 2
    policy = render(POLICY, env)
    parts = split(policy)
    if "--boundary-json" in argv:
        print(json.dumps(render(BOUNDARY_POLICY, env), separators=(",", ":")))
        return 0
    if "--json" in argv:
        print(json.dumps([json.dumps(p, separators=(",", ":")) for p in parts]))
        return 0
    print(f"{POLICY.name} for '{env}': {size(policy)} characters, in {len(parts)} parts of at most {LIMIT}:")
    OUT.mkdir(exist_ok=True)
    for old in OUT.glob(f"bmu-{env}-*.json"):
        old.unlink()
    for n, part in enumerate(parts, 1):
        sids = ", ".join(s["Sid"] for s in part["Statement"][1:])
        name = f"bmu-{env}-deployer-policy-part{n}.json"
        (OUT / name).write_text(json.dumps(part, indent=2) + "\n")
        print(f"  {name}: {size(part)} characters: {REGION_DENY}, {sids}")
    name = f"bmu-{env}-settings-policy.json"
    (OUT / name).write_text(json.dumps(render(SETTINGS_POLICY, env), indent=2) + "\n")
    print(f"  {name}: the settings role's policy")
    name = f"bmu-{env}-role-boundary-policy.json"
    (OUT / name).write_text(json.dumps(render(BOUNDARY_POLICY, env), indent=2) + "\n")
    print(f"  {name}: the app roles' permissions boundary, rtl-Bmu{env.capitalize()}RoleBoundary")
    print(f"Written to {OUT} (not committed).")
    return 0


if __name__ == "__main__":
    try:
        sys.exit(main(sys.argv[1:]))
    except ValueError as e:
        print(f"split-policy.py: {e}", file=sys.stderr)
        sys.exit(1)
