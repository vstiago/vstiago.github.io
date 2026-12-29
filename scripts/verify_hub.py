"""Verificação automatizada de CSP estrita, ativos vendored ecobr-kit, manifest e JS do Hub."""

from __future__ import annotations

import json
import re
import subprocess
import sys
from html.parser import HTMLParser
from pathlib import Path

from ecobr_kit.audit import WebAuditConfig, audit_web_dir
from ecobr_kit.sync import sync_web_assets

ROOT = Path(__file__).resolve().parents[1]


class _StrictHtmlInspector(HTMLParser):
    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self.inline_exec_scripts = 0
        self.inline_styles = 0
        self.style_attrs: list[str] = []
        self.csp_values: list[str] = []
        self.jsonld_blocks: list[str] = []
        self._script_type: str | None = None
        self._buf: list[str] = []

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        tl = tag.lower()
        attr_map = {k.lower(): (v or "") for k, v in attrs}
        if "style" in attr_map:
            self.style_attrs.append(attr_map["style"])
        if tl == "meta" and attr_map.get("http-equiv", "").lower() == "content-security-policy":
            self.csp_values.append(attr_map.get("content", ""))
        elif tl == "script":
            src = attr_map.get("src", "").strip()
            stype = attr_map.get("type", "").strip().lower()
            if not src:
                self._script_type = stype
                self._buf = []
                if stype != "application/ld+json":
                    self.inline_exec_scripts += 1
        elif tl == "style":
            self.inline_styles += 1

    def handle_data(self, data: str) -> None:
        if self._script_type == "application/ld+json":
            self._buf.append(data)

    def handle_endtag(self, tag: str) -> None:
        if tag.lower() == "script":
            if self._script_type == "application/ld+json":
                self.jsonld_blocks.append("".join(self._buf))
            self._script_type = None
            self._buf = []


def main() -> int:
    errors: list[str] = []

    sync_res = sync_web_assets(ROOT / "vendor" / "ecobr", profile="hub", check=True)
    if not sync_res.ok:
        errors.append(f"Ativos vendored hub fora de sincronia: {sync_res}")

    audit_issues = audit_web_dir(
        WebAuditConfig(
            web_dir=ROOT,
            check_manifest=True,
            check_sw=False,
            allow_unsafe_inline_scripts=False,
            require_csp=True,
        )
    )
    for issue in audit_issues:
        if issue.level == "error":
            errors.append(f"[{issue.code}] {issue.path}: {issue.message}")

    for rel_html in ("index.html", "dev/index.html", "404.html"):
        html_path = ROOT / rel_html
        if not html_path.is_file():
            errors.append(f"Arquivo HTML ausente: {rel_html}")
            continue
        raw = html_path.read_text(encoding="utf-8")
        if "Zero-PII" in raw or "zero-PII" in raw:
            errors.append(f"{rel_html}: termo técnico 'Zero-PII' não deve aparecer em HTML.")
        inspector = _StrictHtmlInspector()
        inspector.feed(raw)
        inspector.close()

        if inspector.inline_exec_scripts > 0:
            errors.append(f"{rel_html}: encontrados {inspector.inline_exec_scripts} scripts inline executáveis.")
        if inspector.inline_styles > 0:
            errors.append(f"{rel_html}: encontradas {inspector.inline_styles} tags <style> inline.")
        if inspector.style_attrs:
            errors.append(f"{rel_html}: encontrados atributos HTML style=... inline.")
        if not inspector.csp_values:
            errors.append(f"{rel_html}: meta Content-Security-Policy ausente.")
        else:
            csp = inspector.csp_values[0].lower()
            if "'unsafe-inline'" in csp:
                errors.append(f"{rel_html}: 'unsafe-inline' proibido na CSP do Hub ({csp}).")
            for required_dir in ("script-src 'self'", "style-src 'self'", "connect-src 'self'"):
                if required_dir not in csp:
                    errors.append(f"{rel_html}: CSP deve conter '{required_dir}'.")

        for idx, block in enumerate(inspector.jsonld_blocks):
            try:
                json.loads(block)
            except json.JSONDecodeError as exc:
                errors.append(f"{rel_html}: JSON-LD #{idx + 1} inválido: {exc}")

    for html_rel in ("index.html", "dev/index.html"):
        if 'aria-label="Portais do Ecossistema Aberto BR no rodapé"' not in (ROOT / html_rel).read_text(
            encoding="utf-8"
        ):
            errors.append(f"{html_rel}: nav do rodapé deve usar aria-label distinto no rodapé.")

    for js_rel in ("hub.js", "dev/dev.js"):
        js_path = ROOT / js_rel
        if not js_path.is_file():
            errors.append(f"JS ausente: {js_rel}")
            continue
        js_src = js_path.read_text(encoding="utf-8")
        if "s?.label" in js_src:
            errors.append(f"{js_rel}: não deve usar s?.label; usar navLabel/name do registry.")
        if "navLabel" not in js_src:
            errors.append(f"{js_rel}: deve hidratar o rodapé com navLabel do registry.")

    js_files = [ROOT / "hub.js", ROOT / "dev" / "dev.js", *sorted((ROOT / "vendor" / "ecobr").glob("*.js"))]
    for js_file in js_files:
        if not js_file.is_file():
            continue
        js_rel = js_file.relative_to(ROOT)
        js_text = js_file.read_text(encoding="utf-8")
        if re.search(r"\.style\.|setAttribute\(\s*[\"']style[\"']|style\s*=", js_text):
            errors.append(f"{js_rel}: manipulação de estilo inline proibida com style-src 'self'.")

    try:
        json.loads((ROOT / "manifest.webmanifest").read_text(encoding="utf-8"))
    except json.JSONDecodeError as exc:
        errors.append(f"manifest.webmanifest JSON inválido: {exc}")

    for js_file in js_files:
        proc = subprocess.run(["node", "--check", str(js_file)], capture_output=True, text=True, check=False)
        if proc.returncode != 0:
            errors.append(f"Sintaxe JS inválida em {js_file.relative_to(ROOT)}: {proc.stderr}")

    smoke_script = r"""
import assert from "node:assert/strict";
import fs from "node:fs";
import { normalizeSearchText, renderEcoMicroBar } from "./vendor/ecobr/eco-shell.js";
import { initEcoPrefs } from "./vendor/ecobr/prefs.js";

const registry = JSON.parse(fs.readFileSync("./vendor/ecobr/ecosystem.json", "utf8"));
assert.equal(Array.isArray(registry.sites), true);
assert.equal(registry.sites.length, 7);
for (const s of registry.sites) {
  assert.ok(s.id && String(s.url || "").startsWith("https://"));
  assert.ok(String(s.navLabel || "").trim().length > 0, `navLabel ausente em ${s.id}`);
}
assert.equal(normalizeSearchText("Ação-Civil/MEI"), "acao civil mei");

function makeSpyEl(tag = "div") {
  const attrs = {};
  const cls = new Set();
  const ls = {};
  return {
    tagName: tag.toUpperCase(),
    className: "",
    textContent: "",
    children: [],
    dataset: {},
    classList: {
      add(c) { cls.add(c); },
      toggle(c, f) { if (f === undefined ? !cls.has(c) : f) cls.add(c); else cls.delete(c); },
      contains(c) { return cls.has(c); },
    },
    setAttribute(k, v) { attrs[k] = String(v); },
    getAttribute(k) { return attrs[k] ?? null; },
    removeAttribute(k) { delete attrs[k]; },
    addEventListener(ev, fn) { (ls[ev] = ls[ev] || []).push(fn); },
    removeEventListener() {},
    appendChild(c) { this.children.push(c); return c; },
    replaceChildren(...els) { this.children = [...els]; },
    dispatch(ev) { (ls[ev] || []).forEach((fn) => fn()); },
  };
}

const barHost = makeSpyEl("div");
const barRes = renderEcoMicroBar(barHost, {
  currentSiteId: "portal",
  registry,
  doc: { createElement: (t) => makeSpyEl(t) },
});
assert.ok(barRes);
assert.ok(barHost.children.length > 0);

const footerHost = makeSpyEl("nav");
const footerLinks = registry.sites
  .filter((s) => s?.url && (s?.navLabel || s?.name))
  .map((s) => {
    const a = makeSpyEl("a");
    a.href = s.url;
    a.textContent = s.navLabel || s.name;
    if (s.id === "portal") a.setAttribute("aria-current", "page");
    return a;
  });
footerHost.replaceChildren(...footerLinks);
assert.equal(footerHost.children.length, 7);
assert.ok(footerHost.children.every((a) => String(a.textContent || "").trim().length > 0));
assert.equal(footerHost.children.find((a) => a.href === "https://vstiago.github.io/").getAttribute("aria-current"), "page");

const lsMap = new Map();
const root = makeSpyEl("html");
const resetBtn = makeSpyEl("button");
const prefs = initEcoPrefs({
  cycle: "tri",
  fontResetBtn: resetBtn,
  doc: { documentElement: root },
  win: {
    localStorage: {
      getItem: (k) => lsMap.get(k) ?? null,
      setItem: (k, v) => lsMap.set(k, String(v)),
      removeItem: (k) => lsMap.delete(k),
    },
    matchMedia: () => ({ matches: false, addEventListener() {}, removeEventListener() {} }),
    addEventListener() {},
    removeEventListener() {},
  },
});
assert.equal(resetBtn.classList.contains("is-active"), true);
assert.equal(resetBtn.getAttribute("aria-pressed"), "true");
prefs.setFontScale("lg");
assert.equal(resetBtn.classList.contains("is-active"), false);
assert.equal(resetBtn.getAttribute("aria-pressed"), "false");
prefs.destroy();
console.log(JSON.stringify({ ok: true }));
"""
    smoke_proc = subprocess.run(
        ["node", "--input-type=module", "-e", smoke_script],
        cwd=str(ROOT),
        capture_output=True,
        text=True,
        check=False,
    )
    if smoke_proc.returncode != 0:
        errors.append(f"Smoke test Node ESM falhou: {smoke_proc.stderr or smoke_proc.stdout}")

    # Verify MCP snippets parity across dev/dev.js, dev/index.html, and vendor/ecobr/ecosystem.json
    eco_manifest = json.loads((ROOT / "vendor" / "ecobr" / "ecosystem.json").read_text(encoding="utf-8"))
    expected_mcp_cmds: dict[str, str] = {
        str(site["name"]): str(site["mcpCommand"]).strip()
        for site in eco_manifest.get("sites", [])
        if isinstance(site, dict) and site.get("id") != "portal" and site.get("mcpCommand")
    }
    dev_html = (ROOT / "dev" / "index.html").read_text(encoding="utf-8")
    dev_js_text = (ROOT / "dev" / "dev.js").read_text(encoding="utf-8")
    snippets_match = re.search(r"const\s+MCP_SNIPPETS\s*=\s*(\{.*?\n\});", dev_js_text, re.DOTALL)
    if not snippets_match:
        errors.append("dev/dev.js não contém bloco MCP_SNIPPETS reconhecível.")
    else:
        extract_proc = subprocess.run(
            [
                "node",
                "-e",
                f"const s = ({snippets_match.group(1)}); console.log(JSON.stringify(s));",
            ],
            capture_output=True,
            text=True,
            check=False,
        )
        if extract_proc.returncode != 0:
            errors.append(f"Falha ao avaliar MCP_SNIPPETS de dev/dev.js: {extract_proc.stderr}")
        else:
            snippets = json.loads(extract_proc.stdout)
            claude_servers = json.loads(snippets["claude"]["code"]).get("mcpServers", {})
            vscode_servers = json.loads(snippets["vscode"]["code"]).get("servers", {})
            cursor_servers = json.loads(snippets["cursor"]["code"]).get("mcpServers", {})
            claudecode_lines = set(snippets["claudecode"]["code"].splitlines())

            for proj, raw_cmd in expected_mcp_cmds.items():
                parts = raw_cmd.split()
                want_spec = {"command": parts[0], "args": parts[1:]}
                want_vscode = {"type": "stdio", "command": parts[0], "args": parts[1:]}
                if claude_servers.get(proj) != want_spec:
                    errors.append(
                        f"dev/dev.js claude snippet divergente para {proj}: {claude_servers.get(proj)} != {want_spec}"
                    )
                if vscode_servers.get(proj) != want_vscode:
                    errors.append(
                        f"dev/dev.js vscode snippet divergente para {proj}: {vscode_servers.get(proj)} != {want_vscode}"
                    )
                if cursor_servers.get(proj) != want_spec:
                    errors.append(
                        f"dev/dev.js cursor snippet divergente para {proj}: {cursor_servers.get(proj)} != {want_spec}"
                    )
                want_cli_line = f"claude mcp add {proj} -- {raw_cmd}"
                if want_cli_line not in claudecode_lines:
                    errors.append(f"dev/dev.js claudecode snippet ausente: {want_cli_line!r}")

    class _McpButtonParser(HTMLParser):
        def __init__(self) -> None:
            super().__init__(convert_charrefs=True)
            self.buttons: dict[str, tuple[set[str], str]] = {}

        def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
            if tag.lower() != "button":
                return
            attr_map = {k.lower(): (v or "") for k, v in attrs}
            if "data-mcp" in attr_map and "data-project" in attr_map:
                classes = set(attr_map.get("class", "").split())
                self.buttons[attr_map["data-project"]] = (classes, attr_map["data-mcp"])

    btn_parser = _McpButtonParser()
    btn_parser.feed(dev_html)
    btn_parser.close()
    for proj, raw_cmd in expected_mcp_cmds.items():
        if proj not in btn_parser.buttons:
            errors.append(f"dev/index.html botão data-mcp ausente para {proj}.")
            continue
        classes, raw_json = btn_parser.buttons[proj]
        if "copy-mcp-btn" not in classes:
            errors.append(f"dev/index.html botão MCP de {proj} deve ter classe 'copy-mcp-btn'.")
        parts = raw_cmd.split()
        want_spec = {"command": parts[0], "args": parts[1:]}
        try:
            parsed_btn = json.loads(raw_json).get("mcpServers", {}).get(proj)
        except json.JSONDecodeError as exc:
            errors.append(f"dev/index.html data-mcp JSON inválido para {proj}: {exc}")
        else:
            if parsed_btn != want_spec:
                errors.append(
                    f"dev/index.html data-mcp divergente para {proj}: {parsed_btn} != {want_spec}"
                )

    import importlib.util as _importlib_util
    import shutil as _shutil
    import tempfile as _tempfile

    workflows_dir = ROOT / ".github" / "workflows"
    workflow_sync = workflows_dir / "sync-metadata.yml"
    if not workflow_sync.is_file():
        errors.append("Workflow ausente: .github/workflows/sync-metadata.yml")
    else:
        for wf_path in sorted(workflows_dir.glob("*.yml")):
            ruby_bin = _shutil.which("ruby")
            yq_bin = _shutil.which("yq")
            if ruby_bin:
                yaml_proc = subprocess.run(
                    [ruby_bin, "-ryaml", "-e", "YAML.load_file(ARGV[0])", str(wf_path)],
                    capture_output=True,
                    text=True,
                    check=False,
                )
                if yaml_proc.returncode != 0:
                    errors.append(
                        f"YAML inválido em {wf_path.relative_to(ROOT)}: "
                        f"{(yaml_proc.stderr or yaml_proc.stdout).strip()}"
                    )
            elif yq_bin:
                yaml_proc = subprocess.run(
                    [yq_bin, ".", str(wf_path)],
                    capture_output=True,
                    text=True,
                    check=False,
                )
                if yaml_proc.returncode != 0:
                    errors.append(
                        f"YAML inválido em {wf_path.relative_to(ROOT)}: "
                        f"{(yaml_proc.stderr or yaml_proc.stdout).strip()}"
                    )

        for line_no, raw_line in enumerate(workflow_sync.read_text(encoding="utf-8").splitlines(), start=1):
            stripped = raw_line.strip()
            if stripped.startswith("#"):
                continue
            if stripped.startswith("if:") and "secrets." in stripped:
                errors.append(f"sync-metadata.yml:{line_no} usa `secrets.` dentro de condição `if:` ({stripped}).")
            uses_match = re.search(r"\buses:\s*([^\s#]+)", stripped)
            if uses_match:
                ref = uses_match.group(1)
                if not re.search(r"@[0-9a-f]{40}$", ref):
                    errors.append(f"sync-metadata.yml:{line_no} usa action sem pino SHA-40: {ref}")

    sync_script = ROOT / "scripts" / "sync_metadata.py"
    if not sync_script.is_file():
        errors.append("Script ausente: scripts/sync_metadata.py")
    else:
        spec = _importlib_util.spec_from_file_location("sync_metadata", sync_script)
        if spec is None or spec.loader is None:
            errors.append("Não foi possível carregar scripts/sync_metadata.py")
        else:
            sync_mod = _importlib_util.module_from_spec(spec)
            sys.modules["sync_metadata"] = sync_mod
            spec.loader.exec_module(sync_mod)

            errors.extend(sync_mod.check_local_hub_parity(ROOT))

            with _tempfile.TemporaryDirectory() as tmp_dir:
                tmp_root = Path(tmp_dir)
                for rel_file in (
                    Path("index.html"),
                    Path("dev/index.html"),
                    Path("llms.txt"),
                    Path("vendor/ecobr/ecosystem.json"),
                    Path(".github/workflows/ci.yml"),
                ):
                    src = ROOT / rel_file
                    dst = tmp_root / rel_file
                    dst.parent.mkdir(parents=True, exist_ok=True)
                    _shutil.copy2(src, dst)

                if sync_mod.check_local_hub_parity(tmp_root):
                    errors.append("Autoteste sync_metadata falhou na cópia limpa inicial.")

                eco_file = tmp_root / "vendor" / "ecobr" / "ecosystem.json"
                orig_eco_bytes = eco_file.read_bytes()

                expected_pkgs = {pkg for _, pkg in sync_mod.get_pypi_packages(tmp_root)}
                if expected_pkgs != {
                    "direitos-br",
                    "mei-br",
                    "estudante-br",
                    "saude-br",
                    "campo-br",
                    "atlas-risco-br",
                }:
                    errors.append(
                        f"Autoteste sync_metadata esperava 6 pacotes PyPI em ecosystem.json, obteve {sorted(expected_pkgs)}."
                    )

                live_bump = sync_mod.LiveMetadata(
                    pypi_versions={
                        "direitos-br": "9.1.0",
                        "mei-br": "8.2.0",
                        "estudante-br": "7.3.0",
                        "saude-br": "4.5.0",
                        "campo-br": "3.6.0",
                        "atlas-risco-br": "6.4.0",
                    },
                    github_tags={"ecobr-kit": "9.9.9", "vice": "5.5.0"},
                    atlas_data_snapshot="data-v2099.12.31",
                )
                report_no_kit = sync_mod.apply_metadata_updates(tmp_root, live_bump, bump_kit=False)
                if "vendor/ecobr/ecosystem.json" in report_no_kit.get("changed_files", []):
                    errors.append("Autoteste sync_metadata modificou vendor/ecobr/ecosystem.json.")
                if eco_file.read_bytes() != orig_eco_bytes:
                    errors.append("Autoteste sync_metadata alterou bytes de vendor/ecobr/ecosystem.json.")
                if len(report_no_kit.get("ecosystem_json_lag") or {}) != 6:
                    errors.append("Autoteste sync_metadata não registrou ecosystem_json_lag para os 6 pacotes.")
                if ".github/workflows/ci.yml" in report_no_kit.get("changed_files", []):
                    errors.append("Autoteste sync_metadata alterou ci.yml sem --bump-kit.")
                if not report_no_kit.get("ecobr_kit_update_available"):
                    errors.append("Autoteste sync_metadata não sinalizou ecobr_kit_update_available.")
                parity_after = sync_mod.check_local_hub_parity(tmp_root)
                if parity_after:
                    errors.append(f"Autoteste sync_metadata perdeu paridade após apply: {parity_after}")
                drift_after = sync_mod.detect_upstream_drift(tmp_root, live_bump)
                if drift_after.get("has_auto_applicable_drift"):
                    errors.append(f"Autoteste sync_metadata ainda detectou drift automático após apply: {drift_after}")

                dev_after = (tmp_root / "dev" / "index.html").read_text(encoding="utf-8")
                for expected_token in (
                    "PyPI v9.1.0",
                    "PyPI v8.2.0",
                    "PyPI v7.3.0",
                    "PyPI v4.5.0",
                    "PyPI v3.6.0",
                    "PyPI v6.4.0",
                    "Tag v5.5.0",
                    "data-v2099.12.31",
                ):
                    if expected_token not in dev_after:
                        errors.append(f"Autoteste sync_metadata não atualizou dev/index.html com {expected_token!r}.")

                llms_after = (tmp_root / "llms.txt").read_text(encoding="utf-8")
                for expected_llms in (
                    "PyPI `9.1.0`",
                    "PyPI `8.2.0`",
                    "PyPI `7.3.0`",
                    "PyPI `4.5.0`",
                    "PyPI `3.6.0`",
                    "PyPI `6.4.0`",
                    "data-v2099.12.31",
                    "v5.5.0",
                ):
                    if expected_llms not in llms_after:
                        errors.append(f"Autoteste sync_metadata não atualizou llms.txt com {expected_llms!r}.")

                report_with_kit = sync_mod.apply_metadata_updates(tmp_root, live_bump, bump_kit=True)
                if eco_file.read_bytes() != orig_eco_bytes:
                    errors.append("Autoteste sync_metadata alterou vendor/ecobr/ecosystem.json com bump_kit=True.")
                if ".github/workflows/ci.yml" not in report_with_kit.get("changed_files", []):
                    errors.append("Autoteste sync_metadata não atualizou ci.yml quando bump_kit=True.")
                if sync_mod.get_ci_kit_tag(tmp_root) != "v9.9.9":
                    errors.append("Autoteste sync_metadata não gravou v9.9.9 em ci.yml.")
                if sync_mod.check_local_hub_parity(tmp_root):
                    errors.append("Autoteste sync_metadata perdeu paridade após bump_kit=True.")

                dev_after_kit = (tmp_root / "dev" / "index.html").read_text(encoding="utf-8")
                old_kit_tag = sync_mod.get_ci_kit_tag(ROOT)
                if "@v9.9.9" not in dev_after_kit or (old_kit_tag and f"@{old_kit_tag}" in dev_after_kit):
                    errors.append("Autoteste sync_metadata não atualizou todos os artigos ecobr-kit (@v9.9.9) em dev/index.html.")
                llms_after_kit = (tmp_root / "llms.txt").read_text(encoding="utf-8")
                if "`v9.9.9`" not in llms_after_kit:
                    errors.append("Autoteste sync_metadata não atualizou ecobr-kit para `v9.9.9` em llms.txt.")

                # Negative parity checks
                llms_path_tmp = tmp_root / "llms.txt"
                orig_llms_tmp = llms_path_tmp.read_text(encoding="utf-8")
                llms_path_tmp.write_text(orig_llms_tmp.replace("data-v2099.12.31", "data-v2020.01.01"), encoding="utf-8")
                if not sync_mod.check_local_hub_parity(tmp_root):
                    errors.append("Autoteste negativo: check_local_hub_parity não detectou snapshot divergente em llms.txt.")
                llms_path_tmp.write_text(orig_llms_tmp, encoding="utf-8")

                dev_path_tmp = tmp_root / "dev" / "index.html"
                orig_dev_tmp = dev_path_tmp.read_text(encoding="utf-8")
                for bad_from, bad_to, desc in (
                    ("PyPI v9.1.0", "PyPI v0.0.1", "regressão PyPI direitos-br"),
                    ("PyPI v4.5.0", "PyPI v0.0.1", "regressão PyPI saude-br"),
                    ("PyPI v3.6.0", "PyPI v0.0.1", "regressão PyPI campo-br"),
                    ("32 módulos PWA offline", "99 módulos PWA offline", "contagem módulos saude-br"),
                    ("26 tools MCP", "99 tools MCP", "contagem tools MCP campo-br"),
                ):
                    if bad_from not in orig_dev_tmp:
                        errors.append(f"Autoteste negativo: token {bad_from!r} ausente em dev/index.html temporário.")
                        continue
                    dev_path_tmp.write_text(orig_dev_tmp.replace(bad_from, bad_to, 1), encoding="utf-8")
                    if not sync_mod.check_local_hub_parity(tmp_root):
                        errors.append(f"Autoteste negativo: check_local_hub_parity não detectou {desc}.")
                dev_path_tmp.write_text(orig_dev_tmp, encoding="utf-8")

                ecobr_kit_row = (
                    "| **[`ecobr-kit`](https://github.com/vstiago/ecobr-kit)** (`v0.2.11`) | "
                    "Infra | Consumido por `direitos-br`, `mei-br`, `estudante-br`, `saude-br`, "
                    "`campo-br` e `atlas-risco-br` (`data-v2020.01.01`, PyPI `0.0.1`, `v0.2.3`). |"
                )
                prose_summary_line = (
                    "- **2026→2027 Transition:** `saude-br` (`v0.9.2`) e `campo-br` (`v0.7.0`) "
                    "citados com `direitos-br` e `atlas-risco-br` (`data-v2020.01.01`)."
                )
                sample_readme = (
                    "| **[`direitos-br`](https://github.com/vstiago/direitos-br)** | cat | app | cmd | PyPI `0.25.0` · TOML |\n"
                    "| **[`saude-br`](https://github.com/vstiago/saude-br)** | cat | app | cmd | PyPI `0.9.2` · TOML |\n"
                    "| **[`campo-br`](https://github.com/vstiago/campo-br)** | cat | app | cmd | PyPI `0.7.0` · TOML |\n"
                    "| **[`atlas-risco-br`](https://github.com/vstiago/atlas-risco-br)** | cat | app | cmd | PyPI `0.2.1` · GeoParquet `data-v2026.12.06` |\n"
                    f"{ecobr_kit_row}\n"
                    "| **[`vice`](https://github.com/vstiago/vice)** (`v0.3.0`) | cat | desc |\n"
                    "  - [`direitos-br`](https://github.com/vstiago/direitos-br) (`v0.25.0` · [Web App](https://vstiago.github.io/direitos-br/)) — desc\n"
                    "  - [`saude-br`](https://github.com/vstiago/saude-br) (`v0.9.2` · [Web App](https://vstiago.github.io/saude-br/)) — desc\n"
                    "  - [`campo-br`](https://github.com/vstiago/campo-br) (`v0.7.0` · [Web App](https://vstiago.github.io/campo-br/)) — desc\n"
                    "  - [`atlas-risco-br`](https://github.com/vstiago/atlas-risco-br) (`v0.2.1` · [Web Map](https://vstiago.github.io/atlas-risco-br/)) — desc\n"
                    "  - [`vice`](https://github.com/vstiago/vice) (`v0.3.0`) — desc\n"
                    f"{prose_summary_line}\n"
                )
                expected_profile = {
                    "direitos-br": "9.1.0",
                    "saude-br": "4.5.0",
                    "campo-br": "3.6.0",
                    "atlas-risco-br": "6.4.0",
                    "vice": "5.5.0",
                    "atlas_data_snapshot": "data-v2099.12.31",
                }
                detected_profile_drifts = sync_mod.check_profile_readme(
                    sample_readme, expected_profile, root=tmp_root
                )
                if len(detected_profile_drifts) != 11:
                    errors.append(
                        f"Autoteste check_profile_readme esperava 11 drifts (sem falsos positivos em ecobr-kit/resumo), "
                        f"obteve {len(detected_profile_drifts)}: {detected_profile_drifts}"
                    )
                if any("L5 " in d or "L12 " in d for d in detected_profile_drifts):
                    errors.append(
                        f"Autoteste check_profile_readme gerou falso positivo cross-row: {detected_profile_drifts}"
                    )
                updated_readme, readme_lines = sync_mod.apply_profile_readme_updates(
                    sample_readme, expected_profile, root=tmp_root
                )
                if len(readme_lines) != 10 or sync_mod.check_profile_readme(
                    updated_readme, expected_profile, root=tmp_root
                ):
                    errors.append(
                        "Autoteste apply_profile_readme_updates deixou drifts residuais ou falhou em preservar formato."
                    )
                for preserved in (
                    "PyPI `9.1.0`",
                    "PyPI `4.5.0`",
                    "PyPI `3.6.0`",
                    "GeoParquet `data-v2099.12.31`",
                    "(`v5.5.0`)",
                    "(`v9.1.0` · [Web App]",
                    "(`v4.5.0` · [Web App]",
                    "(`v3.6.0` · [Web App]",
                    ecobr_kit_row,
                    prose_summary_line,
                ):
                    if preserved not in updated_readme:
                        errors.append(f"Autoteste apply_profile_readme_updates não preservou token {preserved!r}.")

                # Extended profile regex formats: (`0.13.0`) and (`v0.7.0`, ...)
                ext_readme = (
                    "> - **`mei-br`:** **28 ferramentas (`0.13.0`)**\n"
                    "> - **`campo-br`:** **26 módulos (`v0.7.0`, 7 prompts)**\n"
                )
                ext_expected = {"mei-br": "8.2.0", "campo-br": "3.6.0"}
                ext_drifts = sync_mod.check_profile_readme(ext_readme, ext_expected, root=tmp_root)
                if len(ext_drifts) != 2:
                    errors.append(
                        f"Autoteste regex estendida esperava 2 drifts (mei-br/campo-br), obteve {ext_drifts}"
                    )
                ext_updated, _ = sync_mod.apply_profile_readme_updates(
                    ext_readme, ext_expected, root=tmp_root
                )
                if "(`8.2.0`)" not in ext_updated or "(`v3.6.0`, 7 prompts)" not in ext_updated:
                    errors.append(
                        f"Autoteste regex estendida falhou ao preservar formato: {ext_updated!r}"
                    )

    if errors:
        for err in errors:
            print(f"ERRO: {err}", file=sys.stderr)
        return 1

    print(f"OK: Hub verificado ({len(js_files)} scripts JS, CSP estrita e perfil hub ecobr-kit sincronizado).")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
