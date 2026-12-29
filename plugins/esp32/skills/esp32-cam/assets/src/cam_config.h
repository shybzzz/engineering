// Налаштування камери плати ESP32-CAM (AI-Thinker): виводи, розміри кадрів,
// порт живого зображення. Назви пристрою, мережі тощо — у коді проєкту.

#pragma once
#include <Arduino.h>
#include <esp_camera.h>

// ---------------------- Камера (плата AI-Thinker) ------------------------
#define CAM_PIN_PWDN   32
#define CAM_PIN_RESET  -1
#define CAM_PIN_XCLK    0     // тактовий сигнал камери; на цій самій лінії висить кнопка IO0 програматора
#define CAM_PIN_SIOD   26
#define CAM_PIN_SIOC   27
#define CAM_PIN_D7     35
#define CAM_PIN_D6     34
#define CAM_PIN_D5     39
#define CAM_PIN_D4     36
#define CAM_PIN_D3     21
#define CAM_PIN_D2     19
#define CAM_PIN_D1     18
#define CAM_PIN_D0      5
#define CAM_PIN_VSYNC  25
#define CAM_PIN_HREF   23
#define CAM_PIN_PCLK   22

// ----------------------------- Інші виводи -------------------------------
#define FLASH_LED_PIN   4     // білий світлодіод-спалах (світиться від HIGH); він же — лінія картки в 4-бітному режимі
#define RED_LED_PIN    33     // червоний світлодіод на звороті плати (світиться від LOW)
#define EXTRA_BUTTON_PIN 13   // додаткова кнопка між цим виводом і GND; -1 — немає
                              // (вивід вільний, лише якщо картка працює в 1-бітному режимі)

// ------------------------------ Кадри ------------------------------------
#define STREAM_FRAME_SIZE   FRAMESIZE_VGA    // живе зображення: 640x480
#define STREAM_QUALITY      12               // 0..63, менше — краща якість і більший кадр
#define STREAM_FRAME_MS     70               // не частіше одного кадру на стільки мс (~14 кадрів/с)
#define PHOTO_FRAME_SIZE    FRAMESIZE_UXGA   // знімок: 1600x1200
#define PHOTO_QUALITY       10
#define PHOTO_SKIP_FRAMES   1                // скільки кадрів пропустити після перемикання на розмір знімка:
                                             // на першому ще стара витримка, а з п'ятого на якийсь час зеленіє колір
#define PHOTO_EXPOSURE_BOOST 220             // у скільки разів (x100) знімку треба більше "витримка x підсилення",
                                             // ніж живому зображенню, щоб вийти такої самої яскравості

// Порт 81 у стартовому скетчі скіла esp32:new-project займає канал стану
// (WebSocket), тому живе зображення — на сусідньому.
#define STREAM_PORT         82               // http://<адреса>:82/stream
