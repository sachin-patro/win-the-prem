FROM python:3.12-slim
WORKDIR /app
COPY prem prem
COPY episode.py settings.json LICENSE THIRD_PARTY_NOTICES.md ./
COPY harbor_prem harbor_prem
CMD ["python", "-u", "episode.py"]
