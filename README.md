# Distributed Evaluation Network

A hybrid P2P system with one **super‑node** and multiple **regular** peer nodes, designed to distribute test/evaluation workloads, aggregate results, and expose RESTful APIs for submission, status, and statistics.

---

## Features

- **P2P Protocol**: JSON‑over‑TCP messaging (JOIN, HEARTBEAT, EVAL_RESULT, TIME_REQUEST/RESPONSE).  
- **Least‑Connections Load Balancer**: Distributes module‑level tasks to the node with the fewest active connections.  
- **Flask HTTP API**:  
  - `POST /evaluation` — submit tests (ZIP or JSON).  
  - `POST /evaluation/modules` — module dispatch (internal).  
  - `GET /evaluation` — list evaluation IDs.  
  - `GET /evaluation/{id}` — get full report.  
  - `GET /network` — list peers and addresses.  
  - `GET /stats` — aggregated pass/fail metrics.  
- **Node‑Local Storage**: caches per‑module results, timestamps, and submission flags.  
- **Super‑Node Aggregation**: computes per‑project and overall percentages, grades (0–20), durations.  
- **Dockerized**: multi‑container setup via Docker Compose.

---

## Prerequisites

- Docker & Docker Compose  
- Python 3.9+ (for local development)  

---

## Environment Variables

Create a `.env` file at project root:

```env
HOST_HTTP=0.0.0.0
PORT_HTTP=6000
DEBUG=true

PEER_ROLE=super_peer   # or "peer"
PEER_ADDR_SOCKET=<container_name>
PEER_PORT_SOCKET=<socket_port>

SUPER_PEER_HOST_HTTP=<super_node_host>
SUPER_PEER_PORT_HTTP=<super_node_http_port>
SUPER_PEER_ADDR_SOCKET=<super_node_socket_host>
SUPER_PEER_PORT_SOCKET=<super_node_socket_port>
```

---

## Local Development

1. **Install dependencies**  
   ```blash
   pip install -r requirements.txt
   ```

2. **Run single node**  
   ```blash
   python -m app.main
   ```

---

## Docker & Docker Compose

1. **Build and start**  
   ```blash
   docker compose -p myprojectname up --build
   ```

2. **View logs**  
   ```blash
   docker-compose logs -f
   ```

3. **Stop & remove containers**  
   ```blash
   docker-compose down
   ```

---

## Project Structure

```  
.
├── app
│   ├── bootstrap.py
│   ├── main.py
│   ├── endpoints/
│   ├── nodes/
│   ├── protocol/
│   ├── services/
│   └── utils/
├── config/
├── docker-compose.yml
├── Dockerfile
├── openapi.yaml
├── README.md
└── requirements.txt
```

---


[![Review Assignment Due Date](https://classroom.github.com/assets/deadline-readme-button-22041afd0340ce965d47ae6ef1cefeee28c7c493a6346c4f15d667ab976d596c.svg)](https://classroom.github.com/a/o1T9cPjJ)

