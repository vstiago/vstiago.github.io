#!/usr/bin/env python3
"""Sync and verify ecosystem metadata across the vstiago.github.io Hub and profile README."""

from __future__ import annotations

import argparse
import json
import os
import re
import sys
import urllib.error
import urllib.request
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]


def load_ecosystem_manifest(root: Path) -> dict[str, Any]:
    eco_path = root / "vendor" / "ecobr" / "ecosystem.json"
    return json.loads(eco_path.read_text(encoding="utf-8"))


def _extract_github_repo_slug(repo_url: str) -> str | None:
    cleaned = repo_url.strip().rstrip("/").removesuffix(".git")
    match = re.fullmatch(r"https://github\.com/([^/\s]+/[^/\s]+)", cleaned)
    return match.group(1) if match else None


def get_pypi_packages(root: Path = ROOT) -> tuple[tuple[str, str], ...]:
    """Derive (site_id, pypi_package_name) pairs from vendored ecosystem.json."""
    eco_path = root / "vendor" / "ecobr" / "ecosystem.json"
    if not eco_path.is_file():
        return ()
    manifest = load_ecosystem_manifest(root)
    packages: list[tuple[str, str]] = []
    for site in manifest.get("sites", []):
        if not isinstance(site, dict):
            continue
        site_id = str(site.get("id") or "").strip()
        if not site_id or site_id == "portal":
            continue
        if not site.get("mcpRegistryName") and not site.get("version"):
            continue
        pkg_name = ""
        mcp_name = str(site.get("mcpRegistryName") or "").strip()
        if "/" in mcp_name:
            pkg_name = mcp_name.rsplit("/", 1)[-1].strip()
        if not pkg_name:
            repo_url = str(site.get("repoUrl") or "").strip().rstrip("/").removesuffix(".git")
            if repo_url:
                pkg_name = repo_url.rsplit("/", 1)[-1].strip()
        if not pkg_name:
            pkg_name = str(site.get("name") or "").strip()
        if pkg_name:
            packages.append((site_id, pkg_name))
    return tuple(packages)


PYPI_PACKAGES: tuple[tuple[str, str], ...] = get_pypi_packages(ROOT)

GITHUB_TOOL_REPOS: tuple[tuple[str, str], ...] = (
    ("ecobr-kit", "vstiago/ecobr-kit"),
    ("vice", "vstiago/vice"),
)

ATLAS_REPO = "vstiago/atlas-risco-br"

_DATA_SNAPSHOT_RE = re.compile(r"data-v(\d{4})\.(\d{2})\.(\d{2})\b")
_CI_KIT_PIN_RE = re.compile(r"(ecobr-kit\.git@)(v\d+\.\d+\.\d+(?:[-+.\w]*)?)")


@dataclass
class LiveMetadata:
    """Metadata fetched from upstream PyPI and GitHub APIs."""

    pypi_versions: dict[str, str] = field(default_factory=dict)
    github_tags: dict[str, str] = field(default_factory=dict)
    atlas_data_snapshot: str | None = None
    errors: dict[str, str] = field(default_factory=dict)

    def to_dict(self) -> dict[str, Any]:
        return {
            "pypi_versions": dict(self.pypi_versions),
            "github_tags": dict(self.github_tags),
            "atlas_data_snapshot": self.atlas_data_snapshot,
            "errors": dict(self.errors),
        }


def semver_key(version: str) -> tuple[int, ...]:
    """Return a comparable integer tuple for semantic or data-date versions."""
    cleaned = version.strip()
    if cleaned.startswith("data-v"):
        cleaned = cleaned[len("data-v") :]
    elif cleaned.startswith("v"):
        cleaned = cleaned[1:]
    core = cleaned.split("-", 1)[0].split("+", 1)[0]
    parts: list[int] = []
    for piece in core.split("."):
        digits = re.match(r"^(\d+)", piece)
        if not digits:
            break
        parts.append(int(digits.group(1)))
    return tuple(parts) if parts else (0,)


def _normalize_version(version: str) -> str:
    return version.strip().lstrip("v")


def _format_pt_int(value: int) -> str:
    return f"{value:,}".replace(",", ".")


def _read_json(url: str, *, headers: dict[str, str], timeout: float) -> Any:
    if not url.startswith("https://"):
        raise ValueError(f"Unsupported non-HTTPS URL: {url}")
    req = urllib.request.Request(url, headers=headers)
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        charset = resp.headers.get_content_charset() or "utf-8"
        return json.loads(resp.read().decode(charset))


def _github_headers(token: str | None) -> dict[str, str]:
    headers = {
        "Accept": "application/vnd.github+json",
        "User-Agent": "vstiago-hub-sync-metadata",
    }
    if token:
        headers["Authorization"] = f"Bearer {token}"
    return headers


def _fetch_github_latest_tag(
    repo: str,
    *,
    gh_headers: dict[str, str],
    timeout: float,
) -> tuple[str | None, str | None]:
    latest_url = f"https://api.github.com/repos/{repo}/releases/latest"
    try:
        payload = _read_json(latest_url, headers=gh_headers, timeout=timeout)
        tag = str(payload.get("tag_name", "")).strip()
        if tag:
            return _normalize_version(tag), None
    except urllib.error.HTTPError as exc:
        if exc.code != 404:
            return None, f"HTTP {exc.code}: {exc.reason}"
    except (urllib.error.URLError, TimeoutError, json.JSONDecodeError, OSError) as exc:
        return None, str(exc)

    tags_url = f"https://api.github.com/repos/{repo}/tags?per_page=30"
    try:
        tags_payload = _read_json(tags_url, headers=gh_headers, timeout=timeout)
        tags = [
            str(item.get("name", "")).strip()
            for item in tags_payload
            if re.fullmatch(r"v?\d+\.\d+\.\d+", str(item.get("name", "")).strip())
        ]
        if tags:
            best = max(tags, key=semver_key)
            return _normalize_version(best), None
        return None, "Nenhuma release ou tag encontrada."
    except (urllib.error.URLError, TimeoutError, json.JSONDecodeError, OSError) as exc:
        return None, str(exc)


def fetch_live_metadata(
    *,
    github_token: str | None = None,
    timeout: float = 15.0,
    root: Path = ROOT,
) -> LiveMetadata:
    """Fetch latest package versions from PyPI and release/snapshot tags from GitHub."""
    token = github_token or os.environ.get("GITHUB_TOKEN") or os.environ.get("GH_TOKEN")
    meta = LiveMetadata()
    gh_headers = _github_headers(token)
    repo_by_site_id: dict[str, str] = {}
    eco_path = root / "vendor" / "ecobr" / "ecosystem.json"
    if eco_path.is_file():
        manifest = load_ecosystem_manifest(root)
        for site in manifest.get("sites", []):
            if isinstance(site, dict) and site.get("id") and site.get("repoUrl"):
                slug = _extract_github_repo_slug(str(site["repoUrl"]))
                if slug:
                    repo_by_site_id[str(site["id"]).strip()] = slug

    for site_id, pkg_name in get_pypi_packages(root):
        url = f"https://pypi.org/pypi/{pkg_name}/json"
        try:
            payload = _read_json(
                url,
                headers={"Accept": "application/json", "User-Agent": "vstiago-hub-sync-metadata"},
                timeout=timeout,
            )
            version = str(payload.get("info", {}).get("version", "")).strip()
            if not version:
                meta.errors[f"pypi:{pkg_name}"] = "Versão ausente na resposta do PyPI."
            else:
                meta.pypi_versions[pkg_name] = _normalize_version(version)
        except urllib.error.HTTPError as exc:
            if exc.code == 404 and site_id in repo_by_site_id:
                tag_ver, tag_err = _fetch_github_latest_tag(
                    repo_by_site_id[site_id],
                    gh_headers=gh_headers,
                    timeout=timeout,
                )
                if tag_ver:
                    meta.github_tags[pkg_name] = tag_ver
                    continue
                meta.errors[f"pypi:{pkg_name}"] = f"HTTP 404 (fallback GitHub falhou: {tag_err})"
                continue
            meta.errors[f"pypi:{pkg_name}"] = str(exc)
        except (urllib.error.URLError, TimeoutError, json.JSONDecodeError, OSError) as exc:
            meta.errors[f"pypi:{pkg_name}"] = str(exc)

    for key, repo in GITHUB_TOOL_REPOS:
        tag_ver, tag_err = _fetch_github_latest_tag(repo, gh_headers=gh_headers, timeout=timeout)
        if tag_ver:
            meta.github_tags[key] = tag_ver
        elif tag_err:
            meta.errors[f"github:{repo}"] = tag_err

    atlas_url = f"https://api.github.com/repos/{ATLAS_REPO}/releases?per_page=20"
    try:
        releases = _read_json(atlas_url, headers=gh_headers, timeout=timeout)
        snapshots = [
            str(rel.get("tag_name", "")).strip()
            for rel in releases
            if not rel.get("draft")
            and not rel.get("prerelease")
            and _DATA_SNAPSHOT_RE.fullmatch(str(rel.get("tag_name", "")).strip())
        ]
        if snapshots:
            meta.atlas_data_snapshot = max(snapshots, key=semver_key)
    except (urllib.error.URLError, TimeoutError, json.JSONDecodeError, OSError) as exc:
        meta.errors[f"github:{ATLAS_REPO}:releases"] = str(exc)

    return meta


def get_ci_kit_tag(root: Path) -> str | None:
    ci_path = root / ".github" / "workflows" / "ci.yml"
    if not ci_path.is_file():
        return None
    match = _CI_KIT_PIN_RE.search(ci_path.read_text(encoding="utf-8"))
    return match.group(2) if match else None


def _find_all_html_article_spans(text: str, marker: str) -> list[tuple[int, int]]:
    """Locate all <article> blocks matching marker (falling back to single heuristic span)."""
    marker_re = re.compile(rf"\b{re.escape(marker)}\b")
    article_re = re.compile(r"<article\b[^>]*>.*?</article>", re.DOTALL)
    spans = [match.span() for match in article_re.finditer(text) if marker_re.search(match.group(0))]
    if spans:
        return spans
    fallback = _find_html_card_span(text, marker)
    return [fallback] if fallback is not None else []


def _find_html_card_span(text: str, marker: str) -> tuple[int, int] | None:
    """Locate the enclosing card span (<article> or fallback section/heading slice) for marker."""
    article_re = re.compile(r"<article\b[^>]*>.*?</article>", re.DOTALL)
    for match in article_re.finditer(text):
        chunk = match.group(0)
        if re.search(rf"\b{re.escape(marker)}\b", chunk):
            return match.span()

    marker_re = re.compile(rf"\b{re.escape(marker)}\b")
    for match in marker_re.finditer(text):
        pos = match.start()
        start = max(0, text.rfind("<article", 0, pos))
        if start == 0:
            prev_div = text.rfind("<div", 0, pos)
            if prev_div != -1 and pos - prev_div < 1500:
                start = prev_div
        end_article = text.find("</article>", pos)
        if end_article != -1 and end_article - pos < 4000:
            end = end_article + len("</article>")
        else:
            next_heading = re.search(r"<h[23]\b|</section>|</main>", text[match.end() :])
            end = match.end() + next_heading.start() if next_heading else min(len(text), match.end() + 1800)
        return (start, end)
    return None


def _replace_in_html_card(
    text: str,
    marker: str,
    pattern: re.Pattern[str],
    replacement: str,
) -> tuple[str, bool]:
    span = _find_html_card_span(text, marker)
    if span is None:
        return text, False
    start, end = span
    chunk = text[start:end]
    new_chunk, count = pattern.subn(replacement, chunk)
    if count == 0 or new_chunk == chunk:
        return text, False
    return text[:start] + new_chunk + text[end:], True


def _replace_in_all_html_cards(
    text: str,
    marker: str,
    pattern: re.Pattern[str],
    replacement: str,
) -> tuple[str, bool]:
    spans = _find_all_html_article_spans(text, marker)
    if not spans:
        return text, False
    updated = text
    any_hit = False
    for start, end in reversed(spans):
        chunk = updated[start:end]
        new_chunk, count = pattern.subn(replacement, chunk)
        if count > 0 and new_chunk != chunk:
            updated = updated[:start] + new_chunk + updated[end:]
            any_hit = True
    return updated, any_hit


def _find_all_llms_block_spans(text: str, marker: str) -> list[tuple[int, int]]:
    lines = text.splitlines(keepends=True)
    candidates: list[tuple[int, int]] = []
    offset = 0
    idx = 0
    marker_re = re.compile(rf"\b{re.escape(marker)}\b")
    while idx < len(lines):
        line = lines[idx]
        if marker_re.search(line):
            block_end = offset + len(line)
            next_idx = idx + 1
            while next_idx < len(lines):
                next_line = lines[next_idx]
                if re.match(r"^(?:#{1,6}\s|[-*]\s+(?:\*\*|\[?`?))", next_line):
                    break
                block_end += len(next_line)
                next_idx += 1
            candidates.append((offset, block_end))
            offset = block_end
            idx = next_idx
            continue
        offset += len(line)
        idx += 1
    return candidates


def _find_llms_block_span(text: str, marker: str) -> tuple[int, int] | None:
    candidates = _find_all_llms_block_spans(text, marker)
    if not candidates:
        return None
    for span in candidates:
        chunk = text[span[0] : span[1]]
        if re.search(r"\b(?:PyPI|pypi|Tag|vers[ãa]o)\b|\bv?\d{1,3}\.\d+\.\d+\b", chunk, re.IGNORECASE):
            return span
    return candidates[0]


_LLMS_PYPI_RE = re.compile(
    r"(\bPyPI\b[^\n\r]{0,90}?(?<![.\d-])v?)(\d{1,3}\.\d+\.\d+)\b",
    re.IGNORECASE,
)


def _replace_in_llms_block(
    text: str,
    marker: str,
    pattern: re.Pattern[str],
    replacement: str,
) -> tuple[str, bool]:
    spans = _find_all_llms_block_spans(text, marker)
    if not spans:
        return text, False
    updated = text
    any_hit = False
    for start, end in reversed(spans):
        chunk = updated[start:end]
        new_chunk, count = pattern.subn(replacement, chunk)
        if count > 0 and new_chunk != chunk:
            updated = updated[:start] + new_chunk + updated[end:]
            any_hit = True
    return updated, any_hit


def _extract_mcp_total(raw_expr: str) -> int:
    return sum(int(part) for part in raw_expr.split("+"))


def _extract_dev_pypi_versions(dev_text: str, root: Path = ROOT) -> dict[str, str]:
    versions: dict[str, str] = {}
    for _, pkg_name in get_pypi_packages(root):
        span = _find_html_card_span(dev_text, pkg_name)
        if span is None:
            continue
        match = re.search(r"\bPyPI\s+v?(\d+\.\d+\.\d+)\b", dev_text[span[0] : span[1]])
        if match:
            versions[pkg_name] = _normalize_version(match.group(1))
    return versions


def check_local_hub_parity(root: Path) -> list[str]:
    """Verify consistency across ecosystem.json, ci.yml, index.html, dev/index.html, and llms.txt."""
    errors: list[str] = []
    manifest = load_ecosystem_manifest(root)
    sites = {site["id"]: site for site in manifest.get("sites", []) if isinstance(site, dict)}

    index_path = root / "index.html"
    dev_path = root / "dev" / "index.html"
    llms_path = root / "llms.txt"
    ci_kit_tag = get_ci_kit_tag(root)

    for required in (index_path, dev_path, llms_path):
        if not required.is_file():
            errors.append(f"Arquivo obrigatório ausente para paridade: {required.relative_to(root)}")
    if errors:
        return errors

    index_text = index_path.read_text(encoding="utf-8")
    dev_text = dev_path.read_text(encoding="utf-8")
    llms_text = llms_path.read_text(encoding="utf-8")

    # 1. Citizen Hub (index.html): module counts
    citizen_checks: tuple[tuple[str, str, str], ...] = (
        ("direitos", "direitos-br", r"(\d[\d.]*)\s+ferramentas\b"),
        ("mei", "mei-br", r"(\d[\d.]*)\s+ferramentas\b"),
        ("estudante", "estudante-br", r"(\d[\d.]*)\s+ferramentas\b"),
        ("saude", "saude-br", r"(\d[\d.]*)\s+ferramentas\b"),
        ("campo", "campo-br", r"(\d[\d.]*)\s+ferramentas\b"),
        ("atlas", "atlas-risco-br", r"(\d[\d.]*)\s+municípios\b"),
    )
    for site_id, marker, regex in citizen_checks:
        site = sites.get(site_id)
        if not site:
            errors.append(f"ecosystem.json não contém o site {site_id!r}.")
            continue
        expected_count = int(site["modulesCount"])
        span = _find_html_card_span(index_text, marker)
        if span is None:
            errors.append(f"index.html não contém card identificável para {marker}.")
            continue
        chunk = index_text[span[0] : span[1]]
        matches = [int(m.group(1).replace(".", "")) for m in re.finditer(regex, chunk)]
        if not matches or any(val != expected_count for val in matches):
            errors.append(
                f"index.html divergente para {marker}: esperado {expected_count} "
                f"(ou {_format_pt_int(expected_count)}), encontrado {matches or 'nenhum'}."
            )

    # 2. Dev Hub (dev/index.html) & llms.txt: versions, module counts, MCP tools counts
    dev_checks: tuple[tuple[str, str, str], ...] = (
        ("direitos", "direitos-br", r"(\d+)\s+ferramentas\s+web\b"),
        ("mei", "mei-br", r"(\d+)\s+ferramentas\s+web\b"),
        ("estudante", "estudante-br", r"(\d+)\s+ferramentas\s+PWA\s+offline\b"),
        ("saude", "saude-br", r"(\d+)\s+módulos\s+PWA\s+offline\b"),
        ("campo", "campo-br", r"(\d+)\s+módulos\s+determinísticos\b"),
        ("atlas", "atlas-risco-br", r"(\d[\d.]*)\s+municípios\b"),
    )
    for site_id, marker, mod_regex in dev_checks:
        site = sites.get(site_id)
        if not site:
            continue
        expected_count = int(site["modulesCount"])
        span = _find_html_card_span(dev_text, marker)
        if span is None:
            errors.append(f"dev/index.html não contém card identificável para {marker}.")
            continue
        chunk = dev_text[span[0] : span[1]]
        m = re.search(mod_regex, chunk)
        if not m or int(m.group(1).replace(".", "")) != expected_count:
            found = m.group(1) if m else "nenhum"
            errors.append(
                f"dev/index.html contagem web divergente para {marker}: esperado {expected_count}, encontrado {found}."
            )

    for site_id, pkg_name in get_pypi_packages(root):
        site = sites.get(site_id)
        if not site:
            continue
        eco_ver = _normalize_version(str(site.get("version") or ""))
        expected_mcp = int(site.get("mcpToolsCount", 0))
        expected_mods = int(site.get("modulesCount", 0))

        # dev/index.html check: must never regress behind vendored ecosystem.json
        dev_ver: str | None = None
        dev_span = _find_html_card_span(dev_text, pkg_name)
        if dev_span is None:
            errors.append(f"dev/index.html não contém bloco para {pkg_name}.")
        else:
            dev_chunk = dev_text[dev_span[0] : dev_span[1]]
            ver_match = re.search(r"\bPyPI\s+v?(\d+\.\d+\.\d+)\b", dev_chunk)
            if not ver_match:
                errors.append(f"dev/index.html PyPI ausente para {pkg_name}.")
            else:
                dev_ver = _normalize_version(ver_match.group(1))
                if eco_ver and semver_key(dev_ver) < semver_key(eco_ver):
                    errors.append(
                        f"dev/index.html PyPI regrediu atrás de ecosystem.json para {pkg_name}: "
                        f"{dev_ver} < {eco_ver}."
                    )
            mcp_match = re.search(r"\b(\d+(?:\+\d+)?)\s+tools\s+MCP\b", dev_chunk)
            if not mcp_match or _extract_mcp_total(mcp_match.group(1)) != expected_mcp:
                found_m = mcp_match.group(1) if mcp_match else "nenhum"
                errors.append(
                    f"dev/index.html MCP tools divergente para {pkg_name}: esperado {expected_mcp}, encontrado {found_m}."
                )

        # llms.txt check: must match dev/index.html PyPI version across all occurrences
        llms_target = dev_ver or eco_ver
        llms_spans = _find_all_llms_block_spans(llms_text, pkg_name)
        if not llms_spans:
            errors.append(f"llms.txt não contém seção identificável para {pkg_name}.")
        else:
            llms_chunks = [llms_text[s[0] : s[1]] for s in llms_spans]
            ver_matches = [m for chunk in llms_chunks for m in _LLMS_PYPI_RE.finditer(chunk)]
            if not ver_matches or any(_normalize_version(m.group(2)) != llms_target for m in ver_matches):
                found_v = ", ".join(m.group(2) for m in ver_matches) if ver_matches else "nenhum"
                errors.append(
                    f"llms.txt PyPI divergente para {pkg_name}: esperado {llms_target}, encontrado {found_v}."
                )
            tool_site_ids = {
                sid for sid, entry in sites.items() if entry.get("modulesUnit") == "ferramentas"
            }
            if site_id in tool_site_ids and not any(
                re.search(rf"\b{expected_mods}\b", chunk) for chunk in llms_chunks
            ):
                errors.append(
                    f"llms.txt não referencia contagem {expected_mods} para {pkg_name}."
                )

    # 3. ecobr-kit pin parity across ci.yml, all dev/index.html articles, and llms.txt
    if ci_kit_tag is None:
        errors.append(".github/workflows/ci.yml não contém pino ecobr-kit.git@vX.Y.Z.")
    else:
        expected_kit = _normalize_version(ci_kit_tag)
        kit_dev_spans = _find_all_html_article_spans(dev_text, "ecobr-kit")
        if not kit_dev_spans:
            errors.append("dev/index.html não contém bloco para ecobr-kit.")
        else:
            kit_chunks = [dev_text[s[0] : s[1]] for s in kit_dev_spans]
            tag_matches = [m for chunk in kit_chunks for m in re.finditer(r"\bTag\s+v?(\d+\.\d+\.\d+)\b", chunk)]
            at_matches = [m for chunk in kit_chunks for m in re.finditer(r"@v?(\d+\.\d+\.\d+)\b", chunk)]
            if not tag_matches or any(_normalize_version(m.group(1)) != expected_kit for m in tag_matches):
                found_tags = ", ".join(m.group(0) for m in tag_matches) if tag_matches else "nenhum"
                errors.append(
                    f"dev/index.html Tag ecobr-kit divergente: esperado v{expected_kit}, encontrado {found_tags}."
                )
            if not at_matches or any(_normalize_version(m.group(1)) != expected_kit for m in at_matches):
                found_at = ", ".join(m.group(0) for m in at_matches) if at_matches else "nenhum"
                errors.append(
                    f"dev/index.html @tag ecobr-kit divergente: esperado @{ci_kit_tag}, encontrado {found_at}."
                )

        kit_llms_spans = _find_all_llms_block_spans(llms_text, "ecobr-kit")
        if not kit_llms_spans:
            errors.append("llms.txt não contém referência a ecobr-kit.")
        else:
            kit_llms_chunks = [llms_text[s[0] : s[1]] for s in kit_llms_spans]
            ver_matches = [m for chunk in kit_llms_chunks for m in re.finditer(r"\bv?(\d+\.\d+\.\d+)\b", chunk)]
            if not ver_matches or any(_normalize_version(m.group(1)) != expected_kit for m in ver_matches):
                found_v = ", ".join(m.group(0) for m in ver_matches) if ver_matches else "nenhum"
                errors.append(
                    f"llms.txt ecobr-kit divergente: esperado v{expected_kit}, encontrado {found_v}."
                )

    # 4. Data snapshot & vice parity between all dev/index.html and llms.txt blocks
    atlas_dev_spans = _find_all_html_article_spans(dev_text, "atlas-risco-br")
    atlas_llms_spans = _find_all_llms_block_spans(llms_text, "atlas-risco-br")
    dev_snaps = [
        m.group(0)
        for s in atlas_dev_spans
        for m in _DATA_SNAPSHOT_RE.finditer(dev_text[s[0] : s[1]])
    ]
    llms_snaps = [
        m.group(0)
        for s in atlas_llms_spans
        for m in _DATA_SNAPSHOT_RE.finditer(llms_text[s[0] : s[1]])
    ]
    if not dev_snaps:
        errors.append("dev/index.html não contém snapshot data-vYYYY.MM.DD para atlas-risco-br.")
    if not llms_snaps:
        errors.append("llms.txt não contém snapshot data-vYYYY.MM.DD para atlas-risco-br.")
    if dev_snaps and llms_snaps and (len(set(dev_snaps)) != 1 or len(set(llms_snaps)) != 1 or dev_snaps[0] != llms_snaps[0]):
        errors.append(
            f"Snapshot atlas-risco-br divergente entre dev/index.html ({dev_snaps}) e llms.txt ({llms_snaps})."
        )

    vice_dev_spans = _find_all_html_article_spans(dev_text, "vice")
    vice_llms_spans = _find_all_llms_block_spans(llms_text, "vice")
    dev_vices = [
        _normalize_version(m.group(1))
        for s in vice_dev_spans
        for m in re.finditer(r"\bTag\s+v?(\d+\.\d+\.\d+)\b", dev_text[s[0] : s[1]])
    ]
    llms_vices = [
        _normalize_version(m.group(1))
        for s in vice_llms_spans
        for m in re.finditer(r"\bv?(\d+\.\d+\.\d+)\b", llms_text[s[0] : s[1]])
    ]
    if not dev_vices:
        errors.append("dev/index.html não contém Tag vX.Y.Z para vice.")
    if not llms_vices:
        errors.append("llms.txt não contém versão vX.Y.Z para vice.")
    if dev_vices and llms_vices and (len(set(dev_vices)) != 1 or len(set(llms_vices)) != 1 or dev_vices[0] != llms_vices[0]):
        errors.append(
            f"Versão vice divergente entre dev/index.html ({dev_vices}) e llms.txt ({llms_vices})."
        )

    return errors


def detect_upstream_drift(root: Path, live: LiveMetadata) -> dict[str, Any]:
    """Compare live PyPI/GitHub metadata against local Hub files without mutating disk."""
    manifest = load_ecosystem_manifest(root)
    sites = {site["id"]: site for site in manifest.get("sites", []) if isinstance(site, dict)}
    dev_text = (root / "dev" / "index.html").read_text(encoding="utf-8")
    llms_text = (root / "llms.txt").read_text(encoding="utf-8")
    ci_kit_tag = get_ci_kit_tag(root)
    dev_versions = _extract_dev_pypi_versions(dev_text, root)

    pypi_drift: dict[str, dict[str, str]] = {}
    ecosystem_json_lag: dict[str, dict[str, str]] = {}
    for site_id, pkg_name in get_pypi_packages(root):
        live_ver = live.pypi_versions.get(pkg_name)
        eco_ver = _normalize_version(str(sites.get(site_id, {}).get("version") or ""))
        local_ver = dev_versions.get(pkg_name) or eco_ver
        if live_ver and local_ver and live_ver != local_ver:
            pypi_drift[pkg_name] = {"local": local_ver, "live": live_ver}
        if live_ver and eco_ver and live_ver != eco_ver:
            ecosystem_json_lag[pkg_name] = {"vendored": eco_ver, "live": live_ver}

    vice_drift: dict[str, str] | None = None
    live_vice = live.github_tags.get("vice")
    vice_span = _find_html_card_span(dev_text, "vice")
    if live_vice and vice_span:
        m = re.search(r"\bTag\s+v?(\d+\.\d+\.\d+)\b", dev_text[vice_span[0] : vice_span[1]])
        if m and _normalize_version(m.group(1)) != live_vice:
            vice_drift = {"local": _normalize_version(m.group(1)), "live": live_vice}

    snapshot_drift: dict[str, str] | None = None
    if live.atlas_data_snapshot:
        atlas_span = _find_html_card_span(dev_text, "atlas-risco-br")
        local_snap = None
        if atlas_span:
            sm = _DATA_SNAPSHOT_RE.search(dev_text[atlas_span[0] : atlas_span[1]])
            if sm:
                local_snap = sm.group(0)
        if not local_snap:
            lm = _DATA_SNAPSHOT_RE.search(llms_text)
            local_snap = lm.group(0) if lm else None
        if local_snap and local_snap != live.atlas_data_snapshot:
            snapshot_drift = {"local": local_snap, "live": live.atlas_data_snapshot}

    ecobr_kit_update: dict[str, str] | None = None
    live_kit = live.github_tags.get("ecobr-kit")
    if live_kit and ci_kit_tag and _normalize_version(ci_kit_tag) != live_kit:
        ecobr_kit_update = {"local": _normalize_version(ci_kit_tag), "live": live_kit}

    return {
        "pypi_drift": pypi_drift,
        "vice_drift": vice_drift,
        "snapshot_drift": snapshot_drift,
        "ecobr_kit_update_available": ecobr_kit_update,
        "ecosystem_json_lag": ecosystem_json_lag,
        "has_auto_applicable_drift": bool(pypi_drift or vice_drift or snapshot_drift),
    }


def apply_metadata_updates(
    root: Path,
    live: LiveMetadata,
    *,
    bump_kit: bool = False,
) -> dict[str, Any]:
    """Apply live PyPI/snapshot/tag updates to Hub files without mutating vendored ecosystem.json."""
    eco_path = root / "vendor" / "ecobr" / "ecosystem.json"
    dev_path = root / "dev" / "index.html"
    llms_path = root / "llms.txt"
    ci_path = root / ".github" / "workflows" / "ci.yml"

    manifest = json.loads(eco_path.read_text(encoding="utf-8"))
    dev_text = dev_path.read_text(encoding="utf-8")
    llms_text = llms_path.read_text(encoding="utf-8")
    ci_text = ci_path.read_text(encoding="utf-8") if ci_path.is_file() else ""

    changed_files: set[str] = set()
    updates_applied: list[str] = []
    ecosystem_json_lag: dict[str, dict[str, str]] = {}

    pypi_map = dict(get_pypi_packages(root))
    # 1. PyPI versions in dev/index.html and llms.txt (keep vendored ecosystem.json immutable)
    for site in manifest.get("sites", []):
        if not isinstance(site, dict):
            continue
        site_id = site.get("id")
        if not isinstance(site_id, str):
            continue
        pkg_name = pypi_map.get(site_id)
        if not pkg_name:
            continue
        live_ver = live.pypi_versions.get(pkg_name)
        if not live_ver:
            continue
        eco_ver = _normalize_version(str(site.get("version") or ""))
        if eco_ver and eco_ver != live_ver:
            ecosystem_json_lag[pkg_name] = {"vendored": eco_ver, "live": live_ver}

        dev_text, dev_hit = _replace_in_html_card(
            dev_text,
            pkg_name,
            re.compile(r"\bPyPI\s+v?\d+\.\d+\.\d+\b"),
            f"PyPI v{live_ver}",
        )
        if dev_hit:
            changed_files.add("dev/index.html")
            updates_applied.append(f"dev/index.html:{pkg_name} -> PyPI v{live_ver}")

        llms_text, llms_hit = _replace_in_llms_block(
            llms_text,
            pkg_name,
            _LLMS_PYPI_RE,
            rf"\g<1>{live_ver}",
        )
        if llms_hit:
            changed_files.add("llms.txt")
            updates_applied.append(f"llms.txt:{pkg_name} -> PyPI {live_ver}")

    # 2. Atlas data snapshot in dev/index.html and llms.txt
    if live.atlas_data_snapshot:
        dev_text, dev_snap_hit = _replace_in_html_card(
            dev_text,
            "atlas-risco-br",
            _DATA_SNAPSHOT_RE,
            live.atlas_data_snapshot,
        )
        if dev_snap_hit:
            changed_files.add("dev/index.html")
            updates_applied.append(f"dev/index.html:atlas-risco-br snapshot -> {live.atlas_data_snapshot}")

        llms_text, llms_snap_hit = _replace_in_llms_block(
            llms_text,
            "atlas-risco-br",
            _DATA_SNAPSHOT_RE,
            live.atlas_data_snapshot,
        )
        if llms_snap_hit:
            changed_files.add("llms.txt")
            updates_applied.append(f"llms.txt:atlas-risco-br snapshot -> {live.atlas_data_snapshot}")

    # 3. vice release tag in dev/index.html and llms.txt
    live_vice = live.github_tags.get("vice")
    if live_vice:
        dev_text, dev_vice_hit = _replace_in_html_card(
            dev_text,
            "vice",
            re.compile(r"\bTag\s+v?\d+\.\d+\.\d+\b"),
            f"Tag v{live_vice}",
        )
        if dev_vice_hit:
            changed_files.add("dev/index.html")
            updates_applied.append(f"dev/index.html:vice -> Tag v{live_vice}")

        llms_text, llms_vice_hit = _replace_in_llms_block(
            llms_text,
            "vice",
            re.compile(r"\bv\d+\.\d+\.\d+\b"),
            f"v{live_vice}",
        )
        if llms_vice_hit:
            changed_files.add("llms.txt")
            updates_applied.append(f"llms.txt:vice -> v{live_vice}")

    # 4. ecobr-kit pin: NEVER bump automatically unless --bump-kit is requested,
    #    because CI runs `ecobr-kit sync-web --check` against vendored assets.
    ci_kit_tag = get_ci_kit_tag(root)
    live_kit = live.github_tags.get("ecobr-kit")
    ecobr_kit_update_available: dict[str, str] | None = None
    if live_kit and ci_kit_tag and _normalize_version(ci_kit_tag) != live_kit:
        ecobr_kit_update_available = {"current": _normalize_version(ci_kit_tag), "latest": live_kit}
        if bump_kit:
            new_ci, ci_count = _CI_KIT_PIN_RE.subn(rf"\1v{live_kit}", ci_text)
            if ci_count and new_ci != ci_text:
                ci_path.write_text(new_ci, encoding="utf-8")
                changed_files.add(".github/workflows/ci.yml")
                updates_applied.append(f".github/workflows/ci.yml:ecobr-kit -> v{live_kit}")

            dev_text, dev_kit_tag_hit = _replace_in_all_html_cards(
                dev_text,
                "ecobr-kit",
                re.compile(r"\bTag\s+v?\d+\.\d+\.\d+\b"),
                f"Tag v{live_kit}",
            )
            dev_text, dev_kit_at_hit = _replace_in_all_html_cards(
                dev_text,
                "ecobr-kit",
                re.compile(r"@v?\d+\.\d+\.\d+\b"),
                f"@v{live_kit}",
            )
            if dev_kit_tag_hit or dev_kit_at_hit:
                changed_files.add("dev/index.html")
                updates_applied.append(f"dev/index.html:ecobr-kit -> v{live_kit}")

            llms_text, llms_kit_hit = _replace_in_llms_block(
                llms_text,
                "ecobr-kit",
                re.compile(r"\bv\d+\.\d+\.\d+\b"),
                f"v{live_kit}",
            )
            if llms_kit_hit:
                changed_files.add("llms.txt")
                updates_applied.append(f"llms.txt:ecobr-kit -> v{live_kit}")

    if "dev/index.html" in changed_files:
        dev_path.write_text(dev_text, encoding="utf-8")
    if "llms.txt" in changed_files:
        llms_path.write_text(llms_text, encoding="utf-8")

    return {
        "changed_files": sorted(changed_files),
        "updates_applied": updates_applied,
        "ecobr_kit_update_available": ecobr_kit_update_available,
        "ecosystem_json_lag": ecosystem_json_lag,
        "bump_kit": bump_kit,
    }


def _expected_profile_versions(
    root: Path,
    live: LiveMetadata | None = None,
) -> dict[str, str]:
    manifest = load_ecosystem_manifest(root)
    sites = {site["id"]: site for site in manifest.get("sites", []) if isinstance(site, dict)}
    dev_text = (root / "dev" / "index.html").read_text(encoding="utf-8")
    dev_versions = _extract_dev_pypi_versions(dev_text, root)
    expected: dict[str, str] = {}
    for site_id, pkg_name in get_pypi_packages(root):
        live_ver = live.pypi_versions.get(pkg_name) if live else None
        local_ver = dev_versions.get(pkg_name) or sites.get(site_id, {}).get("version")
        ver = live_ver or (str(local_ver) if local_ver else "")
        if ver:
            expected[pkg_name] = _normalize_version(ver)

    vice_ver = live.github_tags.get("vice") if live else None
    if not vice_ver:
        vice_span = _find_html_card_span(dev_text, "vice")
        if vice_span:
            m = re.search(r"\bTag\s+v?(\d+\.\d+\.\d+)\b", dev_text[vice_span[0] : vice_span[1]])
            if m:
                vice_ver = _normalize_version(m.group(1))
    if vice_ver:
        expected["vice"] = vice_ver

    snapshot = live.atlas_data_snapshot if live else None
    if not snapshot:
        atlas_span = _find_html_card_span(dev_text, "atlas-risco-br")
        if atlas_span:
            m = _DATA_SNAPSHOT_RE.search(dev_text[atlas_span[0] : atlas_span[1]])
            if m:
                snapshot = m.group(0)
    if snapshot:
        expected["atlas_data_snapshot"] = snapshot

    return expected


_PROFILE_PYPI_RE = re.compile(r"(\bPyPI\s+`?v?)(\d+\.\d+\.\d+)(`?)")
_PROFILE_PAREN_VER_RE = re.compile(r"(\(`?v?)(\d+\.\d+\.\d+)(`?(?=\s*[·,)]))")


_PROFILE_TABLE_PRIMARY_RE = re.compile(
    r"^\s*\|\s*(?:\*\*\s*)?"
    r"(?:\[`?([a-z0-9][a-z0-9._-]*)`?\]\([^)]*\)|`([a-z0-9][a-z0-9._-]*)`)"
    r"(?:\s*:?\s*\*\*)?(?=\s*\||\s*\(|$)",
    re.IGNORECASE,
)
_PROFILE_BULLET_PRIMARY_RE = re.compile(
    r"^\s*(?:>\s*)?[-*]\s+(?:\*\*\s*)?"
    r"(?:\[`?([a-z0-9][a-z0-9._-]*)`?\]\([^)]*\)|`([a-z0-9][a-z0-9._-]*)`)"
    r"(?:\s*:?\s*\*\*)?(?=\s|\(|:|$)",
    re.IGNORECASE,
)


def _extract_profile_line_primary_repo(line: str) -> str | None:
    """Return the primary repo named at the start of a Markdown table row or bullet item."""
    match = _PROFILE_TABLE_PRIMARY_RE.match(line) or _PROFILE_BULLET_PRIMARY_RE.match(line)
    if not match:
        return None
    repo = match.group(1) or match.group(2)
    return repo.lower() if repo else None


def _profile_tracked_repos(root: Path = ROOT) -> tuple[str, ...]:
    repos = [pkg_name for _, pkg_name in get_pypi_packages(root)]
    if "vice" not in repos:
        repos.append("vice")
    return tuple(repos)


def check_profile_readme(
    readme_text: str,
    expected: dict[str, str],
    *,
    root: Path = ROOT,
) -> list[str]:
    """Return human-readable drift messages for a vstiago/vstiago profile README."""
    drifts: list[str] = []
    lines = readme_text.splitlines()
    tracked_repos = set(_profile_tracked_repos(root))

    for line_no, line in enumerate(lines, start=1):
        primary_repo = _extract_profile_line_primary_repo(line)
        if primary_repo is None or primary_repo not in tracked_repos:
            continue

        target = expected.get(primary_repo)
        if target:
            for m in _PROFILE_PYPI_RE.finditer(line):
                if _normalize_version(m.group(2)) != target:
                    drifts.append(f"L{line_no} ({primary_repo}): PyPI {m.group(2)} != {target}")
            for m in _PROFILE_PAREN_VER_RE.finditer(line):
                if _normalize_version(m.group(2)) != target:
                    drifts.append(f"L{line_no} ({primary_repo}): (v{m.group(2)}) != (v{target})")

        snap_target = expected.get("atlas_data_snapshot")
        if snap_target and primary_repo == "atlas-risco-br":
            for m in _DATA_SNAPSHOT_RE.finditer(line):
                if m.group(0) != snap_target:
                    drifts.append(
                        f"L{line_no} (atlas-risco-br snapshot): {m.group(0)} != {snap_target}"
                    )

    return drifts


def apply_profile_readme_updates(
    readme_text: str,
    expected: dict[str, str],
    *,
    root: Path = ROOT,
) -> tuple[str, list[str]]:
    """Update outdated version/snapshot tokens in a vstiago/vstiago profile README."""
    updated_lines: list[str] = []
    changes: list[str] = []
    tracked_repos = set(_profile_tracked_repos(root))

    for line_no, line in enumerate(readme_text.splitlines(keepends=True), start=1):
        new_line = line
        primary_repo = _extract_profile_line_primary_repo(line)
        if primary_repo is not None and primary_repo in tracked_repos:
            target = expected.get(primary_repo)
            if target:
                new_line = _PROFILE_PYPI_RE.sub(rf"\g<1>{target}\g<3>", new_line)
                new_line = _PROFILE_PAREN_VER_RE.sub(rf"\g<1>{target}\g<3>", new_line)

            snap_target = expected.get("atlas_data_snapshot")
            if snap_target and primary_repo == "atlas-risco-br":
                new_line = _DATA_SNAPSHOT_RE.sub(snap_target, new_line)

        if new_line != line:
            changes.append(f"L{line_no}")
        updated_lines.append(new_line)

    return "".join(updated_lines), changes


def _fetch_remote_profile_readme(github_token: str | None, timeout: float = 15.0) -> str:
    url = "https://api.github.com/repos/vstiago/vstiago/contents/README.md"
    if not url.startswith("https://"):
        raise ValueError(f"Unsupported non-HTTPS URL: {url}")
    headers = {
        "Accept": "application/vnd.github.raw+json",
        "User-Agent": "vstiago-hub-sync-metadata",
    }
    if github_token:
        headers["Authorization"] = f"Bearer {github_token}"
    req = urllib.request.Request(url, headers=headers)
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        charset = resp.headers.get_content_charset() or "utf-8"
        return resp.read().decode(charset)


def parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Verifica e sincroniza metadados de versões e contagens no Hub vstiago.github.io.",
    )
    parser.add_argument("--root", type=Path, default=ROOT, help="Raiz do repositório vstiago.github.io.")
    parser.add_argument("--check", action="store_true", help="Verifica paridade local (e remota se --remote).")
    parser.add_argument("--remote", action="store_true", help="Consulta PyPI e GitHub Releases/Tags ao vivo.")
    parser.add_argument("--apply", action="store_true", help="Aplica atualizações em arquivos locais do Hub.")
    parser.add_argument(
        "--bump-kit",
        action="store_true",
        help="Atualiza também o pino ecobr-kit em ci.yml/dev/llms (requer re-sync dos assets vendored).",
    )
    parser.add_argument(
        "--check-profile-readme",
        action="store_true",
        help="Verifica desvios de versão no README do perfil vstiago/vstiago.",
    )
    parser.add_argument(
        "--profile-readme-file",
        type=Path,
        default=None,
        help="Caminho local para vstiago/README.md (se omitido, busca via GitHub quando --remote).",
    )
    parser.add_argument(
        "--apply-profile-readme",
        action="store_true",
        help="Atualiza --profile-readme-file no disco quando houver desvios.",
    )
    parser.add_argument(
        "--report-json",
        type=Path,
        default=None,
        help="Escreve relatório estruturado em JSON neste caminho.",
    )
    return parser.parse_args(argv)


def main(argv: list[str] | None = None) -> int:
    args = parse_args(argv)
    root = args.root.resolve()
    github_token = os.environ.get("GITHUB_TOKEN") or os.environ.get("GH_TOKEN")

    local_errors = check_local_hub_parity(root)
    live: LiveMetadata | None = None
    drift_report: dict[str, Any] = {}
    apply_report: dict[str, Any] = {}
    profile_drifts: list[str] = []
    profile_error: str | None = None
    profile_updated_lines: list[str] = []

    if args.remote:
        live = fetch_live_metadata(github_token=github_token, root=root)
        drift_report = detect_upstream_drift(root, live)
        if args.apply and (
            not live.errors or live.pypi_versions or live.github_tags or live.atlas_data_snapshot
        ):
            apply_report = apply_metadata_updates(root, live, bump_kit=args.bump_kit)
            local_errors = check_local_hub_parity(root)
            drift_report = detect_upstream_drift(root, live)

    if args.check_profile_readme or args.apply_profile_readme:
        readme_text: str | None = None
        if args.profile_readme_file is not None:
            if args.profile_readme_file.is_file():
                readme_text = args.profile_readme_file.read_text(encoding="utf-8")
            else:
                profile_error = f"Arquivo README não encontrado: {args.profile_readme_file}"
        elif args.remote:
            try:
                readme_text = _fetch_remote_profile_readme(github_token)
            except (urllib.error.URLError, TimeoutError, OSError) as exc:
                profile_error = f"Falha ao buscar README remoto de vstiago/vstiago: {exc}"
        else:
            default_local = root.parent / "vstiago" / "README.md"
            if default_local.is_file():
                readme_text = default_local.read_text(encoding="utf-8")
            else:
                profile_error = "Informe --profile-readme-file ou --remote para verificar vstiago/README.md."

        if readme_text is not None:
            expected_profile = _expected_profile_versions(root, live)
            if args.apply_profile_readme and args.profile_readme_file is not None:
                updated_text, profile_updated_lines = apply_profile_readme_updates(
                    readme_text, expected_profile, root=root
                )
                if profile_updated_lines:
                    args.profile_readme_file.write_text(updated_text, encoding="utf-8")
                    readme_text = updated_text
            profile_drifts = check_profile_readme(readme_text, expected_profile, root=root)

    report = {
        "local_parity_errors": local_errors,
        "live": live.to_dict() if live else None,
        "drift": drift_report or None,
        "applied": apply_report or None,
        "profile_readme_drifts": profile_drifts,
        "profile_readme_updated_lines": profile_updated_lines,
        "profile_readme_error": profile_error,
    }

    if args.report_json is not None:
        args.report_json.parent.mkdir(parents=True, exist_ok=True)
        args.report_json.write_text(json.dumps(report, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")

    for err in local_errors:
        print(f"ERRO [paridade local]: {err}", file=sys.stderr)
    if live:
        for src, err in live.errors.items():
            print(f"AVISO [remoto {src}]: {err}", file=sys.stderr)
    if profile_error:
        print(f"AVISO [profile README]: {profile_error}", file=sys.stderr)
    for drift in profile_drifts:
        print(f"DRIFT [vstiago/README.md]: {drift}", file=sys.stderr)

    if local_errors:
        return 1
    if live and live.errors and not (live.pypi_versions or live.github_tags or live.atlas_data_snapshot):
        return 2
    if args.check:
        if live and live.errors:
            return 2
        if args.remote and (
            drift_report.get("pypi_drift")
            or drift_report.get("vice_drift")
            or drift_report.get("snapshot_drift")
        ):
            print("DRIFT detectado entre Hub local e releases remotas.", file=sys.stderr)
            return 1
        if profile_drifts:
            return 1

    print("OK: Metadados do Hub verificados.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
