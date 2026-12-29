FROM python:3.13-slim
WORKDIR /srv/atlas
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1 HOST=0.0.0.0 PORT=8765
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt
RUN useradd --create-home atlas && chown atlas:atlas /srv/atlas
USER atlas
COPY model.py build.py dense.py ./
RUN python model.py && python build.py && python dense.py
COPY app.py index.html benchmark.py test_http.py test_search.py ./
EXPOSE 8765
HEALTHCHECK --interval=30s --timeout=5s --start-period=20s --retries=3 CMD python -c "import os,urllib.request;urllib.request.urlopen('http://127.0.0.1:'+os.environ['PORT']+'/ready',timeout=3)"
CMD ["python", "app.py"]
