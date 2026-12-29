// Файли веб-застосунку, вбудовані у прошивку (стиснуті gzip).
// Саму таблицю створює tools/embed_web.py з теки web/ — див. web_assets.cpp.

#pragma once
#include <Arduino.h>

struct WebAsset {
  const char*    path;    // адреса на сайті пристрою, наприклад "/app.js"
  const char*    mime;    // тип вмісту
  const char*    etag;    // мітка версії: браузер не завантажує файл удруге, якщо він не змінився
  const uint8_t* data;    // стиснуті дані
  const uint8_t* end;     // кінець даних
};

extern const WebAsset WEB_ASSETS[];
extern const size_t   WEB_ASSET_COUNT;
