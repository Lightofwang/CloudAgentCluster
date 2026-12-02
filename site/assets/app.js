(function () {
  "use strict";

  const state = {
    config: {
      github_owner: "Lightofwang",
      github_repo: "CloudAgentCluster",
      default_branch: "main",
    },
    hackathons: [],
    currentItem: null,
    currentTab: "spec",
    showRaw: false,
    specCache: {},
    planCache: {},
    submissionCache: {},
  };

  const EXPECTED_PASSCODE_HASH =
    "4ac4e2244373f3c0bdfd4d735076cdd1190f7fbb0e7fee4e9b4c943714b5249e";

  // 纯 JS SHA-256 实现，兼容 HTTPS、localhost 及 file:// 环境
  function sha256Hex(str) {
    const utf8 = unescape(encodeURIComponent(str));
    const words = [];
    for (let i = 0; i < utf8.length; i++) {
      words[i >> 2] |= (utf8.charCodeAt(i) & 0xff) << (24 - (i % 4) * 8);
    }
    const bitLen = utf8.length * 8;
    words[bitLen >> 5] |= 0x80 << (24 - (bitLen % 32));
    words[(((bitLen + 64) >> 9) << 4) + 15] = bitLen;

    const K = [
      0x428a2f98, 0x71374491, 0xb5c0fbcf, 0xe9b5dba5, 0x3956c25b, 0x59f111f1, 0x923f82a4, 0xab1c5ed5,
      0xd807aa98, 0x12835b01, 0x243185be, 0x550c7dc3, 0x72be5d74, 0x80deb1fe, 0x9bdc06a7, 0xc19bf174,
      0xe49b69c1, 0xefbe4786, 0x0fc19dc6, 0x240ca1cc, 0x2de92c6f, 0x4a7484aa, 0x5cb0a9dc, 0x76f988da,
      0x983e5152, 0xa831c66d, 0xb00327c8, 0xbf597fc7, 0xc6e00bf3, 0xd5a79147, 0x06ca6351, 0x14292967,
      0x27b70a85, 0x2e1b2138, 0x4d2c6dfc, 0x53380d13, 0x650a7354, 0x766a0abb, 0x81c2c92e, 0x92722c85,
      0xa2bfe8a1, 0xa81a664b, 0xc24b8b70, 0xc76c51a3, 0xd192e819, 0xd6990624, 0xf40e3585, 0x106aa070,
      0x19a4c116, 0x1e376c08, 0x2748774c, 0x34b0bcb5, 0x391c0cb3, 0x4ed8aa4a, 0x5b9cca4f, 0x682e6ff3,
      0x748f82ee, 0x78a5636f, 0x84c87814, 0x8cc70208, 0x90befffa, 0xa4506ceb, 0xbef9a3f7, 0xc67178f2,
    ];
    let H = [
      0x6a09e667, 0xbb67ae85, 0x3c6ef372, 0xa54ff53a,
      0x510e527f, 0x9b05688c, 0x1f83d9ab, 0x5be0cd19,
    ];
    const rotr = (n, x) => (x >>> n) | (x << (32 - n));
    const add = (a, b) => (a + b) | 0;

    for (let i = 0; i < words.length; i += 16) {
      const W = new Array(64);
      for (let t = 0; t < 16; t++) W[t] = words[i + t] | 0;
      for (let t = 16; t < 64; t++) {
        const s0 = rotr(7, W[t - 15]) ^ rotr(18, W[t - 15]) ^ (W[t - 15] >>> 3);
        const s1 = rotr(17, W[t - 2]) ^ rotr(19, W[t - 2]) ^ (W[t - 2] >>> 10);
        W[t] = add(add(W[t - 16], s0), add(W[t - 7], s1));
      }
      let [a, b, c, d, e, f, g, h] = H;
      for (let t = 0; t < 64; t++) {
        const S1 = rotr(6, e) ^ rotr(11, e) ^ rotr(25, e);
        const ch = (e & f) ^ (~e & g);
        const temp1 = add(add(add(h, S1), add(ch, K[t])), W[t]);
        const S0 = rotr(2, a) ^ rotr(13, a) ^ rotr(22, a);
        const maj = (a & b) ^ (a & c) ^ (b & c);
        const temp2 = add(S0, maj);
        h = g; g = f; f = e; e = add(d, temp1);
        d = c; c = b; b = a; a = add(temp1, temp2);
      }
      H = [add(H[0], a), add(H[1], b), add(H[2], c), add(H[3], d), add(H[4], e), add(H[5], f), add(H[6], g), add(H[7], h)];
    }
    return H.map((x) => (x >>> 0).toString(16).padStart(8, "0")).join("");
  }

  function verifyPasscodeInput(rawCode) {
    const code = String(rawCode || "").trim();
    if (!code) return null;
    const digest = sha256Hex(code);
    return digest === EXPECTED_PASSCODE_HASH ? digest : null;
  }

  function showToast(msg) {
    const toast = document.getElementById("toast");
    if (!toast) return;
    toast.textContent = msg;
    toast.classList.add("show");
    setTimeout(() => toast.classList.remove("show"), 3200);
  }

  function escapeHtml(str) {
    return String(str || "")
      .replace(/&/g, "&amp;")
      .replace(/</g, "&lt;")
      .replace(/>/g, "&gt;")
      .replace(/"/g, "&quot;");
  }

  function slugify(text) {
    return String(text || "")
      .toLowerCase()
      .trim()
      .replace(/[^a-z0-9]+/g, "-")
      .replace(/^-+|-+$/g, "")
      .slice(0, 64) || "hackathon-project";
  }

  const MD_CHECKS_KEY = "cloudagentcluster_md_checks";

  function readMdChecksMap() {
    try {
      const parsed = JSON.parse(localStorage.getItem(MD_CHECKS_KEY) || "{}");
      return parsed && typeof parsed === "object" && !Array.isArray(parsed) ? parsed : {};
    } catch (_) {
      return {};
    }
  }

  function renderMarkdown(md, contextKey = "") {
    const lines = String(md || "").replace(/\r\n/g, "\n").split("\n");
    const checksMap = contextKey ? readMdChecksMap() : {};
    let html = "";
    let inCode = false;
    let listType = "";
    let inBlockquote = false;
    let taskIndex = 0;

    const closeList = () => {
      if (listType) {
        html += `</${listType}>`;
        listType = "";
      }
    };

    const closeBlockquote = () => {
      if (inBlockquote) {
        html += "</blockquote>";
        inBlockquote = false;
      }
    };

    const formatInline = (text) => {
      const codeTokens = [];
      const withPlaceholders = escapeHtml(text).replace(/`([^`]+)`/g, (_, code) => {
        const idx = codeTokens.length;
        codeTokens.push(`<code>${code}</code>`);
        return `\u0000MD_CODE_${idx}\u0000`;
      });
      const formatted = withPlaceholders
        .replace(/\[([^\]]+)\]\((https?:\/\/[^)]+)\)/g, '<a href="$2" target="_blank" rel="noopener">$1</a>')
        .replace(/\*\*([^*]+)\*\*/g, "<strong>$1</strong>")
        .replace(/~~([^~]+)~~/g, "<del>$1</del>")
        .replace(/(^|[^\w*])\*([^*\n]+)\*(?!\*)/g, "$1<em>$2</em>");
      return formatted.replace(/\u0000MD_CODE_(\d+)\u0000/g, (_, i) => codeTokens[Number(i)] || "");
    };

    const splitTableRow = (rowLine) => {
      const ESC_PIPE = "\u0000PIPE\u0000";
      let trimmed = rowLine.trim().replace(/\\\|/g, ESC_PIPE);
      if (trimmed.startsWith("|")) trimmed = trimmed.slice(1);
      if (trimmed.endsWith("|")) trimmed = trimmed.slice(0, -1);
      return trimmed.split("|").map((cell) => cell.trim().replace(/\u0000PIPE\u0000/g, "|"));
    };

    const parseTableAligns = (sepLine) => {
      const cells = splitTableRow(sepLine);
      if (cells.length === 0) return null;
      const aligns = [];
      for (const cell of cells) {
        if (!/^:?-{3,}:?$/.test(cell)) return null;
        if (cell.startsWith(":") && cell.endsWith(":")) aligns.push("center");
        else if (cell.endsWith(":")) aligns.push("right");
        else if (cell.startsWith(":")) aligns.push("left");
        else aligns.push("");
      }
      return aligns;
    };

    for (let i = 0; i < lines.length; i++) {
      const line = lines[i];
      if (line.trim().startsWith("```")) {
        closeList();
        closeBlockquote();
        if (!inCode) {
          inCode = true;
          html += "<pre><code>";
        } else {
          inCode = false;
          html += "</code></pre>";
        }
        continue;
      }

      if (inCode) {
        html += escapeHtml(line) + "\n";
        continue;
      }

      const trimmed = line.trim();
      if (!trimmed) {
        closeList();
        closeBlockquote();
        continue;
      }

      // GFM 表格（当前行含 | 且下一行为 --- 分隔行）
      if (trimmed.includes("|") && i + 1 < lines.length) {
        const aligns = parseTableAligns(lines[i + 1]);
        if (aligns) {
          closeList();
          closeBlockquote();
          const headers = splitTableRow(trimmed);
          html += '<div class="md-table-wrap"><table><thead><tr>';
          for (let c = 0; c < aligns.length; c++) {
            const alignAttr = aligns[c] ? ` style="text-align:${aligns[c]};"` : "";
            html += `<th${alignAttr}>${formatInline(headers[c] ?? "")}</th>`;
          }
          html += "</tr></thead><tbody>";
          i += 2;
          while (i < lines.length) {
            const rowTrimmed = lines[i].trim();
            if (!rowTrimmed || !rowTrimmed.includes("|")) {
              i -= 1;
              break;
            }
            const cells = splitTableRow(rowTrimmed);
            html += "<tr>";
            for (let c = 0; c < aligns.length; c++) {
              const alignAttr = aligns[c] ? ` style="text-align:${aligns[c]};"` : "";
              html += `<td${alignAttr}>${formatInline(cells[c] ?? "")}</td>`;
            }
            html += "</tr>";
            i += 1;
          }
          html += "</tbody></table></div>";
          continue;
        }
      }

      if (/^(\*{3,}|-{3,}|_{3,})$/.test(trimmed)) {
        closeList();
        closeBlockquote();
        html += "<hr />";
        continue;
      }

      if (trimmed.startsWith(">")) {
        closeList();
        if (!inBlockquote) {
          html += "<blockquote>";
          inBlockquote = true;
        }
        const quoteText = trimmed.replace(/^>\s?/, "");
        if (quoteText) {
          html += `<p>${formatInline(quoteText)}</p>`;
        }
        continue;
      }
      closeBlockquote();

      if (trimmed.startsWith("#### ")) {
        closeList();
        html += `<h4>${formatInline(trimmed.slice(5))}</h4>`;
      } else if (trimmed.startsWith("### ")) {
        closeList();
        html += `<h3>${formatInline(trimmed.slice(4))}</h3>`;
      } else if (trimmed.startsWith("## ")) {
        closeList();
        html += `<h2>${formatInline(trimmed.slice(3))}</h2>`;
      } else if (trimmed.startsWith("# ")) {
        closeList();
        html += `<h1>${formatInline(trimmed.slice(2))}</h1>`;
      } else if (/^[-*]\s+/.test(trimmed)) {
        const rawItem = trimmed.replace(/^[-*]\s+/, "");
        const taskMatch = rawItem.match(/^\[([ xX])\]\s+(.*)$/);
        if (listType !== "ul") {
          closeList();
          html += taskMatch ? '<ul class="task-list">' : "<ul>";
          listType = "ul";
        }
        if (taskMatch) {
          const defaultChecked = taskMatch[1].toLowerCase() === "x";
          const checkKey = contextKey ? `${contextKey}#${taskIndex}` : "";
          const isChecked = checkKey && Object.prototype.hasOwnProperty.call(checksMap, checkKey)
            ? Boolean(checksMap[checkKey])
            : defaultChecked;
          taskIndex += 1;
          const attrKey = checkKey ? ` data-check-key="${escapeHtml(checkKey)}"` : "";
          html += `<li class="task-item${isChecked ? " checked" : ""}"><label class="md-checkbox-label"><input type="checkbox" class="js-md-checkbox"${attrKey}${isChecked ? " checked" : ""} /><span>${formatInline(taskMatch[2])}</span></label></li>`;
        } else {
          html += `<li>${formatInline(rawItem)}</li>`;
        }
      } else if (/^\d+\.\s+/.test(trimmed)) {
        if (listType !== "ol") {
          closeList();
          html += "<ol>";
          listType = "ol";
        }
        const itemText = trimmed.replace(/^\d+\.\s+/, "");
        html += `<li>${formatInline(itemText)}</li>`;
      } else {
        closeList();
        html += `<p>${formatInline(trimmed)}</p>`;
      }
    }

    closeList();
    closeBlockquote();
    if (inCode) html += "</code></pre>";
    return `<div class="markdown-view">${html}</div>`;
  }

  function bindMarkdownCheckboxes(container) {
    if (!container) return;
    container.querySelectorAll(".js-md-checkbox").forEach((cb) => {
      cb.addEventListener("change", () => {
        const li = cb.closest(".task-item");
        if (li) li.classList.toggle("checked", cb.checked);
        const checkKey = cb.getAttribute("data-check-key");
        if (checkKey) {
          const map = readMdChecksMap();
          map[checkKey] = cb.checked;
          localStorage.setItem(MD_CHECKS_KEY, JSON.stringify(map));
        }
      });
    });
  }

  const LOCAL_ARCHIVE_KEY = "cloudagentcluster_local_archived";
  const LOCAL_SKIP_KEY = "cloudagentcluster_local_skipped";
  const LOCAL_UNARCHIVE_KEY = "cloudagentcluster_local_unarchived";
  const SESSION_PASS_HASH_KEY = "cloudagentcluster_verified_hash";

  function readSlugSet(storageKey) {
    try {
      const parsed = JSON.parse(localStorage.getItem(storageKey) || "[]");
      return new Set(Array.isArray(parsed) ? parsed : []);
    } catch (_) {
      return new Set();
    }
  }

  function writeSlugSet(storageKey, setObj) {
    localStorage.setItem(storageKey, JSON.stringify(Array.from(setObj)));
  }

  function reconcileLocalArchiveOverrides(items) {
    const localArchived = readSlugSet(LOCAL_ARCHIVE_KEY);
    const localSkipped = readSlugSet(LOCAL_SKIP_KEY);
    const localUnarchived = readSlugSet(LOCAL_UNARCHIVE_KEY);
    let changed = false;
    for (const item of items) {
      const raw = (item.status || "pending_dev").toLowerCase();
      if (raw === "archived" && localArchived.has(item.slug)) {
        localArchived.delete(item.slug);
        changed = true;
      }
      if (raw === "skipped" && localSkipped.has(item.slug)) {
        localSkipped.delete(item.slug);
        changed = true;
      }
      if (raw !== "archived" && raw !== "skipped" && localUnarchived.has(item.slug)) {
        localUnarchived.delete(item.slug);
        changed = true;
      }
    }
    if (changed) {
      writeSlugSet(LOCAL_ARCHIVE_KEY, localArchived);
      writeSlugSet(LOCAL_SKIP_KEY, localSkipped);
      writeSlugSet(LOCAL_UNARCHIVE_KEY, localUnarchived);
    }
  }

  async function loadConfigAndData() {
    try {
      const resp = await fetch("data/hackathons.json?t=" + Date.now());
      if (!resp.ok) throw new Error("HTTP " + resp.status);
      const data = await resp.json();
      if (data.site_config) {
        state.config = Object.assign({}, state.config, data.site_config);
      }
      state.hackathons = Array.isArray(data.hackathons) ? data.hackathons : [];
      reconcileLocalArchiveOverrides(state.hackathons);
      const updatedEl = document.getElementById("last-updated");
      if (updatedEl) updatedEl.textContent = data.updated_at || "-";
      const repoLink = document.getElementById("nav-repo-link");
      if (repoLink) {
        repoLink.href = `https://github.com/${state.config.github_owner}/${state.config.github_repo}`;
      }
      return data;
    } catch (err) {
      console.error("Failed to load hackathons.json:", err);
      return null;
    }
  }

  function getEffectiveStatus(item) {
    const raw = (item.status || "pending_dev").toLowerCase();
    const localArchived = readSlugSet(LOCAL_ARCHIVE_KEY);
    const localSkipped = readSlugSet(LOCAL_SKIP_KEY);
    const localUnarchived = readSlugSet(LOCAL_UNARCHIVE_KEY);
    if (localSkipped.has(item.slug)) return "skipped";
    if (localArchived.has(item.slug)) return "archived";
    if ((raw === "archived" || raw === "skipped") && localUnarchived.has(item.slug)) {
      return item.repo_url || item.completed_at ? "completed" : "pending_dev";
    }
    return raw;
  }

  function getStoredPasscodeHash() {
    const ls = (localStorage.getItem(SESSION_PASS_HASH_KEY) || "").trim();
    if (ls === EXPECTED_PASSCODE_HASH) return ls;
    const ss = (sessionStorage.getItem(SESSION_PASS_HASH_KEY) || "").trim();
    if (ss === EXPECTED_PASSCODE_HASH) {
      localStorage.setItem(SESSION_PASS_HASH_KEY, ss);
      return ss;
    }
    return "";
  }

  function refreshSyncButtonBadge() {
    const btn = document.getElementById("btn-sync-settings");
    if (!btn) return;
    const hasToken = Boolean((localStorage.getItem("cloudagentcluster_gh_token") || "").trim());
    const hasPass = Boolean(getStoredPasscodeHash());
    if (hasToken && hasPass) {
      btn.textContent = "⚙ 云端直写已就绪";
      btn.classList.add("btn-success");
    } else if (hasToken || hasPass) {
      btn.textContent = "⚙ 云端同步 (未完整)";
      btn.classList.remove("btn-success");
    } else {
      btn.textContent = "⚙ 配置云端直写";
      btn.classList.remove("btn-success");
    }
  }

  function openSyncSettingsModal(hintMessage = "") {
    const modal = document.getElementById("sync-modal");
    const titleEl = document.getElementById("sync-modal-title");
    const subEl = document.getElementById("sync-modal-subtitle");
    const bodyEl = document.getElementById("sync-modal-body");
    if (!modal || !bodyEl) return;

    const currentToken = (localStorage.getItem("cloudagentcluster_gh_token") || "").trim();
    const hasPass = Boolean(getStoredPasscodeHash());

    titleEl.textContent = "云端同步设置（免跳转直接改远端 JSON）";
    subEl.textContent = "凭据仅保存在你本机浏览器的 localStorage，不会上传到任何第三方服务器";
    bodyEl.innerHTML = `
      ${hintMessage ? `<div class="notice">${escapeHtml(hintMessage)}</div>` : ""}
      <div class="form-field">
        <label for="sync-token-input">GitHub Personal Access Token (PAT) ${currentToken ? "✅ 已保存" : "· 未配置"}</label>
        <input id="sync-token-input" class="input" type="password" value="${escapeHtml(currentToken)}" placeholder="粘贴 github_pat_... 或 ghp_...（需 CloudAgentCluster 的 Issues 读写权限）" />
        <small>配置后，在看板点击「✓ 标记已完结」或「✕ 不想做」将直接通过 GitHub API 静默修改远端 hackathons.json。</small>
      </div>
      <div class="form-field">
        <label for="sync-passcode-input">管理员提交口令 ${hasPass ? "✅ 已验证缓存" : "· 未验证"}</label>
        <input id="sync-passcode-input" class="input" type="password" placeholder="${hasPass ? "已验证（如需更换可重新输入）" : "请输入管理员口令"}" />
        <small>仅保存单向 SHA-256 哈希，不保存明文；验证一次后长期有效。</small>
      </div>
      <div class="form-actions">
        <button id="btn-save-sync-settings" type="button" class="btn btn-primary btn-sm">保存并验证</button>
        <button id="btn-clear-sync-settings" type="button" class="btn btn-danger-soft btn-sm">清除本地凭据</button>
      </div>
    `;

    document.getElementById("btn-save-sync-settings")?.addEventListener("click", () => {
      const tokenVal = (document.getElementById("sync-token-input")?.value || "").trim();
      const passVal = (document.getElementById("sync-passcode-input")?.value || "").trim();
      if (passVal) {
        const digest = verifyPasscodeInput(passVal);
        if (!digest) {
          showToast("管理员口令不正确，请重新检查");
          return;
        }
        localStorage.setItem(SESSION_PASS_HASH_KEY, digest);
        sessionStorage.setItem(SESSION_PASS_HASH_KEY, digest);
      }
      if (tokenVal) {
        localStorage.setItem("cloudagentcluster_gh_token", tokenVal);
      } else {
        localStorage.removeItem("cloudagentcluster_gh_token");
      }
      refreshSyncButtonBadge();
      modal.classList.remove("open");
      showToast(tokenVal ? "已保存 GitHub Token，后续点按钮将直接改写远端 JSON" : "已更新设置");
    });

    document.getElementById("btn-clear-sync-settings")?.addEventListener("click", () => {
      localStorage.removeItem("cloudagentcluster_gh_token");
      localStorage.removeItem(SESSION_PASS_HASH_KEY);
      sessionStorage.removeItem(SESSION_PASS_HASH_KEY);
      refreshSyncButtonBadge();
      modal.classList.remove("open");
      showToast("已清除本地 Token 与口令缓存");
    });

    modal.classList.add("open");
  }

  function openManualConfirmSyncModal(slug, actionType, issueUrl, reasonText) {
    const modal = document.getElementById("sync-modal");
    const titleEl = document.getElementById("sync-modal-title");
    const subEl = document.getElementById("sync-modal-subtitle");
    const bodyEl = document.getElementById("sync-modal-body");
    if (!modal || !bodyEl) {
      window.open(issueUrl, "_blank", "noopener");
      return;
    }

    const labelMap = {
      archive: "标记为已完结 (archived)",
      skip: "标记为不想做 (skipped)",
      unarchive: "恢复关注",
    };
    titleEl.textContent = `确认同步到 GitHub：${slug}`;
    subEl.textContent = `操作：${labelMap[actionType] || actionType}`;
    bodyEl.innerHTML = `
      <div class="notice">
        <strong>注意：目前仅在当前浏览器中隐藏，远端 <code>hackathons.json</code> 尚未修改！</strong><br/>
        ${escapeHtml(reasonText || "请点击下方按钮前往 GitHub 提交一次确认（Submit new issue），GitHub Actions 会自动改掉 JSON 并关闭该 Issue，Muse 之后就不会再提醒你了。")}
      </div>
      <div class="form-actions">
        <a id="link-confirm-github-sync" href="${escapeHtml(issueUrl)}" target="_blank" rel="noopener" class="btn btn-primary btn-sm">前往 GitHub 确认并永久改写 JSON ↗</a>
        <button id="btn-goto-sync-settings" type="button" class="btn btn-sm">⚙ 配置 Token（以后免跳转直改）</button>
      </div>
    `;
    document.getElementById("link-confirm-github-sync")?.addEventListener("click", () => {
      modal.classList.remove("open");
    });
    document.getElementById("btn-goto-sync-settings")?.addEventListener("click", () => {
      openSyncSettingsModal("配置好 GitHub PAT 后，在看板点按钮即可直接修改远端 JSON，无需再手动打开 GitHub 页面。");
    });
    modal.classList.add("open");
  }

  function requestVerifiedPasscodeHash(promptText) {
    const cached = getStoredPasscodeHash();
    if (cached) return cached;
    const code = window.prompt(promptText);
    if (code === null) return null;
    const digest = verifyPasscodeInput(code);
    if (!digest) {
      showToast("口令错误：仅已完成本地隐藏，未同步云端");
      return false;
    }
    localStorage.setItem(SESSION_PASS_HASH_KEY, digest);
    sessionStorage.setItem(SESSION_PASS_HASH_KEY, digest);
    refreshSyncButtonBadge();
    return digest;
  }

  async function syncLifecycleActionToCloud(slug, actionType, options = {}) {
    const deleteCode = Boolean(options.deleteCode);
    const promptMap = {
      archive: `项目 "${slug}" 已在本浏览器立即隐藏！\n如需永久同步为「已完结归档」（跨设备生效），请输入管理员口令（点取消则仅本地隐藏）：`,
      skip: deleteCode
        ? `项目 "${slug}" 已在本浏览器标记为「不想做」并隐藏（已选择清理主仓库 projects/${slug}/ 代码）！\n如需永久同步到 GitHub 执行清理并跨设备隐藏，请输入管理员口令（点取消则仅本地隐藏）：`
        : `项目 "${slug}" 已在本浏览器标记为「不想做」并隐藏！\n如需永久同步到 GitHub（阻止自动开发并跨设备隐藏），请输入管理员口令（点取消则仅本地隐藏）：`,
      unarchive: `项目 "${slug}" 已在本浏览器恢复关注！\n如需永久同步到 GitHub 看板，请输入管理员口令（点取消则仅本地生效）：`,
    };
    const digest = requestVerifiedPasscodeHash(promptMap[actionType]);
    if (!digest) return;

    const owner = state.config.github_owner;
    const repo = state.config.github_repo;
    let payloadObj;
    let issueTitle;
    let issueDesc;
    if (actionType === "archive") {
      payloadObj = { archive_slug: slug, auth_hash: digest };
      issueTitle = `[Archive] ${slug}`;
      issueDesc = `将比赛 \`${slug}\` 标记为已完结归档 (\`archived\`)，看板默认不再展示。`;
    } else if (actionType === "skip") {
      payloadObj = { skip_slug: slug, delete_code: deleteCode, auth_hash: digest };
      issueTitle = deleteCode ? `[Skip & Clean] ${slug}` : `[Skip] ${slug}`;
      issueDesc = deleteCode
        ? `将比赛 \`${slug}\` 标记为不想做 (\`skipped\`)，并从主仓库删除 \`projects/${slug}/\` 代码目录（保留 \`hackathons.json\` 记录防止重复抓取）。`
        : `将比赛 \`${slug}\` 标记为不想做 (\`skipped\`)，看板默认隐藏且不再自动开发（保留现有代码目录）。`;
    } else {
      payloadObj = { unarchive_slug: slug, auth_hash: digest };
      issueTitle = `[Unarchive] ${slug}`;
      issueDesc = `取消归档/取消跳过比赛 \`${slug}\`，恢复在看板活跃列表展示。`;
    }
    const issueBody = `<!--TRIGGER_DEV_START-->\n${JSON.stringify(payloadObj)}\n<!--TRIGGER_DEV_END-->\n\n${issueDesc}`;
    const issueUrl = `https://github.com/${owner}/${repo}/issues/new?labels=trigger-dev&title=${encodeURIComponent(issueTitle)}&body=${encodeURIComponent(issueBody)}`;

    const savedToken = (localStorage.getItem("cloudagentcluster_gh_token") || "").trim();
    if (savedToken) {
      try {
        showToast(`正在直连 GitHub 同步 ${slug} ...`);
        const resp = await fetch(`https://api.github.com/repos/${owner}/${repo}/issues`, {
          method: "POST",
          headers: {
            "Accept": "application/vnd.github+json",
            "Authorization": `Bearer ${savedToken}`,
            "Content-Type": "application/json",
          },
          body: JSON.stringify({
            title: issueTitle,
            body: issueBody,
            labels: ["trigger-dev"],
          }),
        });
        if (!resp.ok) throw new Error("HTTP " + resp.status);
        const toastMap = {
          archive: `✅ 已同步云端归档：${slug}（约 1 分钟后 hackathons.json 与 Muse 生效）`,
          skip: deleteCode
            ? `✅ 已同步云端「不想做」并清理代码：${slug}（约 1 分钟后生效）`
            : `✅ 已同步云端「不想做」：${slug}（约 1 分钟后 hackathons.json 与 Muse 生效）`,
          unarchive: `✅ 已同步云端恢复关注：${slug}（约 1 分钟后生效）`,
        };
        showToast(toastMap[actionType]);
        return;
      } catch (err) {
        openManualConfirmSyncModal(slug, actionType, issueUrl, `GitHub API 直写失败（${err.message}），请点击下方按钮手动确认提交以改写远端 JSON。`);
        return;
      }
    }

    openManualConfirmSyncModal(
      slug,
      actionType,
      issueUrl,
      "你尚未配置 GitHub PAT Token，无法静默修改远端文件。点击下方按钮跳转到 GitHub 点 Submit 即可永久更新 JSON，或配置一次 Token 以后全自动静默直改。"
    );
  }

  function handleLifecycleAction(slug, actionType) {
    let deleteCode = false;
    if (actionType === "skip") {
      const item = state.hackathons.find((h) => h.slug === slug);
      const rawStatus = String(item?.status || "").toLowerCase();
      const hasCode = Boolean(item?.repo_url || rawStatus === "completed" || rawStatus === "in_progress" || rawStatus === "in_dev");
      if (hasCode) {
        deleteCode = window.confirm(
          `项目 "${slug}" 已有开发代码，是否同时从主仓库删除 projects/${slug}/ 目录？\n\n· 点击「确定」：标记不想做并清理主仓库代码（Git 历史可随时找回）\n· 点击「取消」：仅在看板隐藏，保留仓库代码`
        );
      }
    }

    const localArchived = readSlugSet(LOCAL_ARCHIVE_KEY);
    const localSkipped = readSlugSet(LOCAL_SKIP_KEY);
    const localUnarchived = readSlugSet(LOCAL_UNARCHIVE_KEY);
    if (actionType === "archive") {
      localArchived.add(slug);
      localSkipped.delete(slug);
      localUnarchived.delete(slug);
    } else if (actionType === "skip") {
      localSkipped.add(slug);
      localArchived.delete(slug);
      localUnarchived.delete(slug);
    } else {
      localArchived.delete(slug);
      localSkipped.delete(slug);
      localUnarchived.add(slug);
    }
    writeSlugSet(LOCAL_ARCHIVE_KEY, localArchived);
    writeSlugSet(LOCAL_SKIP_KEY, localSkipped);
    writeSlugSet(LOCAL_UNARCHIVE_KEY, localUnarchived);
    renderDashboard();
    syncLifecycleActionToCloud(slug, actionType, { deleteCode });
  }

  function renderDashboard() {
    const container = document.getElementById("cards-container");
    if (!container) return;

    const platformFilter = (document.getElementById("filter-platform")?.value || "all").toLowerCase();
    const statusFilter = (document.getElementById("filter-status")?.value || "active").toLowerCase();
    const showArchivedToggle = Boolean(document.getElementById("toggle-show-archived")?.checked);
    const searchQuery = (document.getElementById("filter-search")?.value || "").trim().toLowerCase();

    const effectiveStatuses = state.hackathons.map((h) => getEffectiveStatus(h));
    const total = state.hackathons.length;
    const pending = effectiveStatuses.filter((s) => s === "pending_dev").length;
    const progress = effectiveStatuses.filter((s) => s === "in_progress" || s === "in_dev").length;
    const completed = effectiveStatuses.filter((s) => s === "completed").length;
    const hiddenCount = effectiveStatuses.filter((s) => s === "archived" || s === "skipped").length;

    document.getElementById("stat-total").textContent = String(total);
    document.getElementById("stat-pending").textContent = String(pending);
    document.getElementById("stat-progress").textContent = String(progress);
    document.getElementById("stat-completed").textContent = String(completed);
    const statArchivedEl = document.getElementById("stat-archived");
    if (statArchivedEl) statArchivedEl.textContent = String(hiddenCount);
    const inlineArchivedEl = document.getElementById("archived-count-inline");
    if (inlineArchivedEl) inlineArchivedEl.textContent = String(hiddenCount);

    const filtered = state.hackathons.filter((item) => {
      const p = (item.platform || "other").toLowerCase();
      const s = getEffectiveStatus(item);
      if (platformFilter !== "all" && p !== platformFilter) return false;
      if (statusFilter === "active") {
        if ((s === "archived" || s === "skipped") && !showArchivedToggle) return false;
      } else if (statusFilter === "in_progress") {
        if (s !== "in_progress" && s !== "in_dev") return false;
      } else if (statusFilter !== "all" && s !== statusFilter) {
        return false;
      }
      if (searchQuery) {
        const hay = [item.title, item.slug, item.summary, ...(item.tags || [])]
          .join(" ")
          .toLowerCase();
        if (!hay.includes(searchQuery)) return false;
      }
      return true;
    });

    if (filtered.length === 0) {
      const hint = hiddenCount > 0 && !showArchivedToggle
        ? `当前没有需要关注的活跃项目（另有 ${hiddenCount} 个已完结/不想做的项目已隐藏，勾选上方「显示已完结/不想做」可随时查看）。`
        : "暂无符合筛选条件的 Hackathon 任务。";
      container.innerHTML = `<div class="empty-state" style="grid-column:1/-1;">${escapeHtml(hint)}</div>`;
      return;
    }

    const statusLabels = {
      pending_dev: "Pending Dev · 待开发",
      in_progress: "In Progress · 开发中",
      in_dev: "In Dev · 开发中",
      completed: "Completed · 代码已推 GitHub",
      archived: "Archived · 已完结归档",
      skipped: "Skipped · 不想做",
      failed: "Failed · 待重试",
    };

    container.innerHTML = filtered
      .map((item) => {
        const platform = (item.platform || "other").toLowerCase();
        const badgeClass = ["devpost", "lablab", "dorahacks"].includes(platform)
          ? `badge-${platform}`
          : "badge-other";
        const status = getEffectiveStatus(item);
        const rawStatus = (item.status || "pending_dev").toLowerCase();
        const isPendingCloudSync = status !== rawStatus;
        const isHiddenState = status === "archived" || status === "skipped";
        const tagsHtml = (item.tags || [])
          .map((t) => `<span class="tag">${escapeHtml(t)}</span>`)
          .join("");
        const repoButton = item.repo_url
          ? `<a href="${escapeHtml(item.repo_url)}" target="_blank" rel="noopener" class="btn btn-success btn-sm">查看 GitHub 代码 ↗</a>`
          : "";
        const pendingSyncBadge = isPendingCloudSync
          ? `<span class="badge status-pending_dev">待云端同步</span>`
          : "";
        const lifecycleBtns = isHiddenState
          ? `<button class="btn btn-muted btn-sm js-lifecycle" data-slug="${escapeHtml(item.slug)}" data-action="unarchive">↩ 恢复关注</button>`
          : `<button class="btn btn-muted btn-sm js-lifecycle" data-slug="${escapeHtml(item.slug)}" data-action="archive">✓ 标记已完结</button>
             <button class="btn btn-danger-soft btn-sm js-lifecycle" data-slug="${escapeHtml(item.slug)}" data-action="skip">✕ 不想做</button>`;

        return `
          <article class="card ${isHiddenState ? "card-archived" : ""}" data-slug="${escapeHtml(item.slug)}">
            <div class="card-top">
              <div class="badge-row">
                <span class="badge ${badgeClass}">${escapeHtml(platform)}</span>
                <span class="badge status-${escapeHtml(status)}">${escapeHtml(statusLabels[status] || status)}</span>
                ${pendingSyncBadge}
              </div>
              <span class="score-pill">匹配度 ${escapeHtml(item.match_score || 90)}分</span>
            </div>
            <h3 class="card-title">${escapeHtml(item.title)}</h3>
            <p class="card-summary">${escapeHtml(item.summary || "由 Muse AI 自动分析生成的参赛全栈项目规范。")}</p>
            <div class="meta-grid">
              <div>奖金：<strong>${escapeHtml(item.prize_pool || "TBD")}</strong></div>
              <div>截止：<strong>${escapeHtml((item.deadline || "TBD").slice(0, 10))}</strong></div>
              <div>Slug：<strong>${escapeHtml(item.slug)}</strong></div>
              <div>来源：<a href="${escapeHtml(item.source_url || "#")}" target="_blank" rel="noopener">原比赛页 ↗</a></div>
            </div>
            <div class="tags-list">${tagsHtml}</div>
            <div class="card-actions">
              <button class="btn btn-primary btn-sm js-open-modal" data-slug="${escapeHtml(item.slug)}" data-tab="spec">阅读 Spec & 清单</button>
              ${repoButton}
              ${lifecycleBtns}
              <button class="btn btn-warning btn-sm js-open-modal" data-slug="${escapeHtml(item.slug)}" data-tab="trigger">重跑</button>
            </div>
          </article>
        `;
      })
      .join("");

    container.querySelectorAll(".js-open-modal").forEach((btn) => {
      btn.addEventListener("click", () => {
        const slug = btn.getAttribute("data-slug");
        const tab = btn.getAttribute("data-tab") || "spec";
        openModal(slug, tab);
      });
    });

    container.querySelectorAll(".js-lifecycle").forEach((btn) => {
      btn.addEventListener("click", () => {
        const slug = btn.getAttribute("data-slug");
        const actionType = btn.getAttribute("data-action");
        handleLifecycleAction(slug, actionType);
      });
    });
  }

  async function fetchTextCached(path, cacheObj, slug) {
    if (cacheObj[slug] !== undefined) return cacheObj[slug];
    try {
      const resp = await fetch(`${path}?t=${Date.now()}`);
      if (!resp.ok) throw new Error("HTTP " + resp.status);
      const text = await resp.text();
      cacheObj[slug] = text;
      return text;
    } catch (err) {
      return `无法加载文件 (${path})：${err.message}`;
    }
  }

  async function openModal(slug, tab) {
    const item = state.hackathons.find((h) => h.slug === slug);
    if (!item) return;
    state.currentItem = item;
    state.currentTab = tab;

    document.getElementById("modal-title").textContent = item.title;
    document.getElementById("modal-subtitle").textContent = `Slug: ${item.slug} · 平台: ${item.platform} · 状态: ${item.status}`;
    document.getElementById("spec-modal").classList.add("open");
    await renderModalContent();
  }

  async function renderModalContent() {
    const item = state.currentItem;
    if (!item) return;

    document.querySelectorAll(".tab-btn").forEach((b) => b.classList.remove("active"));
    const activeTabBtn = document.getElementById(`tab-${state.currentTab}`);
    if (activeTabBtn) activeTabBtn.classList.add("active");

    const modalBody = document.getElementById("modal-body");
    const rawLink = document.getElementById("link-raw-file");
    const toggleRawBtn = document.getElementById("btn-toggle-raw");

    if (state.currentTab === "trigger") {
      rawLink.style.display = "none";
      toggleRawBtn.style.display = "none";
      const owner = state.config.github_owner;
      const repo = state.config.github_repo;
      const localCmd = `python scripts/sync_and_queue.py get --slug ${item.slug}`;
      const devCmd = `python scripts/ingest_spec.py --reset-slug ${item.slug}`;

      modalBody.innerHTML = `
        <div class="notice">
          <strong>双模式触发说明：</strong> 当你点击云端重置后，状态会变回 <code>pending_dev</code>，下次 Antigravity 每日定时任务（10:00 / 20:00）启动时会自动拉取并开发；如果你当前就在电脑旁，可以直接复制下方命令让本地 Antigravity 立即开发。
        </div>
        <div class="card" style="margin-bottom:14px;">
          <h4>方式 1：通过 GitHub Actions 云端重置并重新排队（需管理员口令）</h4>
          <p class="card-summary">验证口令后打开预填充的 GitHub Issue 页面并提交，GitHub Actions 将自动把状态重置为 <code>pending_dev</code>。</p>
          <div><button id="btn-trigger-cloud" type="button" class="btn btn-primary btn-sm">前往 GitHub 触发云端重新排队 ↗</button></div>
        </div>
        <div class="card">
          <h4>方式 2：本地命令行读取 / 重置</h4>
          <p class="card-summary">读取网站 Spec 与 Plan 的命令行：</p>
          <pre class="raw-pre">${escapeHtml(localCmd)}</pre>
          <p class="card-summary">本地重置为 pending_dev 队列：</p>
          <pre class="raw-pre">${escapeHtml(devCmd)}</pre>
          <div><button id="btn-copy-trigger-cmd" class="btn btn-sm">复制本地开发指令</button></div>
        </div>
      `;
      document.getElementById("btn-trigger-cloud")?.addEventListener("click", () => {
        const code = window.prompt("请输入管理员提交口令以生成云端重新排队指令：");
        if (code === null) return;
        const digest = verifyPasscodeInput(code);
        if (!digest) {
          showToast("口令错误：未授权操作");
          return;
        }
        const triggerBody = encodeURIComponent(
          `<!--TRIGGER_DEV_START-->\n${JSON.stringify({ reset_slug: item.slug, auth_hash: digest })}\n<!--TRIGGER_DEV_END-->\n\n请重置比赛 \`${item.slug}\` 为 \`pending_dev\` 状态以重新执行 Antigravity 自动开发。`
        );
        const issueUrl = `https://github.com/${owner}/${repo}/issues/new?labels=trigger-dev&title=${encodeURIComponent("[Trigger Dev] " + item.slug)}&body=${triggerBody}`;
        window.open(issueUrl, "_blank", "noopener");
      });
      document.getElementById("btn-copy-trigger-cmd")?.addEventListener("click", () => {
        navigator.clipboard?.writeText(localCmd);
        showToast("已复制本地读取指令");
      });
      return;
    }

    if (state.currentTab === "submission") {
      const subPath = item.submission_path || `data/specs/${item.slug}/submission.md`;
      rawLink.href = subPath;
      const runCmd = `python scripts/run_project.py start ${item.slug}`;
      const testCmd = `python scripts/run_project.py test ${item.slug}`;
      const headerHtml = `
        <div class="notice" style="margin-bottom:14px;">
          <strong>本地一键启动与验证（方便录屏/截图/部署前自检）：</strong>
          <pre class="raw-pre" style="margin-top:8px;">${escapeHtml(runCmd)}\n${escapeHtml(testCmd)}</pre>
        </div>
      `;
      if (!item.submission_path) {
        rawLink.style.display = "none";
        toggleRawBtn.style.display = "none";
        modalBody.innerHTML =
          headerHtml +
          `<div class="empty-state">当前比赛尚未录入 <code>submission.md</code> 参赛提交清单。<br/>你可以让 Muse AI 补充或前往原比赛页面核对提交要求：<a href="${escapeHtml(item.source_url || "#")}" target="_blank" rel="noopener">查看比赛规则 ↗</a></div>`;
        return;
      }
      rawLink.style.display = "inline-flex";
      toggleRawBtn.style.display = "inline-flex";
      modalBody.innerHTML = headerHtml + `<p class="card-summary">正在读取 ${escapeHtml(subPath)} ...</p>`;
      const content = await fetchTextCached(subPath, state.submissionCache, item.slug);
      modalBody.innerHTML =
        headerHtml +
        (state.showRaw
          ? `<pre class="raw-pre">${escapeHtml(content)}</pre>`
          : renderMarkdown(content, `${item.slug}:submission`));
      if (!state.showRaw) bindMarkdownCheckboxes(modalBody);
      return;
    }

    rawLink.style.display = "inline-flex";
    toggleRawBtn.style.display = "inline-flex";
    const filePath = state.currentTab === "spec" ? item.spec_path : item.plan_path;
    const cacheObj = state.currentTab === "spec" ? state.specCache : state.planCache;
    rawLink.href = filePath;

    modalBody.innerHTML = `<p class="card-summary">正在读取 ${escapeHtml(filePath)} ...</p>`;
    const content = await fetchTextCached(filePath, cacheObj, item.slug);
    modalBody.innerHTML = state.showRaw
      ? `<pre class="raw-pre">${escapeHtml(content)}</pre>`
      : renderMarkdown(content, `${item.slug}:${state.currentTab}`);
    if (!state.showRaw) bindMarkdownCheckboxes(modalBody);
  }

  function initDashboardPage() {
    if (!document.getElementById("cards-container")) return;

    refreshSyncButtonBadge();
    loadConfigAndData().then(() => renderDashboard());

    document.getElementById("btn-sync-settings")?.addEventListener("click", () => {
      openSyncSettingsModal();
    });
    document.getElementById("btn-close-sync-modal")?.addEventListener("click", () => {
      document.getElementById("sync-modal").classList.remove("open");
    });
    document.getElementById("sync-modal")?.addEventListener("click", (e) => {
      if (e.target.id === "sync-modal") {
        document.getElementById("sync-modal").classList.remove("open");
      }
    });

    document.getElementById("btn-refresh")?.addEventListener("click", () => {
      loadConfigAndData().then(() => {
        renderDashboard();
        showToast("已刷新 Hackathon 队列数据");
      });
    });

    ["filter-platform", "filter-status", "toggle-show-archived"].forEach((id) => {
      document.getElementById(id)?.addEventListener("change", renderDashboard);
    });
    document.getElementById("filter-search")?.addEventListener("input", renderDashboard);

    document.getElementById("btn-close-modal")?.addEventListener("click", () => {
      document.getElementById("spec-modal").classList.remove("open");
    });
    document.getElementById("spec-modal")?.addEventListener("click", (e) => {
      if (e.target.id === "spec-modal") {
        document.getElementById("spec-modal").classList.remove("open");
      }
    });

    ["spec", "plan", "submission", "trigger"].forEach((tab) => {
      document.getElementById(`tab-${tab}`)?.addEventListener("click", () => {
        state.currentTab = tab;
        renderModalContent();
      });
    });

    document.getElementById("btn-toggle-raw")?.addEventListener("click", () => {
      state.showRaw = !state.showRaw;
      renderModalContent();
    });
  }

  function collectFormPayload() {
    const passcode = (document.getElementById("submit-passcode")?.value || "").trim();
    const auth_hash = passcode ? sha256Hex(passcode) : getStoredPasscodeHash();
    const title = document.getElementById("hackathon-title").value.trim();
    const rawSlug = document.getElementById("hackathon-slug").value.trim();
    const slug = rawSlug ? slugify(rawSlug) : slugify(title);
    const platform = document.getElementById("hackathon-platform").value.trim() || "devpost";
    const source_url = document.getElementById("hackathon-url").value.trim();
    const deadline = document.getElementById("hackathon-deadline").value.trim() || "TBD";
    const prize_pool = document.getElementById("hackathon-prize").value.trim() || "TBD";
    const match_score = parseInt(document.getElementById("hackathon-score").value || "90", 10) || 90;
    const tagsRaw = document.getElementById("hackathon-tags").value.trim();
    const tags = tagsRaw
      ? tagsRaw.split(",").map((s) => s.trim()).filter(Boolean)
      : ["AI Agent", "Full-Stack"];
    const summary = document.getElementById("hackathon-summary").value.trim();
    const spec_content = document.getElementById("spec-content").value.trim();
    const plan_content = document.getElementById("plan-content").value.trim();
    const submission_content = (document.getElementById("submission-content")?.value || "").trim();
    const submission_only = Boolean(document.getElementById("submission-only-mode")?.checked);

    return {
      passcode,
      auth_hash,
      submitted_by: state.config.github_owner || "Lightofwang",
      slug,
      title,
      platform,
      source_url,
      deadline,
      prize_pool,
      match_score,
      tags,
      summary,
      project_type: "fullstack-web",
      spec_content,
      plan_content,
      submission_content,
      submission_only,
    };
  }

  function buildIssueMarkdown(payload) {
    const meta = {
      slug: payload.slug,
      title: payload.title,
      platform: payload.platform,
      source_url: payload.source_url,
      deadline: payload.deadline,
      prize_pool: payload.prize_pool,
      match_score: payload.match_score,
      tags: payload.tags,
      summary: payload.summary,
      project_type: payload.project_type,
      submission_only: payload.submission_only,
      submitted_by: payload.submitted_by,
      auth_hash: payload.auth_hash,
    };

    const blocks = [
      "<!--HACKATHON_META_START-->",
      "```json",
      JSON.stringify(meta, null, 2),
      "```",
      "<!--HACKATHON_META_END-->",
      "",
      "## Spec 设计文档",
      "<!--SPEC_START-->",
      payload.spec_content,
      "<!--SPEC_END-->",
      "",
      "## Plan 实施计划",
      "<!--PLAN_START-->",
      payload.plan_content,
      "<!--PLAN_END-->",
    ];

    if (payload.submission_content) {
      blocks.push(
        "",
        "## 后续参赛提交清单",
        "<!--SUBMISSION_START-->",
        payload.submission_content,
        "<!--SUBMISSION_END-->"
      );
    }

    return blocks.join("\n");
  }

  function validatePayload(payload) {
    const passcodeOk = payload.passcode
      ? Boolean(verifyPasscodeInput(payload.passcode))
      : payload.auth_hash === EXPECTED_PASSCODE_HASH;
    if (!passcodeOk) {
      showToast("未授权：提交口令不正确，已阻止生成提交载荷");
      return false;
    }
    if (payload.submission_only) {
      if (!payload.slug && !payload.title) {
        showToast("仅更新提交清单模式需要填写比赛 Slug 或标题");
        return false;
      }
      if (!payload.submission_content) {
        showToast("请填写后续参赛提交清单内容");
        return false;
      }
      return true;
    }
    if (!payload.title || !payload.spec_content || !payload.plan_content) {
      showToast("请至少填写：比赛名称、Spec 设计文档和 Plan 实施计划");
      return false;
    }
    return true;
  }

  function initSubmitPage() {
    const form = document.getElementById("spec-submit-form");
    if (!form) return;

    loadConfigAndData();

    const params = new URLSearchParams(window.location.search);
    const keyParam = (params.get("key") || "").trim();
    const passcodeInput = document.getElementById("submit-passcode");
    if (passcodeInput && keyParam) {
      passcodeInput.value = keyParam;
    }

    const tokenInput = document.getElementById("github-token");
    const savedToken = localStorage.getItem("cloudagentcluster_gh_token");
    if (tokenInput && savedToken) tokenInput.value = savedToken;
    tokenInput?.addEventListener("change", () => {
      localStorage.setItem("cloudagentcluster_gh_token", tokenInput.value.trim());
    });

    document.getElementById("hackathon-title")?.addEventListener("input", (e) => {
      const slugInput = document.getElementById("hackathon-slug");
      if (slugInput && !slugInput.dataset.touched) {
        slugInput.value = slugify(e.target.value);
      }
    });
    document.getElementById("hackathon-slug")?.addEventListener("input", (e) => {
      e.target.dataset.touched = "1";
    });

    document.getElementById("btn-fill-sample")?.addEventListener("click", () => {
      document.getElementById("hackathon-title").value = "Lablab.ai Multi-Agent Workflow Hackathon";
      document.getElementById("hackathon-slug").value = "lablab-multi-agent-workflow";
      document.getElementById("hackathon-platform").value = "lablab";
      document.getElementById("hackathon-url").value = "https://lablab.ai/event";
      document.getElementById("hackathon-deadline").value = "2026-12-28T23:59:00Z";
      document.getElementById("hackathon-prize").value = "$30,000";
      document.getElementById("hackathon-score").value = "93";
      document.getElementById("hackathon-tags").value = "Multi-Agent, Full-Stack, Automation";
      document.getElementById("hackathon-summary").value = "可视化多 Agent 任务编排与执行监控全栈控制台。";
      document.getElementById("spec-content").value =
        "# Spec: Multi-Agent Workflow Console\n\n## 1. 目标\n构建支持节点任务编排与执行日志回放的 Web 控制台。\n\n## 2. 接口\n- GET /api/workflows\n- POST /api/workflows/run";
      document.getElementById("plan-content").value =
        "# Plan: Multi-Agent Workflow Console\n\n## Phase 1: Python 后端 API\n实现工作流注册与模拟执行引擎。\n\n## Phase 2: 前端可视化看板\n提供流程图列表和运行状态面板。";
      const subBox = document.getElementById("submission-content");
      if (subBox) {
        subBox.value =
          "# 参赛提交清单 (Submission Checklist)\n\n## 1. 交付动作清单\n- [ ] 录制 2-3 分钟 Demo 演示视频（上传 YouTube/Loom 并设公开可见）\n- [ ] 部署公网可访问演示链接（如 Render / Railway / Cloudflare Tunnel）\n- [ ] 在比赛平台提交项目介绍与 GitHub 仓库链接\n\n## 2. 路演视频脚本要点\n1. 0:00-0:30 痛点与背景\n2. 0:30-2:00 实操演示核心工作流\n3. 2:00-2:30 架构亮点总结";
      }
      showToast("已填充示例 Spec、Plan & 提交清单模板");
    });

    document.getElementById("btn-submit-issue")?.addEventListener("click", () => {
      const payload = collectFormPayload();
      if (!validatePayload(payload)) return;

      const md = buildIssueMarkdown(payload);
      document.getElementById("payload-preview").textContent = md;
      document.getElementById("payload-preview-box").style.display = "block";

      const owner = state.config.github_owner;
      const repo = state.config.github_repo;
      const issueTitle = `[Hackathon Spec] ${payload.title}`;
      const url = `https://github.com/${owner}/${repo}/issues/new?labels=hackathon-spec&title=${encodeURIComponent(issueTitle)}&body=${encodeURIComponent(md)}`;
      window.open(url, "_blank", "noopener");
      showToast("已打开 GitHub Issue 页面，点击 Submit new issue 即可自动入库");
    });

    document.getElementById("btn-submit-api")?.addEventListener("click", async () => {
      const payload = collectFormPayload();
      if (!validatePayload(payload)) return;
      const token = (document.getElementById("github-token")?.value || "").trim();
      if (!token) {
        showToast("未填写 GitHub Token，请使用左侧免 Token 跳转提交按钮");
        return;
      }

      const md = buildIssueMarkdown(payload);
      const owner = state.config.github_owner;
      const repo = state.config.github_repo;
      try {
        const resp = await fetch(`https://api.github.com/repos/${owner}/${repo}/issues`, {
          method: "POST",
          headers: {
            "Accept": "application/vnd.github+json",
            "Authorization": `Bearer ${token}`,
            "Content-Type": "application/json",
          },
          body: JSON.stringify({
            title: `[Hackathon Spec] ${payload.title}`,
            body: md,
            labels: ["hackathon-spec"],
          }),
        });
        if (!resp.ok) {
          const errText = await resp.text();
          throw new Error(`HTTP ${resp.status}: ${errText}`);
        }
        const data = await resp.json();
        showToast(`提交成功！Issue #${data.number} 已创建，GitHub Actions 正在入库`);
      } catch (err) {
        showToast("API 提交失败：" + err.message);
      }
    });

    document.getElementById("btn-download-json")?.addEventListener("click", () => {
      const payload = collectFormPayload();
      if (!validatePayload(payload)) return;
      const exportPayload = Object.assign({}, payload);
      delete exportPayload.passcode;
      const blob = new Blob([JSON.stringify(exportPayload, null, 2)], { type: "application/json;charset=utf-8" });
      const a = document.createElement("a");
      a.href = URL.createObjectURL(blob);
      a.download = `${payload.slug}.json`;
      a.click();
      URL.revokeObjectURL(a.href);
      showToast(`已导出 ${payload.slug}.json`);
    });

    document.getElementById("btn-copy-markdown")?.addEventListener("click", () => {
      const payload = collectFormPayload();
      if (!validatePayload(payload)) return;
      const md = buildIssueMarkdown(payload);
      document.getElementById("payload-preview").textContent = md;
      document.getElementById("payload-preview-box").style.display = "block";
      navigator.clipboard?.writeText(md);
      showToast("已复制结构化 Markdown 到剪贴板");
    });
  }

  function initAuthGate(onUnlocked) {
    const gate = document.getElementById("auth-gate");
    const form = document.getElementById("auth-gate-form");
    const input = document.getElementById("auth-gate-input");
    const errEl = document.getElementById("auth-gate-error");

    const unlockApp = (rawPasscode) => {
      document.body.classList.remove("is-locked");
      if (errEl) errEl.textContent = "";
      if (input) input.value = "";
      const submitPassInput = document.getElementById("submit-passcode");
      if (submitPassInput && rawPasscode && !submitPassInput.value) {
        submitPassInput.value = rawPasscode;
      }
      onUnlocked();
    };

    const lockBtn = document.getElementById("btn-lock-site");
    lockBtn?.addEventListener("click", () => {
      localStorage.removeItem(SESSION_PASS_HASH_KEY);
      sessionStorage.removeItem(SESSION_PASS_HASH_KEY);
      refreshSyncButtonBadge();
      document.getElementById("spec-modal")?.classList.remove("open");
      document.getElementById("sync-modal")?.classList.remove("open");
      document.body.classList.add("is-locked");
      if (errEl) errEl.textContent = "";
      if (input) {
        input.value = "";
        input.focus();
      }
    });

    if (!gate || !form || !input) {
      onUnlocked();
      return;
    }

    const params = new URLSearchParams(window.location.search);
    const keyParam = (params.get("key") || "").trim();
    if (keyParam) {
      const digest = verifyPasscodeInput(keyParam);
      if (digest) {
        localStorage.setItem(SESSION_PASS_HASH_KEY, digest);
        sessionStorage.setItem(SESSION_PASS_HASH_KEY, digest);
        unlockApp(keyParam);
        return;
      }
      if (errEl) errEl.textContent = "URL 中的访问口令不正确，请重新输入管理员密码。";
    } else if (getStoredPasscodeHash()) {
      unlockApp("");
      return;
    }

    input.focus();
    form.addEventListener("submit", (e) => {
      e.preventDefault();
      const raw = input.value.trim();
      const digest = verifyPasscodeInput(raw);
      if (!digest) {
        if (errEl) errEl.textContent = "密码错误，请重试。";
        input.value = "";
        input.focus();
        return;
      }
      localStorage.setItem(SESSION_PASS_HASH_KEY, digest);
      sessionStorage.setItem(SESSION_PASS_HASH_KEY, digest);
      unlockApp(raw);
    });
  }

  document.addEventListener("DOMContentLoaded", () => {
    let appInitialized = false;
    initAuthGate(() => {
      if (!appInitialized) {
        appInitialized = true;
        initDashboardPage();
        initSubmitPage();
      } else {
        refreshSyncButtonBadge();
        if (document.getElementById("cards-container")) {
          loadConfigAndData().then(() => renderDashboard());
        }
      }
    });
  });
})();
