# Levchary

[Levchary](https://levchary.soflance.com) is an online learning platform that connects students with instructors for one-to-one and group learning sessions.

## What it offers

- Browse instructor profiles, subjects, and available sessions.
- Search sessions and book lessons as a student.
- Manage instructor profiles, availability, sessions, and bookings.
- Support learning operations through dedicated student, instructor, and admin areas.

## Technology

- Python and Django
- SQLite for the default development database
- Django templates and static assets
- Stripe integration for payments

## Run locally

You will need Python and pip installed.

```bash
# Clone the repository and enter the project directory
python -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt

python manage.py migrate
python manage.py createsuperuser  # Optional: create an admin account
python manage.py runserver
```

Open [http://127.0.0.1:8000](http://127.0.0.1:8000) in your browser.

## Project layout

| Path | Purpose |
| --- | --- |
| `core/` | Django project configuration and URL routing |
| `apps/` | Main, student, instructor, user, and admin application logic |
| `templates/` | Django HTML templates |
| `assets/` | CSS, JavaScript, and other static assets |
| `media/` | User-uploaded media |

## Deployment

The included settings are intended as a starting point. Configure secure production secrets, allowed hosts, database, email, and payment credentials before deploying. Run `python manage.py collectstatic` as part of the production deployment process.