(function () {
  const form = document.getElementById("profile-form");
  const saveButton = document.getElementById("profile-save-btn");
  const loadingIndicator = document.getElementById("profile-save-loading");
  if (!form || !saveButton) {
    return;
  }

  const REDMINE_CONNECTION_ERROR_MESSAGE =
    "Не удалось проверить подключение к Redmine. Проверьте API ключ и Base URL в профиле.";

  const initialState = {
    login: form.dataset.initialLogin || "",
    password_old: form.dataset.initialPasswordOld || "",
    password_new: form.dataset.initialPasswordNew || "",
    redmine_api: form.dataset.initialRedmineApi || "",
    base_url: form.dataset.initialBaseUrl || "",
  };

  const fieldNames = ["login", "password_old", "password_new", "redmine_api", "base_url"];

  function fieldSelector(fieldName) {
    if (fieldName === "redmine_api") {
      return '[data-field="redmine-api"]';
    }
    if (fieldName === "base_url") {
      return '[data-field="base-url"]';
    }
    return `[data-field="${fieldName}"]`;
  }

  function fieldWrapperName(errorTarget) {
    if (errorTarget === "redmine_api") {
      return "redmine-api";
    }
    if (errorTarget === "redmine_base_url") {
      return "base-url";
    }
    return null;
  }

  function getFieldValue(fieldName) {
    const field = form.querySelector(fieldSelector(fieldName));
    return field ? field.value : "";
  }

  function isDirty() {
    return fieldNames.some((fieldName) => getFieldValue(fieldName) !== initialState[fieldName]);
  }

  function updateSaveButtonState() {
    saveButton.disabled = !isDirty();
  }

  function clearRedmineValidationErrors() {
    form.querySelectorAll("[data-redmine-validation-error]").forEach((element) => {
      element.remove();
    });
    form.querySelectorAll("[data-field-wrapper] .input.is-danger").forEach((input) => {
      input.classList.remove("is-danger");
    });
  }

  function setFieldValidationError(wrapperName, message) {
    const wrapper = form.querySelector(`[data-field-wrapper="${wrapperName}"]`);
    if (!wrapper) {
      return;
    }
    const input = wrapper.querySelector(".input");
    if (input) {
      input.classList.add("is-danger");
    }
    let help = wrapper.querySelector("[data-redmine-validation-error]");
    if (!help) {
      help = document.createElement("p");
      help.className = "help is-danger";
      help.dataset.redmineValidationError = "true";
      wrapper.appendChild(help);
    }
    help.textContent = message;
  }

  function showLoadingIndicator() {
    if (loadingIndicator) {
      loadingIndicator.classList.remove("is-hidden");
      loadingIndicator.setAttribute("aria-hidden", "false");
    }
  }

  function hideLoadingIndicator() {
    if (loadingIndicator) {
      loadingIndicator.classList.add("is-hidden");
      loadingIndicator.setAttribute("aria-hidden", "true");
    }
  }

  async function validateRedmineConnection() {
    const csrfField = form.querySelector('input[name="csrf_token"]');
    showLoadingIndicator();
    saveButton.disabled = true;

    try {
      const response = await fetch("/profile/validate-redmine-connection", {
        method: "POST",
        headers: {
          "Content-Type": "application/json",
          "X-CSRFToken": csrfField ? csrfField.value : "",
        },
      });
      const data = await response.json();
      clearRedmineValidationErrors();
      if (!data.ok) {
        const wrapperName = fieldWrapperName(data.error_target);
        if (wrapperName) {
          setFieldValidationError(
            wrapperName,
            data.message || REDMINE_CONNECTION_ERROR_MESSAGE
          );
        }
      }
    } finally {
      hideLoadingIndicator();
      updateSaveButtonState();
    }
  }

  fieldNames.forEach((fieldName) => {
    const field = form.querySelector(fieldSelector(fieldName));
    if (!field) {
      return;
    }
    field.addEventListener("input", updateSaveButtonState);
  });

  form.querySelectorAll("[data-toggle-password-for]").forEach((button) => {
    button.addEventListener("click", () => {
      const targetName = button.dataset.togglePasswordFor;
      const field = form.querySelector(`[data-field="${targetName}"]`);
      if (!field) {
        return;
      }
      field.type = field.type === "password" ? "text" : "password";
    });
  });

  form.addEventListener("submit", () => {
    saveButton.disabled = true;
  });

  if (form.dataset.triggerRedmineValidation === "true") {
    validateRedmineConnection();
  }

  updateSaveButtonState();
})();
