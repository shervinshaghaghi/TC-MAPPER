# TC-MAPPER

AI-based tool for automated mapping and evaluation of student test cases using Large Language Models (LLMs).

---

## Overview

TC-MAPPER allows users to:

- Upload student test case files (DOCX, PDF, TXT)
- Generate requirement mappings using an LLM
- Compare generated mappings with reference mappings
- Analyze differences and compute accuracy

Outputs include:
- `.docx` mapping reports  
- `.xlsx` structured results  
- Debug files (LLM outputs and metadata)

---

## Installation

### Requirements

- macOS or Linux  
- Python 3.10 or higher  
- Minimum 8 GB RAM (16 GB recommended)  
- Internet connection (for model download)

---

### Project Setup

```bash
git clone <repo-url>
cd tc-mapper

python3 -m venv .venv
source .venv/bin/activate

pip install -r requirements.txt
```

---

## Ollama Setup

### Install Ollama

```bash
curl -fsSL https://ollama.com/install.sh | sh
```

### Verify installation

```bash
ollama --version
```

### Download model

```bash
ollama pull llama3.1
```

### Run Ollama server

```bash
ollama serve
```

Server URL:

```
http://127.0.0.1:11434
```

---

## Running the Application

1. Activate environment:

```bash
source .venv/bin/activate
```

2. Navigate to UI:

```bash
cd ui
```

3. Run application:

```bash
streamlit run app.py
```

4. Open browser:

```
http://localhost:8501
```

---

## Configuration

* Backend: `ollama` or `gemini`
* Model: e.g. `llama3.1:latest` or `gemini-2.5-flash`
* Ollama server URL: `http://127.0.0.1:11434`

---

## Usage

### Mapping

1. Select task (e.g., `fileclass_v1`)
2. Select processing mode (Single or Batch)
3. Configure backend and model
4. Upload student file(s)
5. Click **Generate mapping**

Outputs:

* Mapping results
* Word and Excel files
* Debug information

---

### Evaluation (Comparison)

1. Upload student test-case file
2. Upload reference mapping file
3. Select student
4. Click **Run comparison**

Outputs:

* Matching and mismatching test cases
* Missing and additional requirements
* Accuracy metrics

Note: Mapping is executed again during evaluation.

---

## Outputs

Each execution generates:

* `.docx` → mapping report
* `.xlsx` → structured results
* Debug files:

  * extracted test case IDs
  * raw LLM responses
  * metadata

---

## Notes

* Results depend on the selected LLM
* Large files may increase execution time
* Reference file naming must match student names
* Outputs should be verified for critical use

---

## Flexibility

The system uses:

* `tasks/<task>/spec.docx`
* `tasks/<task>/prompt.docx`

These files can be modified, allowing the same workflow to be reused for different experiments and requirement sets.
