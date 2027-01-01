/**
 * @module  04-editor-service.js
 * @about   Модуль режима Сервис.
 * @purpose Выбирает папки, загружает список файлов и управляет параметрами предпросмотра.
 * @author  EastLab
 * @version 1.0.0
 */

function resetEditorServiceFileSelect() {
  const select = document.getElementById("editor-field-service-file");
  if (!select) return;
  select.innerHTML = "";
  const placeholder = document.createElement("option");
  placeholder.value = "";
  placeholder.textContent = "Выберите файл ↓";
  placeholder.disabled = true;
  placeholder.selected = true;
  select.appendChild(placeholder);
  select.disabled = true;
  select.classList.add("is-placeholder");
  removeEditorContentBlock();
}

async function loadEditorServiceFiles() {
  const folder = document.getElementById("editor-field-value")?.value;
  const loadCheckbox = document.getElementById("editor-field-service-load");
  const select = document.getElementById("editor-field-service-file");
  if (!folder || !loadCheckbox?.checked || !select) return;
  removeEditorContentBlock();
  const fullCleanup = document.getElementById("editor-field-service-cleanup")?.checked === true;
  const discussionNumber = fullCleanup ? "" : (document.getElementById("editor-field-discussion_number")?.value.trim() || "");
  const commentId = fullCleanup ? "" : (document.getElementById("editor-field-comment_id")?.value.trim() || "");
  if (!fullCleanup && commentId && !discussionNumber) {
    showNotify("Укажите номер дискуссии", "error");
    resetEditorServiceFileSelect();
    return;
  }
  select.disabled = true;
  select.innerHTML = '<option value="" selected disabled>Загрузка файлов...</option>';
  const processStartedAt = Date.now();
  showNotify("Загрузка файлов...", "success");
  try {
    const directoryPath = "_" + folder;
    const entries = await fetchEditorManifestJson(
      "https://api.github.com/repos/eaststandart/eastlab-discussions-editor/contents/" +
        directoryPath + "?ref=main&_=" + Date.now(),
      { Authorization: "Bearer " + accessToken, Accept: "application/vnd.github+json" }
    );
    const remaining = 2000 - (Date.now() - processStartedAt);
    if (remaining > 0) await new Promise(resolve => setTimeout(resolve, remaining));
    if (!loadCheckbox.checked || document.getElementById("editor-field-value")?.value !== folder) return;
    const teacher = localStorage.getItem("github_discussions_editor_logged_user");
    if (!teacher) throw new Error("Преподаватель не определён");
    const teacherSuffix = "-" + teacher + ".md";
    const numberPattern = discussionNumber ? new RegExp("^discussion-" + discussionNumber + "-") : null;
    const commentPattern = discussionNumber && commentId
      ? new RegExp("^discussion-" + discussionNumber + "-" + commentId + "(?:-|\\.md$)")
      : null;
    const files = entries.filter(entry => entry.type === "file" &&
      typeof entry.name === "string" && entry.name.toLowerCase().endsWith(".md") &&
      entry.name.endsWith(teacherSuffix) &&
      (!numberPattern || numberPattern.test(entry.name)) &&
      (!commentPattern || commentPattern.test(entry.name)));
    select.innerHTML = "";
    const placeholder = document.createElement("option");
    placeholder.value = "";
    placeholder.textContent = files.length ? "Выберите файл ↓" : "Файлы отсутствуют";
    placeholder.disabled = true;
    placeholder.selected = true;
    select.appendChild(placeholder);
    files.forEach(file => {
      const option = document.createElement("option");
      option.value = file.path;
      option.textContent = file.name;
      option.dataset.sha = file.sha || "";
      select.appendChild(option);
    });
    select.disabled = files.length === 0;
    if (files.length) select.classList.add("is-placeholder");
    const completionMessage = files.length ? "Файлы загружены" : "Файлы отсутствуют";
    showNotify(completionMessage, "success");
    const teacher = localStorage.getItem("github_discussions_editor_logged_user");
    setTimeout(() => {
      const currentMessage = document.querySelector(
        "#notification .notify-flex-content span"
      )?.textContent || "";
      if (currentMessage !== completionMessage) return;
      if (teacher) showNotify("👨‍🎓 Преподаватель: " + teacher, "info");
    }, 2000);
  } catch (error) {
    if (!loadCheckbox.checked) return;
    const remaining = 2000 - (Date.now() - processStartedAt);
    if (remaining > 0) await new Promise(resolve => setTimeout(resolve, remaining));
    select.innerHTML = '<option value="" selected disabled>Файлы не загружены</option>';
    select.disabled = true;
    showNotify(error.message || "Файлы не загружены", "error");
  }
}

async function submitEditorServiceCleanup(fullCleanup = false) {
  const button = document.getElementById("submit-btn");
  const checkbox = document.getElementById("editor-field-service-cleanup");
  const folder = document.getElementById("editor-field-value")?.value;
  const teacher = localStorage.getItem("github_discussions_editor_logged_user") || "";
  if (!button || button.disabled || (!fullCleanup && !folder) || !accessToken) return;
  if (!teacher) {
    showNotify("Преподаватель не определён", "error");
    return;
  }

  const discussionNumber = fullCleanup ? "" : (document.getElementById("editor-field-discussion_number")?.value.trim() || "");
  const commentId = fullCleanup ? "" : (document.getElementById("editor-field-comment_id")?.value.trim() || "");
  if (!fullCleanup && commentId && !discussionNumber) {
    showNotify("Укажите номер дискуссии", "error");
    return;
  }

  const folders = fullCleanup ? ["report", "published", "prepublish"] : [folder];
  const headers = {
    Authorization: "Bearer " + accessToken,
    Accept: "application/vnd.github+json",
    "Content-Type": "application/json"
  };
  const numberPattern = discussionNumber
    ? new RegExp("^discussion-" + discussionNumber + "-")
    : null;
  const commentPattern = discussionNumber && commentId
    ? new RegExp("^discussion-" + discussionNumber + "-" + commentId + "(?:-|\\.md$)")
    : null;
  const processStartedAt = Date.now();
  setEditorFormLock(true);
  showNotify(fullCleanup ? "Полная очистка файлов..." : "Удаление файлов...", "success");
  let deletedCount = 0;
  let completed = false;

  try {
    for (const folderName of folders) {
      const directoryUrl = "https://api.github.com/repos/eaststandart/eastlab-discussions-editor/contents/_" +
        folderName + "?ref=main&_=" + Date.now();
      const entries = await fetchEditorManifestJson(directoryUrl, headers);
      const files = entries.filter(entry =>
        entry.type === "file" &&
        typeof entry.name === "string" &&
        entry.name.endsWith("-" + teacher + ".md") &&
        typeof entry.sha === "string" &&
        entry.sha &&
        (!numberPattern || numberPattern.test(entry.name)) &&
        (!commentPattern || commentPattern.test(entry.name))
      );

      for (const file of files) {
        const fileUrl = "https://api.github.com/repos/eaststandart/eastlab-discussions-editor/contents/" +
          file.path.split("/").map(encodeURIComponent).join("/");
        const response = await fetch(fileUrl, {
          method: "DELETE",
          headers,
          body: JSON.stringify({
            message: "Delete discussion file " + file.name,
            sha: file.sha,
            branch: "main"
          })
        });
        if (!response.ok) {
          const errorData = await response.json().catch(() => ({}));
          throw new Error(
            "Не удалось удалить " + file.name + ": " +
            (errorData.message || "HTTP " + response.status)
          );
        }
        deletedCount++;
      }
    }

    completed = true;
    if (checkbox) checkbox.checked = false;
    resetEditorServiceFileSelect();
    const completionMessage = deletedCount
      ? "Удалено файлов: " + deletedCount
      : "Файлы отсутствуют";
    showNotify(completionMessage, "success");
    setTimeout(() => {
      const currentMessage = document.querySelector(
        "#notification .notify-flex-content span"
      )?.textContent || "";
      if (currentMessage !== completionMessage) return;
      showEditorTeacherStatus();
    }, 2000);
  } catch (error) {
    const message = error.message || "Файлы не удалены";
    showNotify(
      deletedCount
        ? "Удалено файлов: " + deletedCount + ". " + message
        : message,
      "error"
    );
  } finally {
    const remaining = 2000 - (Date.now() - processStartedAt);
    if (remaining > 0) await new Promise(resolve => setTimeout(resolve, remaining));
    setEditorFormLock(false);
    updateEditorSubmitAvailability();
  }
}

function appendEditorServiceFileField() {
  const wrapper = document.createElement("div");
  wrapper.className = "editor-field";

  const line = document.createElement("div");
  line.className = "header-line";

  const selectContainer = document.createElement("div");
  selectContainer.className = "draft-select-container";

  const select = document.createElement("select");
  select.id = "editor-field-service-file";
  select.disabled = true;
  select.classList.add("is-placeholder");

  const placeholder = document.createElement("option");
  placeholder.value = "";
  placeholder.textContent = "Выберите файл ↓";
  placeholder.disabled = true;
  placeholder.selected = true;
  select.appendChild(placeholder);
  selectContainer.appendChild(select);
  line.appendChild(selectContainer);

  const loadLabel = document.createElement("label");
  loadLabel.className = "draft-trigger";
  const loadCheckbox = document.createElement("input");
  loadCheckbox.type = "checkbox";
  loadCheckbox.id = "editor-field-service-load";
  loadCheckbox.disabled = true;
  loadLabel.appendChild(loadCheckbox);
  loadCheckbox.addEventListener("change", () => {
    if (loadCheckbox.checked) loadEditorServiceFiles();
    else resetEditorServiceFileSelect();
  });
  select.addEventListener("change", () => {
    select.classList.remove("is-placeholder");
    if (select.value) loadEditorServicePreview(select.value);
    else removeEditorContentBlock();
    updateEditorSubmitAvailability();
  });
  line.appendChild(loadLabel);

  wrapper.appendChild(line);
  document.getElementById("request-form-container").appendChild(wrapper);
}

function appendEditorServiceFlags() {
  const block = document.createElement("div");
  block.id = "editor-service-block";
  block.className = "block margin-top-15 publish-block";

  const option = document.createElement("div");
  option.className = "publish-option";

  const cleanupOption = document.createElement("span");
  cleanupOption.className = "publish-draft-option";
  cleanupOption.title = "Очистить папку или удалить выбранный файл";

  const checkbox = document.createElement("input");
  checkbox.type = "checkbox";
  checkbox.id = "editor-field-service-cleanup";
  checkbox.addEventListener("change", updateEditorSubmitAvailability);
  cleanupOption.appendChild(checkbox);

  const label = document.createElement("span");
  label.textContent = "🗑️";
  cleanupOption.appendChild(label);

  option.appendChild(cleanupOption);
  block.appendChild(option);

  const parametersBlock = document.getElementById("editor-parameters-block");
  const submitBlock = document.getElementById("editor-submit-block");
  const submitButton = document.getElementById("submit-btn");
  submitButton.className = "btn";
  submitButton.textContent = "📤 Отправить запрос";
  submitButton.classList.add("is-publish-requested");
  submitBlock.classList.add("hidden");

  parametersBlock.parentNode.insertBefore(block, parametersBlock.nextSibling);
  block.appendChild(submitButton);
}
