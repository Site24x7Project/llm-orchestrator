# ⚡ LLM Orchestrator

> A lightweight workflow engine that queues, processes, and tracks multi‑step LLM tasks using an API service, Redis queue, background worker, and real‑time metrics.

---

## 🎯 What This Project Does

LLM Orchestrator lets you send a workflow (multiple LLM steps) to an API, which then:

1. **Validates the request**
2. **Enqueues the job** into Redis
3. A **background worker** pulls tasks, executes them step‑by‑step, and stores outputs
4. The API lets you **poll job status** and **fetch final results**
5. Prometheus + Grafana expose **real metrics** like queue length, job durations, and request latency

This mirrors how real production systems handle asynchronous AI pipelines.

---

## 🧩 Why This Is Useful

* Lets clients trigger complex multi‑step AI tasks without waiting
* Separates API responsibilities from model execution
* Prevents blocking or overloading the main service
* Gives clear monitoring and debuggability
* Matches architectures used at companies building LLM pipelines, analytics flows, or async job systems

---

## 🏗️ Architecture Overview

```
Client → API → Redis Queue → Worker → Results Store → API → Client
```

**Components:**

* **FastAPI service** – handles auth, job creation, polling, metrics
* **Redis** – message queue + job state store
* **Worker** – processes LLM steps asynchronously
* **Prometheus** – collects metrics
* **Grafana** – visualizes metrics (dashboards)
* **Docker Compose** – runs the whole system locally

---

## 🚀 Key Features

| Feature                  | Description                                |
| ------------------------ | ------------------------------------------ |
| **JWT Authentication**   | Access‑controlled API endpoints            |
| **Async job queue**      | Redis‑backed workflow pipeline             |
| **Multi‑step workflows** | Each job may run several LLM operations    |
| **Worker parallelism**   | Isolated execution environment             |
| **Prometheus metrics**   | Tracks latency, queue length, worker times |
| **Grafana dashboards**   | Real‑time visibility                       |
| **Graceful shutdown**    | Clean worker exit on SIGTERM               |
| **Structured logging**   | Timestamped JSON logs                      |

---

## 📦 Endpoints

| Endpoint            | Method | Purpose                |
| ------------------- | ------ | ---------------------- |
| `/login`            | POST   | Get JWT token          |
| `/jobs`             | POST   | Create workflow job    |
| `/jobs/{id}`        | GET    | Poll job status        |
| `/jobs/{id}/result` | GET    | Fetch completed result |
| `/health`           | GET    | Health check           |
| `/metrics`          | GET    | Prometheus metrics     |

---

## 🔧 Running Locally

```bash
docker-compose -f infra/docker-compose.yml up --build
```

API will be at:

```
http://localhost:8000
```

Prometheus:

```
http://localhost:9090
```

Grafana:

```
http://localhost:3000
```

---

## 📬 Example Usage

### 1. Login (Postman or curl)

Use username `demo` and password `demo`.

### 2. Create a job

Send workflow JSON to `/jobs` with your JWT.

### 3. Poll status

`/jobs/{job_id}`

### 4. Fetch result

`/jobs/{job_id}/result`

---

## 🧱 Project Structure

```
api/
  app/
    auth.py
    routes.py
    models.py
    db.py
    ...
worker/
  worker.py
  queue_consumer.py
infra/
  docker-compose.yml
  prometheus/
  grafana/
scripts/
```

---

## 🛠️ Tech Stack

* Python / FastAPI
* Redis
* Docker Compose
* Prometheus
* Grafana
* Async SQLAlchemy
* JWT auth

---

## 📌 Notes

* Demo user is auto‑created in development mode
* Works fully without any external LLM API (mock model included)
* Clean architecture suitable for future extension to real models

---

## 📜 License

MIT

---

Thanks for checking out **LLM Orchestrator**!
