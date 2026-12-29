#include "shutter.h"

#include <driver/gpio.h>
#include <soc/gpio_periph.h>
#include <soc/gpio_struct.h>
#include <soc/io_mux_reg.h>

#include "camera.h"
#include "cam_config.h"

namespace {

const uint32_t SAMPLE_EVERY_MS = 5;
const uint32_t DEBOUNCE_MS     = 30;      // стільки стан має триматися, щоб ми йому повірили
const uint32_t MAX_HOLD_MS     = 10000;   // довше — це не натискання, а щось притисло кнопку

bool     xclkWatch   = false;   // чи стежимо за лінією тактового сигналу
bool     stable      = false;   // підтверджений стан: натиснуто чи ні
bool     candidate   = false;
uint32_t candidateMs = 0;
uint32_t pressedMs   = 0;
uint32_t lastSampleMs = 0;

// true — на лінії тактового сигналу камери стоїть суцільний нуль.
// Сигнал і процесор тактуються від одного генератора, тому паузи між
// відліками щоразу різні: інакше можна весь час потрапляти в одну й ту саму
// фазу сигналу і помилково побачити "суцільний нуль".
bool IRAM_ATTR clockLineStuckLow() {
  for (int i = 0; i < 120; i++) {
    if (GPIO.in & (1UL << CAM_PIN_XCLK)) return false;
    for (volatile int pause = i % 7; pause > 0; pause--) {}
  }
  return true;
}

bool rawPressed() {
  if (xclkWatch && clockLineStuckLow()) return true;
  if (EXTRA_BUTTON_PIN >= 0 && digitalRead(EXTRA_BUTTON_PIN) == LOW) return true;
  return false;
}

}  // namespace

void shutterBegin() {
  if (cameraReady()) {
    // Слабший вихід: замкнений кнопкою на землю, він віддає менший струм.
    gpio_set_drive_capability((gpio_num_t)CAM_PIN_XCLK, GPIO_DRIVE_CAP_1);
    // Дозволяємо читати рівень виводу, не чіпаючи сам вихід.
    PIN_INPUT_ENABLE(GPIO_PIN_MUX_REG[CAM_PIN_XCLK]);
    xclkWatch = true;
  }
  if (EXTRA_BUTTON_PIN >= 0) pinMode(EXTRA_BUTTON_PIN, INPUT_PULLUP);
}

bool shutterHeld() {
  return stable;
}

bool shutterClicked() {
  uint32_t now = millis();
  if (now - lastSampleMs < SAMPLE_EVERY_MS) return false;
  lastSampleMs = now;

  bool pressed = rawPressed();
  if (pressed != candidate) {
    candidate   = pressed;
    candidateMs = now;
  }
  if (candidate == stable || now - candidateMs < DEBOUNCE_MS) return false;

  stable = candidate;
  if (stable) {
    pressedMs = now;
    return false;
  }
  return now - pressedMs <= MAX_HOLD_MS;      // відпущено — це і є "клац"
}
