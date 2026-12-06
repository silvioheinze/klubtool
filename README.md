# Klubtool

A modern Django-based political group management system built with Docker, PostgreSQL, and Nginx.

## 🛠️ Tech Stack

- **Backend**: Django 6.0
- **Database**: PostgreSQL 17
- **Web Server**: Nginx 1.25
- **Containerization**: Docker & Docker Compose
- **Authentication**: django-allauth
- **Audit Logging**: django-auditlog
- **Frontend**: Bootstrap 5, Bootstrap Icons
- **Python**: 3.13

## 🚀 Quick Start

### 1. Clone the Repository

```bash
git clone <repository-url>
cd klubtool
```

### 2. Set Up Environment Variables

Copy the example environment file and configure it:

```bash
cp env.example .env
```

#### Generating a Django Secret Key

To generate a secure Django secret key:

```bash
# Run this command to generate a secret key
docker compose exec app python -c "from django.core.management.utils import get_random_secret_key; print(get_random_secret_key())"
```

Copy the generated key and replace `your-secret-key-here-change-this-in-production` in your `.env` file with the actual secret key.

### 3. Build and Start the Application

```bash
# Build and start all services
docker compose up --build -d

# Check service status
docker compose ps
```

### 4. Run Database Migrations

```bash
# Apply database migrations
docker compose exec app python manage.py migrate

# Collect static files
docker compose exec app python manage.py collectstatic --noinput
```

### 5. Create a Superuser (Optional)

```bash
docker compose exec app python manage.py createsuperuser
```

## MCP

Klubtool exposes an MCP server at `/mcp/` for tools like Claude (district events, motions, inquiries). Setup, tool reference, and examples: **[docs/MCP.md](docs/MCP.md)**.

## 🛠️ Development

```bash
# Start development environment
docker compose up -d

# View logs
docker compose logs -f app

# Run Django shell
docker compose exec app python manage.py shell

# Run tests
docker compose exec app python manage.py test
```

### Static Files

```bash
# Collect static files
docker compose exec app python manage.py collectstatic --noinput

# Find static files
docker compose exec app python manage.py findstatic css/bootstrap.min.css
```

## 🤝 Contributing

1. Fork the repository
2. Create a feature branch
3. Make your changes
4. Add tests if applicable
5. Submit a pull request

## 📄 License

This project is licensed under the European Union Public Licence v. 1.2 (EUPL-1.2) - see the [LICENSE](LICENSE) file for details.