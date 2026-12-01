"use strict";

const STATUS_TRANSITIONS = {
  queued: ["failed"],
  claimed: ["in_progress", "failed"],
  in_progress: ["review", "failed"],
  review: ["done", "failed"],
  done: [],
  failed: [],
};

const PIPELINE_COLUMNS = [
  { status: "queued", label: "Queued" },
  { status: "claimed", label: "Claimed" },
  { status: "in_progress", label: "In Progress" },
  { status: "review", label: "Review" },
  { status: "done", label: "Done" },
  { status: "failed", label: "Failed" },
];

const state = {
  activeView: "overview",
  seats: [],
  workItems: [],
  stages: [],
  events: [],
  deliverables: [],
  selectedWorkItemId: null,
};

function badgeClassForStatus(status) {
  switch (status) {
    case "done":
    case "passed":
    case "ok":
    case "verified":
      return "badge-green";
    case "working":
    case "claimed":
    case "in_progress":
    case "review":
    case "running":
      return "badge-blue";
    case "failed":
    case "blocked":
      return "badge-red";
    case "idle":
    case "queued":
    case "pending":
    default:
      return "badge-gray";
  }
}

function escapeHtml(value) {
  if (value === null || value === undefined) return "";
  return String(value)
    .replaceAll("&", "&amp;")
    .replaceAll("<", "&lt;")
    .replaceAll(">", "&gt;")
    .replaceAll('"', "&quot;")
    .replaceAll("'", "&#39;");
}

function makeBadge(label, statusKey) {
  return `<span class="badge ${badgeClassForStatus(statusKey || label)}">${escapeHtml(label)}</span>`;
}

async function apiFetch(url, options = {}) {
  const res = await fetch(url, {
    headers: { "Content-Type": "application/json", ...(options.headers || {}) },
    ...options,
  });
  let payload = null;
  try {
    payload = await res.json();
  } catch {
    payload = null;
  }
  if (!res.ok) {
    const msg = payload && payload.detail ? payload.detail : `HTTP ${res.status}`;
    throw new Error(msg);
  }
  return payload;
}

function showGlobalError(message) {
  const banner = document.getElementById("global-error");
  const text = document.getElementById("global-error-text");
  text.textContent = message;
  banner.classList.remove("hidden");
}

function hideGlobalError() {
  document.getElementById("global-error").classList.add("hidden");
}

async function refreshHealth() {
  const pill = document.getElementById("health-pill");
  try {
    const data = await apiFetch("/api/health");
    pill.textContent = `${data.status.toUpperCase()} v${data.version}`;
    pill.className = "badge badge-green";
  } catch {
    pill.textContent = "OFFLINE";
    pill.className = "badge badge-red";
  }
}

async function refreshAll() {
  hideGlobalError();
  try {
    const seatFilter = document.getElementById("filter-event-seat").value;
    const typeFilter = document.getElementById("filter-event-type").value;
    const assigneeFilter = document.getElementById("filter-pipeline-assignee").value;

    const eventParams = new URLSearchParams();
    if (seatFilter) eventParams.set("seat_id", seatFilter);
    if (typeFilter) eventParams.set("event_type", typeFilter);

    const wiParams = new URLSearchParams();
    if (assigneeFilter) wiParams.set("assignee", assigneeFilter);

    const [seatsData, workItemsData, stagesData, eventsData, deliverablesData] = await Promise.all([
      apiFetch("/api/seats"),
      apiFetch(`/api/work-items${wiParams.toString() ? `?${wiParams}` : ""}`),
      apiFetch("/api/stages"),
      apiFetch(`/api/events${eventParams.toString() ? `?${eventParams}` : ""}`),
      apiFetch("/api/deliverables"),
    ]);

    state.seats = seatsData.seats || [];
    state.workItems = workItemsData.work_items || [];
    state.stages = stagesData.stages || [];
    state.events = eventsData.events || [];
    state.deliverables = deliverablesData.deliverables || [];

    await refreshHealth();
    renderAll();

    if (state.selectedWorkItemId) {
      const stillExists = state.workItems.find((w) => w.work_item_id === state.selectedWorkItemId);
      if (stillExists) {
        renderWorkItemDrawer(stillExists);
      }
    }
  } catch (err) {
    showGlobalError(`Failed to sync cockpit data: ${err.message}`);
  }
}

function renderAll() {
  renderOverview();
  renderPipeline();
  renderStages();
  renderDeliverables();
}

function renderOverview() {
  const totalSeats = state.seats.length;
  const workingSeats = state.seats.filter((s) => s.status === "working").length;
  const totalItems = state.workItems.length;
  const doneItems = state.workItems.filter((w) => w.status === "done").length;
  const completionPct = totalItems > 0 ? Math.round((doneItems / totalItems) * 100) : 0;

  const totalStages = state.stages.length;
  const passedStages = state.stages.filter((s) => s.status === "passed").length;
  const pendingDeliverables = state.deliverables.filter((d) => !d.verified).length;

  document.getElementById("overview-stats").innerHTML = `
    <div class="stat-card">
      <div class="stat-label">Total Seats</div>
      <div class="stat-value">${totalSeats}</div>
      <div class="stat-meta">${workingSeats} working now</div>
    </div>
    <div class="stat-card">
      <div class="stat-label">Work Completion</div>
      <div class="stat-value">${completionPct}%</div>
      <div class="stat-meta">${doneItems} of ${totalItems} items done</div>
    </div>
    <div class="stat-card">
      <div class="stat-label">Stages Passed</div>
      <div class="stat-value">${passedStages} / ${totalStages}</div>
      <div class="stat-meta">${state.stages.filter((s) => s.status === "failed").length} failing</div>
    </div>
    <div class="stat-card">
      <div class="stat-label">Pending Deliverables</div>
      <div class="stat-value">${pendingDeliverables}</div>
      <div class="stat-meta">${state.deliverables.length - pendingDeliverables} of ${state.deliverables.length} verified</div>
    </div>
  `;

  const seatsList = document.getElementById("seats-list");
  if (!state.seats.length) {
    seatsList.innerHTML = `<div class="empty-state">No seats registered.</div>`;
  } else {
    seatsList.innerHTML = state.seats
      .map(
        (seat) => `
      <article class="seat-card">
        <div class="seat-card-top">
          <div>
            <span class="seat-name">${escapeHtml(seat.display_name)}</span>
            <span class="mono-tag">(${escapeHtml(seat.seat_id)})</span>
          </div>
          ${makeBadge(seat.status, seat.status)}
        </div>
        <p class="seat-excerpt">${escapeHtml(seat.mandate_excerpt)}</p>
        <div class="seat-footer">
          <code>${escapeHtml(seat.mandate_path)}</code>
          <button class="btn btn-secondary btn-sm view-mandate-btn" data-seat-id="${escapeHtml(seat.seat_id)}" type="button">
            View Mandate (Read-Only)
          </button>
        </div>
      </article>
    `
      )
      .join("");

    seatsList.querySelectorAll(".view-mandate-btn").forEach((btn) => {
      btn.addEventListener("click", () => openMandateModal(btn.dataset.seatId));
    });
  }

  const eventsList = document.getElementById("events-list");
  if (!state.events.length) {
    eventsList.innerHTML = `<div class="empty-state">No events match the current filter.</div>`;
  } else {
    eventsList.innerHTML = state.events
      .map(
        (evt) => `
      <div class="event-item">
        <div class="event-meta">
          ${makeBadge(evt.event_type, evt.event_type === "test_result" ? "running" : evt.event_type === "delivery" ? "done" : "working")}
          <span class="badge badge-gray">${escapeHtml(evt.seat_id)}</span>
          ${
            evt.work_item_id
              ? `<button class="link-btn open-item-from-event" data-item-id="${escapeHtml(evt.work_item_id)}" type="button">${escapeHtml(evt.work_item_id)}</button>`
              : ""
          }
          <span class="event-time">${escapeHtml(evt.created_at)}</span>
        </div>
        <p class="event-msg">${escapeHtml(evt.message)}</p>
      </div>
    `
      )
      .join("");

    eventsList.querySelectorAll(".open-item-from-event").forEach((btn) => {
      btn.addEventListener("click", () => openWorkItemDrawerById(btn.dataset.itemId));
    });
  }
}

function renderPipeline() {
  const board = document.getElementById("kanban-board");
  board.innerHTML = PIPELINE_COLUMNS.map((col) => {
    const colItems = state.workItems.filter((w) => w.status === col.status);
    const cardsHtml = colItems.length
      ? colItems
          .map(
            (item) => `
          <button class="work-card" data-item-id="${escapeHtml(item.work_item_id)}" type="button">
            <div class="work-card-top">
              <span class="mono-tag">${escapeHtml(item.work_item_id)}</span>
              ${makeBadge(item.stage_id, col.status)}
            </div>
            <div class="work-card-title">${escapeHtml(item.title)}</div>
            <div class="work-card-foot">
              <span>${item.assignee ? `Seat: ${escapeHtml(item.assignee)}` : "Unassigned"}</span>
              <span>${item.handoff_notes.length} note${item.handoff_notes.length === 1 ? "" : "s"}</span>
            </div>
          </button>
        `
          )
          .join("")
      : `<div class="empty-state">No work items in ${escapeHtml(col.label)}.</div>`;

    return `
      <div class="kanban-col">
        <div class="kanban-col-header">
          <span class="kanban-col-title">${escapeHtml(col.label)}</span>
          ${makeBadge(String(colItems.length), col.status)}
        </div>
        <div class="kanban-cards">${cardsHtml}</div>
      </div>
    `;
  }).join("");

  board.querySelectorAll(".work-card").forEach((card) => {
    card.addEventListener("click", () => openWorkItemDrawerById(card.dataset.itemId));
  });
}

function renderStages() {
  const tbody = document.getElementById("stages-tbody");
  if (!state.stages.length) {
    tbody.innerHTML = `<tr><td colspan="6"><div class="empty-state">No stages configured.</div></td></tr>`;
    return;
  }

  tbody.innerHTML = state.stages
    .map(
      (stage) => `
    <tr class="${stage.tests_failed > 0 ? "row-failed" : ""}">
      <td>
        <strong>${escapeHtml(stage.title)}</strong><br />
        <span class="mono-tag">${escapeHtml(stage.stage_id)}</span>
      </td>
      <td class="mono-tag">${stage.tests_total}</td>
      <td class="mono-tag">${stage.tests_passed}</td>
      <td class="mono-tag">${stage.tests_failed}</td>
      <td>${makeBadge(stage.status, stage.status)}</td>
      <td>
        <button class="btn btn-secondary btn-sm report-stage-btn" data-stage-id="${escapeHtml(stage.stage_id)}" type="button">
          Report Results
        </button>
      </td>
    </tr>
  `
    )
    .join("");

  tbody.querySelectorAll(".report-stage-btn").forEach((btn) => {
    btn.addEventListener("click", () => openStageResultModal(btn.dataset.stageId));
  });
}

function renderDeliverables() {
  const banner = document.getElementById("deliverables-banner");
  const list = document.getElementById("deliverables-list");

  if (!state.deliverables.length) {
    banner.classList.add("hidden");
    list.innerHTML = `<div class="empty-state">No deliverables defined.</div>`;
    return;
  }

  const missingCount = state.deliverables.filter((d) => !d.verified).length;
  banner.classList.remove("hidden", "alert-success", "alert-warning");
  if (missingCount === 0) {
    banner.classList.add("alert-success");
    banner.innerHTML = `<span><strong>Ready to Submit (可提交):</strong> All ${state.deliverables.length} deliverables are verified.</span>`;
  } else {
    banner.classList.add("alert-warning");
    banner.innerHTML = `<span><strong>Missing Verification:</strong> ${missingCount} deliverable(s) still require value check &amp; verification before submission.</span>`;
  }

  list.innerHTML = state.deliverables
    .map(
      (item) => `
    <div class="deliverable-row" data-key="${escapeHtml(item.key)}">
      <div class="deliverable-info">
        <strong>${escapeHtml(item.label)}</strong>
        <span>${escapeHtml(item.key)}</span>
      </div>
      <input
        type="text"
        class="deliverable-value-input"
        value="${escapeHtml(item.value || "")}"
        placeholder="Enter value or filename..."
        aria-label="${escapeHtml(item.label)} value"
      />
      <label class="checkbox-label">
        <input type="checkbox" class="deliverable-verified-input" ${item.verified ? "checked" : ""} />
        ${item.verified ? makeBadge("verified", "verified") : makeBadge("pending", "pending")}
      </label>
      <button class="btn btn-primary btn-sm save-deliverable-btn" type="button">Save</button>
    </div>
  `
    )
    .join("");

  list.querySelectorAll(".deliverable-row").forEach((row) => {
    const key = row.dataset.key;
    const valInput = row.querySelector(".deliverable-value-input");
    const chkInput = row.querySelector(".deliverable-verified-input");
    const saveBtn = row.querySelector(".save-deliverable-btn");

    saveBtn.addEventListener("click", async () => {
      saveBtn.disabled = true;
      try {
        await apiFetch(`/api/deliverables/${encodeURIComponent(key)}`, {
          method: "PUT",
          body: JSON.stringify({
            value: valInput.value.trim() || null,
            verified: chkInput.checked,
          }),
        });
        await refreshAll();
      } catch (err) {
        showGlobalError(`Failed to update deliverable '${key}': ${err.message}`);
      } finally {
        saveBtn.disabled = false;
      }
    });
  });
}

function openWorkItemDrawerById(workItemId) {
  const item = state.workItems.find((w) => w.work_item_id === workItemId);
  if (!item) {
    showGlobalError(`Work item '${workItemId}' is not in the current list (clear filters to view).`);
    return;
  }
  state.selectedWorkItemId = workItemId;
  renderWorkItemDrawer(item);
  document.getElementById("drawer-backdrop").classList.remove("hidden");
  document.getElementById("work-item-drawer").classList.remove("hidden");
}

function closeWorkItemDrawer() {
  state.selectedWorkItemId = null;
  document.getElementById("drawer-backdrop").classList.add("hidden");
  document.getElementById("work-item-drawer").classList.add("hidden");
  document.getElementById("drawer-error").classList.add("hidden");
}

function showDrawerError(message) {
  const el = document.getElementById("drawer-error");
  el.textContent = message;
  el.classList.remove("hidden");
}

function renderWorkItemDrawer(item) {
  document.getElementById("drawer-id").textContent = item.work_item_id;
  document.getElementById("drawer-title").textContent = item.title;
  document.getElementById("drawer-error").classList.add("hidden");

  const nextStatuses = STATUS_TRANSITIONS[item.status] || [];
  const notesHtml = item.handoff_notes.length
    ? `<ul class="notes-list">${item.handoff_notes.map((n) => `<li>${escapeHtml(n)}</li>`).join("")}</ul>`
    : `<div class="empty-state">No handoff notes recorded yet.</div>`;

  const claimSection =
    item.status === "queued"
      ? `
      <div class="detail-section">
        <h4>Claim Work Item</h4>
        <div class="form-group">
          <label for="claim-seat-select">Assign Seat</label>
          <select id="claim-seat-select">
            ${state.seats.map((s) => `<option value="${escapeHtml(s.seat_id)}">${escapeHtml(s.display_name)} (${escapeHtml(s.seat_id)})</option>`).join("")}
          </select>
        </div>
        <div style="margin-top: 10px;">
          <button id="drawer-claim-btn" class="btn btn-primary" type="button">Claim Work Item</button>
        </div>
      </div>
    `
      : "";

  const transitionSection = nextStatuses.length
    ? `
      <div class="detail-section">
        <h4>Transition Status</h4>
        <div class="form-group">
          <label for="transition-status-select">Next Status</label>
          <select id="transition-status-select">
            ${nextStatuses.map((st) => `<option value="${escapeHtml(st)}">${escapeHtml(st)}</option>`).join("")}
          </select>
        </div>
        <div class="form-group" style="margin-top: 10px;">
          <label for="transition-note-input">Handoff Note</label>
          <textarea id="transition-note-input" rows="3" placeholder="Summarize changes, verification results, or blocker..."></textarea>
        </div>
        <div style="margin-top: 10px;">
          <button id="drawer-transition-btn" class="btn btn-primary" type="button">Execute Transition</button>
        </div>
      </div>
    `
    : `
      <div class="detail-section">
        <h4>Terminal Status</h4>
        <p style="margin:0;color:var(--text-secondary);">
          This work item is in terminal status <strong>${escapeHtml(item.status)}</strong> and cannot transition further.
        </p>
      </div>
    `;

  document.getElementById("drawer-body").innerHTML = `
    <div class="detail-section">
      <h4>Metadata</h4>
      <div style="display:flex;gap:8px;flex-wrap:wrap;margin-bottom:8px;">
        ${makeBadge(item.status, item.status)}
        <span class="badge badge-gray">${escapeHtml(item.stage_id)}</span>
        <span class="badge badge-gray">${item.assignee ? `Seat: ${escapeHtml(item.assignee)}` : "Unassigned"}</span>
      </div>
      <p style="margin:0 0 8px;">${escapeHtml(item.description)}</p>
      <div class="mono-tag" style="color:var(--text-muted);">
        Created: ${escapeHtml(item.created_at)}<br/>
        Updated: ${escapeHtml(item.updated_at)}
      </div>
    </div>

    ${claimSection}
    ${transitionSection}

    <div class="detail-section">
      <h4>Handoff Notes (${item.handoff_notes.length})</h4>
      ${notesHtml}
    </div>
  `;

  const claimBtn = document.getElementById("drawer-claim-btn");
  if (claimBtn) {
    claimBtn.addEventListener("click", async () => {
      const seatId = document.getElementById("claim-seat-select").value;
      claimBtn.disabled = true;
      try {
        await apiFetch(`/api/work-items/${encodeURIComponent(item.work_item_id)}/claim`, {
          method: "POST",
          body: JSON.stringify({ seat_id: seatId }),
        });
        await refreshAll();
      } catch (err) {
        showDrawerError(err.message);
      } finally {
        claimBtn.disabled = false;
      }
    });
  }

  const transitionBtn = document.getElementById("drawer-transition-btn");
  if (transitionBtn) {
    transitionBtn.addEventListener("click", async () => {
      const toStatus = document.getElementById("transition-status-select").value;
      const note = document.getElementById("transition-note-input").value.trim();
      transitionBtn.disabled = true;
      try {
        await apiFetch(`/api/work-items/${encodeURIComponent(item.work_item_id)}/transition`, {
          method: "POST",
          body: JSON.stringify({ to_status: toStatus, note }),
        });
        await refreshAll();
      } catch (err) {
        showDrawerError(err.message);
      } finally {
        transitionBtn.disabled = false;
      }
    });
  }
}

function openModal(title, bodyHtml) {
  document.getElementById("modal-title").textContent = title;
  document.getElementById("modal-error").classList.add("hidden");
  document.getElementById("modal-body").innerHTML = bodyHtml;
  document.getElementById("modal-backdrop").classList.remove("hidden");
  document.getElementById("app-modal").classList.remove("hidden");
}

function closeModal() {
  document.getElementById("modal-backdrop").classList.add("hidden");
  document.getElementById("app-modal").classList.add("hidden");
  document.getElementById("modal-error").classList.add("hidden");
}

function showModalError(message) {
  const el = document.getElementById("modal-error");
  el.textContent = message;
  el.classList.remove("hidden");
}

function openMandateModal(seatId) {
  const seat = state.seats.find((s) => s.seat_id === seatId);
  if (!seat) return;
  openModal(
    `${seat.display_name} Mandate (Read-Only)`,
    `
      <div style="display:flex;justify-content:space-between;align-items:center;gap:8px;">
        <code>${escapeHtml(seat.mandate_path)}</code>
        ${makeBadge("read-only", "idle")}
      </div>
      <pre class="mandate-pre">${escapeHtml(seat.mandate_content)}</pre>
    `
  );
}

function openCreateWorkItemModal() {
  openModal(
    "Create New Work Item",
    `
      <form id="create-work-item-form" class="drawer-body">
        <div class="form-group">
          <label for="new-wi-title">Title</label>
          <input id="new-wi-title" type="text" required placeholder="e.g. Implement stage-4 health probe" />
        </div>
        <div class="form-group">
          <label for="new-wi-stage">Stage</label>
          <select id="new-wi-stage">
            ${state.stages.map((s) => `<option value="${escapeHtml(s.stage_id)}">${escapeHtml(s.title)}</option>`).join("")}
          </select>
        </div>
        <div class="form-group">
          <label for="new-wi-desc">Description</label>
          <textarea id="new-wi-desc" rows="3" required placeholder="Scope, dependencies, and verification criteria..."></textarea>
        </div>
        <button class="btn btn-primary" type="submit">Create Queued Item</button>
      </form>
    `
  );

  document.getElementById("create-work-item-form").addEventListener("submit", async (e) => {
    e.preventDefault();
    const title = document.getElementById("new-wi-title").value.trim();
    const stage_id = document.getElementById("new-wi-stage").value;
    const description = document.getElementById("new-wi-desc").value.trim();
    try {
      await apiFetch("/api/work-items", {
        method: "POST",
        body: JSON.stringify({ title, stage_id, description }),
      });
      closeModal();
      await refreshAll();
    } catch (err) {
      showModalError(err.message);
    }
  });
}

function openStageResultModal(stageId) {
  const stage = state.stages.find((s) => s.stage_id === stageId);
  if (!stage) return;

  openModal(
    `Report Results — ${stage.stage_id}`,
    `
      <form id="stage-result-form" class="drawer-body">
        <div class="form-group">
          <label for="sr-total">Tests Total</label>
          <input id="sr-total" type="number" min="0" value="${stage.tests_total}" required />
        </div>
        <div class="form-group">
          <label for="sr-passed">Tests Passed</label>
          <input id="sr-passed" type="number" min="0" value="${stage.tests_passed}" required />
        </div>
        <div class="form-group">
          <label for="sr-failed">Tests Failed</label>
          <input id="sr-failed" type="number" min="0" value="${stage.tests_failed}" required />
        </div>
        <div class="form-group">
          <label for="sr-reporter">Reported By</label>
          <select id="sr-reporter">
            <option value="verifier" selected>verifier</option>
            <option value="builder">builder</option>
            <option value="planner">planner</option>
          </select>
        </div>
        <button class="btn btn-primary" type="submit">Submit Stage Results</button>
      </form>
    `
  );

  document.getElementById("stage-result-form").addEventListener("submit", async (e) => {
    e.preventDefault();
    const tests_total = Number.parseInt(document.getElementById("sr-total").value, 10);
    const tests_passed = Number.parseInt(document.getElementById("sr-passed").value, 10);
    const tests_failed = Number.parseInt(document.getElementById("sr-failed").value, 10);
    const reported_by = document.getElementById("sr-reporter").value;

    try {
      await apiFetch(`/api/stages/${encodeURIComponent(stageId)}/results`, {
        method: "POST",
        body: JSON.stringify({ tests_total, tests_passed, tests_failed, reported_by }),
      });
      closeModal();
      await refreshAll();
    } catch (err) {
      showModalError(err.message);
    }
  });
}

function setupNavigation() {
  document.querySelectorAll(".nav-tab").forEach((tab) => {
    tab.addEventListener("click", () => {
      const target = tab.dataset.view;
      state.activeView = target;
      document.querySelectorAll(".nav-tab").forEach((t) => t.classList.toggle("active", t === tab));
      document.querySelectorAll(".view-panel").forEach((panel) => {
        panel.classList.toggle("active", panel.id === `view-${target}`);
      });
    });
  });
}

function setupListeners() {
  setupNavigation();
  document.getElementById("refresh-btn").addEventListener("click", refreshAll);
  document.getElementById("global-retry-btn").addEventListener("click", refreshAll);
  document.getElementById("filter-event-seat").addEventListener("change", refreshAll);
  document.getElementById("filter-event-type").addEventListener("change", refreshAll);
  document.getElementById("filter-pipeline-assignee").addEventListener("change", refreshAll);
  document.getElementById("open-create-item-btn").addEventListener("click", openCreateWorkItemModal);
  document.getElementById("close-drawer-btn").addEventListener("click", closeWorkItemDrawer);
  document.getElementById("drawer-backdrop").addEventListener("click", closeWorkItemDrawer);
  document.getElementById("close-modal-btn").addEventListener("click", closeModal);
  document.getElementById("modal-backdrop").addEventListener("click", closeModal);
}

document.addEventListener("DOMContentLoaded", () => {
  setupListeners();
  refreshAll();
});
