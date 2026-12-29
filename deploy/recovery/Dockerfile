FROM python:3.13-alpine
RUN pip install --no-cache-dir --disable-pip-version-check redis==6.4.0
WORKDIR /lab
COPY lab.py .
USER 65534:65534
ENV PYTHONDONTWRITEBYTECODE=1
CMD ["python", "-u", "lab.py"]
