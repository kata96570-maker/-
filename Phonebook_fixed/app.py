"""Phonebook+ — телефонный справочник (учебная практика №2)."""
import csv
import re
import sys
import tkinter as tk
from pathlib import Path
from tkinter import filedialog, messagebox, ttk
import core

ROOT = Path(__file__).parent
MASK = "--demo" in sys.argv  # скрывает личные данные для скриншотов
COLS = [("id", "ID", 70), ("fio", "ФИО", 300), ("phone", "Телефон", 200), ("sex", "Пол", 45),
        ("born", "Дата рожд.", 95), ("category", "Категория", 100), ("msg", "Сообщ.", 60)]


def view(r):
    fio, phone = r["fio"], ", ".join("+" + p for p in r["phones"])
    born = r["born"].strftime("%d.%m.%Y") if r["born"] else ""
    if MASK:
        fio = " ".join(w[0] + "***" for w in fio.split())
        phone = ", ".join("+7*******" + p[-3:] for p in r["phones"])
        born = "**.**." + born[-4:] if born else ""
    return (r["id"], fio, phone, r["sex"], born, r["category"], len(r["messages"]) or "")


class App(tk.Tk):
    def __init__(self):
        super().__init__()
        self.title("Phonebook+ — телефонный справочник")
        self.geometry("1150x650")
        self.icon = tk.PhotoImage(file=ROOT / "icon.png")
        self.iconphoto(True, self.icon)
        self.data, self.info = core.load(ROOT / "data")
        self.query = tk.StringVar()
        self.category = tk.StringVar(value="Все")
        self.only_issues = tk.BooleanVar()
        bar = ttk.Frame(self, padding=8)
        bar.pack(fill="x")
        ttk.Label(bar, text="Поиск:").pack(side="left")
        ttk.Entry(bar, textvariable=self.query, width=30).pack(side="left", padx=6)
        box = ttk.Combobox(bar, textvariable=self.category, state="readonly", width=12,
                           values=["Все", "Мужчина", "Женщина", "Семейный", "Неизвестно"])
        box.pack(side="left")
        ttk.Checkbutton(bar, text="Только с ошибками", variable=self.only_issues,
                        command=self.refresh).pack(side="left", padx=8)
        ttk.Button(bar, text="Статистика", command=self.stats).pack(side="right")
        ttk.Button(bar, text="Экспорт CSV", command=self.export).pack(side="right", padx=6)
        ttk.Button(bar, text="Без привязки", command=self.unmatched).pack(side="right")
        self.status = ttk.Label(self, padding=4)
        self.status.pack(side="bottom", fill="x")
        self.details = tk.Text(self, height=10, wrap="word", state="disabled")
        self.details.pack(side="bottom", fill="x", padx=8)
        self.table = ttk.Treeview(self, columns=[c[0] for c in COLS], show="headings")
        for key, title, width in COLS:
            self.table.heading(key, text=title, command=lambda k=key: self.sort(k))
            self.table.column(key, width=width)
        self.table.tag_configure("bad", background="#fff1d6", foreground="black")
        self.table.pack(fill="both", expand=True, padx=8, pady=4)
        self.table.bind("<<TreeviewSelect>>", self.show)
        self.query.trace_add("write", lambda *_: self.refresh())
        box.bind("<<ComboboxSelected>>", lambda _: self.refresh())
        self.order, self.reverse = "fio", False
        self.refresh()

    def filtered(self):
        q = self.query.get().lower().strip()
        out = []
        digits = ""
        if re.fullmatch(r"[\d\s+()\-]+", q):  # запрос похож на номер телефона
            digits = re.sub(r"\D", "", q)
            if digits.startswith("8") and len(digits) > 1:
                digits = "7" + digits[1:]
        for r in self.data:
            hay = " ".join([r["id"], r["fio"], *r["phones"], *r["messages"]]).lower()
            if q and q not in hay and not (digits and any(digits in p for p in r["phones"])):
                continue
            if self.category.get() not in ("Все", r["category"]):
                continue
            if self.only_issues.get() and not r["issues"]:
                continue
            out.append(r)
        key = {"phone": "phones", "msg": "messages"}.get(self.order, self.order)
        def value(r):
            if key == "messages":
                return len(r[key])
            if key == "id":
                return int(r[key]) if r[key].isdigit() else 0
            return str(r[key] or "")

        filled = sorted((r for r in out if r[key]), key=value, reverse=self.reverse)
        return filled + [r for r in out if not r[key]]  # пустые всегда внизу

    def sort(self, key):
        self.reverse = key == self.order and not self.reverse
        self.order = key
        self.refresh()

    def refresh(self):
        self.table.delete(*self.table.get_children())
        self.shown = self.filtered()
        for n, r in enumerate(self.shown):
            self.table.insert("", "end", iid=str(n), values=view(r), tags=("bad",) if r["issues"] else ())
        self.status["text"] = (f"Показано {len(self.shown)} из {len(self.data)}. "
                               f"Сообщений: {self.info['messages']}, без привязки: {self.info['unmatched']}")

    def show(self, _=None):
        if not self.table.selection():
            return
        r = self.shown[int(self.table.selection()[0])]
        msgs = "\n".join(r["messages"]) or "нет"
        if MASK and r["messages"]:
            msgs = "[текст скрыт в демо-режиме]"
        text = f"Замечания: {'; '.join(r['issues']) or 'нет'}\n\nСообщения в поддержку:\n{msgs}"
        self.details["state"] = "normal"
        self.details.delete("1.0", "end")
        self.details.insert("1.0", text)
        self.details["state"] = "disabled"

    def unmatched(self):
        win = tk.Toplevel(self)
        win.title("Сообщения без привязки к абоненту")
        box = tk.Text(win, width=110, height=30, wrap="word")
        box.pack(fill="both", expand=True)
        texts = self.info["unmatched_texts"]
        box.insert("1.0", "[тексты скрыты в демо-режиме]" if MASK else "\n\n".join(texts))
        box["state"] = "disabled"

    def stats(self):
        ages, cats = core.statistics(self.data)
        lines = ["По возрасту:", *[f"  {k}: {v}" for k, v in ages.items()],
                 "", "По категориям:", *[f"  {k}: {v}" for k, v in cats.items()]]
        messagebox.showinfo("Статистика", "\n".join(lines))

    def export(self):
        path = filedialog.asksaveasfilename(defaultextension=".csv", filetypes=[("CSV", "*.csv")])
        if not path:
            return
        with open(path, "w", newline="", encoding="utf-8-sig") as f:
            w = csv.writer(f, delimiter=";")
            w.writerow([c[1] for c in COLS] + ["Замечания", "Текст сообщений"])
            for r in self.shown:
                w.writerow([*view(r), "; ".join(r["issues"]), "" if MASK else " | ".join(r["messages"])])


if __name__ == "__main__":
    try:
        App().mainloop()
    except FileNotFoundError as e:
        messagebox.showerror("Нет файла", f"Положите phones.xlsx, fio.xlsx, messages.xlsx в папку data.\n{e}")
