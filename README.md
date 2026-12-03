# P2P Evaluation Network

A distributed test runner: a network of peers splits a Python project's tests and runs them in parallel.

![Python](https://img.shields.io/badge/Python-3.11-3776AB?logo=python&logoColor=white)
![Flask](https://img.shields.io/badge/Flask-3.1-000000?logo=flask&logoColor=white)
![pytest](https://img.shields.io/badge/pytest-0A9EDC?logo=pytest&logoColor=white)
![OpenAPI](https://img.shields.io/badge/OpenAPI-spec-6BA539?logo=openapiinitiative&logoColor=white)
![Docker](https://img.shields.io/badge/Docker%20Compose-2496ED?logo=docker&logoColor=white)

## About

Built for the Distributed Computing course at the University of Aveiro (2025). You submit Python projects, as a ZIP
file or a list of GitHub repositories. The network divides the test modules between its nodes, runs them with
pytest and collects the results in one place.

## Features

- Submissions as a ZIP upload or as GitHub repositories.
- Test modules spread across nodes by a least-connections load balancer.
- A JSON protocol over TCP between nodes, with periodic heartbeats.
- An HTTP API for submissions, results, network state and statistics, specified in OpenAPI.
- A ready-made network of four nodes with Docker Compose.

## How it works

```mermaid
flowchart LR
    U[Client] -- HTTP --> S[Super node]
    S -- test modules --> P1[Peer 1]
    S -- test modules --> P2[Peer 2]
    S -- test modules --> P3[Peer 3]
    P1 -- results --> S
    P2 -- results --> S
    P3 -- results --> S
```

Every node runs two servers: a Flask HTTP API for clients, and a TCP socket for messages between nodes.

| Role | Responsibility |
|---|---|
| Super node | receives submissions, unpacks or clones the projects, and assigns test modules to itself and to the peers through the load balancer |
| Peer | joins the super node, runs its modules with pytest (180 s limit per run) and reports the results |

Nodes exchange JSON messages over TCP: `JOIN`, `ACK`, `LEAVE`, `HEARTBEAT`, `EVAL_RESULT`, `TIME_REQUEST` and
`TIME_RESPONSE`. Each peer sends the super node a heartbeat every 5 seconds.

## API

Specified in [`openapi.yaml`](openapi.yaml).

| Request | Action |
|---|---|
| `POST /evaluation` | submit a ZIP (`multipart/form-data`, field `file`) or GitHub repositories (JSON with `auth_token` and `projects`) |
| `POST /evaluation/modules` | used between nodes to hand over a share of the modules |
| `GET /evaluation` | list evaluations |
| `GET /evaluation/<id>` | results of one evaluation |
| `GET /network` | the super node and its peers' addresses |
| `GET /stats` | statistics across evaluations |

```bash
curl -F file=@project.zip http://localhost:6000/evaluation
curl http://localhost:6000/evaluation/<id>
```

## Getting started

### With Docker Compose

```bash
docker compose up --build
```

| Node | HTTP port | Node socket |
|---|---|---|
| super node | 6000 | 7000 |
| peers | 6001, 6002, 6003 | 7001, 7002, 7003 |

### Without Docker

Start each node with `python -m app.main` and set its role in the environment:

- every node: `PEER_ROLE` (`super_peer` or `peer`), `PEER_ADDR_SOCKET`, `PEER_PORT_SOCKET`, and optionally
  `HOST_HTTP` and `PORT_HTTP`
- a peer also needs `SUPER_PEER_HOST_HTTP`, `SUPER_PEER_PORT_HTTP`, `SUPER_PEER_ADDR_SOCKET` and
  `SUPER_PEER_PORT_SOCKET`

## Tests

With the network running, from the repository root:

```bash
python tests/evaluation.py    # submits testing_folder/cd_test_project.zip to localhost:6000
python tests/network.py
python tests/statistics.py
```
