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
assert.equal(registry.sites.length, 5);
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
assert.equal(footerHost.children.length, 5);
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

    if errors:
        for err in errors:
            print(f"ERRO: {err}", file=sys.stderr)
        return 1

    print(f"OK: Hub verificado ({len(js_files)} scripts JS, CSP estrita e perfil hub ecobr-kit sincronizado).")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
