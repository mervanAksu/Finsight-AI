# Eski (yalnızca backend) imaj. Önerilen: depo kökündeki Dockerfile (arayüz + backend tek imaj):
#   docker build -t finsight-ai .   (depo kökünden)
FROM python:3.12-slim

WORKDIR /app
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt
COPY . .
RUN useradd --create-home --uid 10001 finsight && chown -R finsight /app
USER finsight

EXPOSE 8000
CMD ["uvicorn", "finsight.api:app", "--host", "0.0.0.0", "--port", "8000"]
