/*
  슬롯머신 레버 컨트롤러 - 초음파 버전 (Arduino Uno + FT5330M + HC-SR04)

  동작 흐름
   IDLE      : 서보 토크 해제 → 사용자가 손으로 봉을 내림
   PULLED    : 85% 이상 내려와 잠깐 머물면 "PULL" 전송 → 손 뗄 시간만큼 대기
   RETURNING : 지금 각도에서 천천히 출발해 위로 복귀 (ease-in-out)
   LOCKED    : 스핀 동안 위에서 잠금. 게임이 "U"를 보내거나 LOCK_MS가 지나면 해제
   CALIB     : 각도 맞추기 모드 (시리얼 명령으로 진입)

  배선
   서보 노랑(신호) → D9, 빨강(+) → AA 4개 배터리 +, 갈색 → 배터리 − 와 아두이노 GND 공통
   (서보 전원을 아두이노 5V에서 끌어오지 말 것)
   HC-SR04  VCC → 5V, GND → GND, TRIG → D7, ECHO → D8

  시리얼 (115200bps, 시리얼 모니터 줄 끝 = "새 줄")
   아두이노 → PC : READY / PULL / LOCKED / JAM / POS:<0~100>
   PC → 아두이노 : U        스핀 끝, 잠금 해제
                  A<각도>  캘리브레이션: 해당 각도로 이동 후 유지 (예: A40)
                  R        서보 토크 해제, 대기 상태로
                  D        현재 거리(cm)와 캘리브레이션 값 출력
*/
#include <Servo.h>

// ---------------- 핀 ----------------
const uint8_t PIN_TRIG  = 7;
const uint8_t PIN_ECHO  = 8;
const uint8_t PIN_SERVO = 9;

// ---------------- 캘리브레이션 (D 명령과 A 명령으로 잰 뒤 수정) ----------------
const float D_TOP        = 20.0;   // 봉이 서 있을 때 거리 (cm)
const float D_BOTTOM     = 6.0;    // 봉을 다 내렸을 때 거리 (cm). D_TOP보다 커도 됨
const int   ANGLE_TOP    = 40;     // 봉이 서 있는 각도
const int   ANGLE_BOTTOM = 130;    // 봉을 다 내린 각도

// ---------------- 서보 펄스 범위 (FT5330M: 500~2500us = 180°) ----------------
const int SERVO_MIN_US = 500;
const int SERVO_MAX_US = 2500;

// ---------------- 레버 위치 판정 (0 = 위, 1 = 아래) ----------------
const float PULL_AT   = 0.85;      // 이만큼 내려오면 당긴 것으로 판정
const float ARRIVED   = 0.30;      // 복귀 후 이 아래여야 성공
const float REARM_AT  = 0.20;      // 이 위까지 올라온 적이 있어야 다음 당김을 인정

// ---------------- 타이밍 (ms) ----------------
const unsigned long PULL_HOLD_MS    = 130;   // 이만큼 계속 내려와 있어야 당긴 것으로 인정 (센서 오류 방지)
const unsigned long RETURN_DELAY_MS = 350;   // 당긴 뒤 복귀 시작까지 (손 뗄 시간)
const unsigned long RETURN_TIME_MS  = 700;   // 복귀 동작에 걸리는 시간
const unsigned long SETTLE_MS       = 250;   // 복귀 후 도착 확인까지 (거리 필터가 따라올 시간 포함)
const unsigned long LOCK_MS         = 8000;  // 게임이 응답하지 않을 때 저절로 풀리는 시간
const uint8_t       MAX_RETRY       = 2;     // 복귀 실패 시 재시도 횟수
const unsigned long PING_MS         = 40;    // 거리 측정 주기
const unsigned long POS_MS          = 50;    // 위치 전송 주기 (약 20Hz)

// ---------------- 초음파 ----------------
const unsigned long ECHO_TIMEOUT_US = 25000;
const float   MIN_CM = 2.0, MAX_CM = 100.0;  // 이 범위를 벗어난 값은 버림
const uint8_t SAMPLES = 5;                   // 중앙값을 낼 측정 횟수

Servo lever;

enum State { IDLE, PULLED, RETURNING, LOCKED, CALIB };
State state = IDLE;
unsigned long stateStart = 0;

uint8_t retryCount = 0;
bool unlockRequested = false;
bool booting = true;        // 첫 위치를 확인하기 전
bool silentReturn = false;  // 켤 때 내려가 있던 봉을 올리는 중 (게임과 무관)
bool armed = false;         // 다음 당김을 받아도 되는지
bool isDown = false;        // 봉이 내려와 있는지, 언제부터인지
unsigned long downSince = 0;
bool jammed = false;        // JAM을 보낸 뒤 아직 안 올라온 상태
float returnFrom = ANGLE_BOTTOM;

float samples[SAMPLES];
uint8_t sampleCount = 0, sampleNext = 0;
float distanceCm = 0;
float progress = 0;         // 0 = 위, 1 = 아래
unsigned long lastPing = 0, lastPos = 0;

char command[12];
uint8_t commandLength = 0;

// ---------------------------------------------------------------
// 거리 측정
// ---------------------------------------------------------------
bool positionKnown() { return sampleCount >= 3; }

float median() {
  float sorted[SAMPLES];
  for (uint8_t i = 0; i < sampleCount; i++) {
    uint8_t j = i;
    while (j > 0 && sorted[j - 1] > samples[i]) { sorted[j] = sorted[j - 1]; j--; }
    sorted[j] = samples[i];
  }
  return sorted[sampleCount / 2];
}

void updateDistance() {
  if (millis() - lastPing < PING_MS) return;
  lastPing = millis();

  digitalWrite(PIN_TRIG, LOW);
  delayMicroseconds(3);
  digitalWrite(PIN_TRIG, HIGH);
  delayMicroseconds(10);
  digitalWrite(PIN_TRIG, LOW);
  unsigned long us = pulseIn(PIN_ECHO, HIGH, ECHO_TIMEOUT_US);

  float cm = us / 58.0;
  if (us == 0 || cm < MIN_CM || cm > MAX_CM) return;   // 타임아웃, 이상값은 버림

  samples[sampleNext] = cm;
  sampleNext = (sampleNext + 1) % SAMPLES;
  if (sampleCount < SAMPLES) sampleCount++;
  distanceCm = median();
  progress = constrain((distanceCm - D_TOP) / (D_BOTTOM - D_TOP), 0.0, 1.0);
}

void sendPosition() {
  if (!positionKnown() || millis() - lastPos < POS_MS) return;
  lastPos = millis();
  Serial.print("POS:");
  Serial.println((int)(progress * 100 + 0.5));
}

// ---------------------------------------------------------------
// 서보
// ---------------------------------------------------------------
int angleToUs(float angle) {
  return (int)(SERVO_MIN_US + angle * (SERVO_MAX_US - SERVO_MIN_US) / 180.0);
}

// 목표 각도를 먼저 써두고 attach → attach 순간 엉뚱한 위치로 튀지 않음
void servoOn(float angle) {
  lever.writeMicroseconds(angleToUs(angle));
  if (!lever.attached()) lever.attach(PIN_SERVO, SERVO_MIN_US, SERVO_MAX_US);
}

void servoOff() {
  if (lever.attached()) lever.detach();   // PWM 중단 → 토크 해제 (손으로 움직일 수 있음)
}

// 천천히 출발해 천천히 멈춤 → 커패시터 없이도 출발 순간 전류가 덜 튐
float easeInOut(float t) {
  return t * t * (3.0 - 2.0 * t);
}

// ---------------------------------------------------------------
// 상태
// ---------------------------------------------------------------
void setState(State s) {
  state = s;
  stateStart = millis();
}

void goIdle() {
  servoOff();
  isDown = false;
  armed = false;            // 봉이 위에 있는 것을 한 번 확인해야 다음 당김 허용
  setState(IDLE);
}

void runCommand() {
  char c = toupper(command[0]);
  if (c == 'U') {
    unlockRequested = true;       // 복귀 중에 와도 기억했다가 도착하면 바로 푼다
  } else if (c == 'R') {
    booting = silentReturn = jammed = false;
    goIdle();
    Serial.println("READY");
  } else if (c == 'A' && isDigit(command[1])) {
    int angle = constrain(atoi(command + 1), 0, 180);
    booting = false;
    servoOn(angle);
    setState(CALIB);
    Serial.print("ANGLE:");
    Serial.println(angle);
  } else if (c == 'D') {
    Serial.print("DIST:");
    if (sampleCount > 0) Serial.println(distanceCm, 1);
    else Serial.println("none");
    Serial.print("CAL: D_TOP=");
    Serial.print(D_TOP, 1);
    Serial.print(" D_BOTTOM=");
    Serial.print(D_BOTTOM, 1);
    Serial.print(" ANGLE_TOP=");
    Serial.print(ANGLE_TOP);
    Serial.print(" ANGLE_BOTTOM=");
    Serial.println(ANGLE_BOTTOM);
  }
}

void handleSerial() {
  while (Serial.available()) {
    char c = Serial.read();
    if (c == '\n' || c == '\r') {
      command[commandLength] = '\0';
      if (commandLength > 0) runCommand();
      commandLength = 0;
    } else if (commandLength < sizeof(command) - 1) {
      command[commandLength++] = c;
    }
  }
}

// ---------------------------------------------------------------
void setup() {
  Serial.begin(115200);
  pinMode(PIN_TRIG, OUTPUT);
  pinMode(PIN_ECHO, INPUT);
  setState(IDLE);
}

void loop() {
  updateDistance();
  handleSerial();
  sendPosition();

  unsigned long elapsed = millis() - stateStart;

  switch (state) {

    case IDLE:
      if (booting) {
        // 켤 때 봉이 내려가 있으면 PULL 없이 올리기만 한다
        if (positionKnown()) {
          booting = false;
          if (progress > ARRIVED) {
            silentReturn = true;
            retryCount = 0;
            setState(PULLED);
          } else {
            Serial.println("READY");
          }
        }
        break;
      }
      if (!positionKnown()) break;
      if (progress < REARM_AT) {
        armed = true;
        if (jammed) {               // 걸렸던 봉을 손으로 올려줌
          jammed = false;
          Serial.println("READY");
        }
      }
      if (progress < PULL_AT) {
        isDown = false;
      } else if (!isDown) {
        isDown = true;
        downSince = millis();
      }
      if (armed && isDown && millis() - downSince >= PULL_HOLD_MS) {
        armed = false;
        retryCount = 0;
        unlockRequested = false;
        Serial.println("PULL");
        setState(PULLED);
      }
      break;

    case PULLED:
      if (elapsed >= RETURN_DELAY_MS) {
        returnFrom = ANGLE_TOP + (ANGLE_BOTTOM - ANGLE_TOP) * progress;   // 지금 위치에서 출발
        servoOn(returnFrom);
        setState(RETURNING);
      }
      break;

    case RETURNING: {
      float t = (elapsed >= RETURN_TIME_MS) ? 1.0 : (float)elapsed / RETURN_TIME_MS;
      lever.writeMicroseconds(angleToUs(returnFrom + (ANGLE_TOP - returnFrom) * easeInOut(t)));

      if (elapsed >= RETURN_TIME_MS + SETTLE_MS) {
        if (progress > ARRIVED) {
          // 위로 못 올라옴 (누가 잡고 있거나 걸림) → 힘 빼고 재시도
          servoOff();
          if (retryCount < MAX_RETRY) {
            retryCount++;
            setState(PULLED);
          } else {
            silentReturn = false;
            jammed = true;
            Serial.println("JAM");
            goIdle();               // 손으로 올려주면 다시 정상 동작
          }
        } else if (silentReturn) {
          silentReturn = false;
          goIdle();
          Serial.println("READY");
        } else {
          Serial.println("LOCKED");
          setState(LOCKED);         // 서보가 위 각도를 유지 → 스핀 중 못 당김
        }
      }
      break;
    }

    case LOCKED:
      if (unlockRequested || elapsed >= LOCK_MS) {
        unlockRequested = false;
        goIdle();
        Serial.println("READY");
      }
      break;

    case CALIB:
      break;
  }
}
