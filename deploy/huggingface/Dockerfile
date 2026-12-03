# FinSight AI — Hugging Face Docker Space imajı (kullanıcı testi, NFR-11).
#
# Bu dosya Space deposunun kökünde "Dockerfile" adıyla durur; Space deposunu
# scripts/hf_space_hazirla.py üretir (docs/huggingface-spaces-kurulum.md).
# Kök Dockerfile'dan farkları (Hugging Face kuralları):
# - Kapsayıcı kullanıcı kimliği 1000 ile çalışır; dosyalar o kullanıcıya ait olmalı.
# - Dışarı açılan port 7860 (README'deki app_port).
# - Disk kalıcı değil: analiz edilmiş veritabanı imaja gömülür (data/finsight.db, soru kayıtları
#   ve yerel yollar temizlenmiş kopya). Yeniden başlatmada bu kopyaya geri dönülür.
# - ML paketleri varsayılan olarak kurulur ve modeller derlemede indirilir: veritabanındaki
#   gömmeler paraphrase-multilingual-MiniLM-L12-v2 ile üretildi; soru gömmesi aynı modeli
#   kullanmazsa RAG uyumsuz parçaları kullanamaz.

# ---- 1. aşama: arayüzü derle ---------------------------------------------------------------
FROM node:22-slim AS frontend
WORKDIR /build/frontend
COPY frontend/package.json frontend/package-lock.json ./
RUN npm ci --no-audit --no-fund
COPY frontend/build.mjs frontend/index.html frontend/tsconfig.json ./
COPY frontend/src ./src
ENV FINSIGHT_API_BASE=""
RUN npm run build

# ---- 2. aşama: Python backend + derlenmiş arayüz + hazır veritabanı -------------------------
FROM python:3.12-slim
ARG INSTALL_ML=1

RUN useradd -m -u 1000 user
ENV HOME=/home/user \
    PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    HF_HOME=/home/user/.hf_cache
WORKDIR /home/user/app

COPY backend/requirements.txt backend/requirements-ml.txt ./
RUN pip install --no-cache-dir -r requirements.txt \
 && if [ "$INSTALL_ML" = "1" ]; then \
      pip install --no-cache-dir torch --index-url https://download.pytorch.org/whl/cpu \
      && pip install --no-cache-dir -r requirements-ml.txt; \
    fi

# WORKDIR root olarak oluşturulur; UID 1000 kullanıcısı uygulama klasörüne yazamazsa start.sh
# önbellek klasörünü açamaz, SQLite da veritabanının yanına günlük (WAL) dosyası yazamaz.
RUN mkdir -p /home/user/app/data /home/user/app/.sec_cache \
 && chown -R user:user /home/user/app

USER user
# Modeller derlemede indirilir: ilk soru / ilk analiz model indirmeyi beklemez.
RUN if [ "$INSTALL_ML" = "1" ]; then python -c "\
from sentence_transformers import SentenceTransformer; \
SentenceTransformer('sentence-transformers/paraphrase-multilingual-MiniLM-L12-v2'); \
from transformers import AutoTokenizer, AutoModelForSequenceClassification; \
AutoTokenizer.from_pretrained('ProsusAI/finbert'); \
AutoModelForSequenceClassification.from_pretrained('ProsusAI/finbert')"; fi

COPY --chown=user backend/finsight ./finsight
COPY --chown=user --from=frontend /build/frontend/dist ./frontend_dist
COPY --chown=user data/finsight.db ./data/finsight.db
COPY --chown=user start.sh ./start.sh

# Herkese açık test oturumu için sınırlar (docs/guvenlik/duzeltmeler.md). Space ayarlarındaki
# "Variables" ile ezilebilir. Sorular varsayılan olarak kaydedilmez (SEC-19).
ENV FINSIGHT_FRONTEND_DIST=/home/user/app/frontend_dist \
    DATABASE_URL=sqlite:////home/user/app/data/finsight.db \
    SEC_CACHE_DIR=/home/user/app/.sec_cache \
    FINSIGHT_QA_LOG=0 \
    FINSIGHT_WARM_EMBEDDER=1 \
    FINSIGHT_ASK_PER_MINUTE=20 \
    FINSIGHT_LLM_DAILY_LIMIT=150 \
    FINSIGHT_MAX_CONCURRENT_JOBS=1 \
    FINSIGHT_MAX_QUEUED_JOBS=2

EXPOSE 7860
CMD ["sh", "start.sh"]
