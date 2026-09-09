(function () {
  const warning = document.querySelector('[data-warning="redmine-connection-error"]');
  if (!warning) {
    return;
  }

  const button = warning.querySelector('[data-action="recheck-redmine-connection"]');
  const status = warning.querySelector('[data-recheck-status="true"]');
  const csrfInput = warning.querySelector('[data-redmine-recheck-csrf="true"]');
  if (!button) {
    return;
  }

  async function recheckConnection() {
    const validateUrl = button.dataset.validateUrl || "/profile/validate-redmine-connection";
    const csrfToken = csrfInput ? csrfInput.value : "";
    button.disabled = true;
    if (status) {
      status.classList.remove("is-hidden");
    }

    try {
      const response = await fetch(validateUrl, {
        method: "POST",
        headers: {
          "Content-Type": "application/json",
          "X-CSRFToken": csrfToken,
        },
      });
      const data = await response.json();
      if (data && data.ok) {
        window.location.reload();
        return;
      }
    } catch (error) {
      // AICODE-NOTE: Для пользователя оставляем текущее предупреждение без техдеталей.
    }

    if (status) {
      status.classList.add("is-hidden");
    }
    button.disabled = false;
  }

  button.addEventListener("click", recheckConnection);
})();
