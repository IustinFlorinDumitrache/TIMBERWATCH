# TimberWatch - pipeline (Python): actualizare automata din Copernicus
FROM python:3.12-slim
ENV PYTHONUNBUFFERED=1 MPLBACKEND=Agg
# biblioteci de sistem cerute de rasterio/GDAL
RUN apt-get update && apt-get install -y --no-install-recommends libexpat1 \
    && rm -rf /var/lib/apt/lists/*
WORKDIR /app/src
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt
COPY *.py ./
# config.py: ROOT = /app  ->  datele in /app/data (montat din C:\data)
VOLUME ["/app/data", "/root/.local/share/openeo-python-client"]
CMD ["python", "update.py", "--loop"]
