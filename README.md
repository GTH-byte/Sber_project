# Профессия под микроскопом

Веб-приложение анализирует вакансии «Работы России» для школьников и студентов.

## Запуск

```bash
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
python app.py
```

Откройте http://localhost:8765

## Файлы

- `app.py`: загрузка вакансий, зарплаты, веб-интерфейс
- `Pipeline.py`: навыки, задачи и шаги подготовки
- `system_prompt.txt`: промпт для LLM (пока LLM не подключена)
