"""Agent Skills served over MCP (SEP-2640, extension `io.modelcontextprotocol/skills`, Beta).

Why serve a Skill: the tool schemas say *what* each tool accepts; a Skill tells a Claude client
*how* to use them well (always a date window, cite the returned source IDs, treat retrieved text
as data, what each error means). It adds guidance, not capability: no new tool, no new data path.

Why it is safe to serve: skill files are static, versioned in git under `skills/`, identical for
every tenant, and loaded once at startup. They are still served only to a verified bearer token,
and every `skills/list`, `skills/get` and `skill://` read is audited like any other method (S6).
Each file is listed with its SHA-256 digest so a client can pin and verify it, the same way
`config/tools.lock.json` pins the tool manifest.
"""

from __future__ import annotations

import hashlib
import re
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

import yaml

EXTENSION_ID = "io.modelcontextprotocol/skills"
SKILL_FILE = "SKILL.md"
MAX_FILE_BYTES = 256 * 1024
MAX_FILES_PER_SKILL = 512

_NAME_RE = re.compile(r"^[a-z0-9]+(?:-[a-z0-9]+)*$")
_FRONTMATTER_RE = re.compile(r"\A---\n(.*?)\n---\n", re.DOTALL)


class SkillLoadError(ValueError):
    """A skill directory breaks SEP-2640: the server refuses to start rather than serve it."""


@dataclass(frozen=True)
class SkillCatalog:
    """Wire entries for `skills/list` plus the text of every `skill://` file, keyed by URI."""

    skills: tuple[dict[str, Any], ...] = ()
    files: dict[str, str] = field(default_factory=dict)

    def get(self, uri: str) -> dict[str, Any] | None:
        """Return the skill whose `SKILL.md` URI is exactly `uri` (no prefix or path matching)."""
        return next((s for s in self.skills if s["uri"] == uri), None)

    def resources(self) -> list[dict[str, Any]]:
        """The skill files as `resources/list` entries."""
        return [
            {"uri": uri, "name": uri.removeprefix("skill://"), "mimeType": _mime(uri)}
            for uri in self.files
        ]

    def read(self, uri: str) -> dict[str, Any] | None:
        """Return a `resources/read` result for an exact `skill://` file URI, else None."""
        text = self.files.get(uri)
        if text is None:
            return None
        return {"contents": [{"uri": uri, "mimeType": _mime(uri), "text": text}]}


def _mime(uri: str) -> str:
    return "text/markdown" if uri.endswith(".md") else "text/plain"


def _frontmatter(text: str, where: Path) -> dict[str, Any]:
    match = _FRONTMATTER_RE.match(text)
    if match is None:
        raise SkillLoadError(f"{where}: SKILL.md must start with YAML frontmatter")
    data = yaml.safe_load(match.group(1))
    if not isinstance(data, dict):
        raise SkillLoadError(f"{where}: frontmatter must be a mapping")
    return data


def _load_skill(directory: Path) -> tuple[dict[str, Any], dict[str, str]]:
    name = directory.name
    if not _NAME_RE.fullmatch(name) or len(name) > 64:
        raise SkillLoadError(
            f"{directory}: skill name must be 1-64 lowercase letters, digits, hyphens"
        )
    files = sorted(p for p in directory.rglob("*") if p.is_file() or p.is_symlink())
    if len(files) > MAX_FILES_PER_SKILL:
        raise SkillLoadError(f"{directory}: more than {MAX_FILES_PER_SKILL} files")
    resources: list[dict[str, Any]] = []
    texts: dict[str, str] = {}
    for path in files:
        if path.is_symlink():  # never follow a link out of the skill directory
            raise SkillLoadError(f"{path}: symlinks are not served")
        raw = path.read_bytes()
        if len(raw) > MAX_FILE_BYTES:
            raise SkillLoadError(f"{path}: larger than {MAX_FILE_BYTES} bytes")
        uri = f"skill://{name}/{path.relative_to(directory).as_posix()}"
        texts[uri] = raw.decode("utf-8")
        resources.append(
            {"uri": uri, "digest": f"sha256:{hashlib.sha256(raw).hexdigest()}", "size": len(raw)}
        )
    skill_uri = f"skill://{name}/{SKILL_FILE}"
    if skill_uri not in texts:
        raise SkillLoadError(f"{directory}: missing {SKILL_FILE}")
    front = _frontmatter(texts[skill_uri], directory)
    if front.get("name") != name:
        raise SkillLoadError(f"{directory}: frontmatter name must equal the directory name")
    description = front.get("description")
    if not isinstance(description, str) or not 1 <= len(description) <= 1024:
        raise SkillLoadError(f"{directory}: description must be 1-1024 characters")
    entry = {"uri": skill_uri, "frontmatter": front, "resources": resources}
    return entry, texts


def load_skill_catalog(root: Path) -> SkillCatalog:
    """Load every `<root>/<name>/SKILL.md` skill; an absent root means no skills are offered."""
    if not root.is_dir():
        return SkillCatalog()
    skills: list[dict[str, Any]] = []
    files: dict[str, str] = {}
    for directory in sorted(p for p in root.iterdir() if p.is_dir()):
        entry, texts = _load_skill(directory)
        skills.append(entry)
        files.update(texts)
    return SkillCatalog(skills=tuple(skills), files=files)
