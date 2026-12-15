/*
  슬롯머신 레버 컨트롤러 (Arduino Uno + FT5330M + 택트 스위치)

  동작 흐름
   IDLE      : 서보 토크 해제 → 사용자가 손으로 봉을 내림 (기어 저항이 묵직한 손맛)
   PULLED    : 봉이 바닥 스위치를 누름 → 시리얼로 "PULL" 전송 → 손 뗄 시간만큼 대기
   RETURNING : 서보가 바닥 각도에서 시작해 감속 곡선(ease-out)으로 위로 복귀
   LOCKED    : 스핀 동안 위에서 잠금. 게임이 "U"를 보내거나 LOCK_MS가 지나면 해제
   CALIB     : 각도 맞추기 모드 (시리얼 명령으로 진입)

  시리얼 (115200bps, 시리얼 모니터 줄 끝 = "새 줄")
   아두이노 → PC : READY / PULL / LOCKED / JAM / SWITCH ON / SWITCH OFF
   PC → 아두이노 : U      스핀 끝, 잠금 해제
                  A<각도> 캘리브레이션: 해당 각도로 이동 후 유지 (예: A40)
                  R      서보 토크 해제, 대기 상태로
*/
#include <Servo.h>

// ---------------- 핀 ----------------
const uint8_t PIN_SERVO  = 9;
const uint8_t PIN_SWITCH = 2;   // 스위치 한쪽 → D2, 다른 쪽 → GND (내부 풀업 사용)

// ---------------- 각도 (캘리브레이션 후 수정) ----------------
const int ANGLE_TOP    = 40;    // 봉이 서 있는 각도
const int ANGLE_BOTTOM = 130;   // 봉이 스위치를 누르는 각도

// ---------------- 서보 펄스 범위 (FT5330M: 500~2500us = 180°) ----------------
const int SERVO_MIN_US = 500;
const int SERVO_MAX_US = 2500;

// ---------------- 타이밍 ----------------
const unsigned long DEBOUNCE_MS     = 25;
const unsigned long RETURN_DELAY_MS = 350;   // 스위치 눌린 뒤 복귀 시작까지 (손 뗄 시간)
const unsigned long RETURN_TIME_MS  = 700;   // 복귀 동작에 걸리는 시간 (클수록 느긋함)
const unsigned long SETTLE_MS       = 150;   // 복귀 후 도착 확인까지 여유
const unsigned long LOCK_MS         = 3000;  // 스핀 중 잠금 최대 시간 (0이면 잠금 없이 바로 해제)
const uint8_t       MAX_RETRY       = 2;     // 복귀 실패 시 재시도 횟수

Servo lever;

enum State { IDLE, PULLED, RETURNING, LOCKED, CALIB };
State state = IDLE;
unsigned long stateStart = 0;
uint8_t retryCount = 0;
bool unlockRequested = false;

// 스위치 디바운스
bool rawLast = HIGH, stable = HIGH, stablePrev = HIGH;
unsigned long rawChangedAt = 0;

// ---------------------------------------------------------------
// 게임 연동 지점: 레버가 당겨졌을 때 할 일
// ---------------------------------------------------------------
void onLeverPulled() {
  Serial.println("PULL");
  // 게임을 아두이노 안에서 돌린다면 여기서 스핀 시작 함수를 호출
}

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

void setState(State s) {
  state = s;
  stateStart = millis();
}

bool switchPressed() { return stable == LOW; }

void updateSwitch() {
  bool r = digitalRead(PIN_SWITCH);
  if (r != rawLast) { rawLast = r; rawChangedAt = millis(); }
  if (millis() - rawChangedAt >= DEBOUNCE_MS) stable = rawLast;
}

// ease-out cubic: 처음엔 빠르게, 끝에서 부드럽게 멈춤
float easeOut(float t) {
  float u = 1.0 - t;
  return 1.0 - u * u * u;
}

void handleSerial() {
  if (!Serial.available()) return;
  String cmd = Serial.readStringUntil('\n');
  cmd.trim();
  cmd.toUpperCase();
  if (cmd.length() == 0) return;

  if (cmd == "U") {
    unlockRequested = true;
  } else if (cmd == "R") {
    servoOff();
    setState(IDLE);
    Serial.println("READY");
  } else if (cmd.charAt(0) == 'A') {
    int a = constrain(cmd.substring(1).toInt(), 0, 180);
    servoOn(a);
    setState(CALIB);
    Serial.print("ANGLE ");
    Serial.println(a);
  }
}

// ---------------------------------------------------------------
void setup() {
  Serial.begin(115200);
  Serial.setTimeout(20);
  pinMode(PIN_SWITCH, INPUT_PULLUP);
  delay(50);

  rawLast = stable = stablePrev = digitalRead(PIN_SWITCH);

  if (switchPressed()) {
    // 봉이 내려간 채로 전원이 켜짐 → 게임 트리거 없이 복귀만
    retryCount = 0;
    setState(PULLED);
  } else {
    setState(IDLE);
    Serial.println("READY");
  }
}

void loop() {
  updateSwitch();
  handleSerial();

  bool pressEdge   = (stable == LOW  && stablePrev == HIGH);
  bool releaseEdge = (stable == HIGH && stablePrev == LOW);
  stablePrev = stable;

  switch (state) {

    case IDLE:
      if (pressEdge) {
        onLeverPulled();
        retryCount = 0;
        setState(PULLED);
      }
      break;

    case PULLED:
      if (millis() - stateStart >= RETURN_DELAY_MS) {
        servoOn(ANGLE_BOTTOM);          // 현재 위치(바닥)에서 출발
        setState(RETURNING);
      }
      break;

    case RETURNING: {
      unsigned long el = millis() - stateStart;
      float t = (el >= RETURN_TIME_MS) ? 1.0 : (float)el / RETURN_TIME_MS;
      float angle = ANGLE_BOTTOM + (ANGLE_TOP - ANGLE_BOTTOM) * easeOut(t);
      lever.writeMicroseconds(angleToUs(angle));

      if (el >= RETURN_TIME_MS + SETTLE_MS) {
        if (switchPressed()) {
          // 위로 못 올라옴 (누가 잡고 있거나 걸림) → 힘 빼고 재시도
          servoOff();
          if (++retryCount <= MAX_RETRY) {
            setState(PULLED);
          } else {
            Serial.println("JAM");
            setState(IDLE);             // 손으로 올려주면 다시 정상 동작
          }
        } else if (LOCK_MS > 0) {
          unlockRequested = false;
          Serial.println("LOCKED");
          setState(LOCKED);             // 서보가 위 각도를 유지 → 스핀 중 못 당김
        } else {
          servoOff();
          Serial.println("READY");
          setState(IDLE);
        }
      }
      break;
    }

    case LOCKED:
      if (unlockRequested || millis() - stateStart >= LOCK_MS) {
        unlockRequested = false;
        servoOff();
        Serial.println("READY");
        setState(IDLE);
      }
      break;

    case CALIB:
      if (pressEdge)   Serial.println("SWITCH ON");
      if (releaseEdge) Serial.println("SWITCH OFF");
      break;
  }
}
