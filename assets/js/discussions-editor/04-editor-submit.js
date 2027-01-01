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
  const containers = [
    document.getElementById("editor-reference-container"),
    document.getElementById("request-form-container")
  ];
  const parameters = {};
  containers.forEach(container => container.querySelectorAll("[name]").forEach(field => {
    if (field.disabled) return;
    const value = String(field.value ?? "").trim();
    if (value !== "" || field.name === "replacement_text") {
      parameters[field.name] = value;
    }
  }));
  return parameters;
}

function encodeEditorRequest(content) {
  return btoa(unescape(encodeURIComponent(content)));
}

async function submitEditorRequest() {
  if (selectedEditorMode === "service") {
    showNotify("Режим пока не реализован", "error");
    return;
  }
  const readCommentRequested = selectedEditorGroup === "editor" &&
    selectedEditorMode === "format" &&
    document.getElementById("editor-field-format-read-comment")?.checked === true;
  if (selectedEditorGroup === "publication" && selectedEditorMode === "publish") {
    return submitEditorPublishManifest();
  }
  if (
    selectedEditorGroup === "editor" &&
    selectedEditorMode === "format" &&
    !readCommentRequested &&
    document.getElementById("editor-field-format-cleanup")?.checked
  ) {
    return submitEditorFormatFolderCleanup();
  }
  if (
    selectedEditorGroup === "editor" &&
    selectedEditorMode === "format" &&
    !readCommentRequested &&
    document.getElementById("editor-field-format-delete")?.checked
  ) {
    return submitEditorFormatManifestDelete();
  }
  if (
    selectedEditorGroup === "editor" &&
    selectedEditorMode === "format" &&
    !readCommentRequested &&
    document.getElementById("editor-field-format-target")?.checked !== selectedEditorFormatTargetIncluded
  ) {
    return submitEditorFormatTarget();
  }
  const button = document.getElementById("submit-btn");
  if (!button || button.disabled || window.editorOperationLocked) return;
  if (
    (
      selectedEditorGroup === "replacer" ||
      (selectedEditorGroup === "editor" && selectedEditorMode === "format" && !readCommentRequested)
    ) &&
    !document.getElementById("editor-field-value")?.value
  ) {
    showNotify("Поиск не выбран", "error");
    return;
  }
  if (!accessToken) {
    showNotify("Нет активного токена", "error");
    return;
  }
  if (!selectedEditorGroup || !selectedEditorMode) {
    showNotify("Выберите группу и режим работы", "error");
    return;
  }
  const formContainers = [
    document.getElementById("editor-reference-container"),
    document.getElementById("request-form-container")
  ];
  const invalidField = formContainers.map(container => container.querySelector(":invalid")).find(Boolean);
  if (invalidField) {
    invalidField.reportValidity();
    return;
  }
  const teacher = localStorage.getItem("github_discussions_editor_logged_user");
  if (!teacher) {
    showNotify("Преподаватель не определён", "error");
    return;
  }
  if (
    selectedEditorGroup === "editor" &&
    selectedEditorMode === "format" &&
    !readCommentRequested &&
    document.getElementById("editor-field-value")?.value === "targets"
  ) {
    try {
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
      if (!targets.length) {
        showNotify("Цель не обнаружена", "error");
        return;
      }
    } catch (error) {
      showNotify(error.message || "Настройки не загружены", "error");
      return;
    }
  }
  const parameters = collectEditorRequestParameters();
  const requestGroup = selectedEditorGroup;
  const previewRequested = selectedEditorGroup === "replacer" &&
    document.getElementById("editor-field-replacer-preview")?.checked === true;
  const mapRequested = selectedEditorGroup === "replacer" &&
    document.getElementById("editor-field-replacer-map")?.checked === true;
  const requestMode = readCommentRequested
    ? "read-comment"
    : mapRequested
      ? "mapper"
      : previewRequested
        ? "preview"
        : selectedEditorMode;
  if (parameters.comment_id && (!parameters.discussion_number || !/^\d+$/.test(parameters.discussion_number))) {
    showNotify("Укажите номер обсуждения", "error");
    return;
  }
  const supportedRequest =
    selectedEditorGroup === "replacer" ||
    (selectedEditorGroup === "editor" && selectedEditorMode === "format");
  if (!supportedRequest) {
    showNotify("Режим не поддерживается", "error");
    return;
  }
   const requestUrl = "https://api.github.com/repos/" + editorRequestOwner + "/" +
    editorRequestRepository + "/contents/_input";
  setEditorFormLock(true);
  const processStartedAt = Date.now();
  showNotify("Запрос отправляется...", "success");
  let requestSent = false;
  try {
    let timestamp = Math.floor(Date.now() / 1000);
    let response = null;
    for (let attempt = 0; attempt < 5; attempt++) {
      const request = { timestamp, teacher, group: requestGroup, mode: requestMode, parameters };
      const requestIdentifiers = requestMode === "read-comment"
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
          : requestMode === "mapper" && parameters.discussion_number
            ? parameters.discussion_number + "-"
            : "";
      const filename = "request-" + requestGroup + "-" +
        requestMode + "-" + requestIdentifiers + timestamp + "-" + teacher + ".json";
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
        throw new Error(errorData.message || "Ошибка GitHub API: HTTP " + response.status);
      }
      timestamp++;
      response = null;
    }
    if (!response || !response.ok) {
      throw new Error("Файл не создан");
    }
    showNotify("Запрос отправлен", "success");
    requestSent = true;
  } catch (error) {
    console.error("[DISCUSSIONS EDITOR] Ошибка отправки запроса:", error);
    const errorMessage = error instanceof TypeError && error.message === "Failed to fetch"
      ? "Запрос не отправлен"
      : error.message || "Запрос не отправлен";
    showNotify(errorMessage, "error");
  } finally {
    const remaining = 2000 - (Date.now() - processStartedAt);
    if (remaining > 0) await new Promise(resolve => setTimeout(resolve, remaining));
    if (requestSent) {
      await finishEditorFormOperation(
        selectedEditorGroup === "replacer" ||
        (selectedEditorGroup === "editor" && selectedEditorMode === "format")
      );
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
    showNotify("Нет активного токена", "error");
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
    showNotify("Укажите дату ГГГГ-ММ-ДД", "error");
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
  const processStartedAt = Date.now();
  button.disabled = true;
  let finishOperation = false;

  try {
    if (deleteRequested) {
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
        throw new Error(errorData.message || "Ошибка GitHub API: HTTP " + response.status);
      }
      showNotify("Файл удалён", "success");
      selectedEditorPublishManifest = null;
      editorPublishBaselinePublished = false;
      removeEditorContentBlock();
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
      finishOperation = true;
      return;
    }

    showNotify(
      publishRequested ? "Сохранение публикации..." : "Сохранение параметров...",
      "success"
    );
    const markdown = manifest.content;
    const frontMatterMatch = markdown.match(/^---\s*\r?\n([\s\S]*?)\r?\n---/);
    if (!frontMatterMatch) throw new Error("Frontmatter отсутствует");

    let frontMatter = frontMatterMatch[1];
    frontMatter = replaceEditorFrontmatterValue(frontMatter, "date", date);
    frontMatter = replaceEditorFrontmatterValue(frontMatter, "published", String(publishRequested));
    frontMatter = replaceEditorFrontmatterValue(frontMatter, "publish_as_bot", String(publishAsBot));
    let updatedMarkdown = markdown.replace(frontMatterMatch[1], frontMatter);
    updatedMarkdown = replaceEditorFormattedContent(
      updatedMarkdown,
      document.getElementById("editor-content-after-formatting")?.value ?? ""
    );

    const saved = await saveEditorManifestMarkdown(
      manifest,
      updatedMarkdown,
      manifest.sha
    );
    selectedEditorPublishManifest.sha = saved.result?.content?.sha || manifest.sha;
    selectedEditorPublishManifest.content = updatedMarkdown;
    editorPublishBaselinePublished = publishRequested;
    showNotify(
      publishRequested
        ? "Публикация запущена"
        : "Параметры сохранены",
      "success"
    );
    finishOperation = true;
  } catch (error) {
    showNotify(error.message || "Комментарий не обновлён", "error");
  } finally {
    const remaining = 2000 - (Date.now() - processStartedAt);
    if (remaining > 0) await new Promise(resolve => setTimeout(resolve, remaining));
    if (finishOperation) {
      try {
        await finishEditorFormOperation();
      } catch (error) {
        showNotify(error.message || "Форма не восстановлена", "error");
        setEditorFormLock(false);
      }
      return;
    }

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


function updateEditorFormatTargets(content, discussionNumber, commentId, action) {
  const newline = content.includes("\r\n") ? "\r\n" : "\n";
  const lines = content.split(/\r?\n/);
  const targetsIndex = lines.findIndex(line => /^    targets:[ \t]*(?:\[\])?[ \t]*$/.test(line));
  if (targetsIndex === -1) {
    throw new Error("В настройках преподавателя отсутствует config.format.targets.");
  }

  let sectionEnd = lines.findIndex((line, index) =>
    index > targetsIndex && /^  [^ \t#][^:]*:[ \t]*(?:#.*)?$/.test(line)
  );
  if (sectionEnd === -1) sectionEnd = lines.length;

  const entries = [];
  for (let index = targetsIndex + 1; index < sectionEnd; index++) {
    const match = lines[index].match(/^      - discussion_number:[ \t]*(\d+)[ \t]*$/);
    if (!match) continue;
    const commentLine = lines[index + 1] || "";
    const commentMatch = commentLine.match(/^        comment_id:[ \t]*(\d+)[ \t]*$/);
    if (!commentMatch) {
      throw new Error("Не удалось разобрать элемент config.format.targets.");
    }
    entries.push({
      discussionNumber: Number(match[1]),
      commentId: Number(commentMatch[1]),
      start: index
    });
    index++;
  }

  const existing = entries.find(entry =>
    entry.discussionNumber === discussionNumber && entry.commentId === commentId
  );

  if (action === "add") {
    if (existing) return content;
    lines[targetsIndex] = "    targets:";
    let insertAt = sectionEnd;
    while (insertAt > targetsIndex + 1 && !lines[insertAt - 1].trim()) {
      insertAt--;
    }
    lines.splice(
      insertAt,
      0,
      "      - discussion_number: " + discussionNumber,
      "        comment_id: " + commentId
    );
  } else if (action === "remove") {
    if (!existing) return content;
    lines.splice(existing.start, 2);
    if (entries.length === 1) {
      lines[targetsIndex] = "    targets: []";
    }
  } else {
    throw new Error("Неизвестное действие со списком целей.");
  }

  return lines.join(newline);
}

async function submitEditorFormatTarget() {
  const button = document.getElementById("submit-btn");
  const checkbox = document.getElementById("editor-field-format-target");
  const manifest = selectedEditorFormatManifest;
  if (!button || button.disabled || !checkbox || !manifest ||
      checkbox.checked === selectedEditorFormatTargetIncluded) return;
  if (!accessToken) {
    showNotify("Нет активного токена", "error");
    return;
  }

  const action = checkbox.checked ? "add" : "remove";
  const url = "https://api.github.com/repos/eaststandart/eastlab-discussions-editor/contents/" +
    manifest.configPath.split("/").map(encodeURIComponent).join("/");
  const headers = {
    Authorization: "Bearer " + accessToken,
    Accept: "application/vnd.github+json",
    "Content-Type": "application/json"
  };
  const processStartedAt = Date.now();
  setEditorFormLock(true);
  showNotify("Сохранение параметров...", "success");
  let saved = false;

  try {
    let currentFile = await fetchEditorManifestJson(
      url + "?ref=main&_=" + Date.now(),
      headers
    );
    let currentContent = decodeEditorManifestContent(currentFile.content);
    let updatedContent = updateEditorFormatTargets(
      currentContent,
      manifest.discussionNumber,
      manifest.commentId,
      action
    );

    if (updatedContent !== currentContent) {
      let response = await fetch(url, {
        method: "PUT",
        headers,
        body: JSON.stringify({
          message: "Update format targets for " + manifest.configPath.split("/").pop(),
          content: encodeEditorRequest(updatedContent),
          sha: currentFile.sha,
          branch: "main"
        })
      });

      if (response.status === 409) {
        currentFile = await fetchEditorManifestJson(
          url + "?ref=main&_=" + Date.now(),
          headers
        );
        currentContent = decodeEditorManifestContent(currentFile.content);
        updatedContent = updateEditorFormatTargets(
          currentContent,
          manifest.discussionNumber,
          manifest.commentId,
          action
        );
        if (updatedContent !== currentContent) {
          response = await fetch(url, {
            method: "PUT",
            headers,
            body: JSON.stringify({
              message: "Update format targets for " + manifest.configPath.split("/").pop(),
              content: encodeEditorRequest(updatedContent),
              sha: currentFile.sha,
              branch: "main"
            })
          });
        } else {
          response = null;
        }
      }

      if (response && !response.ok) {
        const errorData = await response.json().catch(() => ({}));
        throw new Error(errorData.message || "Не удалось сохранить параметры: HTTP " + response.status);
      }
    }

    saved = true;
    showNotify("Параметры сохранены", "success");
  } catch (error) {
    showNotify(error.message || "Параметры не сохранены", "error");
  } finally {
    const remaining = 2000 - (Date.now() - processStartedAt);
    if (remaining > 0) await new Promise(resolve => setTimeout(resolve, remaining));
    if (saved) {
      await finishEditorFormOperation();
    } else {
      setEditorFormLock(false);
      updateEditorFormatButton();
      updateEditorSubmitAvailability();
    }
  }
}


async function submitEditorFormatFolderCleanup() {
  const button = document.getElementById("submit-btn");
  const checkbox = document.getElementById("editor-field-format-cleanup");
  if (!button || button.disabled || !checkbox?.checked || !accessToken) return;
  const teacher = localStorage.getItem("github_discussions_editor_logged_user");
  if (!teacher) {
    showNotify("Преподаватель не определён", "error");
    return;
  }

  const directoryPath = "_discussions/prepublish";
  const directoryUrl = "https://api.github.com/repos/eaststandart/eastlab-discussions-editor/contents/" +
    directoryPath + "?ref=main&_=" + Date.now();
  const headers = {
    Authorization: "Bearer " + accessToken,
    Accept: "application/vnd.github+json",
    "Content-Type": "application/json"
  };
  const suffix = "-" + teacher + ".md";
  const processStartedAt = Date.now();
  setEditorFormLock(true);
  button.disabled = true;
  showNotify("Очистка папки...", "success");
  let cleaned = false;

  try {
    const entries = await fetchEditorManifestJson(directoryUrl, headers);
    const files = entries.filter(entry =>
      entry.type === "file" &&
      typeof entry.name === "string" &&
      entry.name.endsWith(suffix) &&
      entry.name.toLowerCase().endsWith(".md") &&
      typeof entry.sha === "string" &&
      entry.sha
    );
    const targetCheckbox = document.getElementById("editor-field-format-target");
    const targetChanged = targetCheckbox?.checked !== selectedEditorFormatTargetIncluded;
    const selectedManifest = selectedEditorFormatManifest;
    if (targetChanged && selectedManifest) {
      const configUrl = "https://api.github.com/repos/eaststandart/eastlab-discussions-editor/contents/" +
        selectedManifest.configPath.split("/").map(encodeURIComponent).join("/");
      let configFile = await fetchEditorManifestJson(configUrl + "?ref=main&_=" + Date.now(), headers);
      let configContent = decodeEditorManifestContent(configFile.content);
      let updatedConfig = updateEditorFormatTargets(configContent, selectedManifest.discussionNumber,
        selectedManifest.commentId, targetCheckbox.checked ? "add" : "remove");
      if (updatedConfig !== configContent) {
        let configResponse = await fetch(configUrl, {
          method: "PUT", headers,
          body: JSON.stringify({
            message: "Update format targets for " + selectedManifest.configPath.split("/").pop(),
            content: encodeEditorRequest(updatedConfig), sha: configFile.sha, branch: "main"
          })
        });
        if (configResponse.status === 409) {
          configFile = await fetchEditorManifestJson(configUrl + "?ref=main&_=" + Date.now(), headers);
          configContent = decodeEditorManifestContent(configFile.content);
          updatedConfig = updateEditorFormatTargets(configContent, selectedManifest.discussionNumber,
            selectedManifest.commentId, targetCheckbox.checked ? "add" : "remove");
          if (updatedConfig !== configContent) {
            configResponse = await fetch(configUrl, {
              method: "PUT", headers,
              body: JSON.stringify({
                message: "Update format targets for " + selectedManifest.configPath.split("/").pop(),
                content: encodeEditorRequest(updatedConfig), sha: configFile.sha, branch: "main"
              })
            });
          }
        }
        if (!configResponse.ok) {
          const errorData = await configResponse.json().catch(() => ({}));
          throw new Error(errorData.message || "Не удалось сохранить параметры цели");
        }
      }
      selectedEditorFormatTargetIncluded = targetCheckbox.checked;
    }

    let deletedCount = 0;
    for (const file of files) {
      const fileUrl = "https://api.github.com/repos/eaststandart/eastlab-discussions-editor/contents/" +
        directoryPath + "/" + encodeURIComponent(file.name);
      const response = await fetch(fileUrl, {
        method: "DELETE",
        headers,
        body: JSON.stringify({
          message: "Delete prepared discussion " + file.name,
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

    cleaned = true;
    selectedEditorFormatManifest = null;
    removeEditorContentBlock();
    const manifestSelect = document.getElementById("editor-field-format-manifest");
    if (manifestSelect) {
      manifestSelect.value = "";
      manifestSelect.classList.add("is-placeholder");
    }
    const deleteCheckbox = document.getElementById("editor-field-format-delete");
    if (targetCheckbox) {
      targetCheckbox.checked = false;
      targetCheckbox.disabled = true;
    }
    if (deleteCheckbox) {
      deleteCheckbox.checked = false;
      deleteCheckbox.disabled = true;
    }
    checkbox.checked = false;
    showNotify(
      deletedCount ? "Удалено файлов: " + deletedCount : "Файлы для очистки отсутствуют",
      "success"
    );
    await loadEditorFormatManifests();
  } catch (error) {
    showNotify(error.message || "Папка не очищена", "error");
  } finally {
    const remaining = 2000 - (Date.now() - processStartedAt);
    if (remaining > 0) await new Promise(resolve => setTimeout(resolve, remaining));
    if (cleaned) {
      await finishEditorFormOperation();
    } else {
      setEditorFormLock(false);
      button.disabled = false;
      updateEditorFormatButton();
      updateEditorSubmitAvailability();
    }
  }
}


async function submitEditorFormatManifestDelete() {
  const button = document.getElementById("submit-btn");
  const manifest = selectedEditorFormatManifest;
  if (!button || button.disabled || !manifest || !manifest.sha) return;
  if (!accessToken) {
    showNotify("Нет активного токена", "error");
    return;
  }

  const url = "https://api.github.com/repos/eaststandart/eastlab-discussions-editor/contents/" +
    manifest.path.split("/").map(encodeURIComponent).join("/");
  const processStartedAt = Date.now();
  setEditorFormLock(true);
  button.disabled = true;
  showNotify("Удаление файла...", "success");
  let deleted = false;

  try {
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
      throw new Error(errorData.message || "Ошибка GitHub API: HTTP " + response.status);
    }
    deleted = true;
    selectedEditorFormatManifest = null;
    removeEditorContentBlock();
    showNotify("Файл удалён", "success");
    await loadEditorFormatManifests();
    const select = document.getElementById("editor-field-format-manifest");
    if (select) {
      select.value = "";
      select.classList.add("is-placeholder");
    }
    const targetCheckbox = document.getElementById("editor-field-format-target");
    const deleteCheckbox = document.getElementById("editor-field-format-delete");
    if (targetCheckbox) {
      targetCheckbox.checked = false;
      targetCheckbox.disabled = true;
    }
    if (deleteCheckbox) {
      deleteCheckbox.checked = false;
      deleteCheckbox.disabled = true;
    }
  } catch (error) {
    showNotify(error.message || "Файл не удалён", "error");
  } finally {
    const remaining = 2000 - (Date.now() - processStartedAt);
    if (remaining > 0) await new Promise(resolve => setTimeout(resolve, remaining));
    if (deleted) {
      await finishEditorFormOperation();
    } else {
      setEditorFormLock(false);
      button.disabled = false;
      updateEditorFormatButton();
    }
  }
}
