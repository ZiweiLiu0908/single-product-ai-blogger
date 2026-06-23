FROM node:24-alpine AS frontend-build
WORKDIR /src/frontend
COPY frontend/package.json ./
RUN npm install
COPY frontend/ ./
RUN npm run build

FROM python:3.13-slim
WORKDIR /app
ENV APP_ROOT=/app
ENV DATA_DIR=/data
ENV PRD_PATH=/app/单品带货品牌号创建模块PRD.md
ENV PYTHONUNBUFFERED=1

COPY backend/requirements.txt ./requirements.txt
RUN pip install --no-cache-dir -r requirements.txt

COPY backend/app ./app
COPY 单品带货品牌号创建模块PRD.md ./单品带货品牌号创建模块PRD.md
COPY --from=frontend-build /src/frontend/dist ./static

EXPOSE 8000
CMD ["uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8000"]
