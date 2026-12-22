"""Вакансии -> строгий JSON. LLM (по желанию) + fallback на ключевых словах."""
from __future__ import annotations
import html, json, logging, os, re, ssl, sys, time, uuid
import urllib.parse, urllib.request
from collections import defaultdict
from pathlib import Path
from typing import Callable, Literal, Optional
from pydantic import BaseModel, ConfigDict

LLM = Callable[[str, str], str]  # (system, user) -> текст ответа; таймаут задаётся внутри
PROMPT = (Path(__file__).parent / "system_prompt.txt").read_text(encoding="utf-8")

class Strict(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)

class Quote(Strict):
    quote: str
class Skill(Strict):
    name: str
    quote: str
class Format(Strict):
    value: Literal["office", "remote", "hybrid"]
    quote: str
class Flag(Strict):
    value: bool
    quote: str
class Extraction(Strict):
    responsibilities: list[Quote]
    hard_skills: list[Skill]
    soft_skills: list[Skill]
    education: list[Quote]
    work_format: Optional[Format]
    entry_level: Optional[Flag]

# ---------- словари (расширяйте под свои отрасли) ----------
HARD = {"Python": r"\bpython\b", "SQL": r"\bsql\b", "Excel": r"\bexcel\b|эксель",
        "Git": r"\bgit\b", "JavaScript": r"\bjavascript\b", "HTML/CSS": r"\bhtml\b|\bcss\b",
        "Figma": r"\bfigma\b", "1С": r"\b1[сc]\b", "Английский язык": r"английск\w+|\benglish\b",
        "Работа с ПК": r"(?:пользовател\w+|владение) (?:пк|компьютер\w*)"}
SOFT = {"Коммуникация": r"коммуникабельн\w*|общительн\w*|грамотн\w+ реч\w*",
        "Ответственность": r"ответственн(?:ость|ый|ая)", "Внимательность": r"внимательн\w*",
        "Обучаемость": r"обучаем\w*|желани\w+ (?:учиться|развиваться)",
        "Работа в команде": r"работ\w+ в команде|командн\w+ работ\w*"}
TASKS = {"Общение с клиентами": r"клиент|покупател|гост[еяь]|звонк",
         "Данные и документы": r"данны|документ|таблиц|отч[её]т",
         "Разработка и тестирование": r"разработ|код|тестир|баг",
         "Контент и дизайн": r"контент|макет|дизайн|соцсет|текст",
         "Товар, заказы, доставка": r"товар|заказ|склад|достав|выкладк"}
NO_EXP = r"без опыта|опыт(?: работы)? не (?:требуется|обязателен|нужен)|нет опыта|noexperience|стаж[её]р"
NEEDS_EXP = r"опыт[^.\n]{0,40}?\bот\s*(?:\d|года|полугода)|\bот\s*\d[^.\n]{0,15}(?:лет|года?)\s+опыт|between\d|morethan"

def has(p: str, s: str) -> bool:
    return re.search(p, s, re.I) is not None

def norm(s: str) -> str:
    return " ".join(s.lower().replace("ё", "е").split())

def clean(s: str) -> str:
    s = re.sub(r"(?i)<br\s*/?>|</(p|li|div|h\d|ul|ol)>", "\n", s or "")
    return html.unescape(re.sub(r"<[^>]+>", " ", s)).strip()

def canonical(name: str, table: dict[str, str]) -> str:
    return next((k for k, p in table.items() if has(p, name)), name.strip())

def entry_flag(v: dict) -> Optional[Flag]:
    exp = v.get("experience", "")
    if has(r"от\s*\d|\d\s*[-–]\s*\d|более\s*\d|between\d|morethan", exp):
        return Flag(value=False, quote=exp)  # структурное поле главнее текста
    fields = [exp, v.get("title", ""), *v["description"].splitlines()]
    for p, value in ((NEEDS_EXP, False), (NO_EXP, True)):  # требование опыта приоритетнее
        for f in fields:
            if f and has(p, f):
                return Flag(value=value, quote=f.strip())
    return None

# ---------- fallback ----------
def by_keywords(v: dict) -> Extraction:
    section, tasks, edu, hard, soft = None, [], [], {}, {}
    for raw in re.split(r"\n+|(?<=[.;!?])\s+", v["description"]):
        line = raw.strip(" \t-•*—")
        head = re.match(r"(?i)(обязанности|задачи|что делать|требования|мы ожидаем|условия|мы предлагаем|будет плюсом)\s*:?\s*", line)
        if head and (head.end() == len(line) or ":" in head.group()):
            word = head[1].lower()
            section = "tasks" if word in ("обязанности", "задачи", "что делать") else "other"
            line = line[head.end():]
        if not line:
            continue
        if section == "tasks":
            tasks.append(Quote(quote=line))
        if has(r"образовани|студент|школьник|выпускник|\b[1-6] курс", line):
            edu.append(Quote(quote=line))
        if has(r"не (?:требуется|нужно|обязательн)|научим|обучим", line):
            continue  # отрицание или обещание обучить — не требование
        for table, found in ((HARD, hard), (SOFT, soft)):
            for name, p in table.items():
                if has(p, line):
                    found.setdefault(name, Skill(name=name, quote=line))
    fmt = None
    for f in [v.get("schedule", ""), *v["description"].splitlines()]:
        for value, p in (("hybrid", r"гибридн"), ("remote", r"удал[её]нн|удал[её]нк"), ("office", r"в офисе|офисн\w+ формат")):
            if not fmt and has(p, f) and not has(r"\bне\b|\bбез\b", f):
                fmt = Format(value=value, quote=f.strip())
    return Extraction(responsibilities=tasks, hard_skills=list(hard.values()),
                      soft_skills=list(soft.values()), education=edu,
                      work_format=fmt, entry_level=entry_flag(v))

# ---------- LLM + проверка цитат ----------
def verify(e: Extraction, v: dict) -> tuple[Extraction, int]:
    """Отбрасывает всё, что не подтверждается исходным текстом."""
    desc = norm(v["description"])
    meta = [norm(v.get(k, "")) for k in ("title", "experience", "schedule")]
    dropped = 0
    def ok(q: str, extra: bool = False) -> bool:
        q = norm(q)
        return len(q) > 1 and (q in desc or (extra and any(q in m for m in meta)))
    def keep(items, test):
        nonlocal dropped
        good = [i for i in items if test(i)]
        dropped += len(items) - len(good)
        return good
    def named(table):
        return lambda s: ok(s.quote) and (norm(s.name) in norm(s.quote) or has(table.get(canonical(s.name, table), r"(?!)"), s.quote))
    e.responsibilities = keep(e.responsibilities, lambda i: ok(i.quote))
    e.education = keep(e.education, lambda i: ok(i.quote))
    e.hard_skills = keep(e.hard_skills, named(HARD))
    e.soft_skills = keep(e.soft_skills, named(SOFT))
    for field in ("work_format", "entry_level"):
        item = getattr(e, field)
        if item and not ok(item.quote, extra=True):
            setattr(e, field, None)
            dropped += 1
    rule = entry_flag(v)
    if rule and rule.value is False:  # явное требование опыта сильнее мнения модели
        e.entry_level = rule
    return e, dropped

def extract(v: dict, llm: Optional[LLM]) -> tuple[Extraction, str, int]:
    if llm:
        payload = json.dumps({k: v.get(k, "") for k in ("title", "description", "experience", "schedule")}, ensure_ascii=False)
        for _ in range(2):
            try:
                text = re.sub(r"^```(?:json)?|```$", "", llm(PROMPT, payload).strip()).strip()
                e, dropped = verify(Extraction.model_validate_json(text), v)
                return e, "llm", dropped
            except Exception as err:
                logging.warning("LLM failed for %s: %s", v["url"], err)
    return by_keywords(v), "keywords", 0

# ---------- GigaChat ----------
def gigachat_llm() -> Optional[LLM]:
    """None, если ключ не задан: тогда работает поиск по ключевым словам."""
    key = os.getenv("GIGACHAT_AUTH_KEY")
    if not key:
        return None
    ctx = ssl.create_default_context()
    if os.getenv("GIGACHAT_CA_BUNDLE"):  # корневой сертификат Минцифры
        ctx.load_verify_locations(os.environ["GIGACHAT_CA_BUNDLE"])
    token = {"value": "", "until": 0.0}

    def post(url: str, body: bytes, headers: dict) -> dict:
        req = urllib.request.Request(url, data=body, headers={"Accept": "application/json", **headers})
        with urllib.request.urlopen(req, timeout=30, context=ctx) as r:
            return json.load(r)

    def call(system: str, user: str) -> str:
        if time.time() > token["until"]:
            body = urllib.parse.urlencode({"scope": os.getenv("GIGACHAT_SCOPE", "GIGACHAT_API_PERS")}).encode()
            data = post("https://ngw.devices.sberbank.ru:9443/api/v2/oauth", body,
                        {"Authorization": f"Basic {key}", "RqUID": str(uuid.uuid4()),
                         "Content-Type": "application/x-www-form-urlencoded"})
            token.update(value=data["access_token"], until=time.time() + 25 * 60)  # живёт 30 минут
        body = json.dumps({"model": os.getenv("GIGACHAT_MODEL", "GigaChat"), "temperature": 0.01,
                           "messages": [{"role": "system", "content": system},
                                        {"role": "user", "content": user}]}).encode()
        data = post("https://api.giga.chat/v1/chat/completions", body,
                    {"Authorization": f"Bearer {token['value']}", "Content-Type": "application/json"})
        return data["choices"][0]["message"]["content"]
    return call

# ---------- агрегация: только код, поэтому URL не выдумываются ----------
def group(pairs) -> list[dict]:
    g = defaultdict(set)
    for name, url in pairs:
        g[name].add(url)
    return [{"name": n, "count": len(u), "source_urls": sorted(u)}
            for n, u in sorted(g.items(), key=lambda x: (-len(x[1]), x[0]))]

def task_types(rows) -> list[dict]:
    return group((canonical(q["quote"], TASKS) if any(has(p, q["quote"]) for p in TASKS.values()) else "Прочее", r["url"])
                 for r in rows for q in r["responsibilities"])

def skills(rows, key, table) -> list[dict]:
    return group((canonical(s["name"], table), r["url"]) for r in rows for s in r[key])

def steps(rows: list[dict]) -> list[dict]:
    entry = [r for r in rows if r["entry_level"] and r["entry_level"]["value"]]
    base, scope = (entry, "без опыта") if len(entry) >= 3 else (rows, "всей выборки")
    out = [{"action": f"Освоить «{s['name']}» и сделать небольшой пример для портфолио",
            "basis": "sample", "explanation": f"{s['count']} из {len(base)} вакансий ({scope})",
            "source_urls": s["source_urls"]}
           for s in skills(base, "hard_skills", HARD)[:5] if s["count"] >= 2]
    for action in ("Составить резюме на 1 страницу с учебными проектами и волонтёрством",
                   "Для каждого проекта описать задачу, свой вклад и результат"):
        out.append({"action": action, "basis": "heuristic",
                    "explanation": "Общая рекомендация, не вывод по выборке", "source_urls": []})
    return out

def run(vacancies: list[dict], llm: Optional[LLM] = None, llm_limit: Optional[int] = None) -> dict:
    rows, seen, failures, used_llm = [], set(), 0, llm
    for src in vacancies:
        if src["url"] in seen:
            continue
        seen.add(src["url"])
        v = {**src, "description": clean(src.get("description", ""))}
        current = used_llm if llm_limit is None or len(rows) < llm_limit else None
        e, method, dropped = extract(v, current)
        if current:
            failures = 0 if method == "llm" else failures + 1
            if failures >= 3:
                used_llm = None  # circuit breaker
        rows.append({"url": v["url"], "title": v.get("title", ""), "schedule": v.get("schedule") or None,
                     "experience": v.get("experience") or None, "method": method,
                     "dropped_unverified": dropped, **e.model_dump()})
    entry = [r for r in rows if r["entry_level"] and r["entry_level"]["value"]]
    return {
        "meta": {"total": len(rows), "by_llm": sum(r["method"] == "llm" for r in rows),
                 "small_sample_warning": len(rows) < 10},
        "vacancies": rows,
        "groups": {"hard_skills": skills(rows, "hard_skills", HARD),
                   "soft_skills": skills(rows, "soft_skills", SOFT),
                   "task_types": task_types(rows)},
        "no_experience": {"count": len(entry), "source_urls": [r["url"] for r in entry],
                          "typical_tasks": task_types(entry),
                          "unknown_experience_count": sum(r["entry_level"] is None for r in rows)},
        "preparation_steps": steps(rows),
    }

if __name__ == "__main__":
    path = Path(sys.argv[1]) if len(sys.argv) > 1 else Path(__file__).with_name("vacancies.json")
    if not path.is_file():
        sys.exit(f"Файл не найден: {path}\nЗапуск: python {Path(__file__).name} vacancies.json")
    data = json.loads(path.read_text(encoding="utf-8"))
    print(json.dumps(run(data, llm=gigachat_llm()), ensure_ascii=False, indent=2))