"""Загрузка, проверка и объединение данных (без интерфейса)."""
import re
from collections import Counter, defaultdict
from datetime import date, datetime
from pathlib import Path
from openpyxl import load_workbook

AGE_GROUPS = [(0, 17, "до 18"), (18, 25, "18–25"), (26, 35, "26–35"),
              (36, 45, "36–45"), (46, 60, "46–60"), (61, 200, "старше 60")]


def rows(path):
    wb = load_workbook(path, read_only=True, data_only=True)
    return [r for r in wb.active.iter_rows(values_only=True) if any(r)]


def text(v):
    return " ".join(str(v).split()) if v is not None else ""


def norm_phone(v):
    """Возвращает номер вида 7XXXXXXXXXX или None."""
    d = re.sub(r"\D", "", text(v))
    if len(d) == 11 and d[0] == "8":
        d = "7" + d[1:]
    elif len(d) == 10 and d[0] == "9":
        d = "7" + d
    return d if re.fullmatch(r"7\d{10}", d) else None


def gender_by_name(fio):
    last = fio.lower().split()[-1] if fio else ""
    if last.endswith(("вна", "чна", "кызы")):
        return "Ж"
    if last.endswith(("вич", "ьич", "оглы")) or last in ("ильич", "кузьмич", "лукич", "никитич"):
        return "М"
    return ""


def gender_by_surname(fio):
    """Запасная проверка, когда отчество не распознано."""
    words = fio.lower().split()
    for w in (words[-1:] + words[:1] if len(words) > 2 else words[:1]):
        if w.endswith(("ова", "ева", "ина", "ая")):
            return "Ж"
        if w.endswith(("ов", "ев", "ин", "ий")):
            return "М"
    return ""


def age(born, today=None):
    t = today or date.today()
    return t.year - born.year - ((t.month, t.day) < (born.month, born.day))


def age_group(a):
    return next((n for lo, hi, n in AGE_GROUPS if a is not None and lo <= a <= hi), "неизвестно")


def load(folder):
    folder = Path(folder)
    phones, bad = defaultdict(set), defaultdict(set)
    ids = {}
    for r in rows(folder / "phones.xlsx")[1:]:
        i = text(r[0])
        ids[i] = None
        raw = text(r[1])
        if raw:
            p = norm_phone(raw)
            (phones if p else bad)[i].add(p or raw)
    people = defaultdict(dict)
    for r in rows(folder / "fio.xlsx")[1:]:
        i, fio = text(r[0]), text(r[1])
        ids[i] = None
        sex = text(r[2]).upper()
        born = r[3].date() if isinstance(r[3], datetime) else None
        if fio or sex or born:
            people[i][(fio, born)] = sex
    messages = [text(r[0]) for r in rows(folder / "messages.xlsx")]  # заголовка нет
    by_phone = defaultdict(list)
    used = set()
    known = {p for s in phones.values() for p in s}
    for n, m in enumerate(messages):
        for found in re.findall(r"(?<!\d)(?:\+?[78])?[\s\-()]*9(?:[\s\-()]*\d){9}(?!\d)", m):
            p = norm_phone(found)
            if p in known and m not in by_phone[p]:
                by_phone[p].append(m)
                used.add(n)
    owners = defaultdict(set)
    for i, ps in phones.items():
        for p in ps:
            owners[p].update(people.get(i, {}))
    result = []
    for i in ids:
        persons = people.get(i) or {("", None): ""}
        for (fio, born), sex in persons.items():
            couple = " и " in fio  # два человека в одной записи
            by_patronymic = "" if couple else gender_by_name(fio)
            right = "" if couple else by_patronymic or gender_by_surname(fio)
            fixed = "" if couple else right or sex
            ps = sorted(phones.get(i, []))
            family = couple or len(persons) > 1 or any(len(owners[p]) > 1 for p in ps)
            issues = []
            if not fio: issues.append("нет ФИО")
            if not born: issues.append("нет даты рождения")
            if not ps: issues.append("нет корректного телефона")
            if bad.get(i): issues.append("некорректный номер: " + ", ".join(sorted(bad[i])))
            if right and sex != right: issues.append(f"пол исправлен: {sex or 'пусто'} → {right}")
            if right and not by_patronymic: issues.append("пол определён по фамилии, проверьте")
            if fio and not right and not couple: issues.append("пол не проверен")
            if len(persons) > 1: issues.append("один ID у разных людей")
            a = age(born) if born else None
            if a is not None and not 0 <= a <= 110:
                issues.append("неправдоподобный возраст")
                a = None
            category = ("Семейный" if family else
                        {"М": "Мужчина", "Ж": "Женщина"}.get(fixed, "Неизвестно"))
            result.append(dict(id=i, fio=fio, sex=fixed, born=born, age=a, phones=ps,
                               category=category, issues=issues,
                               messages=[m for p in ps for m in by_phone.get(p, [])]))
    info = {"messages": len(messages), "unmatched": len(messages) - len(used),
            "unmatched_texts": [m for n, m in enumerate(messages) if n not in used]}
    return result, info


def statistics(data):
    order = [g[2] for g in AGE_GROUPS] + ["неизвестно"]
    c = Counter(age_group(r["age"]) for r in data)
    return {g: c[g] for g in order}, Counter(r["category"] for r in data)
