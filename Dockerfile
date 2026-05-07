# text-to-diagrams Web 服务镜像
#
# 单阶段构建,镜像里只有运行所需:库本体 + fastapi + uvicorn + 静态文件。
# 不带任何 LLM 凭证;凭证通过 docker run -e 或 compose 的 env_file 注入。

FROM python:3.11-slim AS runtime

# 关闭 Python 输出缓冲,日志直出
ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1 \
    PIP_DISABLE_PIP_VERSION_CHECK=1

WORKDIR /app

# 先拷贝构建相关文件以利用 Docker 层缓存
COPY pyproject.toml README.md ./
COPY src/ ./src/
COPY server/ ./server/

# 装库本身 + web extras
RUN pip install --no-cache-dir ".[web]"

# 用非 root 运行
RUN useradd --system --uid 1000 --shell /usr/sbin/nologin app \
    && chown -R app:app /app
USER app

EXPOSE 8011

# 健康检查由 docker-compose 配,这里给个默认
HEALTHCHECK --interval=30s --timeout=5s --start-period=10s --retries=3 \
  CMD python -c "import urllib.request,sys;\
sys.exit(0 if urllib.request.urlopen('http://127.0.0.1:8011/api/health',timeout=3).status==200 else 1)" \
  || exit 1

CMD ["uvicorn", "server.app:app", "--host", "0.0.0.0", "--port", "8011"]
