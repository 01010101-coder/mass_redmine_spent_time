(function () {
  const form = document.querySelector('[data-task-form="true"]');
  if (!form) {
    return;
  }

  const issueField = form.querySelector('[data-field="redmine_issue_id"]');
  const redmineTitleField = form.querySelector('[data-field="redmine_issue_title"]');
  const userTitleField = form.querySelector('[data-field="title"]');
  if (!issueField || !redmineTitleField) {
    return;
  }

  let lookupTimer = null;

  function clearRedmineTitle() {
    redmineTitleField.value = "";
  }

  function setIssueFieldError(message) {
    const wrapper = form.querySelector('[data-field-wrapper="redmine_issue_id"]');
    if (!wrapper) {
      return;
    }
    issueField.classList.add("is-danger");
    let help = wrapper.querySelector('[data-field-error="redmine_issue_id"]');
    if (!help) {
      help = document.createElement("p");
      help.className = "help is-danger";
      help.dataset.fieldError = "redmine_issue_id";
      wrapper.appendChild(help);
    }
    help.textContent = message;
  }

  function clearIssueFieldError() {
    issueField.classList.remove("is-danger");
    const wrapper = form.querySelector('[data-field-wrapper="redmine_issue_id"]');
    if (!wrapper) {
      return;
    }
    const help = wrapper.querySelector('[data-field-error="redmine_issue_id"]');
    if (help) {
      help.remove();
    }
  }

  async function lookupIssue(issueId) {
    const response = await fetch(`/tasks/lookup-issue?redmine_issue_id=${encodeURIComponent(issueId)}`);
    return response.json();
  }

  function scheduleLookup() {
    if (lookupTimer) {
      clearTimeout(lookupTimer);
    }
    lookupTimer = setTimeout(async () => {
      const issueId = issueField.value.trim();
      clearRedmineTitle();
      clearIssueFieldError();
      if (!issueId) {
        return;
      }
      const data = await lookupIssue(issueId);
      if (data.ok) {
        redmineTitleField.value = data.title || "";
        if (userTitleField && !userTitleField.value.trim()) {
          userTitleField.value = data.title || "";
        }
      } else if (data.message) {
        setIssueFieldError(data.message);
      }
    }, 300);
  }

  issueField.addEventListener("input", scheduleLookup);
})();
