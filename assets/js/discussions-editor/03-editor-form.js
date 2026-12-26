/**
 * @module  03-editor-form.js
 * @about   Модуль выбора групп, режимов и построения формы Редактора дискуссий.
 * @purpose Отображение параметров выбранного режима по входным параметрам существующих workflow.
 * @author  EastLab
 * @version 1.0.0
 */

const editorModeDefinitions = {
  main: [
    { value: "preview", label: "Preview" },
    { value: "replace", label: "Replace" }
  ],
  utility: [
    { value: "build-map", label: "Build map" },
    { value: "read-comment", label: "Read comment" }
  ],
  manager: [
    { value: "format", label: "Format" },
    { value: "publish", label: "Publish" }
  ]
};

let selectedEditorGroup = "";
let selectedEditorMode = "";

function initDiscussionsEditor() {
  document.querySelectorAll("#editor-groups-container .btn-day").forEach(button => {
    button.disabled = false;
  });
  const submitButton = document.getElementById("submit-btn");
  if (submitButton) submitButton.disabled = true;
}

function selectEditorGroup(group) {
  if (!editorModeDefinitions[group]) return;
  selectedEditorGroup = group;
  selectedEditorMode = "";

  document.getElementById("editor-mode-block").classList.remove("hidden");
  document.getElementById("editor-parameters-block").classList.remove("hidden");

  document.querySelectorAll("#editor-groups-container .btn-day").forEach(button => {
    button.classList.remove("active");
  });
  const activeGroupButton = document.getElementById("btn-editor-group-" + group);
  if (activeGroupButton) activeGroupButton.classList.add("active");

  const modeSelect = document.getElementById("editor-mode");
  modeSelect.innerHTML = '<option value="" disabled selected>Выберите режим</option>';
  modeSelect.classList.add("is-placeholder");
  modeSelect.style.color = "#6c757d";
  editorModeDefinitions[group].forEach(mode => {
    const option = document.createElement("option");
    option.value = mode.value;
    option.textContent = mode.label;
    option.style.color = "#212529";
    modeSelect.appendChild(option);
  });
  modeSelect.disabled = false;

  document.getElementById("request-form-container").innerHTML = "";
  document.getElementById("submit-btn").disabled = true;
}

function selectEditorMode(mode) {
  const modes = editorModeDefinitions[selectedEditorGroup] || [];
  if (!modes.some(item => item.value === mode)) return;
  selectedEditorMode = mode;
  const modeSelect = document.getElementById("editor-mode");
  modeSelect.classList.remove("is-placeholder");
  modeSelect.style.color = "#212529";

  document.querySelectorAll("#editor-modes-container .editor-choice").forEach(button => {
    button.classList.remove("active");
  });
  const activeModeButton = document.getElementById("btn-editor-mode-" + mode);
  if (activeModeButton) activeModeButton.classList.add("active");

  renderEditorModeFields(mode);
  document.getElementById("submit-btn").disabled = true;
}

function createEditorField(label, name, type, options) {
  type = type || "text";
  options = options || {};
  const wrapper = document.createElement("div");
  wrapper.className = "editor-field";

  const fieldLabel = document.createElement("label");
  fieldLabel.htmlFor = "editor-field-" + name;
  fieldLabel.textContent = label;
  wrapper.appendChild(fieldLabel);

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

function createEditorDiscussionReferenceField(options) {
  options = options || {};
  const wrapper = document.createElement("div");
  wrapper.className = "editor-field";

  const line = document.createElement("div");
  line.className = "header-line";

  if (options.includeTextMode !== false) {
    const textModeField = document.createElement("select");
    textModeField.id = "editor-field-text_mode";
    textModeField.name = "text_mode";
    textModeField.required = true;
    textModeField.classList.add("is-placeholder");
    textModeField.style.color = "#6c757d";
    textModeField.addEventListener("change", () => {
      textModeField.classList.remove("is-placeholder");
      textModeField.style.color = "#212529";
    });
    textModeField.style.width = "100px";
    textModeField.style.maxWidth = "100px";
    textModeField.style.flex = "0 0 100px";
    textModeField.style.marginBottom = "0";

    const placeholder = document.createElement("option");
    placeholder.value = "";
    placeholder.textContent = "формат";
    placeholder.disabled = true;
    placeholder.selected = true;
    textModeField.appendChild(placeholder);

    [
      { value: "string", label: "string" },
      { value: "multiline", label: "multiline" }
    ].forEach(choice => {
      const option = document.createElement("option");
      option.value = choice.value;
      option.textContent = choice.label;
      option.style.color = "#212529";
      textModeField.appendChild(option);
    });
    line.appendChild(textModeField);
  }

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
  discussionField.required = Boolean(options.required);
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
  commentField.required = Boolean(options.required);
  line.appendChild(commentField);

  wrapper.appendChild(line);
  return wrapper;
}

function appendEditorFields(fields) {
  const container = document.getElementById("request-form-container");
  container.innerHTML = "";
  fields.forEach(field => {
    if (field.type === "text-mode-discussion-reference") {
      container.appendChild(createEditorDiscussionReferenceField());
      return;
    }
    if (field.type === "discussion-reference") {
      container.appendChild(createEditorDiscussionReferenceField({
        includeTextMode: false,
        required: field.options && field.options.required
      }));
      return;
    }
    container.appendChild(createEditorField(
      field.label, field.name, field.type, field.options
    ));
  });
}

function renderEditorModeFields(mode) {
  const commonFields = [
    { type: "text-mode-discussion-reference" },
    { label: "Искомый текст", name: "search_text", type: "textarea" }
  ];

  const forms = {
    preview: commonFields,
    replace: commonFields.concat([
      { label: "Текст для замены", name: "replacement_text", type: "textarea", options: {
        defaultValue: 'width="33%"'
      }}
    ]),
    "build-map": commonFields,
    "read-comment": [
      { type: "discussion-reference", options: { required: true } }
    ],
    format: [
      { label: "Область обработки", name: "scope", type: "select", options: {
        defaultValue: "targets",
        choices: [
          { value: "targets", label: "targets" },
          { value: "all", label: "all" },
          { value: "discussion", label: "discussion" },
          { value: "comment", label: "comment" }
        ]
      }},
      { label: "Номер обсуждения (для scope discussion или comment)", name: "discussion_number" },
      { label: "ID комментария (для scope comment)", name: "comment_id" }
    ],
    publish: []
  };

  if (mode === "publish") {
    document.getElementById("request-form-container").innerHTML =
      "<p>Публикация подготовленных изменений из файлов предварительной подготовки.</p>";
    return;
  }
  appendEditorFields(forms[mode] || []);

  if (["preview", "replace", "build-map"].includes(mode)) {
    const textModeField = document.getElementById("editor-field-text_mode");
    const searchTextField = document.getElementById("editor-field-search_text");
    const updateSearchTextPlaceholder = () => {
      searchTextField.placeholder = textModeField.value === "string"
        ? "Введите текст в строку"
        : textModeField.value === "multiline"
          ? "Введите текст абзацем"
          : "";
    };
    textModeField.addEventListener("change", updateSearchTextPlaceholder);
    updateSearchTextPlaceholder();
  }

  if (mode === "format") {
    const scopeField = document.getElementById("editor-field-scope");
    scopeField.addEventListener("change", updateFormatScopeFields);
    updateFormatScopeFields();
  }
}

function updateFormatScopeFields() {
  const scope = document.getElementById("editor-field-scope").value;
  const discussionField = document.getElementById("editor-field-discussion_number");
  const commentField = document.getElementById("editor-field-comment_id");

  discussionField.required = scope === "discussion" || scope === "comment";
  discussionField.disabled = !discussionField.required;
  commentField.required = scope === "comment";
  commentField.disabled = !commentField.required;

  if (discussionField.disabled) discussionField.value = "";
  if (commentField.disabled) commentField.value = "";
}
