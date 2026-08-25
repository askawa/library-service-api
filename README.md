# Library Service API

A Django REST API for a library. It manages users, books, borrowings, payments,
fines, and Telegram notifications. There is no front end.

## Main features

- Registration and JWT login
- Book and inventory management
- Borrowing and returning books
- Stripe test payments and overdue fines
- Telegram notifications
- Swagger and ReDoc documentation
- Automated tests

The local setup uses SQLite. Docker uses PostgreSQL. Django Q2 handles
background tasks, and Stripe Checkout runs in test mode.

## Run locally

Python 3.12 or newer is recommended.

```bash
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
cp .env.example .env
python manage.py migrate
python manage.py createsuperuser
python manage.py setup_periodic_tasks
python manage.py runserver
```

Useful pages:

- Swagger: <http://127.0.0.1:8000/api/docs/>
- ReDoc: <http://127.0.0.1:8000/api/redoc/>
- Admin: <http://127.0.0.1:8000/admin/>

Run Django Q2 in a second terminal to send Telegram notifications:

```bash
source .venv/bin/activate
python manage.py qcluster
```

## Run with Docker

Create the environment file and start all services:

```bash
cp .env.example .env
docker compose up --build
```

This starts PostgreSQL, the Django API, and the Django Q2 worker. Open Swagger
at <http://127.0.0.1:8000/api/docs/>.

Create an admin user in another terminal:

```bash
docker compose exec web python manage.py createsuperuser
```

## Environment variables

Fill in the values in `.env`:

- `DJANGO_SECRET_KEY`
- `DJANGO_DEBUG`
- `DJANGO_ALLOWED_HOSTS`
- `SITE_URL`
- `STRIPE_SECRET_KEY`
- `TELEGRAM_BOT_TOKEN`
- `TELEGRAM_CHAT_ID`
- `Q_CLUSTER_SYNC`
- `POSTGRES_DB`
- `POSTGRES_USER`
- `POSTGRES_PASSWORD`
- `POSTGRES_HOST`
- `POSTGRES_PORT`

Do not commit real keys. Stripe and Telegram are skipped when their keys are
not set.

## API endpoints

All endpoints start with `/api/`.

### Users

- `POST /api/users/` — register
- `POST /api/users/token/` — log in and get JWT tokens
- `POST /api/users/token/refresh/` — refresh a token
- `GET /api/users/me/` — view your profile
- `PUT/PATCH /api/users/me/` — update your profile

Use the access token in protected requests:

```text
Authorization: Bearer <access-token>
```

### Books

- `GET /api/books/` — list books
- `GET /api/books/{id}/` — view one book
- `POST /api/books/` — add a book (staff only)
- `PUT/PATCH /api/books/{id}/` — update a book (staff only)
- `DELETE /api/books/{id}/` — delete a book (staff only)

### Borrowings

- `POST /api/borrowings/` — borrow a book
- `GET /api/borrowings/` — list borrowings
- `GET /api/borrowings/{id}/` — view one borrowing
- `POST /api/borrowings/{id}/return/` — return a book

Available filters:

- `?user_id=<id>` — borrowings for one user (staff only)
- `?is_active=true` — books that are not returned
- `?is_active=false` — returned books

Borrowing a book lowers its inventory by one. Returning it adds one back.

### Payments

- `GET /api/payments/success/?session_id=...` — confirm a Stripe payment
- `GET /api/payments/cancel/` — cancel page

The borrowing price is the number of days multiplied by the daily book fee.
Late returns create a fine with a doubled daily fee.

## Stripe test setup

1. Create a Stripe account and copy its test secret key to `.env`.
2. Create a borrowing and open its `session_url`.
3. Pay with test card `4242 4242 4242 4242`.

Use any future expiry date and any three-digit CVC.

## Telegram setup

1. Create a bot with Telegram `@BotFather`.
2. Add its token to `.env`.
3. Send a message to the bot or add it to an admin group.
4. Get the chat ID from `https://api.telegram.org/bot<TOKEN>/getUpdates`.
5. Add the chat ID to `.env` and run `python manage.py qcluster`.

The project sends messages about new borrowings, payments, and overdue books.

## Tests

```bash
coverage run manage.py test
coverage report
flake8 .
```

The minimum required coverage is 60%.
