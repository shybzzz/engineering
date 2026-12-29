#include "stream.h"

#include <lwip/sockets.h>

#include "camera.h"
#include "cam_config.h"

namespace {

const int MAX_VIEWERS = 3;

const char RESPONSE_HEADER[] =
    "HTTP/1.1 200 OK\r\n"
    "Content-Type: multipart/x-mixed-replace; boundary=frame\r\n"
    "Access-Control-Allow-Origin: *\r\n"      // сторінка відкрита з порту 80 — для браузера це "інший сайт"
    "Cache-Control: no-store\r\n"
    "Connection: close\r\n"
    "\r\n";

const char NOT_FOUND[] =
    "HTTP/1.1 404 Not Found\r\nContent-Length: 0\r\nConnection: close\r\n\r\n";

int              listenSocket = -1;
int              viewers[MAX_VIEWERS];
uint32_t         viewerSince[MAX_VIEWERS];
volatile uint8_t viewerCount = 0;

bool sendAll(int sock, const void* data, size_t len) {
  const uint8_t* p = (const uint8_t*)data;
  while (len > 0) {
    int sent = send(sock, p, len, 0);
    if (sent <= 0) return false;        // глядач зник або не встигає приймати
    p   += sent;
    len -= sent;
  }
  return true;
}

void updateCount() {
  uint8_t n = 0;
  for (int i = 0; i < MAX_VIEWERS; i++) if (viewers[i] >= 0) n++;
  viewerCount = n;
}

void dropViewer(int i) {
  close(viewers[i]);
  viewers[i] = -1;
  updateCount();
}

// Приймає нового глядача, якщо хтось постукав.
void acceptViewer() {
  int sock = accept(listenSocket, nullptr, nullptr);
  if (sock < 0) return;

  // Сам глядач — звичайний сокет "із чеканням" (обмеженим нижче)
  fcntl(sock, F_SETFL, fcntl(sock, F_GETFL, 0) & ~O_NONBLOCK);

  struct timeval recvWait = {2, 0};
  struct timeval sendWait = {3, 0};
  int            one      = 1;
  setsockopt(sock, SOL_SOCKET, SO_RCVTIMEO, &recvWait, sizeof(recvWait));
  setsockopt(sock, SOL_SOCKET, SO_SNDTIMEO, &sendWait, sizeof(sendWait));
  setsockopt(sock, IPPROTO_TCP, TCP_NODELAY, &one, sizeof(one));

  // Читаємо запит до порожнього рядка
  char   request[768];
  size_t have = 0;
  while (have < sizeof(request) - 1) {
    int got = recv(sock, request + have, sizeof(request) - 1 - have, 0);
    if (got <= 0) break;
    have += got;
    request[have] = 0;
    if (strstr(request, "\r\n\r\n")) break;
  }
  request[have] = 0;

  if (strncmp(request, "GET /stream", 11) != 0) {
    sendAll(sock, NOT_FOUND, sizeof(NOT_FOUND) - 1);
    close(sock);
    return;
  }
  if (!sendAll(sock, RESPONSE_HEADER, sizeof(RESPONSE_HEADER) - 1)) {
    close(sock);
    return;
  }

  // Вільне місце; якщо його немає — поступається той, хто дивиться найдовше
  // (найчастіше це вкладка, про яку вже забули).
  int slot = -1;
  for (int i = 0; i < MAX_VIEWERS; i++) if (viewers[i] < 0) { slot = i; break; }
  if (slot < 0) {
    slot = 0;
    for (int i = 1; i < MAX_VIEWERS; i++) if (viewerSince[i] < viewerSince[slot]) slot = i;
    close(viewers[slot]);
  }
  viewers[slot]     = sock;
  viewerSince[slot] = millis();
  updateCount();
}

void streamTask(void*) {
  for (;;) {
    acceptViewer();

    if (viewerCount == 0) {
      vTaskDelay(pdMS_TO_TICKS(50));
      continue;
    }

    uint32_t startMs = millis();
    if (cameraLock(100)) {
      camera_fb_t* fb = esp_camera_fb_get();
      if (fb) {
        char header[96];
        int  headerLen = snprintf(header, sizeof(header),
                                  "--frame\r\nContent-Type: image/jpeg\r\nContent-Length: %u\r\n\r\n",
                                  (unsigned)fb->len);
        for (int i = 0; i < MAX_VIEWERS; i++) {
          if (viewers[i] < 0) continue;
          bool ok = sendAll(viewers[i], header, headerLen) &&
                    sendAll(viewers[i], fb->buf, fb->len) &&
                    sendAll(viewers[i], "\r\n", 2);
          if (!ok) dropViewer(i);
        }
        esp_camera_fb_return(fb);
      }
      cameraUnlock();
    }

    // Пауза обов'язкова: за цей час камеру може зайняти задача, що робить знімок.
    uint32_t spent = millis() - startMs;
    vTaskDelay(pdMS_TO_TICKS(spent + 5 < STREAM_FRAME_MS ? STREAM_FRAME_MS - spent : 5));
  }
}

}  // namespace

void streamBegin() {
  for (int i = 0; i < MAX_VIEWERS; i++) viewers[i] = -1;

  listenSocket = socket(AF_INET, SOCK_STREAM, 0);
  if (listenSocket < 0) {
    Serial.println("Не вдалося відкрити порт живого зображення.");
    return;
  }
  int one = 1;
  setsockopt(listenSocket, SOL_SOCKET, SO_REUSEADDR, &one, sizeof(one));

  struct sockaddr_in addr = {};
  addr.sin_family      = AF_INET;
  addr.sin_addr.s_addr = htonl(INADDR_ANY);
  addr.sin_port        = htons(STREAM_PORT);
  if (bind(listenSocket, (struct sockaddr*)&addr, sizeof(addr)) != 0 || listen(listenSocket, 2) != 0) {
    Serial.println("Не вдалося відкрити порт живого зображення.");
    close(listenSocket);
    listenSocket = -1;
    return;
  }
  // accept() не чекає: якщо ніхто не стукає, одразу повертається
  fcntl(listenSocket, F_SETFL, fcntl(listenSocket, F_GETFL, 0) | O_NONBLOCK);

  xTaskCreatePinnedToCore(streamTask, "stream", 6144, nullptr, 2, nullptr, 0);
}

uint8_t streamViewers() {
  return viewerCount;
}
