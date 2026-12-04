"use strict";

const storageKey = "nengajo-address-book.contacts.v1";
const form = document.querySelector("#entry");
const photo = document.querySelector("#photo");
const preview = document.querySelector("#preview");
const scan = document.querySelector("#scan");
const vertical = document.querySelector("#vertical");
const result = document.querySelector("#result");
const raw = document.querySelector("#raw");
const save = document.querySelector("#save");
const exportButton = document.querySelector("#export");
const list = document.querySelector("#contacts");
const scanStatus = document.querySelector("#scan-status");
const entryStatus = document.querySelector("#entry-status");
const bookStatus = document.querySelector("#book-status");
let contacts = [];
let editingId = null;
let previewUrl;
let enginePromise;

function normalizePostal(value) {
  return value.normalize("NFKC").trim().replace(/^〒\s*/, "")
    .match(/^([0-9]{3})\s*[-‐−]?\s*([0-9]{4})$/)?.slice(1).join("-") ?? "";
}

function extract(text) {
  const lines = text.normalize("NFKC").split(/\r?\n/).map(line => line.trim()).filter(Boolean);
  const postal = lines.join("\n").match(/(?<![0-9])([0-9]{3})\s*[-‐−]?\s*([0-9]{4})(?![0-9])/);
  const addressIndex = lines.findIndex(line =>
    /東京都|北海道|(?:京都|大阪)府|[一-龯]{2,3}県|[一-龯]+[市区郡]/.test(line.replace(/\s+/g, "")));
  const address = addressIndex < 0 ? "" : lines[addressIndex].replace(/\s+/g, "");
  const name = lines.find((line, index) => index !== addressIndex && line.endsWith("様"))
    ?.replace(/\s*様$/, "") || (addressIndex < 0 ? "" : lines.slice(addressIndex + 1)
    .find(line => /^[一-龯ぁ-んァ-ヶ々\s]{2,20}$/.test(line))) || "";
  return { name, postal: postal?.slice(1).join("-") ?? "", address };
}

function fillFields({ name = "", postal = "", address = "" } = {}) {
  form.elements.namedItem("name").value = name;
  form.elements.namedItem("postal").value = postal;
  form.elements.namedItem("address").value = address;
}

function clearForm() {
  editingId = null;
  fillFields();
  save.textContent = "住所録に登録";
  entryStatus.textContent = "";
}

function renderContacts() {
  list.replaceChildren();
  exportButton.disabled = contacts.length === 0;
  bookStatus.textContent = contacts.length ? `${contacts.length}件登録済み` : "登録はまだありません。";
  for (const contact of contacts) {
    const item = document.createElement("li");
    const name = document.createElement("strong");
    const address = document.createElement("p");
    const edit = document.createElement("button");
    name.textContent = contact.name;
    address.textContent = `〒${contact.postal}\n${contact.address}`;
    edit.type = "button";
    edit.textContent = "修正";
    edit.setAttribute("aria-label", `${contact.name}さんの情報を修正`);
    edit.addEventListener("click", () => {
      editingId = contact.id;
      fillFields(contact);
      save.textContent = "修正を保存";
      form.elements.namedItem("name").focus();
      entryStatus.textContent = "入力欄を修正して保存してください。";
    });
    item.append(name, address, edit);
    list.append(item);
  }
}

function readContacts() {
  return JSON.parse(localStorage.getItem(storageKey) ?? "[]");
}

function refreshContacts() {
  try {
    contacts = readContacts();
    renderContacts();
  } catch {
    bookStatus.textContent = "住所録を読み込めませんでした。ブラウザーの保存設定を確認してください。";
  }
}

form.addEventListener("submit", event => {
  event.preventDefault();
  const fields = new FormData(form);
  const name = fields.get("name").trim();
  const postal = normalizePostal(fields.get("postal"));
  const address = fields.get("address").trim();
  if (!name || !postal || !address) {
    entryStatus.textContent = "氏名・住所と、123-4567形式の郵便番号を入力してください。";
    return;
  }
  try {
    const latest = readContacts();
    const contact = { id: editingId ?? crypto.randomUUID(), name, postal, address };
    const next = editingId === null ? [...latest, contact] :
      latest.map(row => row.id === editingId ? contact : row);
    localStorage.setItem(storageKey, JSON.stringify(next));
    contacts = next;
    clearForm();
    renderContacts();
    entryStatus.textContent = "保存しました。";
  } catch {
    entryStatus.textContent = "保存できませんでした。ブラウザーの保存設定や空き容量を確認してください。";
  }
});

document.querySelector("#clear").addEventListener("click", clearForm);
window.addEventListener("storage", event => {
  if (event.key === storageKey || event.key === null) refreshContacts();
});

function csvCell(value) {
  const safe = /^[=+\-@]/.test(value.trimStart()) ? "'" + value : value;
  return '"' + safe.replace(/"/g, '""') + '"';
}

exportButton.addEventListener("click", () => {
  const rows = [["氏名", "郵便番号", "住所"], ...contacts.map(row => [row.name, row.postal, row.address])];
  const csv = "\uFEFF" + rows.map(row => row.map(csvCell).join(",")).join("\r\n") + "\r\n";
  const url = URL.createObjectURL(new Blob([csv], { type: "text/csv;charset=utf-8" }));
  const link = document.createElement("a");
  link.href = url;
  link.download = "nengajo-address-book.csv";
  document.body.append(link);
  link.click();
  link.remove();
  setTimeout(() => URL.revokeObjectURL(url), 60_000);
});

photo.addEventListener("change", () => {
  if (previewUrl) URL.revokeObjectURL(previewUrl);
  const file = photo.files[0];
  previewUrl = file ? URL.createObjectURL(file) : undefined;
  if (previewUrl) preview.src = previewUrl;
  else preview.removeAttribute("src");
  preview.hidden = !file;
  result.hidden = true;
  raw.textContent = "";
  scanStatus.textContent = "";
});

function loadEngine() {
  enginePromise ??= new Promise((resolve, reject) => {
    const script = document.createElement("script");
    script.src = "https://cdn.jsdelivr.net/npm/tesseract.js@6.0.1/dist/tesseract.min.js";
    script.onload = () => resolve(window.Tesseract);
    script.onerror = () => {
      script.remove();
      enginePromise = undefined;
      reject(new Error("OCR engine unavailable"));
    };
    document.head.append(script);
  });
  return enginePromise;
}

scan.addEventListener("click", async () => {
  if (!photo.files[0]) {
    scanStatus.textContent = "先に写真を選んでください。";
    return;
  }
  const controls = [scan, photo, vertical, ...form.elements];
  controls.forEach(control => { control.disabled = true; });
  list.inert = true;
  result.hidden = true;
  raw.textContent = "";
  scanStatus.textContent = "読み取りを準備しています…";
  let worker;
  try {
    await preview.decode();
    const scale = Math.min(1, 2400 / Math.max(preview.naturalWidth, preview.naturalHeight));
    const image = document.createElement("canvas");
    image.width = Math.max(1, Math.round(preview.naturalWidth * scale));
    image.height = Math.max(1, Math.round(preview.naturalHeight * scale));
    const context = image.getContext("2d", { alpha: false });
    context.fillStyle = "white";
    context.fillRect(0, 0, image.width, image.height);
    context.drawImage(preview, 0, 0, image.width, image.height);
    const engine = await loadEngine();
    const language = vertical.checked ? "jpn_vert" : "jpn";
    // Language download failures are reported through errorHandler during startup.
    worker = await new Promise((resolve, reject) => {
      engine.createWorker(language, engine.OEM.LSTM_ONLY, { errorHandler: reject }).then(resolve, reject);
    });
    await worker.setParameters({
      tessedit_pageseg_mode: vertical.checked ? engine.PSM.SINGLE_BLOCK_VERT_TEXT : engine.PSM.SINGLE_BLOCK,
    });
    scanStatus.textContent = "読み取り中…";
    const { data: { text } } = await worker.recognize(image);
    raw.textContent = text;
    result.hidden = !text.trim();
    if (!text.trim()) {
      scanStatus.textContent = "文字が見つかりませんでした。写真の向きや切り抜きを確認してください。";
      return;
    }
    clearForm();
    fillFields(extract(text));
    scanStatus.textContent = "写真と見比べ、差出人情報を確認してください。";
  } catch {
    scanStatus.textContent = "読み取れませんでした。通信状況を確認し、JPEGやPNGの写真でお試しください。";
  } finally {
    try {
      await worker?.terminate();
    } finally {
      controls.forEach(control => { control.disabled = false; });
      list.inert = false;
    }
  }
});

refreshContacts();
