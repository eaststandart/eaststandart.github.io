/**
 * @module  03-editor-form.js
 * @about   Модуль выбора режима и построения формы Редактора дискуссий.
 * @purpose Отображение параметров выбранного режима по входным параметрам существующих workflow.
 * @author  EastLab
 * @version 1.0.0
 */

const editorModeDefinitions = {
  replacer: [
    { value: "replace", label: "замена текста" }
  ],
  editor: [
    { value: "format", label: "обработка комментариев" }
  ],
  publication: [
    { value: "publish", label: "публикация комментария" }
  ],
  service: [
    { value: "service", label: "сервис" }
  ]
};

let selectedEditorGroup = "";
let selectedEditorMode = "";
let selectedEditorPublishManifest = null;
let selectedEditorFormatManifest = null;
let selectedEditorFormatTargetIncluded = false;
let editorPublishBaselinePublished = false;
let editorPublishBotBeforeDelete = null;

function initDiscussionsEditor() {
  const modeSelect = document.getElementById("editor-mode");
  if (modeSelect && !modeSelect.dataset.optionsLoaded) {
    Object.values(editorModeDefinitions).flat().forEach(mode => {
      const option = document.createElement("option");
      option.value = mode.value;
      option.textContent = mode.label;
      modeSelect.appendChild(option);
    });
    modeSelect.dataset.optionsLoaded = "true";
  }
  if (modeSelect) modeSelect.disabled = Boolean(window.editorFormLocked);

  const submitButton = document.getElementById("submit-btn");
  if (submitButton) submitButton.disabled = true;
  appendEditorFields([{ type: "discussion-reference", options: {} }]);
  setEditorReferenceFieldsDisabled(true);
}

function selectEditorMode(mode) {
  const groupEntry = Object.entries(editorModeDefinitions).find(([, modes]) =>
    modes.some(item => item.value === mode)
  );
  if (!groupEntry) return;

  const teacher = localStorage.getItem("github_discussions_editor_logged_user");
  if (teacher) showNotify("👨‍🎓 Преподаватель: " + teacher, "info");

  if (selectedEditorMode && selectedEditorMode !== mode) {
    ["editor-field-value", "editor-field-discussion_number", "editor-field-comment_id"].forEach(id => {
      const field = document.getElementById(id);
      if (!field) return;
      field.value = "";
      if (field.tagName === "SELECT") field.classList.add("is-placeholder");
    });
    selectedEditorPublishManifest = null;
    editorPublishBotBeforeDelete = null;
  }

  selectedEditorGroup = groupEntry[0];
  selectedEditorMode = mode;
  const modeSelect = document.getElementById("editor-mode");
  modeSelect.classList.remove("is-placeholder");
  document.getElementById("editor-parameters-block").classList.toggle("hidden", ["read-comment"].includes(mode));

  restoreEditorSubmitButton();
  renderEditorModeFields(mode);
  updateEditorSubmitAvailability();
}

function createEditorField(label, name, type, options) {
  type = type || "text";
  options = options || {};
  const wrapper = document.createElement("div");
  wrapper.className = "editor-field";

  if (label) {
    const fieldLabel = document.createElement("label");
    fieldLabel.htmlFor = "editor-field-" + name;
    fieldLabel.textContent = label;
    wrapper.appendChild(fieldLabel);
  }

  let field;
  if (type === "textarea") {
    field = document.createElement("textarea");
  } else if (type === "select") {
    field = document.createElement("select");
    (options.choices || []).forEach(choice => {
      const option = document.createElement("option");
      option.value = choice.value;
      option.textContent = choice.label;
      field.appendChild(option);
    });
  } else {
    field = document.createElement("input");
    field.type = type;
  }

  field.id = "editor-field-" + name;
  field.name = name;
  field.placeholder = options.placeholder || "";
  field.required = Boolean(options.required);
  if (options.defaultValue !== undefined) field.value = options.defaultValue;
  wrapper.appendChild(field);
  return wrapper;
}

function createEditorInlineSelectField(options) {
  options = options || {};
  const field = document.createElement("select");
  field.id = "editor-field-" + options.name;
  field.name = options.name;
  field.required = Boolean(options.required);

  const placeholder = document.createElement("option");
  placeholder.value = "";
  placeholder.textContent = options.placeholder;
  placeholder.disabled = true;
  placeholder.selected = !options.defaultValue;
  field.appendChild(placeholder);

  (options.choices || []).forEach(choice => {
    const option = document.createElement("option");
    option.value = choice.value;
    option.textContent = choice.label;
    field.appendChild(option);
  });

  if (options.defaultValue) field.value = options.defaultValue;
  else field.classList.add("is-placeholder");

  field.addEventListener("change", () => {
    field.classList.remove("is-placeholder");
  });
  return field;
}

function createEditorDiscussionReferenceField() {
  const wrapper = document.createElement("div");
  wrapper.className = "editor-field";

  const line = document.createElement("div");
  line.className = "header-line";

  const valueField = createEditorInlineSelectField({
    name: "value",
    placeholder: "поиск",
    choices: []
  });
  valueField.id = "editor-field-value";
  line.appendChild(valueField);

  const prefix = document.createElement("span");
  prefix.className = "inline-label header-label-spacer";
  prefix.textContent = "🗣️:";
  line.appendChild(prefix);

  const discussionField = document.createElement("input");
  discussionField.type = "text";
  discussionField.id = "editor-field-discussion_number";
  discussionField.name = "discussion_number";
  discussionField.className = "input-disc";
  discussionField.maxLength = 3;
  discussionField.placeholder = "№";
  line.appendChild(discussionField);

  const separator = document.createElement("span");
  separator.className = "inline-label";
  separator.textContent = "-";
  line.appendChild(separator);

  const commentField = document.createElement("input");
  commentField.type = "text";
  commentField.id = "editor-field-comment_id";
  commentField.name = "comment_id";
  commentField.className = "input-commit";
  commentField.placeholder = "коммит";
  line.appendChild(commentField);

  wrapper.appendChild(line);
  return wrapper;
}

function setEditorReferenceFieldsDisabled(disabled) {
  const container = document.getElementById("editor-reference-container");
  container?.querySelectorAll("input, select").forEach(field => {
    field.disabled = disabled;
  });
}

function configureEditorDiscussionReferenceField(options) {
  options = options || {};
  const valueField = document.getElementById("editor-field-value");
  const discussionField = document.getElementById("editor-field-discussion_number");
  const commentField = document.getElementById("editor-field-comment_id");
  if (!valueField || !discussionField || !commentField) return;

  valueField.innerHTML = "";
  const placeholder = document.createElement("option");
  placeholder.value = "";
  placeholder.textContent = "поиск";
  placeholder.disabled = true;
  placeholder.selected = true;
  valueField.appendChild(placeholder);

  const selector = options.includeTextMode
    ? {
        name: "text_mode",
        choices: [
          { value: "string", label: "строка" },
          { value: "multiline", label: "абзац" }
        ]
      }
    : options.selector
      ? {
          name: options.selector.name,
          choices: options.selector.choices || []
        }
      : null;

  valueField.name = selector?.name || "value";
  valueField.required = Boolean(selector);
  (selector?.choices || []).forEach(choice => {
    const option = document.createElement("option");
    option.value = choice.value;
    option.textContent = choice.label;
    valueField.appendChild(option);
  });
  valueField.disabled = !selector;
  valueField.hidden = Boolean(options.dateField);
  valueField.classList.add("is-placeholder");

  discussionField.required = Boolean(options.required);
  commentField.required = Boolean(options.required);
  discussionField.disabled = Boolean(options.readOnly || options.fieldsDisabled);
  commentField.disabled = Boolean(options.readOnly || options.commentReadOnly || options.fieldsDisabled);

  const oldDateField = document.getElementById("editor-field-date");
  if (oldDateField) oldDateField.remove();
  if (options.dateField) {
    const dateField = document.createElement("input");
    dateField.type = "text";
    dateField.id = "editor-field-date";
    dateField.name = "date";
    dateField.className = "input-date";
    dateField.maxLength = 10;
    dateField.placeholder = "YYYY-MM-DD";
    valueField.parentNode.insertBefore(dateField, valueField);
  }
}
function appendEditorFields(fields) {
  const container = document.getElementById("request-form-container");
  const referenceContainer = document.getElementById("editor-reference-container");
  container.innerHTML = "";
  if (!referenceContainer.querySelector(".editor-field")) {
    referenceContainer.appendChild(createEditorDiscussionReferenceField());
  }
  fields.forEach(field => {
    if (field.type === "discussion-reference") return;
    container.appendChild(createEditorField(
      field.label, field.name, field.type, field.options
    ));
  });
}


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
  const discussionNumber = document.getElementById("editor-field-discussion_number")?.value.trim() || "";
  const commentId = document.getElementById("editor-field-comment_id")?.value.trim() || "";
  if (commentId && !discussionNumber) {
    showNotify("Сначала укажите номер дискуссии", "error");
    resetEditorServiceFileSelect();
    return;
  }
  select.disabled = true;
  select.innerHTML = '<option value="" selected disabled>Загрузка файлов...</option>';
  const processStartedAt = Date.now();
  showNotify("Загрузка файлов...", "success");
  try {
    const directoryPath = "_discussions/" + folder;
    const entries = await fetchEditorManifestJson(
      "https://api.github.com/repos/eaststandart/eastlab-discussions-editor/contents/" +
        directoryPath + "?ref=main&_=" + Date.now(),
      { Authorization: "Bearer " + accessToken, Accept: "application/vnd.github+json" }
    );
    const remaining = 2000 - (Date.now() - processStartedAt);
    if (remaining > 0) await new Promise(resolve => setTimeout(resolve, remaining));
    if (!loadCheckbox.checked || document.getElementById("editor-field-value")?.value !== folder) return;
    const numberPattern = discussionNumber ? new RegExp("^discussion-" + discussionNumber + "-") : null;
    const commentPattern = discussionNumber && commentId
      ? new RegExp("^discussion-" + discussionNumber + "-" + commentId + "(?:-|\\.md$)")
      : null;
    const files = entries.filter(entry => entry.type === "file" &&
      typeof entry.name === "string" && entry.name.toLowerCase().endsWith(".md") &&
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
    showNotify(files.length ? "Файлы загружены" : "Файлы отсутствуют", "success");
  } catch (error) {
    if (!loadCheckbox.checked) return;
    const remaining = 2000 - (Date.now() - processStartedAt);
    if (remaining > 0) await new Promise(resolve => setTimeout(resolve, remaining));
    select.innerHTML = '<option value="" selected disabled>Файлы не загружены</option>';
    select.disabled = true;
    showNotify(error.message || "Файлы не загружены", "error");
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

function appendEditorReplacerFlags() {
  const parametersBlock = document.getElementById("editor-parameters-block");
  const submitBlock = document.getElementById("editor-submit-block");
  const submitButton = document.getElementById("submit-btn");
  if (!parametersBlock || !submitBlock || !submitButton) return;

  const block = document.createElement("div");
  block.id = "editor-replacer-block";
  block.className = "block margin-top-15 publish-block";

  const option = document.createElement("div");
  option.className = "publish-option";

  [
    { id: "editor-field-replacer-preview", label: "👀", title: "Просмотр замены" },
    { id: "editor-field-replacer-map", label: "🗺️", title: "Построить карту" }
  ].forEach(item => {
    const flag = document.createElement("span");
    flag.className = "publish-draft-option";
    flag.title = item.title;

    const checkbox = document.createElement("input");
    checkbox.type = "checkbox";
    checkbox.id = item.id;
    flag.appendChild(checkbox);

    const label = document.createElement("span");
    label.textContent = item.label;
    flag.appendChild(label);

    option.appendChild(flag);
  });

  block.appendChild(option);

  const previewCheckbox = document.getElementById("editor-field-replacer-preview") ||
    option.querySelector("#editor-field-replacer-preview");
  const mapCheckbox = document.getElementById("editor-field-replacer-map") ||
    option.querySelector("#editor-field-replacer-map");
  const replacementField = document.getElementById("editor-field-replacement_text");
  const commentField = document.getElementById("editor-field-comment_id");
  const updateReplacerFlags = () => {
    if (previewCheckbox?.checked && mapCheckbox) mapCheckbox.checked = false;
    if (mapCheckbox?.checked && previewCheckbox) previewCheckbox.checked = false;
    const mapRequested = mapCheckbox?.checked === true;
    const previewRequested = previewCheckbox?.checked === true;
    if (replacementField) replacementField.disabled = mapRequested;
    if (commentField) {
      commentField.disabled = mapRequested;
      if (mapRequested) commentField.value = "";
    }
    updateEditorSubmitAvailability();
  };
  previewCheckbox?.addEventListener("change", updateReplacerFlags);
  mapCheckbox?.addEventListener("change", updateReplacerFlags);

  submitButton.className = "btn";
  submitButton.textContent = "📤 Отправить запрос";
  submitButton.classList.add("is-publish-requested");
  submitBlock.classList.add("hidden");

  parametersBlock.parentNode.insertBefore(block, parametersBlock.nextSibling);
  block.appendChild(submitButton);
}

function renderEditorModeFields(mode) {
  restoreEditorSubmitButton();
  document.querySelector("#editor-parameters-block .section-title-clean").textContent =
    ["preview", "replace", "mapper"].includes(mode)
      ? "2. Ввод текста"
      : "2. Параметры режима";
  const commonFields = [
    { type: "discussion-reference", options: { includeTextMode: true } },
    { label: "", name: "search_text", type: "textarea", options: { placeholder: "Введите искомый текст..." } }
  ];

  const forms = {
    preview: commonFields,
    replace: commonFields.concat([
      { label: "", name: "replacement_text", type: "textarea", options: { placeholder: "Введите текст для замены..." } }
    ]),
    "mapper": commonFields,
    "read-comment": [
      { type: "discussion-reference", options: { required: true } }
    ],
    format: [
      { type: "discussion-reference", options: {
        selector: {
          name: "scope",
          placeholder: "значение",
          choices: [
            { value: "targets", label: "список" },
            { value: "custom", label: "выбор" }
          ]
        }
      }}
    ],
    service: [
      { type: "discussion-reference", options: {
        selector: {
          name: "folder",
          choices: [
            { value: "report", label: "report" },
            { value: "published", label: "published" },
            { value: "prepublish", label: "prepublish" }
          ]
        }
      }}
    ],
    publish: []
  };

  const referenceOptions = (forms[mode] || []).find(field => field.type === "discussion-reference")?.options || {};
  configureEditorDiscussionReferenceField(mode === "publish"
    ? { dateField: true, readOnly: true }
    : mode === "mapper"
      ? { ...referenceOptions, commentReadOnly: true }
      : mode === "service"
        ? { ...referenceOptions, fieldsDisabled: true }
        : referenceOptions);

  if (mode === "publish") {
    appendEditorFields([]);
    appendEditorPublishManifestField();
    appendEditorPublishFlags();
    setEditorPublishDefaultDate();
    document.getElementById("editor-field-date")?.addEventListener("input", updateEditorPublishButton);
    document.getElementById("editor-field-date")?.addEventListener("change", updateEditorPublishButton);
    updateEditorPublishButton();
    document.getElementById("submit-btn").disabled = true;
    return;
  }
  appendEditorFields(forms[mode] || []);

  if (mode === "service") {
    const folderField = document.getElementById("editor-field-value");
    const folderPlaceholder = folderField.querySelector("option[value='']");
    if (folderPlaceholder) folderPlaceholder.textContent = "папка";
    appendEditorServiceFileField();
    appendEditorServiceFlags();
    folderField.addEventListener("change", () => {
      const hasFolder = Boolean(folderField.value);
      const loadCheckbox = document.getElementById("editor-field-service-load");
      const discussionField = document.getElementById("editor-field-discussion_number");
      const commentField = document.getElementById("editor-field-comment_id");
      if (loadCheckbox) {
        loadCheckbox.checked = false;
        loadCheckbox.disabled = !hasFolder;
      }
      resetEditorServiceFileSelect();
      if (discussionField) {
        discussionField.disabled = !hasFolder;
        discussionField.value = "";
      }
      if (commentField) {
        commentField.disabled = !hasFolder;
        commentField.value = "";
      }
      updateEditorSubmitAvailability();
    });
    [document.getElementById("editor-field-discussion_number"),
      document.getElementById("editor-field-comment_id")].forEach(field => {
      field?.addEventListener("change", () => {
        if (document.getElementById("editor-field-service-load")?.checked) {
          loadEditorServiceFiles();
        }
      });
    });
  }

  if (mode === "replace") appendEditorReplacerFlags();

  if (mode === "format") {
    appendEditorFormatManifestField();
    appendEditorFormatFlags();
  }

  if (["preview", "replace", "mapper"].includes(mode)) {
    const searchTextField = document.getElementById("editor-field-search_text");
    searchTextField.required = true;
  }

  if (mode === "format") {
    const scopeField = document.getElementById("editor-field-value");
    scopeField.addEventListener("change", updateFormatScopeFields);
    updateFormatScopeFields();
  }

  const requestForm = document.getElementById("request-form-container");
  const referenceForm = document.getElementById("editor-reference-container");
  [requestForm, referenceForm].forEach(container => {
    container.querySelectorAll("input, select, textarea").forEach(field => {
      field.addEventListener("input", updateEditorSubmitAvailability);
      field.addEventListener("change", () => {
        updateEditorSubmitAvailability();
        if (
          field.id === "editor-field-value" &&
          (
            selectedEditorGroup === "replacer" ||
            (selectedEditorGroup === "editor" && selectedEditorMode === "format")
          ) &&
          field.value &&
          document.querySelector("#notification .notify-flex-content span")?.textContent === "Поиск не выбран"
        ) {
          const teacher = localStorage.getItem("github_discussions_editor_logged_user");
          if (teacher) showNotify("Преподаватель: " + teacher, "info");
        }
      });
    });
  });
  updateEditorSubmitAvailability();
}

function setEditorReadCommentMode(enabled) {
  const discussionField = document.getElementById("editor-field-discussion_number");
  const commentField = document.getElementById("editor-field-comment_id");
  const controls = [
    document.getElementById("editor-reference-container"),
    document.getElementById("request-form-container"),
    document.getElementById("editor-format-block"),
    document.getElementById("editor-content-block")
  ].filter(Boolean);

  controls.forEach(container => {
    container.querySelectorAll("input, select, textarea").forEach(control => {
      if (control.id === "editor-field-format-read-comment") return;

      if (control.dataset.readCommentDisabled === undefined) {
        control.dataset.readCommentDisabled = control.disabled ? "1" : "0";
        control.dataset.readCommentRequired = control.required ? "1" : "0";
      }

      if (enabled) {
        const isReferenceNumber = control === discussionField || control === commentField;
        control.disabled = !isReferenceNumber;
        control.required = isReferenceNumber;
      } else {
        control.disabled = control.dataset.readCommentDisabled === "1";
        control.required = control.dataset.readCommentRequired === "1";
        delete control.dataset.readCommentDisabled;
        delete control.dataset.readCommentRequired;
      }
    });
  });

  if (enabled) {
    ["editor-field-format-target", "editor-field-format-delete", "editor-field-format-cleanup"].forEach(id => {
      const checkbox = document.getElementById(id);
      if (checkbox) checkbox.checked = false;
    });
    const button = document.getElementById("submit-btn");
    if (button) {
      button.textContent = "📤 Отправить запрос";
      button.classList.remove("is-delete-requested");
      button.classList.add("is-publish-requested");
    }
  } else {
    updateFormatScopeFields();
    updateEditorFormatButton();
  }

  updateEditorSubmitAvailability();
}

function updateFormatScopeFields() {
  const scope = document.getElementById("editor-field-value").value;
  const discussionField = document.getElementById("editor-field-discussion_number");
  const commentField = document.getElementById("editor-field-comment_id");

  const useTargets = scope === "targets";
  discussionField.required = false;
  commentField.required = false;
  discussionField.disabled = useTargets;
  commentField.disabled = useTargets;

  if (useTargets) {
    discussionField.value = "";
    commentField.value = "";
  }
  updateEditorSubmitAvailability();
}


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
      loadEditorPublishManifests();
      return;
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
    const manifests = files.filter(file =>
      file.type === "file" && file.name.endsWith(suffix)
    );
    if (!loadCheckbox.checked || document.getElementById("editor-field-manifest") !== select) return;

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
      select.appendChild(option);
    });

    select.disabled = manifests.length === 0;
    if (manifests.length) {
      select.classList.add("is-placeholder");
    }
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
    select.innerHTML = '<option value="" selected disabled>Файлы не загружены</option>';
    select.disabled = true;
    showNotify(error.message || "Файлы не загружены", "error");
  }
}

function decodeEditorManifestContent(encoded) {
  const binary = atob(String(encoded || "").replace(/\s/g, ""));
  const bytes = Uint8Array.from(binary, char => char.charCodeAt(0));
  return new TextDecoder().decode(bytes);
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



function updateEditorSubmitAvailability() {
  const button = document.getElementById("submit-btn");
  const form = document.getElementById("request-form-container");
  if (!button || !form || selectedEditorMode === "publish") return;

  const referenceForm = document.getElementById("editor-reference-container");
  const searchField = (
    selectedEditorGroup === "replacer" ||
    (selectedEditorGroup === "editor" && selectedEditorMode === "format")
  )
    ? document.getElementById("editor-field-value")
    : null;
  const invalidField = [
    ...form.querySelectorAll(":invalid"),
    ...referenceForm.querySelectorAll(":invalid")
  ].find(field => field !== searchField);
  const discussionField = referenceForm.querySelector('[name="discussion_number"]');
  const commentField = referenceForm.querySelector('[name="comment_id"]');
  const invalidReference = commentField && commentField.value.trim() &&
    (!discussionField || !/^\d+$/.test(discussionField.value.trim()));

  const formatCheckbox = document.getElementById("editor-field-format-target");
  const cleanupCheckbox = document.getElementById("editor-field-format-cleanup");
  const readCommentRequested = selectedEditorMode === "format" &&
    document.getElementById("editor-field-format-read-comment")?.checked === true;
  const cleanupRequested = selectedEditorMode === "format" &&
    cleanupCheckbox?.checked === true;
  const formatTargetUnavailable = selectedEditorMode === "format" &&
    !readCommentRequested && formatCheckbox?.checked && !selectedEditorFormatManifest;
  button.disabled = !cleanupRequested && (
    !selectedEditorGroup || !selectedEditorMode ||
    Boolean(invalidField) || Boolean(invalidReference) || Boolean(formatTargetUnavailable)
  );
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
