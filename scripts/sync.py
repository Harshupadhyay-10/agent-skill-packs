#!/usr/bin/env python3
"""Rebuild plugins/ from the upstream repos listed in sources.json.

Usage:
  python3 scripts/sync.py           # pull upstream, rebuild plugins/, README, notices
  python3 scripts/sync.py --check   # validate the committed plugins/ without network

Only MIT and Apache-2.0 skills are accepted. The license text is checked, not just
the declared SPDX id, and every vendored skill keeps its license next to it.
"""
import datetime
import json
import re
import shutil
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
CACHE = ROOT / ".cache"
PLUGINS = ROOT / "plugins"
MANIFEST = json.loads((ROOT / "sources.json").read_text())
REPO = MANIFEST["repo"]
MARKET = REPO.split("/")[1]

LICENSE_MARKERS = {
    "MIT": "Permission is hereby granted, free of charge",
    "Apache-2.0": "Apache License",
}
LICENSE_GLOBS = ("LICENSE*", "LICENCE*", "COPYING*")
NOTICE_GLOBS = ("NOTICE*", "THIRD_PARTY_NOTICES*")
IGNORE = shutil.ignore_patterns(".git", ".github", "node_modules", "__pycache__", ".DS_Store")


def fail(msg):
    sys.exit(f"error: {msg}")


def first(dir_, globs):
    for g in globs:
        hits = sorted(p for p in dir_.glob(g) if p.is_file())
        if hits:
            return hits[0]
    return None


def frontmatter(skill_md):
    """Tiny YAML-frontmatter reader: flat keys, quoted values and block scalars."""
    text = skill_md.read_text(encoding="utf-8", errors="replace")
    m = re.match(r"^---\s*\n(.*?)\n---", text, re.S)
    if not m:
        return {}
    out, key, block = {}, None, []
    for line in m.group(1).splitlines():
        kv = re.match(r"^([A-Za-z0-9_-]+):\s*(.*)$", line)
        if kv and not line.startswith(" "):
            if key and block:
                out[key] = " ".join(block)
            key, val = kv.group(1), kv.group(2).strip()
            block = []
            if val in ("|", ">", "|-", ">-", "|+", ">+", ""):
                continue
            out[key] = val.strip("'\"")
            key = None
        elif key and line.strip():
            block.append(line.strip())
    if key and block:
        out[key] = " ".join(block)
    return out


def short(desc, limit=150):
    desc = re.sub(r"\s+", " ", desc).strip()
    sent = re.split(r"(?<=[.!?])\s", desc, maxsplit=1)[0]
    if len(sent) > limit:
        sent = sent[: limit - 1].rsplit(" ", 1)[0] + "…"
    return sent.replace("|", "\\|")


def clone(repo):
    dest = CACHE / repo.replace("/", "__")
    url = f"https://github.com/{repo}.git"
    if dest.exists():
        subprocess.run(["git", "-C", dest, "fetch", "-q", "--depth", "1", "origin", "HEAD"], check=True)
        subprocess.run(["git", "-C", dest, "reset", "-q", "--hard", "FETCH_HEAD"], check=True)
    else:
        subprocess.run(["git", "clone", "-q", "--depth", "1", url, dest], check=True)
    sha = subprocess.run(["git", "-C", dest, "rev-parse", "HEAD"], capture_output=True, text=True, check=True)
    return dest, sha.stdout.strip()


def license_ok(path, spdx):
    return LICENSE_MARKERS[spdx] in path.read_text(encoding="utf-8", errors="replace")


def sync():
    if PLUGINS.exists():
        shutil.rmtree(PLUGINS)
    seen, catalog = {}, {c: [] for c in MANIFEST["categories"]}
    for src in MANIFEST["sources"]:
        repo, spdx = src["repo"], src["license"]
        if spdx not in LICENSE_MARKERS:
            fail(f"{repo}: license {spdx} not allowed (MIT or Apache-2.0 only)")
        print(f"• {repo}")
        checkout, sha = clone(repo)
        root_lic = first(checkout, LICENSE_GLOBS)
        if root_lic and not license_ok(root_lic, spdx):
            fail(f"{repo}: {root_lic.name} is not {spdx}")
        for cat, paths in src["skills"].items():
            if cat not in catalog:
                fail(f"{repo}: unknown category {cat}")
            for rel in paths:
                skill_src = (checkout / rel).resolve()
                if not (skill_src / "SKILL.md").is_file():
                    fail(f"{repo}: no SKILL.md at {rel}")
                meta = frontmatter(skill_src / "SKILL.md")
                name = meta.get("name") or skill_src.name
                if name in seen:
                    fail(f"skill name '{name}' from {repo} clashes with {seen[name]}")
                seen[name] = repo
                dest = PLUGINS / cat / "skills" / name
                shutil.copytree(skill_src, dest, ignore=IGNORE)
                own_lic = first(dest, LICENSE_GLOBS)
                if own_lic:
                    if not license_ok(own_lic, spdx):
                        fail(f"{repo}/{rel}: {own_lic.name} is not {spdx}")
                elif root_lic:
                    shutil.copy2(root_lic, dest / "LICENSE")
                else:
                    fail(f"{repo}/{rel}: no license file in skill or repo root")
                for g in NOTICE_GLOBS:
                    for notice in checkout.glob(g):
                        if notice.is_file() and not (dest / notice.name).exists():
                            shutil.copy2(notice, dest / notice.name)
                (dest / "SOURCE.md").write_text(
                    f"# Source\n\n"
                    f"- Upstream: https://github.com/{repo}/tree/{sha}/{rel if rel != '.' else ''}\n"
                    f"- Commit: `{sha}`\n- License: {spdx} (see LICENSE in this folder)\n\n"
                    f"Vendored unmodified by https://github.com/{REPO}. "
                    f"Report issues with the skill itself upstream.\n"
                )
                catalog[cat].append({
                    "name": name, "repo": repo, "path": rel, "commit": sha, "license": spdx,
                    "description": short(meta.get("description", "")),
                })
    for skills in catalog.values():
        skills.sort(key=lambda s: s["name"])
    write_generated(catalog)
    check()


def write_generated(catalog):
    version = datetime.date.today().strftime("%Y.%-m.%-d")
    owner = {"name": REPO.split("/")[0], "url": f"https://github.com/{REPO.split('/')[0]}"}
    cats = MANIFEST["categories"]
    plugins = []
    for cat, info in cats.items():
        skills = catalog[cat]
        if not skills:
            continue
        lic = sorted({s["license"] for s in skills})
        desc = f"{info['tagline']} {len(skills)} skills."
        pj = {
            "name": cat, "version": version, "description": desc, "author": owner,
            "homepage": f"https://github.com/{REPO}#{cat}", "repository": f"https://github.com/{REPO}",
            "license": " AND ".join(lic), "keywords": ["skills", cat],
        }
        meta_dir = PLUGINS / cat / ".claude-plugin"
        meta_dir.mkdir(parents=True, exist_ok=True)
        (meta_dir / "plugin.json").write_text(json.dumps(pj, indent=2) + "\n")
        plugins.append({"name": cat, "source": f"./plugins/{cat}", "description": desc,
                        "version": version, "category": cat})
    market = {"name": MARKET, "owner": owner,
              "metadata": {"description": "Curated MIT/Apache agent skills, one install per category."},
              "plugins": plugins}
    (ROOT / ".claude-plugin").mkdir(exist_ok=True)
    (ROOT / ".claude-plugin" / "marketplace.json").write_text(json.dumps(market, indent=2) + "\n")
    (ROOT / "catalog.json").write_text(json.dumps(catalog, indent=2) + "\n")
    write_readme(catalog)
    write_notices(catalog)


def write_readme(catalog):
    cats = MANIFEST["categories"]
    total = sum(len(v) for v in catalog.values())
    sources = sorted({s["repo"] for v in catalog.values() for s in v})
    table = ["| Pack | What's inside | Skills | Claude Code |", "|---|---|---:|---|"]
    details = []
    for cat, info in cats.items():
        skills = catalog[cat]
        if not skills:
            continue
        table.append(f"| [**{info['title']}**](#{cat}) | {info['tagline']} | {len(skills)} | "
                     f"`/plugin install {cat}@{MARKET}` |")
        rows = "\n".join(
            f"| `{s['name']}` | {s['description']} | [{s['repo']}](https://github.com/{s['repo']}) | {s['license']} |"
            for s in skills)
        details.append(
            f'<a id="{cat}"></a>\n### {info["title"]} &nbsp;·&nbsp; `{cat}` &nbsp;·&nbsp; {len(skills)} skills\n\n'
            f"{info['tagline']}\n\n"
            f"```bash\n# Claude Code\nclaude plugin install {cat}@{MARKET}\n\n"
            f"# Any agent (Codex, Cursor, Gemini CLI, OpenCode, Copilot …)\n"
            f"curl -fsSL https://raw.githubusercontent.com/{REPO}/main/install.sh | bash -s -- {cat}\n```\n\n"
            f"<details>\n<summary><b>Show all {len(skills)} skills</b></summary>\n\n"
            f"| Skill | What it does | Source | License |\n|---|---|---|---|\n{rows}\n\n</details>\n")
    tpl = (ROOT / "scripts" / "README.template.md").read_text()
    out = (tpl.replace("{{TOTAL}}", str(total))
              .replace("{{PACKS}}", str(sum(1 for v in catalog.values() if v)))
              .replace("{{SOURCES}}", str(len(sources)))
              .replace("{{REPO}}", REPO).replace("{{MARKET}}", MARKET)
              .replace("{{TABLE}}", "\n".join(table))
              .replace("{{DETAILS}}", "\n".join(details))
              .replace("{{SOURCE_LIST}}", "\n".join(f"- [{r}](https://github.com/{r})" for r in sources)))
    (ROOT / "README.md").write_text(out)


def write_notices(catalog):
    lines = ["# Third-party notices", "",
             "Every skill under `plugins/` is copied unmodified from its upstream repository and stays under "
             "that repository's license. Each skill folder contains its own `LICENSE` (plus any `NOTICE` / "
             "`THIRD_PARTY_NOTICES` file from upstream) and a `SOURCE.md` with the exact commit.", "",
             "| Skill | Pack | Upstream | Commit | License |", "|---|---|---|---|---|"]
    for cat, skills in catalog.items():
        for s in skills:
            lines.append(f"| `{s['name']}` | {cat} | [{s['repo']}](https://github.com/{s['repo']}) | "
                         f"`{s['commit'][:7]}` | {s['license']} |")
    (ROOT / "THIRD_PARTY_NOTICES.md").write_text("\n".join(lines) + "\n")


def check():
    """Offline self-check of the generated tree. Exits non-zero on any problem."""
    errors, names = [], {}
    market = json.loads((ROOT / ".claude-plugin" / "marketplace.json").read_text())
    listed = {p["name"] for p in market["plugins"]}
    on_disk = {p.name for p in PLUGINS.iterdir() if p.is_dir()}
    if listed != on_disk:
        errors.append(f"marketplace plugins {sorted(listed)} != plugins/ dirs {sorted(on_disk)}")
    for skill in sorted(PLUGINS.glob("*/skills/*")):
        md = skill / "SKILL.md"
        meta = frontmatter(md) if md.is_file() else {}
        if not meta.get("description"):
            errors.append(f"{skill}: SKILL.md missing or has no description")
        lic = first(skill, LICENSE_GLOBS)
        if not lic or not any(m in lic.read_text(errors="replace") for m in LICENSE_MARKERS.values()):
            errors.append(f"{skill}: missing MIT/Apache license file")
        if not (skill / "SOURCE.md").is_file():
            errors.append(f"{skill}: missing SOURCE.md")
        if skill.name in names:
            errors.append(f"duplicate skill name {skill.name} in {names[skill.name]} and {skill.parent.parent.name}")
        names[skill.name] = skill.parent.parent.name
    if errors:
        fail("\n  " + "\n  ".join(errors))
    print(f"ok: {len(names)} skills in {len(on_disk)} packs")


if __name__ == "__main__":
    if "--check" in sys.argv:
        check()
    elif "--readme" in sys.argv:  # re-render README from catalog.json after a template edit, no network
        write_readme(json.loads((ROOT / "catalog.json").read_text()))
    else:
        sync()
