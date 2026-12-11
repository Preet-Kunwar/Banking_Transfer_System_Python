<div align="center">
  <h1>🏦 Digital Banking Transfer System</h1>
  <p><i>A robust, event-driven Python FastAPI microservices architecture with a React + Vite dashboard for secure and scalable banking operations.</i></p>
</div>

---

## 🌟 Main Motive
The primary motive behind the **Digital Banking Transfer System** is to build a highly scalable, secure, and resilient full-stack platform for processing financial transactions. By migrating to a lightweight **Python (FastAPI)** microservices architecture with an **event-driven SAGA design**, the system decouples core banking workflows, enforces strong consistency with database row locking and idempotency keys, and enables real-time dynamic fraud detection with OTP verification without sacrificing performance or user experience.

## 📖 Project Explanation
This project is a modern, distributed banking application designed to handle user authentication, account management, admin oversight, and fund transfers safely across isolated microservices and a **React + Vite** single-page application (`localhost:5173`).

- **Half-Docker Hybrid Setup:** Core infrastructure (**MySQL 8.0**, **Redis 7**, **Zookeeper**, and **Apache Kafka**) runs in Docker via `docker-compose.yml`, while all **5 FastAPI microservices** and the **React frontend** run natively on your machine for fast development and unified log inspection.
- **Request & Event Flow:**
  1. The user interacts with the **React SPA**, which sends JWT-authenticated requests to the **API Gateway** (`:8080`).
  2. The **API Gateway** applies Redis rate limiting, validates PyJWT tokens, checks the Redis logout blacklist, enforces `/api/v1/admin/**` RBAC, and forwards trusted headers to **Account Service** (`:8081`) or **Transaction Service** (`:8082`).
  3. During a transfer, **Transaction Service** checks `Idempotency-Key` protection, validates the receiver account, executes **SAGA Step 1** by debiting the sender (protected by `SELECT ... FOR UPDATE` row locking in `account-service`), records the transaction as `PROCESSING`, and publishes `transaction.initiated` to **Apache Kafka**.
  4. **Fraud Detection Service** (`:8084`) consumes `transaction.initiated` and evaluates velocity (`> 5 tx / 60s`), unusual amount (`> ₹3,000` and `> 3x` running average), and balance threshold (`> 90%` of balance) rules using **Redis** and **Account Service**.
  5. If clean, the transaction completes and **Account Service** credits the receiver. If suspicious, the sender account is temporarily `SUSPENDED`, a 6-digit OTP (5-minute TTL) is stored in **Redis**, and **Notification Service** (`:8085`) dispatches the OTP and transaction alerts via console logs and **SMTP**.
  6. If the OTP fails or expires, **Transaction Service** runs **SAGA Compensation** to refund the sender and flag the transaction.

---

## 📐 Project Diagrams

### 1. System Architecture
> **Description:** This diagram illustrates the high-level hybrid architecture of the system. It shows how the React + Vite frontend (`:5173`) communicates with the FastAPI **API Gateway** (`:8080`), which routes requests to the **Account Service** (`:8081`) and **Transaction Service** (`:8082`), while **Apache Kafka** (`:9092`) coordinates asynchronous events with the **Fraud Detection Service** (`:8084`) and **Notification Service** (`:8085`) backed by **MySQL** (`account_db`, `transaction_db`) and **Redis** in Docker.

<img src="./Diagram/Architecture_diagram.png" alt="System Architecture">

### 2. Entity-Relation (ER) Diagram
> **Description:** The ER diagram maps out the distributed relational schema across the two isolated MySQL databases: `account_db` (`users` and `accounts`, including roles `USER`/`ADMIN`, account types `SAVINGS`/`CURRENT`/`FIXED_DEPOSIT`, and statuses `ACTIVE`/`BLOCKED`/`CLOSED`/`SUSPENDED`) and `transaction_db` (`transactions`, tracking `TRANSFER`/`DEPOSIT`/`WITHDRAWAL`/`PAYMENT`, `idempotency_key`, `reference_number`, and SAGA lifecycle statuses).

<img src="./Diagram/Entity_Relation.pngg" alt="ER Diagram">

### 3. Full Process Sequence Diagram
> **Description:** This sequence diagram tracks the complete end-to-end lifecycle of a fund transfer request—covering API Gateway rate limiting and JWT verification, idempotency locking in Redis, SAGA Step 1 sender debit via internal HTTPX calls, Kafka event publishing (`transaction.initiated`), real-time fraud evaluation, optional OTP generation/verification, and final settlement or SAGA compensation refund with SMTP notifications.

<img src="./Diagram/sequence-digram.png" alt="Sequence Diagram">

---

## 🔍 Fraud Detection Scenarios

The core security feature of this system is its real-time fraud detection engine in `fraud-detection-service`, which checks three Redis/balance-backed rules (`> 5` transactions in 60 seconds, amount `> ₹3,000` and `> 3x` account average, or amount `> 90%` of current balance):

### Scenario 1: Fraud Was NOT Detected
- **What happens:** The user initiates a transfer. **Transaction Service** debits the sender (SAGA Step 1) and publishes `transaction.initiated`. **Fraud Detection Service** evaluates all three rules and finds no anomalies.
- **Result:** It publishes `fraud.check.clean`. **Transaction Service** marks the transaction `COMPLETED` and emits `transaction.completed`. **Account Service** credits the receiver, and **Notification Service** sends `DEBIT ALERT` and `CREDIT ALERT` emails. No OTP is required.

<img src="./Diagram/sen-1.png" alt="Fraud Not Detected">

### Scenario 2: Fraud is Detected and OTP Was Correct
- **What happens:** The user initiates a transfer, and **Fraud Detection Service** flags it (velocity limit exceeded, unusual `> 3x` average amount above `₹3,000`, or `> 90%` balance transfer) and publishes `verification.required`.
- **Action:** **Account Service** temporarily sets the sender account to `SUSPENDED`. **Transaction Service** generates a 6-digit OTP stored in **Redis** with a **5-minute TTL**, moves the transaction to `PENDING_VERIFICATION`, and publishes `transaction.otp.generated` so **Notification Service** logs and emails the OTP.
- **Result:** The user submits the valid OTP via `POST /api/v1/transactions/{id}/verify-otp`. **Transaction Service** clears the OTP from Redis, re-activates the sender account, marks the transaction `COMPLETED`, and publishes `transaction.completed` so the receiver is credited and alerts are sent.

<img src="./Diagram/sen-2.png" alt="Fraud Detected - OTP Correct">

### Scenario 3: Fraud is Detected and OTP Was Wrong or Expired
- **What happens:** Similar to Scenario 2, the transfer is placed in `PENDING_VERIFICATION` and a 5-minute OTP is dispatched to the user.
- **Action:** Either the user submits an **incorrect OTP** or submits verification after the **5-minute Redis TTL expires**.
- **Result:**
  - **Expired OTP:** **Transaction Service** triggers SAGA compensation—crediting the debited amount back to the sender, marking the transaction `FLAGGED`, and publishing `transaction.refunded` so **Notification Service** sends a `REFUND PROCESSED` alert.
  - **Incorrect OTP:** **Transaction Service** deletes the OTP, publishes `fraud.detected` (causing **Account Service** to set the sender account status to `BLOCKED`), refunds the sender via SAGA compensation, marks the transaction `FLAGGED`, and triggers both `SECURITY ALERT: ACCOUNT BLOCKED` and `REFUND PROCESSED` notifications.

<img src="./Diagram/sen-3.png" alt="Fraud Detected - OTP Wrong or Expired">

---

## 🧩 Microservices Overview

| Service | Port | Responsibilities |
| :--- | :--- | :--- |
| **api-gateway** | `8080` | Central reverse proxy, Redis rate limiting (`30 req/s`), CORS, PyJWT validation, Redis logout blacklist check, `/api/v1/admin/**` RBAC pre-check, trusted header forwarding. |
| **account-service** | `8081` | User registration, BCrypt auth, 2-step Login Email OTP (Kafka + SMTP), access-only JWT issuance, admin bootstrap, `Account` CRUD with `SELECT ... FOR UPDATE` row locking, Kafka listeners, admin user/account management. |
| **transaction-service** | `8082` | Fund transfers, `Idempotency-Key` protection, receiver pre-validation, SAGA Step 1 debit & compensation refunds, opening deposit ledger, Transaction OTP verification, paginated history & summaries, admin analytics. |
| **fraud-detection-service** | `8084` | Consumes `transaction.initiated`; evaluates 60s velocity (`> 5/min`), unusual amount (`> 3x` avg above `₹3,000`), and `> 90%` balance rules via Redis and `account-service`. |
| **notification-service** | `8085` | Consumes `auth.login.otp`, `transaction.otp.generated`, `transaction.completed`, `transaction.refunded`, and `fraud.detected`; logs OTPs/alerts and sends SMTP emails. |
| **frontend** | `5173` | React + Vite SPA for registration, 2-step OTP login, account overview, transfers, transaction OTP verification, history, profile, and admin dashboard. |


---

## 🛠️ Tech Stack

<div align="center">

| Category | Technologies |
| :--- | :--- |
| **Backend Framework** | Python, FastAPI, Uvicorn, Pydantic, Pydantic Settings |
| **ORM & Data Access** | SQLAlchemy 2.0, PyMySQL, Cryptography |
| **Frontend** | React 18, Vite, Axios |
| **API Gateway & Auth** | FastAPI Reverse Proxy, PyJWT, BCrypt, HTTPX |
| **Event Broker** | Apache Kafka, Zookeeper, `kafka-python-ng` |
| **Databases & Cache** | MySQL 8.0 (`account_db`, `transaction_db`), Redis 7 (Rate Limit, Blacklist, OTP, Idempotency, Fraud Rules) |
| **Infrastructure** | Docker, Docker Compose, PowerShell |
| **Testing** | Pytest |

</div>

---
