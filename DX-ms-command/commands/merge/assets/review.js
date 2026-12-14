
const controls = Array.from(document.querySelectorAll('select[data-template-id]'), select => {
  const reason = select.closest('article').querySelector('.reason');
  return {select, reason, input: reason.querySelector('textarea')};
});
const count = document.querySelector('output');
const approveAll = document.getElementById('approve-all');
const saveStatus = document.getElementById('save-status');
const retrySave = document.getElementById('retry-save');
let version = null;
let saveTimer;
let saving = false;
let pending = false;

function updateCount() {
  const accepted = controls.filter(({select}) => select.value === 'accepted').length;
  const rejected = controls.filter(({select}) => select.value === 'rejected').length;
  count.textContent = `接受 ${accepted} 项 · 拒绝 ${rejected} 项 · 未审核 ${controls.length - accepted - rejected} 项`;
}
for (const {select, reason, input} of controls) {
  select.value = '';
  input.value = '';
  select.disabled = Boolean(saveStatus);
  select.addEventListener('change', () => {
    reason.hidden = !select.value;
    updateCount();
    queueSave();
  });
  input.addEventListener('input', () => queueSave(250));
}
updateCount();
approveAll.disabled = Boolean(saveStatus) || controls.length === 0;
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
  const {selected_ids, rejected_ids} = readSelection();
  saveStatus.textContent = selected_ids.length || rejected_ids.length
    ? '已保存。审核完成后，在聊天里回复「继续」「continue」或你所用语言的对应表达。'
    : '还没有已保存的审核决定。';
}

async function loadSelection() {
  try {
    const response = await fetch('selection');
    if (!response.ok) throw new Error('Could not load saved review');
    const state = await response.json();
    version = state.version;
    const selection = state.selection;
    for (const {select, reason, input} of controls) {
      const id = select.dataset.templateId;
      if (selection?.selected_ids.includes(id)) select.value = 'accepted';
      if (selection?.rejected_ids?.includes(id)) select.value = 'rejected';
      input.value = selection?.reasons?.[id] || '';
      reason.hidden = !select.value;
      select.disabled = false;
    }
    approveAll.disabled = controls.length === 0;
    updateCount();
    showSaved();
  } catch {
    saveStatus.textContent = '读取审核决定失败。请重新加载审核页。';
  }
}

function queueSave(delay = 0) {
  if (version === null) return;
  pending = true;
  saveStatus.textContent = '正在保存审核决定…';
  retrySave.hidden = true;
  clearTimeout(saveTimer);
  saveTimer = setTimeout(saveSelection, delay);
}

async function saveSelection() {
  if (saving || !pending || version === null) return;
  pending = false;
  saving = true;
  try {
    const response = await fetch('selection', {
      method: 'POST',
      headers: {'Content-Type': 'application/json'},
      body: JSON.stringify({version, selection: readSelection()})
    });
    if (response.status === 409) {
      version = null;
      saveStatus.textContent = '另一标签页已保存更新。请重新加载后再修改。';
      return;
    }
    if (!response.ok) throw new Error('Could not save selection');
    version = (await response.json()).version;
    if (!pending) showSaved();
  } catch {
    pending = true;
    saveStatus.textContent = '审核决定未保存。请重试。';
    retrySave.hidden = false;
    return;
  } finally {
    saving = false;
  }
  if (pending) queueSave();
}

if (saveStatus) {
  retrySave.addEventListener('click', () => queueSave());
  loadSelection();
}

document.getElementById('export').addEventListener('click', () => {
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
