/**
 * @module  04-editor-submit.js
 * @about   Модуль отправки запросов Редактора дискуссий.
 * @purpose Формирует JSON-запрос выбранного режима и сохраняет его в _input репозитория Редактора через GitHub Contents API.
 * @author  EastLab
 * @version 1.0.0
 */

const editorRequestOwner = "eaststandart";
const editorRequestRepository = "eastlab-discussions-editor";

const editorRequestButton = document.getElementById("submit-btn");
if (editorRequestButton) {
  editorRequestButton.addEventListener("click", submitEditorRequest);
}

function collectEditorRequestParameters() {
  const container = document.getElementById("request-form-container");
  const parameters = {};
  container.querySelectorAll("[name]").forEach(field => {
    if (field.disabled) return;
    const value = String(field.value ?? "").trim();
    if (value !== "") parameters[field.name] = value;
  });
  return parameters;
}

function encodeEditorRequest(content) {
  return btoa(unescape(encodeURIComponent(content)));
}

async function submitEditorRequest() {
  if (selectedEditorGroup === "editor" && selectedEditorMode === "publish") {
    return submitEditorPublishManifest();
  }
  const button = document.getElementById("submit-btn");
  if (!button || button.disabled || window.editorOperationLocked) return;
  if (!accessToken) {
    showNotify("Нет активного токена GitHub. Повторите авторизацию.", "error");
    return;
  }
  if (!selectedEditorGroup || !selectedEditorMode) {
    showNotify("Выберите группу и режим работы.", "error");
    return;
  }
  const formContainer = document.getElementById("request-form-container");
  const invalidField = formContainer.querySelector(":invalid");
  if (invalidField) {
    invalidField.reportValidity();
    return;
  }
  const teacher = localStorage.getItem("github_discussions_editor_logged_user");
  if (!teacher) {
    showNotify("Не удалось определить пользователя GitHub. Повторите авторизацию.", "error");
    return;
  }
  const parameters = collectEditorRequestParameters();
  if (parameters.comment_id && (!parameters.discussion_number || !/^\d+$/.test(parameters.discussion_number))) {
    showNotify("Укажите номер обсуждения", "error");
    return;
  }
  const supportedRequest =
    ["utility", "replacer"].includes(selectedEditorGroup) ||
    (selectedEditorGroup === "editor" && selectedEditorMode === "format");
  if (!supportedRequest) {
    showNotify("Выбранный режим пока не подключён к обработчикам. Запрос не отправлен.", "error");
    return;
  }
  if (selectedEditorMode === "build-map" && parameters.comment_id) {
    showNotify("Режим build-map пока не принимает ID комментария. Очистите поле «коммит».", "error");
    return;
  }
  const requestUrl = "https://api.github.com/repos/" + editorRequestOwner + "/" +
    editorRequestRepository + "/contents/_input";
  setEditorFormLock(true);
  button.textContent = "Отправка запроса...";
  showNotify("Запрос отправляется...", "success");
  let requestSent = false;
  try {
    let timestamp = Math.floor(Date.now() / 1000);
    let response = null;
    for (let attempt = 0; attempt < 5; attempt++) {
      const request = { timestamp, teacher, group: selectedEditorGroup, mode: selectedEditorMode, parameters };
      const requestIdentifiers = selectedEditorMode === "read-comment"
        ? parameters.discussion_number + "-" + parameters.comment_id + "-"
        : selectedEditorGroup === "replacer" ||
          (selectedEditorGroup === "editor" && selectedEditorMode === "format" && parameters.scope === "custom")
          ? [
              parameters.discussion_number,
              parameters.comment_id
            ].filter(Boolean).join("-") +
            (
              parameters.discussion_number || parameters.comment_id
                ? "-"
                : ""
            )
          : selectedEditorMode === "build-map" && parameters.discussion_number
            ? parameters.discussion_number + "-"
            : "";
      const filename = "request-" + selectedEditorGroup + "-" +
        selectedEditorMode + "-" + requestIdentifiers + timestamp + "-" + teacher + ".json";
      response = await fetch(requestUrl + "/" + filename, {
        method: "PUT",
        headers: {
          Authorization: "Bearer " + accessToken,
          Accept: "application/vnd.github+json",
          "Content-Type": "application/json"
        },
        body: JSON.stringify({
          message: "Discussions Editor " + filename,
          content: encodeEditorRequest(JSON.stringify(request, null, 2)),
          branch: "main"
        })
      });
      if (response.ok) break;
      if (response.status !== 409) {
        const errorData = await response.json().catch(() => ({}));
        throw new Error(errorData.message || "GitHub API вернул HTTP " + response.status + ".");
      }
      timestamp++;
      response = null;
    }
    if (!response || !response.ok) {
      throw new Error("Не удалось подобрать свободное имя файла запроса. Повторите отправку.");
    }
    showNotify("Запрос отправлен.", "success");
    requestSent = true;
  } catch (error) {
    console.error("[DISCUSSIONS EDITOR] Ошибка отправки запроса:", error);
    showNotify(error.message || "Не удалось отправить запрос.", "error");
  } finally {
    button.textContent = "Отправить запрос";
    if (requestSent) {
      await finishEditorFormOperation();
    } else {
      setEditorFormLock(false);
    }
  }
}


function replaceEditorFrontmatterValue(frontMatter, key, value) {
  const pattern = new RegExp("^" + key + ":.*$", "m");
  const line = key + ": " + value;
  return pattern.test(frontMatter)
    ? frontMatter.replace(pattern, line)
    : frontMatter + "\n" + line;
}

async function submitEditorPublishManifest() {
  const button = document.getElementById("submit-btn");
  const manifest = selectedEditorPublishManifest;
  if (!button || button.disabled || !manifest || !manifest.sha) return;
  if (!accessToken) {
    showNotify("Нет активного токена GitHub. Повторите авторизацию.", "error");
    return;
  }

  const deleteRequested =
    document.getElementById("editor-field-delete-manifest")?.checked === true;
  const date = document.getElementById("editor-field-date")?.value.trim() || "";
  const parsedDate = new Date(date + "T00:00:00Z");
  const validDate = /^\d{4}-\d{2}-\d{2}$/.test(date) &&
    !Number.isNaN(parsedDate.getTime()) &&
    parsedDate.toISOString().slice(0, 10) === date;
  if (!deleteRequested && !validDate) {
    showNotify("Укажите дату в формате YYYY-MM-DD.", "error");
    return;
  }

  const publishRequested =
    document.getElementById("editor-field-published")?.checked === true;
  const teacher = localStorage.getItem("github_discussions_editor_logged_user") || "";
  let publishAsBot =
    document.getElementById("editor-field-publish_as_bot")?.checked === true;
  if (!["eaststandart", "EastLab"].includes(teacher)) publishAsBot = true;

  const url = "https://api.github.com/repos/eaststandart/eastlab-discussions-editor/contents/" +
    manifest.path.split("/").map(encodeURIComponent).join("/");
  setEditorFormLock(true);
  button.disabled = true;

  try {
    if (deleteRequested) {
      button.textContent = "Удаление файла...";
      const response = await fetch(url, {
        method: "DELETE",
        headers: {
          Authorization: "Bearer " + accessToken,
          Accept: "application/vnd.github+json",
          "Content-Type": "application/json"
        },
        body: JSON.stringify({
          message: "Delete prepared discussion " + manifest.path.split("/").pop(),
          sha: manifest.sha,
          branch: "main"
        })
      });
      if (!response.ok) {
        const errorData = await response.json().catch(() => ({}));
        throw new Error(errorData.message || "GitHub API вернул HTTP " + response.status + ".");
      }
      showNotify("Файл удалён.", "success");
      selectedEditorPublishManifest = null;
      editorPublishBaselinePublished = false;
      clearEditorContentSections();
      await loadEditorPublishManifests();
      document.getElementById("editor-field-date").value = "";
      document.getElementById("editor-field-discussion_number").value = "";
      document.getElementById("editor-field-comment_id").value = "";
      document.getElementById("editor-field-published").checked = false;
      document.getElementById("editor-field-publish_as_bot").checked = false;
      document.getElementById("editor-field-delete-manifest").checked = false;
      document.getElementById("editor-field-published").disabled = true;
      document.getElementById("editor-field-publish_as_bot").disabled = true;
      document.getElementById("editor-field-delete-manifest").disabled = true;
      button.disabled = true;
      return;
    }

    button.textContent = publishRequested ? "Сохранение публикации..." : "Сохранение параметров...";
    const markdown = manifest.content;
    const frontMatterMatch = markdown.match(/^---\s*\r?\n([\s\S]*?)\r?\n---/);
    if (!frontMatterMatch) throw new Error("В выбранном файле не найден frontmatter.");

    let frontMatter = frontMatterMatch[1];
    frontMatter = replaceEditorFrontmatterValue(frontMatter, "date", date);
    frontMatter = replaceEditorFrontmatterValue(frontMatter, "published", String(publishRequested));
    frontMatter = replaceEditorFrontmatterValue(frontMatter, "publish_as_bot", String(publishAsBot));
    let updatedMarkdown = markdown.replace(frontMatterMatch[1], frontMatter);
    updatedMarkdown = replaceEditorFormattedContent(
      updatedMarkdown,
      document.getElementById("editor-content-after-formatting")?.value ?? ""
    );

    const response = await fetch(url, {
      method: "PUT",
      headers: {
        Authorization: "Bearer " + accessToken,
        Accept: "application/vnd.github+json",
        "Content-Type": "application/json"
      },
      body: JSON.stringify({
        message: "Update prepared discussion " + manifest.path.split("/").pop(),
        content: encodeEditorRequest(updatedMarkdown),
        sha: manifest.sha,
        branch: "main"
      })
    });
    if (!response.ok) {
      const errorData = await response.json().catch(() => ({}));
      throw new Error(errorData.message || "GitHub API вернул HTTP " + response.status + ".");
    }
    const saved = await response.json();
    selectedEditorPublishManifest.sha = saved.content?.sha || manifest.sha;
    selectedEditorPublishManifest.content = updatedMarkdown;
    editorPublishBaselinePublished = publishRequested;
    showNotify(
      publishRequested
        ? "Публикация добавлена в очередь. Обработчик проверит дату."
        : "Параметры подготовленной дискуссии сохранены.",
      "success"
    );
  } catch (error) {
    showNotify(error.message || "Не удалось обновить подготовленную дискуссию.", "error");
  } finally {
    setEditorFormLock(false);
    if (!selectedEditorPublishManifest) {
      ["published", "publish_as_bot", "delete-manifest"].forEach(name => {
        const flag = document.getElementById("editor-field-" + name);
        if (flag) {
          flag.checked = false;
          flag.disabled = true;
        }
      });
    }
    const manifestSelect = document.getElementById("editor-field-manifest");
    if (manifestSelect) {
      manifestSelect.disabled = !Array.from(manifestSelect.options).some(option => option.value);
    }
    updateEditorPublishButton();
  }
}
