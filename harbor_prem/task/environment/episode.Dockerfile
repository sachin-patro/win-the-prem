FROM python:3.12-slim
WORKDIR /app
COPY prem prem
COPY episode.py settings.json ./
COPY harbor_prem harbor_prem
CMD ["python", "-u", "episode.py"]
