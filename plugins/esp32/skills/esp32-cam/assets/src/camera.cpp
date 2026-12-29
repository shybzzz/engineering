#include "camera.h"
#include "cam_config.h"

namespace {

SemaphoreHandle_t camMutex = nullptr;
bool              ready    = false;
bool              isOv3660 = false;

struct Dim { uint16_t w, h; };

Dim frameDim(framesize_t size) {
  switch (size) {
    case FRAMESIZE_QVGA: return {320, 240};
    case FRAMESIZE_VGA:  return {640, 480};
    case FRAMESIZE_SVGA: return {800, 600};
    case FRAMESIZE_XGA:  return {1024, 768};
    case FRAMESIZE_SXGA: return {1280, 1024};
    case FRAMESIZE_UXGA: return {1600, 1200};
    default:             return {0, 0};      // розмір невідомий — не перевіряємо
  }
}

}  // namespace

bool   cameraGrabDebug = false;
String cameraGrabLog;

String cameraSensorInfo() {
  if (!ready) return "{}";
  sensor_t* s = esp_camera_sensor_get();
  if (s->id.PID != OV2640_PID) return "{}";
  // Регістри банку "сенсор" (ознака банку — біт 8 адреси)
  int reg45 = s->get_reg(s, 0x145, 0x3F);
  int reg10 = s->get_reg(s, 0x110, 0xFF);
  int reg04 = s->get_reg(s, 0x104, 0x03);
  int gain  = s->get_reg(s, 0x100, 0xFF);
  return "{\"aec\":" + String((reg45 << 10) | (reg10 << 2) | reg04) + ",\"gain\":" + String(gain) + "}";
}

bool jpegDimensions(const uint8_t* b, size_t n, uint16_t& width, uint16_t& height) {
  if (n < 4 || b[0] != 0xFF || b[1] != 0xD8) return false;
  size_t i = 2;
  while (i + 9 < n) {
    if (b[i] != 0xFF) { i++; continue; }
    uint8_t marker = b[i + 1];
    if (marker == 0xFF) { i++; continue; }
    if (marker == 0xD8 || marker == 0x01 || (marker >= 0xD0 && marker <= 0xD7)) { i += 2; continue; }
    if (marker == 0xDA) return false;                       // почались дані зображення
    uint16_t segLen = (uint16_t)((b[i + 2] << 8) | b[i + 3]);
    if (marker == 0xC0 || marker == 0xC1 || marker == 0xC2) {
      height = (uint16_t)((b[i + 5] << 8) | b[i + 6]);
      width  = (uint16_t)((b[i + 7] << 8) | b[i + 8]);
      return true;
    }
    i += 2 + segLen;
  }
  return false;
}

namespace {

// Запускає драйвер камери і ставить розмір живого зображення.
bool startDriver() {
  camera_config_t c = {};
  c.ledc_channel = LEDC_CHANNEL_0;
  c.ledc_timer   = LEDC_TIMER_0;
  c.pin_pwdn     = CAM_PIN_PWDN;
  c.pin_reset    = CAM_PIN_RESET;
  c.pin_xclk     = CAM_PIN_XCLK;
  c.pin_sccb_sda = CAM_PIN_SIOD;
  c.pin_sccb_scl = CAM_PIN_SIOC;
  c.pin_d7 = CAM_PIN_D7; c.pin_d6 = CAM_PIN_D6; c.pin_d5 = CAM_PIN_D5; c.pin_d4 = CAM_PIN_D4;
  c.pin_d3 = CAM_PIN_D3; c.pin_d2 = CAM_PIN_D2; c.pin_d1 = CAM_PIN_D1; c.pin_d0 = CAM_PIN_D0;
  c.pin_vsync    = CAM_PIN_VSYNC;
  c.pin_href     = CAM_PIN_HREF;
  c.pin_pclk     = CAM_PIN_PCLK;
  c.xclk_freq_hz = 20000000;
  c.pixel_format = PIXFORMAT_JPEG;

  // Пам'ять під кадри виділяється один раз, тому просимо одразу найбільший
  // розмір і найвищу якість; далі розмір лише зменшуємо.
  c.frame_size   = PHOTO_FRAME_SIZE;
  c.jpeg_quality = 4;
  c.fb_count     = 2;
  c.fb_location  = CAMERA_FB_IN_PSRAM;
  c.grab_mode    = CAMERA_GRAB_LATEST;      // завжди найсвіжіший кадр

  if (!psramFound()) {
    Serial.println("Увага: додаткової пам'яті PSRAM не знайдено — знімки будуть меншими.");
    c.frame_size  = FRAMESIZE_SVGA;
    c.fb_count    = 1;
    c.fb_location = CAMERA_FB_IN_DRAM;
    c.grab_mode   = CAMERA_GRAB_WHEN_EMPTY;
  }

  esp_err_t err = esp_camera_init(&c);
  if (err != ESP_OK) {
    Serial.printf("Камера не запустилась (помилка 0x%x). Перевір шлейф камери.\n", err);
    return false;
  }

  sensor_t* s = esp_camera_sensor_get();
  isOv3660 = (s->id.PID == OV3660_PID);
  if (isOv3660) {              // цей сенсор із заводу дає надто насичену й темну картинку
    s->set_brightness(s, 1);
    s->set_saturation(s, -2);
  }
  s->set_framesize(s, STREAM_FRAME_SIZE);
  s->set_quality(s, STREAM_QUALITY);

  Serial.printf("Камера працює (сенсор 0x%02x).\n", s->id.PID);
  return true;
}

}  // namespace

bool cameraBegin() {
  camMutex = xSemaphoreCreateMutex();
  ready    = startDriver();
  return ready;
}

bool cameraRestart() {
  esp_camera_deinit();
  delay(100);
  ready = startDriver();
  return ready;
}

bool cameraReady() {
  return ready;
}

bool cameraLock(uint32_t waitMs) {
  return ready && xSemaphoreTake(camMutex, pdMS_TO_TICKS(waitMs)) == pdTRUE;
}

void cameraUnlock() {
  xSemaphoreGive(camMutex);
}

camera_fb_t* cameraGrab(framesize_t size, int quality, int skipFrames) {
  if (!ready) return nullptr;

  // Без PSRAM пам'яті вистачає лише на кадр 800x600
  if (!psramFound() && size == PHOTO_FRAME_SIZE) size = FRAMESIZE_SVGA;

  // Перемикаємо сенсор, лише коли справді треба: кожне перемикання розміру,
  // навіть на той самий, скидає підібрану сенсором витримку.
  sensor_t* s = esp_camera_sensor_get();
  if (s->status.framesize != size) s->set_framesize(s, size);
  if (s->status.quality != quality) s->set_quality(s, quality);
  Dim want = frameDim(size);

  // Одразу після перемикання в черзі ще лежать кадри старого розміру, а перші
  // нові бувають надто світлими чи темними. Рахуємо лише кадри потрібного розміру.
  int good = 0;
  for (int attempt = 0; attempt < skipFrames + 8; attempt++) {
    camera_fb_t* fb = esp_camera_fb_get();
    if (!fb) continue;
    uint16_t w = 0, h = 0;
    bool ok = jpegDimensions(fb->buf, fb->len, w, h) && (want.w == 0 || (w == want.w && h == want.h));
    if (cameraGrabDebug) {
      if (cameraGrabLog.length()) cameraGrabLog += ',';
      cameraGrabLog += "{\"ms\":" + String(millis()) + ",\"w\":" + String(w) + ",\"len\":" + String(fb->len) +
                       ",\"s\":" + cameraSensorInfo() + "}";
    }
    if (ok && ++good > skipFrames) return fb;
    esp_camera_fb_return(fb);
  }
  return nullptr;
}

namespace {

// Регістр підсилення OV2640: молодші 4 біти — дробова частина (1 + n/16),
// кожен зі старших бітів подвоює.
float gainFromReg(int reg) {
  float gain = 1.0f + (reg & 0x0F) / 16.0f;
  for (int bit = 4; bit < 8; bit++) if (reg & (1 << bit)) gain *= 2;
  return gain;
}

int gainToReg(float gain) {
  int high = 0;
  while (gain >= 2.0f && high != 0xF0) { gain /= 2; high = (high << 1) | 0x10; }
  int low = constrain((int)lroundf((gain - 1.0f) * 16), 0, 15);
  return high | low;
}

int savedAec  = -1;     // витримка й підсилення живого зображення перед знімком
int savedGain = 0;

}  // namespace

camera_fb_t* cameraGrabPhoto(int quality, int skipFrames) {
  if (!ready) return nullptr;
  sensor_t* s = esp_camera_sensor_get();
  if (s->id.PID != OV2640_PID || !psramFound()) {
    savedAec = -1;
    return cameraGrab(PHOTO_FRAME_SIZE, quality, skipFrames + 10);     // інший сенсор: просто чекаємо довше
  }

  // Що автоматика вже підібрала для живого зображення
  int reg45 = s->get_reg(s, 0x145, 0x3F), reg10 = s->get_reg(s, 0x110, 0xFF), reg04 = s->get_reg(s, 0x104, 0x03);
  savedAec  = (reg45 << 10) | (reg10 << 2) | reg04;
  savedGain = s->get_reg(s, 0x100, 0xFF);

  // У режимі 1600x1200 піксель отримує менше світла, ніж у режимі живого
  // зображення (там сусідні пікселі складаються), тому добуток "витримка x
  // підсилення" збільшуємо. Спершу подовжуємо витримку, а вже потім додаємо
  // підсилення: від великого підсилення цей сенсор зеленить картинку.
  float product = savedAec * gainFromReg(savedGain) * (PHOTO_EXPOSURE_BOOST / 100.0f);
  int   aec     = constrain((int)product, 4, 1200);
  float gain    = constrain(product / aec, 1.0f, 4.0f);

  s->set_exposure_ctrl(s, 0);
  s->set_gain_ctrl(s, 0);
  s->set_framesize(s, PHOTO_FRAME_SIZE);
  s->set_quality(s, quality);
  s->set_aec_value(s, aec);
  s->set_reg(s, 0x100, 0xFF, gainToReg(gain));

  int good = 0;
  for (int attempt = 0; attempt < skipFrames + 8; attempt++) {
    camera_fb_t* fb = esp_camera_fb_get();
    if (!fb) continue;
    uint16_t w = 0, h = 0;
    bool ok = jpegDimensions(fb->buf, fb->len, w, h) && w == 1600 && h == 1200;
    if (cameraGrabDebug) {
      if (cameraGrabLog.length()) cameraGrabLog += ',';
      cameraGrabLog += "{\"ms\":" + String(millis()) + ",\"w\":" + String(w) + ",\"len\":" + String(fb->len) +
                       ",\"s\":" + cameraSensorInfo() + "}";
    }
    if (ok && ++good > skipFrames) return fb;
    esp_camera_fb_return(fb);
  }
  return nullptr;
}

void cameraRestoreStream() {
  if (!ready) return;
  sensor_t* s = esp_camera_sensor_get();
  if (savedAec >= 0) {
    // Повертаємо живому зображенню його витримку й підсилення, і лише тоді — автоматику
    s->set_exposure_ctrl(s, 0);
    s->set_gain_ctrl(s, 0);
    s->set_framesize(s, STREAM_FRAME_SIZE);
    s->set_quality(s, STREAM_QUALITY);
    s->set_aec_value(s, savedAec);
    s->set_reg(s, 0x100, 0xFF, savedGain);
    camera_fb_t* fb = cameraGrab(STREAM_FRAME_SIZE, STREAM_QUALITY, 1);
    if (fb) esp_camera_fb_return(fb);
    s->set_exposure_ctrl(s, 1);
    s->set_gain_ctrl(s, 1);
    savedAec = -1;
    return;
  }
  camera_fb_t* fb = cameraGrab(STREAM_FRAME_SIZE, STREAM_QUALITY, 0);
  if (fb) esp_camera_fb_return(fb);
}

bool cameraMakeThumb(const uint8_t* jpeg, size_t len, uint8_t** out, size_t* outLen) {
  uint16_t w = 0, h = 0;
  if (!jpegDimensions(jpeg, len, w, h) || w > 800) return false;
  w /= 2;
  h /= 2;
  size_t   rgbSize = (size_t)w * h * 2;
  uint8_t* rgb     = (uint8_t*)ps_malloc(rgbSize);
  if (!rgb) return false;
  bool ok = jpg2rgb565(jpeg, len, rgb, JPG_SCALE_2X);
  if (ok) {
    // розпакувальник і пакувальник тримають два байти пікселя в різному порядку
    for (size_t i = 0; i + 1 < rgbSize; i += 2) { uint8_t t = rgb[i]; rgb[i] = rgb[i + 1]; rgb[i + 1] = t; }
    ok = fmt2jpg(rgb, rgbSize, w, h, PIXFORMAT_RGB565, 60, out, outLen);
  }
  free(rgb);
  return ok;
}

void cameraSetRotated(bool rotated) {
  if (!ready) return;
  sensor_t* s = esp_camera_sensor_get();
  // OV3660 встановлений "догори дриґом" відносно OV2640
  bool flip = isOv3660 ? !rotated : rotated;
  s->set_vflip(s, flip ? 1 : 0);
  s->set_hmirror(s, rotated ? 1 : 0);
}
