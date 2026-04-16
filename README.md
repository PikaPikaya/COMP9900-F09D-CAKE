# Email Agent

## Overview
This project implements an AI-powered email agent for managing inbox data, detecting important information, and supporting daily email-related tasks.

The system integrates with a client-provided frontend and focuses on backend logic, automation, and intelligent processing of emails.

---

## Architecture

<img width="1768" height="792" alt="image" src="https://github.com/user-attachments/assets/48c0567a-26ed-4d05-9076-bfc28d9515b9" />

<img width="1629" height="972" alt="image" src="https://github.com/user-attachments/assets/e31d4fa4-bbd0-4d3b-b2a5-427ca329068e" />

The system is structured as a tool-based agent:

- **Agent (agent.py)**  
  Main entry point that orchestrates tools, plugins, and workflows.

- **Tools (tools/)**  
  Core execution logic (e.g., inbox sync, weekly summary, meeting summary).

- **Plugins (plugins/)**  
  Extend agent behaviour (e.g., urgency display, reminders, writing style).

- **Skills (skills/)**  
  User-facing capabilities such as:
  - inbox
  - search
  - today summary
  - weekly summary

- **Cron (cron/)**  
  Background tasks such as:
  - syncing inbox data
  - detecting urgency
  - schedule conflict analysis

The frontend communicates with this backend agent via API endpoints.

---

## Key Features

- Email inbox synchronisation (Gmail / Outlook)
- Urgency detection for emails
- Weekly and daily summaries
- Meeting summary extraction
- Spam / newsletter detection
- Contact analysis (CRM-style insights)
- Writing style extraction for response generation
- Telegram notification support

---

## Workflow

1. Connect an email provider (Gmail or Outlook)
2. Start the agent service
3. Initial data sync (emails + contacts)
4. Optional CRM analysis on contacts
5. Execute commands via frontend or API:
   - view inbox
   - search emails
   - generate summaries
   - detect urgency

---

## Example Tool: Sync Inbox

The `sync_inbox` tool runs a background script to fetch recent emails and contacts into local cache.

It:
- executes `cron/sync_gmail_inbox.py`
- parses sync results
- returns a concise summary (new emails, contacts, CRM status)

---

## API / Interface

### The agent runs as a local service:

```bash
python agent.py
```
### Default port:

```bash
http://localhost:8000
```

The frontend interacts with this service to trigger tools and retrieve results.

### Interaction Model

The system follows a tool-based interaction pattern.

The frontend sends user commands to the agent, which then triggers different tools and returns structured results.

### Supported Capabilities

- Inbox retrieval (/inbox)
- Email search (/search)
- Daily summary (/today)
- Weekly summary (/weekly-summary)
- Contact extraction and CRM updates
### Example Workflow
1. User inputs a command from the frontend
2. The request is sent to the local agent service
3. The agent selects and executes the appropriate tool
4. Results are processed and returned to the frontend

The frontend is responsible for rendering results, while the backend focuses on data processing and automation.

---

## Setup

Requirements:
- Python 3.10+
- Gmail or Outlook account (optional but recommended)

Install dependencies:
```bash
pip install -r requirements.txt
```
Required environment variables:

```bash
LINKED_GMAIL=true
# or
LINKED_OUTLOOK=true
```

---

## Tech Stack
- Python
- ConnectOnion (agent framework)
- Google API (Gmail / Calendar)

---

## Notes
- Only one email provider (Gmail or Outlook) can be active at a time.
- Initial sync is required to populate local data.
- Some features depend on external API access and credentials.

---

## Our Contribution

- Backend agent design and implementation
- Tool-based architecture for email processing
- Integration of plugins, memory, and automation workflows
- Email analysis features (urgency, summaries, CRM insights)

- The frontend is provided by the client. This project focuses on backend and AI-driven functionalities.

---

## Features Demonstration

### 📬 Inbox Retrieval

Display recent emails from the inbox.

<img width="919" height="729" alt="7fd4a639961e40fc68864119d4d0738b" src="https://github.com/user-attachments/assets/92eec221-5fb1-4313-8ea5-a6fb9071bd51" />

---

### 👥 Contact Management

Retrieve cached contacts and interaction frequency.

<img width="1006" height="776" alt="8d688beadf2028d89ec0679f276e4474" src="https://github.com/user-attachments/assets/f189a1db-e6d7-465d-902f-0cbe1e94989c" />

---

### ⚡ Urgency Detection

Identify urgent tasks based on email content.

<img width="941" height="767" alt="7ea1230badb86252f658e3b909d9af58" src="https://github.com/user-attachments/assets/0f12327b-e869-4c68-9467-f8096032a682" />

---

### 📅 Smart Scheduling

Find available time slots based on existing events.

<img width="1000" height="760" alt="ba511b7854c6d96c5c2a45a87b1d0f35" src="https://github.com/user-attachments/assets/3fbf3d09-4605-4e46-b973-6d8f07ef38cf" />

---

### ✉️ Email Drafting & Sending

Automatically draft and send emails based on user instructions.

<img width="878" height="786" alt="a8a51961a7e4667edf9305a06ce8ee83" src="https://github.com/user-attachments/assets/102acfa0-d87a-47e9-97cc-270d27bdd438" />

<img width="935" height="717" alt="2a835ec90b4c2c79592297783717c254" src="https://github.com/user-attachments/assets/bd46dc59-68c5-4892-a5d0-8a699ff5918a" />

---
