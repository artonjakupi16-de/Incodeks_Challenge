/**
 * Incodeks Task Sync Dashboard JavaScript
 * Part 1: fix raw response correctness + keep UI simple.
 */

(function () {
  'use strict';

  const rawOut = document.getElementById("raw-out");
  const statusOut = document.getElementById("status-out");
  const tasksBody = document.getElementById("tasks-body");
  const tasksCount = document.getElementById("tasks-count");
  const alertBox = document.getElementById("alert");

  const btnSync = document.getElementById("btn-sync");
  const btnRetry = document.getElementById("btn-retry");
  const btnStatus = document.getElementById("btn-status");
  const btnTasks = document.getElementById("btn-tasks");
  const btnExport = document.getElementById("btn-export");
  const btnDark = document.getElementById("btn-dark");

  const filterStatus = document.getElementById("filter-status");
  const filterQ = document.getElementById("filter-q");
  const btnApplyFilters = document.getElementById("btn-apply-filters");
  const btnClearFilters = document.getElementById("btn-clear-filters");

  const pollIndicator = document.getElementById("poll-indicator");

  let lastTasks = [];
  let pollingTimer = null;

  function csrfToken() {
    const el = document.querySelector('[name=csrfmiddlewaretoken]');
    return el ? el.value : "";
  }

  function showAlert(message, kind) {
    alertBox.classList.remove("d-none", "alert-info", "alert-success", "alert-warning", "alert-danger");
    const cls =
      kind === "success" ? "alert-success" :
      kind === "warning" ? "alert-warning" :
      kind === "error" ? "alert-danger" :
      "alert-info";
    alertBox.classList.add(cls);
    alertBox.textContent = message;
  }

  function clearAlert() {
    alertBox.classList.add("d-none");
    alertBox.textContent = "";
  }

  async function safeJson(resp) {
    const text = await resp.text();
    if (!text) return {};
    try {
      return JSON.parse(text);
    } catch {
      return { raw: text };
    }
  }

  async function requestJson(url, options) {
    const resp = await fetch(url, options);
    const data = await safeJson(resp);

    if (!resp.ok) {
      const msg = (data && data.error) ? data.error : `Request failed (${resp.status})`;
      throw { status: resp.status, data, message: msg };
    }

    return { status: resp.status, data };
  }

  function setButtonsEnabled(enabled) {
    [btnSync, btnRetry, btnStatus, btnTasks, btnExport, btnDark, btnApplyFilters, btnClearFilters].forEach(b => {
      if (!b) return;
      b.disabled = !enabled;
    });
  }

  function escapeHtml(text) {
    const div = document.createElement("div");
    div.textContent = text == null ? "" : String(text);
    return div.innerHTML;
  }

  function renderTasks(items) {
    tasksBody.innerHTML = "";
    tasksCount.textContent = items && items.length ? `(${items.length})` : "(0)";

    if (!items || items.length === 0) {
      const tr = document.createElement("tr");
      tr.innerHTML = '<td colspan="5" class="text-center text-secondary py-4">No tasks found</td>';
      tasksBody.appendChild(tr);
      return;
    }

    items.forEach(t => {
      const badge =
        t.status === "done" ? "text-bg-success" :
        t.status === "in_progress" ? "text-bg-warning" :
        "text-bg-secondary";

      const tr = document.createElement("tr");
      tr.innerHTML = `
        <td class="font-monospace">${escapeHtml(t.external_id || "")}</td>
        <td>${escapeHtml(t.title || "")}</td>
        <td><span class="badge ${badge}">${escapeHtml(t.status || "")}</span></td>
        <td class="text-secondary small">${escapeHtml(t.updated_at || "")}</td>
        <td class="text-end">
          <button class="btn btn-sm btn-outline-danger btn-delete" data-task-id="${t.id}">Delete</button>
        </td>
      `;
      tasksBody.appendChild(tr);
    });
  }

  function currentTaskQuery() {
    const params = new URLSearchParams();
    if (filterStatus.value) params.set("status", filterStatus.value);
    if (filterQ.value && filterQ.value.trim()) params.set("q", filterQ.value.trim());
    return params.toString() ? `?${params.toString()}` : "";
  }

  async function getTasks() {
    rawOut.textContent = "Loading tasks...";
    clearAlert();
    setButtonsEnabled(false);

    try {
      const { status, data } = await requestJson(`/api/tasks/${currentTaskQuery()}`, { method: "GET" });
      lastTasks = Array.isArray(data) ? data : (data.results || []);
      renderTasks(lastTasks);
      rawOut.textContent = JSON.stringify({ status, dataPreview: lastTasks.slice(0, 3) }, null, 2);
    } catch (err) {
      showAlert(err.message || "Failed to load tasks", "error");
      rawOut.textContent = JSON.stringify(err, null, 2);
      renderTasks([]);
    } finally {
      setButtonsEnabled(true);
    }
  }

  function updateRetryButtonFromStatus(run) {
    if (!run || !run.status) {
      btnRetry.classList.add("d-none");
      return;
    }
    if (run.status === "failed") btnRetry.classList.remove("d-none");
    else btnRetry.classList.add("d-none");
  }

  async function getStatus() {
    try {
      const { data } = await requestJson("/api/sync/status/", { method: "GET" });
      statusOut.textContent = JSON.stringify(data, null, 2);
      updateRetryButtonFromStatus(data);
    } catch (err) {
      statusOut.textContent = JSON.stringify(err.data || err, null, 2);
      updateRetryButtonFromStatus(null);
    }
  }

  async function postSync() {
    rawOut.textContent = "Triggering sync...";
    clearAlert();
    setButtonsEnabled(false);

    try {
      const { status, data } = await requestJson("/api/sync/", {
        method: "POST",
        headers: {
          "Content-Type": "application/json",
          "X-CSRFToken": csrfToken(),
        },
        body: JSON.stringify({}),
      });

      rawOut.textContent = JSON.stringify({ action: "POST /api/sync/", status, data }, null, 2);

      if (data && data.ok) {
        showAlert("Sync completed successfully.", "success");
      } else {
        showAlert("Sync failed. You can retry.", "error");
      }

      await getStatus();
      await getTasks();
    } catch (err) {
      showAlert(err.message || "Sync failed", "error");
      rawOut.textContent = JSON.stringify({ action: "POST /api/sync/", error: err }, null, 2);
      await getStatus();
    } finally {
      setButtonsEnabled(true);
    }
  }

  async function deleteTask(taskId) {
    if (!taskId) return;
    if (!confirm("Delete this task locally? It may be restored by the next sync if still present upstream.")) return;

    rawOut.textContent = `Deleting task ${taskId}...`;
    clearAlert();
    setButtonsEnabled(false);

    try {
      const resp = await fetch(`/api/tasks/${taskId}/`, {
        method: "DELETE",
        headers: { "X-CSRFToken": csrfToken() },
      });

      if (resp.status !== 204) {
        const data = await safeJson(resp);
        const msg = (data && data.error) ? data.error : `Delete failed (${resp.status})`;
        throw { status: resp.status, data, message: msg };
      }

      showAlert("Task deleted.", "success");
      await getTasks();
    } catch (err) {
      showAlert(err.message || "Failed to delete task", "error");
      rawOut.textContent = JSON.stringify(err, null, 2);
    } finally {
      setButtonsEnabled(true);
    }
  }

  function exportCsv() {
    if (!lastTasks || lastTasks.length === 0) {
      showAlert("No tasks to export.", "warning");
      return;
    }

    const headers = ["external_id", "title", "status", "updated_at"];
    const rows = lastTasks.map(t => [
      t.external_id || "",
      t.title || "",
      t.status || "",
      t.updated_at || "",
    ]);

    const escapeCsv = (v) => {
      const s = String(v ?? "");
      if (s.includes('"') || s.includes(",") || s.includes("\n")) {
        return `"${s.replace(/"/g, '""')}"`;
      }
      return s;
    };

    const csv = [headers.join(","), ...rows.map(r => r.map(escapeCsv).join(","))].join("\n");

    const blob = new Blob([csv], { type: "text/csv;charset=utf-8;" });
    const url = URL.createObjectURL(blob);

    const a = document.createElement("a");
    a.href = url;
    a.download = "tasks.csv";
    document.body.appendChild(a);
    a.click();
    a.remove();

    URL.revokeObjectURL(url);
    showAlert("Exported tasks.csv", "success");
  }

  function setTheme(theme) {
    document.documentElement.setAttribute("data-bs-theme", theme);
    localStorage.setItem("theme", theme);
  }

  function toggleTheme() {
    const current = document.documentElement.getAttribute("data-bs-theme") || "light";
    setTheme(current === "dark" ? "light" : "dark");
  }

  function startPolling() {
    stopPolling();
    pollingTimer = setInterval(getStatus, 3000);
    pollIndicator.textContent = "on";
  }

  function stopPolling() {
    if (pollingTimer) clearInterval(pollingTimer);
    pollingTimer = null;
    pollIndicator.textContent = "off";
  }

  function handleKeyboardShortcuts(e) {
    const tag = (e.target && e.target.tagName) ? e.target.tagName.toLowerCase() : "";
    const inInput = tag === "input" || tag === "textarea" || e.target.isContentEditable;
    if (inInput) return;

    const key = (e.key || "").toLowerCase();
    if (key === "s") postSync();
    if (key === "r") getTasks();
    if (key === "l") getStatus();
    if (key === "e") exportCsv();
    if (key === "d") toggleTheme();
  }

  btnSync.addEventListener("click", (e) => { e.preventDefault(); postSync(); });
  btnRetry.addEventListener("click", (e) => { e.preventDefault(); postSync(); });
  btnStatus.addEventListener("click", (e) => { e.preventDefault(); getStatus(); });
  btnTasks.addEventListener("click", (e) => { e.preventDefault(); getTasks(); });
  btnExport.addEventListener("click", (e) => { e.preventDefault(); exportCsv(); });
  btnDark.addEventListener("click", (e) => { e.preventDefault(); toggleTheme(); });

  btnApplyFilters.addEventListener("click", (e) => { e.preventDefault(); getTasks(); });
  btnClearFilters.addEventListener("click", (e) => {
    e.preventDefault();
    filterStatus.value = "";
    filterQ.value = "";
    getTasks();
  });

  tasksBody.addEventListener("click", (e) => {
    const btn = e.target.closest(".btn-delete");
    if (!btn) return;
    const taskId = btn.getAttribute("data-task-id");
    deleteTask(taskId);
  });

  window.addEventListener("keydown", handleKeyboardShortcuts);

  const savedTheme = localStorage.getItem("theme");
  setTheme(savedTheme === "dark" ? "dark" : "light");

  getStatus();
  getTasks();
  startPolling();
})();

