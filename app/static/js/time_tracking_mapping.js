(function () {
  const page = document.querySelector('[data-mapping-page="true"]');
  if (!page) {
    return;
  }
  if (page.dataset.readOnly === "true") {
    return;
  }

  const processId = page.dataset.processId;
  if (!processId) {
    return;
  }

  const csrfMeta = document.querySelector('meta[name="csrf-token"]');
  const csrfInput = document.querySelector('input[name="csrf_token"]');
  const csrfToken = (csrfMeta && csrfMeta.content) || (csrfInput && csrfInput.value) || "";

  function getCsrfToken() {
    return csrfToken;
  }

  async function searchTasks(query) {
    const response = await fetch(
      `/time-tracking/tasks/search?q=${encodeURIComponent(query || "")}`
    );
    return response.json();
  }

  async function assignTask(rowId, taskId) {
    const response = await fetch(
      `/time-tracking/processes/${processId}/rows/${rowId}/task`,
      {
        method: "POST",
        headers: {
          "Content-Type": "application/json",
          "X-CSRFToken": getCsrfToken(),
        },
        body: JSON.stringify({ task_id: taskId }),
      }
    );
    return response.json();
  }

  function setSelectedTask(row, taskId, title, taskUrl) {
    const cell = row.querySelector("[data-task-cell='true']");
    if (!cell) {
      return;
    }
    let selected = cell.querySelector("[data-selected-task='true']");
    if (!selected || selected.tagName !== "A") {
      if (selected) {
        selected.remove();
      }
      selected = document.createElement("a");
      selected.dataset.selectedTask = "true";
      selected.dataset.taskLink = "true";
      cell.insertBefore(selected, cell.firstChild);
    }
    selected.href = taskUrl || `/tasks/${taskId}`;
    selected.dataset.taskLinkId = String(taskId);
    selected.textContent = title || "";
    selected.removeAttribute("data-unmapped");
    row.dataset.taskId = String(taskId);
  }

  function hideResults(container) {
    container.hidden = true;
  }

  function renderResults(container, results, rowId) {
    container.innerHTML = "";
    if (!results.length) {
      const empty = document.createElement("div");
      empty.className = "task-picker-empty";
      empty.dataset.createTaskAction = "true";
      empty.textContent = "Совпадений нет";
      container.appendChild(empty);
      container.hidden = false;
      return;
    }

    results.forEach((item, index) => {
      const button = document.createElement("button");
      button.type = "button";
      button.className = "task-picker-item";
      button.dataset.taskId = String(item.id);
      button.dataset.searchPosition = String(index + 1);
      button.dataset.searchLabel = item.label;
      button.textContent = item.label;
      // AICODE-NOTE: mousedown срабатывает до blur, поэтому выбор из списка успевает выполниться.
      button.addEventListener("mousedown", (event) => {
        event.preventDefault();
      });
      button.addEventListener("click", async () => {
        const data = await assignTask(rowId, item.id);
        if (!data.ok) {
          return;
        }
        const row = container.closest("[data-mapping-row='true']");
        if (!row) {
          return;
        }
        setSelectedTask(row, item.id, item.title, data.task_url);
        hideResults(container);
      });
      container.appendChild(button);
    });
    container.hidden = false;
  }

  page.querySelectorAll("[data-task-picker='true']").forEach((picker) => {
    const input = picker.querySelector("[data-task-search-input='true']");
    const resultsBox = picker.querySelector("[data-task-search-results='true']");
    const rowId = picker.dataset.rowId;
    if (!input || !resultsBox || !rowId) {
      return;
    }

    let timer = null;
    input.addEventListener("input", () => {
      if (timer) {
        clearTimeout(timer);
      }
      timer = setTimeout(async () => {
        const data = await searchTasks(input.value.trim());
        if (!data.ok) {
          return;
        }
        renderResults(resultsBox, data.results || [], rowId);
      }, 300);
    });

    input.addEventListener("blur", () => {
      // Небольшая задержка на случай клика по пункту списка.
      setTimeout(() => {
        if (document.activeElement !== input) {
          hideResults(resultsBox);
        }
      }, 150);
    });
  });
})();
