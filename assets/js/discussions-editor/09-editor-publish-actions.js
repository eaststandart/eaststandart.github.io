/**
 * @module  09-editor-publish-actions.js
 * @about   Модуль действий режима Публикация.
 * @purpose Сохраняет параметры публикации и запускает публикацию комментария.
 * @author  EastLab
 * @version 1.0.0
 */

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
        showEditorTeacherStatus();
      }
      return;
    }

    setEditorFormLock(false);
    showEditorTeacherStatus();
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
