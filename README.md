# WhatsApp AI Chatbot — School Service Sri Lanka

A 24/7 AI-powered WhatsApp Business chatbot built for **School Service Sri Lanka** using **FastAPI**, **Google Gemini API**, **Supabase (PostgreSQL)**, and the **official Meta WhatsApp Cloud API**.

The chatbot automates customer support, handles transport bookings and driver registrations through guided conversational flows, sends real-time notifications to administrators, and maintains persistent conversation memory.

Deployed on a **Microsoft Azure Ubuntu VM**, with **Caddy** handling reverse proxy and automatic HTTPS.

## ✨ Features

- **AI-Powered Responses:** Uses Google's `gemini-3.5-flash-lite` model to generate natural responses in Sinhala, Singlish, and English.
- **Interactive WhatsApp Menu:** Provides quick-reply buttons for **Book Transport**, **Join as Driver**, and **Contact & Info**.
- **Transport Booking Flow:** Guides customers through a structured 5-step conversational booking process directly within WhatsApp.
- **Driver Registration Flow:** Provides a guided 7-step registration process for individuals interested in joining as drivers.
- **Flow Cancellation:** Supports a `cancel` command to exit ongoing booking or registration processes.
- **Admin WhatsApp Notifications:** Automatically sends formatted booking and driver registration summaries to the administrator's WhatsApp number.
- **Cloud Database:** Uses **Supabase (PostgreSQL)** to store conversation history, transport bookings, and driver registration records.
- **Persistent Conversation Memory:** Maintains recent conversation context per user across server restarts, with `reset` and `clear` commands.
- **Modular Architecture:** Separates application routing, configuration, database operations, WhatsApp integration, and AI services into five Python modules.
- **Webhook Security:** Validates Meta's `X-Hub-Signature-256` using HMAC-SHA256 to verify incoming webhook requests.
- **Rate Limiting:** Limits each user to 12 messages per 60 seconds to help prevent abuse and protect API usage.
- **Error Handling:** Includes structured logging and friendly fallback responses when external API requests fail.
- **Health Monitoring:** Provides a dedicated `/health` endpoint for application availability checks.

## 📁 Project Structure

<!-- TREE_START -->
```text
├── .env.example
├── .gitignore
├── PRIVACY.md
├── README.md
├── requirements.txt
│   ├── .github/
│   │   ├── workflows/
│   │   │   ├── deploy.yml
│   │   │   ├── update-readme.yml
│   ├── app/
│   │   ├── __init__.py
│   │   ├── config.py
│   │   ├── main.py
│   │   ├── api/
│   │   │   ├── __init__.py
│   │   │   ├── webhook.py
│   │   ├── data/
│   │   │   ├── forms.json
│   │   │   ├── messages.json
│   │   ├── integrations/
│   │   │   ├── __init__.py
│   │   │   ├── google_sheets.py
│   │   │   ├── supabase.py
│   │   │   ├── whatsapp.py
│   │   │   ├── whatsapp_payloads.py
│   │   ├── services/
│   │   │   ├── __init__.py
│   │   │   ├── ai_service.py
│   │   │   ├── form_service.py
│   │   │   ├── message_handler.py
│   │   │   ├── state.py
│   │   │   ├── validators.py
│   ├── scripts/
│   │   ├── send_test.py
```
<!-- TREE_END -->

## 🏗️ Architecture

```text
                  Customer (WhatsApp)
                          |
                          v
                 Meta WhatsApp Cloud API
                          |
                          v
                   HTTPS Webhook
                          |
                          v
                  Caddy Reverse Proxy
                 (Azure Ubuntu VM: 443)
                          |
                          v
                   FastAPI + Uvicorn
                    (127.0.0.1:8000)
                          |
              +-----------+-----------+
              |           |           |
              v           v           v
          Supabase     Google       Admin
        PostgreSQL     Gemini      WhatsApp
              |           |           ^
              |           |           |
              +-----------+-----------+
```

### Application Workflow

1. A customer sends a message to the WhatsApp Business number.
2. Meta forwards the incoming message to the application's secure webhook.
3. FastAPI validates the webhook signature and processes the message.
4. The application identifies the customer's request and handles the relevant menu or conversational flow.
5. Google Gemini generates AI-powered responses when required.
6. Supabase stores conversation history, bookings, and driver registrations.
7. Administrators receive WhatsApp notifications when new bookings or driver registrations are submitted.

## 🛠️ Tech Stack

| Category             | Technology                              |
| -------------------- | --------------------------------------- |
| Programming Language | Python                                  |
| Backend Framework    | FastAPI                                 |
| ASGI Server          | Uvicorn                                 |
| AI Model             | Google Gemini (`gemini-3.5-flash-lite`) |
| AI SDK               | Google Gen AI SDK (`google-genai`)      |
| Messaging Platform   | Meta WhatsApp Cloud API                 |
| API Version          | v25.0                                   |
| Database             | Supabase (PostgreSQL)                   |
| Database Client      | Supabase Python SDK (`supabase`)        |
| Cloud Infrastructure | Microsoft Azure VM                      |
| Operating System     | Ubuntu 24.04 LTS                        |
| Reverse Proxy        | Caddy                                   |
| Process Management   | systemd                                 |

## ⚙️ Local Setup

Follow these steps to run the project locally.

### 1. Clone the Repository

```bash
git clone https://github.com/thisum-gamage/WhatsApp-Chat-Bot.git

cd WhatsApp-Chat-Bot
```

### 2. Create a Virtual Environment

```bash
python -m venv venv
```

Activate the virtual environment:

**Windows:**

```bash
venv\Scripts\activate
```

**Linux / macOS:**

```bash
source venv/bin/activate
```

### 3. Install Dependencies

```bash
pip install -r requirements.txt
```

### 4. Configure the Supabase Database

1. Create a project in [Supabase](https://supabase.com/).
2. Open the Supabase SQL Editor.
3. Execute the database schema SQL to create the required tables:
   - `messages`
   - `bookings`
   - `driver_registrations`
4. Ensure Row Level Security (RLS) is enabled on the database tables.
5. Obtain your Supabase project URL and appropriate server-side API key.

### 5. Configure Environment Variables

Create a `.env` file using the example configuration:

```bash
cp .env.example .env
```

Add your credentials to the `.env` file:

```env
# Meta WhatsApp Cloud API
META_APP_SECRET=your_meta_app_secret_here
VERIFY_TOKEN=your_custom_verify_token_here
WHATSAPP_TOKEN=your_whatsapp_cloud_api_token_here
PHONE_NUMBER_ID=your_phone_number_id_here

# Google Gemini API
GEMINI_API_KEY=your_gemini_api_key_here

# Admin WhatsApp Number (Country Code Included, Without +)
ADMIN_WHATSAPP_NUMBER=9477XXXXXXX

# Supabase Database
SUPABASE_URL=https://your-project-id.supabase.co
SUPABASE_KEY=your_supabase_server_side_secret_key_here
```

**Important:** Never commit your actual `.env` file, API credentials, or Supabase secret key to GitHub.

### 6. Run the Application

```bash
uvicorn main:app --reload --port 8000
```

### 7. Check Application Health

Visit the following endpoint:

```text
http://127.0.0.1:8000/health
```

A successful response should look like:

```json
{
  "status": "ok"
}
```

> **Note:** Receiving webhook events from Meta locally requires a publicly accessible HTTPS endpoint, such as an ngrok tunnel.

## ☁️ Deployment

The application is deployed on a **Microsoft Azure Ubuntu VM** and runs continuously as a `systemd` service.

The deployment setup includes:

- **Azure VM:** Hosts the FastAPI application.
- **Caddy:** Handles reverse proxy and automatic HTTPS.
- **systemd:** Manages the application as a background service.
- **sslip.io:** Provides a hostname for the deployment setup.

### Update the Application

Before restarting the application, ensure the server's `.env` file contains the required credentials, including the Supabase configuration and administrator WhatsApp number.

Run the following commands on the Azure VM:

```bash
cd ~/WhatsApp-Chat-Bot

git pull

source venv/bin/activate

pip install -r requirements.txt

sudo systemctl restart whatsapp-bot
```

### View Application Logs

```bash
sudo journalctl -u whatsapp-bot -f
```

## 🔐 Security

Security measures implemented in this project include:

- HMAC-SHA256 webhook signature verification.
- Environment-based API credential management.
- Supabase Row Level Security (RLS) enabled on database tables.
- Backend-controlled database access using server-side credentials.
- Per-user message rate limiting (12 messages per 60 seconds).
- Error handling for external API failures.
- Sensitive environment files excluded from version control.

**Never expose API keys, WhatsApp access tokens, Supabase secret keys, or other sensitive credentials in your source code or public repository.**

## 📌 Future Improvements

- Move in-memory `user_states` form progress to Supabase for full restart resilience.
- Introduce natural AI-powered booking information extraction alongside the existing interactive flows.
- Add interactive WhatsApp list messages and automated follow-up templates.
- Develop a conversation analytics dashboard integrated with Supabase.
- Implement automated CI/CD deployment using GitHub Actions.

## 👨‍💻 Author

**Thisum Gamage**

- GitHub: [@thisum-gamage](https://github.com/thisum-gamage)

---

<p align="center">
  Built with Python, FastAPI, Supabase, and Google Gemini.
</p>
