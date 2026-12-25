// @ts-check
import {
  bindHubSearchShortcuts,
  createCommandPalette,
  normalizeSearchText,
  renderEcoMicroBar,
} from "../vendor/ecobr/eco-shell.js";
import { initEcoPrefs } from "../vendor/ecobr/prefs.js";

/**
 * @typedef {object} McpSnippet
 * @property {string} file
 * @property {string} code
 */

/**
 * @typedef {object} EcosystemSiteEntry
 * @property {string} [id]
 * @property {string} [name]
 * @property {string} [navLabel]
 * @property {string} [url]
 */

/**
 * @typedef {object} EcosystemRegistryPayload
 * @property {EcosystemSiteEntry[]} [sites]
 * @property {string} [devHubUrl]
 */

/** @type {Record<string, McpSnippet>} */
const MCP_SNIPPETS = {
  claude: {
    file: "claude_desktop_config.json",
    code: JSON.stringify(
      {
        mcpServers: {
          "direitos-br": {
            command: "uvx",
            args: ["direitos-br", "serve"],
          },
          "mei-br": {
            command: "uvx",
            args: ["mei-br", "serve"],
          },
          "estudante-br": {
            command: "uvx",
            args: ["estudante-br", "serve"],
          },
          "saude-br": {
            command: "uvx",
            args: ["--from", "git+https://github.com/vstiago/saude-br", "saude-br", "mcp"],
          },
          "campo-br": {
            command: "uvx",
            args: ["--from", "git+https://github.com/vstiago/campo-br", "campo-br", "serve"],
          },
          "atlas-risco-br": {
            command: "uvx",
            args: ["atlas-risco-br"],
          },
        },
      },
      null,
      2,
    ),
  },
  vscode: {
    file: ".vscode/mcp.json",
    code: JSON.stringify(
      {
        servers: {
          "direitos-br": {
            type: "stdio",
            command: "uvx",
            args: ["direitos-br", "serve"],
          },
          "mei-br": {
            type: "stdio",
            command: "uvx",
            args: ["mei-br", "serve"],
          },
          "estudante-br": {
            type: "stdio",
            command: "uvx",
            args: ["estudante-br", "serve"],
          },
          "saude-br": {
            type: "stdio",
            command: "uvx",
            args: ["--from", "git+https://github.com/vstiago/saude-br", "saude-br", "mcp"],
          },
          "campo-br": {
            type: "stdio",
            command: "uvx",
            args: ["--from", "git+https://github.com/vstiago/campo-br", "campo-br", "serve"],
          },
          "atlas-risco-br": {
            type: "stdio",
            command: "uvx",
            args: ["atlas-risco-br"],
          },
        },
      },
      null,
      2,
    ),
  },
  cursor: {
    file: ".cursor/mcp.json (ou ~/.cursor/mcp.json)",
    code: JSON.stringify(
      {
        mcpServers: {
          "direitos-br": {
            command: "uvx",
            args: ["direitos-br", "serve"],
          },
          "mei-br": {
            command: "uvx",
            args: ["mei-br", "serve"],
          },
          "estudante-br": {
            command: "uvx",
            args: ["estudante-br", "serve"],
          },
          "saude-br": {
            command: "uvx",
            args: ["--from", "git+https://github.com/vstiago/saude-br", "saude-br", "mcp"],
          },
          "campo-br": {
            command: "uvx",
            args: ["--from", "git+https://github.com/vstiago/campo-br", "campo-br", "serve"],
          },
          "atlas-risco-br": {
            command: "uvx",
            args: ["atlas-risco-br"],
          },
        },
      },
      null,
      2,
    ),
  },
  claudecode: {
    file: "Terminal (Claude Code CLI)",
    code: [
      "claude mcp add direitos-br -- uvx direitos-br serve",
      "claude mcp add mei-br -- uvx mei-br serve",
      "claude mcp add estudante-br -- uvx estudante-br serve",
      "claude mcp add saude-br -- uvx --from git+https://github.com/vstiago/saude-br saude-br mcp",
      "claude mcp add campo-br -- uvx --from git+https://github.com/vstiago/campo-br campo-br serve",
      "claude mcp add atlas-risco-br -- uvx atlas-risco-br",
    ].join("\n"),
  },
};

initEcoPrefs({
  cycle: "tri",
  themeButton: document.getElementById("theme-toggle"),
  fontDecBtn: document.getElementById("btn-font-dec"),
  fontResetBtn: document.getElementById("btn-font-reset"),
  fontIncBtn: document.getElementById("btn-font-inc"),
});

/**
 * @returns {Promise<void>}
 */
async function hydrateEcosystemMicrobar() {
  const hostEl = document.getElementById("eco-microbar-host");
  const utilsEl = document.getElementById("eco-microbar-utils");
  if (!hostEl) return;
  try {
    const resp = await fetch("../vendor/ecobr/ecosystem.json", { cache: "no-cache" });
    if (!resp.ok) return;
    /** @type {EcosystemRegistryPayload} */
    const registry = await resp.json();
    renderEcoMicroBar(hostEl, {
      currentSiteId: "dev",
      registry,
      includeDevLink: true,
      utilsEl,
    });
    const footerNav = document.getElementById("eco-footer-sites");
    if (footerNav && Array.isArray(registry?.sites)) {
      const links = registry.sites
        .filter((s) => s?.url && (s?.navLabel || s?.name))
        .map((s) => {
          const a = document.createElement("a");
          a.href = String(s.url);
          a.textContent = String(s.navLabel || s.name);
          return a;
        });
      const devLink = document.createElement("a");
      devLink.href = registry.devHubUrl || "https://vstiago.github.io/dev/";
      devLink.textContent = "Dev & MCP";
      devLink.setAttribute("aria-current", "page");
      links.push(devLink);
      if (links.length > 0) footerNav.replaceChildren(...links);
    }
  } catch {
    // Mantém fallback estático sem erros offline
  }
}

hydrateEcosystemMicrobar();

/**
 * @param {string} text
 * @returns {Promise<void>}
 */
function copyText(text) {
  if (navigator.clipboard && window.isSecureContext) {
    return navigator.clipboard.writeText(text).catch(() => fallbackCopy(text));
  }
  return Promise.resolve(fallbackCopy(text));
}

/**
 * @param {string} text
 * @returns {void}
 */
function fallbackCopy(text) {
  const ta = document.createElement("textarea");
  ta.value = text;
  ta.setAttribute("readonly", "");
  ta.className = "sr-only-copy";
  document.body.appendChild(ta);
  ta.select();
  let ok = false;
  try {
    ok = document.execCommand("copy");
  } catch {
    ok = false;
  }
  document.body.removeChild(ta);
  if (!ok) {
    throw new Error("Copy failed");
  }
}

/**
 * @param {string} value
 * @returns {string}
 */
function normalizeText(value) {
  return normalizeSearchText(String(value || ""));
}

/** @type {HTMLElement[]} */
const cards = /** @type {HTMLElement[]} */ (
  Array.from(document.querySelectorAll("#cards-grid .card"))
);
const filterChips = Array.from(document.querySelectorAll(".filter-chip"));
const searchInput = /** @type {HTMLInputElement | null} */ (
  document.getElementById("project-search")
);
const clearSearchBtn = document.getElementById("clear-search");
const resetFiltersBtn = document.getElementById("reset-filters");
const emptyState = document.getElementById("empty-state");
const resultsStatus = document.getElementById("results-status");
let activeCategory = "all";

filterChips.forEach((chip) => {
  const key = chip.getAttribute("data-filter");
  const badge = chip.querySelector("[data-count-for]");
  if (!badge) return;
  if (key === "all") {
    badge.textContent = String(cards.length);
    return;
  }
  const total = cards.filter((card) => {
    const cats = (card.getAttribute("data-categories") || "").split(/\s+/);
    return key !== null && cats.indexOf(key) !== -1;
  }).length;
  badge.textContent = String(total);
});

/**
 * @returns {void}
 */
function applyFilters() {
  const query = normalizeText((searchInput && searchInput.value ? searchInput.value : "").trim());
  if (clearSearchBtn) {
    clearSearchBtn.hidden = query.length === 0;
  }

  let visibleCount = 0;
  cards.forEach((card) => {
    const cats = (card.getAttribute("data-categories") || "").split(/\s+/);
    const matchCategory = activeCategory === "all" || cats.indexOf(activeCategory) !== -1;
    const haystack = normalizeText(
      `${card.getAttribute("data-keywords") || ""} ${card.textContent || ""}`,
    );
    const matchSearch = query.length === 0 || haystack.indexOf(query) !== -1;
    const show = matchCategory && matchSearch;
    card.hidden = !show;
    if (show) visibleCount += 1;
  });

  if (emptyState) {
    emptyState.hidden = visibleCount > 0;
  }
  if (resultsStatus) {
    resultsStatus.textContent =
      visibleCount === 1
        ? "Exibindo 1 projeto do ecossistema"
        : `Exibindo ${visibleCount} projetos do ecossistema`;
  }
}

filterChips.forEach((chip) => {
  chip.addEventListener("click", () => {
    activeCategory = chip.getAttribute("data-filter") || "all";
    filterChips.forEach((btn) => {
      btn.setAttribute("aria-pressed", btn === chip ? "true" : "false");
    });
    applyFilters();
  });
});

if (searchInput) {
  searchInput.addEventListener("input", applyFilters);
}

bindHubSearchShortcuts(searchInput, {
  clearBtn: clearSearchBtn,
  onClear: applyFilters,
});

if (resetFiltersBtn) {
  resetFiltersBtn.addEventListener("click", () => {
    activeCategory = "all";
    if (searchInput) searchInput.value = "";
    filterChips.forEach((btn) => {
      btn.setAttribute("aria-pressed", btn.getAttribute("data-filter") === "all" ? "true" : "false");
    });
    applyFilters();
  });
}

const paletteItems = cards.map((card) => {
  const title = card.querySelector(".card-title")?.textContent?.trim() || "";
  const cat = card.querySelector(".card-cat")?.textContent?.trim() || "Projeto";
  const link = card.querySelector(".btn-primary")?.getAttribute("href") || "#catalog";
  return {
    id: title.toLowerCase(),
    title,
    category: cat,
    keywords: card.getAttribute("data-keywords") || "",
    url: link,
  };
});

createCommandPalette({
  items: [
    ...paletteItems,
    {
      id: "mcp-setup",
      title: "Configurar Servidores MCP (Claude / VS Code / Cursor)",
      category: "Guia Técnico",
      keywords: "mcp claude vscode cursor claudecode stdio uvx",
      url: "#mcp-setup",
    },
    {
      id: "arquitetura",
      title: "Garantias Arquiteturais e ecobr-kit",
      category: "Arquitetura",
      keywords: "ecobr-kit decimal bigint lgpd offline csp",
      url: "#arquitetura",
    },
  ],
  triggerEl: document.getElementById("btn-cmd-palette"),
  placeholder: "Buscar repositório, pacote PyPI ou comando MCP...",
  onSelect: (item) => {
    if (item?.url?.startsWith("#")) {
      const target = document.querySelector(item.url);
      target?.scrollIntoView({ behavior: "smooth", block: "start" });
      return;
    }
    if (item?.url) {
      window.location.href = item.url;
    }
  },
});

const copyMcpButtons = Array.from(document.querySelectorAll(".copy-mcp-btn"));
copyMcpButtons.forEach((btn) => {
  const originalLabel = btn.textContent;
  /** @type {number | null} */
  let timerId = null;
  btn.addEventListener("click", () => {
    const raw = btn.getAttribute("data-mcp") || "";
    let formatted = raw;
    try {
      formatted = JSON.stringify(JSON.parse(raw), null, 2);
    } catch {
      formatted = raw;
    }
    copyText(formatted).then(
      () => {
        btn.textContent = "JSON MCP copiado!";
        btn.classList.add("is-copied");
        if (timerId) window.clearTimeout(timerId);
        timerId = window.setTimeout(() => {
          btn.textContent = originalLabel;
          btn.classList.remove("is-copied");
        }, 2000);
      },
      () => {
        btn.textContent = "Erro ao copiar";
      },
    );
  });
});

const tabBtns = Array.from(document.querySelectorAll(".tab-btn"));
const targetFileEl = document.getElementById("mcp-target-file");
const snippetCodeEl = document.getElementById("mcp-snippet-code");
const panelEl = document.getElementById("panel-mcp");
const copyActiveBtn = document.getElementById("copy-active-mcp");
const copyFeedbackEl = document.getElementById("copy-feedback");
let activeClient = "claude";
/** @type {number | null} */
let feedbackTimer = null;

/**
 * @param {string} clientKey
 * @returns {void}
 */
function renderMcpTab(clientKey) {
  const entry = MCP_SNIPPETS[clientKey] || MCP_SNIPPETS.claude;
  activeClient = clientKey;
  if (targetFileEl) targetFileEl.textContent = entry.file;
  if (snippetCodeEl) snippetCodeEl.textContent = entry.code;
  tabBtns.forEach((btn) => {
    const selected = btn.getAttribute("data-client") === clientKey;
    btn.setAttribute("aria-selected", selected ? "true" : "false");
    if (selected && panelEl) {
      panelEl.setAttribute("aria-labelledby", btn.id);
    }
  });
}

tabBtns.forEach((btn) => {
  btn.addEventListener("click", () => {
    renderMcpTab(btn.getAttribute("data-client") || "claude");
  });
});

if (copyActiveBtn) {
  copyActiveBtn.addEventListener("click", () => {
    const entry = MCP_SNIPPETS[activeClient] || MCP_SNIPPETS.claude;
    copyText(entry.code).then(
      () => {
        if (copyFeedbackEl) {
          copyFeedbackEl.textContent = `Copiado (${entry.file})`;
        }
        copyActiveBtn.textContent = "Copiado!";
        if (feedbackTimer) window.clearTimeout(feedbackTimer);
        feedbackTimer = window.setTimeout(() => {
          copyActiveBtn.textContent = "Copiar configuração";
          if (copyFeedbackEl) copyFeedbackEl.textContent = "";
        }, 2200);
      },
      () => {
        if (copyFeedbackEl) copyFeedbackEl.textContent = "Selecione e copie manualmente.";
      },
    );
  });
}

renderMcpTab("claude");
applyFilters();
