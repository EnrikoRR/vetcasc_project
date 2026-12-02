# VetCasc – Streamlit app in a Docker container
#
# Build:  docker build -t vetcasc .
# Run:    docker run --rm -p 8501:8501 vetcasc
# Open:   http://localhost:8501

# Same Python version the project was tested on (3.11+ is required)
FROM python:3.13-slim

# No .pyc files, print logs straight away, keep pip quiet and the image small
ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1 \
    PIP_DISABLE_PIP_VERSION_CHECK=1

WORKDIR /app

# Install the packages first, so this layer is reused when only the code changes
COPY requirements.txt .
RUN pip install -r requirements.txt

# Copy the code, the register CSVs (data/raw) and the rule tables (data/rules)
COPY . .

# Build vetcasc.db inside the image. Expired authorisations are dropped relative
# to the build date, so rebuild the image after downloading new register files.
RUN python build_db.py

# Run the app as a normal user, not root
RUN useradd --create-home appuser
USER appuser

EXPOSE 8501

# Docker marks the container healthy once Streamlit answers on its health endpoint
HEALTHCHECK --interval=30s --timeout=5s --start-period=20s --retries=3 \
    CMD python -c "import urllib.request; urllib.request.urlopen('http://localhost:8501/_stcore/health')"

# 0.0.0.0 is needed so the app is reachable from outside the container
CMD ["streamlit", "run", "app.py", \
     "--server.address=0.0.0.0", \
     "--server.port=8501", \
     "--server.headless=true", \
     "--browser.gatherUsageStats=false"]
