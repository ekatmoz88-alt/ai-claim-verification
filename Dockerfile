FROM python:3.12-slim

RUN apt-get update \
    && apt-get install -y --no-install-recommends git \
    && rm -rf /var/lib/apt/lists/*


ENV PYTHONDONTWRITEBYTECODE=1
ENV PYTHONUNBUFFERED=1

WORKDIR /app

COPY .git/ ./.git/

COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

COPY src/ ./src/
COPY tests/ ./tests/
COPY docs/ ./docs/
COPY verification/schema/ ./verification/schema/
COPY verification/examples/ ./verification/examples/

CMD ["python", "-m", "pytest", "tests", "-q"]
