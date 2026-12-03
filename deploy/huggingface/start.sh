#!/bin/sh
# FinSight AI — Hugging Face Space başlatıcısı.
# Hugging Face çalışma anında SPACE_HOST verir ("<sahip>-<space>.hf.space", özel alan adı varsa
# virgülle eklenir). Sunucu yalnızca izinli Host / Origin değerlerini kabul ettiği için
# (SEC-01, SEC-03) bu adlar izin listesine eklenir. Space "Variables" ile
# FINSIGHT_ALLOWED_HOSTS / FINSIGHT_CORS_ORIGINS verilmişse onlar kullanılır.
set -e

if [ -n "$SPACE_HOST" ]; then
  if [ -z "$FINSIGHT_ALLOWED_HOSTS" ]; then
    FINSIGHT_ALLOWED_HOSTS="$SPACE_HOST"
  fi
  if [ -z "$FINSIGHT_CORS_ORIGINS" ]; then
    origins=""
    for h in $(echo "$SPACE_HOST" | tr ',' ' '); do
      origins="${origins:+$origins,}https://$h"
    done
    FINSIGHT_CORS_ORIGINS="$origins"
  fi
  export FINSIGHT_ALLOWED_HOSTS FINSIGHT_CORS_ORIGINS
fi

mkdir -p "$SEC_CACHE_DIR"
echo "FinSight AI: izinli Host = ${FINSIGHT_ALLOWED_HOSTS:-yalnızca yerel}"
exec uvicorn finsight.api:app --host 0.0.0.0 --port 7860
