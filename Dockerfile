FROM python:3.12-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1

WORKDIR /service

RUN addgroup --system api && adduser --system --ingroup api api

COPY pyproject.toml README.md LICENSE ./
COPY app ./app

RUN python -m pip install --upgrade pip && python -m pip install .
RUN chown -R api:api /service

USER api
EXPOSE 8000

CMD ["uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8000"]
