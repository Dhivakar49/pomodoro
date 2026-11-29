# 🎯 FocusAI - Pomodoro Timer with AI-Powered Study Assistant

A modern, feature-rich Pomodoro timer application with AI-powered document analysis, task management, and productivity analytics.

![Python](https://img.shields.io/badge/Python-3.11-blue)
![Django](https://img.shields.io/badge/Django-5.2-green)
![License](https://img.shields.io/badge/License-MIT-yellow)

## ✨ Features

### 🍅 Pomodoro Timer
- Customizable focus sessions (25/5/15 minutes)
- Visual progress ring with smooth animations
- Session tracking and statistics
- Task integration for focused work

### ✅ Task Management
- Create and organize tasks
- Set priorities (High/Medium/Low)
- Due date tracking
- Pomodoro count per task
- Progress visualization

### 📄 AI-Powered Document Analysis & RAG Chat
- Upload PDF, DOCX, and TXT files (with 10 MB size limit and format validation)
- Automatic text extraction (`PyPDF2` and `python-docx`)
- Local AI-generated summaries using Ollama (`llama3.2:3b`)
- Interactive vertical-card quiz generation
- Persistent vector indexing with ChromaDB and Ollama embeddings (`nomic-embed-text`, 768 dimensions)
- Multi-turn **Ask Your Documents (RAG)** chat interface with source citations, follow-up query rewriting, and document/owner isolation
- Complete document library management with synchronized database, media, and ChromaDB vector cleanup

### 📊 Analytics Dashboard
- Total sessions completed
- Focused time tracking
- Task completion statistics
- Visual productivity trends

### 🎨 Modern UI/UX
- Dark glassmorphic design
- Gradient accents and smooth animations
- Fully responsive (mobile-friendly)
- Professional typography

## 🚀 Quick Start

### Prerequisites
- Python 3.11+
- pip package manager
- [Ollama](https://ollama.com/) installed and running locally for AI summarization, quiz generation, embeddings, and RAG chat:
  ```bash
  ollama pull llama3.2:3b
  ollama pull nomic-embed-text
  ollama serve
  ```
- (Optional) PostgreSQL for production

### Local Development

1. **Clone the repository**
```bash
git clone https://github.com/Dhivakar49/pomodoro.git
cd pomodoro
```

2. **Create virtual environment**
```bash
python -m venv venv
source venv/bin/activate  # On Windows: venv\Scripts\activate
```

3. **Install dependencies**
```bash
pip install -r requirements.txt
```

4. **Set up environment variables**
```bash
cp .env.example .env
# Edit .env and add your API keys
```

5. **Run migrations**
```bash
python manage.py migrate
```

6. **Create superuser (optional)**
```bash
python manage.py createsuperuser
```

7. **Start development server**
```bash
python manage.py runserver
```

8. **Open in browser**
```
http://127.0.0.1:8000
```

## 🌐 Deploy to Render

See [RENDER_DEPLOYMENT.md](RENDER_DEPLOYMENT.md) for complete deployment instructions.

**Quick Deploy:**
1. Create PostgreSQL database on Render
2. Create Web Service connected to this repo
3. Set environment variables (SECRET_KEY, DATABASE_URL, OPENAI_API_KEY)
4. Deploy! ✨

## 📁 Project Structure

```
pomodoro/
├── ai_engine/              # AI & RAG processing modules
│   ├── chunker.py          # Boundary-aware text chunking
│   ├── embedder.py         # Ollama nomic-embed-text embedding service
│   ├── ollama_client.py    # Local Ollama HTTP client & health check
│   ├── prompts.py          # Grounded AI & RAG prompt templates
│   ├── quiz_generator.py   # Quiz generation logic
│   ├── rag_evaluator.py    # RAG retrieval & answer evaluation suite
│   ├── rag_service.py      # Multi-turn RAG question-answering service
│   ├── summarizer.py       # Text summarization
│   ├── text_extractor.py   # PDF/DOCX/TXT text extraction
│   └── vector_store.py     # Persistent ChromaDB vector store
├── analytics/              # Analytics app
├── backend/                # Django settings & root URLs
├── chroma_db/              # Persistent local ChromaDB storage (git-ignored)
├── documents/              # Document management & RAG API endpoints
├── frontend/               # Templates & static files
│   ├── static/
│   │   ├── css/           # Styles
│   │   └── js/            # JavaScript
│   └── templates/         # HTML templates
├── media/                  # User uploads (git-ignored)
├── pomodoro/              # Pomodoro timer app
├── tasks/                 # Task management app
├── .env.example           # Environment template
├── .gitignore            # Git ignore rules
├── build.sh              # Render build script
├── manage.py             # Django management
├── Procfile              # Process file
├── render.yaml           # Render configuration
├── RENDER_DEPLOYMENT.md  # Render deployment & Ollama/ChromaDB hosting guide
├── requirements.txt      # Python dependencies
└── README.md            # This file
```

## 🔧 Configuration

### Environment Variables

| Variable | Description | Default / Example |
|----------|-------------|-------------------|
| `SECRET_KEY` | Django secret key | Required in production |
| `DEBUG` | Debug mode (`True` locally, `False` in production) | `False` |
| `ALLOWED_HOSTS` | Comma-separated allowed hosts | `localhost,127.0.0.1` |
| `DATABASE_URL` | PostgreSQL connection string (Render production) | SQLite (`db.sqlite3`) locally |
| `AI_PROVIDER` | Active AI backend | `ollama` |
| `OLLAMA_BASE_URL` | Base URL for Ollama server | `http://127.0.0.1:11434` |
| `OLLAMA_MODEL` | Ollama generation model | `llama3.2:3b` |
| `OLLAMA_EMBED_MODEL` | Ollama embedding model (768-dim) | `nomic-embed-text` |
| `CHROMA_DB_DIR` | Persistent ChromaDB directory path | `<BASE_DIR>/chroma_db` |
| `CHROMA_COLLECTION_NAME` | ChromaDB collection name | `focusai_documents` |
| `RAG_MAX_DISTANCE` | Maximum cosine distance threshold for RAG retrieval | `0.48` |

> **Hosted Deployment Note:** On Render, `localhost:11434` refers to the Render container itself, not your local machine. Core productivity features (Authentication, Dashboard, Pomodoro Timer, Tasks, Analytics, and Document Upload/Text Extraction) work out-of-the-box on Render, while AI features (Summary, Quiz, Embeddings, and RAG Chat) require `OLLAMA_BASE_URL` to point to a reachable remote Ollama instance. See [RENDER_DEPLOYMENT.md](RENDER_DEPLOYMENT.md) for full details.

### Database

**Development:** SQLite (default)
**Production:** PostgreSQL (via DATABASE_URL)

## 🛠️ Technology Stack

**Backend:**
- Django 5.2
- Django REST Framework
- PostgreSQL / SQLite
- Gunicorn

**Frontend:**
- HTML5, CSS3, JavaScript
- Modern CSS (Glassmorphism)
- Vanilla JS (no frameworks)

**AI/ML & Vector Search:**
- Ollama (`llama3.2:3b` for generation, `nomic-embed-text` for 768-dim embeddings)
- ChromaDB (Persistent vector database with cosine distance search)
- PyPDF2 & python-docx (PDF/DOCX/TXT document extraction)
- Legacy optional fallbacks: OpenAI GPT API / Hugging Face Inference API

**Deployment:**
- Render (Platform)
- WhiteNoise (Static files)
- dj-database-url (Database config)

## 📸 Screenshots

### Timer Dashboard
Modern Pomodoro timer with task selection and progress tracking.

### Task Management
Organize tasks with priorities, due dates, and Pomodoro counts.

### Document Analysis
Upload documents and get AI-generated summaries and quizzes.

### Analytics
Track your productivity with detailed statistics.

## 🤝 Contributing

Contributions are welcome! Please feel free to submit a Pull Request.

1. Fork the project
2. Create your feature branch (`git checkout -b feature/AmazingFeature`)
3. Commit your changes (`git commit -m 'Add some AmazingFeature'`)
4. Push to the branch (`git push origin feature/AmazingFeature`)
5. Open a Pull Request

## 📝 License

This project is licensed under the MIT License - see the LICENSE file for details.

## 👨‍💻 Author

**Dhivakar**
- GitHub: [@Dhivakar49](https://github.com/Dhivakar49)

## 🙏 Acknowledgments

- Pomodoro Technique by Francesco Cirillo
- Design inspiration from modern productivity apps
- AI capabilities powered by OpenAI and Hugging Face

## 📞 Support

For issues and questions:
- Open an [Issue](https://github.com/Dhivakar49/pomodoro/issues)
- Check [RENDER_DEPLOYMENT.md](RENDER_DEPLOYMENT.md) for deployment help

---

Made with ❤️ and ☕ by Dhivakar
