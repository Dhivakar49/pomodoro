# FocusAI — Local Development & Render Deployment Guide

This guide explains how FocusAI runs in **Local Development** versus **Hosted Render Deployment**, including requirements for the local Ollama LLM (`llama3.2:3b`), `nomic-embed-text` embeddings, and persistent ChromaDB vector storage.

---

## 1. Architecture & Feature Availability Matrix

| Feature | Local Development (`127.0.0.1:8000`) | Render Hosted Web Service (`onrender.com`) | Notes |
| :--- | :---: | :---: | :--- |
| **Dashboard & Pomodoro Timer** | ✅ Full Support | ✅ Full Support | Backed by SQLite locally / PostgreSQL on Render |
| **Task & Subject Management** | ✅ Full Support | ✅ Full Support | Priorities, due dates, Pomodoro tracking |
| **Productivity Analytics** | ✅ Full Support | ✅ Full Support | Session, minute, and completed task metrics |
| **Document Upload & Text Extraction** | ✅ Full Support | ✅ Full Support | Extracts text from `.pdf`, `.docx`, and `.txt` |
| **User & Session Ownership Isolation** | ✅ Full Support | ✅ Full Support | Scoped via `Document.user` and `Document.session_key` |
| **AI Summaries & Quizzes (`llama3.2:3b`)** | ✅ Full Support (Local Ollama) | ⚠️ Requires Remote `OLLAMA_BASE_URL` | Render containers cannot access your PC's `localhost:11434` |
| **ChromaDB Indexing (`nomic-embed-text`)** | ✅ Full Support (Persistent Disk) | ⚠️ Requires Remote `OLLAMA_BASE_URL` + Persistent Disk | Render Free tier uses an ephemeral filesystem across deploys |
| **Multi-turn RAG Chat (`/api/rag/ask/`)** | ✅ Full Support | ⚠️ Requires Remote `OLLAMA_BASE_URL` | Gracefully reports connection error if Ollama is unreachable |

> **Important:** A hosted Render container runs on Render's cloud servers. Setting `OLLAMA_BASE_URL=http://127.0.0.1:11434` on Render points to the Render container itself—**not** your local computer. If no Ollama server is reachable from Render, document uploads and text extraction will still succeed and save to the database, while AI summarization, quiz generation, and RAG chat will return a clean, graceful "Ollama server is unreachable" message without crashing the application.

---

## 2. Local Development Setup (Recommended for Full AI + RAG)

1. **Install and start Ollama locally:**
   ```bash
   ollama serve
   ollama pull llama3.2:3b
   ollama pull nomic-embed-text
   ```
2. **Configure `.env` in the project root:**
   ```dotenv
   DEBUG=True
   SECRET_KEY=replace-with-a-secure-secret-key
   OLLAMA_BASE_URL=http://127.0.0.1:11434
   OLLAMA_MODEL=llama3.2:3b
   OLLAMA_EMBED_MODEL=nomic-embed-text
   CHROMA_COLLECTION_NAME=focusai_documents
   RAG_MAX_DISTANCE=0.48
   ```
3. **Install dependencies and run migrations:**
   ```bash
   pip install -r requirements.txt
   python manage.py migrate
   python manage.py runserver
   ```
4. **Access FocusAI:**
   Open `http://127.0.0.1:8000/uploads/` to upload PDF/DOCX/TXT notes, generate summaries & interactive quizzes, and ask multi-turn questions in **Ask Your Documents**.

---

## 3. Deploying to Render

### Step 1: PostgreSQL Database
1. In the [Render Dashboard](https://dashboard.render.com/), create a **PostgreSQL** instance (`focusai-db`).
2. Copy the **Internal Database URL**.

### Step 2: Web Service Configuration
- **Build Command**: `./build.sh`
- **Start Command**: `gunicorn backend.wsgi:application`

### Step 3: Environment Variables on Render

| Variable | Required | Value / Description |
| :--- | :---: | :--- |
| `PYTHON_VERSION` | Yes | `3.11.0` |
| `DEBUG` | Yes | `False` |
| `SECRET_KEY` | Yes | Long random Django secret key |
| `DATABASE_URL` | Yes | Render PostgreSQL Internal Database URL |
| `OLLAMA_BASE_URL` | Optional | Public/private URL of a remote Ollama server reachable by Render (defaults to `http://127.0.0.1:11434`) |
| `OLLAMA_MODEL` | Optional | `llama3.2:3b` |
| `OLLAMA_EMBED_MODEL` | Optional | `nomic-embed-text` |
| `CHROMA_DB_DIR` | Optional | Path to mounted persistent disk (e.g. `/var/data/chroma_db`); defaults to `<BASE_DIR>/chroma_db` |
| `RAG_MAX_DISTANCE` | Optional | `0.48` (cosine distance cutoff for RAG chunk relevance) |

### Step 4: Enabling Remote AI & Persistent Vector Storage on Render (Optional)
- **Remote Ollama Inference**: To use AI summarization, quizzes, and RAG on Render, host an Ollama instance with `llama3.2:3b` and `nomic-embed-text` on a cloud VM/GPU instance (or expose a dedicated Ollama host over a secure tunnel) and set `OLLAMA_BASE_URL` on Render to that endpoint URL.
- **Persistent ChromaDB Storage**: Render's Free Web Service tier resets the local filesystem on redeploy/restart. To persist uploaded media files and the ChromaDB SQLite/HNSW index across restarts on Render, attach a **Render Persistent Disk** (e.g., mounted at `/var/data`) and set `CHROMA_DB_DIR=/var/data/chroma_db`.
