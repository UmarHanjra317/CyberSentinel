# 🛡️ CyberSentinel
### Real-Time Cybersecurity Threat Intelligence & Distributed Processing Platform

CyberSentinel is a real-time cybersecurity threat intelligence platform designed to collect, process, analyze, store, and monitor threat indicators using distributed processing and modern data engineering technologies.

The system integrates the **AlienVault Open Threat Exchange (OTX) API** to collect threat intelligence and uses ETL processing, RabbitMQ, multiple distributed workers, PostgreSQL, FastAPI, Streamlit, Prometheus, and Grafana.

---

## 🚀 Key Features

- **Real-Time Threat Intelligence:** Fetches cybersecurity threat data from AlienVault OTX.
- **ETL Pipeline:** Extracts, cleans, transforms, validates, and removes duplicate indicators.
- **Exploratory Data Analysis:** Analyzes threat indicators, severity levels, and indicator types.
- **Distributed Processing:** Uses RabbitMQ to distribute tasks across three independent workers.
- **Round-Robin Message Distribution:** Distributes messages among multiple consumers.
- **PostgreSQL Database:** Stores threat indicators, pipeline execution records, and worker statistics.
- **REST API:** Provides backend services through FastAPI.
- **Interactive Dashboards:** Visualizes threat intelligence and ETL results using Streamlit.
- **Infrastructure Monitoring:** Uses Prometheus and Grafana for monitoring.
- **Containerization:** Uses Docker and Docker Compose to manage services.

---

## 🏗️ System Architecture

```text
       AlienVault OTX API
                |
                v
         Data Collection
                |
                v
           ETL Pipeline
       (Clean / Validate)
                |
                v
         Threat Indicators
                |
                v
          Publisher
                |
                v
            RabbitMQ
                |
        -----------------
        |       |       |
        v       v       v
     Worker1 Worker2 Worker3
        |       |       |
        -----------------
                |
                v
           PostgreSQL
                |
        -----------------
        |               |
        v               v
      FastAPI       Streamlit
        |               |
        -----------------
                |
          Monitoring
                |
        Prometheus + Grafana
```

---

## 🧰 Technology Stack

| Category | Technologies |
|---|---|
| Programming Language | Python |
| Threat Intelligence | AlienVault OTX API |
| Data Processing | Pandas, NumPy |
| Message Broker | RabbitMQ |
| Distributed Processing | Python Workers |
| Database | PostgreSQL |
| Backend | FastAPI |
| Frontend | Streamlit |
| Monitoring | Prometheus, Grafana |
| Containerization | Docker, Docker Compose |
| Visualization | Matplotlib |

---

## 📊 Threat Intelligence Analysis

The platform processes multiple types of threat indicators:

- IP Addresses
- Domains
- URLs
- SHA256 Hashes
- SHA1 Hashes
- MD5 Hashes

Threat indicators are classified into four severity levels:

- CRITICAL
- HIGH
- MEDIUM
- LOW

---

## ⚙️ Distributed Processing

CyberSentinel uses RabbitMQ as its message broker.

Three independent workers consume messages from the same queue:

- Worker 1
- Worker 2
- Worker 3

Each worker processes indicators and stores processing statistics in PostgreSQL.

The database tracks:

- Total processed messages
- Successful messages
- Failed messages
- Total processing time
- Last processed timestamp
- Worker heartbeat

---

## 📈 Monitoring

Prometheus collects application and infrastructure metrics.

Grafana provides monitoring dashboards for visualizing system performance.

Monitoring components include:

- API metrics
- Worker metrics
- CPU and memory metrics where available
- Container monitoring through cAdvisor
- Processing performance

---

## 🗄️ Project Structure

```text
CyberSentinel/
│
├── api/
│   ├── main.py
│   ├── routes.py
│   └── schemas.py
│
├── config/
│   └── settings.py
│
├── dashboard/
│   ├── Home.py
│   ├── components/
│   └── pages/
│       ├── 1_ETL_EDA.py
│       └── 2_Docker_Monitoring.py
│
├── database/
│   ├── connection.py
│   ├── init_db.py
│   ├── loader.py
│   └── models.py
│
├── etl/
│   └── transform.py
│
├── messaging/
│   ├── publisher.py
│   ├── rabbitmq.py
│   └── demo_publisher.py
│
├── monitoring/
│   ├── prometheus.yml
│   └── grafana/
│
├── pipeline/
│   ├── runner.py
│   └── scheduler.py
│
├── publisher/
│   ├── main.py
│   └── otx_client.py
│
├── workers/
│   └── worker.py
│
├── .env.example
├── .gitignore
├── .dockerignore
├── Dockerfile
├── docker-compose.yml
├── requirements.txt
└── requirements-docker.txt
```

---

## 💻 Installation and Setup

### 1. Clone the repository

```bash
git clone https://github.com/UmarHanjra317/CyberSentinel.git
cd CyberSentinel
```

### 2. Configure environment variables

Create your environment file from the example:

**Windows PowerShell:**

```powershell
Copy-Item .env.example .env
```

Add your own AlienVault OTX API key and configure the database and RabbitMQ credentials in `.env`.

Never upload `.env` or private credentials to GitHub.

### 3. Install Python dependencies

```bash
pip install -r requirements.txt
```

### 4. Start Docker services

Make sure Docker Desktop is running.

```bash
docker compose up -d --build
```

Check running containers:

```bash
docker compose ps
```

### 5. Launch the Streamlit dashboard

```bash
streamlit run dashboard/Home.py
```

Open the dashboard:

http://localhost:8501

---

## 🌐 Application Endpoints

| Service | Local URL |
|---|---|
| Streamlit Dashboard | http://localhost:8501 |
| FastAPI | http://localhost:8000 |
| API Health | http://localhost:8000/health |
| API Statistics | http://localhost:8000/statistics |
| FastAPI Documentation | http://localhost:8000/docs |
| RabbitMQ Management | http://localhost:15672 |
| Prometheus | http://localhost:9090 |
| Grafana | http://localhost:3000 |

---

## 📋 Verified Project Results

The development environment has successfully demonstrated:

| Metric | Result |
|---|---:|
| Unique Threat Indicators | 380 |
| Threat Intelligence Pulses | 14 |
| Distributed Workers | 3 |
| Successfully