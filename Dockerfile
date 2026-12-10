# PathSaakshi as a hosted service (Hugging Face Spaces, or any Docker host).
# Visitors upload a DPR package as a zip; the built site in web/dist is served as is, so no Node step.
FROM python:3.11-slim

RUN useradd -m -u 1000 user
USER user
WORKDIR /home/user/app

COPY --chown=user requirements-server.txt .
RUN pip install --no-cache-dir --user -r requirements-server.txt

COPY --chown=user pathsaakshi ./pathsaakshi
COPY --chown=user web/dist ./web/dist

ENV HOST=0.0.0.0 PORT=7860 JOBS_DIR=/tmp/pathsaakshi-jobs PYTHONUNBUFFERED=1
EXPOSE 7860
CMD ["python", "-m", "pathsaakshi.serve"]
