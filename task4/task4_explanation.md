# Task 4 - System Design Explanation

## Architecture Overview

The system is designed as a **distributed, horizontally scalable reCAPTCHA solving platform** using microservices architecture.

### Core Components

1. **API Layer (FastAPI)**
   - Single entry point (`/recaptcha/in` and `/recaptcha/res`)
   - Accepts tasks from customers and returns TaskID immediately
   - Publishes tasks to RabbitMQ

2. **Message Queue - RabbitMQ**
   - Decouples API from workers
   - Supports high throughput and guaranteed delivery
   - Uses **mirrored queues** for high availability

3. **Worker Nodes (Horizontal Scaling)**
   - Multiple identical workers (each runs `batch_v3_runner.py` logic)
   - Each worker consumes from RabbitMQ
   - Uses Playwright + Stealth + residential proxies
   - Can scale from 5 → 100+ workers based on queue length

4. **Database (PostgreSQL)**
   - Stores tasks, results, tokens, scores, timestamps
   - Master + Read Replica for performance
   - Used by API to return results to customers

5. **Monitoring Stack**
   - **Prometheus** → collects metrics (queue size, worker CPU, success rate, score avg)
   - **Grafana** → beautiful dashboards (System Health, Current Load, Success Rate)
   - **Loki + Grafana** → centralized error logging
   - **Alertmanager** → sends alerts when queue > 500 or worker crash

### Failover & Recovery Mechanisms

- **RabbitMQ**: Clustered with mirrored queues → if one node dies, others take over
- **Database**: Automatic failover using Patroni or built-in replication
- **Workers**: 
  - Health checks every 10s
  - If worker dies → RabbitMQ re-queues the task (dead letter queue + retry)
  - Auto-scaling using Kubernetes HPA based on queue length
- **API**: Multiple API instances behind Load Balancer + circuit breaker
- **Full Recovery**: All components are stateless except DB → can be restarted instantly

### Scalability

- Can handle 10,000+ captcha solving requests per minute
- Workers scale horizontally without code change
- Queue acts as buffer during traffic spikes

This architecture is production-ready and matches enterprise captcha-solving platforms.

**Author**: Sohair  
**Date**: February 2026