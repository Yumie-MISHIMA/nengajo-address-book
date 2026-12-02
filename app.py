import csv
import io
import os
import re
import shutil
import sqlite3
import subprocess
import tkinter as tk
import unicodedata
from pathlib import Path
from tkinter import filedialog, messagebox, ttk


def extract(text):
    lines = [line.strip() for line in unicodedata.normalize("NFKC", text).splitlines() if line.strip()]
    postal = re.search(r"(?<!\d)(\d{3})\s*[-‐－]?\s*(\d{4})(?!\d)", "\n".join(lines))
    address_index = next(
        (index for index, line in enumerate(lines)
         if re.search(r"東京都|北海道|(?:京都|大阪)府|[一-龯]{2,3}県|[一-龯]+[市区郡]", re.sub(r"\s+", "", line))),
        None,
    )
    address = re.sub(r"\s+", "", lines[address_index]) if address_index is not None else ""
    name = next((re.sub(r"\s*様$", "", line) for index, line in enumerate(lines)
                 if line.endswith("様") and index != address_index), "")
    if not name and address_index is not None:
        after = lines[address_index + 1:]
        name = next((line for line in after if re.fullmatch(r"[一-龯ぁ-んァ-ヶ々\s]{2,20}", line)), "")
    return name, "-".join(postal.groups()) if postal else "", address


def export_csv(rows):
    output = io.StringIO(newline="")
    writer = csv.writer(output)
    writer.writerow(("氏名", "郵便番号", "住所"))
    for row in rows:
        writer.writerow(["'" + value if value.lstrip().startswith(("=", "+", "-", "@")) else value for value in row])
    return output.getvalue().encode("utf-8-sig")


def normalize_postal(value):
    value = unicodedata.normalize("NFKC", value).strip().removeprefix("〒").strip()
    match = re.fullmatch(r"([0-9]{3})\s*[-‐−]?\s*([0-9]{4})", value)
    return "-".join(match.groups()) if match else ""


def recognize(path, vertical):
    executable = shutil.which("tesseract")
    if not executable:
        executable = Path(os.environ.get("ProgramFiles", "C:/Program Files")) / "Tesseract-OCR/tesseract.exe"
    language = "jpn_vert" if vertical else "jpn"
    model_dir = Path(__file__).resolve().parent / "tessdata"
    model_options = ["--tessdata-dir", str(model_dir)] if (model_dir / f"{language}.traineddata").is_file() else []
    result = subprocess.run(
        [str(executable), path, "stdout", *model_options, "-l", language, "--psm", "5" if vertical else "6"],
        capture_output=True, check=True, timeout=60,
    )
    return result.stdout.decode("utf-8")


def main(data_dir=None):
    root = tk.Tk()
    root.title("年賀状住所録メーカー")
    root.geometry("800x610")
    frame = ttk.Frame(root, padding=20)
    frame.pack(fill="both", expand=True)
    ttk.Label(frame, text="年賀状住所録メーカー", font=("", 19, "bold")).pack(anchor="w")
    ttk.Label(frame, text="差出人部分を切り抜いた画像を選び、候補を確認して登録します。").pack(anchor="w", pady=8)
    controls = ttk.Frame(frame)
    controls.pack(fill="x")
    vertical = tk.BooleanVar()
    ttk.Checkbutton(controls, text="縦書き", variable=vertical).pack(side="right")
    raw = tk.Text(frame, height=5, wrap="word")
    raw.pack(fill="x", pady=8)
    fields = [tk.StringVar() for _ in range(3)]
    for label, field in zip(("氏名", "郵便番号", "住所"), fields):
        line = ttk.Frame(frame)
        line.pack(fill="x", pady=3)
        ttk.Label(line, text=label, width=12).pack(side="left")
        ttk.Entry(line, textvariable=field).pack(side="left", fill="x", expand=True)
    buttons = ttk.Frame(frame)
    buttons.pack(fill="x", pady=8)
    table = ttk.Treeview(frame, columns=("name", "postal", "address"), show="headings")
    for column, label, width in zip(table["columns"], ("氏名", "郵便番号", "住所"), (130, 100, 430)):
        table.heading(column, text=label)
        table.column(column, width=width)
    table.pack(fill="both", expand=True)
    status = tk.StringVar(value="画像は端末内で処理します。")
    ttk.Label(frame, textvariable=status).pack(anchor="w", pady=6)
    if data_dir is None:
        data_dir = Path(os.environ["LOCALAPPDATA"]) / "NengajoAddressBook"
    data_dir.mkdir(parents=True, exist_ok=True)
    database = sqlite3.connect(data_dir / "contacts.sqlite3")
    with database:
        database.execute("CREATE TABLE IF NOT EXISTS contacts (name TEXT, postal TEXT, address TEXT)")
    for row_id, *row in database.execute("SELECT rowid, name, postal, address FROM contacts ORDER BY rowid"):
        table.insert("", "end", iid=str(row_id), values=row)
    editing_id = None

    def reset_form():
        nonlocal editing_id
        editing_id = None
        for field in fields:
            field.set("")
        raw.delete("1.0", "end")
        register.configure(text="住所録に登録")

    def edit_row():
        nonlocal editing_id
        selected = table.selection()
        if not selected:
            status.set("修正する行を一覧から選んでください。")
            return
        reset_form()
        editing_id = selected[0]
        for field, value in zip(fields, table.item(editing_id, "values")):
            field.set(value)
        register.configure(text="修正を保存")
        status.set("入力欄で修正し、変更を保存してください。")

    def open_image():
        path = filedialog.askopenfilename(filetypes=[("画像", "*.jpg *.jpeg *.png *.tif *.tiff *.bmp")])
        if not path:
            return
        status.set("読み取り中…")
        root.update_idletasks()
        try:
            content = recognize(path, vertical.get())
        except (OSError, subprocess.SubprocessError):
            status.set("読み取りに失敗しました。Tesseractと日本語データを確認してください。")
            return
        if not content.strip():
            status.set("文字が見つかりませんでした。画像の向きや切り抜き範囲を確認してください。")
            return
        reset_form()
        raw.insert("1.0", content)
        for field, value in zip(fields, extract(content)):
            field.set(value)
        status.set("画像と照合して、差出人の情報を確認してください。")

    def add_row():
        row = [field.get().strip() for field in fields]
        row[1] = normalize_postal(row[1])
        if not all(row):
            messagebox.showwarning("入力確認", "氏名・住所と、123-4567形式の郵便番号を入力してください。")
            return
        try:
            with database:
                if editing_id is None:
                    cursor = database.execute("INSERT INTO contacts VALUES (?, ?, ?)", row)
                else:
                    database.execute("UPDATE contacts SET name=?, postal=?, address=? WHERE rowid=?", (*row, editing_id))
        except sqlite3.Error:
            messagebox.showerror("保存エラー", "住所録に書き込めませんでした。")
            return
        if editing_id is None:
            table.insert("", "end", iid=str(cursor.lastrowid), values=row)
        else:
            table.item(editing_id, values=row)
        reset_form()
        status.set("保存しました。CSVに書き出せます。")

    def save():
        rows = [table.item(item, "values") for item in table.get_children()]
        if not rows:
            status.set("先に差出人を登録してください。")
            return
        path = filedialog.asksaveasfilename(defaultextension=".csv", filetypes=[("CSV", "*.csv")])
        if path:
            try:
                Path(path).write_bytes(export_csv(rows))
            except OSError:
                messagebox.showerror("保存エラー", "書き込み可能なフォルダを選択してください。")
                return
            status.set(f"{len(rows)}件をCSVに保存しました。")

    ttk.Button(controls, text="画像を選んで読み取る", command=open_image).pack(side="left")
    register = ttk.Button(buttons, text="住所録に登録", command=add_row)
    register.pack(side="left")
    ttk.Button(buttons, text="選択行を修正", command=edit_row).pack(side="left", padx=6)
    ttk.Button(buttons, text="入力をクリア", command=reset_form).pack(side="left")
    ttk.Button(buttons, text="CSVに保存", command=save).pack(side="right")
    root.mainloop()
    database.close()


if __name__ == "__main__":
    main()
