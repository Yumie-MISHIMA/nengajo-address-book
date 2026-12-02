"""Exercise registration, editing, CSV export, and reopening with fake data."""
import csv
import tempfile
import tkinter as tk
from pathlib import Path
from tkinter import ttk
from unittest.mock import patch

import app


def check(root, folder, reopen):
    frame = root.winfo_children()[0]
    children = frame.winfo_children()
    table = next(widget for widget in children if isinstance(widget, ttk.Treeview))
    if reopen:
        assert len(table.get_children()) == 1
        assert table.item(table.get_children()[0], "values") == ("山田 花子", "012-3456", "東京都架空区二丁目")
        return

    entries = [widget for parent in children for widget in parent.winfo_children()
               if isinstance(widget, ttk.Entry)]
    buttons = [widget for parent in children for widget in parent.winfo_children()
               if isinstance(widget, ttk.Button)]

    def click(label):
        next(button for button in buttons if button.cget("text") == label).invoke()

    for entry, value in zip(entries, ("山田 花子", "０１２３４５６", "東京都架空区一丁目")):
        entry.insert(0, value)
    click("住所録に登録")
    table.selection_set(table.get_children()[0])
    click("選択行を修正")
    entries[2].delete(0, "end")
    entries[2].insert(0, "東京都架空区二丁目")
    click("修正を保存")
    output = folder / "sample.csv"
    with patch.object(app.filedialog, "asksaveasfilename", return_value=str(output)):
        click("CSVに保存")
    with output.open(encoding="utf-8-sig", newline="") as file:
        rows = list(csv.reader(file))
    assert rows == [["氏名", "郵便番号", "住所"], ["山田 花子", "012-3456", "東京都架空区二丁目"]]


if __name__ == "__main__":
    with tempfile.TemporaryDirectory() as temp:
        folder = Path(temp)
        for reopen in (False, True):
            def run(root):
                try:
                    check(root, folder, reopen)
                finally:
                    root.destroy()

            with (patch.object(tk.Tk, "mainloop", run),
                  patch.object(app.messagebox, "showwarning", side_effect=AssertionError("unexpected validation warning")),
                  patch.object(app.messagebox, "showerror", side_effect=AssertionError("unexpected error dialog"))):
                app.main(folder)
    print("Registration, edit, CSV, and reopening: PASS")
