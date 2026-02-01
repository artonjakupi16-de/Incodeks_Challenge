/**
 * Incodeks Task Sync Dashboard JavaScript
 * Part 1: fix raw response correctness + keep UI simple.
 */

(function () {
  "use strict";

  const rawOut = document.getElementById("raw-out");
  const statusOut = document.getElementById("status-out");
  const tasksBody = document.getElementById("tasks-body");

  function csrfToken() {
    const el = document.querySelector('[name=csrfmiddlewaretoken]');
    return el ? el.value : "";
  }

  async function safeJson(resp) {
    const text = await resp.text();
    try {
      return JSON.parse(text);
    } catch (e) {
      return { raw: text };
    }
  }

  function escapeHtml(text) {
    const div = document.createElement("div");
    div.textContent = text ?? "";
    return div.innerHTML;
  }

  function renderTasks(items) {
    tasksBody.innerHTML = "";
    if (!items || items.length === 0) {
      const tr = document.createElement("tr");
      tr.innerHTML =
        '<td colspan="4" style="text-align: center; color: #999;">No tasks found</td>';
      tasksBody.appendChild(tr);
      return;
    }

    items.forEach((t) => {
      const tr = document.createElement("tr");
      tr.innerHTML = `
        <td>${escapeHtml(t.external_id)}</td>
        <td>${escapeHtml(t.title)}</td>
        <td>${escapeHtml(t.status)}</td>
        <td>${escapeHtml(t.updated_at)}</td>
      `;
      tasksBody.appendChild(tr);
    });
  }

  function setRaw(action, resp, data) {
    rawOut.textContent = JSON.stringify(
      { action, http_status: resp.status, ok: resp.ok, data },
      null,
      2
    );
  }

  async function postSync() {
    rawOut.textContent = "Triggering sync...";
    try {
      const resp = await fetch("/api/sync/", {
        method: "POST",
        headers: {
          "Content-Type": "application/json",
          "X-CSRFToken": csrfToken(),
        },
        body: JSON.stringify({}),
      });
      const data = await safeJson(resp);
      setRaw("POST /api/sync/", resp, data);

      // Update other panels but do NOT overwrite Raw response
      await getStatus({ writeRaw: false });
      await getTasks({ writeRaw: false });
    } catch (error) {
      rawOut.textContent = JSON.stringify({ error: error.message }, null, 2);
    }
  }

  async function getStatus({ writeRaw }) {
    try {
      const resp = await fetch("/api/sync/status/");
      const data = await safeJson(resp);
      statusOut.textContent = JSON.stringify(data, null, 2);
      if (writeRaw) setRaw("GET /api/sync/status/", resp, data);
    } catch (error) {
      statusOut.textContent = JSON.stringify({ error: error.message }, null, 2);
      if (writeRaw) rawOut.textContent = JSON.stringify({ error: error.message }, null, 2);
    }
  }

  async function getTasks({ writeRaw }) {
    try {
      const resp = await fetch("/api/tasks/");
      const data = await safeJson(resp);
      const tasks = Array.isArray(data) ? data : data.results || [];
      renderTasks(tasks);
      if (writeRaw) setRaw("GET /api/tasks/", resp, Array.isArray(data) ? data.slice(0, 3) : data);
    } catch (error) {
      renderTasks([]);
      if (writeRaw) rawOut.textContent = JSON.stringify({ error: error.message }, null, 2);
    }
  }

  document.getElementById("btn-sync").addEventListener("click", (e) => {
    e.preventDefault();
    postSync();
  });

  document.getElementById("btn-status").addEventListener("click", (e) => {
    e.preventDefault();
    rawOut.textContent = "Loading status...";
    getStatus({ writeRaw: true });
  });

  document.getElementById("btn-tasks").addEventListener("click", (e) => {
    e.preventDefault();
    rawOut.textContent = "Loading tasks...";
    getTasks({ writeRaw: true });
  });

  // Initial load (don't overwrite raw panel with status/tasks)
  getStatus({ writeRaw: false });
  getTasks({ writeRaw: false });
})();
