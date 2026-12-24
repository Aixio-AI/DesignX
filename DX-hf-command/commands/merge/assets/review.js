
const controls = Array.from(document.querySelectorAll('select[data-template-id]'), select => {
  const reason = select.closest('article').querySelector('.reason');
  return {select, reason, input: reason.querySelector('textarea')};
});
const count = document.querySelector('output');
const approveAll = document.getElementById('approve-all');
const saveStatus = document.getElementById('save-status');
const retrySave = document.getElementById('retry-save');
const reloadSelection = document.getElementById('reload-selection');
const exportButton = document.getElementById('export');
const conflict = document.getElementById('conflict');
let version = null;
let saveTimer;
let saving = false;
let dirty = false;

function updateCount() {
  const accepted = controls.filter(({select}) => select.value === 'accepted').length;
  const rejected = controls.filter(({select}) => select.value === 'rejected').length;
  count.textContent = `接受 ${accepted} 项 · 拒绝 ${rejected} 项 · 未审核 ${controls.length - accepted - rejected} 项`;
}
for (const {select, reason, input} of controls) {
  select.value = '';
  input.value = '';
  select.addEventListener('change', () => {
    input.value = '';
    reason.hidden = !select.value;
    updateCount();
    queueSave();
  });
  input.addEventListener('input', () => queueSave(250));
}
updateCount();

function setEditable(enabled) {
  for (const {select, input} of controls) {
    select.disabled = input.disabled = !enabled;
  }
  approveAll.disabled = !enabled || controls.length === 0;
  exportButton.disabled = !enabled || dirty;
}

approveAll.addEventListener('click', () => {
  for (const {select, reason, input} of controls) {
    if (select.value !== 'accepted') input.value = '';
    select.value = 'accepted';
    reason.hidden = false;
  }
  updateCount();
  queueSave();
});

function readSelection() {
  const selection = {
    discussion_url: document.body.dataset.discussion,
    source_revision: document.body.dataset.revision,
    selected_ids: [],
    rejected_ids: []
  };
  const reasons = {};
  for (const {select, input} of controls) {
    if (!select.value) continue;
    const id = select.dataset.templateId;
    const ids = select.value === 'accepted' ? selection.selected_ids : selection.rejected_ids;
    ids.push(id);
    const reason = input.value.trim();
    if (reason) reasons[id] = reason;
  }
  if (Object.keys(reasons).length) selection.reasons = reasons;
  return selection;
}

function showSaved() {
  dirty = false;
  exportButton.disabled = false;
  saveStatus.textContent = controls.some(({select}) => select.value)
    ? '已保存。审核完成后，在聊天里回复「继续」「continue」或你所用语言的对应表达。'
    : '还没有已保存的审核决定。';
}

// The server may omit empty rejections or reasons in an older saved selection.
function decisions(selection) {
  const result = new Map();
  if (selection === null) return result;
  if (selection.discussion_url !== document.body.dataset.discussion ||
      selection.source_revision !== document.body.dataset.revision ||
      !Array.isArray(selection.selected_ids) || !Array.isArray(selection.rejected_ids ?? [])) {
    throw new Error('Invalid saved review');
  }
  const ids = new Set(controls.map(({select}) => select.dataset.templateId));
  for (const status of ['accepted', 'rejected']) {
    const items = status === 'accepted' ? selection.selected_ids : selection.rejected_ids || [];
    for (const id of items) {
      if (!ids.has(id) || result.has(id)) throw new Error('Invalid decision');
      result.set(id, {status, reason: selection.reasons?.[id]?.trim() || ''});
    }
  }
  return result;
}

function describe(status, reason) {
  const label = {accepted: '接受', rejected: '拒绝', '': '未审核'}[status];
  return reason ? label + '（' + reason + '）' : label;
}

function showDifferences(saved) {
  const differences = [];
  for (const {select, input} of controls) {
    const id = select.dataset.templateId;
    const {status = '', reason = ''} = saved.get(id) || {};
    if (select.value === status && input.value.trim() === reason) continue;
    const item = document.createElement('li');
    item.textContent = id + '\n本页：' + describe(select.value, input.value.trim()) +
      '\n已保存：' + describe(status, reason);
    differences.push(item);
  }
  if (!differences.length) return false;
  conflict.querySelector('ul').replaceChildren(...differences);
  conflict.hidden = false;
  conflict.open = true;
  return true;
}

async function loadSelection(checkConflict = false) {
  version = null;
  setEditable(false);
  reloadSelection.hidden = true;
  saveStatus.textContent = '正在读取已保存的审核决定…';
  try {
    const response = await fetch('selection', {cache: 'no-store'});
    if (!response.ok) throw new Error('Could not load saved review');
    const state = await response.json();
    if (!Number.isSafeInteger(state.version) || state.version < 0) throw new Error('Invalid version');
    const saved = decisions(state.selection);
    // A lost response can also produce a 409. Only different decisions need intervention.
    const changed = (dirty || checkConflict) && showDifferences(saved);
    if (checkConflict && changed) {
      saveStatus.textContent = dirty
        ? '本页修改与已保存的决定冲突，尚未保存。请核对差异后重新载入。'
        : '审核决定已更新，未导出本页旧版本。请核对差异后重新载入。';
      reloadSelection.hidden = false;
      reloadSelection.focus();
      return;
    }
    for (const {select, reason, input} of controls) {
      const decision = saved.get(select.dataset.templateId);
      select.value = decision?.status || '';
      input.value = decision?.reason || '';
      reason.hidden = !select.value;
    }
    version = state.version;
    updateCount();
    showSaved();
    setEditable(true);
    return true;
  } catch {
    saveStatus.textContent = dirty
      ? '无法核对本页修改，已暂停编辑和导出。请重新载入已保存的决定。'
      : '读取审核决定失败。请重新载入。';
    reloadSelection.hidden = false;
    reloadSelection.focus();
  }
}

function queueSave(delay = 0) {
  if (version === null) return;
  dirty = true;
  exportButton.disabled = true;
  saveStatus.textContent = '正在保存审核决定，请稍候再离开…';
  retrySave.hidden = true;
  clearTimeout(saveTimer);
  if (!saving) saveTimer = setTimeout(saveSelection, delay);
}

async function saveSelection() {
  if (saving || !dirty || version === null) return;
  saving = true;
  const selection = readSelection();
  try {
    const response = await fetch('selection', {
      method: 'POST',
      headers: {'Content-Type': 'application/json'},
      body: JSON.stringify({version, selection})
    });
    if (response.status === 409) {
      await loadSelection(true);
      return;
    }
    if (!response.ok) throw new Error('Could not save selection');
    const saved = await response.json();
    if (!Number.isSafeInteger(saved.version) || saved.version <= version) throw new Error('Invalid version');
    version = saved.version;
    if (JSON.stringify(selection) === JSON.stringify(readSelection())) showSaved();
  } catch {
    saveStatus.textContent = '尚未确认保存成功，请重试。';
    retrySave.hidden = false;
    return;
  } finally {
    saving = false;
  }
  // An edit made while this request was in flight must use the new version.
  if (dirty) queueSave();
}

if (saveStatus) {
  retrySave.addEventListener('click', () => queueSave());
  reloadSelection.addEventListener('click', () => loadSelection());
  window.addEventListener('beforeunload', event => {
    if (!dirty) return;
    event.preventDefault();
    event.returnValue = true;
  });
  loadSelection();
} else {
  setEditable(true);
}

exportButton.addEventListener('click', async () => {
  if (exportButton.disabled) return;
  // A second tab may have saved changes without this tab ever attempting a POST.
  if (saveStatus && !await loadSelection(true)) return;
  const selection = readSelection();
  const blob = new Blob([JSON.stringify(selection, null, 2) + '\n'], {type: 'application/json'});
  const href = URL.createObjectURL(blob);
  const link = document.createElement('a');
  link.href = href;
  link.download = `designx-review-${selection.source_revision.slice(0, 12)}.json`;
  link.click();
  setTimeout(() => URL.revokeObjectURL(href), 1000);
});
const dialog = document.getElementById('preview');
const fullImage = dialog.querySelector('img');
for (const button of document.querySelectorAll('.page')) {
  button.addEventListener('click', () => {
    const image = button.querySelector('img');
    fullImage.src = image.src;
    fullImage.alt = image.alt;
    dialog.showModal();
  });
}
dialog.querySelector('button').addEventListener('click', () => dialog.close());
