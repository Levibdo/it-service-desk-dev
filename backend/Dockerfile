FROM python:3.12.14-slim AS api
WORKDIR /srv
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1
COPY requirements.txt .
RUN python -m pip install --no-cache-dir -r requirements.txt && python -m pip check
COPY app/ app/
COPY migrations/ migrations/
COPY alembic.ini .
USER 10001:10001
CMD ["python", "-m", "uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8000", "--no-access-log"]

FROM api AS tests
USER root
COPY requirements-test.txt .
RUN python -m pip install --no-cache-dir -r requirements-test.txt && python -m pip check
COPY tests/ tests/
USER 10001:10001
CMD ["python", "-m", "unittest", "discover", "-s", "tests", "-v"]
