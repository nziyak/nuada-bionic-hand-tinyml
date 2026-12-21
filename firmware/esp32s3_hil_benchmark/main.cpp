#include <Arduino.h>
#include <math.h>
#include <stdint.h>

#include "nuada_mlp_model.h"
#include "nuada_svm_model.h"

// ==============================================================================
// NUADA - ESP32-S3 HARDWARE-IN-THE-LOOP (HIL) REAL-TIME INFERENCE BENCHMARK
// ==============================================================================
// PC sends raw 200 ms windows (200 samples @ 1000 Hz) of 4x EMG + 3x IMU:
//   [0xAA][0x55][uint32_t win_id][int16_t samples[200][7]]  (total: 2806 bytes)
// ESP32-S3 computes ON-CHIP:
//   1. Universal 19-feature vector (MAV, RMS, VAR, MFD x4 EMG + Mean ax, ay, az)
//   2. MLP (19 -> 64 -> 32 -> 5) inference
//   3. INT8 RBF SVM inference
// And returns exact microsecond timings + predicted classes:
//   RES,<win_id>,<feat_us>,<mlp_pred>,<mlp_us>,<svm_pred>,<svm_us>
// ==============================================================================

static const int WIN_LEN = 200;
static const int CHANNELS = 7; // e1, e2, e3, e4, ax_raw, ay_raw, az_raw
static const float ACCEL_SCALE = 8192.0f;

static int16_t rx_samples[WIN_LEN * CHANNELS];

static bool readExact(uint8_t *buf, size_t n, uint32_t timeout_ms = 2000) {
  size_t got = 0;
  uint32_t t0 = millis();
  while (got < n) {
    int avail = Serial.available();
    if (avail > 0) {
      size_t want = n - got;
      size_t chunk = ((size_t)avail < want) ? (size_t)avail : want;
      got += Serial.readBytes(buf + got, chunk);
      t0 = millis();
    } else if (millis() - t0 > timeout_ms) {
      return false;
    }
  }
  return true;
}

static void extract_features_on_chip(const int16_t *samples, float *feats) {
  // 4 EMG channels: MAV, RMS, VAR, MFD (identical to tinyml/features.py)
  for (int ch = 0; ch < 4; ch++) {
    float sum_abs = 0.0f;
    float sum_val = 0.0f;
    float sum_sq = 0.0f;
    float sum_diff = 0.0f;
    float prev = (float)samples[ch];

    for (int i = 0; i < WIN_LEN; i++) {
      float v = (float)samples[i * CHANNELS + ch];
      sum_val += v;
      sum_abs += fabsf(v);
      sum_sq += v * v;
      if (i > 0) {
        sum_diff += fabsf(v - prev);
      }
      prev = v;
    }
    float mean = sum_val / (float)WIN_LEN;
    float mav = sum_abs / (float)WIN_LEN;
    float rms = sqrtf(sum_sq / (float)WIN_LEN);
    // Population variance: E[x^2] - E[x]^2 (two-pass for numerical precision)
    float var_sum = 0.0f;
    for (int i = 0; i < WIN_LEN; i++) {
      float d = (float)samples[i * CHANNELS + ch] - mean;
      var_sum += d * d;
    }
    float var = var_sum / (float)WIN_LEN;
    float mfd = sum_diff / (float)(WIN_LEN - 1);

    feats[ch * 4 + 0] = mav;
    feats[ch * 4 + 1] = rms;
    feats[ch * 4 + 2] = var;
    feats[ch * 4 + 3] = mfd;
  }

  // 3 IMU axes: mean(ax_g, ay_g, az_g)
  for (int axis = 0; axis < 3; axis++) {
    float sum_ax = 0.0f;
    for (int i = 0; i < WIN_LEN; i++) {
      sum_ax += (float)samples[i * CHANNELS + 4 + axis];
    }
    feats[16 + axis] = (sum_ax / (float)WIN_LEN) / ACCEL_SCALE;
  }
}

void setup() {
  Serial.setRxBufferSize(8192);
  Serial.begin(115200);
  delay(800);
  Serial.println("HIL_READY");
}

void loop() {
  // Sync on 0xAA 0x55 magic header
  while (Serial.available() > 0) {
    uint8_t b = (uint8_t)Serial.read();
    if (b != 0xAA) continue;
    uint8_t b2 = 0;
    if (!readExact(&b2, 1, 500) || b2 != 0x55) continue;

    uint32_t win_id = 0;
    if (!readExact((uint8_t *)&win_id, sizeof(win_id), 1000)) continue;
    if (!readExact((uint8_t *)rx_samples, sizeof(rx_samples), 2000)) continue;

    float feats[19];

    uint32_t t0 = micros();
    extract_features_on_chip(rx_samples, feats);
    uint32_t feat_us = micros() - t0;

    uint32_t t1 = micros();
    int mlp_pred = nuada_mlp_predict(feats);
    uint32_t mlp_us = micros() - t1;

    uint32_t t2 = micros();
    int svm_pred = nuada_svm_predict(feats);
    uint32_t svm_us = micros() - t2;

    char out[96];
    int len = snprintf(out, sizeof(out), "RES,%lu,%lu,%d,%lu,%d,%lu\n",
                       (unsigned long)win_id,
                       (unsigned long)feat_us,
                       mlp_pred, (unsigned long)mlp_us,
                       svm_pred, (unsigned long)svm_us);
    Serial.write((const uint8_t *)out, len);
  }
}
