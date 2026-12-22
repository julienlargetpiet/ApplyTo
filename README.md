
<p align="center">
  <img src="static/favicon/favicon-256.png" alt="Logo" width="220">
</p>


# ApplyTo

ApplyTo is a self-hosted web application that generates tailored job applications using LLMs, Jinja2 and LaTeX.

Given a job description, a reference CV, a cover letter and custom instructions, ApplyTo generates:

- A tailored CV (PDF).
- A tailored cover letter (PDF).
- An accompanying email (plain text).

## Features

- Multi-user authentication with SQLite.
- User-specific file management.
- Custom LaTeX templates and generation instructions.
- Configurable LLM model, API key and endpoint.
- PDF preview and download.
- Isolated document compilation using Bubblewrap.
- No application history for prompts or generated documents.

## Installation

The following instructions target Debian-based distributions.

### System dependencies

```bash
sudo apt install \
    python3 python3-venv python3-jinja2 \
    bubblewrap texlive-latex-extra \
    texlive-fonts-recommended lmodern \
    nginx apache2-utils certbot python3-certbot-nginx
```

The compilation worker uses the system Python interpreter, hence the installation of `python3-jinja2` outside the virtual environment.

### Python environment

```bash
cd /var/www/ApplyTo

python3 -m venv menv
source menv/bin/activate

pip install -r requirements.txt
```

### Secret key

Generate a persistent secret key for Flask sessions.

```bash
python3 -c "import secrets; print(secrets.token_hex(32))" > secret.key
```

### Local development

Set `SESSION_COOKIE_SECURE=False` in `app.py` when using local HTTP.

```bash
python3 app.py
```

The application is available at http://127.0.0.1:5000.

## Usage

Register an account and upload your reference files through the **Manage Files** interface.

| Directory | Content |
|---|---|
| `data/<username>/cv/` | Reference CV (`.json`) |
| `data/<username>/cover-letter/` | Reference cover letter (`.json`) |
| `data/<username>/instructions/` | Generation instructions (`.txt`) |
| `application-templates/<username>/cv/` | CV templates (`.tex.j2`) |
| `application-templates/<username>/cover-letter/` | Cover letter templates (`.tex.j2`) |

LaTeX templates use custom Jinja2 delimiters to avoid conflicts with LaTeX syntax.

| Delimiter | Purpose |
|---|---|
| `((( ... )))` | Variables |
| `((* ... *))` | Control blocks |
| `((# ... #))` | Comments |

From the generator interface, configure your LLM credentials, select your files and paste the job description.

The provider must support OpenAI-compatible Responses API structured outputs.

## Deployment

The following deployment assumes:

- Working directory: `/var/www/ApplyTo`
- Virtual environment: `menv`
- Gunicorn port: `8085`
- Domain: `applyto.example.com`

Set `SESSION_COOKIE_SECURE=True` in `app.py` for HTTPS deployment.

### Service account

```bash
cd /var/www/ApplyTo

sudo useradd -r -U -s /usr/sbin/nologin applyto

sudo chgrp -R applyto .
sudo chmod 1770 .
sudo chown -R applyto:applyto data application-templates
sudo chmod 640 secret.key
```


### Systemd

Create `/etc/systemd/system/applyto.service`.

```ini
[Unit]
Description=ApplyTo
After=network.target

[Service]
Type=exec

User=applyto
Group=applyto

WorkingDirectory=/var/www/ApplyTo

Environment=PYTHONUNBUFFERED=1
Environment=PYTHONDONTWRITEBYTECODE=1

UMask=0077

ExecStart=/usr/bin/env ./menv/bin/python -m gunicorn \
    --bind 127.0.0.1:8085 \
    --workers 2 \
    --timeout 200 \
    --graceful-timeout 200 \
    --umask 63 \
    --error-logfile - \
    app:app

ExecReload=/bin/kill -HUP $MAINPID

Restart=on-failure
RestartSec=5s

KillMode=mixed
TimeoutStopSec=215s

PrivateTmp=true
ProtectSystem=full

[Install]
WantedBy=multi-user.target
```

Enable and start the service.

```bash
sudo systemctl daemon-reload
sudo systemctl enable --now applyto.service
```

### NGINX

Replace `applyto.example.com` with your own domain and configure its DNS records accordingly.

Generate the TLS certificate before enabling the HTTPS configuration.

```bash
sudo certbot certonly --nginx -d applyto.example.com
```

Create the HTTP Basic Authentication credentials.

```bash
sudo htpasswd -cB -C 12 /etc/nginx/.htpasswd-applyto username

sudo chown root:www-data /etc/nginx/.htpasswd-applyto
sudo chmod 640 /etc/nginx/.htpasswd-applyto
```

Create `/etc/nginx/sites-available/applyto`.

```nginx
server {

    listen 80;
    listen [::]:80;

    server_name applyto.example.com;

    return 301 https://applyto.example.com$request_uri;
}

server {

    listen 443 ssl http2;
    listen [::]:443 ssl http2;

    server_name applyto.example.com;

    ssl_certificate /etc/letsencrypt/live/applyto.example.com/fullchain.pem;
    ssl_certificate_key /etc/letsencrypt/live/applyto.example.com/privkey.pem;

    ssl_protocols TLSv1.2 TLSv1.3;

    access_log /var/log/nginx/applyto_access.log;
    error_log /var/log/nginx/applyto_error.log;

    auth_basic "ApplyTo";
    auth_basic_user_file /etc/nginx/.htpasswd-applyto;

    client_max_body_size 512k;

    location / {

        proxy_pass http://127.0.0.1:8085;

        proxy_http_version 1.1;

        proxy_set_header Host $host;
        proxy_set_header X-Real-IP $remote_addr;
        proxy_set_header X-Forwarded-For $proxy_add_x_forwarded_for;
        proxy_set_header X-Forwarded-Proto $scheme;

        proxy_set_header Authorization "";
        proxy_set_header Connection "";

        proxy_connect_timeout 10s;
        proxy_read_timeout 210s;
        proxy_send_timeout 210s;
    }
}
```

Enable the configuration.

```bash
sudo ln -s /etc/nginx/sites-available/applyto \
    /etc/nginx/sites-enabled/applyto

sudo nginx -t && sudo systemctl reload nginx
```



