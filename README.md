# Local ChatGPT + RAG

Полностью локальный аналог ChatGPT на твоём стеке: **FastAPI + React + Qdrant + Ollama**.
Умеет вести диалог со стримингом ответов, хранит историю чатов, позволяет переключать
модели и — главное — **искать информацию по загруженным документам** (RAG) с указанием источников.

```
┌──────────┐   /api    ┌──────────┐  embeddings/chat  ┌──────────────┐
│ Frontend │ ────────▶ │ Backend  │ ────────────────▶ │ Ollama (host)│
│  React   │  (nginx)  │ FastAPI  │                   └──────────────┘
└──────────┘           │          │  vectors ┌──────────┐
                       │          │ ───────▶ │  Qdrant  │
                       └──────────┘          └──────────┘
```

## Возможности

- 💬 Чат со стримингом ответов (SSE), как в ChatGPT
- 📚 RAG по документам: **PDF, DOCX, TXT, MD, код (py/js/ts/…), CSV, JSON, веб-страницы по URL**
- 🔎 Ответы с цитированием источников `[1] [2]` и просмотром фрагментов
- 🗂 История диалогов, переименование и удаление
- 🔀 Переключение модели прямо в интерфейсе (тянет список из `ollama list`)
- 🎚 Тумблер «Поиск по документам» — можно общаться и без RAG
- 🐳 Всё в Docker Compose, векторы в Qdrant, метаданные в SQLite

## Требования

- Docker + Docker Compose
- **Ollama, запущенный на хост-машине** с нужными моделями:

```bash
ollama pull qwen2.5-coder-14b-q4km:latest   # чат (у тебя уже есть)
ollama pull nomic-embed-text:latest         # эмбеддинги (у тебя уже есть)
```

Убедись, что Ollama слушает на всех интерфейсах, чтобы контейнер до него достучался:

```bash
# в systemd: /etc/systemd/system/ollama.service.d/override.conf
Environment="OLLAMA_HOST=0.0.0.0:11434"
# затем:
sudo systemctl daemon-reload && sudo systemctl restart ollama
```

## Запуск

```bash
cd full_rag
docker compose up --build
```

Открой **http://localhost:3000**

| Сервис    | URL                          |
|-----------|------------------------------|
| Frontend  | http://localhost:3000        |
| Backend   | http://localhost:8000/docs   |
| Health    | http://localhost:8000/api/health |
| Qdrant    | http://localhost:6333/dashboard |

## Как пользоваться

1. Нажми **«📄 Документы»** внизу слева.
2. Перетащи файлы или добавь URL веб-страницы. Статус меняется `⏳ обработка → ✅ N фрагментов`.
3. Задавай вопросы — если включён тумблер «Поиск по документам», ответ будет опираться
   на найденные фрагменты, а под ответом появится блок **«Источники»**.

## Настройка (backend/.env или переменные в docker-compose.yml)

| Переменная         | Назначение                              | По умолчанию |
|--------------------|-----------------------------------------|--------------|
| `CHAT_MODEL`       | Модель для чата                         | qwen2.5-coder-14b-q4km:latest |
| `EMBED_MODEL`      | Модель эмбеддингов                      | nomic-embed-text:latest |
| `EMBED_DIM`        | Размерность эмбеддингов                 | 768 |
| `CHUNK_SIZE`       | Размер фрагмента (символы)              | 900 |
| `CHUNK_OVERLAP`    | Перекрытие фрагментов                   | 150 |
| `TOP_K`            | Сколько фрагментов извлекать            | 5 |
| `SCORE_THRESHOLD`  | Минимальная косинусная близость         | 0.25 |

> ⚠️ Если меняешь `EMBED_MODEL` на модель с другой размерностью — поправь `EMBED_DIM`
> и удали коллекцию Qdrant (том `qdrant_data`), иначе размерности не совпадут.

## Структура проекта

```
full_rag/
├── docker-compose.yml
├── backend/
│   ├── Dockerfile
│   ├── requirements.txt
│   └── app/
│       ├── main.py                 # FastAPI + CORS + роутеры
│       ├── core/
│       │   ├── config.py           # настройки (pydantic-settings)
│       │   └── db.py               # SQLite: чаты, сообщения, документы
│       ├── services/
│       │   ├── ollama_client.py    # эмбеддинги + стриминг чата
│       │   ├── vector_store.py     # Qdrant
│       │   ├── document_loader.py  # PDF/DOCX/CSV/JSON/код/URL
│       │   ├── chunker.py          # разбивка на фрагменты
│       │   └── rag.py              # оркестрация RAG
│       ├── api/
│       │   ├── chat.py             # /api/chat (SSE)
│       │   ├── conversations.py    # /api/conversations
│       │   ├── documents.py        # /api/documents (upload/url/delete)
│       │   └── models.py           # /api/models
│       └── models/schemas.py
└── frontend/
    ├── Dockerfile · nginx.conf · vite.config.js
    └── src/
        ├── App.jsx                 # состояние, стриминг
        ├── api/client.js           # REST + парсер SSE
        └── components/             # Sidebar, Message, Sources, ChatInput, DocumentsPanel
```

## Как это работает (RAG)

1. **Загрузка** → текст извлекается по типу файла → режется на перекрывающиеся фрагменты.
2. **Индексация** → каждый фрагмент → эмбеддинг (`nomic-embed-text`) → Qdrant (косинус).
3. **Запрос** → эмбеддинг вопроса → top-K ближайших фрагментов (с порогом близости).
4. **Генерация** → фрагменты подставляются в системный промпт как пронумерованный контекст;
   модель отвечает и ссылается на источники `[1] [2]`, которые показываются под ответом.

## Диагностика

- **`host.docker.internal` не резолвится / нет ответа от Ollama** — на Linux это решается
  строкой `extra_hosts: host.docker.internal:host-gateway` (уже прописано) + `OLLAMA_HOST=0.0.0.0`.
- **Ошибка размерности в Qdrant** — модель эмбеддингов не совпадает с `EMBED_DIM`. Удали том
  `qdrant_data` (`docker compose down -v`) и подними заново.
- **Документ завис в «обработке»** — открой логи: `docker compose logs -f backend`.
```
