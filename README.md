# Medical Report Intelligence System

An AI-powered platform for extracting, structuring, analyzing, and querying medical reports and trusted medical knowledge.

## Architecture Overview

- **Frontend**: React + Vite + Chart.js
- **Backend**: Python + FastAPI + Uvicorn
- **Structured Database**: SQLAlchemy (SQLite by default for local dev at `storage/medical_ai.db`; compatible with PostgreSQL via `DATABASE_URL`)
- **Vector Store**: ChromaDB (persistent local store at `storage/chroma/`)
- **Document Extraction**: PyMuPDF (PDF), Tesseract OCR (`pytesseract` + `Pillow` for JPG/PNG), Pandas (`CSV`, `XLS`, `XLSX`)
- **EDA & ML**: Pandas, NumPy, Matplotlib, Scikit-learn
- **AI & RAG**: Gemini API (`gemini-3.5-flash-lite`) + LangChain tool-calling router (`backend/ai/router.py`, `backend/ai/tools.py`)

## Project Structure

```text
MedicalAI/
├── frontend/          # React + Vite + Chart.js dashboard
├── backend/           # FastAPI application & AI/ML/RAG modules
│   ├── ai/            # Gemini + LangChain router, tools, /chat endpoint
│   ├── database/      # SQLAlchemy models, CRUD, ChromaDB vector store
│   ├── eda/           # Patient & dataset EDA, Chart.js & Matplotlib helpers
│   ├── ingestion/     # PDF, OCR, CSV, Excel ingestion & validation
│   ├── ml/            # Scikit-learn diabetes readmission model & predictor
│   ├── rag/           # MedlinePlus XML loader, chunker, Gemini embeddings, retriever
│   └── tests/         # Pytest suite covering all modules
├── data/              # Raw datasets & synthetic_samples/
└── storage/           # Uploaded files, processed JSON/models, SQLite DB & ChromaDB
```

## Setup & Running Locally

### 1. Environment Variables
Copy `.env.example` to `.env` and add your Gemini API key:
```powershell
Copy-Item .env.example .env
```
Set `GEMINI_API_KEY` in `.env` for live Gemini chat and embeddings.

### 2. Backend (FastAPI)
From the `MedicalAI` root directory:
```powershell
.\backend\.venv\Scripts\python.exe -m pip install -r backend\requirements.txt
.\backend\.venv\Scripts\uvicorn.exe backend.main:app --reload --host 127.0.0.1 --port 8000
```
- API Docs: `http://127.0.0.1:8000/docs`
- Health Check: `GET http://127.0.0.1:8000/health`

### 3. Frontend (React + Vite)
```powershell
cd frontend
npm install
npm run dev
```
Open `http://localhost:5173`.

### 4. Running Tests
From the `MedicalAI` root directory:
```powershell
.\backend\.venv\Scripts\python.exe -m pytest backend\tests -v
```

### 5. Training the ML Model (Optional / Re-train)
```powershell
.\backend\.venv\Scripts\python.exe -c "from backend.ml.readmission_model import train_readmission_model; print(train_readmission_model('data/raw/diabetes_hospital/diabetic_data.csv'))"
```

### 6. Synthetic Sample Reports for Testing
Two synthetic lab CSV files are included in `data/processed/synthetic_samples/` (`synthetic_lab_2026_01.csv` and `synthetic_lab_2026_03.csv`). Create a synthetic patient in the UI (`Synthetic test record` checked) and upload both files to test historical comparisons, Chart.js trends, and the AI Chatbot.
