/**
 * @module  03-editor-form.js
 * @about   Модуль выбора режима и построения формы Редактора комментариев.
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

function initCommentEditor() {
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

  const teacher = localStorage.getItem("github_comment_editor_logged_user");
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
    ? { dateField: true, fieldsDisabled: true }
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

  if (["preview", "replace", "mapper"].includes(mode)) {
    const textModeField = document.getElementById("editor-field-value");
    textModeField.addEventListener("change", updateEditorReplacerFields);
    updateEditorReplacerFields();
  }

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
      if (hasFolder) showEditorTeacherStatus();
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

  if (mode === "replace") {
    appendEditorReplacerFlags();
    updateEditorReplacerFields();
  }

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

function updateEditorReplacerFields() {
  const selector = document.getElementById("editor-field-value");
  const hasTextMode = Boolean(selector?.value);
  const mapRequested = document.getElementById("editor-field-replacer-map")?.checked === true;
  const discussionField = document.getElementById("editor-field-discussion_number");
  const commentField = document.getElementById("editor-field-comment_id");
  const searchField = document.getElementById("editor-field-search_text");
  const replacementField = document.getElementById("editor-field-replacement_text");

  if (discussionField) discussionField.disabled = !hasTextMode || mapRequested;
  if (commentField) commentField.disabled = !hasTextMode || mapRequested;
  if (searchField) searchField.disabled = !hasTextMode;
  if (replacementField) replacementField.disabled = !hasTextMode || mapRequested;

  ["editor-field-replacer-preview", "editor-field-replacer-map"].forEach(id => {
    const checkbox = document.getElementById(id);
    if (checkbox) checkbox.disabled = !hasTextMode;
  });
  updateEditorSubmitAvailability();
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
  const cleanupRequested = (
    selectedEditorMode === "format" && cleanupCheckbox?.checked === true
  ) || (
    selectedEditorGroup === "service" &&
    document.getElementById("editor-field-service-cleanup")?.checked === true
  );
  const formatTargetUnavailable = selectedEditorMode === "format" &&
    !readCommentRequested && formatCheckbox?.checked && !selectedEditorFormatManifest;
  const selectionRequired = selectedEditorGroup === "replacer" ||
    (selectedEditorGroup === "editor" && selectedEditorMode === "format");
  const selectionMissing = !readCommentRequested && selectionRequired &&
    !document.getElementById("editor-field-value")?.value;
  button.disabled = Boolean(selectionMissing) || (!cleanupRequested && (
    !selectedEditorGroup || !selectedEditorMode ||
    Boolean(invalidField) || Boolean(invalidReference) || Boolean(formatTargetUnavailable)
  ));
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
    if (mapRequested && commentField) commentField.value = "";
    updateEditorReplacerFields();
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
