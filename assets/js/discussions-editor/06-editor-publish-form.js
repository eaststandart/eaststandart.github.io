let editorPublishManifests = [];

/**
 * @module  06-editor-publish-form.js
 * @about   Модуль формы режима Публикация.
 * @purpose Создаёт элементы формы и загружает файлы для публикации.
 * @author  EastLab
 * @version 1.0.0
 */

function appendEditorPublishManifestField() {
  const wrapper = document.createElement("div");
  wrapper.className = "editor-field";
  const line = document.createElement("div");
  line.className = "header-line";
  const selectContainer = document.createElement("div");
  selectContainer.className = "draft-select-container";
  const loadLabel = document.createElement("label");
  loadLabel.className = "draft-trigger";
  const loadCheckbox = document.createElement("input");
  loadCheckbox.type = "checkbox";
  loadCheckbox.id = "editor-field-publish-load";
  loadLabel.appendChild(loadCheckbox);

  const select = document.createElement("select");
  select.id = "editor-field-manifest";
  select.name = "manifest";
  select.disabled = true;
  select.classList.add("is-placeholder");
  const placeholder = document.createElement("option");
  placeholder.value = "";
  placeholder.textContent = "Выберите комментарий ↓";
  placeholder.disabled = true;
  placeholder.selected = true;
  select.appendChild(placeholder);

  loadCheckbox.addEventListener("change", () => {
    if (loadCheckbox.checked) {
      if (discussionField) discussionField.disabled = false;
      if (commentField) commentField.disabled = false;
      loadEditorPublishManifests();
      return;
    }
    editorPublishManifests = [];
    if (discussionField) {
      discussionField.value = "";
      discussionField.disabled = true;
    }
    if (commentField) {
      commentField.value = "";
      commentField.disabled = true;
    }
    selectedEditorPublishManifest = null;
    removeEditorContentBlock();
    select.innerHTML = "";
    const resetOption = document.createElement("option");
    resetOption.value = "";
    resetOption.textContent = "Выберите комментарий ↓";
    resetOption.disabled = true;
    resetOption.selected = true;
    select.appendChild(resetOption);
    select.disabled = true;
    select.classList.add("is-placeholder");
    ["published", "publish_as_bot", "delete-manifest"].forEach(name => {
      const flag = document.getElementById("editor-field-" + name);
      if (flag) {
        flag.checked = false;
        flag.disabled = true;
      }
    });
    updateEditorPublishButton();
    const teacher = localStorage.getItem("github_discussions_editor_logged_user");
    if (teacher) showNotify("👨‍🎓 Преподаватель: " + teacher, "info");
  });

  const discussionField = document.getElementById("editor-field-discussion_number");
  const commentField = document.getElementById("editor-field-comment_id");
  [discussionField, commentField].forEach(field => {
    field?.addEventListener("input", filterEditorPublishManifests);
    field?.addEventListener("change", filterEditorPublishManifests);
  });

  select.addEventListener("change", () => {
    select.classList.remove("is-placeholder");
    loadEditorPublishManifest(select.value);
  });
  selectContainer.appendChild(select);
  line.appendChild(selectContainer);
  line.appendChild(loadLabel);
  wrapper.appendChild(line);
  document.getElementById("request-form-container").appendChild(wrapper);
}

function filterEditorPublishManifests() {
  const select = document.getElementById("editor-field-manifest");
  if (!select) return;
  const discussionNumber = document.getElementById("editor-field-discussion_number")?.value.trim() || "";
  const commentId = document.getElementById("editor-field-comment_id")?.value.trim() || "";
  if (commentId && !discussionNumber) {
    showNotify("Укажите номер дискуссии", "error");
  }

  const numberPattern = discussionNumber ? new RegExp("^discussion-" + discussionNumber + "-") : null;
  const commentPattern = discussionNumber && commentId
    ? new RegExp("^discussion-" + discussionNumber + "-" + commentId + "(?:-|\\.md$)")
    : null;
  const currentPath = select.value;
  const manifests = editorPublishManifests.filter(file =>
    (!numberPattern || numberPattern.test(file.name)) &&
    (!commentPattern || commentPattern.test(file.name))
  );

  select.innerHTML = "";
  const placeholder = document.createElement("option");
  placeholder.value = "";
  placeholder.textContent = manifests.length ? "Выберите комментарий ↓" : "Файлы отсутствуют";
  placeholder.disabled = true;
  placeholder.selected = true;
  select.appendChild(placeholder);
  manifests.forEach(file => {
    const option = document.createElement("option");
    option.value = file.path;
    option.textContent = file.name;
    option.dataset.sha = file.sha || "";
    select.appendChild(option);
  });

  const selectionRemains = manifests.some(file => file.path === currentPath);
  select.disabled = manifests.length === 0;
  if (selectionRemains) {
    select.value = currentPath;
    select.classList.remove("is-placeholder");
  } else {
    select.classList.add("is-placeholder");
  }

  if (currentPath && !selectionRemains) {
    selectedEditorPublishManifest = null;
    removeEditorContentBlock();
    ["published", "publish_as_bot", "delete-manifest"].forEach(name => {
      const flag = document.getElementById("editor-field-" + name);
      if (flag) {
        flag.checked = false;
        flag.disabled = true;
      }
    });
    updateEditorPublishButton();
  }
}

function appendEditorPublishFlags() {
  const block = document.createElement("div");
  block.id = "editor-publish-block";
  block.className = "block margin-top-15 publish-block";

  const publishLabel = document.createElement("div");
  publishLabel.className = "publish-option";
  publishLabel.title = "Опубликовать комментарий";

  const publishFlag = document.createElement("input");
  publishFlag.type = "checkbox";
  publishFlag.id = "editor-field-published";
  publishFlag.name = "published";
  publishFlag.disabled = true;
  publishLabel.appendChild(publishFlag);

  const publishText = document.createElement("span");
  publishText.id = "editor-publish-label-text";
  publishText.textContent = "📩";
  publishLabel.appendChild(publishText);

  const botLabel = document.createElement("span");
  botLabel.className = "publish-bot-option";
  botLabel.title = "Опубликовать от бота";

  const botFlag = document.createElement("input");
  botFlag.type = "checkbox";
  botFlag.id = "editor-field-publish_as_bot";
  botFlag.name = "publish_as_bot";
  botFlag.disabled = true;
  botLabel.appendChild(botFlag);

  const botText = document.createElement("span");
  botText.textContent = "🤖";
  botLabel.appendChild(botText);

  const deleteLabel = document.createElement("span");
  deleteLabel.className = "publish-draft-option";
  deleteLabel.title = "Удалить файл";
  const deleteFlag = document.createElement("input");
  deleteFlag.type = "checkbox";
  deleteFlag.id = "editor-field-delete-manifest";
  deleteFlag.name = "delete_manifest";
  deleteFlag.disabled = true;
  deleteLabel.appendChild(deleteFlag);
  const deleteText = document.createElement("span");
  deleteText.textContent = "✖️";
  deleteLabel.appendChild(deleteText);

  publishLabel.appendChild(botLabel);
  publishLabel.appendChild(deleteLabel);
  block.appendChild(publishLabel);

  publishFlag.addEventListener("change", () => {
    if (publishFlag.checked) deleteFlag.checked = false;
    updateEditorPublishButton();
  });
  botFlag.addEventListener("change", updateEditorPublishButton);
  deleteFlag.addEventListener("change", () => {
    const botFlag = document.getElementById("editor-field-publish_as_bot");
    if (deleteFlag.checked) {
      publishFlag.checked = false;
      editorPublishBotBeforeDelete = botFlag?.checked ?? false;
      if (botFlag) botFlag.checked = false;
    } else {
      publishFlag.checked = editorPublishBaselinePublished;
      if (botFlag && editorPublishBotBeforeDelete !== null) {
        botFlag.checked = editorPublishBotBeforeDelete;
      }
      editorPublishBotBeforeDelete = null;
    }
    updateEditorPublishButton();
  });

  const parametersBlock = document.getElementById("editor-parameters-block");
  const submitBlock = document.getElementById("editor-submit-block");
  const submitButton = document.getElementById("submit-btn");
  submitButton.className = "btn";
  if (submitBlock) submitBlock.classList.add("hidden");
  parametersBlock.parentNode.insertBefore(block, parametersBlock.nextSibling);
  block.appendChild(submitButton);
}

function restoreEditorSubmitButton() {
  removeEditorContentBlock();
  const parametersBlock = document.getElementById("editor-parameters-block");
  const submitBlock = document.getElementById("editor-submit-block");
  const publishBlock = document.getElementById("editor-publish-block");
  const formatBlock = document.getElementById("editor-format-block");
  const replacerBlock = document.getElementById("editor-replacer-block");
  const serviceBlock = document.getElementById("editor-service-block");
  const submitButton = document.getElementById("submit-btn");

  if (replacerBlock) {
    if (submitButton && replacerBlock.contains(submitButton)) {
      replacerBlock.removeChild(submitButton);
    }
    replacerBlock.remove();
  }

  if (serviceBlock) {
    if (submitButton && serviceBlock.contains(submitButton)) {
      serviceBlock.removeChild(submitButton);
    }
    serviceBlock.remove();
  }

  if (formatBlock) {
    if (submitButton && formatBlock.contains(submitButton)) {
      formatBlock.removeChild(submitButton);
    }
    formatBlock.remove();
  }
  selectedEditorFormatManifest = null;
  selectedEditorFormatTargetIncluded = false;

  if (publishBlock) {
    if (submitButton && publishBlock.contains(submitButton)) {
      publishBlock.removeChild(submitButton);
    }
    publishBlock.remove();
  }
  if (submitButton) {
    submitButton.className = "btn-big btn-save";
    submitButton.textContent = selectedEditorMode === "publish"
      ? "Сохранить параметры"
      : "📤 Отправить запрос";
    submitButton.classList.remove("is-delete-requested", "is-publish-requested");
    if (selectedEditorMode === "format") submitButton.classList.add("is-publish-requested");
    submitButton.hidden = false;
  }
  if (submitBlock && submitButton) {
    submitBlock.appendChild(submitButton);
    submitBlock.classList.remove("hidden");
  }
  if (parametersBlock && submitBlock) {
    parametersBlock.parentNode.insertBefore(submitBlock, parametersBlock.nextSibling);
  }
}

function setEditorPublishDefaultDate() {
  const dateField = document.getElementById("editor-field-date");
  if (!dateField) return;

  const today = new Date();
  const offset = today.getTimezoneOffset();
  dateField.value = new Date(today.getTime() - offset * 60000)
    .toISOString()
    .split("T")[0];
}

async function loadEditorPublishManifests() {
  const select = document.getElementById("editor-field-manifest");
  const loadCheckbox = document.getElementById("editor-field-publish-load");
  if (!select || !loadCheckbox?.checked) return;
  selectedEditorPublishManifest = null;
  select.disabled = true;
  select.innerHTML = '<option value="" selected disabled>Загрузка файлов...</option>';
  const processStartedAt = Date.now();
  showNotify("Загрузка файлов...", "success");

  try {
    const files = await fetchEditorManifestJson(
      "https://api.github.com/repos/eaststandart/eastlab-discussions-editor/contents/_discussions/prepublish?ref=main&_=" + Date.now(),
      {
        Authorization: "Bearer " + accessToken,
        Accept: "application/vnd.github+json"
      }
    );
    const remaining = 2000 - (Date.now() - processStartedAt);
    if (remaining > 0) await new Promise(resolve => setTimeout(resolve, remaining));

    const teacher = localStorage.getItem("github_discussions_editor_logged_user");
    if (!teacher) throw new Error("Преподаватель не определён");
    const suffix = "-" + teacher + ".md";
    if (!loadCheckbox.checked || document.getElementById("editor-field-manifest") !== select) return;
    editorPublishManifests = files.filter(file =>
      file.type === "file" && file.name.endsWith(suffix)
    );
    filterEditorPublishManifests();
    const discussionNumber = document.getElementById("editor-field-discussion_number")?.value.trim() || "";
    const commentId = document.getElementById("editor-field-comment_id")?.value.trim() || "";
    const numberPattern = discussionNumber ? new RegExp("^discussion-" + discussionNumber + "-") : null;
    const commentPattern = discussionNumber && commentId
      ? new RegExp("^discussion-" + discussionNumber + "-" + commentId + "(?:-|\\.md$)")
      : null;
    const manifests = editorPublishManifests.filter(file =>
      (!numberPattern || numberPattern.test(file.name)) &&
      (!commentPattern || commentPattern.test(file.name))
    );
    showNotify(manifests.length ? "Файлы загружены" : "Файлы отсутствуют", "success");
    setTimeout(() => {
      const currentMessage = document.querySelector(
        "#notification .notify-flex-content span"
      )?.textContent || "";
      if (currentMessage !== (manifests.length ? "Файлы загружены" : "Файлы отсутствуют")) return;
      if (teacher) showNotify("👨‍🎓 Преподаватель: " + teacher, "info");
    }, 2000);
  } catch (error) {
    if (!loadCheckbox.checked) return;
    const remaining = 2000 - (Date.now() - processStartedAt);
    if (remaining > 0) await new Promise(resolve => setTimeout(resolve, remaining));
    if (!loadCheckbox.checked) return;
    select.innerHTML = '<option value="" selected disabled>Файлы не загружены</option>';
    select.disabled = true;
    showNotify(error.message || "Файлы не загружены", "error");
  }
}

async function loadEditorPublishManifest(path) {
  if (!path) return;
  removeEditorContentBlock();
  selectedEditorPublishManifest = null;
  editorPublishBotBeforeDelete = null;
  const processStartedAt = Date.now();
  showNotify("Загрузка комментария...", "success");
  const submitButton = document.getElementById("submit-btn");
  if (submitButton) submitButton.disabled = true;
  ["published", "publish_as_bot", "delete-manifest"].forEach(name => {
    const flag = document.getElementById("editor-field-" + name);
    if (flag) flag.disabled = true;
  });

  try {
    const file = await fetchEditorManifestJson(
      "https://api.github.com/repos/eaststandart/eastlab-discussions-editor/contents/" +
        path.split("/").map(encodeURIComponent).join("/") + "?ref=main&_=" + Date.now(),
      {
        Authorization: "Bearer " + accessToken,
        Accept: "application/vnd.github+json"
      }
    );
    const markdown = decodeEditorManifestContent(file.content);
    const parsedMarkdown = parseEditorManifestFrontMatter(markdown);
    const remaining = 2000 - (Date.now() - processStartedAt);
    if (remaining > 0) await new Promise(resolve => setTimeout(resolve, remaining));
    appendEditorContentBlock();
    loadEditorContentSections(markdown);
    const dateField = document.getElementById("editor-field-date");
    const discussionField = document.getElementById("editor-field-discussion_number");
    const commentField = document.getElementById("editor-field-comment_id");

    const selectedOption = document.getElementById("editor-field-manifest")
      ?.selectedOptions?.[0];
    selectedEditorPublishManifest = {
      path,
      sha: file.sha || selectedOption?.dataset.sha || "",
      content: markdown
    };

    if (dateField) dateField.value = parsedMarkdown.values.date || "";
    if (discussionField) discussionField.value = parsedMarkdown.values.discussion_number || "";
    if (commentField) commentField.value = parsedMarkdown.values.discussion_comment || "";

    const publishFlag = document.getElementById("editor-field-published");
    const botFlag = document.getElementById("editor-field-publish_as_bot");
    const deleteFlag = document.getElementById("editor-field-delete-manifest");
    editorPublishBaselinePublished =
      (parsedMarkdown.values.published || "").toLowerCase() === "true";
    if (publishFlag) {
      publishFlag.checked = editorPublishBaselinePublished;
      publishFlag.disabled = false;
    }
    if (botFlag) {
      const teacher = localStorage.getItem("github_discussions_editor_logged_user") || "";
      const canPublishAsAdmin = ["eaststandart", "EastLab"].includes(teacher);
      botFlag.checked = canPublishAsAdmin
        ? (parsedMarkdown.values.publish_as_bot || "").toLowerCase() === "true"
        : true;
      botFlag.disabled = !canPublishAsAdmin;
    }
    if (deleteFlag) {
      deleteFlag.checked = false;
      deleteFlag.disabled = false;
    }
    const submitButton = document.getElementById("submit-btn");
    if (submitButton) submitButton.disabled = false;
    updateEditorPublishButton();
    showNotify("Комментарий загружен", "success");
    setTimeout(() => {
      const currentMessage = document.querySelector(
        "#notification .notify-flex-content span"
      )?.textContent || "";
      if (currentMessage !== "Комментарий загружен") return;
      const teacher = localStorage.getItem("github_discussions_editor_logged_user");
      if (teacher) showNotify("👨‍🎓 Преподаватель: " + teacher, "info");
    }, 2000);
  } catch (error) {
    const remaining = 2000 - (Date.now() - processStartedAt);
    if (remaining > 0) await new Promise(resolve => setTimeout(resolve, remaining));
    removeEditorContentBlock();
    showNotify(error.message || "Дискуссия не прочитана", "error");
  }
}

function updateEditorPublishButton() {
  const button = document.getElementById("submit-btn");
  const publishFlag = document.getElementById("editor-field-published");
  const deleteFlag = document.getElementById("editor-field-delete-manifest");
  if (!button || !publishFlag || !deleteFlag) return;
  const deleting = deleteFlag.checked;
  const publishing = publishFlag.checked;
  button.textContent = deleting
    ? "✖️ Удалить файл"
    : publishing
      ? "📤 Отправить запрос"
      : "💾 Сохранить черновик";
  button.classList.toggle("is-delete-requested", deleting);
  button.classList.toggle("is-publish-requested", publishing && !deleting);
  const dateField = document.getElementById("editor-field-date");
  const date = dateField?.value.trim() || "";
  const parsedDate = new Date(date + "T00:00:00Z");
  const validDate = /^\d{4}-\d{2}-\d{2}$/.test(date) &&
    !Number.isNaN(parsedDate.getTime()) && parsedDate.toISOString().slice(0, 10) === date;
  button.disabled = !selectedEditorPublishManifest || (!deleting && !validDate);
}
