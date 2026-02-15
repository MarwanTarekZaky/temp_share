# Task 4 - System Architecture Diagram

```mermaid
graph TB
    subgraph "Clients"
        Users[Users / Scrapers / Third-party Apps]
    end

    subgraph "API Layer"
        LB[Load Balancer / Nginx]
        API[FastAPI API Gateway]
        API -->|Task Submission| RabbitMQ
    end

    subgraph "Message Queue (RabbitMQ)"
        RabbitMQ[RabbitMQ Cluster\n(Mirrored Queues)]
        RabbitMQ -->|Task Distribution| WorkerPool
    end

    subgraph "Worker Nodes (Horizontal Scaling)"
        WorkerPool[Worker Nodes\n(Auto-Scaling)]
        Worker1[Worker 1\n(Playwright + Stealth)]
        Worker2[Worker 2\n(Playwright + Stealth)]
        WorkerN[Worker N ...]
        WorkerPool --> Worker1 & Worker2 & WorkerN
    end

    subgraph "Database Layer"
        DB[(PostgreSQL\nMaster)]
        Replica[(PostgreSQL\nRead Replica)]
        DB <-->|Replication| Replica
    end

    subgraph "Monitoring Stack"
        Prometheus[Prometheus\n(Metrics)]
        Grafana[Grafana\n(Dashboards)]
        Loki[Loki + Grafana\n(Logs)]
        Alert[Alertmanager\n(Slack/Email Alerts)]
        Prometheus --> Grafana & Alert
    end

    %% Flow
    Users --> LB
    LB --> API
    Worker1 & Worker2 & WorkerN -->|Save Results| DB
    DB -->|Read Results| API

    %% Monitoring integration
    API -.->|Metrics + Health| Prometheus
    Worker1 & Worker2 & WorkerN -.->|Metrics + Health| Prometheus
    RabbitMQ -.->|Queue Length| Prometheus
    DB -.->|Query Performance| Prometheus

    %% Failover & Recovery
    RabbitMQ -->|Mirrored Queues| Failover[Failover & Recovery]
    DB -->|Automatic Failover| Failover
    WorkerPool -->|Kubernetes HPA / Docker Swarm| Failover

    classDef queue fill:#ffeaa7,stroke:#d63031,stroke-width:3px
    classDef worker fill:#74b9ff,stroke:#0984e3,stroke-width:3px
    classDef db fill:#00b894,stroke:#00a085,stroke-width:3px
    classDef monitor fill:#a29bfe,stroke:#6c5ce7,stroke-width:3px

    class RabbitMQ queue
    class Worker1,Worker2,WorkerN,WorkerPool worker
    class DB,Replica db
    class Prometheus,Grafana,Loki,Alert monitor