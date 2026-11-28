# TimberWatch - pipeline (Python): actualizare automata din Copernicus
FROM python:3.12-slim
ENV PYTHONUNBUFFERED=1 MPLBACKEND=Agg
WORKDIR /app/src
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt
COPY *.py ./
# config.py: ROOT = /app  ->  datele in /app/data (montat din C:\data)
VOLUME ["/app/data", "/root/.local/share/openeo-python-client"]
CMD ["python", "update.py", "--loop"]
