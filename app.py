import json, re, html, statistics as st, urllib.request, urllib.parse, pathlib, datetime, mimetypes
from collections import Counter
from http.server import ThreadingHTTPServer, BaseHTTPRequestHandler

REGIONS={"27":"Хабаровский край","25":"Приморский край","28":"Амурская область","65":"Сахалинская область","14":"Якутия","41":"Камчатский край","49":"Магаданская область","79":"Еврейская АО","77":"Москва"}
SKILLS={"Python":r"python|питон","SQL":r"\bsql\b|postgres|mysql","1С":r"\b1[сc]\b","JavaScript":r"javascript|\bjs\b|react|vue","Java":r"\bjava\b","Git":r"\bgit\b","Linux":r"linux","Сети":r"\bсет(ей|и|евы)|tcp/ip","Excel / MS Office":r"excel|ms office|офисн\w+ программ","Уверенный ПК":r"\bпк\b|компьютер","Коммуникация":r"коммуникаб|общени|переговор","Ответственность":r"ответствен","Внимательность":r"внимател","Работа в команде":r"команд","Английский язык":r"английск","Водительские права":r"водительск|категори\w+ [bвcс]\b","Документооборот":r"документ","Медкнижка":r"медицинск\w+ книж|медкниж","Продажи":r"продаж","Чтение чертежей":r"черт[её]ж"}
ROOT=pathlib.Path(__file__).resolve().parent
CACHE=ROOT / "cache"
TEMPLATES_DIR=ROOT / "templates"
STATIC_DIR=ROOT / "static"

def clean(s): return re.sub(r"\s+"," ",html.unescape(re.sub(r"<[^>]+>","\n" if False else " ",str(s or "")))).strip()
def num(x):
    try: return float(x or 0)
    except (ValueError,TypeError): return 0

def normalize(v):
    req=v.get("requirement") or {}
    duty=clean(v.get("duty"))
    extra=" ".join(clean(json.dumps(v.get(k),ensure_ascii=False)) for k in ("skills","requirement","qualification") if v.get(k))
    text=" ".join([duty,extra,clean(v.get("requirements")),clean(v.get("term_text"))])
    lo,hi=num(v.get("salary_min")),num(v.get("salary_max"))
    exp=req.get("experience")
    all_text=(text+" "+clean(v.get("salary"))).lower()
    tax="на руки" if re.search(r"на руки|после (вычета|налог)",all_text) else "до налогов" if re.search(r"до (вычета|налог)|гросс|gross",all_text) else "налог не указан"
    return {"title":clean(v.get("job-name")),"company":clean((v.get("company") or {}).get("name")),"url":v.get("vac_url") or "",
      "lo":lo,"hi":hi,"cur":str(v.get("currency") or "руб"),"tax":tax,"exp":None if exp in (None,"") else num(exp),
      "edu":clean(req.get("education")) or "не указано","schedule":clean(v.get("schedule")) or "не указан",
      "format":"удалённо (по тексту)" if re.search(r"удал[её]нн",all_text) else "не указан",
      "employment":clean(v.get("employment")) or "не указана","duty":duty,
      "req_text":"\n".join(filter(None,[clean(req.get("qualification")),clean(v.get("qualification")),clean(v.get("requirements"))])),
      "skills":[n for n,p in SKILLS.items() if re.search(p,text.lower())]}

def salary(v):
    """(сумма, None) или (None, причина исключения)"""
    vals=[x for x in (v["lo"],v["hi"]) if x>0]
    if not vals: return None,"зарплата не указана"
    if "руб" not in v["cur"].lower(): return None,"другая валюта"
    if re.search("частичн|неполн|стажир",(v["employment"]+v["schedule"]).lower()): return None,"неполная занятость или стажировка"
    s=sum(vals)/len(vals)
    if not 15000<=s<=1500000: return None,"подозрительная сумма (вероятно, другой период)"
    return s,None

def get(path):
    errors=[]
    for base in ("http://","https://","http://"):
        try:
            u=base+"opendata.trudvsem.ru/api/v1/"+path
            with urllib.request.urlopen(urllib.request.Request(u,headers={"User-Agent":"Mozilla/5.0","Accept":"application/json"}),timeout=60) as r:
                return json.load(r)
        except Exception as e:
            errors.append(f"{base} {type(e).__name__}: {e}"); print("Ошибка запроса:",errors[-1],flush=True)
    raise RuntimeError("; ".join(errors))

def fetch(q,code):
    out=[]
    for page in range(3):
        try: d=get(f"vacancies/region/{code}00000000000?"+urllib.parse.urlencode({"text":q,"limit":20,"offset":page}))
        except Exception:
            if out: break
            raise
        part=(d.get("results") or {}).get("vacancies") or []
        out+=[x["vacancy"] for x in part]
        if len(part)<20: break
    return out

def demo():
    rows=[(60,80,0),(90,0,1),(0,0,0),(70,70,0),(120,180,3),(0,95,1),(55,65,0),(100,140,2),(0,0,3),(80,110,1),(150,200,5),(45,0,0)]
    duties=["Разработка и сопровождение программ. Написание SQL-запросов","Доработка конфигураций 1С. Консультирование пользователей","Тестирование и исправление ошибок. Работа с Git в команде"]
    return [{"job-name":f"Программист (ДЕМО {i+1})","company":{"name":"Вымышленная компания"},"salary_min":a*1000,"salary_max":b*1000,"currency":"руб","requirement":{"experience":e,"education":["Высшее","Среднее профессиональное"][i%2]},"duty":duties[i%3],"schedule":["Полный рабочий день","Гибкий график"][i%4==3],"employment":"Полная занятость"} for i,(a,b,e) in enumerate(rows)]

def analyze(q,code):
    f=CACHE/(re.sub(r"\W+","_",q.lower())+f"_{code}.json")
    if f.exists():
        day=datetime.date.fromtimestamp(f.stat().st_mtime).strftime("%d.%m.%Y")
        return build(q,json.loads(f.read_text(encoding="utf-8")),f"Сохранённая выборка «Работа России» от {day} (не живой запрос)")
    try:
        raw=fetch(q,code); mode="Живые данные: «Работа России»"
        if raw:
            CACHE.mkdir(exist_ok=True); f.write_text(json.dumps(raw,ensure_ascii=False),encoding="utf-8")
    except Exception as e:
        if q.lower()=="программист" and code=="27": raw=demo(); mode="ДЕМОНСТРАЦИОННЫЙ РЕЖИМ: вымышленные данные, это не рынок труда"
        else: return {"error":f"Источник недоступен, сохранённой выборки нет Причина: {e}"}
    return build(q,raw,mode)

try: import Pipeline
except Exception as err: Pipeline=None; print("Пайплайн отключён:",err)

def pipeline(vs):
    rows=[{"url":v["url"] or f"local:{i}","title":v["title"],"description":"Обязанности:\n"+v["duty"]+"\nТребования:\n"+v.get("req_text",""),"schedule":v["schedule"],
           "experience":"" if v["exp"] is None else "Нет опыта" if v["exp"]==0 else f"от {v['exp']:g} лет"} for i,v in enumerate(vs)]
    return Pipeline.run(rows, llm=Pipeline.gigachat_llm(), llm_limit=10)  # LLM только для первых 10: быстрее и дешевле

def build(q,raw,mode):
    stems=[w[:max(4,len(w)-2)] for w in q.lower().split()]
    seen={}
    for r in raw:
        v=normalize(r)
        if all(s in v["title"].lower() for s in stems): seen[v["url"] or v["title"]+v["company"]]=v
    vs=list(seen.values()); groups={}
    for v in vs:
        s,why=salary(v); v["counted"]=why or f"в расчёте: {s:,.0f} ₽ ({v['tax']})"
        if s: groups.setdefault(v["tax"],[]).append(s)
    top=lambda items:Counter(items).most_common(10)
    skills=top(s for v in vs for s in v["skills"])
    duties=top(d.strip(" -•").capitalize() for v in vs for d in set(re.split(r"[.;•]\s*",v["duty"])) if len(d.strip())>15)
    tips=[{"text":f"Освоить: {n} (есть в {c} из {len(vs)} вакансий)","urls":[v["url"] for v in vs if n in v["skills"] and v["url"]][:3]} for n,c in skills[:5]]
    res={"mode":mode,"found":len(raw),"used":len(vs),"paid":sum(v["lo"]>0 or v["hi"]>0 for v in vs),
      "stats":{k:{"n":len(a),"мин":min(a),"макс":max(a),"среднее":st.mean(a),"медиана":st.median(a)} for k,a in groups.items()},
      "noexp":sum(v["exp"]==0 for v in vs),"expu":sum(v["exp"] is None for v in vs),
      "lists":{"Что предстоит делать":duties,"Частые навыки и требования":skills,"Образование":top(v["edu"] for v in vs),"График":top(v["schedule"] for v in vs),"Формат работы":top(v["format"] for v in vs),"Занятость":top(v["employment"] for v in vs)},
      "tips":tips,"vacancies":vs}
    if Pipeline and vs:
        try:
            p=pipeline(vs)
            res["mode"]+=f" · GigaChat разобрал вакансий: {p['meta']['by_llm']} из {len(vs)}"
            res["lists"]["Навыки (пайплайн)"]=[(g["name"],g["count"]) for g in p["groups"]["hard_skills"]+p["groups"]["soft_skills"]]
            res["lists"]["Типы задач (пайплайн)"]=[(g["name"],g["count"]) for g in p["groups"]["task_types"]]
            res["tips"]+=[{"text":f"{t['action']} ({t['explanation']})","urls":[u for u in t["source_urls"] if u.startswith("http")][:3]} for t in p["preparation_steps"] if t["basis"]=="heuristic"]
        except Exception as err: print("Ошибка пайплайна:",err)
    return res

PAGE="""<!doctype html><meta charset=utf-8><meta name=viewport content="width=device-width,initial-scale=1"><title>Профессия под микроскопом</title>
<style>body{font:16px/1.5 Verdana,sans-serif;max-width:900px;margin:auto;padding:16px;background:#eef4f3;color:#12332f}h1{font:700 2rem Georgia,serif}input,select,button{font:inherit;padding:10px;margin:4px 0;border:2px solid #12332f;border-radius:4px}button{background:#12332f;color:#fff;cursor:pointer}section{background:#fff;border-radius:50% 50% 8px 8px/24px 24px 8px 8px;padding:24px;margin:16px 0}a{color:#08665a}.x{overflow-x:auto}td,th{border-bottom:1px solid #bcd;padding:6px;text-align:left;vertical-align:top}.w{background:#ffe9a8;padding:8px}</style>
<h1>Профессия под микроскопом</h1><p>Что на самом деле требуют работодатели в вашем регионе.</p>
<input id=q value="программист" aria-label="Профессия"> <select id=r aria-label="Регион">OPTS</select> <button id=b>Проанализировать</button><div id=o></div>
<script>
const e=s=>String(s).replace(/[&<>"]/g,c=>'&#'+c.charCodeAt(0)+';'),m=n=>Math.round(n).toLocaleString('ru')+' ₽',a=(u,t)=>/^https?:/.test(u)?`<a href="${e(u)}" target=_blank rel=noopener>${t}</a>`:'';
b.onclick=async()=>{if(!q.value.trim())return;o.textContent='Собираю вакансии…';let d;try{d=await(await fetch('/api?'+new URLSearchParams({q:q.value.trim(),r:r.value}))).json()}catch{d={error:'Сервер не отвечает'}}
if(d.error){o.textContent=d.error;return}
o.innerHTML=`<p class=w>${e(d.mode)}</p><section><h2>Изучено вакансий: ${d.used}</h2><p>Получено ${d.found}, отобрано по названию ${d.used}. С указанной оплатой: ${d.paid}. Без опыта: ${d.noexp}, опыт не указан: ${d.expu}.</p>${d.used<10?'<p class=w>Меньше 10 вакансий: выводы ненадёжны.</p>':''}
<h3>Зарплата в месяц</h3>${Object.entries(d.stats).map(([k,s])=>`<p><b>${k}</b> (${s.n} вак.): от ${m(s['мин'])} до ${m(s['макс'])}, медиана <b>${m(s['медиана'])}</b>, среднее ${m(s['среднее'])}</p>`).join('')||'<p>Нет сопоставимых зарплат.</p>'}
<small>Правила: вилка даёт середину; если есть только «от» или «до», берётся эта граница. Пропуски, другая валюта, неполная занятость, суммы вне 15 тыс. – 1,5 млн ₽ не считаются. Суммы «на руки», «до налогов» и без указания налога не смешиваются. Период принят месячным.</small></section>
<section>${Object.entries(d.lists).map(([k,l])=>`<h3>${k}</h3><ul>${l.map(([n,c])=>`<li>${e(n)}: ${c}</li>`).join('')}</ul>`).join('')}</section>
<section><h3>Шаги подготовки</h3><ol>${d.tips.map(t=>`<li>${e(t.text)} ${t.urls.map((u,i)=>a(u,'источник '+(i+1))).join(', ')}</li>`).join('')}</ol><p>Это выборка одного портала, а не весь рынок труда.</p></section>
${[['Без опыта',v=>v.exp===0],['С опытом',v=>v.exp>0],['Опыт не указан',v=>v.exp===null]].map(([h,f])=>`<section class=x><h3>${h}</h3><table><tr><th>Вакансия<th>Опыт, лет<th>Расчёт зарплаты</tr>${d.vacancies.filter(f).map(v=>`<tr><td>${a(v.url,e(v.title))||e(v.title)}<br><small>${e(v.company)}</small><td>${v.exp??'—'}<td>${e(v.counted)}`).join('')}</table></section>`).join('')}`}
</script>"""

class H(BaseHTTPRequestHandler):
    def send_body(self, status, body, content_type):
        data = body.encode("utf-8") if isinstance(body, str) else body
        self.send_response(status)
        self.send_header("Content-Type", content_type)
        self.send_header("Content-Length", str(len(data)))
        self.send_header("X-Content-Type-Options", "nosniff")
        self.end_headers()
        self.wfile.write(data)

    def do_GET(self):
        u = urllib.parse.urlparse(self.path)
        p = urllib.parse.parse_qs(u.query)

        # API аналитики оставляем прежним: GET /api?q=...&r=...
        if u.path == "/api":
            code = p.get("r", ["27"])[0]
            q = p.get("q", [""])[0].strip()[:80]
            result = analyze(q, code) if q and code in REGIONS else {
                "error": "Введите профессию и регион"
            }
            body = json.dumps(result, ensure_ascii=False)
            self.send_body(200, body, "application/json; charset=utf-8")
            return

        # Главная страница из templates/index.html
        if u.path in ("/", "/index.html"):
            index_path = TEMPLATES_DIR / "index.html"
            try:
                page = index_path.read_text(encoding="utf-8")
            except FileNotFoundError:
                self.send_body(
                    500,
                    "Не найден файл templates/index.html",
                    "text/plain; charset=utf-8"
                )
                return

            options = "".join(
                f'<option value="{html.escape(str(code), quote=True)}">'
                f'{html.escape(name)}</option>'
                for code, name in REGIONS.items()
            )
            page = page.replace("{{REGION_OPTIONS}}", options)
            self.send_body(200, page, "text/html; charset=utf-8")
            return

        # CSS, JavaScript и другие файлы из static/
        if u.path.startswith("/static/"):
            relative_path = urllib.parse.unquote(u.path[len("/static/"):])
            requested_path = (STATIC_DIR / relative_path).resolve()
            static_root = STATIC_DIR.resolve()

            # Не разрешаем выходить за пределы папки static/
            try:
                requested_path.relative_to(static_root)
            except ValueError:
                self.send_body(403, "Доступ запрещён", "text/plain; charset=utf-8")
                return

            if not requested_path.is_file():
                self.send_body(404, "Файл не найден", "text/plain; charset=utf-8")
                return

            content_type, _ = mimetypes.guess_type(str(requested_path))
            content_type = content_type or "application/octet-stream"

            try:
                file_data = requested_path.read_bytes()
            except OSError:
                self.send_body(500, "Не удалось прочитать файл", "text/plain; charset=utf-8")
                return

            if content_type.startswith("text/") or content_type in (
                "application/javascript",
                "application/json"
            ):
                content_type += "; charset=utf-8"

            self.send_body(200, file_data, content_type)
            return

        self.send_body(404, "Страница не найдена", "text/plain; charset=utf-8")

if __name__ == "__main__":
    import webbrowser
    url = "http://localhost:8765"
    server = ThreadingHTTPServer(("127.0.0.1", 8765), H)  # сначала занимаем порт
    print("Сайт открыт:", url, "(остановить: Ctrl+C)")
    webbrowser.open(url)                                   # потом открываем вкладку
    server.serve_forever()