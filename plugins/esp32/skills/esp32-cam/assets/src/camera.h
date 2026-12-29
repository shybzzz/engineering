// Камера: запуск, спільний доступ із двох задач, знімок повного розміру.

#pragma once
#include <Arduino.h>
#include <esp_camera.h>

// Запускає камеру. false — камеру не знайдено (перевір шлейф).
bool cameraBegin();
bool cameraReady();

// Вимикає і знову запускає камеру — на випадок, якщо вона перестала давати
// кадри. Викликати лише із зайнятою камерою (cameraLock). Після перезапуску
// треба заново викликати cameraSetRotated() і shutterBegin().
bool cameraRestart();

// Камерою користуються дві задачі: потік відео і знімки. Хто бере кадр —
// спершу займає камеру, а повернувши кадр, звільняє її.
bool cameraLock(uint32_t waitMs);
void cameraUnlock();

// Перемикає камеру на вказаний розмір і повертає перший "чистий" кадр цього
// розміру (кілька кадрів після перемикання пропускає, поки вирівняється
// яскравість). Кадр треба повернути через esp_camera_fb_return().
// Викликати лише із зайнятою камерою (cameraLock).
camera_fb_t* cameraGrab(framesize_t size, int quality, int skipFrames);

// Кадр повного розміру для знімка. Автоматика сенсора після перемикання
// розміру підбирає яскравість заново і довго (понад секунду), тому на час
// знімка вона вимикається, а витримка й підсилення переносяться з живого
// зображення. Викликати лише із зайнятою камерою; після знімка обов'язково
// cameraRestoreStream().
camera_fb_t* cameraGrabPhoto(int quality, int skipFrames);

// Робить із кадру живого зображення вдвічі меншу мініатюру (JPEG).
// Пам'ять під *out після використання звільнити через free().
bool cameraMakeThumb(const uint8_t* jpeg, size_t len, uint8_t** out, size_t* outLen);

// Повертає камеру до розміру живого зображення.
void cameraRestoreStream();

// Перевернути зображення на 180° (якщо камера в корпусі стоїть догори дриґом).
void cameraSetRotated(bool rotated);

// Для налагодження зображення: поточні витримка й підсилення сенсора
// у вигляді {"aec":..,"gain":..}, і журнал останнього cameraGrab()
// (ті самі числа для кожного кадру), якщо ввімкнено cameraGrabDebug.
String cameraSensorInfo();
extern bool   cameraGrabDebug;
extern String cameraGrabLog;

// Розмір зображення, записаний у самому JPEG.
bool jpegDimensions(const uint8_t* data, size_t len, uint16_t& width, uint16_t& height);
