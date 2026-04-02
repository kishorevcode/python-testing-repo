# Python Backend - Repository Cloner

This service exposes a simple API to clone a GitHub repository into a local `repos/` directory.

## Project Structure

```text
.
├── app/
│   ├── __init__.py
│   ├── config.py
│   ├── main.py
│   ├── routers/
│   │   ├── __init__.py
│   │   └── clone.py
│   ├── schemas/
│   │   ├── __init__.py
│   │   └── clone.py
│   └── services/
│       ├── __init__.py
│       └── repo_cloner.py
├── repos/
├── requirements.txt
└── README.md
```

## Requirements

- Python 3.10+
- Git installed and available in your system `PATH`

## Install

```bash
pip install -r requirements.txt
```

## Run

```bash
uvicorn app.main:app --host 0.0.0.0 --port 8000 --reload
```

## API

### `POST /clone`

Request body:

```json
{
  "repoUrl": "https://github.com/user/repo.git"
}
```

Response:

```json
{
  "success": true,
  "repoName": "repo",
  "path": "D:/prototype/repos/repo",
  "message": "Repo cloned successfully"
}
```

### `POST /analyze`

Request body:

```json
{
  "repoPath": "repo"
}
```

Response:

```json
{
  "project_name": "repo",
  "stack": "FastAPI (Python)",
  "languages": ["Python"],
  "framework": "FastAPI",
  "dependencies": [],
  "test_framework": "Pytest",
  "tree": [],
  "errors": []
}
```

## Notes

- If the target repository folder already exists, it is removed before cloning again.
- The repository analyzer can be run with `python app/services/analyze.py /path/to/repo`.
- The analyzer uses `enry`, `syft`, and the Windows `tree` command, and returns partial JSON with an `errors` field when required tools are missing.
