/**
 * @module  03-editor-form.js
 * @about   Модуль выбора групп, режимов и построения формы Редактора дискуссий.
 * @purpose Отображение параметров выбранного режима по входным параметрам существующих workflow.
 * @author  EastLab
 * @version 1.0.0
 */

const editorModeDefinitions = {
  replacer: [
    { value: "preview", label: "preview" },
    { value: "replace", label: "replace" }
  ],
  utility: [
    { value: "build-map", label: "build-map" },
    { value: "read-comment", label: "read-comment" }
  ],
  editor: [
    { value: "format", label: "format" },
    { value: "publish", label: "publish" }
  ]
};

let selectedEditorGroup = "";
let selectedEditorMode = "";

function initDiscussionsEditor() {
  document.querySelectorAll("#editor-groups-container .btn-day").forEach(button => {
    button.disabled = Boolean(window.editorFormLocked);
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
  editorModeDefinitions[group].forEach(mode => {
    const option = document.createElement("option");
    option.value = mode.value;
    option.textContent = mode.label;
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

  document.querySelectorAll("#editor-modes-container .editor-choice").forEach(button => {
    button.classList.remove("active");
  });
  const activeModeButton = document.getElementById("btn-editor-mode-" + mode);
  if (activeModeButton) activeModeButton.classList.add("active");

  renderEditorModeFields(mode);
  document.getElementById("submit-btn").disabled = false;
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

function createEditorInlineSelectField(options) {
  options = options || {};
  const field = document.createElement("select");
  field.id = "editor-field-" + options.name;
  field.name = options.name;
  field.required = Boolean(options.required);
  field.classList.add("header-label-spacer");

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

function createEditorDiscussionReferenceField(options) {
  options = options || {};
  const wrapper = document.createElement("div");
  wrapper.className = "editor-field";

  const line = document.createElement("div");
  line.className = "header-line";

  const prefix = document.createElement("span");
  prefix.className = "inline-label";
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

  if (options.includeTextMode) {
    line.appendChild(createEditorInlineSelectField({
      name: "text_mode",
      placeholder: "формат",
      required: true,
      choices: [
        { value: "string", label: "string" },
        { value: "multiline", label: "multiline" }
      ]
    }));
  }

  if (options.selector) {
    line.appendChild(createEditorInlineSelectField(options.selector));
  }

  wrapper.appendChild(line);
  return wrapper;
}

function appendEditorFields(fields) {
  const container = document.getElementById("request-form-container");
  container.innerHTML = "";
  fields.forEach(field => {
    if (field.type === "discussion-reference") {
      container.appendChild(createEditorDiscussionReferenceField(field.options));
      return;
    }
    container.appendChild(createEditorField(
      field.label, field.name, field.type, field.options
    ));
  });
}

function renderEditorModeFields(mode) {
  const commonFields = [
    { type: "discussion-reference", options: { includeTextMode: true } },
    { label: "Искомый текст", name: "search_text", type: "textarea" }
  ];

  const forms = {
    preview: commonFields,
    replace: commonFields.concat([
      { label: "Текст для замены", name: "replacement_text", type: "textarea", options: { required: true } }
    ]),
    "build-map": commonFields,
    "read-comment": [
      { type: "discussion-reference", options: { required: true } }
    ],
    format: [
      { type: "discussion-reference", options: {
        selector: {
          name: "scope",
          placeholder: "область",
          defaultValue: "targets",
          choices: [
            { value: "targets", label: "targets" },
            { value: "all", label: "all" },
            { value: "discussion", label: "discussion" },
            { value: "comment", label: "comment" }
          ]
        }
      }}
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
    const searchTextField = document.getElementById("editor-field-search_text");
    if (mode === "build-map") searchTextField.required = true;
    const textModeField = document.getElementById("editor-field-text_mode");
    const textFields = [
      document.getElementById("editor-field-search_text"),
      document.getElementById("editor-field-replacement_text")
    ].filter(Boolean);
    const updateTextPlaceholders = () => {
      const placeholder = textModeField.value === "string"
        ? "Введите текст в строку"
        : textModeField.value === "multiline"
          ? "Введите текст абзацем"
          : "";
      textFields.forEach(field => field.placeholder = placeholder);
    };
    textModeField.addEventListener("change", updateTextPlaceholders);
    updateTextPlaceholders();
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
