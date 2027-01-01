/**
 * @module  01-editor-notify.js
 * @about   Модуль уведомлений и статусов Редактора дискуссий.
 * @purpose Отображение уведомлений пользователю и управление доступностью кнопки выхода во время операций редактора.
 * @author  EastLab
 * @version 1.0.0
 */

// ФУНКЦИЯ: showNotify
// НАЗНАЧЕНИЕ: Показывает пользователю уведомление заданного типа.
function showNotify(text, type) {
  const el = document.getElementById("notification");
  if (!el) return;

  const processMessage = /\.\.\.$/.test(String(text ?? ""));
  const currentMessage = el.querySelector(".notify-flex-content span")?.textContent || "";
  const processStartedAt = window.editorProcessStartedAt || 0;

  if (
    /\.\.\.$/.test(currentMessage) &&
    processStartedAt &&
    Date.now() - processStartedAt < 2000
  ) {
    clearTimeout(window.editorNotifyTimer);
    window.editorPendingNotify = { text, type };
    window.editorNotifyTimer = setTimeout(() => {
      const pending = window.editorPendingNotify;
      window.editorPendingNotify = null;
      if (pending) showNotify(pending.text, pending.type);
    }, 2000 - (Date.now() - processStartedAt));
    return;
  }

  if (processMessage) {
    window.editorProcessStartedAt = Date.now();
  } else {
    window.editorProcessStartedAt = 0;
  }

  const notifyClasses = {
    success: "notify-success",
    error: "notify-error",
    info: "notify-blue"
  };
  const notifyClass = notifyClasses[type];
  if (!notifyClass) return;

  el.classList.remove("notify-success", "notify-error", "notify-blue");
  el.classList.add(notifyClass);

  const content = document.createElement("div");
  content.className = "notify-flex-content";

  const message = document.createElement("span");
  message.textContent = String(text ?? "");
  content.appendChild(message);

  const logoutButton = document.createElement("button");
  logoutButton.type = "button";
  logoutButton.disabled = Boolean(window.editorOperationLocked);
  logoutButton.className = "btn-logout-svg";
  logoutButton.title = "Выйти из редактора";
  logoutButton.addEventListener("click", () => {
    if (typeof window.logoutTeacher === "function") window.logoutTeacher();
  });

  // Статическая SVG-разметка: пользовательские данные сюда не подставляются.
  logoutButton.innerHTML = "<svg xmlns='http://www.w3.org/2000/svg' width='21' height='21' fill='currentColor' class='bi bi-box-arrow-right' viewBox='0 0 16 16'>" +
    "<path fill-rule='evenodd' d='M10 12.5a.5.5 0 0 1-.5.5h-8a.5.5 0 0 1-.5-.5v-9a.5.5 0 0 1 .5-.5h8a.5.5 0 0 1 .5.5v2a.5.5 0 0 0 1 0v-2A1.5 1.5 0 0 0 9.5 2h-8A1.5 1.5 0 0 0 0 3.5v9A1.5 1.5 0 0 0 1.5 14h8a1.5 1.5 0 0 0 1.5-1.5v-2a.5.5 0 0 0-1 0z'/>" +
    "<path fill-rule='evenodd' d='M15.854 8.354a.5.5 0 0 0 0-.708l-3-3a.5.5 0 0 0-.708.708L14.293 7.5H5.5a.5.5 0 0 0 0 1h8.793l-2.147 2.146a.5.5 0 0 0 .708.708z'/>" +
    "</svg>";

  content.appendChild(logoutButton);
  el.replaceChildren(content);
}

// Возвращает статус авторизованного преподавателя после завершения операции.
function showEditorTeacherStatus() {
  const teacher = localStorage.getItem("github_discussions_editor_logged_user");
  if (teacher) showNotify("👨‍🎓 Преподаватель: " + teacher, "info");
}

// Управляет доступностью выхода во время операций редактора.
window.editorOperationLocked = false;
function setEditorOperationLock(isLocked) {
  window.editorOperationLocked = Boolean(isLocked);
  const logoutButton = document.querySelector("#notification .btn-logout-svg");
  if (logoutButton) logoutButton.disabled = window.editorOperationLocked;
}

// Единая блокировка рабочей области редактора по образцу Конструктора комментариев.
window.editorFormLocked = false;
function setEditorFormLock(isLocked) {
  const section = document.getElementById("editor-section");
  if (!section) return;

  window.editorFormLocked = Boolean(isLocked);
  section.classList.toggle("is-locked", window.editorFormLocked);

  section.querySelectorAll("input, select, textarea, button").forEach(control => {
    if (control.closest("#notification")) return;

    if (window.editorFormLocked) {
      if (!control.hasAttribute("data-lock-disabled")) {
        control.dataset.lockDisabled = control.disabled ? "1" : "0";
      }
      control.disabled = true;
    } else if (control.hasAttribute("data-lock-disabled")) {
      control.disabled = control.dataset.lockDisabled === "1";
      delete control.dataset.lockDisabled;
    }
  });

  setEditorOperationLock(window.editorFormLocked);
}

// Очищает все поля и внутреннее состояние выбранного режима.
function clearEditorModeInputs() {
  const readCommentCheckbox = document.getElementById("editor-field-format-read-comment");
  if (readCommentCheckbox?.checked && typeof setEditorReadCommentMode === "function") {
    setEditorReadCommentMode(false);
  }

  [
    document.getElementById("editor-reference-container"),
    document.getElementById("request-form-container")
  ].filter(Boolean).forEach(container => {
    container.querySelectorAll("input, select, textarea").forEach(field => {
      if (field.type === "checkbox" || field.type === "radio") {
        field.checked = false;
      } else if (field.tagName === "SELECT") {
        field.selectedIndex = 0;
        field.classList.add("is-placeholder");
      } else {
        field.value = "";
      }
    });
  });

  selectedEditorPublishManifest = null;
  selectedEditorFormatManifest = null;
  selectedEditorFormatTargetIncluded = false;
  editorPublishBaselinePublished = false;
  editorPublishBotBeforeDelete = null;
  if (typeof removeEditorContentBlock === "function") removeEditorContentBlock();
}

// Сбрасывает выбор и параметры после успешно отправленного запроса.
function resetEditorForm() {
  clearEditorModeInputs();
  selectedEditorGroup = "";
  selectedEditorMode = "";
  restoreEditorSubmitButton();

  const modeBlock = document.getElementById("editor-mode-block");
  const parametersBlock = document.getElementById("editor-parameters-block");
  if (modeBlock) modeBlock.classList.remove("hidden");
  if (parametersBlock) parametersBlock.classList.add("hidden");

  const modeSelect = document.getElementById("editor-mode");
  if (modeSelect) {
    modeSelect.selectedIndex = 0;
    modeSelect.classList.add("is-placeholder");
    modeSelect.disabled = true;
  }

  const requestContainer = document.getElementById("request-form-container");
  if (requestContainer) requestContainer.innerHTML = "";

  const submitButton = document.getElementById("submit-btn");
  if (submitButton) submitButton.disabled = true;
}

// Завершает успешную отправку: очищает параметры, сохраняет выбранный режим и возвращает статус преподавателя.
async function finishEditorFormOperation(preserveSelection = false) {
  const wait = milliseconds => new Promise(resolve => setTimeout(resolve, milliseconds));

  await wait(2000);

  const completedMode = selectedEditorMode;

  setEditorFormLock(false);

  if (preserveSelection) {
    clearEditorModeInputs();
    if (completedMode && typeof renderEditorModeFields === "function") {
      renderEditorModeFields(completedMode);
    }
    showEditorTeacherStatus();
    updateEditorSubmitAvailability();
    return;
  }

  resetEditorForm();
  await wait(2000);

  showEditorTeacherStatus();

  if (typeof initDiscussionsEditor === "function") initDiscussionsEditor();

  const modeSelect = document.getElementById("editor-mode");
  if (completedMode && modeSelect) {
    modeSelect.value = completedMode;
    selectEditorMode(completedMode);
    if (completedMode === "publish") {
      const dateField = document.getElementById("editor-field-date");
      if (dateField) dateField.value = "";
      updateEditorPublishButton();
    }
  }
}
