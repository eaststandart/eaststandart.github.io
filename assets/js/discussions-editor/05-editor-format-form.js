/**
 * @module  05-editor-format-form.js
 * @about   Модуль формы режима Обработка.
 * @purpose Создаёт элементы формы и загружает подготовленные файлы для обработки.
 * @author  EastLab
 * @version 1.0.0
 */

function updateFormatScopeFields() {
  const scope = document.getElementById("editor-field-value").value;
  const discussionField = document.getElementById("editor-field-discussion_number");
  const commentField = document.getElementById("editor-field-comment_id");

  const hasScope = Boolean(scope);
  const useTargets = scope === "targets";
  discussionField.required = false;
  commentField.required = false;
  discussionField.disabled = !hasScope || useTargets;
  commentField.disabled = !hasScope || useTargets;
  const loadCheckbox = document.getElementById("editor-field-format-load");
  if (loadCheckbox) loadCheckbox.disabled = !hasScope;

  if (useTargets || !hasScope) {
    discussionField.value = "";
    commentField.value = "";
  }
  updateEditorSubmitAvailability();
}

function appendEditorFormatManifestField() {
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
  loadCheckbox.id = "editor-field-format-load";
  loadCheckbox.disabled = true;
  loadLabel.appendChild(loadCheckbox);

  const select = document.createElement("select");
  select.id = "editor-field-format-manifest";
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
      loadEditorFormatManifests();
      return;
    }
    selectedEditorFormatManifest = null;
    selectedEditorFormatTargetIncluded = false;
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
    ["editor-field-format-target", "editor-field-format-delete", "editor-field-format-cleanup"].forEach(id => {
      const flag = document.getElementById(id);
      if (flag) {
        flag.checked = false;
        flag.disabled = true;
      }
    });
    updateEditorFormatButton();
    updateEditorSubmitAvailability();
    const teacher = localStorage.getItem("github_discussions_editor_logged_user");
    if (teacher) showNotify("👨‍🎓 Преподаватель: " + teacher, "info");
  });

  select.addEventListener("change", () => {
    select.classList.remove("is-placeholder");
    select.classList.toggle(
      "is-delete-requested",
      select.selectedOptions[0]?.classList.contains("is-delete-requested") === true
    );
    loadEditorFormatManifest(select.value);
  });
  selectContainer.appendChild(select);
  line.appendChild(selectContainer);
  line.appendChild(loadLabel);
  wrapper.appendChild(line);
  document.getElementById("request-form-container").appendChild(wrapper);
}

function appendEditorFormatFlags() {
  const block = document.createElement("div");
  block.id = "editor-format-block";
  block.className = "block margin-top-15 publish-block";

  const option = document.createElement("div");
  option.className = "publish-option";
  option.title = "Внести/Удалить из списка целей";

  const checkbox = document.createElement("input");
  checkbox.type = "checkbox";
  checkbox.id = "editor-field-format-target";
  checkbox.disabled = true;
  option.appendChild(checkbox);

  const label = document.createElement("span");
  label.id = "editor-format-target-label";
  label.textContent = "🎯";
  option.appendChild(label);
  block.appendChild(option);

  const deleteOption = document.createElement("span");
  deleteOption.className = "publish-draft-option";
  deleteOption.title = "Удалить файл";
  const deleteCheckbox = document.createElement("input");
  deleteCheckbox.type = "checkbox";
  deleteCheckbox.id = "editor-field-format-delete";
  deleteCheckbox.disabled = true;
  deleteOption.appendChild(deleteCheckbox);
  const deleteLabel = document.createElement("span");
  deleteLabel.textContent = "✖️";
  deleteOption.appendChild(deleteLabel);
  option.appendChild(deleteOption);

  const cleanupOption = document.createElement("span");
  cleanupOption.className = "publish-draft-option";
  cleanupOption.title = "Очистить папку";
  const cleanupCheckbox = document.createElement("input");
  cleanupCheckbox.type = "checkbox";
  cleanupCheckbox.id = "editor-field-format-cleanup";
  cleanupCheckbox.disabled = true;
  cleanupOption.appendChild(cleanupCheckbox);
  const cleanupLabel = document.createElement("span");
  cleanupLabel.textContent = "🗑️";
  cleanupOption.appendChild(cleanupLabel);
  option.appendChild(cleanupOption);

  const readCommentOption = document.createElement("span");
  readCommentOption.className = "publish-draft-option";
  readCommentOption.title = "Загрузить комментарий";
  const readCommentCheckbox = document.createElement("input");
  readCommentCheckbox.type = "checkbox";
  readCommentCheckbox.id = "editor-field-format-read-comment";
  readCommentOption.appendChild(readCommentCheckbox);
  const readCommentLabel = document.createElement("span");
  readCommentLabel.textContent = "📥";
  readCommentOption.appendChild(readCommentLabel);
  option.appendChild(readCommentOption);

  block.appendChild(option);

  readCommentCheckbox.addEventListener("change", () => {
    setEditorReadCommentMode(readCommentCheckbox.checked);
  });
  checkbox.addEventListener("change", updateEditorFormatButton);
  deleteCheckbox.addEventListener("change", () => {
    if (deleteCheckbox.checked) cleanupCheckbox.checked = false;
    updateEditorFormatButton();
  });
  cleanupCheckbox.addEventListener("change", () => {
    if (cleanupCheckbox.checked) deleteCheckbox.checked = false;
    updateEditorFormatButton();
    updateEditorSubmitAvailability();
  });

  const parametersBlock = document.getElementById("editor-parameters-block");
  const submitBlock = document.getElementById("editor-submit-block");
  const submitButton = document.getElementById("submit-btn");
  submitButton.className = "btn";
  submitButton.textContent = "📤 Отправить запрос";
  submitButton.classList.add("is-publish-requested");
  if (submitBlock) submitBlock.classList.add("hidden");
  parametersBlock.parentNode.insertBefore(block, parametersBlock.nextSibling);
  block.appendChild(submitButton);
}

function updateEditorFormatButton() {
  const checkbox = document.getElementById("editor-field-format-target");
  const button = document.getElementById("submit-btn");
  if (!checkbox || !button) return;
  const deleteCheckbox = document.getElementById("editor-field-format-delete");
  const cleanupCheckbox = document.getElementById("editor-field-format-cleanup");
  const deleting = deleteCheckbox?.checked === true;
  const cleaning = cleanupCheckbox?.checked === true;
  const targetChanged = checkbox.checked !== selectedEditorFormatTargetIncluded;
  button.textContent = cleaning
    ? "🗑️ Очистить папку"
    : deleting
      ? "✖️ Удалить файл"
      : targetChanged
        ? "💾 Сохранить параметры"
        : "📤 Отправить запрос";
  button.classList.toggle("is-delete-requested", deleting || cleaning);
  button.classList.toggle("is-publish-requested", !deleting && !cleaning && !targetChanged);
}

async function loadEditorFormatManifests() {
  const select = document.getElementById("editor-field-format-manifest");
  const loadCheckbox = document.getElementById("editor-field-format-load");
  if (!select || !loadCheckbox?.checked) return;
  selectedEditorFormatManifest = null;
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
    if (!loadCheckbox.checked || document.getElementById("editor-field-format-manifest") !== select) return;

    const teacher = localStorage.getItem("github_discussions_editor_logged_user");
    if (!teacher) throw new Error("Преподаватель не определён");
    const suffix = "-" + teacher + ".md";
    const manifests = files.filter(file =>
      file.type === "file" && file.name.endsWith(suffix)
    );
    const configPath = "_data/discussions-editor-" + teacher + ".yml";
    const configFile = await fetchEditorManifestJson(
      "https://api.github.com/repos/eaststandart/eastlab-discussions-editor/contents/" +
        configPath + "?ref=main&_=" + Date.now(),
      {
        Authorization: "Bearer " + accessToken,
        Accept: "application/vnd.github+json"
      }
    );
    const targets = parseEditorFormatTargets(
      decodeEditorManifestContent(configFile.content)
    );
    if (!loadCheckbox.checked || document.getElementById("editor-field-format-manifest") !== select) return;
    const targetKeys = new Set(targets.map(target =>
      target.discussionNumber + "-" + target.commentId
    ));

    select.innerHTML = "";
    const placeholder = document.createElement("option");
    placeholder.value = "";
    placeholder.textContent = manifests.length
      ? "Выберите комментарий ↓"
      : "Файлы отсутствуют";
    placeholder.disabled = true;
    placeholder.selected = true;
    select.appendChild(placeholder);

    manifests.forEach(file => {
      const option = document.createElement("option");
      option.value = file.path;
      option.textContent = file.name;
      option.dataset.sha = file.sha || "";
      const match = file.name.match(/^discussion-(\d+)-(\d+)-/);
      if (match && targetKeys.has(match[1] + "-" + match[2])) {
        option.classList.add("is-delete-requested");
      }
      select.appendChild(option);
    });

    select.disabled = manifests.length === 0;
    if (manifests.length) select.classList.add("is-placeholder");
    const cleanupCheckbox = document.getElementById("editor-field-format-cleanup");
    if (cleanupCheckbox) cleanupCheckbox.disabled = manifests.length === 0;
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

function parseEditorFormatTargets(content) {
  if (!/^    targets:[ \t]*(?:\[\])?[ \t]*$/m.test(content)) {
    throw new Error("В настройках преподавателя отсутствует config.format.targets.");
  }
  const targets = [];
  const pattern = /^      - discussion_number:[ \t]*(\d+)[ \t]*\r?\n        comment_id:[ \t]*(\d+)[ \t]*$/gm;
  let match;
  while ((match = pattern.exec(content)) !== null) {
    targets.push({
      discussionNumber: Number(match[1]),
      commentId: Number(match[2])
    });
  }
  return targets;
}

async function loadEditorFormatManifest(path) {
  if (!path) return;
  removeEditorContentBlock();
  selectedEditorFormatManifest = null;
  const checkbox = document.getElementById("editor-field-format-target");
  const deleteCheckbox = document.getElementById("editor-field-format-delete");
  const cleanupCheckbox = document.getElementById("editor-field-format-cleanup");
  const button = document.getElementById("submit-btn");
  if (checkbox) {
    checkbox.checked = false;
    checkbox.disabled = true;
  }
  if (deleteCheckbox) {
    deleteCheckbox.checked = false;
    deleteCheckbox.disabled = true;
  }
  if (cleanupCheckbox) cleanupCheckbox.checked = false;
  if (button) button.disabled = true;
  updateEditorFormatButton();

  const processStartedAt = Date.now();
  showNotify("Загрузка комментария...", "success");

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
    const discussionNumber = Number(parsedMarkdown.values.discussion_number);
    const commentId = Number(parsedMarkdown.values.discussion_comment);
    if (!Number.isSafeInteger(discussionNumber) || discussionNumber < 1 ||
        !Number.isSafeInteger(commentId) || commentId < 1) {
      throw new Error("В файле комментария отсутствуют корректные идентификаторы.");
    }

    const teacher = localStorage.getItem("github_discussions_editor_logged_user");
    if (!teacher) throw new Error("Преподаватель не определён");
    const configPath = "_data/discussions-editor-" + teacher + ".yml";
    const configFile = await fetchEditorManifestJson(
      "https://api.github.com/repos/eaststandart/eastlab-discussions-editor/contents/" +
        configPath + "?ref=main&_=" + Date.now(),
      {
        Authorization: "Bearer " + accessToken,
        Accept: "application/vnd.github+json"
      }
    );
    const configContent = decodeEditorManifestContent(configFile.content);
    const targets = parseEditorFormatTargets(configContent);
    selectedEditorFormatTargetIncluded = targets.some(target =>
      target.discussionNumber === discussionNumber && target.commentId === commentId
    );

    const remaining = 2000 - (Date.now() - processStartedAt);
    if (remaining > 0) await new Promise(resolve => setTimeout(resolve, remaining));

    selectedEditorFormatManifest = {
      path,
      sha: file.sha || "",
      discussionNumber,
      commentId,
      configPath
    };
    appendEditorFormatContentBlock();
    loadEditorFormatContent(markdown);

    const targetLabel = document.getElementById("editor-format-target-label");
    if (checkbox) checkbox.checked = selectedEditorFormatTargetIncluded;
    if (targetLabel) targetLabel.textContent = "🎯";
    if (checkbox) checkbox.disabled = false;
    if (deleteCheckbox) deleteCheckbox.disabled = false;
    updateEditorSubmitAvailability();
    updateEditorFormatButton();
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
    if (checkbox) checkbox.disabled = true;
    showNotify(error.message || "Дискуссия не прочитана", "error");
    updateEditorSubmitAvailability();
  }
}
