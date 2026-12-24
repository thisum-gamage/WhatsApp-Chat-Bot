# WhatsApp AI Chatbot

A 24/7 AI-powered WhatsApp Business chatbot built with **FastAPI**, **Google Gemini API**, and the **official Meta WhatsApp Cloud API**. It provides automated customer support through intelligent responses, interactive menus, and persistent conversation memory.

Deployed on a **Microsoft Azure Ubuntu VM**, with **Caddy** handling reverse proxy and automatic HTTPS.

## ✨ Features

- **AI-Powered Responses:** Uses Google's `gemini-3.5-flash-lite` model to generate natural responses in Sinhala, Singlish, and English.
- **Interactive WhatsApp Menu:** Provides quick-reply buttons for common customer inquiries, including Prices, Location, and Talk to Us.
- **Persistent Conversation Memory:** Uses SQLite to store recent messages per user, maintaining conversation context even after server restarts.
- **Conversation Reset:** Supports `reset` and `clear` commands to clear stored conversation history.
- **Webhook Security:** Validates Meta's `X-Hub-Signature-256` using HMAC-SHA256 to verify incoming webhook requests.
- **Rate Limiting:** Limits each user to 6 messages per 60 seconds to help protect API usage and prevent abuse.
- **Error Handling:** Includes error logging and friendly fallback responses when external API requests fail.
- **Health Monitoring:** Provides a dedicated `/health` endpoint for service availability checks.

## 🏗️ Architecture

```text
Customer (WhatsApp)
        |
        v
Meta WhatsApp Cloud API
        |
        v
HTTPS Webhook Request
        |
        v
Caddy Reverse Proxy
(Azure Ubuntu VM - Port 443)
        |
        v
FastAPI + Uvicorn
(127.0.0.1:8000)
        |
        +------ SQLite Database
        |       (chat_memory.db)
        |
        +------ Google Gemini API
                (gemini-3.5-flash-lite)
```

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
| Database             | SQLite3                                 |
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

### 4. Configure Environment Variables

Create a `.env` file by copying the example configuration:

```bash
cp .env.example .env
```

Add your API credentials to the `.env` file:

```env
# Meta WhatsApp Cloud API Credentials
META_APP_SECRET=your_meta_app_secret_here
VERIFY_TOKEN=your_custom_webhook_verify_token_here
WHATSAPP_TOKEN=your_whatsapp_access_token_here
PHONE_NUMBER_ID=your_whatsapp_phone_number_id_here

# Google Gemini API
GEMINI_API_KEY=your_gemini_api_key_here
```

**Important:** Never commit your actual `.env` file or API credentials to GitHub.

### 5. Run the Application

```bash
uvicorn main:app --reload --port 8000
```

### 6. Check Application Health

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

> **Note:** Receiving webhook events from Meta locally requires a publicly accessible HTTPS endpoint.

## ☁️ Deployment

The application is deployed on a **Microsoft Azure Ubuntu VM** and runs continuously as a `systemd` service.

The deployment setup includes:

- **Azure VM:** Hosts the FastAPI application.
- **Caddy:** Handles reverse proxy and automatic HTTPS.
- **systemd:** Manages the application as a background service.
- **sslip.io:** Provides a hostname for the deployment setup.

### Update the Application

To deploy the latest changes on the Azure VM:

```bash
cd ~/WhatsApp-Chat-Bot

git pull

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
- Per-user message rate limiting.
- Error handling for external API failures.

**Never expose API keys, access tokens, or other sensitive credentials in your source code or public repository.**

## 📌 Future Improvements

- Automated CI/CD deployment using GitHub Actions.
- Enhanced conversation analytics.
- Additional customer interaction features.

## 👨‍💻 Author

**Thisum Gamage**

- GitHub: [@thisum-gamage](https://github.com/thisum-gamage)

---

<p align="center">
  Built with Python, FastAPI, and Google Gemini.
</p>
