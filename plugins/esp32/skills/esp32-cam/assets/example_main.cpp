// Приклад: як зібрати докупи модулі з теки src/ цього скіла.
//
// Кнопка IO0 програматора робить знімок на картку; сторінки з теки web/
// віддаються з прошивки; живе зображення — http://<адреса>:<STREAM_PORT>/stream;
// нова прошивка приймається через POST /api/update.
//
// Модулі camera/shutter/stream і всі шматки нижче взято з проєкту, що працює
// на платі. Сам цей файл у такому вигляді лише компілювався (ядро Arduino
// 2.0.17 і 3.3.12), на платі його не запускали. Wi-Fi тут найпростіший —
// власна відкрита мережа; у справжньому проєкті його дає модуль Wi-Fi зі
// скіла esp32:new-project.

#include <Arduino.h>
#include <SD_MMC.h>
#include <Update.h>
#include <WebServer.h>
#include <WiFi.h>
#include <fcntl.h>
#include <unistd.h>

#include "cam_config.h"
#include "camera.h"
#include "shutter.h"
#include "stream.h"
#include "web_assets.h"

WebServer server(80);

const char* MOUNT_POINT = "/sdcard";
bool        cardReady   = false;
uint32_t    nextNumber  = 1;

// Гасить спалах. Вивід спалаху сусідить із карткою пам'яті, і під час її
// підключення драйвер картки може перевести його у вхід із підтяжкою (тоді
// світлодіод ледь жевріє) — тому після кожного підключення картки заново
// робимо вивід виходом.
void flashLedOff() {
  pinMode(FLASH_LED_PIN, OUTPUT);
  digitalWrite(FLASH_LED_PIN, LOW);
}

bool cardBegin() {
  // 1-бітний режим: картка займає лише GPIO2, 14, 15. Вивід 4 (спалах)
  // і виводи 12, 13 лишаються вільними.
  cardReady = SD_MMC.begin(MOUNT_POINT, true) && SD_MMC.cardType() != CARD_NONE;
  flashLedOff();
  if (cardReady && !SD_MMC.exists("/photos")) SD_MMC.mkdir("/photos");
  return cardReady;
}

// Пише файл на картку. Кадр камери лежить у зовнішній пам'яті (PSRAM), а
// звідти драйвер картки вміє писати лише по одному сектору — це вп'ятеро
// повільніше. Тому переносимо дані порціями через буфер у звичайній пам'яті.
bool writeFile(const String& path, const uint8_t* data, size_t len) {
  static const size_t CHUNK = 16 * 1024;
  static uint8_t* chunk = (uint8_t*)heap_caps_malloc(CHUNK, MALLOC_CAP_DMA);
  if (!chunk) return false;

  String full = String(MOUNT_POINT) + path;
  int fd = open(full.c_str(), O_WRONLY | O_CREAT | O_TRUNC, 0644);
  if (fd < 0) return false;

  bool ok = true;
  for (size_t done = 0; done < len && ok; ) {
    size_t part = min(CHUNK, len - done);
    memcpy(chunk, data + done, part);
    ok = write(fd, chunk, part) == (ssize_t)part;
    done += part;
  }
  ok = (close(fd) == 0) && ok;
  if (!ok) unlink(full.c_str());       // недописаний файл не лишаємо
  return ok;
}

// Знімок повного розміру на картку. Порядок кроків важливий: камеру займаємо
// на весь час, поки сенсор у режимі знімка, і повертаємо живе зображення до
// того, як її звільнити.
bool takePhoto() {
  if (!cameraReady() || !cardReady) return false;
  if (!cameraLock(6000)) return false;

  bool ok = false;
  camera_fb_t* fb = cameraGrabPhoto(PHOTO_QUALITY, PHOTO_SKIP_FRAMES);
  if (!fb && cameraRestart()) {        // камера не дає кадрів — перезапускаємо і пробуємо ще раз
    shutterBegin();
    fb = cameraGrabPhoto(PHOTO_QUALITY, PHOTO_SKIP_FRAMES);
  }
  if (fb) {
    char path[40];
    snprintf(path, sizeof(path), "/photos/IMG_%05u.jpg", (unsigned)nextNumber);
    ok = writeFile(path, fb->buf, fb->len);
    if (ok) nextNumber++;
    esp_camera_fb_return(fb);
  }

  cameraRestoreStream();
  cameraUnlock();
  return ok;
}

// Файл веб-застосунку з прошивки. Браузер пам'ятає мітку версії (ETag) і
// вдруге файл не завантажує, доки його не змінить нова прошивка.
void sendAsset(const WebAsset& asset) {
  server.sendHeader("ETag", asset.etag);
  server.sendHeader("Cache-Control", "no-cache");
  if (server.header("If-None-Match") == asset.etag) {
    server.send(304, asset.mime, "");
    return;
  }
  server.sendHeader("Content-Encoding", "gzip");
  server.send_P(200, asset.mime, (PGM_P)asset.data, asset.end - asset.data);
}

// --- POST /api/update: нова прошивка через Wi-Fi (поле форми firmware) ---

bool updateOk     = false;
bool updateLocked = false;

void handleUpdateData() {
  HTTPUpload& upload = server.upload();
  if (upload.status == UPLOAD_FILE_START) {
    // У справжньому проєкті тут ще відмова для відкритої мережі налаштування:
    // updateOk = !wifiPortalFromSetupNetwork();
    updateLocked = cameraLock(5000);            // на час запису зупиняємо потік відео
    updateOk     = Update.begin(UPDATE_SIZE_UNKNOWN);
  } else if (upload.status == UPLOAD_FILE_WRITE) {
    if (updateOk && Update.write(upload.buf, upload.currentSize) != upload.currentSize) updateOk = false;
  } else if (upload.status == UPLOAD_FILE_END) {
    if (updateOk) updateOk = Update.end(true);
  } else if (upload.status == UPLOAD_FILE_ABORTED) {
    Update.abort();
    updateOk = false;
  }
}

void handleUpdateDone() {
  if (updateLocked) { cameraUnlock(); updateLocked = false; }
  if (!updateOk) {
    server.send(400, "text/plain; charset=utf-8", String("Прошивку не прийнято: ") + Update.errorString() + "\n");
    return;
  }
  server.send(200, "text/plain; charset=utf-8", "Прошивку записано, пристрій перезапускається.\n");
  delay(500);
  ESP.restart();
}

void setup() {
  Serial.begin(115200);
  flashLedOff();

  cameraBegin();
  cardBegin();
  shutterBegin();                       // після запуску камери

  WiFi.softAP("ESP32-CAM-Example");

  for (size_t i = 0; i < WEB_ASSET_COUNT; i++) {
    const WebAsset* asset = &WEB_ASSETS[i];
    server.on(asset->path, HTTP_GET, [asset]() { sendAsset(*asset); });
    if (strcmp(asset->path, "/index.html") == 0) {
      server.on("/", HTTP_GET, [asset]() { sendAsset(*asset); });
    }
  }
  server.on("/api/update", HTTP_POST, handleUpdateDone, handleUpdateData);
  static const char* wantedHeaders[] = {"If-None-Match"};
  server.collectHeaders(wantedHeaders, 1);
  server.begin();

  streamBegin();
}

void loop() {
  server.handleClient();

  if (shutterClicked()) {
    delay(150);                         // камера щойно знову отримала тактовий сигнал
    takePhoto();
  }
  delay(2);                             // даємо попрацювати фоновим задачам Wi-Fi
}
